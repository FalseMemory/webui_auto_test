import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiCases, apiRuns } from "../api/client";
import type { TestCase } from "../api/types";
import { can, useAuth } from "../auth";
import { useConfirm, useToast } from "../ui";

export default function CaseManage() {
  const { user } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const { confirm, confirmElement } = useConfirm();
  const editable = can.managePage(user);

  const [cases, setCases] = useState<TestCase[]>([]);
  const [keyword, setKeyword] = useState("");
  const [runningPage, setRunningPage] = useState<number | null>(null);

  const load = useCallback((kw?: string) => {
    apiCases
      .list(kw)
      .then(setCases)
      .catch((e) => toast.error(e instanceof Error ? e.message : "加载失败"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function onDelete(page: TestCase) {
    confirm({
      title: "删除用例",
      message: `确认删除用例「${page.name}」（${page.code}）？若已有测试记录将无法删除。`,
      confirmText: "删除",
      tone: "danger",
      onConfirm: () => {
        apiCases
          .remove(page.id)
          .then(() => {
            toast.success("已删除");
            load();
          })
          .catch((err) => toast.error(err instanceof Error ? err.message : "删除失败"));
      },
    });
  }

  async function onRun(page: TestCase, browser: string) {
    setRunningPage(page.id);
    try {
      const run = await apiRuns.create(page.id, browser);
      if (run.status === "error") {
        toast.error(`任务 ${run.code}：${run.errorMessage ?? "执行失败"}`);
      } else {
        toast.success(
          `任务 ${run.code} 完成，状态：${run.status === "diff" ? "发现差异" : "通过"}`,
        );
      }
      load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "执行失败");
    } finally {
      setRunningPage(null);
    }
  }

  /** 统一跳转到用例工作台；tab 决定落地页签 */
  const openWorkspace = (id: number, tab: "overview" | "script" | "steps" | "regions") =>
    navigate(tab === "overview" ? `/cases/${id}` : `/cases/${id}?tab=${tab}`);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <input
            className="input !h-9 !w-60"
            placeholder="搜索用例名称 / URL"
            value={keyword}
            onChange={(e) => {
              setKeyword(e.target.value);
              load(e.target.value);
            }}
          />
        </div>
        {editable && (
          <button className="btn-primary" onClick={() => navigate("/cases/new")}>
            + 新建用例
          </button>
        )}
      </div>


      <div className="grid grid-cols-3 gap-4">
        {cases.map((p) => {
          const browserList = p.browsers.split(",").map((b) => b.trim()).filter(Boolean);
          // 仅子域名（app.example.com）算占位；example.com 本身是真实站点
          const isPlaceholder = /^(https?:\/\/)?[^/]*\.example\.com(\/|$|:)/.test(p.url);
          return (
            <div key={p.id} className="card p-4 flex flex-col gap-2.5">
              <div className="flex items-start justify-between gap-2">
                <button
                  className="flex flex-col gap-1 text-left cursor-pointer hover:opacity-80"
                  onClick={() => openWorkspace(p.id, "overview")}
                >
                  <span className="text-sm font-medium text-fg">{p.name}</span>
                  <span className="text-[11px] font-mono text-mute">用例编号 {p.code}</span>
                </button>
                <span
                  className={
                    p.priority === "P0"
                      ? "tag !bg-bad/15 !text-bad"
                      : p.priority === "P1"
                        ? "tag !bg-warn/15 !text-warn"
                        : "tag"
                  }
                >
                  {p.priority}
                </span>
              </div>
              {p.description && (
                <div className="text-xs text-sub leading-relaxed line-clamp-2">{p.description}</div>
              )}
              {(p.preconditions || p.expectedResult) && (
                <div className="text-[11px] text-mute leading-relaxed flex flex-col gap-0.5">
                  {p.preconditions && <span>前置：{p.preconditions}</span>}
                  {p.expectedResult && <span>预期：{p.expectedResult}</span>}
                </div>
              )}
              <div className="text-xs font-mono text-mid break-all">{p.url}</div>
              <div className="flex items-center gap-2 text-xs">
                <span
                  className={
                    p.lastRunStatus === "passed"
                      ? "tag !bg-ok/15 !text-ok"
                      : p.lastRunStatus === "diff"
                        ? "tag !bg-warn/15 !text-warn"
                        : p.lastRunStatus === "error"
                          ? "tag !bg-bad/15 !text-bad"
                          : "tag"
                  }
                >
                  {p.lastRunStatus
                    ? { passed: "通过", diff: "有差异", error: "失败", running: "执行中", pending: "等待" }[
                        p.lastRunStatus
                      ]
                    : "未执行"}
                </span>
                {p.lastDiffRate !== null && (
                  <span className="font-mono text-mute">差异 {(p.lastDiffRate * 100).toFixed(2)}%</span>
                )}
                {p.lastRunAt && <span className="text-mute">{p.lastRunAt.slice(5, 16)}</span>}
              </div>
              {isPlaceholder && (
                <div className="text-xs text-warn bg-primarysoft rounded-lg px-2 py-1.5">
                  ⚠ 演示占位地址，无法截图。请改成真实 URL，或使用百度首页 / Example 静态页 / 腾讯网
                </div>
              )}
              <div className="flex gap-2">
                <span className="tag">{p.viewportWidth}×{p.viewportHeight}</span>
                {browserList.map((b) => (
                  <span key={b} className="tag">{b}</span>
                ))}
              </div>
              <div className="text-[11px] text-mute flex flex-col gap-0.5 border-t border-line pt-2">
                <span>
                  创建：{p.createdByName ?? "-"} · {p.createdAt.slice(0, 16)}
                </span>
                <span>
                  更新：{p.updatedByName ?? p.createdByName ?? "-"} · {p.updatedAt.slice(0, 16)}
                </span>
              </div>
              <div className="flex items-center justify-between text-xs text-mute">
                <span>{p.ignoreRegions.length > 0 ? `忽略区域 ${p.ignoreRegions.length} 处` : "无忽略区域"}</span>
                <span>{p.lastBaselineAt ? `基线 ${p.lastBaselineAt.slice(5, 10)} 更新` : "暂无基线"}</span>
              </div>
              <div className="flex flex-wrap gap-2 pt-1">
                {can.runTest(user) &&
                  browserList.map((b) => (
                    <button
                      key={b}
                      className="btn-primary !h-8 text-xs whitespace-nowrap shrink-0"
                      disabled={runningPage === p.id}
                      onClick={() => onRun(p, b)}
                    >
                      {runningPage === p.id ? "执行中…" : `执行 ${b}`}
                    </button>
                  ))}
                {editable && (
                  <button
                    className="btn-outline !h-8 text-xs whitespace-nowrap shrink-0"
                    onClick={() => navigate(`/cases/${p.id}/edit`)}
                  >
                    编辑
                  </button>
                )}
                <button
                  className="btn-outline !h-8 text-xs whitespace-nowrap shrink-0"
                  onClick={() => openWorkspace(p.id, "regions")}
                >
                  忽略区域
                </button>
                <button
                  className={(p.stepCount > 0 ? "btn-primary !h-8 text-xs" : "btn-outline !h-8 text-xs") + " whitespace-nowrap shrink-0"}
                  onClick={() => openWorkspace(p.id, "script")}
                >
                  高级操作{p.stepCount > 0 ? ` · ${p.stepCount}步` : ""}
                </button>
                <button
                  className="btn-outline !h-8 text-xs whitespace-nowrap shrink-0"
                  onClick={() => openWorkspace(p.id, "steps")}
                >
                  脚本步骤
                </button>
                {can.deleteAnything(user) && (
                  <button className="btn-outline !h-8 text-xs !text-bad whitespace-nowrap shrink-0" onClick={() => onDelete(p)}>
                    删除
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>
      {cases.length === 0 && (
        <div className="card p-10 text-center text-[13px] text-mute">
          暂无用例配置，点击右上角「新建用例」开始
        </div>
      )}
      {confirmElement}
    </div>
  );
}
