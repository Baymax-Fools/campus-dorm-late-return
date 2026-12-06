"""实验 8（框内实验 9）：核心模块单元测试套件。

覆盖晚归核心模块（LateRecordService）及协作者模块（UserService、DormService）的
正常流程、边界条件、异常分支以及测试驱动开发（TDD）验证用例。
"""

import os
import tempfile
import unittest
from datetime import date

from src.dao.database import DatabaseManager, hash_password
from src.services.dorm_service import DormService
from src.services.exceptions import (
    AuthenticationError,
    BusinessRuleError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from src.services.late_record_service import LateRecordService
from src.services.user_service import UserService


class TestLateRecordModuleUnit(unittest.TestCase):
    """针对核心业务模块 LateRecordService 及其协作者接口的单元测试。"""

    def setUp(self) -> None:
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self.db = DatabaseManager(self._tmp.name)
        self.db.init_schema()
        self.user_svc = UserService(self.db)
        self.dorm_svc = DormService(self.db)
        self.late_svc = LateRecordService(self.db, self.user_svc)

        with self.db.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO users (username, password_hash, full_name, role, phone, status, created_at)
                VALUES ('dorm01', ?, '李宿管', 'dorm_admin', '13800001001', 'active', '2026-11-01 08:00:00')
                """,
                (hash_password("admin123"),),
            )
        self.dorm_admin = self.user_svc.get_user_by_id(1)
        self.dorm = self.dorm_svc.add_dormitory("T1栋", "305", 4, "李宿管")
        self.stu1 = self.user_svc.register_student("2024050101", "123456", "林明轩", self.dorm.id)
        self.stu2 = self.user_svc.register_student("2024050102", "123456", "陈思琪", self.dorm.id)

    def tearDown(self) -> None:
        if os.path.exists(self._tmp.name):
            os.remove(self._tmp.name)

    def test_01_calculate_late_minutes_normal_and_boundary(self) -> None:
        """UT-01: 校验 23:00 宵禁前、刚好 23:00 及 23:18 轻度晚归时长。"""
        self.assertEqual(LateRecordService.calculate_late_minutes("22:55"), 0)
        self.assertEqual(LateRecordService.calculate_late_minutes("23:00"), 0)
        self.assertEqual(LateRecordService.calculate_late_minutes("23:18"), 18)
        self.assertEqual(LateRecordService.classify_severity(18), "mild")

    def test_02_calculate_late_minutes_across_midnight_tdd(self) -> None:
        """UT-02 (TDD): 跨零点 00:15 应计算为晚归 75 分钟并判为严重晚归。"""
        mins = LateRecordService.calculate_late_minutes("00:15")
        self.assertEqual(mins, 75)
        self.assertEqual(LateRecordService.classify_severity(mins), "severe")
        self.assertEqual(LateRecordService.calculate_late_minutes("00:00"), 60)

    def test_03_invalid_time_and_date_format_raises_validation_error(self) -> None:
        """UT-03: 非法时间（25:99）和非法日期（2026-02-30）抛出 ValidationError。"""
        with self.assertRaises(ValidationError):
            LateRecordService.calculate_late_minutes("25:99")
        with self.assertRaises(ValidationError):
            LateRecordService.validate_date_str("2026-02-30")

    def test_04_register_late_return_success(self) -> None:
        """UT-04: 宿管员正常登记学生晚归，状态为 recorded 且时长等级准确。"""
        rec = self.late_svc.register_late_return(
            student_id=self.stu1.id,
            record_date="2026-11-10",
            return_time="23:45",
            reason="校外聚餐延误归寝",
            operator_id=self.dorm_admin.id,
        )
        self.assertEqual(rec.status, "recorded")
        self.assertEqual(rec.late_minutes, 45)
        self.assertEqual(rec.severity, "severe")
        self.assertEqual(rec.building, "T1栋")

    def test_05_register_unreturned_record(self) -> None:
        """UT-05: 登记彻夜未归记录自动标记为 unreturned 且时长 420 分钟。"""
        rec = self.late_svc.register_late_return(
            student_id=self.stu1.id,
            record_date="2026-11-11",
            return_time="",
            reason="查寝不在且未联系上",
            operator_id=self.dorm_admin.id,
            is_unreturned=True,
        )
        self.assertEqual(rec.record_type, "unreturned")
        self.assertEqual(rec.severity, "unreturned")
        self.assertEqual(rec.late_minutes, 420)

    def test_06_register_fails_before_curfew(self) -> None:
        """UT-06: 归寝时间 22:45 未超过宵禁时间，拒绝登记晚归。"""
        with self.assertRaisesRegex(BusinessRuleError, "未超过门禁宵禁时间"):
            self.late_svc.register_late_return(
                self.stu1.id, "2026-11-12", "22:45", "早归测试", self.dorm_admin.id
            )

    def test_07_register_fails_duplicate_same_date(self) -> None:
        """UT-07: 同一学生同一日期重复登记晚归抛出 BusinessRuleError。"""
        self.late_svc.register_late_return(
            self.stu1.id, "2026-11-12", "23:20", "第一次登记", self.dorm_admin.id
        )
        with self.assertRaisesRegex(BusinessRuleError, "请勿重复登记"):
            self.late_svc.register_late_return(
                self.stu1.id, "2026-11-12", "23:50", "重复登记", self.dorm_admin.id
            )

    def test_08_register_fails_when_student_acts_as_operator(self) -> None:
        """UT-08: 普通学生尝试充当登记操作员抛出 PermissionDeniedError。"""
        with self.assertRaises(PermissionDeniedError):
            self.late_svc.register_late_return(
                self.stu2.id, "2026-11-12", "23:20", "越权登记", self.stu1.id
            )

    def test_09_pre_report_and_approve_not_counted_as_violation(self) -> None:
        """UT-09 (TDD): 学生提前报备获批后状态为 approved，且不计入月度违纪。"""
        rec = self.late_svc.submit_pre_report(
            self.stu1.id, "2026-11-15", "23:40", "在实验室调试课程设计代码"
        )
        self.assertEqual(rec.status, "pending")
        reviewed = self.late_svc.review_record(
            rec.id, "approve", self.dorm_admin.id, "核实属实，批准报备"
        )
        self.assertEqual(reviewed.status, "approved")
        warn = self.late_svc.get_student_monthly_warning(self.stu1.id, "2026-11")
        self.assertEqual(warn["violation_count"], 0)

    def test_10_pre_report_rejected_counts_as_violation(self) -> None:
        """UT-10: 提前报备被驳回后状态为 rejected，计入当月违纪次数。"""
        rec = self.late_svc.submit_pre_report(
            self.stu1.id, "2026-11-16", "00:30", "校外看午夜电影"
        )
        reviewed = self.late_svc.review_record(
            rec.id, "reject", self.dorm_admin.id, "娱乐理由不予批准"
        )
        self.assertEqual(reviewed.status, "rejected")
        warn = self.late_svc.get_student_monthly_warning(self.stu1.id, "2026-11")
        self.assertEqual(warn["violation_count"], 1)

    def test_11_review_already_finalized_record_blocked(self) -> None:
        """UT-11: 已审批终结的记录禁止重复审批覆盖状态。"""
        rec = self.late_svc.submit_pre_report(
            self.stu1.id, "2026-11-17", "23:30", "学院晚会排练延迟"
        )
        self.late_svc.review_record(rec.id, "approve", self.dorm_admin.id)
        with self.assertRaisesRegex(BusinessRuleError, "不支持重复审批"):
            self.late_svc.review_record(rec.id, "reject", self.dorm_admin.id)

    def test_12_appeal_within_7_days_and_revoke(self) -> None:
        """UT-12: 7 日内提交申诉并审批通过后记录撤销（revoked），违纪计数清零。"""
        rec = self.late_svc.register_late_return(
            self.stu1.id, "2026-11-18", "23:10", "刷卡门禁异常补登", self.dorm_admin.id
        )
        appealed = self.late_svc.submit_appeal(
            rec.id, self.stu1.id, "实为22:58回寝，校园卡延迟刷卡", current_date=date(2026, 11, 20)
        )
        self.assertEqual(appealed.status, "appealed")
        revoked = self.late_svc.review_record(
            rec.id, "approve", self.dorm_admin.id, "监控核实无误，撤销记录"
        )
        self.assertEqual(revoked.status, "revoked")
        self.assertEqual(self.late_svc.get_student_monthly_warning(self.stu1.id, "2026-11")["violation_count"], 0)

    def test_13_appeal_expired_or_other_student_rejected(self) -> None:
        """UT-13: 超过 7 天申诉期或他人越权申诉均被拦截。"""
        rec = self.late_svc.register_late_return(
            self.stu1.id, "2026-11-01", "23:20", "无故晚归", self.dorm_admin.id
        )
        with self.assertRaises(PermissionDeniedError):
            self.late_svc.submit_appeal(rec.id, self.stu2.id, "代他人申诉理由", current_date=date(2026, 11, 2))
        with self.assertRaisesRegex(BusinessRuleError, "超过申诉有效期"):
            self.late_svc.submit_appeal(rec.id, self.stu1.id, "超期申诉理由说明", current_date=date(2026, 11, 12))

    def test_14_monthly_warning_threshold_yellow_and_red(self) -> None:
        """UT-14 (TDD): 单月违纪 2 次触发黄色提醒，达到 3 次触发红色预警。"""
        self.late_svc.register_late_return(self.stu1.id, "2026-11-02", "23:15", "第一次晚归", self.dorm_admin.id)
        self.late_svc.register_late_return(self.stu1.id, "2026-11-05", "23:25", "第二次晚归", self.dorm_admin.id)
        w2 = self.late_svc.get_student_monthly_warning(self.stu1.id, "2026-11")
        self.assertEqual(w2["warning_level"], "yellow")
        self.assertFalse(w2["is_warning"])

        self.late_svc.register_late_return(self.stu1.id, "2026-11-09", "00:10", "第三次晚归", self.dorm_admin.id)
        w3 = self.late_svc.get_student_monthly_warning(self.stu1.id, "2026-11")
        self.assertEqual(w3["warning_level"], "red")
        self.assertTrue(w3["is_warning"])

    def test_15_user_auth_and_not_found_guards(self) -> None:
        """UT-15: 校验密码错误、账号冻结禁止报备及记录不存在异常。"""
        with self.assertRaises(AuthenticationError):
            self.user_svc.authenticate("2024050101", "wrongpwd")
        self.user_svc.set_user_status(self.stu2.id, "frozen")
        with self.assertRaisesRegex(BusinessRuleError, "已冻结"):
            self.late_svc.submit_pre_report(self.stu2.id, "2026-11-20", "23:30", "冻结账号测试")
        with self.assertRaises(NotFoundError):
            self.late_svc.review_record(99999, "approve", self.dorm_admin.id)

    def test_16_list_records_multi_filters_and_input_guards(self) -> None:
        """UT-16: 多条件查询晚归记录及短理由/无效审批参数校验。"""
        self.late_svc.register_late_return(self.stu1.id, "2026-11-21", "23:25", "自习延误", self.dorm_admin.id)
        recs = self.late_svc.list_records(
            student_id=self.stu1.id, building="T1栋", status="recorded", year_month="2026-11"
        )
        self.assertEqual(len(recs), 1)
        with self.assertRaises(ValidationError):
            self.late_svc.submit_pre_report(self.stu1.id, "2026-11-22", "23:30", "短")
        with self.assertRaises(BusinessRuleError):
            self.late_svc.submit_pre_report(self.stu1.id, "2026-11-22", "22:30", "未超过宵禁时间报备")
        with self.assertRaises(ValidationError):
            self.late_svc.review_record(recs[0].id, "invalid_cmd", self.dorm_admin.id)
        with self.assertRaises(ValidationError):
            self.late_svc.submit_appeal(recs[0].id, self.stu1.id, "太短")

    def test_17_dorm_service_lifecycle_and_capacity_guard(self) -> None:
        """UT-17: 宿舍模块新增、查询、容量下限校验及重复房间拦截。"""
        d2 = self.dorm_svc.add_dormitory("T2栋", "201", 4, "张宿管")
        self.assertEqual(self.dorm_svc.get_dorm_by_id(d2.id).room_no, "201")
        self.assertIn("T2栋", self.dorm_svc.list_buildings())
        self.assertEqual(len(self.dorm_svc.list_dormitories("T2栋")), 1)
        updated = self.dorm_svc.update_dormitory(d2.id, capacity=6, manager_name="王宿管", status="active")
        self.assertEqual(updated.capacity, 6)
        with self.assertRaises(BusinessRuleError):
            self.dorm_svc.add_dormitory("T2栋", "201", 4, "张宿管")
        with self.assertRaises(ValidationError):
            self.dorm_svc.update_dormitory(self.dorm.id, capacity=1)

    def test_18_monthly_warning_rejects_invalid_year_month_tdd(self) -> None:
        """UT-18 (TDD Bug 修复验证): 查询月度预警时传入非法月份（如 2026-13）应抛出 ValidationError。"""
        with self.assertRaisesRegex(ValidationError, "月份格式"):
            self.late_svc.get_student_monthly_warning(self.stu1.id, "2026-13")
        with self.assertRaisesRegex(ValidationError, "月份格式"):
            self.late_svc.get_student_monthly_warning(self.stu1.id, "2026/11")


if __name__ == "__main__":
    unittest.main(verbosity=2)
