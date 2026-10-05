import { authedUrl, request } from "./client";
import type {
  AiSettings,
  TestCase,
  PageStepIn,
  RecorderState,
  RecorderStart,
  StepDraft,
} from "./types";

/** 高级操作：脚本导入解析 / 手写调试 / AI 生成 / 录制器 */
export const apiOps = {
  // ---- 录制器 ----
  recorderStart: (pageId: number, browser = "chromium") =>
    request<RecorderStart>("/api/recorder/start", {
      method: "POST",
      body: JSON.stringify({ page_id: pageId, browser }),
    }),
  recorderShot: (sid: string) => authedUrl(`/api/recorder/${sid}/shot`),
  recorderState: (sid: string) => request<RecorderState>(`/api/recorder/${sid}/state`),
  recorderClick: (sid: string, x: number, y: number) =>
    request<{ step: PageStepIn; resolved: { selector: string; tag: string; text: string }; needInput: boolean }>(
      `/api/recorder/${sid}/click`,
      { method: "POST", body: JSON.stringify({ x, y }) },
    ),
  recorderType: (sid: string, selector: string, text: string) =>
    request<{ step: PageStepIn }>(`/api/recorder/${sid}/type`, {
      method: "POST",
      body: JSON.stringify({ selector, text }),
    }),
  recorderKey: (sid: string, keyName: string, selector?: string) =>
    request<{ step: PageStepIn }>(`/api/recorder/${sid}/key`, {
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
