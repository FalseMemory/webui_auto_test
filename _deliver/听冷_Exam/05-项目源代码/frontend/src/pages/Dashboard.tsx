import { useEffect, useState } from "react";
import { apiAnalytics } from "../api/client";
import type { Dashboard as DashboardData } from "../api/types";

const STATUS_TEXT: Record<string, { text: string; cls: string }> = {
  pending: { text: "等待中", cls: "text-mid" },
  running: { text: "执行中", cls: "text-primary" },
  passed: { text: "通过", cls: "text-ok" },
  diff: { text: "存在差异", cls: "text-warn" },
  error: { text: "失败", cls: "text-bad" },
};

function StatCard({ label, value, delta, tone }: { label: string; value: string | number; delta: string; tone: string }) {
  return (
    <div className="card flex-1 px-5 py-5">
      <div className="text-[13px] text-mid">{label}</div>
      <div className="text-[28px] font-semibold text-fg mt-1">{value}</div>
      <div className={`text-xs mt-1 ${tone}`}>{delta}</div>
    </div>
  );
}

export default function Dashboard() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiAnalytics
      .dashboard()
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : "加载失败"));
  }, []);

  if (error) return <div className="card p-6 text-sm text-bad">{error}</div>;
  if (!data) return <div className="text-sm text-mid">加载中…</div>;

  const maxRate = Math.max(1, ...data.trend.map((t) => t.diffRate));

  return (
    <div className="flex flex-col gap-6">
      <div className="flex gap-6">
        <StatCard label="页面总数" value={data.totalPages} delta="被测用例配置" tone="text-mid" />
        <StatCard label="基线截图" value={data.totalBaselines} delta="已建立基线的任务" tone="text-ok" />
        <StatCard label="待审核差异" value={data.pendingDiffs} delta="需尽快处理" tone="text-warn" />
        <StatCard label="未闭环缺陷" value={data.openDefects} delta="待处理 / 修复中" tone="text-bad" />
      </div>

      <div className="card p-5">
        <div className="text-sm font-medium text-fg mb-4">近 7 次任务差异率趋势（%）</div>
        <div className="flex items-end gap-6 h-44">
          {data.trend.map((t, i) => (
            <div key={i} className="flex-1 flex flex-col items-center gap-2">
              <div className="text-xs text-mid">{t.diffRate}%</div>
              <div
                className={`w-12 rounded-t-md ${t.status === "diff" ? "bg-chartred" : "bg-chartblue"}`}
                style={{ height: `${Math.max(6, (t.diffRate / maxRate) * 140)}px` }}
              />
              <div className="text-xs text-mute">{t.date}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="card p-5">
        <div className="text-sm font-medium text-fg mb-3">最近测试任务</div>
        <div className="rounded-lg bg-soft px-3 py-3 grid grid-cols-4 gap-4">
          <div className="th">任务</div>
          <div className="th">页面</div>
          <div className="th">差异率</div>
          <div className="th">状态</div>
        </div>
        {data.recentRuns.map((r) => {
          const s = STATUS_TEXT[r.status] ?? STATUS_TEXT.pending;
          return (
            <div key={r.id} className="px-3 py-3 grid grid-cols-4 gap-4 border-b border-line last:border-0">
              <div className="td font-mono">{r.code}</div>
              <div className="td">{r.caseName}</div>
              <div className="td font-mono">{(r.diffRate * 100).toFixed(2)}%</div>
              <div className={`td font-medium ${s.cls}`}>
                {s.text}
                {r.status === "error" && r.errorMessage ? ` · ${r.errorMessage.slice(0, 30)}` : ""}
              </div>
            </div>
          );
        })}
        {data.recentRuns.length === 0 && (
          <div className="px-3 py-6 text-[13px] text-mute">暂无任务，去「用例管理」发起第一次截图</div>
        )}
      </div>
    </div>
  );
}
