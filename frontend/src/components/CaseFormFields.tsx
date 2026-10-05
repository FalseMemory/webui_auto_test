import type { TestCase } from "../api/types";

export const PRIORITIES = [
  { value: "P0", label: "P0 · 核心链路" },
  { value: "P1", label: "P1 · 重要功能" },
  { value: "P2", label: "P2 · 一般/演示" },
] as const;

export const WAIT_CONDITIONS = [
  { value: "load", label: "页面加载完成" },
  { value: "networkidle", label: "网络空闲" },
  { value: "selector", label: "等待指定选择器" },
] as const;

export const BROWSERS = [
  { value: "chromium", label: "Chromium" },
  { value: "firefox", label: "Firefox" },
  { value: "webkit", label: "WebKit" },
] as const;

export type CaseForm = {
  code: string;
  name: string;
  description: string;
  preconditions: string;
  expectedResult: string;
  priority: "P0" | "P1" | "P2";
  url: string;
  viewportWidth: number;
  viewportHeight: number;
  waitCondition: "load" | "networkidle" | "selector";
  waitSelector: string;
  waitTimeoutMs: number;
  browsers: string;
  authConfig?: Record<string, unknown>;
};

export const EMPTY_CASE_FORM: CaseForm = {
  code: "",
  name: "",
  description: "",
  preconditions: "",
  expectedResult: "",
  priority: "P1",
  url: "",
  viewportWidth: 1920,
  viewportHeight: 1080,
  waitCondition: "networkidle",
  waitSelector: "",
  waitTimeoutMs: 15000,
  browsers: "chromium",
};

export function toCaseForm(c: TestCase): CaseForm {
  return {
    code: c.code,
    name: c.name,
    description: c.description ?? "",
    preconditions: c.preconditions ?? "",
    expectedResult: c.expectedResult ?? "",
    priority: c.priority ?? "P1",
    url: c.url,
    viewportWidth: c.viewportWidth,
    viewportHeight: c.viewportHeight,
    waitCondition: (WAIT_CONDITIONS.some((item) => item.value === c.waitCondition)
      ? c.waitCondition
      : "networkidle") as CaseForm["waitCondition"],
    waitSelector: c.waitSelector ?? "",
    waitTimeoutMs: c.waitTimeoutMs ?? 15000,
    browsers: c.browsers,
    authConfig: c.authConfig,
  };
}

export function toPayload(form: CaseForm) {
  return {
    code: form.code.trim() || null,
    name: form.name.trim(),
    description: form.description.trim() || null,
    preconditions: form.preconditions.trim() || null,
    expectedResult: form.expectedResult.trim() || null,
    priority: form.priority,
    url: form.url.trim(),
    viewportWidth: Number(form.viewportWidth),
    viewportHeight: Number(form.viewportHeight),
    waitCondition: form.waitCondition,
    waitSelector: form.waitSelector.trim() || null,
    waitTimeoutMs: Number(form.waitTimeoutMs),
    browsers: form.browsers,
    ...(form.authConfig ? { authConfig: form.authConfig } : {}),
  };
}

export function parseBrowsers(value: string): string[] {
  return value.split(",").map((v) => v.trim().toLowerCase()).filter(Boolean);
}

export function validateCaseForm(form: CaseForm): Partial<Record<keyof CaseForm, string>> {
  const errors: Partial<Record<keyof CaseForm, string>> = {};
  if (!form.name.trim()) errors.name = "请填写用例名称";
  else if (form.name.trim().length > 100) errors.name = "用例名称不能超过 100 个字符";
  if (!form.url.trim()) errors.url = "请填写被测地址";
  else {
    try {
      const parsed = new URL(form.url.trim());
      if (!["http:", "https:"].includes(parsed.protocol) || !parsed.hostname) errors.url = "请输入有效的 http/https URL";
    } catch { errors.url = "请输入有效的 http/https URL"; }
  }
  if (!Number.isInteger(Number(form.viewportWidth)) || Number(form.viewportWidth) < 320 || Number(form.viewportWidth) > 7680) errors.viewportWidth = "宽度需在 320~7680 之间";
  if (!Number.isInteger(Number(form.viewportHeight)) || Number(form.viewportHeight) < 320 || Number(form.viewportHeight) > 7680) errors.viewportHeight = "高度需在 320~7680 之间";
  const browsers = parseBrowsers(form.browsers);
  if (!browsers.length) errors.browsers = "至少选择一个浏览器";
  else if (browsers.some((b) => !BROWSERS.some((item) => item.value === b))) errors.browsers = "浏览器仅支持 Chromium、Firefox、WebKit";
  if (form.waitCondition === "selector" && !form.waitSelector.trim()) errors.waitSelector = "选择器等待模式必须填写选择器";
  if (!Number.isInteger(Number(form.waitTimeoutMs)) || Number(form.waitTimeoutMs) < 100 || Number(form.waitTimeoutMs) > 120000) errors.waitTimeoutMs = "等待超时需在 100~120000ms 之间";
  if (form.code.trim() && !/^[A-Za-z0-9_-]{1,50}$/.test(form.code.trim())) errors.code = "编号仅支持字母、数字、连字符和下划线";
  return errors;
}

