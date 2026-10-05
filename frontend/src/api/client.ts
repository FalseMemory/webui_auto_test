import type {
  Dashboard,
  Defect,
  Diff,
  IgnoreRegion,
  TestCase,
  CaseStep,
  Report,
  Run,
  Stats,
  User,
} from "./types";

const TOKEN_KEY = "vrt_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
}

function formatApiError(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((entry) => {
      if (typeof entry === "string") return entry;
      if (entry && typeof entry === "object") {
        const item = entry as { loc?: unknown; msg?: unknown };
        const loc = Array.isArray(item.loc) ? item.loc.filter((part) => part !== "body").join(".") : "";
        const msg = typeof item.msg === "string" ? item.msg : "请求参数无效";
        return loc ? `字段 ${loc}：${msg}` : msg;
      }
      return "请求参数无效";
    }).filter(Boolean).join("；");
  }
  if (detail && typeof detail === "object" && typeof (detail as { message?: unknown }).message === "string") {
    return (detail as { message: string }).message;
  }
  return "";
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init?.headers as Record<string, string> | undefined),
  };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const resp = await fetch(path, { ...init, headers });
  if (resp.status === 204) return undefined as T;
  const text = await resp.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!resp.ok) {
    const rawDetail =
      typeof data === "object" && data !== null && "detail" in data
        ? (data as { detail: unknown }).detail
        : undefined;
    const detail = formatApiError(rawDetail) || `请求失败（${resp.status}）`;
    throw new ApiError(resp.status, detail);
  }
  return data as T;
}

function qs(params: Record<string, string | number | undefined>): string {
  const entries = Object.entries(params).filter(
    ([, v]) => v !== undefined && v !== "",
  );
  if (entries.length === 0) return "";
  return "?" + new URLSearchParams(Object.fromEntries(
    entries.map(([k, v]) => [k, String(v)]),
  )).toString();
}

export interface PageStepIn {
  action: string;
  selector?: string | null;
  value?: string | null;
  optional?: boolean;
  note?: string | null;
}

export interface Paged<T> {
  total: number;
  page: number;
  pageSize: number;
  items: T[];
}

/** 导出/截图等 <a>/<img> 场景：token 走查询参数 */
export function authedUrl(path: string): string {
  return `${path}?token=${getToken() ?? ""}`;
}

// ---------- auth ----------
export const apiAuth = {
  login: (username: string, password: string) =>
    request<{ accessToken: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  me: () => request<User>("/api/auth/me"),
};

// ---------- pages ----------
/** 用例新增/修改载荷：编号可传 null 表示自动生成 */
export type TestCasePayload = Partial<Omit<TestCase, "code">> & { code?: string | null };

export const apiCases = {
  list: (keyword?: string) =>
    request<TestCase[]>("/api/cases" + qs({ keyword })),
  create: (body: TestCasePayload) =>
    request<TestCase>("/api/cases", { method: "POST", body: JSON.stringify(body) }),
  update: (id: number, body: TestCasePayload) =>
    request<TestCase>(`/api/cases/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  remove: (id: number) =>
    request<void>(`/api/cases/${id}`, { method: "DELETE" }),
  steps: (pageId: number) => request<CaseStep[]>(`/api/cases/${pageId}/steps`),
  saveSteps: (pageId: number, steps: PageStepIn[]) =>
    request<CaseStep[]>(`/api/cases/${pageId}/steps`, {
      method: "PUT",
      body: JSON.stringify(steps),
    }),
  listIgnoreRegions: (pageId: number) =>
    request<IgnoreRegion[]>(`/api/cases/${pageId}/ignore-regions`),
  addIgnoreRegion: (pageId: number, body: Omit<IgnoreRegion, "id" | "pageId">) =>
    request<IgnoreRegion>(`/api/cases/${pageId}/ignore-regions`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  removeIgnoreRegion: (pageId: number, regionId: number) =>
    request<void>(`/api/cases/${pageId}/ignore-regions/${regionId}`, { method: "DELETE" }),
};

// ---------- runs ----------
export interface RunQuery {
  pageId?: number;
  browser?: string;
  status?: string;
  keyword?: string;
  page?: number;
  pageSize?: number;
}

export const apiRuns = {
  list: (q: RunQuery = {}) =>
    request<Paged<Run>>("/api/runs" + qs(q as Record<string, string | number | undefined>)),
  create: (pageId: number, browser: string) =>
    request<Run>("/api/runs", {
      method: "POST",
      body: JSON.stringify({ page_id: pageId, browser }),
    }),
  screenshotUrl: (runId: number, kind: "baseline" | "current" | "diff") =>
    authedUrl(`/api/runs/${runId}/screenshots/${kind}`),
};

// ---------- diffs ----------
export interface DiffQuery {
  status?: string;
  pageId?: number;
  browser?: string;
  keyword?: string;
  page?: number;
  pageSize?: number;
}

export const apiDiffs = {
  list: (q: DiffQuery = {}) =>
    request<Paged<Diff>>("/api/diffs" + qs(q as Record<string, string | number | undefined>)),
  review: (
    id: number,
    action: "accepted" | "defect" | "ignored",
    note?: string,
    severity?: string,
  ) =>
    request<Diff>(`/api/diffs/${id}/review`, {
      method: "POST",
      body: JSON.stringify({ action, note, severity }),
    }),
};

// ---------- defects ----------
export const apiDefects = {
  list: (status?: string) =>
    request<Defect[]>("/api/defects" + qs({ status })),
  create: (body: Partial<Defect>) =>
    request<Defect>("/api/defects", { method: "POST", body: JSON.stringify(body) }),
  transition: (id: number, action: string, note?: string) =>
    request<Defect>(`/api/defects/${id}/transition`, {
      method: "POST",
      body: JSON.stringify({ action, note }),
    }),
  remove: (id: number) =>
    request<void>(`/api/defects/${id}`, { method: "DELETE" }),
};

// ---------- analytics ----------
export const apiAnalytics = {
  dashboard: () => request<Dashboard>("/api/analytics/dashboard"),
  stats: () => request<Stats>("/api/analytics/stats"),
  report: () => request<Report>("/api/analytics/report"),
};


