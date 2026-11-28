"""排班核验回执与班段交接接口。

交接入口强制关联排班核验回执：船长先核对回执里哪个班段已被证书
覆盖、下午最早何时可接续，再逐班段办理交接；证书撤销后未办理的
班段会在交接瞬间被重新校验拦截。
"""
from __future__ import annotations

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.schemas import ActionResult, HandoverPayload
from app.services.handover import (
    create_handover,
    issue_receipt,
    list_handovers,
    list_receipts,
    get_receipt,
)

router = APIRouter(prefix="/api/crew-shift", tags=["船员排班交接"])


class ReceiptPayload(BaseModel):
    shift_id: int


@router.post("/receipts", response_model=ActionResult)
def create_receipt(payload: ReceiptPayload) -> ActionResult:
    """按当前证书状态为排班单签发（或补签）核验回执。

    证书核验请求与换班交接并发时也可调用：回执如实写出覆盖区间与
    未覆盖缺口，上午已覆盖即可先办上午交接，下午待新证核验后接续。
    """
    receipt, message = issue_receipt(payload.shift_id)
    return ActionResult(ok=receipt is not None, message=message, entry=receipt)


@router.get("/receipts", response_model=dict)
def receipts(
    shift_id: int | None = Query(default=None),
    crew_name: str = Query(default=""),
) -> dict[str, object]:
    """列出排班核验回执（按当前证书状态实时重算覆盖与缺口）。"""
    items = list_receipts(shift_id=shift_id, crew_name=crew_name)
    return {"items": items, "total": len(items)}


@router.get("/receipts/{receipt_id}", response_model=dict)
def receipt_detail(receipt_id: int) -> dict[str, object]:
    receipt = get_receipt(receipt_id)
    if receipt is None:
        return {"ok": False, "message": f"核验回执 {receipt_id} 不存在"}
    handovers = list_handovers(receipt_id=receipt_id)
    return {"ok": True, "receipt": receipt, "handovers": handovers}


@router.post("/handovers", response_model=ActionResult)
def handover(payload: HandoverPayload) -> ActionResult:
    """凭回执办理上午/下午/整班交接。"""
    entry, message = create_handover(
        receipt_id=payload.receipt_id,
        segment_label=payload.segment_label.strip(),
        receiver=payload.receiver,
        remark=payload.remark or "",
    )
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.get("/handovers", response_model=dict)
def handovers(
    shift_id: int | None = Query(default=None),
    receipt_id: int | None = Query(default=None),
) -> dict[str, object]:
    """已交接的有效班段清单，可按原凭据（证据快照）复查。"""
    items = list_handovers(shift_id=shift_id, receipt_id=receipt_id)
    return {"items": items, "total": len(items)}
