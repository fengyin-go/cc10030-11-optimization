"""船员证书覆盖区间与排班交接的端到端业务测试。

场景（题目主链路）：
1. 同一船员旧证 15 日 12:00 到期，新证当日接续；值班员已排 08:00-16:00 换班。
2. 旧证只覆盖到中午，不能错误覆盖全天岗位；先把覆盖到中午的回执送交船长，
   办理上午交接。
3. 新证核验通过后继续原申请；若上午仍待整班授权，核对接手人后完成整班交接。
4. 船长可核对上午能否单独交接、下午最早何时接续；已交接班段可凭原凭据复查。
5. 新证先支持一笔尚未开始的下午交接，再撤销该证：该班不能再凭撤销前回执交接；
   上午已完成的交接仍可对旧证复查。
"""
from __future__ import annotations

from app.services.crew_cert import CrewCertService
from app.services.crew_shift import CrewShiftService
from app.services.handover import (
    create_handover,
    get_receipt,
    issue_receipt,
    list_handovers,
    list_receipts,
)
from app.store import store


CREW = "交接测试船员甲"
POSITION = "大副"
DAY = "2026-11-15"
SHIFT_START = f"{DAY} 08:00"
SHIFT_END = f"{DAY} 16:00"


def _reset_crew_rows() -> None:
    """清掉同名历史数据，保证测试可重复执行。"""
    for table in ("crew_cert", "crew_shift", "shift_receipt", "shift_handover"):
        store.rows(table)[:] = [
            row for row in store.rows(table)
            if str(row.get("船员姓名", "")) != CREW
            and str(row.get("crew_name", "")) != CREW
        ]


def _make_cert(svc: CrewCertService, number: str, start: str, end: str, position: str = POSITION):
    entry, missing = svc.create_entry({
        "船员姓名": CREW,
        "证书类型": position,
        "证书编号": number,
        "适用岗位": position,
        "签发机构": "海事局测试点",
        "签发日期": start,
        "有效期至": end,
        "下次复审": "2027-11-15",
    })
    assert entry is not None, f"证书登记失败: {missing}"
    return entry


def _make_shift(svc: CrewShiftService) -> int:
    entry, missing = svc.create_entry({
        "船员姓名": CREW,
        "岗位": POSITION,
        "上船日期": DAY,
        "下船日期": DAY,
        "上班时刻": SHIFT_START,
        "下班时刻": SHIFT_END,
    })
    assert entry is not None, f"排班登记失败: {missing}"
    return int(entry["id"])


