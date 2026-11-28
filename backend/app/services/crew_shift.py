"""船员排班领域服务：跨模块业务链路（航次→船员、证书→排班）校验。

证书核验按证书实际覆盖区间与岗位逐段判断，不再用一张只覆盖半天的
证书覆盖全天岗位；「确认排班」时签发排班核验回执，交接须凭回执办理。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.cross_module import (
    check_crew_shift_overlap,
    crew_cert_valid_for_shift,
    parse_moment,
    voyage_not_completed,
)
from app.services.handover import issue_receipt


class CrewShiftService(BaseModuleService):
    MODULE = "crew_shift"
    ENTITY = "排班单"
    OPERATION_TERM = "确认排班"
    LIST_FIELDS = [
        "船员姓名", "岗位", "上船日期", "下船日期", "上班时刻", "下班时刻",
        "所属航次", "替班人员", "在船状态", "备注说明",
    ]
    REQUIRED_FIELDS = ["船员姓名", "岗位", "上船日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已下船"]
    ACTION_RULES = {"确认排班": "已确认", "安排替班": "已确认", "标记下船": "已下船"}
    NEGATIVE_ACTIONS = []

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]] | tuple[dict[str, Any] | None, str]:
        # 跨模块校验必须在创建条目之前执行，避免自身条目标志为重叠

        # 跨模块校验：所属航次必须存在且未完成
        voyage_id = values.get("所属航次", "")
        if voyage_id:
            ok, msg = voyage_not_completed(voyage_id)
            if not ok:
                return None, f"排班失败：{msg}"

        # 跨模块校验：同一船员不能跨重叠航次排班
        crew_name = values.get("船员姓名", "")
        embark_date = str(values.get("上船日期", ""))
        disembark_date = str(values.get("下船日期", ""))
        if crew_name and embark_date and disembark_date:
            ok, msg = check_crew_shift_overlap(crew_name, embark_date, disembark_date)
            if not ok:
                return None, f"排班失败：{msg}"

        # 登记阶段先允许建草稿：证书覆盖区间在「确认排班」时逐段核验，
        # 这样旧证只覆盖到中午时，上午班段仍可先行送审，不会被全天口径误伤。
        entry, missing = super().create_entry(values)
        if entry is None:
            return None, missing
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"

        if action in ("确认排班", "安排替班"):
            # 正式确认必须有完整证书覆盖：按实际覆盖区间 + 当班岗位核验，
            # 没有任何有效证据覆盖的时段不能确认。
            window_start = entry.get("上班时刻") or entry.get("上船日期")
            window_end = entry.get("下班时刻") or entry.get("下船日期")
            parsable = (
                parse_moment(window_start) is not None
                and parse_moment(window_end) is not None
            )
            if parsable:
                ok, msg = crew_cert_valid_for_shift(
                    str(entry.get("船员姓名", "")),
                    window_start,
                    window_end,
                    str(entry.get("岗位", "")),
                )
                if not ok:
                    return None, f"排班确认被拒：{msg}"

            result, message = super().run_action(entry_id, action)
            if result is None:
                return None, message

            if not parsable:
                # 只有日期、无法精确核验区间的历史数据：确认但不签发回执
                return result, f"{message}（上下班时刻无法解析，未签发核验回执）"

            # 确认后签发可供交接的排班核验回执
            receipt, receipt_msg = issue_receipt(entry_id)
            if receipt is None:
                return result, f"{message}，但回执签发失败：{receipt_msg}"
            result["receipt_id"] = receipt["id"]
            return result, (
                f"{message}，核验回执 {receipt['id']} 已签发"
                f"（{'全覆盖' if receipt['fully_covered'] else '存在未覆盖缺口'}）"
            )

        return super().run_action(entry_id, action)
