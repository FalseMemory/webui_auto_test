export interface User {
  id: number;
  username: string;
  displayName: string;
  role: "engineer" | "developer" | "lead";
  roleLabel: string;
}

export interface IgnoreRegion {
  id: number;
  pageId: number;
  name: string;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface CaseStep {
  id: number;
  pageId: number;
  seq: number;
  action: string;
  selector: string | null;
  value: string | null;
  optional: number;
  note: string | null;
}

export interface TestCase {
  id: number;
  /** 用例编号（TC-YYYYMMDD-NNN） */
  code: string;
  /** 用例名称 */
  name: string;
  /** 用例描述 */
  description: string | null;
  /** 前置条件 */
  preconditions: string | null;
  /** 预期结果 */
  expectedResult: string | null;
  /** 优先级 P0 | P1 | P2 */
  priority: "P0" | "P1" | "P2";
  /** 被测地址 */
  url: string;
  viewportWidth: number;
  viewportHeight: number;
  waitCondition: string;
  waitSelector: string | null;
  waitTimeoutMs: number;
  authConfig: Record<string, unknown>;
  browsers: string;
  enabled: boolean;
  /** 最近一次执行结果 */
  lastRunStatus: "pending" | "running" | "passed" | "diff" | "error" | null;
  lastRunAt: string | null;
  lastDiffRate: number | null;
  createdBy: number | null;
  createdByName: string | null;
  createdAt: string;
  updatedBy: number | null;
  updatedByName: string | null;
  updatedAt: string;
  ignoreRegions: IgnoreRegion[];
  lastBaselineAt: string | null;
  stepCount: number;
  customCode: string | null;
}

export interface Run {
  id: number;
  code: string;
  pageId: number;
  caseName: string | null;
  browser: string;
  viewportWidth: number;
  viewportHeight: number;
  status: "pending" | "running" | "passed" | "diff" | "error";
  diffRate: number;
  errorMessage: string | null;
  triggeredBy: number | null;
  startedAt: string | null;
  finishedAt: string | null;
  createdAt: string;
}

export interface DiffRegion {
  x: number;
  y: number;
  width: number;
  height: number;
  level: string;
  severity: string;
  description: string;
}

export interface Diff {
  id: number;
  runId: number;
  runCode: string | null;
  pageId: number;
  caseName: string | null;
  browser: string | null;
  viewportWidth: number | null;
  viewportHeight: number | null;
  pixelDiffRate: number;
  layoutDiffCount: number;
  contentDiffCount: number;
  regions: DiffRegion[];
  status: "pending" | "accepted" | "defect" | "ignored";
  reviewNote: string | null;
  reviewedBy: number | null;
  reviewedAt: string | null;
  createdAt: string;
}

export interface Defect {
  id: number;
  code: string;
  title: string;
  description: string | null;
  pageId: number | null;
  caseName: string | null;
  diffResultId: number | null;
  severity: "severe" | "minor";
  status: "open" | "fixing" | "pending_regression" | "verified" | "closed";
  source: "auto" | "manual";
  assigneeId: number | null;
  createdBy: number | null;
  fixNote: string | null;
  createdAt: string;
  updatedAt: string;
  fixedAt: string | null;
  verifiedAt: string | null;
  closedAt: string | null;
}

export interface Dashboard {
  totalPages: number;
  totalBaselines: number;
  pendingDiffs: number;
  openDefects: number;
  recentRuns: Run[];
  trend: { date: string; diffRate: number; status: string }[];
}

export interface Stats {
  totalRuns: number;
  pageCoverage: number;
  avgDiffRate: number;
  defectCloseRate: number;
  rank: { pageId: number; caseName: string; diffRate: number }[];
}

export interface Report {
  code: string;
  periodStart: string;
  periodEnd: string;
  generatedBy: string;
  totalPages: number;
  diffPages: number;
  acceptedBaselines: number;
  linkedDefects: number;
  diffDetails: {
    caseName: string;
    pixelDiffRate: number;
    regionCount: number;
    layoutDiffCount: number;
    contentDiffCount: number;
    status: string;
    reviewNote: string | null;
    reviewedAt: string | null;
  }[];
}

export interface PageStepIn {
  action: string;
  selector?: string | null;
  value?: string | null;
  optional?: boolean;
  note?: string | null;
}

export type StepDraft = PageStepIn;

export interface RecorderStart {
  sessionId: string;
  url: string;
  title: string;
  viewport: { width: number; height: number };
}

export interface RecorderState {
  url: string;
  title: string;
  steps: PageStepIn[];
}

export interface AiSettings {
  ai_base_url: string;
  ai_model: string;
  ai_has_key: boolean;
  ai_key_hint: string;
}
