import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { apiCases, apiRuns } from "../api/client";
import type { Run, TestCase } from "../api/types";
import { can, useAuth } from "../auth";
import CaseRegionsPanel from "../components/CaseRegionsPanel";
import CaseScriptPanel from "../components/CaseScriptPanel";
import CaseStepsPanel from "../components/CaseStepsPanel";
import { useConfirm, useToast } from "../ui";

type TabKey = "overview" | "script" | "steps" | "regions";

const TABS: { key: TabKey; label: string }[] = [
  { key: "overview", label: "概览" },
  { key: "script", label: "用例脚本" },
  { key: "steps", label: "步骤列表" },
  { key: "regions", label: "忽略区域" },
];

const STATUS_LABEL: Record<string, string> = {
  passed: "通过",
  diff: "有差异",
  error: "失败",
  running: "执行中",
  pending: "等待",
};

function statusClass(s: string | null): string {
  if (s === "passed") return "tag !bg-ok/15 !text-ok";
  if (s === "diff") return "tag !bg-warn/15 !text-warn";
  if (s === "error") return "tag !bg-bad/15 !text-bad";
  return "tag";
}

/** 读取 ?tab= 参数，非法值回落到概览 */
function parseTab(raw: string | null): TabKey {
  return TABS.some((t) => t.key === raw) ? (raw as TabKey) : "overview";
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-xs text-mute">{label}</span>
      <div className="text-[13px] text-fg leading-relaxed break-all">{children}</div>
    </div>
  );
}

function Readiness({ item, onEdit, onTab }: { item: TestCase; onEdit: () => void; onTab: (tab: TabKey) => void }) {
  const hasScript = item.stepCount > 0 || Boolean(item.customCode?.trim());
  const checks = [
    ["基本信息", Boolean(item.name.trim() && item.url.trim()), "编辑基本信息"],
    ["执行配置", Boolean(item.viewportWidth >= 320 && item.viewportHeight >= 320 && item.browsers.trim()), "编辑执行配置"],
    ["步骤或脚本", hasScript, "录制或编辑脚本"],
    ["忽略区域", item.ignoreRegions.length > 0, "可选配置"],
    ["基线", Boolean(item.lastBaselineAt), "首次执行生成基线"],
  ] as const;
  const runnable = checks[0][1] && checks[1][1];
  return <div className="card p-5 space-y-3"><div className="flex items-center justify-between"><div><div className="text-[13px] font-medium text-fg">配置检查</div><div className="text-xs text-mute mt-1">基础信息和执行配置完成后即可执行截图；步骤、脚本和基线可在工作台继续补充。</div></div><span className={runnable ? "tag !bg-ok/15 !text-ok" : "tag !bg-bad/15 !text-bad"}>{runnable ? "可执行" : "不可执行"}</span></div><div className="grid grid-cols-1 md:grid-cols-2 gap-2">{checks.map(([label, ok, hint]) => <div key={label} className="flex items-center justify-between rounded-lg bg-soft border border-line px-3 py-2 text-xs"><span className={ok ? "text-ok" : "text-warn"}>{ok ? "✓" : "○"} {label}</span><button type="button" className={ok ? "text-mute" : "text-primary hover:underline"} onClick={() => { if (ok) return; if (label === "基本信息" || label === "执行配置") onEdit(); else if (label === "步骤或脚本") onTab("script"); else if (label === "忽略区域") onTab("regions"); }}>{ok ? "已配置" : hint}</button></div>)}</div></div>;
}
function TextBlock({ label, value }: { label: string; value: string | null }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-xs text-mute">{label}</span>
      <div className="text-[13px] text-sub leading-relaxed whitespace-pre-wrap">
        {value?.trim() ? value : <span className="text-mute">（未填写）</span>}
      </div>
    </div>
  );
}

/**
 * 用例工作台：把「高级操作 / 脚本步骤 / 忽略区域」从浮窗收拢到独立页面。
 * 路由 /cases/:caseId?tab=overview|script|steps|regions
 */