class TestCertIntervalCoverage:
    """优化点1：有效期跨过交接点时，按实际覆盖区间判断，不覆盖全天。"""

    def test_old_cert_only_covers_morning(self):
        _reset_crew_rows()
        cert_svc = CrewCertService()
        old_cert = _make_cert(cert_svc, "OLD-1", "2025-11-01", f"{DAY} 12:00")
        cert_svc.run_action(old_cert["id"], "核验证书")

        shift_svc = CrewShiftService()
        shift_id = _make_shift(shift_svc)
        receipt, msg = issue_receipt(shift_id)
        assert receipt is not None, msg

        # 全天没有被完整覆盖：缺口恰好是 12:00-16:00
        assert receipt["fully_covered"] is False
        assert len(receipt["gaps"]) == 1
        assert receipt["gaps"][0]["start"] == f"{DAY} 12:00"
        assert receipt["gaps"][0]["end"] == f"{DAY} 16:00"

        # 上午班段可交接，下午班段不可交接
        am = next(seg for seg in receipt["segments"] if seg["code"] == "AM")
        pm = next(seg for seg in receipt["segments"] if seg["code"] == "PM")
        full = next(seg for seg in receipt["segments"] if seg["code"] == "FULL")
        assert am["covered"] is True
        assert pm["covered"] is False
        assert full["covered"] is False

        # 旧证到期边界精确到 12:00，覆盖区间不越界到下午
        assert am["covered_ranges"][0]["end"] == f"{DAY} 12:00"

    def test_confirm_full_shift_rejected_without_full_coverage(self):
        _reset_crew_rows()
        cert_svc = CrewCertService()
        old_cert = _make_cert(cert_svc, "OLD-2", "2025-11-01", f"{DAY} 12:00")
        cert_svc.run_action(old_cert["id"], "核验证书")

        shift_svc = CrewShiftService()
        shift_id = _make_shift(shift_svc)
        result, msg = shift_svc.run_action(shift_id, "确认排班")
        assert result is None, f"下午无证书覆盖时不应确认整班: {msg}"
        assert "没有有效证书覆盖" in msg

    def test_new_cert_connects_same_day_and_full_coverage(self):
        _reset_crew_rows()
        cert_svc = CrewCertService()
        old_cert = _make_cert(cert_svc, "OLD-3", "2025-11-01", f"{DAY} 12:00")
        new_cert = _make_cert(cert_svc, "NEW-3", f"{DAY} 12:00", "2027-11-15")
        cert_svc.run_action(old_cert["id"], "核验证书")

        shift_svc = CrewShiftService()
        shift_id = _make_shift(shift_svc)

        # 新证未核验前仍有下午缺口
        receipt_before, _ = issue_receipt(shift_id)
        assert receipt_before["fully_covered"] is False

        # 证书核验与换班交接并发：新证通过后继续原申请
        cert_svc.run_action(new_cert["id"], "核验证书")
        receipt_after, msg = issue_receipt(shift_id)
        assert receipt_after is not None, msg
        assert receipt_after["fully_covered"] is True
        # 两段证据无缝拼接成一段连续覆盖，证据清单仍保留新旧两张证书
        ranges = receipt_after["covered_ranges"]
        assert len(ranges) == 1
        assert ranges[0]["start"] == f"{DAY} 08:00"
        assert ranges[0]["end"] == f"{DAY} 16:00"
        assert {item["证书编号"] for item in receipt_after["evidence"]} == {"OLD-3", "NEW-3"}

        # 此时正式确认应通过，并自动签发回执
        result, confirm_msg = shift_svc.run_action(shift_id, "确认排班")
        assert result is not None, confirm_msg
        assert "核验回执" in confirm_msg

    def test_position_mismatch_not_counted_as_evidence(self):
        _reset_crew_rows()
        cert_svc = CrewCertService()
        other = _make_cert(
            cert_svc, "OTHER-POS", "2025-11-01", "2027-11-15", position="轮机长")
        cert_svc.run_action(other["id"], "核验证书")

        shift_svc = CrewShiftService()
        shift_id = _make_shift(shift_svc)
        receipt, _ = issue_receipt(shift_id)
        # 岗位不一致的证书不能作为大副岗位的证据
        assert receipt["fully_covered"] is False
        assert receipt["evidence"] == []


