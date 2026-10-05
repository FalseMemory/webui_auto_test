from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(200), nullable=False)
    display_name: Mapped[str] = mapped_column(String(50), nullable=False)
    # engineer=测试工程师 developer=前端开发 lead=测试 Lead
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="engineer")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[str] = mapped_column(String(20), default=_now)


class Page(Base):
    """被测页面配置。"""

    __tablename__ = "pages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # 用例编号（TC-20260910-001 风格，唯一）
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    # 用例名称
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # 用例描述 / 前置条件 / 预期结果
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    preconditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_result: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 优先级 P0 | P1 | P2（可空：兼容 ALTER 补列前的历史数据，输出时兜底 P1）
    priority: Mapped[str | None] = mapped_column(String(2), default="P1", nullable=True)
    # 被测地址
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    viewport_width: Mapped[int] = mapped_column(Integer, default=1920)
    viewport_height: Mapped[int] = mapped_column(Integer, default=1080)
    # load | networkidle | selector
    wait_condition: Mapped[str] = mapped_column(String(30), default="networkidle")
    wait_selector: Mapped[str] = mapped_column(String(200), nullable=True)
    wait_timeout_ms: Mapped[int] = mapped_column(Integer, default=15000)
    # 登录态配置 JSON：{"type":"none|cookie|localstorage|login_flow", ...}
    auth_config: Mapped[dict] = mapped_column(JSON, default=dict)
    # 手写模式：截图前额外执行的 Playwright 脚本（受限沙箱，见 app/script_exec.py）
    custom_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 启用的浏览器，逗号分隔：chromium,firefox,webkit
    browsers: Mapped[str] = mapped_column(String(100), default="chromium")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # 最近一次执行结果（由 runner 回写，供用例列表直接展示）
    last_run_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    last_run_at: Mapped[str | None] = mapped_column(String(20), nullable=True)
    last_diff_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[str] = mapped_column(String(20), default=_now)
    updated_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[str] = mapped_column(String(20), default=_now, onupdate=_now)

    ignore_regions: Mapped[list["IgnoreRegion"]] = relationship(
        back_populates="page", cascade="all, delete-orphan"
    )