export default function CaseWorkspace() {
  const { caseId } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const toast = useToast();
  const { confirm, confirmElement } = useConfirm();

  const tab = parseTab(searchParams.get("tab"));
  const [item, setItem] = useState<TestCase | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [running, setRunning] = useState<string | null>(null);

  const editable = can.managePage(user);
  const id = Number(caseId);

  const load = useCallback(async () => {
    if (!Number.isFinite(id) || id <= 0) {
      setItem(null);
      setLoadError("用例 ID 无效");
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      // 列表接口一次返回全量（含步骤数/忽略区域/最近结果），避免额外拼装
      const list = await apiCases.list();
      const found = list.find((c) => c.id === id) ?? null;
      setItem(found);
      setLoadError(found ? null : "用例不存在或已被删除");
      const r = await apiRuns.list({ pageId: id, pageSize: 5 });
      setRuns(r.items);
    } catch (e) {
      setItem(null);
      setLoadError(e instanceof Error ? e.message : "加载用例失败");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  function switchTab(key: TabKey) {
    setSearchParams(key === "overview" ? {} : { tab: key }, { replace: true });
  }

  async function onRun(browser: string) {
    if (!item) return;
    if (!item.url.trim() || item.viewportWidth < 320 || item.viewportHeight < 320 || !item.browsers.trim()) {
      toast.error("请先完善基本信息和执行配置");
      switchTab("overview");
      return;
    }
    setRunning(browser);
    try {
      const run = await apiRuns.create(item.id, browser);
      if (run.status === "error") {
        toast.error(`任务 ${run.code}：${run.errorMessage ?? "执行失败"}`);
      } else {
        toast.success(
          `任务 ${run.code} 完成，状态：${run.status === "diff" ? "发现差异" : "通过"}`,
        );
      }
      await load();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "执行失败");
    } finally {
      setRunning(null);
    }
  }

  function onDelete() {
    if (!item) return;
    confirm({
      title: "删除用例",
      message: `确认删除用例「${item.name}」（${item.code}）？若已有测试记录将无法删除。`,
      confirmText: "删除",
      tone: "danger",
      onConfirm: () => {
        apiCases
          .remove(item.id)
          .then(() => {
            toast.success("已删除");
            navigate("/cases");
          })
          .catch((e) => toast.error(e instanceof Error ? e.message : "删除失败"));
      },
    });
  }

  // ---------- 空态 / 加载态 ----------
  if (loading) {
    return <div className="card p-10 text-center text-[13px] text-mute">加载中…</div>;
  }
  if (!item) {
    return (
      <div className="card p-10 flex flex-col items-center gap-4">
        <span className="text-sm text-sub">{loadError ?? "用例不存在或无权限访问"}</span>
        <button className="btn-primary" onClick={() => navigate("/cases")}>
          返回用例管理
        </button>
      </div>
    );
  }

  const browsers = item.browsers
    .split(",")
    .map((b) => b.trim())
    .filter(Boolean);

  return (
    <div className="flex flex-col gap-6">
      {/* ---------- 页头 ---------- */}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div className="flex flex-col gap-1.5 min-w-0">
          <div className="flex items-center gap-2 text-xs text-mute">
            <button className="cursor-pointer hover:text-primary" onClick={() => navigate("/cases")}>
              用例管理
            </button>
            <span>/</span>
            <span className="font-mono">{item.code}</span>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-lg font-semibold text-fg">{item.name}</span>
            <span
              className={
                item.priority === "P0"
                  ? "tag !bg-bad/15 !text-bad"
                  : item.priority === "P1"
                    ? "tag !bg-warn/15 !text-warn"
                    : "tag"
              }
            >
              {item.priority}
            </span>
            <span className={statusClass(item.lastRunStatus)}>
              {item.lastRunStatus ? (STATUS_LABEL[item.lastRunStatus] ?? item.lastRunStatus) : "未执行"}
            </span>
            {item.lastDiffRate !== null && (
              <span className="font-mono text-xs text-mute">
                差异 {(item.lastDiffRate * 100).toFixed(2)}%
              </span>
            )}
          </div>
          <div className="text-xs font-mono text-mid break-all">{item.url}</div>
        </div>

        <div className="flex items-center gap-2 flex-wrap shrink-0">
          {can.runTest(user) &&
            browsers.map((b) => (
              <button
                key={b}
                className="btn-primary !h-8 text-xs"
                disabled={running !== null}
                onClick={() => void onRun(b)}
              >
                {running === b ? "执行中…" : `执行 ${b}`}
              </button>
            ))}
          {editable && (
            <button
              className="btn-outline !h-8 text-xs"
              onClick={() => navigate(`/cases/${item.id}/edit`)}
            >
              编辑
            </button>
          )}
          {can.deleteAnything(user) && (
            <button className="btn-outline !h-8 text-xs !text-bad" onClick={onDelete}>
              删除
            </button>
          )}
        </div>
      </div>

      {/* ---------- 页签 ---------- */}
      <div className="flex items-center gap-2 border-b border-line pb-2 flex-wrap">
        {TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => switchTab(t.key)}
            className={
              tab === t.key
                ? "px-3 py-1.5 rounded-lg text-xs font-medium bg-primary text-white cursor-pointer"
                : "px-3 py-1.5 rounded-lg text-xs bg-soft border border-line text-sub cursor-pointer"
            }
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* ---------- 概览 ---------- */}
      {tab === "overview" && (
        <div className="flex flex-col gap-4">
          <Readiness item={item} onEdit={() => navigate(`/cases/${item.id}/edit`)} onTab={switchTab} />

          <div className="card p-5 grid grid-cols-2 gap-4">
            <Field label="用例编号">
              <span className="font-mono">{item.code}</span>
            </Field>
            <Field label="用例名称">{item.name}</Field>
            <Field label="优先级">{item.priority}</Field>
            <Field label="被测地址">
              <span className="font-mono">{item.url}</span>
            </Field>
            <Field label="视口">
              {item.viewportWidth} × {item.viewportHeight}
            </Field>
            <Field label="等待条件">
              {item.waitCondition}
              {item.waitSelector ? ` · ${item.waitSelector}` : ""}
              <span className="text-mute"> · 超时 {item.waitTimeoutMs}ms</span>
            </Field>
            <Field label="浏览器">{browsers.join("、")}</Field>
            <Field label="忽略区域">
              {item.ignoreRegions.length > 0 ? `${item.ignoreRegions.length} 处` : "无"}
            </Field>
            <Field label="用例脚本步骤">{item.stepCount} 条</Field>
            <Field label="最近基线">{item.lastBaselineAt ?? "暂无基线"}</Field>
          </div>

          <div className="card p-5 grid grid-cols-3 gap-4">
            <TextBlock label="用例描述" value={item.description} />
            <TextBlock label="前置条件" value={item.preconditions} />
            <TextBlock label="预期结果" value={item.expectedResult} />
          </div>

          <div className="card p-5 flex flex-col gap-3">
            <div className="text-[13px] font-medium text-fg">最近执行结果</div>
            {runs.length === 0 ? (
              <div className="text-xs text-mute">该用例还没有执行记录</div>
            ) : (
              <div className="flex flex-col gap-2">
                {runs.map((r) => (
                  <div
                    key={r.id}
                    className="flex items-center justify-between text-xs text-sub px-3 py-2 rounded-lg bg-soft border border-line"
                  >
                    <span className="flex items-center gap-2">
                      <span className="font-mono">{r.code}</span>
                      <span className="tag">{r.browser}</span>
                      <span className={statusClass(r.status)}>
                        {STATUS_LABEL[r.status] ?? r.status}
                      </span>
                      {r.status !== "error" && (
                        <span className="font-mono text-mute">
                          差异 {(r.diffRate * 100).toFixed(2)}%
                        </span>
                      )}
                    </span>
                    <span className="text-mute">
                      {r.finishedAt ?? r.createdAt}
                      {r.errorMessage ? ` · ${r.errorMessage}` : ""}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card p-5 grid grid-cols-2 gap-4 text-xs text-mute">
            <span>
              创建：{item.createdByName ?? "-"} · {item.createdAt.slice(0, 16)}
            </span>
            <span>
              更新：{item.updatedByName ?? item.createdByName ?? "-"} ·{" "}
              {item.updatedAt.slice(0, 16)}
            </span>
          </div>
        </div>
      )}

      {/* ---------- 用例脚本（录制 / 手写+调试 / AI 生成） ---------- */}
      {tab === "script" && (
        <div className="card p-5">
          <CaseScriptPanel page={item} onSaved={() => void load()} />
          <div className="text-[11px] text-mute mt-4 pt-3 border-t border-line">
            提示：三种方式产出的都是「用例脚本」，会与基线对比一起决定截图结果。步骤列表的精细编辑请切到「步骤列表」页签。
          </div>
        </div>
      )}

      {/* ---------- 步骤列表 ---------- */}
      {tab === "steps" && (
        <div className="card p-5">
          <CaseStepsPanel pageId={item.id} editable={editable} onSaved={() => void load()} />
        </div>
      )}

      {/* ---------- 忽略区域 ---------- */}
      {tab === "regions" && (
        <div className="card p-5">
          <CaseRegionsPanel pageId={item.id} editable={editable} onChanged={() => void load()} />
        </div>
      )}
      {confirmElement}
    </div>
  );
}






