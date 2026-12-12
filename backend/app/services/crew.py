"""施工班组领域服务：班组是否具有真实施工（耕耘）权限在此登记并核验。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.store import store


class CrewService(BaseModuleService):
    MODULE = "crew"
    ENTITY = "施工班组"
    OPERATION_TERM = "登记班组"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "班组编号", "班组名称", "负责人", "联系电话",
        "耕耘施工权限", "适用田块", "备注说明",
    ]
    REQUIRED_FIELDS = ["班组编号", "班组名称", "耕耘施工权限"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已停用"]
    ACTION_RULES = {"登记班组": "已确认", "提交确认": "待确认", "停用班组": "已停用"}
    NEGATIVE_ACTIONS = ["停用班组"]

    @staticmethod
    def _enabled(crew: dict) -> bool:
        return str(crew.get("耕耘施工权限", "")).strip() in ("是", "true", "True", "1", "有")

    def find_by_code(self, crew_code: str) -> dict | None:
        return next(
            (row for row in store.rows(self.MODULE) if str(row.get("班组编号")) == str(crew_code)),
            None,
        )

    def can_tillage(self, crew_code: str) -> tuple[bool, str, dict | None]:
        """返回（是否可施工、原因、班组记录）。已停用或无权限的班组不得受领处置联。"""
        crew = self.find_by_code(crew_code)
        if crew is None:
            return False, f"班组 {crew_code} 未在班组登记中建档", None
        if crew.get("status") == "已停用":
            return False, f"班组 {crew_code} 已停用，不再具备施工资格", crew
        if not self._enabled(crew):
            return False, f"班组 {crew_code} 没有耕耘施工权限，不能签出耕耘处置联", crew
        return True, "", crew