export default function CaseFormFields({ form, onChange, errors = {}, showCodeHint = true }: {
  form: CaseForm;
  onChange: (next: CaseForm) => void;
  errors?: Partial<Record<keyof CaseForm, string>>;
  showCodeHint?: boolean;
}) {
  const set = (patch: Partial<CaseForm>) => onChange({ ...form, ...patch });
  const field = (key: keyof CaseForm) => errors[key] ? <span className="text-[11px] text-bad mt-1">{errors[key]}</span> : null;
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
      <label className="text-xs text-sub">用例编号<input className="input mt-1 font-mono" placeholder={showCodeHint ? "留空自动生成 TC-日期-序号" : ""} value={form.code} onChange={(e) => set({ code: e.target.value })} />{showCodeHint && <span className="text-[11px] text-mute">留空由系统自动生成，例如 TC-20261005-001</span>}{field("code")}</label>
      <label className="text-xs text-sub">用例名称 <span className="text-bad">*</span><input className="input mt-1" value={form.name} onChange={(e) => set({ name: e.target.value })} />{field("name")}</label>
      <label className="text-xs text-sub">优先级<select className="input mt-1" value={form.priority} onChange={(e) => set({ priority: e.target.value as CaseForm["priority"] })}>{PRIORITIES.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}</select></label>
      <label className="text-xs text-sub">被测地址 <span className="text-bad">*</span><input className="input mt-1 font-mono" placeholder="https://example.com" value={form.url} onChange={(e) => set({ url: e.target.value })} />{field("url")}</label>
      <label className="text-xs text-sub md:col-span-2">用例描述<textarea className="input mt-1 !h-20 resize-none" value={form.description} onChange={(e) => set({ description: e.target.value })} /></label>
      <label className="text-xs text-sub">前置条件<textarea className="input mt-1 !h-20 resize-none" value={form.preconditions} onChange={(e) => set({ preconditions: e.target.value })} /></label>
      <label className="text-xs text-sub">预期结果<textarea className="input mt-1 !h-20 resize-none" value={form.expectedResult} onChange={(e) => set({ expectedResult: e.target.value })} /></label>
      <label className="text-xs text-sub">视口（宽 × 高）<div className="flex gap-2 mt-1"><input className="input" type="number" min="320" max="7680" value={form.viewportWidth} onChange={(e) => set({ viewportWidth: Number(e.target.value) })} /><input className="input" type="number" min="320" max="7680" value={form.viewportHeight} onChange={(e) => set({ viewportHeight: Number(e.target.value) })} /></div>{field("viewportWidth") || field("viewportHeight")}</label>
      <label className="text-xs text-sub">等待条件<select className="input mt-1" value={form.waitCondition} onChange={(e) => set({ waitCondition: e.target.value as CaseForm["waitCondition"] })}>{WAIT_CONDITIONS.map((w) => <option key={w.value} value={w.value}>{w.label}</option>)}</select></label>
      <label className="text-xs text-sub">等待选择器 {form.waitCondition === "selector" && <span className="text-bad">*</span>}<input className="input mt-1 font-mono" placeholder="#app .content" value={form.waitSelector} onChange={(e) => set({ waitSelector: e.target.value })} disabled={form.waitCondition !== "selector"} />{field("waitSelector")}</label>
      <label className="text-xs text-sub">等待超时（毫秒）<input className="input mt-1" type="number" min="100" max="120000" step="100" value={form.waitTimeoutMs} onChange={(e) => set({ waitTimeoutMs: Number(e.target.value) })} />{field("waitTimeoutMs")}</label>
      <fieldset className="text-xs text-sub md:col-span-2"><legend>浏览器 <span className="text-bad">*</span></legend><div className="flex flex-wrap gap-3 mt-2">{BROWSERS.map((browser) => { const selected = parseBrowsers(form.browsers).includes(browser.value); return <label key={browser.value} className="flex items-center gap-2 text-sm text-fg"><input type="checkbox" checked={selected} onChange={() => { const next = selected ? parseBrowsers(form.browsers).filter((v) => v !== browser.value) : [...parseBrowsers(form.browsers), browser.value]; set({ browsers: next.join(",") }); }} />{browser.label}</label>; })}</div>{field("browsers")}</fieldset>
    </div>
  );
}

