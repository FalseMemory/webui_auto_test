"""统计看板 / 测试报告 / 导出。"""

import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Defect, DiffResult, Page, TestRun, User
from ..schemas import DashboardOut, ReportOut, RunOut, StatsOut
from ..security import ROLE_LABELS, get_current_user_flexible, require_role

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _lead_only(user: User) -> None:
    if user.role != "lead":
        from fastapi import HTTPException

        raise HTTPException(
            status_code=403, detail="报告导出仅限 测试 Lead（zhao_lead）"
        )


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    recent_runs = db.query(TestRun).order_by(TestRun.id.desc()).limit(7).all()
    page_map = {p.id: p.name for p in db.query(Page).all()}
    run_outs = []
    for r in recent_runs:
        o = RunOut.model_validate(r)
        o.case_name = page_map.get(r.page_id)
        run_outs.append(o)
    trend = []
    for r in reversed(recent_runs):
        trend.append(
            {
                "date": (r.finished_at or r.created_at or "")[:10],
                "diffRate": round(r.diff_rate * 100, 2),
                "status": r.status,
            }
        )
    return DashboardOut(
        total_pages=db.query(Page).count(),
        total_baselines=db.query(TestRun).filter(TestRun.status.in_(["passed", "diff"])).count(),
        pending_diffs=db.query(DiffResult).filter(DiffResult.status == "pending").count(),
        open_defects=db.query(Defect).filter(Defect.status != "closed").count(),
        recent_runs=run_outs,
        trend=trend,
    )


def stats_data(db: Session) -> StatsOut:
    total_runs = db.query(TestRun).count()
    pages = db.query(Page).all()
    tested_page_ids = {r.page_id for r in db.query(TestRun.page_id).distinct()}
    coverage = (len(tested_page_ids) / len(pages) * 100) if pages else 0.0
    diffs = db.query(DiffResult).all()
    avg_rate = sum(d.pixel_diff_rate for d in diffs) / len(diffs) * 100 if diffs else 0.0
    total_defects = db.query(Defect).count()
    closed = db.query(Defect).filter(Defect.status == "closed").count()
    close_rate = closed / total_defects * 100 if total_defects else 0.0

    rank = []
    for p in pages:
        page_diffs = [d for d in diffs if d.page_id == p.id]
        rate = sum(d.pixel_diff_rate for d in page_diffs) / len(page_diffs) * 100 if page_diffs else 0.0
        rank.append({"pageId": p.id, "caseName": p.name, "diffRate": round(rate, 2)})
    rank.sort(key=lambda x: x["diffRate"], reverse=True)
    return StatsOut(
        total_runs=total_runs,
        page_coverage=round(coverage, 1),
        avg_diff_rate=round(avg_rate, 2),
        defect_close_rate=round(close_rate, 1),
        rank=rank,
    )


