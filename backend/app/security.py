import hashlib
import os

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import User

bearer = HTTPBearer(auto_error=False)

ROLE_LABELS = {
    "engineer": "测试工程师",
    "developer": "前端开发",
    "lead": "测试 Lead",
}

# 可进行配置/执行/审核类写操作的角色
WRITERS = ("engineer",)
# 缺陷可由三类角色流转（修复闭环）
DEFECT_WRITERS = ("engineer", "developer", "lead")
# 仅测试 Lead：删除、报告导出
LEAD_ONLY = ("lead",)
ALL_ROLES = ("engineer", "developer", "lead")


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or os.urandom(8).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 60000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, _ = stored.split("$", 1)
    except ValueError:
        return False
    return hash_password(password, salt) == stored


def create_access_token(user: User) -> str:
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登录已过期，请重新登录")
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "无效凭证")


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "未登录")
    payload = decode_token(credentials.credentials)
    user = db.get(User, int(payload.get("sub", 0)))
    if user is None or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "用户不存在或已禁用")
    return user


def get_current_user_flexible(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    token: str = "",
    db: Session = Depends(get_db),
) -> User:
    """Header 优先，?token= 查询参数兜底——用于 <a> 下载链接 / <img> 等无法带 Header 的场景。"""
    if credentials is not None:
        payload = decode_token(credentials.credentials)
    elif token:
        payload = decode_token(token)
    else:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "未登录")
    user = db.get(User, int(payload.get("sub", 0)))
    if user is None or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "用户不存在或已禁用")
    return user


def require_role(*roles):
    """角色门禁：所有写端点必须挂载。"""

    def _checker(user: User = Depends(get_current_user)) -> User:
        if roles and user.role not in roles:
            labels = "、".join(ROLE_LABELS.get(r, r) for r in roles)
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, f"无权限：该操作仅限 {labels}"
            )
        return user

    return _checker


def require_role_flexible(*roles):
    """角色门禁 + Header/?token= 双通道鉴权。

    与 :func:`require_role` 的角色校验完全一致，区别仅在于凭证来源：
    先读 ``Authorization`` 头，缺失时回退到 ``?token=`` 查询参数。
    用于录制器这类「响应里要回二进制/图片、客户端可能只能走 <img>」的端点。
    """

    def _checker(user: User = Depends(get_current_user_flexible)) -> User:
        if roles and user.role not in roles:
            labels = "、".join(ROLE_LABELS.get(r, r) for r in roles)
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, f"无权限：该操作仅限 {labels}"
            )
        return user

    return _checker
