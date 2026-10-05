from datetime import date

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class ORMBase(BaseModel):
    """对外统一 camelCase（实体契约），请求体 snake/camel 均可。"""

    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, from_attributes=True
    )


# ---------- Auth ----------
class LoginIn(BaseModel):
    username: str
    password: str


class UserOut(ORMBase):
    id: int
    username: str
    display_name: str
    role: str
    role_label: str

    @staticmethod
    def of(user) -> "UserOut":
        from .security import ROLE_LABELS

        return UserOut(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            role=user.role,
            role_label=ROLE_LABELS.get(user.role, user.role),
        )


class LoginOut(ORMBase):
    access_token: str
    user: UserOut


# ---------- Page ----------
class IgnoreRegionIn(BaseModel):
    name: str
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0


class IgnoreRegionOut(ORMBase):
    id: int
    page_id: int
    name: str
    x: int
    y: int
    width: int
    height: int


class PageCreateIn(BaseModel):
    code: str | None = None
    name: str
    description: str | None = None
    preconditions: str | None = None
    expected_result: str | None = None
    # 优先级（存量数据可能为 NULL，输出时兜底 P1）
    priority: str | None = None
    url: str
    viewport_width: int = 1920
    viewport_height: int = 1080
    wait_condition: str = "networkidle"
    wait_selector: str | None = None
    wait_timeout_ms: int = 15000
    auth_config: dict = Field(default_factory=dict)
    browsers: str = "chromium"
    enabled: bool = True


class PageUpdateIn(BaseModel):
    custom_code: str | None = None
    name: str | None = None
    description: str | None = None
    preconditions: str | None = None
    expected_result: str | None = None
    priority: str | None = None
    url: str | None = None
    viewport_width: int | None = None
    viewport_height: int | None = None
    wait_condition: str | None = None
    wait_selector: str | None = None
    wait_timeout_ms: int | None = None
    auth_config: dict | None = None
    browsers: str | None = None
    enabled: bool | None = None


class PageStepIn(BaseModel):
    action: str
    selector: str | None = None
    value: str | None = None
    optional: bool = False
    note: str | None = None


class PageStepOut(ORMBase):
    id: int
    page_id: int
    seq: int
    action: str
    selector: str | None
    value: str | None
    optional: int
    note: str | None


class PageOut(ORMBase):
    id: int
    code: str
    name: str
    description: str | None = None
    preconditions: str | None = None
    expected_result: str | None = None
    # 优先级（存量数据可能为 NULL，输出时兜底 P1）
    priority: str | None = None
    url: str
    viewport_width: int
    viewport_height: int
    wait_condition: str
    wait_selector: str | None
    wait_timeout_ms: int
    auth_config: dict
    browsers: str
    enabled: bool
    created_at: str
    updated_at: str
    ignore_regions: list[IgnoreRegionOut] = []
    # 最近一次执行结果（runner 回写）
    last_run_status: str | None = None
    last_run_at: str | None = None
    last_diff_rate: float | None = None
    # 人员与时间
    created_by: int | None = None
    created_by_name: str | None = None
    updated_by: int | None = None
    updated_by_name: str | None = None
    # 展示辅助：最近基线时间
    last_baseline_at: str | None = None
    step_count: int = 0
    # 手写模式脚本
    custom_code: str | None = None


# ---------- TestRun ----------
class RunCreateIn(BaseModel):
    page_id: int
    browser: str = "chromium"


class RunOut(ORMBase):
    id: int
    code: str
    page_id: int
    case_name: str | None = None
    browser: str
    viewport_width: int
    viewport_height: int
    status: str
    diff_rate: float
    error_message: str | None
    triggered_by: int | None
    started_at: str | None
    finished_at: str | None
    created_at: str


# ---------- Diff ----------
class DiffOut(ORMBase):
    id: int
    run_id: int
    run_code: str | None = None
    page_id: int
    case_name: str | None = None
    browser: str | None = None
    viewport_width: int | None = None
    viewport_height: int | None = None
    pixel_diff_rate: float
    layout_diff_count: int
    content_diff_count: int
    regions: list = []
    status: str
    review_note: str | None
    reviewed_by: int | None
    reviewed_at: str | None
    created_at: str


class DiffReviewIn(BaseModel):
    # accepted | defect | ignored
    action: str
    note: str | None = None
    severity: str = "minor"


# ---------- Defect ----------
class DefectCreateIn(BaseModel):
    title: str
    description: str | None = None
    page_id: int | None = None
    diff_result_id: int | None = None
    severity: str = "minor"


class DefectUpdateIn(BaseModel):
    title: str | None = None
    description: str | None = None
    severity: str | None = None
    assignee_id: int | None = None
    fix_note: str | None = None


class DefectTransitionIn(BaseModel):
    # to_fixing | to_verified | to_closed | back_to_fixing
    action: str
    note: str | None = None


class DefectOut(ORMBase):
    id: int
    code: str
    title: str
    description: str | None
    page_id: int | None
    page_name: str | None = None
    diff_result_id: int | None
    severity: str
    status: str
    source: str
    assignee_id: int | None
    created_by: int | None
    fix_note: str | None
    created_at: str
    updated_at: str
    fixed_at: str | None
    verified_at: str | None
    closed_at: str | None


# ---------- Analytics（与实体契约一致，统一 camelCase） ----------
class DashboardOut(ORMBase):
    total_pages: int
    total_baselines: int
    pending_diffs: int
    open_defects: int
    recent_runs: list[RunOut]
    trend: list[dict]


class StatsOut(ORMBase):
    total_runs: int
    page_coverage: float
    avg_diff_rate: float
    defect_close_rate: float
    rank: list[dict]


class ReportOut(ORMBase):
    code: str
    period_start: str
    period_end: str
    generated_by: str
    total_pages: int
    diff_pages: int
    accepted_baselines: int
    linked_defects: int
    diff_details: list[dict]
