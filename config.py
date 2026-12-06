"""系统全局配置模块。"""

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "dorm_late_return.db")

# 宿舍门禁与晚归判定规则常量
CURFEW_TIME = "23:00"             # 每日标准门禁宵禁时间（HH:MM）
SEVERE_LATE_MINUTES = 30          # 超过宵禁多少分钟判定为严重晚归
MONTHLY_WARNING_THRESHOLD = 3     # 单月违纪晚归达到此次数触发红色预警
MAX_APPEAL_DAYS = 7               # 晚归记录产生后允许发起申诉的最大天数

# Flask 应用配置
SECRET_KEY = os.environ.get("DORM_SECRET_KEY", "jnu-se-dorm-2026-secret")
HOST = "127.0.0.1"
PORT = 5000
