import { useCallback, useEffect, useState } from "react";
import { apiDefects } from "../api/client";
import type { Defect } from "../api/types";
import { can, useAuth } from "../auth";
import { useConfirm, useToast } from "../ui";

const SEVERITY: Record<string, { text: string; cls: string }> = {
  severe: { text: "严重", cls: "text-bad" },
  minor: { text: "轻微", cls: "text-warn" },
};

const STATUS: Record<string, { text: string; cls: string }> = {
  open: { text: "待处理", cls: "text-warn" },
  fixing: { text: "修复中", cls: "text-primary" },
  pending_regression: { text: "待回归", cls: "text-info" },
  verified: { text: "待回归", cls: "text-info" },
  closed: { text: "已关闭", cls: "text-mid" },
};

export default function Defects() {
  const { user } = useAuth();
  const toast = useToast();
  const { confirm, confirmElement } = useConfirm();
  const [filter, setFilter] = useState<string | undefined>(undefined);
  const [defects, setDefects] = useState<Defect[]>([]);

  const load = useCallback(() => {
    apiDefects
      .list(filter)
      .then(setDefects)
      .catch((e) => toast.error(e instanceof Error ? e.message : "加载失败"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter]);

  useEffect(() => {
    load();
  }, [load]);

  async function transition(d: Defect, action: string) {
    const labels: Record<string, string> = {
      to_fixing: "开始修复",
      to_regression: "修复完成",
      to_closed: "验证通过",
      back_to_fixing: "回归不通过，退回修复",
    };
    const needNote = action !== "to_fixing";
    const notePlaceholder =
      action === "to_regression"
        ? "请填写修复说明（必填）"
        : action === "back_to_fixing"
          ? "请填写回归不通过的原因（必填）"
          : "请填写回归结论（可选）";
    confirm({
      title: labels[action],
      message: `确认对缺陷 ${d.code}「${d.title}」执行「${labels[action]}」？`,
      confirmText: labels[action],
      tone:
        action === "to_closed"
          ? "success"
          : action === "back_to_fixing"
            ? "danger"
            : "primary",
      requireNote: needNote,
      notePlaceholder,
      onConfirm: (note) => {
        apiDefects
          .transition(d.id, action, note)
          .then(() => {
            toast.success(`已${labels[action]}`);
            load();
          })
          .catch((err) =>
            toast.error(err instanceof Error ? err.message : "操作失败"),
          );
      },
    });
  }

  function actionsOf(d: Defect) {
    const list: { action: string; label: string; cls: string; show: boolean }[] = [
      {
        action: "to_fixing",
        label: "开始修复",
        cls: "btn-primary !h-7 text-xs",
        show: d.status === "open" && can.fixDefect(user),
      },
      {
        action: "to_regression",
        label: "修复完成",
        cls: "btn-primary !h-7 text-xs",
        show: d.status === "fixing" && can.fixDefect(user),
      },
      {
        action: "to_closed",
        label: "验证通过",
        cls: "btn-success !h-7 text-xs",
        show:
          (d.status === "pending_regression" || d.status === "verified") &&
          can.verifyDefect(user),
      },
      {
        action: "back_to_fixing",
        label: "回归不通过",
        cls: "btn-danger !h-7 text-xs",
        show:
          (d.status === "pending_regression" || d.status === "verified") &&
          can.verifyDefect(user),
      },
    ];
    return list.filter((a) => a.show);
  }

  const counts = {
    all: defects.length,
    open: defects.filter((d) => d.status === "open").length,
    fixing: defects.filter((d) => d.status === "fixing").length,
    regression: defects.filter(
      (d) => d.status === "pending_regression" || d.status === "verified",
    ).length,
    closed: defects.filter((d) => d.status === "closed").length,
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="rounded-lg bg-primarysoft px-3 py-3 text-xs text-primary">
        状态流转闭环：待处理 → 修复中（前端开发「修复完成」） → 待回归 → 已关闭（测试工程师回归通过「验证通过」）
        · 待回归可被「回归不通过」退回修复 · 缺陷由对比审核页「标记为缺陷」自动创建
      </div>

      <div className="flex items-center gap-2">
        {[
          { key: undefined, label: `全部 ${counts.all}` },
          { key: "open", label: `待处理 ${counts.open}` },
          { key: "fixing", label: `修复中 ${counts.fixing}` },
          { key: "pending_regression", label: `待回归 ${counts.regression}` },
          { key: "closed", label: `已关闭 ${counts.closed}` },
        ].map((c) => (
          <button
            key={c.label}
            onClick={() => setFilter(c.key)}
            className={
              filter === c.key
                ? "inline-flex items-center px-3 py-1.5 rounded-full bg-primary text-white text-xs font-medium cursor-pointer"
                : "inline-flex items-center px-3 py-1.5 rounded-full bg-surface border border-line text-xs text-sub cursor-pointer"
            }
          >
            {c.label}
          </button>
        ))}
      </div>

      <div className="card p-5">
        <div className="text-sm font-medium text-fg mb-3">缺陷列表</div>
        <div className="rounded-lg bg-soft px-3 py-3 grid grid-cols-[110px_1fr_80px_240px] gap-4">
          <div className="th">缺陷编号</div>
          <div className="th">标题 / 页面</div>
          <div className="th">严重度</div>
          <div className="th">状态 / 操作</div>
        </div>
        {defects.map((d) => {
          const sv = SEVERITY[d.severity] ?? SEVERITY.minor;
          const st = STATUS[d.status] ?? STATUS.open;
          return (
            <div
              key={d.id}
              className="px-3 py-3 grid grid-cols-[110px_1fr_80px_240px] gap-4 items-center border-b border-line last:border-0"
            >
              <div className="td font-mono">{d.code}</div>
              <div className="td">
                {d.title}
                <span className="text-xs text-mute ml-2">{d.caseName ?? "未关联页面"}</span>
              </div>
              <div className={`td font-medium ${sv.cls}`}>{sv.text}</div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className={`text-xs font-medium ${st.cls}`}>{st.text}</span>
                {actionsOf(d).map((a) => (
                  <button key={a.action} className={a.cls} onClick={() => transition(d, a.action)}>
                    {a.label}
                  </button>
                ))}
              </div>
            </div>
          );
        })}
        {defects.length === 0 && (
          <div className="px-3 py-8 text-[13px] text-mute">暂无缺陷</div>
        )}
      </div>
      {confirmElement}
    </div>
  );
}
