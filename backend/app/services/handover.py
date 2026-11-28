"""排班核验回执与班段交接领域服务。

排班核验不再只给「通过/不通过」，而是产出一张可复核的回执：
记录当班窗口、证书实际覆盖区间、未覆盖缺口、证据证书与可交接班段。
交接入口必须凭回执办理，并在交接瞬间重新验证证据是否仍然有效，
证书被撤销后，尚未办理的班段不能再凭撤销前的回执交接。
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.services.cross_module import crew_cert_coverage, parse_moment
from app.store import store

RECEIPT_TABLE = "shift_receipt"
HANDOVER_TABLE = "shift_handover"

# 上午/下午的切分时刻
NOON_HOUR = 12


def _next_id(table: str) -> int:
    rows = store.rows(table)
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def shift_segments(window_start: datetime, window_end: datetime) -> list[dict[str, Any]]:
    """按中午 12:00 把当班窗口拆成上午、下午班段；跨中午时另给整班。"""
    noon = window_start.replace(hour=NOON_HOUR, minute=0, second=0, microsecond=0)
    segments: list[dict[str, Any]] = []
    if window_start < noon:
        segments.append({
            "code": "AM",
            "label": "上午",
            "start": window_start,
            "end": min(noon, window_end),
        })
    if window_end > noon:
        segments.append({
            "code": "PM",
            "label": "下午",
            "start": max(noon, window_start),
            "end": window_end,
        })
    if len(segments) == 2:
        segments.append({
            "code": "FULL",
            "label": "整班",
            "start": window_start,
            "end": window_end,
        })
    return segments


def _fmt(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M")


def issue_receipt(shift_id: int) -> tuple[dict[str, Any] | None, str]:
    """为一张已确认排班单签发核验回执，逐班段写明证书覆盖与缺口。"""
    shift = store.find("crew_shift", shift_id)
    if shift is None:
        return None, f"排班单 {shift_id} 不存在"

    window_start = parse_moment(shift.get("上班时刻") or shift.get("上船日期"))
    window_end = parse_moment(
        shift.get("下班时刻") or shift.get("下船日期"), end_of_day=True)
    if window_start is None or window_end is None or window_end <= window_start:
        return None, (
            f"排班单 {shift_id} 缺少可核验的上下班时刻，无法签发核验回执"
        )

    crew_name = str(shift.get("船员姓名", ""))
    position = str(shift.get("岗位", ""))
    coverage = crew_cert_coverage(crew_name, window_start, window_end, position)

    segment_results: list[dict[str, Any]] = []
    for segment in shift_segments(window_start, window_end):
        seg_coverage = crew_cert_coverage(
            crew_name, segment["start"], segment["end"], position)
        # 下午最早可接续时刻：取下午窗口内第一段有效覆盖的起点
        next_cover_start = (
            seg_coverage["covered"][0]["start"] if seg_coverage["covered"] else ""
        )
        segment_results.append({
            "code": segment["code"],
            "label": segment["label"],
            "start": _fmt(segment["start"]),
            "end": _fmt(segment["end"]),
            "covered": seg_coverage["fully_covered"],
            "covered_ranges": seg_coverage["covered"],
            "gaps": seg_coverage["gaps"],
            "evidence_cert_ids": [item["cert_id"] for item in seg_coverage["evidence"]],
            "next_cover_start": next_cover_start,
        })

    receipt = {
        "id": _next_id(RECEIPT_TABLE),
        "shift_id": shift_id,
        "crew_name": crew_name,
        "position": position,
        "window_start": _fmt(window_start),
        "window_end": _fmt(window_end),
        "covered_ranges": coverage["covered"],
        "gaps": coverage["gaps"],
        "evidence": coverage["evidence"],
        "fully_covered": coverage["fully_covered"],
        "segments": segment_results,
        "status": "有效" if coverage["fully_covered"] else "存在缺口",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    store.rows(RECEIPT_TABLE).append(receipt)
    return receipt, ""


def revalidate_receipt(receipt: dict[str, Any]) -> dict[str, Any]:
    """按当前证书状态重新验证回执：证据被撤销/到期后回执即时失效。

    已交接完成的班段是历史事实，不随证书撤销而删除；但未办理的班段
    必须重新满足覆盖条件，不能再凭撤销前的回执交接。
    """
    coverage = crew_cert_coverage(
        receipt["crew_name"], receipt["window_start"],
        receipt["window_end"], receipt["position"],
    )
    receipt["covered_ranges"] = coverage["covered"]
    receipt["gaps"] = coverage["gaps"]
    receipt["evidence"] = coverage["evidence"]
    receipt["fully_covered"] = coverage["fully_covered"]

    for segment in receipt["segments"]:
        seg_coverage = crew_cert_coverage(
            receipt["crew_name"], segment["start"], segment["end"],
            receipt["position"],
        )
        segment["covered"] = seg_coverage["fully_covered"]
        segment["covered_ranges"] = seg_coverage["covered"]
        segment["gaps"] = seg_coverage["gaps"]
        segment["evidence_cert_ids"] = [
            item["cert_id"] for item in seg_coverage["evidence"]
        ]
        segment["next_cover_start"] = (
            seg_coverage["covered"][0]["start"] if seg_coverage["covered"] else ""
        )

    live_ids = {item["cert_id"] for item in coverage["evidence"]}
    for item in receipt["evidence"]:
        item["still_valid"] = item["cert_id"] in live_ids
    receipt["status"] = "有效" if coverage["fully_covered"] else "存在缺口"
    return receipt


def get_receipt(receipt_id: int) -> dict[str, Any] | None:
    receipt = store.find(RECEIPT_TABLE, receipt_id)
    if receipt is None:
        return None
    return revalidate_receipt(receipt)


def list_receipts(shift_id: int | None = None, crew_name: str = "") -> list[dict[str, Any]]:
    rows = store.rows(RECEIPT_TABLE)
    if shift_id is not None:
        rows = [row for row in rows if int(row.get("shift_id", 0)) == shift_id]
    if crew_name:
        rows = [row for row in rows if str(row.get("crew_name", "")) == crew_name]
    return [revalidate_receipt(dict(row)) for row in rows]


def _handover_exists(receipt_id: int, segment_code: str) -> bool:
    return any(
        int(row.get("receipt_id", 0)) == receipt_id
        and str(row.get("segment_code", "")) == segment_code
        for row in store.rows(HANDOVER_TABLE)
    )


def create_handover(
    receipt_id: int,
    segment_label: str,
    receiver: str = "",
    remark: str = "",
) -> tuple[dict[str, Any] | None, str]:
    """凭排班核验回执办理某个班段的交接。

    交接瞬间重新验证证书覆盖：回执关联的证据若已被撤销或到期，
    尚未办理的班段一律拒绝；整班交接还须核对接手人本人的证书覆盖。
    """
    receipt = store.find(RECEIPT_TABLE, receipt_id)
    if receipt is None:
        return None, f"核验回执 {receipt_id} 不存在"
    receipt = revalidate_receipt(receipt)

    segment = next(
        (item for item in receipt["segments"] if item["label"] == segment_label),
        None,
    )
    if segment is None:
        labels = "、".join(item["label"] for item in receipt["segments"])
        return None, f"回执 {receipt_id} 没有「{segment_label}」班段，可选：{labels}"

    if _handover_exists(receipt_id, segment["code"]):
        return None, f"「{segment_label}」班段已凭回执 {receipt_id} 完成交接，不能重复办理"

    # 交接入口必须关联回执，且该班段此刻仍被有效证据完整覆盖
    if not segment["covered"]:
        gap_text = "、".join(
            f"{gap['start']}至{gap['end']}" for gap in segment["gaps"]
        ) or "整个班段"
        return None, (
            f"「{segment_label}」班段（{segment['start']}至{segment['end']}）"
            f"在 {gap_text} 没有有效证书覆盖，"
            "回执证据可能已被撤销或到期，不能凭该回执交接"
        )

    # 整班授权须核对接手人：接手人自己的证书也要覆盖整个当班窗口
    receiver_check: dict[str, Any] = {}
    if segment["code"] == "FULL":
        if not receiver.strip():
            return None, "整班交接须填写接手人并核验其证书覆盖"
        receiver_coverage = crew_cert_coverage(
            receiver.strip(),
            receipt["window_start"],
            receipt["window_end"],
            receipt["position"],
        )
        receiver_check = receiver_coverage
        if not receiver_coverage["fully_covered"]:
            gap_text = "、".join(
                f"{gap['start']}至{gap['end']}" for gap in receiver_coverage["gaps"]
            )
            return None, (
                f"接手人 {receiver} 在 {gap_text} 没有有效证书覆盖，"
                "不能完成整班交接"
            )

    # 固化交接瞬间的证据快照，事后撤销证书也能凭原凭据复查
    evidence_snapshot = [
        dict(item) for item in receipt["evidence"]
        if item["cert_id"] in segment["evidence_cert_ids"]
    ]
    handover = {
        "id": _next_id(HANDOVER_TABLE),
        "receipt_id": receipt_id,
        "shift_id": receipt["shift_id"],
        "segment_code": segment["code"],
        "segment_label": segment["label"],
        "start": segment["start"],
        "end": segment["end"],
        "crew_name": receipt["crew_name"],
        "position": receipt["position"],
        "receiver": receiver.strip(),
        "status": "已交接",
        "handed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "evidence_snapshot": evidence_snapshot,
        "remark": remark,
    }
    store.rows(HANDOVER_TABLE).append(handover)
    return handover, ""


def list_handovers(shift_id: int | None = None, receipt_id: int | None = None) -> list[dict[str, Any]]:
    rows = store.rows(HANDOVER_TABLE)
    if shift_id is not None:
        rows = [row for row in rows if int(row.get("shift_id", 0)) == shift_id]
    if receipt_id is not None:
        rows = [row for row in rows if int(row.get("receipt_id", 0)) == receipt_id]
    return [dict(row) for row in rows]