class TestHandoverByReceipt:
    """优化点2：交接入口关联回执，按班段交接，整班须核对接手人。"""

    def test_morning_handover_before_new_cert(self):
        _reset_crew_rows()
        cert_svc = CrewCertService()
        old_cert = _make_cert(cert_svc, "OLD-4", "2025-11-01", f"{DAY} 12:00")
        cert_svc.run_action(old_cert["id"], "核验证书")

        shift_svc = CrewShiftService()
        shift_id = _make_shift(shift_svc)
        receipt, msg = issue_receipt(shift_id)
        assert receipt is not None, msg

        # 上午可单独交接
        handover, hmsg = create_handover(receipt["id"], "上午", receiver="")
        assert handover is not None, hmsg
        assert handover["status"] == "已交接"
        # 证据快照固化为旧证
        assert [item["cert_id"] for item in handover["evidence_snapshot"]] == [old_cert["id"]]

        # 下午此时不能交接
        pm_handover, pm_msg = create_handover(receipt["id"], "下午")
        assert pm_handover is None
        assert "没有有效证书覆盖" in pm_msg

        # 上午交接幂等：不能重复办理
        again, again_msg = create_handover(receipt["id"], "上午")
        assert again is None
        assert "已凭回执" in again_msg

    def test_full_shift_requires_receiver_coverage(self):
        _reset_crew_rows()
        cert_svc = CrewCertService()
        old_cert = _make_cert(cert_svc, "OLD-5", "2025-11-01", f"{DAY} 12:00")
        new_cert = _make_cert(cert_svc, "NEW-5", f"{DAY} 12:00", "2027-11-15")
        cert_svc.run_action(old_cert["id"], "核验证书")
        cert_svc.run_action(new_cert["id"], "核验证书")

        shift_svc = CrewShiftService()
        shift_id = _make_shift(shift_svc)
        receipt, _ = issue_receipt(shift_id)
        assert receipt["fully_covered"] is True

        # 整班交接不填接手人 → 拒绝
        no_receiver, msg = create_handover(receipt["id"], "整班")
        assert no_receiver is None and "接手人" in msg

        # 接手人没有任何证书 → 拒绝
        bad, bad_msg = create_handover(receipt["id"], "整班", receiver="无证书船员")
        assert bad is None and "接手人" in bad_msg

        # 给接手人发一张同岗位、覆盖全天的证
        receiver = "接手船员乙"
        rec_cert, _ = cert_svc.create_entry({
            "船员姓名": receiver, "证书类型": POSITION, "证书编号": "REC-5",
            "适用岗位": POSITION, "签发机构": "海事局测试点",
            "签发日期": "2025-11-01", "有效期至": "2027-11-15",
        })
        cert_svc.run_action(rec_cert["id"], "核验证书")
        ok, ok_msg = create_handover(receipt["id"], "整班", receiver=receiver)
        assert ok is not None, ok_msg
        assert ok["receiver"] == receiver

    def test_captain_can_query_segments_and_connect_time(self):
        _reset_crew_rows()
        cert_svc = CrewCertService()
        old_cert = _make_cert(cert_svc, "OLD-6", "2025-11-01", f"{DAY} 12:00")
        cert_svc.run_action(old_cert["id"], "核验证书")
        new_cert = _make_cert(cert_svc, "NEW-6", f"{DAY} 13:00", "2027-11-15")
        # 新证暂未核验

        shift_svc = CrewShiftService()
        shift_id = _make_shift(shift_svc)
        receipt, _ = issue_receipt(shift_id)

        # 船长核对：上午可单独交接；下午缺口、且暂无接续时刻
        detail = get_receipt(receipt["id"])
        am = next(seg for seg in detail["segments"] if seg["code"] == "AM")
        pm = next(seg for seg in detail["segments"] if seg["code"] == "PM")
        assert am["covered"] is True
        assert pm["covered"] is False
        assert pm["next_cover_start"] == ""

        # 新证 13:00 生效并核验后，下午 12:00-13:00 仍有缺口，班段不能正式交接，
        # 但回执给出下午最早可接续时刻 13:00，船长可据此安排接续
        cert_svc.run_action(new_cert["id"], "核验证书")
        detail = get_receipt(receipt["id"])
        pm = next(seg for seg in detail["segments"] if seg["code"] == "PM")
        assert pm["covered"] is False
        assert pm["next_cover_start"] == f"{DAY} 13:00"
        assert pm["gaps"][0]["start"] == f"{DAY} 12:00"
        assert pm["gaps"][0]["end"] == f"{DAY} 13:00"

        # 缺口时段不能凭回执交接
        pm_handover, pm_msg = create_handover(receipt["id"], "下午")
        assert pm_handover is None
        assert "没有有效证书覆盖" in pm_msg