class IgnoreRegion(Base):
    """页面忽略区域：对比时遮罩，避免时间戳/广告位误报。坐标为视口内像素。"""

    __tablename__ = "ignore_regions"
    __table_args__ = (Index("ix_ignore_page", "page_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    page_id: Mapped[int] = mapped_column(Integer, ForeignKey("pages.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    x: Mapped[int] = mapped_column(Integer, default=0)
    y: Mapped[int] = mapped_column(Integer, default=0)
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String(20), default=_now)

    page: Mapped["Page"] = relationship(back_populates="ignore_regions")


class SettingKV(Base):
    """系统设置键值对（AI 接口配置等，敏感值仅服务端保存）。"""

    __tablename__ = "settings_kv"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[str] = mapped_column(String(20), default=_now)


class PageStep(Base):
    """页面操作步骤：截图前按 seq 顺序执行的交互动作（点击/输入/按键/等待等）。"""

    __tablename__ = "page_steps"
    __table_args__ = (Index("ix_step_page_seq", "page_id", "seq"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    page_id: Mapped[int] = mapped_column(Integer, ForeignKey("pages.id", ondelete="CASCADE"))
    seq: Mapped[int] = mapped_column(Integer, default=0)
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    selector: Mapped[str | None] = mapped_column(String(300), nullable=True)
    value: Mapped[str | None] = mapped_column(String(300), nullable=True)
    optional: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[str] = mapped_column(String(20), default=_now)


class TestRun(Base):
    """一次截图 + 对比任务（页面 × 浏览器 × 视口）。"""

    __tablename__ = "test_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    page_id: Mapped[int] = mapped_column(Integer, ForeignKey("pages.id"), nullable=False)
    browser: Mapped[str] = mapped_column(String(20), default="chromium")
    viewport_width: Mapped[int] = mapped_column(Integer, default=1920)
    viewport_height: Mapped[int] = mapped_column(Integer, default=1080)
    # pending | running | passed | diff | error
    status: Mapped[str] = mapped_column(String(20), default="pending")
    diff_rate: Mapped[float] = mapped_column(Float, default=0.0)
    error_message: Mapped[str] = mapped_column(Text, nullable=True)
    triggered_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    started_at: Mapped[str] = mapped_column(String(20), nullable=True)
    finished_at: Mapped[str] = mapped_column(String(20), nullable=True)
    created_at: Mapped[str] = mapped_column(String(20), default=_now)

    __table_args__ = (
        Index("ix_run_page_browser", "page_id", "browser"),
        Index("ix_run_status", "status"),
    )

    page: Mapped["Page"] = relationship()
    diffs: Mapped[list["DiffResult"]] = relationship(back_populates="run")


class Screenshot(Base):
    """截图文件：baseline=基线 current=本次 diff=差异标注图。"""

    __tablename__ = "screenshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(Integer, ForeignKey("test_runs.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[str] = mapped_column(String(20), default=_now)

    __table_args__ = (Index("ix_shot_run_kind", "run_id", "kind"),)

    run: Mapped["TestRun"] = relationship(viewonly=True)


class DiffResult(Base):
    """对比结果：像素/布局/内容三级差异 + 差异区域坐标 + 审核状态。"""

    __tablename__ = "diff_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(Integer, ForeignKey("test_runs.id"), nullable=False)
    page_id: Mapped[int] = mapped_column(Integer, ForeignKey("pages.id"), nullable=False)
    # 像素级差异率 0~1
    pixel_diff_rate: Mapped[float] = mapped_column(Float, default=0.0)
    # 布局级差异数 / 内容级差异数
    layout_diff_count: Mapped[int] = mapped_column(Integer, default=0)
    content_diff_count: Mapped[int] = mapped_column(Integer, default=0)
    # 差异区域列表 JSON：[{x,y,width,height,level,severity,description}]
    regions: Mapped[list] = mapped_column(JSON, default=list)
    # pending | accepted | defect | ignored
    status: Mapped[str] = mapped_column(String(20), default="pending")
    review_note: Mapped[str] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[str] = mapped_column(String(20), nullable=True)
    created_at: Mapped[str] = mapped_column(String(20), default=_now)

    __table_args__ = (
        Index("ix_diff_status_page", "status", "page_id"),
        Index("ix_diff_created", "created_at"),
    )

    run: Mapped["TestRun"] = relationship(back_populates="diffs")
    page: Mapped["Page"] = relationship()
    defects: Mapped[list["Defect"]] = relationship(back_populates="diff_result")


class Defect(Base):
    """缺陷：由「标记为缺陷」自动创建或手工新建，四态闭环。"""

    __tablename__ = "defects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    page_id: Mapped[int] = mapped_column(Integer, ForeignKey("pages.id"), nullable=True)
    diff_result_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("diff_results.id"), nullable=True
    )
    # severe | minor
    severity: Mapped[str] = mapped_column(String(20), default="minor")
    # open | fixing | pending_regression | closed（open→fixing→pending_regression→closed；待回归可退回）
    status: Mapped[str] = mapped_column(String(20), default="open")
    source: Mapped[str] = mapped_column(String(20), default="auto")
    assignee_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    fix_note: Mapped[str] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(20), default=_now)
    updated_at: Mapped[str] = mapped_column(String(20), default=_now, onupdate=_now)
    fixed_at: Mapped[str] = mapped_column(String(20), nullable=True)
    verified_at: Mapped[str] = mapped_column(String(20), nullable=True)
    closed_at: Mapped[str] = mapped_column(String(20), nullable=True)

    diff_result: Mapped["DiffResult"] = relationship(back_populates="defects")
    page: Mapped["Page"] = relationship()
