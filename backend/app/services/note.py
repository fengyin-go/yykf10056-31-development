"""农事笔记领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class NoteService(BaseModuleService):
    MODULE = "note"
    ENTITY = "农事笔记"
    OPERATION_TERM = "保存笔记"
    ACTION_HOLD = None
    LIST_FIELDS = ["记录日期", "田块编号", "沟编号", "起始米", "截止米", "观察内容", "可实作证据", "处置建议", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["记录日期", "田块编号", "观察内容"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"保存笔记": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
