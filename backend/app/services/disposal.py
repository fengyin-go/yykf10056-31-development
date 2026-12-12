"""耕耘处置联领域服务。

业务约束：
- 处置联由农技员从农事笔记标在田图上的沟段直接签出，每张联绑定一笔观察笔记、
  一条沟和现场丈量的起止米数，同田不同沟段各自发联。
- 同一条沟上，未完结（待受领/施工中）的联之间区间不得重叠分派给两个班组；
  部分重叠时返回冲突明细和无争议、可独立施工的分段。
- 只有被指定且具耕耘施工权限的班组能受领、报完工；班组只能操作自己持有的联。
- 完工按现场实测回填，并生成与原观察关联的耕耘记录；
  事件全程追加留痕，重复提交幂等，历史不删除。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 未完结状态：这些状态下处置联仍占用沟段区间，会阻塞同沟段的再次分派。
ACTIVE_STATUSES = ("待受领", "施工中")
DONE_STATUS = "已完工"


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def to_meter(value: Any, field: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field}必须是数字（米）")


def overlaps(a_start: float, a_end: float, b_start: float, b_end: float) -> bool:
    """半开区间 [start, end) 的相交判断。

    现场丈量按米桩分段：0-8 与 8-12 在 8 米桩处分界、各干各的不算冲突；
    只有真有共用米段（如 6-8 与 6-12 共用 6-8 这 2 米）才禁止同时分派。
    """
    return a_start < b_end and b_start < a_end


def overlap_length(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    return max(0.0, min(a_end, b_end) - max(a_start, b_start))


def free_segments(start: float, end: float, blockers: list[dict]) -> list[list[float]]:
    """从 [start, end) 中逐段扣除阻塞联占用的区间，返回无争议可独立施工的分段。"""
    cuts = {start, end}
    for blocker in blockers:
        cuts.add(max(start, min(end, float(blocker["起始米"]))))
        cuts.add(max(start, min(end, float(blocker["截止米"]))))
    ordered = sorted(cuts)
    free: list[list[float]] = []
    for left, right in zip(ordered, ordered[1:]):
        if right - left <= 0:
            continue
        # 直接对整段做半开区间重叠判断：端点相接（8-10 与 0-8）不算占用。
        if any(
            overlaps(left, right, float(b["起始米"]), float(b["截止米"]))
            for b in blockers
        ):
            continue
        free.append([left, right])
    return free


class DisposalService(BaseModuleService):
    MODULE = "disposal"
    ENTITY = "耕耘处置联"
    OPERATION_TERM = "签出处置联"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "处置联编号", "来源笔记", "田块编号", "沟编号",
        "起始米", "截止米", "指派班组", "班组名称",
        "状态", "实测起始米", "实测截止米", "完工时间", "关联耕耘记录", "备注说明",
    ]
    REQUIRED_FIELDS = ["来源笔记", "沟编号", "起始米", "截止米", "指派班组"]
    STATUS_ORDER = ["待受领", "施工中", "已完工", "已阻塞", "已撤回"]
    ACTION_RULES: dict[str, str] = {}

    # ---- 查询辅助 -------------------------------------------------------

    def active_orders(self, ditch_code: str, field_code: str | None = None) -> list[dict]:
        rows = store.rows(self.MODULE)
        result = []
        for row in rows:
            if str(row.get("沟编号")) != str(ditch_code):
                continue
            if field_code is not None and str(row.get("田块编号")) != str(field_code):
                continue
            if row.get("状态") in ACTIVE_STATUSES:
                result.append(row)
        return result

    def conflicts(self, field_code: str, ditch_code: str, start: float, end: float) -> list[dict]:
        return [
            {
                "处置联编号": row.get("处置联编号"),
                "沟编号": row.get("沟编号"),
                "起始米": row.get("起始米"),
                "截止米": row.get("截止米"),
                "指派班组": row.get("指派班组"),
                "班组名称": row.get("班组名称"),
                "状态": row.get("状态"),
                "来源笔记": row.get("来源笔记"),
                "相交米数": overlap_length(
                    start, end, float(row["起始米"]), float(row["截止米"])
                ),
            }
            for row in self.active_orders(ditch_code, field_code)
            if overlaps(start, end, float(row["起始米"]), float(row["截止米"]))
        ]

    def note_entry(self, note_id: int) -> dict | None:
        return store.find("note", note_id)

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """通用资源入口也必须走签出规则（权限 + 同沟段重叠），不允许绕过。"""
        result = self.issue(values)
        if result.get("ok"):
            return result["entry"], []
        raise ValueError(result["message"])

    # ---- 签出（发联） ---------------------------------------------------

    def issue(self, values: dict[str, Any]) -> dict[str, Any]:
        note_id = values.get("来源笔记")
        ditch_code = str(values.get("沟编号") or "").strip()
        crew_code = str(values.get("指派班组") or "").strip()
        raw_start, raw_end = values.get("起始米"), values.get("截止米")

        def is_blank(val: Any) -> bool:
            # 注意 0 是合法丈量值，不能按假值判空。
            return val is None or (isinstance(val, str) and not val.strip())

        missing = [
            name for name, val in (
                ("来源笔记", note_id), ("沟编号", ditch_code), ("指派班组", crew_code),
                ("起始米", raw_start), ("截止米", raw_end),
            )
            if is_blank(val)
        ]
        if missing:
            return {"ok": False, "message": f"缺少必填字段：{'、'.join(missing)}"}
        try:
            note_id = int(note_id)
            start = to_meter(raw_start, "起始米")
            end = to_meter(raw_end, "截止米")
        except ValueError as exc:
            return {"ok": False, "message": str(exc)}
        if end <= start:
            return {"ok": False, "message": "截止米必须大于起始米，沟段长度应为正数"}

        note = self.note_entry(note_id)
        if note is None:
            return {"ok": False, "message": f"农事笔记 {note_id} 不存在，无法从该观察签出处置联"}
        field_code = str(values.get("田块编号") or note.get("田块编号") or "").strip()

        from app.services import SERVICES
        crew_svc = SERVICES["crew"]
        allowed, reason, crew = crew_svc.can_tillage(crew_code)
        if not allowed:
            return {"ok": False, "message": reason, "blocked_by": []}

        blockers = self.conflicts(field_code, ditch_code, start, end)
        free = free_segments(start, end, blockers)
        if blockers:
            # 同一沟段的重合施工不能同时分派给两队：整段直接发联被拒，
            # 但把无争议分段返回给受领入口，班组可就可独立施工的部分另发一联。
            return {
                "ok": False,
                "blocked": True,
                "message": (
                    f"沟段 {ditch_code} {start:g}-{end:g} 米与 "
                    f"{len(blockers)} 张未完结处置联相交，不能整段同时分派"
                ),
                "conflicts": blockers,
                "free_segments": free,
            }

        with store.edit(self.MODULE):
            rows = store.rows(self.MODULE)
            order_id = max((int(r.get("id", 0)) for r in rows), default=0) + 1
            order_no = f"DISP-{order_id:04d}"
            order = {
                "id": order_id,
                "处置联编号": order_no,
                "来源笔记": note_id,
                "田块编号": field_code,
                "沟编号": ditch_code,
                "起始米": start,
                "截止米": end,
                "指派班组": crew_code,
                "班组名称": crew.get("班组名称") if crew else "",
                "状态": "待受领",
                "status": "待受领",
                "pending": True,
                "abnormal": False,
                "实测起始米": None,
                "实测截止米": None,
                "完工时间": None,
                "完工证据": "",
                "关联耕耘记录": None,
                "备注说明": str(values.get("备注说明") or ""),
                "事件流水": [
                    {
                        "时间": now_text(),
                        "动作": "签出处置联",
                        "班组": crew_code,
                        "说明": f"由笔记 {note_id} 的沟段 {ditch_code} {start:g}-{end:g} 米签出",
                    }
                ],
            }
            rows.append(order)
            self._touch_note(note_id, order_no, "签出")
            return {"ok": True, "message": "处置联已签出，等待班组受领", "entry": order}

    # ---- 受领 -----------------------------------------------------------

    def accept(self, order_id: int, crew_code: str) -> dict[str, Any]:
        crew_code = str(crew_code or "").strip()
        if not crew_code:
            return {"ok": False, "message": "受领时必须提交班组编号"}
        with store.edit(self.MODULE):
            order = store.find(self.MODULE, order_id)
            if order is None:
                return {"ok": False, "message": f"耕耘处置联 {order_id} 不存在或已归档"}
            if str(order.get("指派班组")) != crew_code:
                return {
                    "ok": False,
                    "message": (
                        f"班组 {crew_code} 不是处置联 {order['处置联编号']} 的持联班组"
                        f"（持联：{order.get('指派班组')}），无权受领"
                    ),
                }
            from app.services import SERVICES
            allowed, reason, _ = SERVICES["crew"].can_tillage(crew_code)
            if not allowed:
                return {"ok": False, "message": reason}
            if order["状态"] == "施工中":
                return {"ok": True, "message": "该联已处于施工中，受领幂等返回", "entry": order}
            if order["状态"] != "待受领":
                return {"ok": False, "message": f"处置联当前为「{order['状态']}」，不能再受领"}
            order["状态"] = order["status"] = "施工中"
            order["事件流水"].append(
                {"时间": now_text(), "动作": "班组受领", "班组": crew_code, "说明": "班组凭联接受现场任务"}
            )
            return {"ok": True, "message": "班组已受领现场任务", "entry": order}

    # ---- 完工实测 -------------------------------------------------------

    def complete(self, payload: dict[str, Any]) -> dict[str, Any]:
        order_id = payload.get("处置联")
        crew_code = str(payload.get("班组编号") or "").strip()
        request_key = str(payload.get("幂等键") or "").strip()
        try:
            order_id = int(order_id)
        except (TypeError, ValueError):
            return {"ok": False, "message": "处置联 id 必须是数字"}
        with store.edit(self.MODULE):
            order = store.find(self.MODULE, order_id)
            if order is None:
                return {"ok": False, "message": f"耕耘处置联 {order_id} 不存在或已归档"}
            if str(order.get("指派班组")) != crew_code:
                return {
                    "ok": False,
                    "message": f"班组 {crew_code} 不持有处置联 {order['处置联编号']}，不能代为报完工",
                }
            from app.services import SERVICES
            allowed, reason, _ = SERVICES["crew"].can_tillage(crew_code)
            if not allowed:
                return {"ok": False, "message": reason}

            # 断线重复提交：已完工的联只追加一条“重复提交”留痕，绝不删除或改写历史。
            if order["状态"] == DONE_STATUS:
                order["事件流水"].append(
                    {
                        "时间": now_text(),
                        "动作": "重复提交完工",
                        "班组": crew_code,
                        "幂等键": request_key,
                        "说明": "该联已完工，重复提交被幂等拦截，原实测位置与时间保留",
                    }
                )
                return {
                    "ok": True,
                    "duplicate": True,
                    "message": "该处置联已完工，重复提交已记录但不重复生成耕耘记录",
                    "entry": order,
                }
            if order["状态"] != "施工中":
                return {"ok": False, "message": f"处置联当前为「{order['状态']}」，需先受领再报完工"}

            try:
                measured_start = to_meter(payload.get("实测起始米"), "实测起始米")
                measured_end = to_meter(payload.get("实测截止米"), "实测截止米")
            except ValueError as exc:
                return {"ok": False, "message": str(exc)}
            if measured_end <= measured_start:
                return {"ok": False, "message": "实测截止米必须大于实测起始米"}

            evidence = str(payload.get("完工证据") or "").strip()
            if not evidence:
                return {"ok": False, "message": "完工必须提交可实作证据（影像编号/丈量单等）"}

            finished_at = now_text()
            order["实测起始米"] = measured_start
            order["实测截止米"] = measured_end
            order["完工证据"] = evidence
            order["完工时间"] = finished_at
            order["状态"] = order["status"] = DONE_STATUS
            order["pending"] = False
            order["事件流水"].append(
                {
                    "时间": finished_at,
                    "动作": "完工实测",
                    "班组": crew_code,
                    "幂等键": request_key,
                    "说明": f"实测 {measured_start:g}-{measured_end:g} 米，证据：{evidence}",
                }
            )

            tillage_id = self._write_tillage(order, evidence, finished_at)
            order["关联耕耘记录"] = tillage_id
            order["事件流水"].append(
                {
                    "时间": finished_at,
                    "动作": "回填耕耘记录",
                    "班组": crew_code,
                    "说明": f"生成耕耘记录 {tillage_id}，与笔记 {order['来源笔记']} 关联",
                }
            )
            self._touch_note(order["来源笔记"], order["处置联编号"], "完工", tillage_id)
            return {"ok": True, "message": "完工实测已登记并回填耕耘记录", "entry": order, "tillage_id": tillage_id}

    # ---- 受领入口：回到第二笔笔记看被哪张待办影响 ------------------------

    def claim_entry(self, note_id: int) -> dict[str, Any]:
        note = self.note_entry(int(note_id))
        if note is None:
            return {"ok": False, "message": f"农事笔记 {note_id} 不存在"}
        ditch_code = str(note.get("沟编号") or "").strip()
        field_code = str(note.get("田块编号") or "").strip()
        try:
            start = float(note.get("起始米"))
            end = float(note.get("截止米"))
        except (TypeError, ValueError):
            return {
                "ok": False,
                "message": "该笔记缺少沟段丈量（沟编号/起始米/截止米），无法进入受领入口",
                "note": note,
            }
        blockers = self.conflicts(field_code, ditch_code, start, end)
        related = [
            row for row in store.rows(self.MODULE)
            if row.get("来源笔记") == note["id"]
        ]
        return {
            "ok": True,
            "note": note,
            "requested_segment": {"沟编号": ditch_code, "起始米": start, "截止米": end},
            "blocked": bool(blockers),
            "conflicts": blockers,
            "free_segments": free_segments(start, end, blockers),
            "related_orders": related,
        }

    # ---- 耕耘台：班组视角，只能操作自己持有的联 --------------------------

    def crew_board(self, crew_code: str) -> dict[str, Any]:
        crew_code = str(crew_code or "").strip()
        rows = store.rows(self.MODULE)
        held = [row for row in rows if str(row.get("指派班组")) == crew_code]
        others = [
            {
                "处置联编号": row.get("处置联编号"),
                "沟编号": row.get("沟编号"),
                "起始米": row.get("起始米"),
                "截止米": row.get("截止米"),
                "状态": row.get("状态"),
                "指派班组": row.get("指派班组"),
            }
            for row in rows
            if str(row.get("指派班组")) != crew_code
        ]
        from app.services import SERVICES
        allowed, reason, crew = SERVICES["crew"].can_tillage(crew_code)
        return {
            "ok": True,
            "班组": crew_code,
            "施工权限": allowed,
            "权限说明": reason or "具备耕耘施工权限",
            "held_orders": held,
            "other_orders": others,
        }

    # ---- 同沟重合观察归并：保留各笔，按时间与证据查证 --------------------

    def merged_observations(self, field_code: str | None = None) -> list[dict[str, Any]]:
        notes = [
            row for row in store.rows("note")
            if row.get("沟编号") and field_code in (None, "", str(row.get("田块编号")))
        ]
        groups: dict[tuple[str, str], list[dict]] = {}
        for note in notes:
            key = (str(note.get("田块编号")), str(note.get("沟编号")))
            groups.setdefault(key, []).append(note)
        result = []
        for (field, ditch), members in groups.items():
            members.sort(key=lambda n: str(n.get("记录日期", "")))
            segments = []
            for note in members:
                try:
                    segments.append([float(note["起始米"]), float(note["截止米"])])
                except (TypeError, ValueError, KeyError):
                    continue
            merged: list[list[float]] = []
            for seg_start, seg_end in sorted(segments):
                if merged and seg_start <= merged[-1][1]:
                    merged[-1][1] = max(merged[-1][1], seg_end)
                else:
                    merged.append([seg_start, seg_end])
            result.append({
                "田块编号": field,
                "沟编号": ditch,
                "观察笔数": len(members),
                "笔记": [
                    {
                        "id": n.get("id"),
                        "记录日期": n.get("记录日期"),
                        "起始米": n.get("起始米"),
                        "截止米": n.get("截止米"),
                        "观察内容": n.get("观察内容"),
                        "可实作证据": n.get("可实作证据", ""),
                    }
                    for n in members
                ],
                "归并区间": merged,
            })
        return sorted(result, key=lambda g: (g["田块编号"], g["沟编号"]))

    # ---- 内部写入 -------------------------------------------------------

    def _write_tillage(self, order: dict[str, Any], evidence: str, finished_at: str) -> int:
        """完工联生成耕耘记录：实际接受现场任务与完工实测，回填并关联原观察。"""
        rows = store.rows("tillage")
        tillage_id = max((int(r.get("id", 0)) for r in rows), default=0) + 1
        record = {
            "id": tillage_id,
            "作业日期": finished_at[:10],
            "耕地深度": str(order.get("耕地深度") or ""),
            "旋耕次数": "1",
            "作业质量": "完工实测",
            "登记编号": f"TILL-{tillage_id:04d}",
            "负责人": order.get("班组名称") or order.get("指派班组"),
            "生效版本": "v1",
            "备注说明": f"处置联 {order['处置联编号']} 完工回填；证据：{evidence}",
            "关联处置联": order["id"],
            "关联笔记": order["来源笔记"],
            "沟编号": order["沟编号"],
            "实测起始米": order["实测起始米"],
            "实测截止米": order["实测截止米"],
            "status": "已确认",
            "pending": False,
            "abnormal": False,
        }
        rows.append(record)
        return tillage_id

    def _touch_note(self, note_id: int, order_no: str, phase: str, tillage_id: int | None = None) -> None:
        note = store.find("note", note_id)
        if note is None:
            return
        links = note.setdefault("处置联链接", [])
        links.append({
            "时间": now_text(),
            "处置联编号": order_no,
            "阶段": phase,
            "耕耘记录": tillage_id,
        })