class TestCertRevocation:
    """优化点3：误核证书可撤销，撤销后未办班段失效，已办班段保留原凭据。"""

    def test_revoked_cert_blocks_pending_afternoon_handover(self):
        _reset_crew_rows()
        cert_svc = CrewCertService()
        new_cert = _make_cert(cert_svc, "NEW-7", f"{DAY} 12:00", "2027-11-15")
        cert_svc.run_action(new_cert["id"], "核验证书")

        shift_svc = CrewShiftService()
        shift_id = _make_shift(shift_svc)
        receipt, _ = issue_receipt(shift_id)
        pm = next(seg for seg in receipt["segments"] if seg["code"] == "PM")
        assert pm["covered"] is True

        # 先支持一笔尚未开始的下午交接（回执有效，先不办理），随后撤销证书
        revoked, revoke_msg = cert_svc.run_action(new_cert["id"], "撤销核验")
        assert revoked is not None, revoke_msg
        assert revoked["status"] == "已撤销"

        # 回执实时重算：下午失去覆盖
        detail = get_receipt(receipt["id"])
        pm = next(seg for seg in detail["segments"] if seg["code"] == "PM")
        assert pm["covered"] is False

        # 不能再凭撤销前的回执交接下午
        handover, hmsg = create_handover(receipt["id"], "下午")
        assert handover is None
        assert "没有有效证书覆盖" in hmsg

        # 非已核验证书不能重复撤销
        again, again_msg = cert_svc.run_action(new_cert["id"], "撤销核验")
        assert again is None and "只有已核验证书" in again_msg

    def test_completed_morning_handover_survives_revocation(self):
        _reset_crew_rows()
        cert_svc = CrewCertService()
        old_cert = _make_cert(cert_svc, "OLD-8", "2025-11-01", f"{DAY} 12:00")
        new_cert = _make_cert(cert_svc, "NEW-8", f"{DAY} 12:00", "2027-11-15")
        cert_svc.run_action(old_cert["id"], "核验证书")
        cert_svc.run_action(new_cert["id"], "核验证书")

        shift_svc = CrewShiftService()
        shift_id = _make_shift(shift_svc)
        receipt, _ = issue_receipt(shift_id)

        # 上午交接先完成
        morning, mmsg = create_handover(receipt["id"], "上午")
        assert morning is not None, mmsg

        # 复核发现新证误核并撤销（旧证仍有效到中午）
        cert_svc.run_action(new_cert["id"], "撤销核验")

        # 已完成的上午交接仍在，且证据快照指向旧证，可复查
        handovers = list_handovers(shift_id=shift_id)
        assert len(handovers) == 1
        assert handovers[0]["segment_label"] == "上午"
        snapshot = handovers[0]["evidence_snapshot"]
        assert [item["cert_id"] for item in snapshot] == [old_cert["id"]]

        # 下午交接因新证撤销而被拦截
        pm, pm_msg = create_handover(receipt["id"], "下午")
        assert pm is None
        assert "没有有效证书覆盖" in pm_msg

        # 回执列表仍可查到，并如实反映当前缺口
        receipts = list_receipts(shift_id=shift_id)
        assert receipts[0]["fully_covered"] is False

    def test_revoking_old_cert_keeps_morning_record_but_flags_receipt(self):
        _reset_crew_rows()
        cert_svc = CrewCertService()
        old_cert = _make_cert(cert_svc, "OLD-9", "2025-11-01", f"{DAY} 12:00")
        cert_svc.run_action(old_cert["id"], "核验证书")

        shift_svc = CrewShiftService()
        shift_id = _make_shift(shift_svc)
        receipt, _ = issue_receipt(shift_id)
        morning, _ = create_handover(receipt["id"], "上午")
        assert morning is not None

        # 旧证也被复核为误核并撤销
        cert_svc.run_action(old_cert["id"], "撤销核验")

        # 历史交接记录不删除，快照保留原凭据
        handovers = list_handovers(receipt_id=receipt["id"])
        assert len(handovers) == 1
        assert handovers[0]["evidence_snapshot"][0]["证书编号"] == "OLD-9"

        # 回执当前状态显示已无有效证据
        detail = get_receipt(receipt["id"])
        assert detail["fully_covered"] is False
        assert detail["evidence"] == []
