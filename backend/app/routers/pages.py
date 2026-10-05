from datetime import datetime
import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import DiffResult, IgnoreRegion, Page, PageStep, TestRun, User
from ..schemas import (
    IgnoreRegionIn,
    IgnoreRegionOut,
    PageCreateIn,
    PageOut,
    PageStepIn,
    PageStepOut,
    PageUpdateIn,
)
from ..security import require_role

router = APIRouter(tags=["cases"])

# 删除仅测试 Lead；页面配置写操作仅测试工程师（+Lead）
PAGE_WRITERS = ("engineer", "lead")

# 操作步骤支持的动作
STEP_ACTIONS = {
    "click",       # 单击
    "dblclick",    # 双击
    "hover",       # 悬停
    "fill",        # 输入文本
    "press",       # 键盘按键（Enter / Control+A / ArrowDown ...）
    "select",      # 下拉选择
    "check",       # 勾选
    "scroll",      # 滚动（value = Y 像素）
    "wait_for",    # 等待元素出现
    "wait",        # 固定等待（value = 毫秒）
}
NEED_SELECTOR = {"click", "dblclick", "hover", "fill", "press", "select", "check", "wait_for"}
NEED_VALUE = {"fill", "press", "select", "scroll", "wait"}
MAX_STEPS = 30


def _last_baseline_at(db: Session, page_id: int) -> str | None:
    shot = (
        db.query(TestRun)
        .filter(TestRun.page_id == page_id, TestRun.status.in_(["passed", "diff"]))
        .order_by(TestRun.id.desc())
        .first()
    )
    return shot.finished_at or shot.created_at if shot else None


PRIORITIES = ("P0", "P1", "P2")


def _next_case_code(db: Session) -> str:
    """生成当天可读的用例编号；唯一性由数据库约束最终保证。"""
    today = datetime.now().strftime("%Y%m%d")
    prefix = f"TC-{today}-"
    rows = db.query(Page.code).filter(Page.code.like(f"{prefix}%")).all()
    numbers = []
    for (code,) in rows:
        match = re.fullmatch(rf"TC-{today}-(\d+)", code or "")
        if match:
            numbers.append(int(match.group(1)))
    return f"{prefix}{max(numbers, default=0) + 1:03d}"


def _user_name(db: Session, user_id: int | None) -> str | None:
    if not user_id:
        return None
    u = db.get(User, user_id)
    return u.display_name if u else None


def _case_out(db: Session, page: Page) -> PageOut:
    """用例输出：补人员姓名、步骤数、最近基线时间。"""
    o = PageOut.model_validate(page)
    o.priority = page.priority or "P1"  # 存量 NULL 兜底
    o.last_baseline_at = _last_baseline_at(db, page.id)
    o.step_count = db.query(PageStep).filter(PageStep.page_id == page.id).count()
    o.created_by_name = _user_name(db, page.created_by)
    o.updated_by_name = _user_name(db, page.updated_by)
    return o


def _get_or_404(db: Session, page_id: int) -> Page:
    page = db.get(Page, page_id)
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "用例不存在")
    return page


@router.get("", response_model=list[PageOut])
def list_pages(
    keyword: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    q = db.query(Page).order_by(Page.id)
    if keyword:
        kw = keyword.strip()
        q = q.filter(Page.name.contains(kw) | Page.url.contains(kw) | Page.code.contains(kw))
    items = q.all()
    return [_case_out(db, p) for p in items]


# ---------- 操作步骤（截图前执行的交互动作） ----------


@router.get("/{page_id}/steps", response_model=list[PageStepOut])
def list_steps(
    page_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    _get_or_404(db, page_id)
    return (
        db.query(PageStep)
        .filter(PageStep.page_id == page_id)
        .order_by(PageStep.seq, PageStep.id)
        .all()
    )


@router.put("/{page_id}/steps", response_model=list[PageStepOut])
def replace_steps(
    page_id: int,
    body: list[PageStepIn],
    db: Session = Depends(get_db),
    user: User = Depends(require_role(*PAGE_WRITERS)),
):
    """整体覆盖该页面的操作步骤（按数组顺序即执行顺序）。"""
    _get_or_404(db, page_id)
    if len(body) > MAX_STEPS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"操作步骤最多 {MAX_STEPS} 条"
        )
    for i, s in enumerate(body):
        if s.action not in STEP_ACTIONS:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"第 {i + 1} 步动作不支持：{s.action}（可用：{'/'.join(sorted(STEP_ACTIONS))}）",
            )
        if s.action in NEED_SELECTOR and not (s.selector or "").strip():
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, f"第 {i + 1} 步（{s.action}）必须填写 CSS 选择器"
            )
        if s.action in NEED_VALUE and s.value is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"第 {i + 1} 步（{s.action}）必须填写参数值",
            )
        if s.action == "wait":
            try:
                ms = int(s.value or 0)
            except ValueError:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "wait 的参数必须是毫秒数")
            if not (0 < ms <= 30000):
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, "wait 等待时长需在 0~30000ms 之间"
                )

    db.query(PageStep).filter(PageStep.page_id == page_id).delete()
    created = []
    for i, s in enumerate(body):
        step = PageStep(
            page_id=page_id,
            seq=i,
            action=s.action,
            selector=(s.selector or None),
            value=(s.value or None),
            optional=1 if s.optional else 0,
            note=(s.note or None),
        )
        db.add(step)
        created.append(step)
    db.commit()
    for s in created:
        db.refresh(s)
    return created


