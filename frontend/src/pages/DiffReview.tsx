import { useCallback, useEffect, useState } from "react";
import { apiDiffs, apiCases, apiRuns } from "../api/client";
import type { Diff, TestCase, Run } from "../api/types";
import { can, useAuth } from "../auth";
import { useConfirm, useToast } from "../ui";

const STATUS_MAP: Record<string, { text: string; cls: string }> = {
  pending: { text: "待审核", cls: "text-warn" },
  accepted: { text: "已接受为新基线", cls: "text-ok" },
  defect: { text: "已标记缺陷", cls: "text-bad" },
  ignored: { text: "已忽略", cls: "text-mid" },
};

const RUN_STATUS: Record<string, { text: string; cls: string }> = {
  pending: { text: "等待中", cls: "text-mid" },
  running: { text: "执行中", cls: "text-primary" },
  passed: { text: "通过", cls: "text-ok" },
  diff: { text: "发现差异", cls: "text-warn" },
  error: { text: "失败", cls: "text-bad" },
};

const LEVEL_TEXT: Record<string, string> = {
  pixel: "像素级",
  layout: "布局级",
  content: "内容级",
};

interface Filters {
  keyword: string;
  pageId: string;
  browser: string;
  status: string;
}

const EMPTY_FILTERS: Filters = { keyword: "", pageId: "", browser: "", status: "" };

function Pager({
  total,
  page,
  pageSize,
  onPage,
}: {
  total: number;
  page: number;
  pageSize: number;
  onPage: (p: number) => void;
}) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  if (total === 0) return null;
  return (
    <div className="flex items-center justify-between text-xs text-mid">
      <span>
        共 {total} 条 · 第 {page}/{totalPages} 页
      </span>
      <div className="flex gap-2">
        <button
          className="btn-outline !h-7 text-xs"
          disabled={page <= 1}
          onClick={() => onPage(page - 1)}
        >
          上一页
        </button>
        <button
          className="btn-outline !h-7 text-xs"
          disabled={page >= totalPages}
          onClick={() => onPage(page + 1)}
        >
          下一页
        </button>
      </div>
    </div>
  );
}

/** 截图列：加载失败（404 等）显示提示，而不是空白灰块 */
function ShotImg({
  runId,
  kind,
  label,
}: {
  runId: number;
  kind: "baseline" | "current" | "diff";
  label: string;
}) {
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    setFailed(false);
  }, [runId, kind]);
  return (
    <div className="flex flex-col gap-2">
      <span className="text-xs font-medium text-mid">{label}</span>
      <div className="h-48 rounded-lg bg-soft2 border border-line overflow-hidden flex items-center justify-center">
        {failed ? (
          <span className="text-xs text-mute px-3 text-center">
            暂无{label}（该任务未生成此截图，重新执行一次即可）
          </span>
        ) : (
          <img
            src={apiRuns.screenshotUrl(runId, kind)}
            alt={label}
            className="w-full h-full object-cover"
            onError={() => setFailed(true)}
          />
        )}
      </div>
    </div>
  );
}

