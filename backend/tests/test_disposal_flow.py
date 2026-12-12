"""耕耘处置联端到端业务测试（标准库 unittest，不依赖 pytest/httpx）。

复演题面场景：
- 同一东沟两笔积水观察（0-8 与 6-12，相交 2 米），第一队先签 8 米开挖；
- 第二队整段领 6 米被阻塞，只能领无争议的 4 米（8-12）；
- 班组只办自己持有的联、无权限班组被拒；完工回填耕耘记录；
- 断线重复提交幂等且历史只追加；西沟另一段互不干扰；
- 受领入口能回看被哪张待办联影响；重合观察可归并查证。

运行：WORKBENCH_DB 指向临时库，python -m unittest discover -s tests
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

# 隔离模式（-I）下 PYTHONPATH 不生效，显式把 backend 根目录加入导入路径。
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

_tmp = tempfile.mkdtemp(prefix="workbench-test-")
os.environ["WORKBENCH_DB"] = os.path.join(_tmp, "test.sqlite3")

from app.store import store  # noqa: E402
from app.services import SERVICES  # noqa: E402

disposal = SERVICES["disposal"]
crew_svc = SERVICES["crew"]


class DisposalFlowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 全新内存式 sqlite 文件，每个测试类一套种子数据。
        assert store.rows("crew"), "种子班组未就绪"
        assert store.rows("note"), "种子笔记未就绪"

    def test_01_crew_permissions(self):
        ok, _, _ = crew_svc.can_tillage("CREW-01")
        self.assertTrue(ok)
        ok, reason, _ = crew_svc.can_tillage("CREW-03")
        self.assertFalse(ok)
        self.assertIn("耕耘施工权限", reason)
        ok, reason, _ = crew_svc.can_tillage("CREW-X")
        self.assertFalse(ok)
        self.assertIn("未在班组登记", reason)

    def test_02_issue_first_order_full_eight_meters(self):
        # 第一份处置联：笔记1（东沟 0-8）→ 一班，现场丈量 0-8。
        result = disposal.issue({
            "来源笔记": 1, "沟编号": "DITCH-东沟",
            "起始米": 0, "截止米": 8, "指派班组": "CREW-01",
        })
        self.assertTrue(result["ok"], result)
        order = result["entry"]
        self.assertEqual(order["状态"], "待受领")
        self.assertEqual(order["指派班组"], "CREW-01")
        self.assertEqual(order["起始米"], 0.0)
        self.assertEqual(order["截止米"], 8.0)
        self.__class__.order1_id = order["id"]

    def test_03_no_permission_crew_cannot_issue(self):
        result = disposal.issue({
            "来源笔记": 3, "沟编号": "DITCH-西沟",
            "起始米": 0, "截止米": 15, "指派班组": "CREW-03",
        })
        self.assertFalse(result["ok"])
        self.assertIn("耕耘施工权限", result["message"])

    def test_04_second_observation_full_claim_blocked_before_team1_finish(self):
        # 第一队尚未登记完工，第二队从第二笔观察提交 6-12 整段领任务。
        result = disposal.issue({
            "来源笔记": 2, "沟编号": "DITCH-东沟",
            "起始米": 6, "截止米": 12, "指派班组": "CREW-02",
        })
        self.assertFalse(result["ok"])
        self.assertTrue(result["blocked"])
        # 相交 2 米（6-8），无争议分段只剩 8-12 共 4 米可独立施工。
        self.assertEqual(len(result["conflicts"]), 1)
        self.assertAlmostEqual(result["conflicts"][0]["相交米数"], 2.0)
        self.assertEqual(result["free_segments"], [[8.0, 12.0]])
        self.__class__.blocked = result

    def test_05_claim_entry_shows_blocking_todo(self):
        # 回到第二笔笔记的受领入口，能看到被哪张已有待办联影响。
        entry = disposal.claim_entry(2)
        self.assertTrue(entry["ok"])
        self.assertTrue(entry["blocked"])
        self.assertEqual(entry["conflicts"][0]["处置联编号"], "DISP-0001")
        self.assertEqual(entry["free_segments"], [[8.0, 12.0]])

    def test_06_team1_accepts_and_other_crew_cannot_touch(self):
        # 二班不能受领一班的联。
        denied = disposal.accept(self.order1_id, "CREW-02")
        self.assertFalse(denied["ok"])
        self.assertIn("无权受领", denied["message"])
        # 持联班组一班受领成功。
        ok = disposal.accept(self.order1_id, "CREW-01")
        self.assertTrue(ok["ok"], ok)
        self.assertEqual(ok["entry"]["状态"], "施工中")
        # 重复受领幂等。
        again = disposal.accept(self.order1_id, "CREW-01")
        self.assertTrue(again["ok"])

    def test_07_team2_takes_only_dispute_free_four_meters(self):
        # 二班就无争议 4 米（8-12）另发一联。
        result = disposal.issue({
            "来源笔记": 2, "沟编号": "DITCH-东沟",
            "起始米": 8, "截止米": 12, "指派班组": "CREW-02",
        })
        self.assertTrue(result["ok"], result)
        self.__class__.order2_id = result["entry"]["id"]
        accepted = disposal.accept(self.order2_id, "CREW-02")
        self.assertTrue(accepted["ok"])
        self.assertEqual(accepted["entry"]["状态"], "施工中")

    def test_08_touch_only_adjacent_segments_still_blocked(self):
        # 半开区间语义：米桩分界、端点相接（12-13 紧接在办 8-12 之后）不冲突；
        # 压到在办米段内部（9-10 落在二班 8-12 内）仍被阻塞，换班组也不行。
        touching = disposal.issue({
            "来源笔记": 2, "沟编号": "DITCH-东沟",
            "起始米": 12, "截止米": 13, "指派班组": "CREW-01",
        })
        self.assertTrue(touching["ok"], touching)
        inside_busy = disposal.issue({
            "来源笔记": 2, "沟编号": "DITCH-东沟",
            "起始米": 9, "截止米": 10, "指派班组": "CREW-01",
        })
        self.assertFalse(inside_busy["ok"])
        self.assertTrue(inside_busy["blocked"])

    def test_09_team1_completes_with_measurement_and_backfills_tillage(self):
        before = len(store.rows("tillage"))
        result = disposal.complete({
            "处置联": self.order1_id, "班组编号": "CREW-01",
            "实测起始米": 0, "实测截止米": 8,
            "完工证据": "丈量单 M-01 复核；影像 VID-9001", "幂等键": "req-1",
        })
        self.assertTrue(result["ok"], result)
        order = result["entry"]
        self.assertEqual(order["状态"], "已完工")
        done_events = [e for e in order["事件流水"] if e["动作"] == "完工实测"]
        self.assertEqual(len(done_events), 1)
        self.assertEqual(order["完工时间"], done_events[0]["时间"])
        # 耕耘记录新增且与原观察、处置联双向关联。
        self.assertEqual(len(store.rows("tillage")), before + 1)
        tillage = store.find("tillage", result["tillage_id"])
        self.assertEqual(tillage["关联笔记"], 1)
        self.assertEqual(tillage["关联处置联"], self.order1_id)
        self.assertEqual(tillage["沟编号"], "DITCH-东沟")
        self.assertEqual(tillage["实测截止米"], 8.0)

    def test_10_repeated_completion_is_idempotent_history_kept(self):
        # 模拟原人断线后重复提交完成量。
        events_before = len(store.find("disposal", self.order1_id)["事件流水"])
        repeat = disposal.complete({
            "处置联": self.order1_id, "班组编号": "CREW-01",
            "实测起始米": 0, "实测截止米": 8,
            "完工证据": "重复提交", "幂等键": "req-1-retry",
        })
        self.assertTrue(repeat["ok"])
        self.assertTrue(repeat["duplicate"])
        order = store.find("disposal", self.order1_id)
        # 历史只追加：流水多一条，原实测位置与时间保留，未再生成耕耘记录。
        self.assertEqual(len(order["事件流水"]), events_before + 1)
        self.assertEqual(order["实测起始米"], 0.0)
        self.assertEqual(order["实测截止米"], 8.0)
        self.assertEqual(order["事件流水"][-1]["动作"], "重复提交完工")
        self.assertEqual(
            sum(1 for t in store.rows("tillage") if t.get("关联处置联") == self.order1_id),
            1,
        )

    def test_11_wrong_crew_cannot_complete_team2_order(self):
        denied = disposal.complete({
            "处置联": self.order2_id, "班组编号": "CREW-01",
            "实测起始米": 8, "实测截止米": 12, "完工证据": "x",
        })
        self.assertFalse(denied["ok"])
        self.assertIn("不持有", denied["message"])

    def test_12_completion_requires_evidence(self):
        denied = disposal.complete({
            "处置联": self.order2_id, "班组编号": "CREW-02",
            "实测起始米": 8, "实测截止米": 12, "完工证据": "  ",
        })
        self.assertFalse(denied["ok"])
        self.assertIn("可实作证据", denied["message"])

    def test_13_team2_completes_own_four_meters(self):
        result = disposal.complete({
            "处置联": self.order2_id, "班组编号": "CREW-02",
            "实测起始米": 8, "实测截止米": 12,
            "完工证据": "丈量单 M-02；影像 VID-9002",
        })
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["entry"]["状态"], "已完工")

    def test_14_other_ditch_independent_and_crew_board_isolation(self):
        # 西沟积水：东沟的在办/完工联不影响西沟发联。
        west = disposal.issue({
            "来源笔记": 3, "沟编号": "DITCH-西沟",
            "起始米": 0, "截止米": 15, "指派班组": "CREW-02",
        })
        self.assertTrue(west["ok"], west)
        # 耕耘台：一班只持有自己的联，二班的联仅能查看进度，不可代施工。
        board1 = disposal.crew_board("CREW-01")
        held_ids = {o["id"] for o in board1["held_orders"]}
        self.assertIn(self.order1_id, held_ids)
        self.assertNotIn(self.order2_id, held_ids)
        other_codes = {o["处置联编号"] for o in board1["other_orders"]}
        self.assertIn("DISP-0002", other_codes)

    def test_15_after_first_order_done_overlap_segment_reopens(self):
        # 两张已完工联（0-8、8-12）都不再占用沟段：原本冲突的 6-8 可以新发联。
        reopened = disposal.issue({
            "来源笔记": 2, "沟编号": "DITCH-东沟",
            "起始米": 6, "截止米": 8, "指派班组": "CREW-01",
        })
        self.assertTrue(reopened["ok"], reopened)
        # test_08 留下的在办联（12-13）仍占用，同沟段不能再派第二队。
        still_busy = disposal.issue({
            "来源笔记": 2, "沟编号": "DITCH-东沟",
            "起始米": 12, "截止米": 13, "指派班组": "CREW-02",
        })
        self.assertFalse(still_busy["ok"])
        self.assertTrue(still_busy["blocked"])

    def test_16_merged_observations_keep_each_note(self):
        groups = {g["沟编号"]: g for g in disposal.merged_observations("FIEL-W01")}
        east = groups["DITCH-东沟"]
        # 两笔重合观察都保留，按记录时间排序，可凭证据逐笔查证。
        self.assertEqual(east["观察笔数"], 2)
        self.assertEqual([n["id"] for n in east["笔记"]], [1, 2])
        self.assertTrue(all(n["可实作证据"] for n in east["笔记"]))
        # 归并区间覆盖 0-12。
        self.assertEqual(east["归并区间"], [[0.0, 12.0]])

    def test_17_invalid_segment_rejected(self):
        bad = disposal.issue({
            "来源笔记": 1, "沟编号": "DITCH-东沟",
            "起始米": 9, "截止米": 9, "指派班组": "CREW-01",
        })
        self.assertFalse(bad["ok"])
        self.assertIn("截止米必须大于起始米", bad["message"])

    def test_18_note_links_append_only(self):
        note = store.find("note", 1)
        self.assertTrue(note.get("处置联链接"))
        self.assertTrue(any(link["阶段"] == "完工" for link in note["处置联链接"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
