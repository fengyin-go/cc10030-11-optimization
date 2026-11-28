"""船员证书领域服务：证书承载岗位与有效区间，支持核验与误核撤销。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.cross_module import parse_moment


class CrewCertService(BaseModuleService):
    MODULE = "crew_cert"
    ENTITY = "证书记录"
    OPERATION_TERM = "核验证书"
    LIST_FIELDS = [
        "船员姓名", "证书类型", "证书编号", "适用岗位", "签发机构",
        "签发日期", "有效期至", "下次复审", "备注说明",
    ]
    REQUIRED_FIELDS = ["船员姓名", "证书类型", "证书编号"]
    STATUS_ORDER = ["草稿", "待核验", "已核验", "已到期", "已撤销"]
    ACTION_RULES = {
        "核验证书": "已核验",
        "安排复审": "待核验",
        "标记到期": "已到期",
        "撤销核验": "已撤销",
    }
    NEGATIVE_ACTIONS = ["撤销核验"]

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"

        if action == "核验证书":
            # 核验时必须能解析出有效覆盖区间，否则证书无法作为排班证据
            start = parse_moment(entry.get("签发日期"))
            end = parse_moment(entry.get("有效期至"), end_of_day=True)
            if start is None or end is None:
                return None, (
                    f"{self.ENTITY} {entry_id} 的签发日期/有效期至无法识别，"
                    "不能核验为有效证书"
                )
            if end <= start:
                return None, f"{self.ENTITY} {entry_id} 有效期至早于签发日期，不能核验"

        if action == "撤销核验":
            # 被复核为误核的证书：只有已核验证书才能撤销，撤销后不再覆盖任何班段
            if entry.get("status") != "已核验":
                return None, (
                    f"{self.ENTITY} {entry_id} 当前状态为「{entry.get('status')}」，"
                    "只有已核验证书可以撤销核验"
                )

        return super().run_action(entry_id, action)
