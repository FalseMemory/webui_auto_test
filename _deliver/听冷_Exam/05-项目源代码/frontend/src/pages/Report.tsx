import { useEffect, useState } from "react";
import { apiAnalytics, authedUrl } from "../api/client";
import type { Report as ReportData } from "../api/types";
import { useAuth } from "../auth";
import { useToast } from "../ui";

const STATUS_TEXT: Record<string, string> = {
  accepted: "已接受为新基线",
  defect: "已标记缺陷",
  ignored: "已忽略",
};

export default function Report() {
  const { user } = useAuth();
  const toast = useToast();
  const [data, setData] = useState<ReportData | null>(null);
  const [error, setError] = useState("");

  function onExport(e: React.MouseEvent<HTMLAnchorElement>) {
    if (user?.role !== "lead") {
      e.preventDefault();
      toast.error("报告导出仅测试 Lead 可操作，请使用 zhao_lead 登录");
    }
  }

  useEffect(() => {
    apiAnalytics
      .report()
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : "加载失败"));
  }, []);

  if (error) return <div className="card p-6 text-sm text-bad">{error}</div>;
  if (!data) return <div className="text-sm text-mid">加载中…</div>;

  return (
    <div className="flex flex-col gap-6">
      <div className="card p-5 flex items-start justify-between">
        <div className="flex flex-col gap-1.5">
          <span className="text-base font-semibold text-fg">
            视觉回归测试报告 · {data.code}
          </span>
          <span className="text-xs text-mid">
            统计周期 {data.periodStart} ~ {data.periodEnd} · 生成人 {data.generatedBy}
          </span>
        </div>
        <div className="flex flex-col items-end gap-1">
          <div className="flex gap-3">
            <a
              className={user?.role === "lead" ? "btn-success" : "btn-success opacity-50"}
              href={authedUrl("/api/analytics/report/export.xlsx")}
              onClick={onExport}
            >
              导出 Excel
            </a>
            <a
              className={user?.role === "lead" ? "btn-primary" : "btn-primary opacity-50"}
              href={authedUrl("/api/analytics/report/export.csv")}
              onClick={onExport}
            >
              导出 CSV
            </a>
          </div>
          {user?.role !== "lead" && (
            <span className="text-xs text-mute">导出仅测试 Lead 可操作</span>
          )}
        </div>
      </div>

      <div className="flex gap-6">
        {[
          { label: "检测页面", value: data.totalPages, tone: "text-mid" },
          { label: "差异页面", value: data.diffPages, tone: "text-warn" },
          { label: "已接受新基线", value: data.acceptedBaselines, tone: "text-ok" },
          { label: "关联缺陷", value: data.linkedDefects, tone: "text-bad" },
        ].map((s) => (
          <div key={s.label} className="card flex-1 px-5 py-5">
            <div className="text-[13px] text-mid">{s.label}</div>
            <div className="text-[28px] font-semibold text-fg mt-1">{s.value}</div>
            <div className={`text-xs mt-1 ${s.tone}`}>本期累计</div>
          </div>
        ))}
      </div>

      <div className="card p-5">
        <div className="text-sm font-medium text-fg mb-3">
          差异页面汇总 · 差异详情与审核结论
        </div>
        <div className="rounded-lg bg-soft px-3 py-3 grid grid-cols-[1fr_100px_110px_120px_1fr] gap-4">
          <div className="th">页面 · 差异详情</div>
          <div className="th">差异率</div>
          <div className="th">差异数</div>
          <div className="th">审核结论</div>
          <div className="th">审核说明</div>
        </div>
        {data.diffDetails.map((d, i) => (
          <div
            key={i}
            className="px-3 py-3 grid grid-cols-[1fr_100px_110px_120px_1fr] gap-4 border-b border-line last:border-0 items-center"
          >
            <div className="td">{d.caseName}</div>
            <div className="td font-mono">{d.pixelDiffRate}%</div>
            <div className="td">
              {d.regionCount} 处（布局 {d.layoutDiffCount} / 内容 {d.contentDiffCount}）
            </div>
            <div className="td">{STATUS_TEXT[d.status] ?? d.status}</div>
            <div className="td text-xs text-mid">{d.reviewNote ?? "-"}</div>
          </div>
        ))}
        {data.diffDetails.length === 0 && (
          <div className="px-3 py-6 text-[13px] text-mute">本期暂无已审核差异</div>
        )}
      </div>
    </div>
  );
}
