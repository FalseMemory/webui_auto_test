import { ApiError, authedUrl, getToken, request } from "./client";
import type {
  AiSettings,
  TestCase,
  PageStepIn,
  RecorderState,
  RecorderStart,
  StepDraft,
} from "./types";

/** 录制器单步响应：merged=true 表示与上一步相同、已替换而非追加 */
export interface RecorderStepResult {
  step: PageStepIn;
  merged: boolean;
}

/** 高级操作：脚本导入解析 / 手写调试 / AI 生成 / 录制器 */
export const apiOps = {
  // ---- 录制器 ----
  recorderStart: (pageId: number, browser = "chromium") =>
    request<RecorderStart>("/api/recorder/start", {
      method: "POST",
      body: JSON.stringify({ page_id: pageId, browser }),
    }),
  /** 直接可放进 <img src> 的地址（token 走查询参数） */
  recorderShot: (sid: string) => authedUrl(`/api/recorder/${sid}/shot`),
  /**
   * 拉取一帧录制画面并返回 Blob。
   *
   * 用 fetch + Authorization 头代替 <img src>，好处：
   * 1. 能带 Header，不依赖 ?token= 兜底；
   * 2. 可以判断 HTTP 状态并给出中文错误，而不是静默显示破图；
   * 3. 配合 createObjectURL 可精确控制缓存与内存释放。
   */
  recorderShotBlob: async (sid: string): Promise<Blob> => {
    const token = getToken();
    const headers: Record<string, string> = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    const resp = await fetch(`/api/recorder/${sid}/shot`, {
      headers,
      cache: "no-store",
    });
    if (!resp.ok) {
      let detail = `画面加载失败（HTTP ${resp.status}）`;
      try {
        const data = (await resp.json()) as { detail?: string };
        if (data?.detail) detail = data.detail;
      } catch {
        /* 响应体不是 JSON，沿用默认文案 */
      }
      throw new ApiError(resp.status, detail);
    }
    return await resp.blob();
  },
  recorderState: (sid: string) => request<RecorderState>(`/api/recorder/${sid}/state`),
  recorderClick: (sid: string, x: number, y: number) =>
    request<RecorderStepResult & { resolved: { selector: string; tag: string; text: string }; needInput: boolean }>(
      `/api/recorder/${sid}/click`,
      { method: "POST", body: JSON.stringify({ x, y }) },
    ),
  recorderType: (sid: string, selector: string, text: string) =>
    request<RecorderStepResult>(`/api/recorder/${sid}/type`, {
      method: "POST",
      body: JSON.stringify({ selector, text }),
    }),
  recorderKey: (sid: string, keyName: string, selector?: string) =>
    request<RecorderStepResult>(`/api/recorder/${sid}/key`, {
      method: "POST",
      body: JSON.stringify({ key_name: keyName, selector: selector || null }),
    }),
  recorderSave: (sid: string) =>
    request<{ saved: number }>(`/api/recorder/${sid}/save`, { method: "POST" }),
  recorderClose: (sid: string) =>
    request<{ ok: boolean }>(`/api/recorder/${sid}`, { method: "DELETE" }),

  // ---- 脚本导入 / 手写调试 ----
  parseCode: (code: string) =>
    request<{ steps: StepDraft[]; warnings: string[]; goto: string | null }>("/api/ops/parse-code", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),
  readScript: (pageId: number) =>
    request<{ code: string }>(`/api/ops/script/${pageId}`),
  saveScript: (pageId: number, code: string) =>
    request<TestCase>(`/api/pages/${pageId}`, {
      method: "PATCH",
      body: JSON.stringify({ custom_code: code }),
    }),
  debugScript: (pageId: number, code: string) =>
    request<{ ok: boolean; log: string; error: string | null; screenshot: string | null; debugAt: string }>(
      "/api/ops/debug-script",
      { method: "POST", body: JSON.stringify({ page_id: pageId, code }) },
    ),

  // ---- AI ----
  aiSettings: () => request<AiSettings>("/api/ops/ai-settings"),
  saveAiSettings: (body: { ai_base_url?: string; ai_model?: string; ai_api_key?: string }) =>
    request<AiSettings>("/api/ops/ai-settings", { method: "PUT", body: JSON.stringify(body) }),
  aiGenerate: (pageId: number, trace: string) =>
    request<{ ok: boolean; error: string | null; steps: PageStepIn[]; dropped?: number }>(
      "/api/ops/ai-generate",
      { method: "POST", body: JSON.stringify({ page_id: pageId, trace }) },
    ),
};

export type { TestCase };
