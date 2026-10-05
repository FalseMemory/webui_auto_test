import { useEffect, useState } from "react";
import { apiAnalytics, authedUrl } from "../api/client";
import type { Stats } from "../api/types";
import { useAuth } from "../auth";
import { useToast } from "../ui";

export default function Stats() {
  const { user } = useAuth();
  const toast = useToast();
  const [data, setData] = useState<Stats | null>(null);
  const [error, setError] = useState("");

  function onExport(e: React.MouseEvent<HTMLAnchorElement>) {
    if (user?.role !== "lead") {
      e.preventDefault();
      toast.error("统计导出仅测试 Lead 可操作，请使用 zhao_lead 登录");
    }
  }

  useEffect(() => {
    apiAnalytics
      .stats()
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : "加载失败"));
  }, []);

  if (error) return <div className="card p-6 text-sm text-bad">{error}</div>;
  if (!data) return <div className="text-sm text-mid">加载中…</div>;

  const maxRate = Math.max(0.01, ...data.rank.map((r) => r.diffRate));

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <span className="text-[15px] font-semibold text-fg">统计看板</span>
        <div className="flex flex-col items-end gap-1">
          <div className="flex gap-3">
            <a
              className={user?.role === "lead" ? "btn-success" : "btn-success opacity-50"}
              href={authedUrl("/api/analytics/stats/export.xlsx")}
              onClick={onExport}
            >
              导出 Excel
            </a>
            <a
              className={user?.role === "lead" ? "btn-primary" : "btn-primary opacity-50"}
              href={authedUrl("/api/analytics/stats/export.csv")}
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
          { label: "测试任务", value: data.totalRuns, tone: "text-mid" },
          { label: "用例覆盖率", value: `${data.pageCoverage}%`, tone: "text-ok" },
          { label: "平均差异率", value: `${data.avgDiffRate}%`, tone: "text-warn" },
          { label: "缺陷关闭率", value: `${data.defectCloseRate}%`, tone: "text-ok" },
        ].map((s) => (
          <div key={s.label} className="card flex-1 px-5 py-5">
            <div className="text-[13px] text-mid">{s.label}</div>
            <div className="text-[28px] font-semibold text-fg mt-1">{s.value}</div>
            <div className={`text-xs mt-1 ${s.tone}`}>累计</div>
          </div>
        ))}
      </div>

      <div className="card p-5">
        <div className="text-sm font-medium text-fg mb-4">各用例差异率排行</div>
        <div className="flex flex-col gap-4">
          {data.rank.map((r) => (
            <div key={r.pageId} className="flex items-center gap-4">
              <span className="w-28 text-[13px] text-sub shrink-0">{r.caseName}</span>
              <div className="flex-1 h-[18px] bg-soft2 rounded-md overflow-hidden">
                <div
                  className={`h-full rounded-md ${
                    r.diffRate > 3 ? "bg-bad" : r.diffRate > 1 ? "bg-chartamber" : "bg-chartblue"
                  }`}
                  style={{ width: `${Math.max(2, (r.diffRate / maxRate) * 100)}%` }}
                />
              </div>
              <span className="w-16 text-right font-mono text-[13px] text-mid">
                {r.diffRate}%
              </span>
            </div>
          ))}
          {data.rank.length === 0 && (
            <div className="text-[13px] text-mute">暂无用例数据</div>
          )}
        </div>
      </div>

      {user?.role !== "lead" && (
        <div className="text-xs text-mute">
          报告导出（Excel / CSV）仅测试 Lead 可见，请让测试 Lead 在「测试报告」页操作
        </div>
      )}
    </div>
  );
}
