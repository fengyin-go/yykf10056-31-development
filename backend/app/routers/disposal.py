"""耕耘处置联专用 API：承接农事笔记 → 处置联 → 耕耘记录的现场处置链路。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services import SERVICES

router = APIRouter(prefix="/api/disposal", tags=["耕耘处置联"])


class IssuePayload(BaseModel):
    来源笔记: int
    沟编号: str
    起始米: float
    截止米: float
    指派班组: str
    田块编号: str | None = None
    备注说明: str | None = None


class AcceptPayload(BaseModel):
    班组编号: str


class CompletePayload(BaseModel):
    班组编号: str
    实测起始米: float
    实测截止米: float
    完工证据: str
    幂等键: str | None = None
    # 处置联 id 由路径提供，body 里允许缺省。
    处置联: int | None = None


class CrewBoardPayload(BaseModel):
    班组编号: str


def _service():
    service = SERVICES.get("disposal")
    if service is None:
        raise HTTPException(500, "disposal 服务未就绪")
    return service


def _payload_dict(payload: BaseModel) -> dict[str, Any]:
    return payload.model_dump()


@router.post("/issue")
def issue_order(payload: IssuePayload) -> dict[str, Any]:
    """农技员从笔记标注的沟段签出处置联；同沟段重合时返回冲突与可独立施工分段。"""
    return _service().issue(_payload_dict(payload))


@router.get("/claim-entry/{note_id}")
def claim_entry(note_id: int) -> dict[str, Any]:
    """受领入口：回到某笔笔记，查看它被哪些未完结处置联阻塞、还剩哪些无争议分段。"""
    result = _service().claim_entry(note_id)
    if not result.get("ok"):
        raise HTTPException(404, result.get("message", "受领入口不可用"))
    return result


@router.post("/{order_id}/accept")
def accept_order(order_id: int, payload: AcceptPayload) -> dict[str, Any]:
    """持联班组凭联受领现场任务；非持联班组或无施工权限班组被拒。"""
    result = _service().accept(order_id, payload.班组编号)
    if not result.get("ok"):
        raise HTTPException(409, result.get("message", "受领失败"))
    return result


@router.post("/{order_id}/complete")
def complete_order(order_id: int, payload: CompletePayload) -> dict[str, Any]:
    """持联班组报完工实测，回填耕耘记录；断线重复提交幂等，历史只追加。"""
    values = _payload_dict(payload)
    values["处置联"] = order_id
    result = _service().complete(values)
    if not result.get("ok"):
        raise HTTPException(409, result.get("message", "完工登记失败"))
    return result


@router.post("/crew-board")
def crew_board(payload: CrewBoardPayload) -> dict[str, Any]:
    """耕耘台：班组只拿到自己持有的联可实办，其余联仅可查看进度。"""
    return _service().crew_board(payload.班组编号)


@router.get("/merged-observations")
def merged_observations(田块编号: str | None = None) -> dict[str, Any]:
    """同田同沟的重合观察归并视图：各笔笔记保留，按记录时间与可实作证据查证。"""
    return {"groups": _service().merged_observations(田块编号)}