export default function DiffReview() {
  const { user } = useAuth();
  const toast = useToast();
  const { confirm, confirmElement } = useConfirm();
  const reviewer = can.reviewDiff(user);

  const [tab, setTab] = useState<"diff" | "runs">("diff");
  const [filters, setFilters] = useState<Filters>(EMPTY_FILTERS);
  const [cases, setCases] = useState<TestCase[]>([]);

  // 差异列表
  const [diffs, setDiffs] = useState<Diff[]>([]);
  const [diffTotal, setDiffTotal] = useState(0);
  const [diffPage, setDiffPage] = useState(1);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [reviewNote, setReviewNote] = useState("");

  // 执行记录
  const [runList, setRunList] = useState<Run[]>([]);
  const [runTotal, setRunTotal] = useState(0);
  const [runPage, setRunPage] = useState(1);

  const pageSize = 10;

  const loadDiffs = useCallback(() => {
    apiDiffs
      .list({
        status: filters.status || undefined,
        pageId: filters.pageId ? Number(filters.pageId) : undefined,
        browser: filters.browser || undefined,
        keyword: filters.keyword || undefined,
        page: diffPage,
        pageSize,
      })
      .then((r) => {
        setDiffs(r.items);
        setDiffTotal(r.total);
      })
      .catch((e) => toast.error(e instanceof Error ? e.message : "加载失败"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filters, diffPage]);

  const loadRuns = useCallback(() => {
    apiRuns
      .list({
        status: filters.status || undefined,
        pageId: filters.pageId ? Number(filters.pageId) : undefined,
        browser: filters.browser || undefined,
        keyword: filters.keyword || undefined,
        page: runPage,
        pageSize,
      })
      .then((r) => {
        setRunList(r.items);
        setRunTotal(r.total);
      })
      .catch((e) => toast.error(e instanceof Error ? e.message : "加载失败"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filters, runPage]);

  useEffect(() => {
    apiCases.list().then(setCases).catch(() => {});
  }, []);

  useEffect(() => {
    if (tab === "diff") loadDiffs();
    else loadRuns();
  }, [tab, loadDiffs, loadRuns]);

  async function review(diff: Diff, action: "accepted" | "defect" | "ignored") {
    const labels = { accepted: "接受为新基线", defect: "标记为缺陷", ignored: "忽略差异" };
    confirm({
      title: labels[action],
      message: `确认对任务 ${diff.runCode ?? `#${diff.runId}`} 的差异执行「${labels[action]}」？`,
      confirmText: labels[action],
      tone: action === "defect" ? "danger" : action === "accepted" ? "success" : "primary",
      onConfirm: (note) => {
        apiDiffs
          .review(diff.id, action, note ?? (reviewNote || undefined))
          .then(() => {
            toast.success(`已${labels[action]}`);
            setReviewNote("");
            loadDiffs();
          })
          .catch((err) =>
            toast.error(err instanceof Error ? err.message : "审核失败"),
          );
      },
    });
  }

  function renderFilters(statusOptions: { key: string; label: string }[]) {
    return (
      <div className="card p-4 flex items-center gap-3 flex-wrap">
        <input
          className="input !h-9 !w-56"
          placeholder="搜索任务编号 / 用例名称"
          value={filters.keyword}
          onChange={(e) => setFilters({ ...filters, keyword: e.target.value })}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              setDiffPage(1);
              setRunPage(1);
              loadDiffs();
              loadRuns();
            }
          }}
        />
        <select
          className="input !h-9 !w-40"
          value={filters.pageId}
          onChange={(e) => {
            setFilters({ ...filters, pageId: e.target.value });
            setDiffPage(1);
            setRunPage(1);
          }}
        >
          <option value="">全部用例</option>
          {cases.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}（{p.code}）
            </option>
          ))}
        </select>
        <select
          className="input !h-9 !w-32"
          value={filters.browser}
          onChange={(e) => {
            setFilters({ ...filters, browser: e.target.value });
            setDiffPage(1);
            setRunPage(1);
          }}
        >
          <option value="">全部浏览器</option>
          <option value="chromium">chromium</option>
          <option value="firefox">firefox</option>
          <option value="webkit">webkit</option>
        </select>
        <select
          className="input !h-9 !w-36"
          value={filters.status}
          onChange={(e) => {
            setFilters({ ...filters, status: e.target.value });
            setDiffPage(1);
            setRunPage(1);
          }}
        >
          <option value="">全部结果</option>
          {statusOptions.map((s) => (
            <option key={s.key} value={s.key}>
              {s.label}
            </option>
          ))}
        </select>
        <span className="text-xs text-mute">选择筛选后实时生效</span>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center gap-2">
        {(
          [
            { key: "diff", label: "差异审核" },
            { key: "runs", label: "执行记录" },
          ] as const
        ).map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={
              tab === t.key
                ? "inline-flex items-center px-4 py-2 rounded-lg bg-primary text-white text-[13px] font-medium cursor-pointer"
                : "inline-flex items-center px-4 py-2 rounded-lg bg-surface border border-line text-[13px] text-sub cursor-pointer"
            }
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "diff" && (
        <>
          {renderFilters(
            Object.entries(STATUS_MAP).map(([key, v]) => ({ key, label: v.text })),
          )}
          {diffs.map((d) => {
            const st = STATUS_MAP[d.status] ?? STATUS_MAP.pending;
            const open = expanded === d.id;
            return (
              <div key={d.id} className="card p-5 flex flex-col gap-4">
                <div className="flex items-center justify-between gap-4">
                  <div className="flex items-center gap-4 text-[13px] flex-wrap">
                    <span className="tag font-mono">#{d.id}</span>
                    <span className="font-mono text-fg">
                      {d.runCode ?? `RUN#${d.runId}`}
                    </span>
                    <span className="text-fg">{d.caseName ?? "-"}</span>
                    <span className="tag">{d.browser ?? "-"}</span>
                    <span className="text-sub">
                      {d.viewportWidth && d.viewportHeight
                        ? `${d.viewportWidth}×${d.viewportHeight}`
                        : "视口未记录"}
                    </span>
                    <span className="text-sub">
                      差异率{" "}
                      <span className="font-mono">{(d.pixelDiffRate * 100).toFixed(2)}%</span>
                    </span>
                    <span className="text-mute text-xs">
                      区域 {d.regions.length} · 布局 {d.layoutDiffCount} · 内容{" "}
                      {d.contentDiffCount}
                    </span>
                  </div>
                  <span className={`text-xs font-medium shrink-0 ${st.cls}`}>{st.text}</span>
                </div>

                <div className="grid grid-cols-3 gap-4">
                  <ShotImg runId={d.runId} kind="baseline" label="基线截图" />
                  <ShotImg runId={d.runId} kind="current" label="当前截图" />
                  <ShotImg runId={d.runId} kind="diff" label="差异标注" />
                </div>

                {d.regions.length > 0 && (
                  <div className="flex flex-col gap-2">
                    <button
                      className="text-xs text-primary text-left cursor-pointer"
                      onClick={() => setExpanded(open ? null : d.id)}
                    >
                      差异区域明细（{d.regions.length} 处）{open ? " ▲" : " ▼"}
                    </button>
                    {open &&
                      d.regions.map((r, i) => (
                        <div
                          key={i}
                          className="flex items-center gap-3 px-3 py-3 rounded-lg bg-soft text-[13px]"
                        >
                          <span
                            className={`inline-block w-2 h-2 rounded-full ${
                              r.severity === "severe" ? "bg-bad" : "bg-warn"
                            }`}
                          />
                          <span className="text-fg">
                            区域 {i + 1} · {r.description || "未命名区域"} ·{" "}
                            {LEVEL_TEXT[r.level] ?? r.level}
                          </span>
                          <span className="font-mono text-xs text-mute ml-auto">
                            {r.width}×{r.height} @({r.x},{r.y})
                          </span>
                        </div>
                      ))}
                  </div>
                )}

                {d.status === "pending" && reviewer && (
                  <div className="flex items-center justify-between gap-4">
                    <input
                      className="input !h-9 flex-1 text-xs"
                      placeholder="审核说明（标记缺陷时可补充描述）"
                      value={reviewNote}
                      onChange={(e) => setReviewNote(e.target.value)}
                    />
                    <div className="flex gap-3 shrink-0">
                      <button className="btn-success" onClick={() => review(d, "accepted")}>
                        接受为新基线
                      </button>
                      <button className="btn-danger" onClick={() => review(d, "defect")}>
                        标记为缺陷
                      </button>
                      <button className="btn-outline" onClick={() => review(d, "ignored")}>
                        忽略差异
                      </button>
                    </div>
                  </div>
                )}
                {d.status !== "pending" && d.reviewNote && (
                  <div className="text-xs text-mid">审核说明：{d.reviewNote}</div>
                )}
              </div>
            );
          })}
          {diffs.length === 0 && (
            <div className="card p-10 text-center text-[13px] text-mute">
              暂无对比结果，去「用例管理」执行截图任务
            </div>
          )}
          <Pager
            total={diffTotal}
            page={diffPage}
            pageSize={pageSize}
            onPage={setDiffPage}
          />
        </>
      )}

      {tab === "runs" && (
        <>
          {renderFilters(
            Object.entries(RUN_STATUS).map(([key, v]) => ({ key, label: v.text })),
          )}
          <div className="card p-5">
            <div className="text-sm font-medium text-fg mb-3">
              执行记录（每次「执行截图」都会生成一条，可在差异审核 Tab 查看对应对比结果）
            </div>
            <div className="rounded-lg bg-soft px-3 py-3 grid grid-cols-[110px_1fr_90px_110px_90px_170px] gap-4">
              <div className="th">任务编号</div>
              <div className="th">页面</div>
              <div className="th">浏览器</div>
              <div className="th">视口</div>
              <div className="th">差异率</div>
              <div className="th">结果 / 时间</div>
            </div>
            {runList.map((r) => {
              const s = RUN_STATUS[r.status] ?? RUN_STATUS.pending;
              return (
                <div
                  key={r.id}
                  className="px-3 py-3 grid grid-cols-[110px_1fr_90px_110px_90px_170px] gap-4 items-center border-b border-line last:border-0"
                >
                  <div className="td font-mono">{r.code}</div>
                  <div className="td">{r.caseName ?? "-"}</div>
                  <div className="td">{r.browser}</div>
                  <div className="td text-xs">
                    {r.viewportWidth}×{r.viewportHeight}
                  </div>
                  <div className="td font-mono">{(r.diffRate * 100).toFixed(2)}%</div>
                  <div className="flex flex-col">
                    <span className={`text-xs font-medium ${s.cls}`}>{s.text}</span>
                    <span className="text-[11px] text-mute">
                      {(r.finishedAt ?? r.startedAt ?? r.createdAt).slice(5, 16)}
                    </span>
                  </div>
                </div>
              );
            })}
            {runList.length === 0 && (
              <div className="px-3 py-8 text-[13px] text-mute">暂无执行记录</div>
            )}
          </div>
          <Pager total={runTotal} page={runPage} pageSize={pageSize} onPage={setRunPage} />
        </>
      )}
      {confirmElement}
    </div>
  );
}
