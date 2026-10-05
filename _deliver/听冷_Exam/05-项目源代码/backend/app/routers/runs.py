import os

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import IgnoreRegion, Page, Screenshot, TestRun, User
from ..runner import execute_run
from ..schemas import RunCreateIn, RunOut
from ..security import get_current_user_flexible, require_role

router = APIRouter(prefix="/api/runs", tags=["runs"])

# 执行测试：仅测试工程师 / 测试 Lead
RUN_WRITERS = ("engineer", "lead")


def _out(db: Session, run: TestRun) -> RunOut:
    o = RunOut.model_validate(run)
    o.case_name = run.page.name if run.page else None
    return o


@router.get("")
def list_runs(
    page_id: int | None = Query(None, alias="pageId"),
    browser: str | None = None,
    status: str | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = Query(20, alias="pageSize"),
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    """执行记录：DB 级筛选 + 分页。"""
    q = db.query(TestRun)
    if page_id:
        q = q.filter(TestRun.page_id == page_id)
    if browser:
        q = q.filter(TestRun.browser == browser)
    if status:
        q = q.filter(TestRun.status == status)
    if keyword and keyword.strip():
        kw = keyword.strip()
        page_ids = [p.id for p in db.query(Page).filter(Page.name.contains(kw) | Page.code.contains(kw)).all()]
        cond = TestRun.code.contains(kw)
        if page_ids:
            cond = cond | TestRun.page_id.in_(page_ids)
        q = q.filter(cond)
    total = q.count()
    items = (
        q.order_by(TestRun.id.desc())
        .offset((max(1, page) - 1) * page_size)
        .limit(min(page_size, 100))
        .all()
    )
    return {
        "total": total,
        "page": max(1, page),
        "pageSize": min(page_size, 100),
        "items": [_out(db, r) for r in items],
    }


@router.post("", response_model=RunOut, status_code=201)
def create_and_execute_run(
    body: RunCreateIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(*RUN_WRITERS)),
):
    """创建测试任务并立即执行：自动截图 → 与基线对比 → 生成差异区域。"""
    from datetime import datetime

    page = db.get(Page, body.page_id)
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "用例不存在")
    if body.browser not in [b.strip() for b in page.browsers.split(",")]:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"该用例未启用 {body.browser}（已启用：{page.browsers}）",
        )
    today = datetime.now().strftime("%Y%m%d")
    count = db.query(TestRun).filter(TestRun.code.like(f"T-{today}-%")).count()
    run = TestRun(
        code=f"T-{today}-{count + 1:02d}",
        page_id=page.id,
        browser=body.browser,
        viewport_width=page.viewport_width,
        viewport_height=page.viewport_height,
        status="pending",
        triggered_by=user.id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    regions = [
        {"x": r.x, "y": r.y, "width": r.width, "height": r.height}
        for r in db.query(IgnoreRegion).filter(IgnoreRegion.page_id == page.id).all()
    ]
    execute_run(run, page, regions)
    db.refresh(run)
    return _out(db, run)


@router.get("/{run_id}", response_model=RunOut)
def get_run(
    run_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    run = db.get(TestRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "任务不存在")
    return _out(db, run)


@router.get("/{run_id}/screenshots/{kind}")
def get_screenshot(
    run_id: int,
    kind: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_flexible),
):
    """截图文件流。<img> 标签无法携带 Authorization 头，支持 ?token= 查询参数兜底。"""
    if kind not in ("baseline", "current", "diff"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "kind 仅支持 baseline/current/diff")
    shot = (
        db.query(Screenshot)
        .filter(Screenshot.run_id == run_id, Screenshot.kind == kind)
        .first()
    )
    if shot is None or not os.path.exists(shot.file_path):
        # 素材缺失不报错：返回占位图，保证对比三栏可读（响应头标记缺失，前端可提示）
        from ..screenshot_placeholder import missing_screenshot_png

        return Response(
            content=missing_screenshot_png(kind),
            media_type="image/png",
            headers={"X-Screenshot-Missing": "1", "Cache-Control": "no-store"},
        )
    return FileResponse(shot.file_path, media_type="image/png")
