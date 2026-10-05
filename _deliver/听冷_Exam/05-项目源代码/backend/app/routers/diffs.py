import os
import shutil
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Defect, DiffResult, Page, Screenshot, TestRun, User
from ..schemas import DiffOut, DiffReviewIn
from ..security import require_role

router = APIRouter(prefix="/api/diffs", tags=["diffs"])

# 审核：测试工程师 / 测试 Lead（设计稿按钮：接受为新基线 / 标记缺陷 / 忽略）
REVIEWERS = ("engineer", "lead")


def _out(diff: DiffResult) -> DiffOut:
    o = DiffOut.model_validate(diff)
    o.case_name = diff.page.name if diff.page else None
    if diff.run is not None:
        o.run_code = diff.run.code
        o.browser = diff.run.browser
        o.viewport_width = diff.run.viewport_width
        o.viewport_height = diff.run.viewport_height
    return o


@router.get("")
def list_diffs(
    status: str | None = None,
    page_id: int | None = Query(None, alias="pageId"),
    browser: str | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = Query(20, alias="pageSize"),
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    """差异列表：DB 级筛选 + 分页（大数据量下避免全量加载）。"""
    q = (
        db.query(DiffResult)
        .join(TestRun, DiffResult.run_id == TestRun.id)
        .join(Page, DiffResult.page_id == Page.id)
    )
    if status:
        q = q.filter(DiffResult.status == status)
    if page_id:
        q = q.filter(DiffResult.page_id == page_id)
    if browser:
        q = q.filter(TestRun.browser == browser)
    if keyword and keyword.strip():
        kw = keyword.strip()
        q = q.filter(TestRun.code.contains(kw) | Page.name.contains(kw) | Page.code.contains(kw))
    total = q.count()
    items = (
        q.order_by(DiffResult.id.desc())
        .offset((max(1, page) - 1) * page_size)
        .limit(min(page_size, 100))
        .all()
    )
    return {
        "total": total,
        "page": max(1, page),
        "pageSize": min(page_size, 100),
        "items": [_out(d) for d in items],
    }


@router.get("/{diff_id}", response_model=DiffOut)
def get_diff(
    diff_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    diff = db.get(DiffResult, diff_id)
    if diff is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "对比结果不存在")
    return _out(diff)


def _latest_run_screenshot(db: Session, page_id: int, kind: str) -> Screenshot | None:
    return (
        db.query(Screenshot)
        .join(TestRun, Screenshot.run_id == TestRun.id)
        .filter(TestRun.page_id == page_id, Screenshot.kind == kind)
        .order_by(Screenshot.id.desc())
        .first()
    )


@router.post("/{diff_id}/review", response_model=DiffOut)
def review_diff(
    diff_id: int,
    body: DiffReviewIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(*REVIEWERS)),
):
    """差异审核三态：接受为新基线 / 标记为缺陷 / 忽略。"""
    diff = db.get(DiffResult, diff_id)
    if diff is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "对比结果不存在")
    if diff.status != "pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"该差异已审核（当前状态 {diff.status}），不能重复审核",
        )

    if body.action == "accepted":
        # 接受为新基线：以最近一次 current 截图覆盖基线文件
        current = _latest_run_screenshot(db, diff.page_id, "current")
        if current is None or not os.path.exists(current.file_path):
            raise HTTPException(status.HTTP_409_CONFLICT, "找不到当前截图，无法更新基线")
        baseline_path = os.path.join(os.path.dirname(current.file_path), "baseline.png")
        shutil.copyfile(current.file_path, baseline_path)
        db.add(
            Screenshot(run_id=diff.run_id, kind="baseline", file_path=baseline_path)
        )
        diff.status = "accepted"
    elif body.action == "defect":
        page = db.get(Page, diff.page_id)
        regions = diff.regions or []
        top = regions[0] if regions else {}
        level_desc = {"pixel": "像素级", "layout": "布局级", "content": "内容级"}
        region_desc = "、".join(
            f"{level_desc.get(r.get('level', 'pixel'))}差异({r.get('description', '')})"
            for r in regions[:3]
        ) or "截图差异"
        today = datetime.now().strftime("%Y%m%d")
        count = db.query(Defect).filter(Defect.code.like(f"DEF-{today}-%")).count()
        defect = Defect(
            code=f"DEF-{today}-{count + 1:02d}",
            title=f"用例 {page.name if page else '-'} 视觉差异",
            description=region_desc or body.note,
            page_id=diff.page_id,
            diff_result_id=diff.id,
            severity=body.severity if body.severity in ("severe", "minor") else "minor",
            status="open",
            source="auto",
            created_by=user.id,
        )
        db.add(defect)
        diff.status = "defect"
    elif body.action == "ignored":
        diff.status = "ignored"
    else:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "action 仅支持 accepted / defect / ignored",
        )

    diff.review_note = body.note
    diff.reviewed_by = user.id
    diff.reviewed_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.commit()
    db.refresh(diff)
    return _out(diff)
