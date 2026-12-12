"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import business, disposal, resource

# disposal 含 /api/disposal 固定前缀，放在通配资源路由前注册，
# 避免 /api/{module} 动态路径抢先匹配。
ROUTERS = [disposal, resource, business]
