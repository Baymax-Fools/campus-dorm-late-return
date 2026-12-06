"""业务服务层自定义异常体系。"""


class DormSystemError(Exception):
    """宿舍晚归系统业务异常基类。"""

    status_code: int = 400

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code


class ValidationError(DormSystemError):
    """输入参数格式或范围校验失败。"""

    status_code = 400


class AuthenticationError(DormSystemError):
    """身份认证失败。"""

    status_code = 401


class PermissionDeniedError(DormSystemError):
    """角色权限不足或越权操作。"""

    status_code = 403


class NotFoundError(DormSystemError):
    """目标实体不存在。"""

    status_code = 404


class BusinessRuleError(DormSystemError):
    """违反业务规则（如重复登记、非宵禁后时间、越期申诉等）。"""

    status_code = 409
