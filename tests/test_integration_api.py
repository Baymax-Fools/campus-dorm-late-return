"""实验 9（框内实验 10）：多模块联动与 REST API 集成测试套件。"""

import os
import tempfile
import unittest
from datetime import date

from app import create_app


class TestDormSystemIntegrationAPI(unittest.TestCase):
    """覆盖用户、宿舍、晚归登记/报备/申诉与统计看板的端到端 API 集成测试。"""

    def setUp(self) -> None:
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self.app = create_app(db_path=self._tmp.name, seed_demo=True)
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        if os.path.exists(self._tmp.name):
            os.remove(self._tmp.name)

    def _login(self, username: str, password: str) -> dict:
        resp = self.client.post(
            "/api/auth/login",
            json={"username": username, "password": password},
        )
        return resp.get_json()

    def test_it01_student_register_prereport_and_counselor_approval_flow(self) -> None:
        """IT-01: 新生注册绑定寝室 -> 提交提前报备 -> 辅导员审批批准全链路验证。"""
        reg = self.client.post(
            "/api/auth/register",
            json={
                "username": "2024050199",
                "password": "password123",
                "full_name": "集成测试生",
                "dorm_id": 4,
                "phone": "13900009999",
            },
        )
        self.assertEqual(reg.status_code, 201)

        self.assertEqual(self._login("2024050199", "password123")["code"], 0)
        pre = self.client.post(
            "/api/records/pre-report",
            json={
                "record_date": "2026-11-28",
                "return_time": "23:45",
                "reason": "参加学院网络安全攻防演练",
            },
        )
        self.assertEqual(pre.status_code, 201)
        rec_id = pre.get_json()["data"]["id"]

        self.client.post("/api/auth/logout")
        self.assertEqual(self._login("counselor01", "admin123")["code"], 0)
        rev = self.client.post(
            f"/api/records/{rec_id}/review",
            json={"decision": "approve", "comment": "学院活动核实无误，批准报备"},
        )
        self.assertEqual(rev.status_code, 200)
        self.assertEqual(rev.get_json()["data"]["status"], "approved")

    def test_it02_dorm_admin_registers_midnight_late_return_and_triggers_warning(self) -> None:
        """IT-02: 宿管员连续登记跨零点晚归并触发红色预警，统计汇总接口同步更新。"""
        self._login("dorm01", "admin123")
        ym = date.today().strftime("%Y-%m")

        r1 = self.client.post(
            "/api/records/register",
            json={
                "student_username": "2024050101",
                "record_date": f"{ym}-18",
                "return_time": "00:20",
                "reason": "校外兼职归寝过晚",
            },
        )
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r1.get_json()["data"]["record"]["late_minutes"], 80)
        self.assertEqual(r1.get_json()["data"]["warning"]["warning_level"], "yellow")

        r2 = self.client.post(
            "/api/records/register",
            json={
                "student_username": "2024050101",
                "record_date": f"{ym}-19",
                "return_time": "23:35",
                "reason": "未报备晚归",
            },
        )
        self.assertEqual(r2.status_code, 201)
        self.assertTrue(r2.get_json()["data"]["warning"]["is_warning"])
        self.assertEqual(r2.get_json()["data"]["warning"]["warning_level"], "red")

        summary = self.client.get(f"/api/stats/summary?year_month={ym}").get_json()["data"]
        self.assertGreaterEqual(summary["warning_students"], 2)

    def test_it03_rbac_permission_and_unauth_isolation(self) -> None:
        """IT-03: 鉴权与权限隔离（未登录返回 401，普通学生越权登记/审批返回 403）。"""
        self.assertEqual(self.client.get("/api/records").status_code, 401)

        self._login("2024050101", "123456")
        resp1 = self.client.post(
            "/api/records/register",
            json={
                "student_username": "2024050102",
                "record_date": "2026-11-25",
                "return_time": "23:30",
                "reason": "越权登记测试",
            },
        )
        self.assertEqual(resp1.status_code, 403)

        resp2 = self.client.post("/api/records/2/review", json={"decision": "approve"})
        self.assertEqual(resp2.status_code, 403)

    def test_it04_student_appeal_and_manager_revoke_flow(self) -> None:
        """IT-04: 宿管登记 -> 学生 7 日内申诉 -> 宿管复核撤销违纪状态流转验证。"""
        self._login("dorm01", "admin123")
        today_s = date.today().strftime("%Y-%m-%d")
        reg = self.client.post(
            "/api/records/register",
            json={
                "student_username": "2024050102",
                "record_date": today_s,
                "return_time": "23:12",
                "reason": "门禁补登",
            },
        )
        self.assertEqual(reg.status_code, 201)
        rec_id = reg.get_json()["data"]["record"]["id"]

        self.client.post("/api/auth/logout")
        self._login("2024050102", "123456")
        app_resp = self.client.post(
            f"/api/records/{rec_id}/appeal",
            json={"appeal_reason": "门禁读卡器延迟两分钟，监控可查"},
        )
        self.assertEqual(app_resp.status_code, 200)
        self.assertEqual(app_resp.get_json()["data"]["status"], "appealed")

        self.client.post("/api/auth/logout")
        self._login("dorm01", "admin123")
        rev = self.client.post(
            f"/api/records/{rec_id}/review",
            json={"decision": "approve", "comment": "监控核实属实，撤销违纪"},
        )
        self.assertEqual(rev.status_code, 200)
        self.assertEqual(rev.get_json()["data"]["status"], "revoked")

    def test_it05_stats_and_dorm_creation_consistency(self) -> None:
        """IT-05: 新增宿舍楼栋与楼栋统计分布、预警榜单接口数据一致性验证。"""
        self._login("counselor01", "admin123")
        add_d = self.client.post(
            "/api/dorms",
            json={"building": "T4栋", "room_no": "101", "capacity": 4, "manager_name": "赵宿管"},
        )
        self.assertEqual(add_d.status_code, 201)

        buildings = self.client.get("/api/stats/buildings").get_json()["data"]
        self.assertTrue(any(b["building"] == "T4栋" for b in buildings))
        warnings = self.client.get("/api/stats/warnings?limit=5").get_json()["data"]
        self.assertGreaterEqual(len(warnings), 4)
        self.assertEqual(warnings[0]["warning_level"], "red")

    def test_it06_stats_api_rejects_invalid_year_month_issue1(self) -> None:
        """IT-06 (Issue #1 回归测试): 统计接口传入非法月份 2026-13 应返回 HTTP 400。"""
        self._login("counselor01", "admin123")
        r_sum = self.client.get("/api/stats/summary?year_month=2026-13")
        self.assertEqual(r_sum.status_code, 400)
        self.assertIn("月份格式", r_sum.get_json()["message"])

        r_warn = self.client.get("/api/stats/warnings?year_month=invalid")
        self.assertEqual(r_warn.status_code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
