import time

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..schemas import LoginIn, LoginOut, UserOut
from ..security import create_access_token, get_current_user, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

# 登录防爆破：15 分钟窗口内 5 次失败锁定（进程内计数）
_FAIL_WINDOW_SECONDS = 15 * 60
_FAIL_LIMIT = 5
_failed: dict[str, list[float]] = {}


def _register_failure(key: str, now: float) -> None:
    bucket = [t for t in _failed.get(key, []) if now - t < _FAIL_WINDOW_SECONDS]
    bucket.append(now)
    _failed[key] = bucket
    if len(bucket) >= _FAIL_LIMIT:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "失败次数过多，请 15 分钟后再试",
        )


@router.post("/login", response_model=LoginOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    key = body.username.strip().lower()
    now = time.time()
    user = db.query(User).filter(User.username == body.username.strip()).first()
    if user is None:
        _register_failure(key, now)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "用户名或密码错误")
    if not verify_password(body.password, user.password_hash):
        _register_failure(key, now)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "用户名或密码错误")
    _failed.pop(key, None)
    return LoginOut(access_token=create_access_token(user), user=UserOut.of(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut.of(user)
