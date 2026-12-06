"""绯荤粺鍏ㄥ眬閰嶇疆妯″潡銆?""

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "dorm_late_return.db")

# 瀹胯垗闂ㄧ涓庢櫄褰掑垽瀹氳鍒欏父閲?
CURFEW_TIME = "23:00"  # 按学校规定统一为 23:00             # 姣忔棩鏍囧噯闂ㄧ瀹电鏃堕棿锛圚H:MM锛?
SEVERE_LATE_MINUTES = 30          # 瓒呰繃瀹电澶氬皯鍒嗛挓鍒ゅ畾涓轰弗閲嶆櫄褰?
MONTHLY_WARNING_THRESHOLD = 3     # 鍗曟湀杩濈邯鏅氬綊杈惧埌姝ゆ鏁拌Е鍙戠孩鑹查璀?
MAX_APPEAL_DAYS = 7               # 鏅氬綊璁板綍浜х敓鍚庡厑璁稿彂璧风敵璇夌殑鏈€澶уぉ鏁?

# Flask 搴旂敤閰嶇疆
SECRET_KEY = os.environ.get("DORM_SECRET_KEY", "jnu-se-dorm-2026-secret")
HOST = "127.0.0.1"
PORT = 5000
