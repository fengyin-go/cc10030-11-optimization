"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import handover, resource

# 交接路由含固定前缀 /api/crew-shift，须在通配 /api/{module} 之前注册，
# 否则会被资源路由抢先匹配。
ROUTERS = [handover, resource]
