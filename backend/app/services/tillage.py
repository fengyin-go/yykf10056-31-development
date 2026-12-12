"""耕耘记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TillageService(BaseModuleService):
    MODULE = "tillage"
    ENTITY = "耕耘记录"
    OPERATION_TERM = "确认耕耘"
    ACTION_HOLD = None
    LIST_FIELDS = ["作业日期", "耕地深度", "旋耕次数", "作业质量", "关联处置联", "关联笔记", "沟编号", "实测起始米", "实测截止米", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["作业日期", "耕地深度", "旋耕次数"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认耕耘": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
