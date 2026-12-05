"""应急演练器材交接看板路由。

只读聚合端点（看板、出库号追溯）与预算待办刷新动作；
凭据的登记、签收、核验、退还、支出仍走统一资源路由，业务判断全部在领域服务内。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.services.equipment_handover import EquipmentHandoverService

router = APIRouter(prefix="/api/handover", tags=["器材交接看板"])

service = EquipmentHandoverService()


@router.get("/board")
def handover_board() -> dict[str, Any]:
    """交接看板：两班共享器材占用清单 + 各经费批次领用/退还/待结实际数量 + 回执资格。"""
    return service.board_snapshot()


@router.post("/refresh-budget-todos")
def refresh_budget_todos() -> dict[str, Any]:
    """刷新预算待办：把看板核出的待结数量、待结款写回经费批次预算台账。"""
    return service.refresh_budget_todos()


@router.get("/trace")
def trace_outbound(出库号: str) -> dict[str, Any]:
    """原值班员用第一次出库号查询实际领用和调拨去向。"""
    return service.trace_by_outbound(出库号.strip())
