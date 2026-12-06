"""领域实体类定义。

面向对象类结构设计：
- User 为用户抽象基类，Student、DormAdmin、Counselor 继承自 User（继承/泛化关系）；
- Dormitory 表示宿舍楼栋与房间实体；
- LateRecord 关联 Student 与 Dormitory，完整描述一次晚归登记或提前报备的生命周期。
"""

from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


@dataclass
class User:
    """系统用户基类。"""

    id: Optional[int]
    username: str
    full_name: str
    role: str
    phone: str = ""
    status: str = "active"
    created_at: str = ""

    def is_manager(self) -> bool:
        """判断用户是否为宿管员或辅导员等管理角色。"""
        return self.role in ("dorm_admin", "counselor")

    def to_dict(self) -> Dict[str, Any]:
        """转换为可 JSON 序列化的字典。"""
        return asdict(self)


@dataclass
class Student(User):
    """在校学生实体类，继承自 User。"""

    dorm_id: Optional[int] = None
    building: str = ""
    room_no: str = ""
    college: str = "网络空间安全学院"

    def __post_init__(self) -> None:
        self.role = "student"


@dataclass
class DormAdmin(User):
    """宿舍管理员实体类，继承自 User。"""

    managed_building: str = "全楼栋"

    def __post_init__(self) -> None:
        self.role = "dorm_admin"


@dataclass
class Counselor(User):
    """学院辅导员实体类，继承自 User。"""

    college: str = "网络空间安全学院"

    def __post_init__(self) -> None:
        self.role = "counselor"


@dataclass
class Dormitory:
    """宿舍房间档案实体类。"""

    id: Optional[int]
    building: str
    room_no: str
    capacity: int
    occupied: int
    manager_name: str
    status: str = "active"

    def has_vacancy(self) -> bool:
        """判断宿舍当前是否仍有空床位。"""
        return self.status == "active" and self.occupied < self.capacity

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典。"""
        return asdict(self)


@dataclass
class LateRecord:
    """晚归登记 / 提前报备记录实体类。"""

    id: Optional[int]
    student_id: int
    dorm_id: int
    record_date: str
    return_time: str
    late_minutes: int
    severity: str
    record_type: str
    reason: str
    status: str
    operator_id: int
    review_comment: str = ""
    created_at: str = ""
    student_username: str = ""
    student_name: str = ""
    building: str = ""
    room_no: str = ""
    operator_name: str = ""

    def counts_as_violation(self) -> bool:
        """判断该条记录是否计入月度违纪晚归预警次数。"""
        return self.status in ("recorded", "rejected", "appealed")

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典。"""
        return asdict(self)
