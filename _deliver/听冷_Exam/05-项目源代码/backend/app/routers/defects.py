from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Defect, Page, User
from ..schemas import (
    DefectCreateIn,
    DefectOut,
    DefectTransitionIn,
    DefectUpdateIn,
)
from ..security import require_role

router = APIRouter(prefix="/api/defects", tags=["defects"])

# 缺陷三类角色都可写（修复闭环），删除仅 Lead
DEFECT_WRITERS = ("engineer", "developer", "lead")

# 状态机：open→fixing→pending_regression→closed；待回归可退回 fixing
# 开发：开始修复 / 修复完成；测试（工程师/Lead）：验证通过（关单）/ 回归不通过退回
_TRANSITIONS = {
    "to_fixing": ("open", "fixing"),
    "to_regression": ("fixing", "pending_regression"),
    "to_closed": ("pending_regression", "closed"),
    "back_to_fixing": ("pending_regression", "fixing"),
}
# 兼容历史数据：旧状态 verified 视同 待回归
_LEGACY_SOURCES = {"verified"}


def _out(defect: Defect) -> DefectOut:
    o = DefectOut.model_validate(defect)
    o.page_name = defect.page.name if defect.page else None
    return o


@router.get("", response_model=list[DefectOut])
def list_defects(
    status: str | None = None,
    page_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    q = db.query(Defect).order_by(Defect.id.desc())
    if status:
        q = q.filter(Defect.status == status)
    if page_id:
        q = q.filter(Defect.page_id == page_id)
    return [_out(d) for d in q.all()]


@router.get("/{defect_id}", response_model=DefectOut)
def get_defect(
    defect_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    defect = db.get(Defect, defect_id)
    if defect is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "缺陷不存在")
    return _out(defect)


@router.post("", response_model=DefectOut, status_code=201)
def create_defect(
    body: DefectCreateIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(*DEFECT_WRITERS)),
):
    if body.page_id is not None and db.get(Page, body.page_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "关联页面不存在")
    today = datetime.now().strftime("%Y%m%d")
    count = db.query(Defect).filter(Defect.code.like(f"DEF-{today}-%")).count()
    defect = Defect(
        code=f"DEF-{today}-{count + 1:02d}",
        title=body.title,
        description=body.description,
        page_id=body.page_id,
        diff_result_id=body.diff_result_id,
        severity=body.severity if body.severity in ("severe", "minor") else "minor",
        status="open",
        source="manual",
        created_by=user.id,
    )
    db.add(defect)
    db.commit()
    db.refresh(defect)
    return _out(defect)


@router.patch("/{defect_id}", response_model=DefectOut)
def update_defect(
    defect_id: int,
    body: DefectUpdateIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(*DEFECT_WRITERS)),
):
    defect = db.get(Defect, defect_id)
    if defect is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "缺陷不存在")
    data = body.model_dump(exclude_unset=True)
    if "severity" in data and data["severity"] not in ("severe", "minor"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "severity 仅支持 severe/minor")
    for field, value in data.items():
        setattr(defect, field, value)
    defect.updated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.commit()
    db.refresh(defect)
    return _out(defect)


@router.post("/{defect_id}/transition", response_model=DefectOut)
def transition_defect(
    defect_id: int,
    body: DefectTransitionIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(*DEFECT_WRITERS)),
):
    """状态流转（按角色约束）：修复中=前端开发、验证=测试工程师、关闭=测试 Lead。"""
    defect = db.get(Defect, defect_id)
    if defect is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "缺陷不存在")

    if body.action not in _TRANSITIONS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "action 仅支持 to_fixing / to_regression / to_closed / back_to_fixing",
        )
    src, dst = _TRANSITIONS[body.action]
    if defect.status != src and defect.status not in _LEGACY_SOURCES:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"非法流转：当前状态 {defect.status}，该操作需状态为 {src}",
        )
    # 角色约束：开发侧 = 前端开发/Lead；测试侧 = 测试工程师/Lead
    if body.action in ("to_fixing", "to_regression") and user.role not in (
        "developer",
        "lead",
    ):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "开始修复 / 修复完成 仅限 前端开发 / 测试 Lead",
        )
    if body.action in ("to_closed", "back_to_fixing") and user.role not in (
        "engineer",
        "lead",
    ):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "回归验证（验证通过 / 退回修复）仅限 测试工程师 / 测试 Lead",
        )
    # 修复完成必须填写修复说明；回归不通过必须填写原因
    if body.action == "to_regression" and not (defect.fix_note or body.note):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "修复完成前必须填写修复说明（fix_note）"
        )
    if body.action == "back_to_fixing" and not body.note:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "退回修复必须填写回归不通过的原因"
        )

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if body.note:
        defect.fix_note = body.note
    if body.action == "to_fixing":
        defect.assignee_id = defect.assignee_id or user.id
    elif body.action == "to_regression":
        defect.fixed_at = now
        defect.verified_at = None
    elif body.action == "to_closed":
        defect.verified_at = now
        defect.closed_at = now
    elif body.action == "back_to_fixing":
        defect.fixed_at = None
        defect.verified_at = None
    defect.status = dst
    defect.updated_at = now
    db.commit()
    db.refresh(defect)
    return _out(defect)


@router.delete("/{defect_id}", status_code=204)
def delete_defect(
    defect_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("lead")),
):
    defect = db.get(Defect, defect_id)
    if defect is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "缺陷不存在")
    db.delete(defect)
    db.commit()
