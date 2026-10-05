from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from .db import Base, SessionLocal, engine
from .models import Defect, DiffResult, IgnoreRegion, Page, PageStep, TestRun, User
from .security import hash_password


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _date_str(days_ago: int = 0) -> str:
    return (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d %H:%M:%S")


def reset_db() -> None:
    """重建全部表并写入演示数据（删库即重置）。"""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    seed()


def seed() -> None:
    db: Session = SessionLocal()
    try:
        if db.query(User).count() > 0:
            return
        li = User(
            username="li_test",
            password_hash=hash_password("test123"),
            display_name="王工",
            role="engineer",
        )
        zhang = User(
            username="zhang_dev",
            password_hash=hash_password("dev123"),
            display_name="张工",
            role="developer",
        )
        zhao = User(
            username="zhao_lead",
            password_hash=hash_password("lead123"),
            display_name="赵工",
            role="lead",
        )
        db.add_all([li, zhang, zhao])
        db.flush()

        page_login = Page(
            description="校验登录页首屏布局与元素位置，改版后回归核心入口",
            preconditions="测试环境已部署最新版本，账号可用",
            expected_result="首屏与基线一致，输入框/按钮位置无偏移",
            priority="P0",
            code="TC-001",
            name="登录页视觉校验",
            url="https://app.example.com/login",
            browsers="chromium,firefox",
            created_by=li.id, updated_by=li.id,
            created_at=_date_str(10),
            updated_at=_date_str(8),
        )
        page_settle = Page(
            description="校验结算页金额、支付方式区域的视觉一致性",
            preconditions="已登录且购物车非空",
            expected_result="金额与支付方式展示与基线一致",
            priority="P0",
            code="TC-002",
            name="结算页",
            url="https://app.example.com/settlement",
            viewport_width=1366,
            viewport_height=768,
            browsers="chromium,firefox",
            created_by=li.id, updated_by=li.id,
            created_at=_date_str(9),
            updated_at=_date_str(3),
        )
        page_account = Page(
            description="校验账户详情页列表与余额区域",
            preconditions="账号存在至少一笔交易",
            expected_result="列表行距、余额字体与基线一致",
            priority="P1",
            code="TC-003",
            name="账户详情页",
            url="https://app.example.com/account",
            browsers="chromium,webkit",
            created_by=li.id, updated_by=li.id,
            created_at=_date_str(12),
            updated_at=_date_str(11),
        )
        # 在线演示页面：可直接执行截图做视觉对比
        page_baidu = Page(
            description="在线演示用例：百度首页 + 搜索流程的视觉回归",
            preconditions="可访问公网",
            expected_result="搜索框与结果页布局稳定",
            priority="P1",
            code="TC-101",
            name="百度首页",
            url="https://www.baidu.com",
            wait_condition="networkidle",
            browsers="chromium",
            created_by=li.id, updated_by=li.id,
        )
        page_example = Page(
            description="在线演示用例：静态页（零动态内容，理想基线）",
            preconditions="可访问公网",
            expected_result="整页像素零差异",
            priority="P2",
            code="TC-102",
            name="Example 静态页",
            url="https://example.com",
            wait_condition="load",
            browsers="chromium",
            created_by=li.id, updated_by=li.id,
        )
        page_qq = Page(
            description="在线演示用例：腾讯网首页",
            preconditions="可访问公网",
            expected_result="首屏结构无异常变化",
            priority="P2",
            code="TC-103",
            name="腾讯网",
            url="https://www.qq.com",
            wait_condition="networkidle",
            browsers="chromium",
            created_by=li.id, updated_by=li.id,
        )
        db.add_all([page_login, page_settle, page_account, page_baidu, page_example, page_qq])
        db.flush()

        # 演示操作步骤：百度页「输入关键词 → 回车搜索 → 等待结果页」
        # 注：新版百度首页搜索框为 textarea#chat-textarea（旧版为 input#kw）
        db.add_all(
            [
                PageStep(
                    page_id=page_baidu.id,
                    seq=0,
                    action="fill",
                    selector="#chat-textarea",
                    value="视觉回归测试",
                    optional=1,
                    note="在搜索框输入关键词",
                ),
                PageStep(
                    page_id=page_baidu.id,
                    seq=1,
                    action="press",
                    selector=None,
                    value="Enter",
                    optional=1,
                    note="回车提交搜索",
                ),
                PageStep(
                    page_id=page_baidu.id,
                    seq=2,
                    action="wait",
                    value="2000",
                    optional=1,
                    note="等待结果页渲染",
                ),
            ]
        )

        db.add_all(
            [
                IgnoreRegion(
                    page_id=page_account.id,
                    name="页脚时间戳",
                    x=1200,
                    y=980,
                    width=240,
                    height=40,
                ),
                IgnoreRegion(
                    page_id=page_account.id,
                    name="右侧广告位",
                    x=1500,
                    y=200,
                    width=360,
                    height=600,
                ),
            ]
        )

        run1 = TestRun(
            code="T-0908-01",
            page_id=page_login.id,
            browser="chromium",
            status="diff",
            diff_rate=0.024,
            triggered_by=li.id,
            started_at=_date_str(0),
            finished_at=_date_str(0),
            created_at=_date_str(0),
        )
        run2 = TestRun(
            code="T-0905-02",
            page_id=page_settle.id,
            browser="firefox",
            status="passed",
            diff_rate=0.0,
            triggered_by=li.id,
            started_at=_date_str(3),
            finished_at=_date_str(3),
            created_at=_date_str(3),
        )
        run3 = TestRun(
            code="T-0901-03",
            page_id=page_settle.id,
            browser="chromium",
            status="diff",
            diff_rate=0.046,
            triggered_by=zhao.id,
            started_at=_date_str(7),
            finished_at=_date_str(7),
            created_at=_date_str(7),
        )
        db.add_all([run1, run2, run3])
        db.flush()

        # 同步用例的"最近执行结果"，保证用例列表与执行记录一致
        page_login.last_run_status = run1.status
        page_login.last_run_at = run1.finished_at
        page_login.last_diff_rate = run1.diff_rate
        page_settle.last_run_status = run3.status
        page_settle.last_run_at = run3.finished_at
        page_settle.last_diff_rate = run3.diff_rate

        # 同步用例的"最近执行结果"，保证用例列表与执行记录一致
        page_login.last_run_status = run1.status
        page_login.last_run_at = run1.finished_at
        page_login.last_diff_rate = run1.diff_rate
        page_settle.last_run_status = run3.status
        page_settle.last_run_at = run3.finished_at
        page_settle.last_diff_rate = run3.diff_rate

        diff1 = DiffResult(
            run_id=run1.id,
            page_id=page_login.id,
            pixel_diff_rate=0.024,
            layout_diff_count=1,
            content_diff_count=0,
            regions=[
                {
                    "x": 0,
                    "y": 0,
                    "width": 320,
                    "height": 48,
                    "level": "pixel",
                    "severity": "severe",
                    "description": "顶部导航栏像素级差异",
                },
                {
                    "x": 120,
                    "y": 420,
                    "width": 180,
                    "height": 24,
                    "level": "layout",
                    "severity": "minor",
                    "description": "卡片阴影颜色布局级差异",
                },
            ],
            status="pending",
            created_at=_date_str(0),
        )
        diff2 = DiffResult(
            run_id=run3.id,
            page_id=page_settle.id,
            pixel_diff_rate=0.046,
            layout_diff_count=0,
            content_diff_count=1,
            regions=[
                {
                    "x": 300,
                    "y": 180,
                    "width": 420,
                    "height": 260,
                    "level": "content",
                    "severity": "minor",
                    "description": "图表颜色内容级差异",
                }
            ],
            status="accepted",
            review_note="v2.3.1 版本改版，接受为新基线",
            reviewed_by=zhao.id,
            reviewed_at=_date_str(6),
            created_at=_date_str(7),
        )
        diff3 = DiffResult(
            run_id=run1.id,
            page_id=page_account.id,
            pixel_diff_rate=0.003,
            layout_diff_count=0,
            content_diff_count=0,
            regions=[],
            status="ignored",
            review_note="忽略区域 2 处已遮罩，无显著差异",
            reviewed_by=li.id,
            reviewed_at=_date_str(0),
            created_at=_date_str(0),
        )
        db.add_all([diff1, diff2, diff3])
        db.flush()

        db.add_all(
            [
                Defect(
                    code="DEF-0906-01",
                    title="首页顶部导航栏像素级差异",
                    description="导航栏背景色与基线不一致，疑似样式回归",
                    page_id=page_login.id,
                    diff_result_id=diff1.id,
                    severity="severe",
                    status="fixing",
                    source="auto",
                    assignee_id=zhang.id,
                    created_by=li.id,
                    created_at=_date_str(2),
                    updated_at=_date_str(1),
                ),
                Defect(
                    code="DEF-0906-02",
                    title="首页卡片阴影布局级差异",
                    description="卡片阴影颜色偏深",
                    page_id=page_login.id,
                    diff_result_id=diff1.id,
                    severity="minor",
                    status="open",
                    source="auto",
                    created_by=li.id,
                    created_at=_date_str(2),
                    updated_at=_date_str(2),
                ),
                Defect(
                    code="DEF-0901-03",
                    title="结算页图表颜色内容级差异",
                    description="v2.3.1 改版导致图表配色变化",
                    page_id=page_settle.id,
                    diff_result_id=diff2.id,
                    severity="minor",
                    status="closed",
                    source="auto",
                    assignee_id=zhang.id,
                    created_by=zhao.id,
                    fix_note="改版预期内，接受为新基线",
                    created_at=_date_str(7),
                    updated_at=_date_str(3),
                    fixed_at=_date_str(5),
                    verified_at=_date_str(4),
                    closed_at=_date_str(3),
                ),
            ]
        )
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    reset_db()
    print("seed done")