@router.get("/stats", response_model=StatsOut)
def stats(
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    return stats_data(db)


def _report_data(db: Session, user: User) -> ReportOut:
    pages = db.query(Page).all()
    diffs = db.query(DiffResult).order_by(DiffResult.id.desc()).limit(50).all()
    page_map = {p.id: p.name for p in pages}
    reviewed = [d for d in diffs if d.status != "pending"]
    details = [
        {
            "caseName": page_map.get(d.page_id, "未知用例"),
            "pixelDiffRate": round(d.pixel_diff_rate * 100, 2),
            "regionCount": len(d.regions or []),
            "layoutDiffCount": d.layout_diff_count,
            "contentDiffCount": d.content_diff_count,
            "status": d.status,
            "reviewNote": d.review_note,
            "reviewedAt": d.reviewed_at,
        }
        for d in reviewed
    ]
    today = datetime.now()
    return ReportOut(
        code=f"RPT-{today.strftime('%Y%m%d')}",
        period_start=(today.replace(day=1)).strftime("%Y-%m-%d"),
        period_end=today.strftime("%Y-%m-%d"),
        generated_by=user.display_name,
        total_pages=len(pages),
        diff_pages=len({d.page_id for d in diffs if d.pixel_diff_rate > 0.005}),
        accepted_baselines=len([d for d in diffs if d.status == "accepted"]),
        linked_defects=db.query(Defect).filter(Defect.diff_result_id.isnot(None)).count(),
        diff_details=details,
    )


@router.get("/report", response_model=ReportOut)
def report(
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    return _report_data(db, user)


def _rows(report: ReportOut) -> list[list]:
    rows = [["用例", "差异率(%)", "差异数", "布局级", "内容级", "审核结论", "审核说明", "审核时间"]]
    for d in report.diff_details:
        rows.append(
            [
                d["caseName"],
                d["pixelDiffRate"],
                d["regionCount"],
                d["layoutDiffCount"],
                d["contentDiffCount"],
                d["status"],
                d.get("reviewNote") or "",
                d.get("reviewedAt") or "",
            ]
        )
    return rows


@router.get("/report/export.csv")
def export_csv(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_flexible),
):
    """导出 CSV（UTF-8 BOM，兼容 Excel 直接打开中文）。<a> 下载无法带 Header，支持 ?token=。"""
    _lead_only(user)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerows(_rows(_report_data(db, user)))
    content = "\ufeff" + buf.getvalue()
    filename = f"vrt-report-{datetime.now().strftime('%Y%m%d%H%M')}.csv"
    return StreamingResponse(
        iter([content]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


def _stats_rows(stats: StatsOut) -> list[list]:
    rows = [["指标", "数值"]]
    rows.append(["测试任务总数", stats.total_runs])
    rows.append(["用例覆盖率(%)", stats.page_coverage])
    rows.append(["平均差异率(%)", stats.avg_diff_rate])
    rows.append(["缺陷关闭率(%)", stats.defect_close_rate])
    rows.append([])
    rows.append(["用例", "平均差异率(%)"])
    for r in stats.rank:
        rows.append([r["caseName"], r["diffRate"]])
    return rows


@router.get("/stats/export.csv")
def export_stats_csv(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_flexible),
):
    """统计看板导出 CSV（UTF-8 BOM）。"""
    _lead_only(user)
    stats = stats_data(db)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerows(_stats_rows(stats))
    content = "\ufeff" + buf.getvalue()
    filename = f"vrt-stats-{datetime.now().strftime('%Y%m%d%H%M')}.csv"
    return StreamingResponse(
        iter([content]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/stats/export.xlsx")
def export_stats_xlsx(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_flexible),
):
    """统计看板导出 Excel（两个 Sheet：统计指标 + 页面排行）。"""
    _lead_only(user)
    try:
        from openpyxl import Workbook
    except ImportError:
        from fastapi import HTTPException

        raise HTTPException(status_code=501, detail="服务端未安装 openpyxl，无法导出 Excel")
    stats = stats_data(db)
    wb = Workbook()
    ws = wb.active
    ws.title = "统计指标"
    for row in _stats_rows(stats)[:5]:
        ws.append(row)
    ws2 = wb.create_sheet("用例差异率排行")
    ws2.append(["用例", "平均差异率(%)"])
    for r in stats.rank:
        ws2.append([r["caseName"], r["diffRate"]])
    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)
    filename = f"vrt-stats-{datetime.now().strftime('%Y%m%d%H%M')}.xlsx"
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/report/export.xlsx")
def export_xlsx(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_flexible),
):
    """导出 Excel（openpyxl 惰性导入，缺失时该接口报错但不影响其他功能）。<a> 下载支持 ?token=。"""
    _lead_only(user)
    try:
        from openpyxl import Workbook
    except ImportError:
        from fastapi import HTTPException

        raise HTTPException(status_code=501, detail="服务端未安装 openpyxl，无法导出 Excel")
    wb = Workbook()
    ws = wb.active
    ws.title = "视觉回归报告"
    for row in _rows(_report_data(db, user)):
        ws.append(row)
    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)
    filename = f"vrt-report-{datetime.now().strftime('%Y%m%d%H%M')}.xlsx"
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