@router.get("/{page_id}", response_model=PageOut)
def get_case(
    page_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    """用例详情（含人员、脚本步骤数、最近执行结果）。"""
    return _case_out(db, _get_or_404(db, page_id))


@router.post("", response_model=PageOut, status_code=201)
def create_page(
    body: PageCreateIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(*PAGE_WRITERS)),
):
    data = body.model_dump()
    requested_code = (data.get("code") or "").strip() or None
    if requested_code:
        code = requested_code
    else:
        # 在唯一约束冲突时重新生成当天编号，避免并发创建返回 500。
        code = _next_case_code(db)
    if not data.get("priority"):
        data["priority"] = "P1"  # 未指定优先级时默认 P1
    if requested_code and db.query(Page).filter(Page.code == code).first():
        raise HTTPException(status.HTTP_409_CONFLICT, f"用例编号 {code} 已存在")
    if data.get("priority") not in PRIORITIES:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"优先级仅支持 {'/'.join(PRIORITIES)}"
        )
    data["code"] = code
    data["name"] = data["name"].strip()
    data["url"] = data["url"].strip()
    data["wait_selector"] = (data.get("wait_selector") or "").strip() or None
    if data.get("wait_condition") == "selector" and not data["wait_selector"]:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "选择器等待模式必须填写等待选择器")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    data["created_at"] = now
    data["updated_at"] = now
    page = Page(created_by=user.id, updated_by=user.id, **data)
    db.add(page)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if not requested_code:
            # 竞争创建时，重新计算并重试一次；手动编号仍返回明确 409。
            code = _next_case_code(db)
            data["code"] = code
            page = Page(created_by=user.id, updated_by=user.id, **data)
            db.add(page)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                raise HTTPException(status.HTTP_409_CONFLICT, "系统生成用例编号发生冲突，请重试")
        else:
            raise HTTPException(status.HTTP_409_CONFLICT, f"用例编号 {code} 已存在")
    db.refresh(page)
    return _case_out(db, page)


@router.patch("/{page_id}", response_model=PageOut)
def update_page(
    page_id: int,
    body: PageUpdateIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(*PAGE_WRITERS)),
):
    page = _get_or_404(db, page_id)
    payload = body.model_dump(exclude_unset=True)
    if "name" in payload:
        payload["name"] = payload["name"].strip()
    if "description" in payload:
        payload["description"] = (payload["description"] or "").strip() or None
    if "preconditions" in payload:
        payload["preconditions"] = (payload["preconditions"] or "").strip() or None
    if "expected_result" in payload:
        payload["expected_result"] = (payload["expected_result"] or "").strip() or None
    if "custom_code" in payload:
        payload["custom_code"] = (payload["custom_code"] or "").strip() or None
    if "wait_condition" in payload and payload["wait_condition"] not in {"load", "networkidle", "selector"}:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "等待条件仅支持 load、networkidle、selector")
    if "wait_condition" in payload and payload["wait_condition"] == "selector" and not (payload.get("wait_selector") or page.wait_selector or "").strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "选择器等待模式必须填写等待选择器")
    if "wait_selector" in payload:
        payload["wait_selector"] = (payload["wait_selector"] or "").strip() or None
    if "browsers" in payload:
        payload["browsers"] = ",".join(dict.fromkeys(
            part.strip().lower() for part in payload["browsers"].split(",") if part.strip()
        ))
    if "priority" in payload and payload["priority"] not in PRIORITIES:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"优先级仅支持 {'/'.join(PRIORITIES)}"
        )
    for field, value in payload.items():
        setattr(page, field, value)
    page.updated_by = user.id
    page.updated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.commit()
    db.refresh(page)
    return _case_out(db, page)


@router.delete("/{page_id}", status_code=204)
def delete_page(
    page_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("lead")),
):
    page = _get_or_404(db, page_id)
    run_count = db.query(TestRun).filter(TestRun.page_id == page_id).count()
    diff_count = db.query(DiffResult).filter(DiffResult.page_id == page_id).count()
    if run_count or diff_count:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"该用例已有 {run_count} 次执行记录 / {diff_count} 条对比结果，不能删除；可改为停用",
        )
    db.delete(page)
    db.commit()


# ---------- 忽略区域 ----------
@router.get("/{page_id}/ignore-regions", response_model=list[IgnoreRegionOut])
def list_ignore_regions(
    page_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    _get_or_404(db, page_id)
    return db.query(IgnoreRegion).filter(IgnoreRegion.page_id == page_id).all()


@router.post("/{page_id}/ignore-regions", response_model=IgnoreRegionOut, status_code=201)
def add_ignore_region(
    page_id: int,
    body: IgnoreRegionIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(*PAGE_WRITERS)),
):
    _get_or_404(db, page_id)
    region = IgnoreRegion(page_id=page_id, **body.model_dump())
    db.add(region)
    db.commit()
    db.refresh(region)
    return region


@router.delete("/{page_id}/ignore-regions/{region_id}", status_code=204)
def delete_ignore_region(
    page_id: int,
    region_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(*PAGE_WRITERS)),
):
    region = db.get(IgnoreRegion, region_id)
    if region is None or region.page_id != page_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "忽略区域不存在")
    db.delete(region)
    db.commit()



