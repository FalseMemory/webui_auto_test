import { useEffect, useState } from "react";
import { apiCases } from "../api/client";
import type { CaseStep } from "../api/types";
import { useToast } from "../ui";

const ACTIONS: {
  key: CaseStep["action"];
  label: string;
  needSelector: boolean;
  needValue: boolean;
  hint: string;
}[] = [
  { key: "click", label: "单击元素", needSelector: true, needValue: false, hint: "CSS 选择器，如 #su" },
  { key: "dblclick", label: "双击元素", needSelector: true, needValue: false, hint: "CSS 选择器" },
  { key: "hover", label: "悬停元素", needSelector: true, needValue: false, hint: "CSS 选择器（用于展开下拉）" },
  { key: "fill", label: "输入文本", needSelector: true, needValue: true, hint: "如 input#kw" },
  {
    key: "press",
    label: "键盘按键",
    needSelector: false,
    needValue: true,
    hint: "Enter / Control+A / ArrowDown；可留空选择器则作用于页面",
  },
  { key: "select", label: "下拉选择", needSelector: true, needValue: true, hint: "选项文本或值" },
  { key: "check", label: "勾选复选框", needSelector: true, needValue: false, hint: "CSS 选择器" },
  { key: "scroll", label: "滚动页面", needSelector: false, needValue: true, hint: "Y 轴像素，如 800" },
  { key: "wait_for", label: "等待元素出现", needSelector: true, needValue: false, hint: "CSS 选择器" },
  { key: "wait", label: "固定等待", needSelector: false, needValue: true, hint: "毫秒数，如 1500" },
];

export type StepDraft = {
  action: string;
  selector: string;
  value: string;
  optional: boolean;
  note: string;
};

const emptyDraft = (): StepDraft => ({
  action: "click",
  selector: "",
  value: "",
  optional: false,
  note: "",
});

/**
 * 用例脚本步骤编辑器（页面内嵌，非浮窗）：截图前按顺序执行的交互动作。
 */
export default function CaseStepsPanel({
  pageId,
  editable,
  onSaved,
}: {
  pageId: number;
  editable: boolean;
  onSaved?: (count: number) => void;
}) {
  const toast = useToast();
  const [drafts, setDrafts] = useState<StepDraft[]>([emptyDraft()]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    apiCases
      .steps(pageId)
      .then((list) => {
        if (cancelled) return;
        setDrafts(
          list.length > 0
            ? list.map((s) => ({
                action: s.action,
                selector: s.selector ?? "",
                value: s.value ?? "",
                optional: Boolean(s.optional),
                note: s.note ?? "",
              }))
            : [emptyDraft()],
        );
      })
      .catch((e) => {
        if (!cancelled) toast.error(e instanceof Error ? e.message : "加载步骤失败");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [pageId, toast]);

  function patch(i: number, p: Partial<StepDraft>) {
    setDrafts((prev) => prev.map((d, idx) => (idx === i ? { ...d, ...p } : d)));
  }

  function move(i: number, dir: -1 | 1) {
    setDrafts((prev) => {
      const next = [...prev];
      const j = i + dir;
      if (j < 0 || j >= next.length) return prev;
      [next[i], next[j]] = [next[j], next[i]];
      return next;
    });
  }

  function save() {
    const payload = drafts
      .filter((d) => d.action)
      .map((d) => ({
        action: d.action,
        selector: d.selector.trim() || null,
        value: d.value.trim() || null,
        optional: d.optional,
        note: d.note.trim() || null,
      }));
    apiCases
      .saveSteps(pageId, payload)
      .then((saved) => {
        toast.success(`已保存 ${saved.length} 条用例脚本`);
        onSaved?.(saved.length);
      })
      .catch((e) => toast.error(e instanceof Error ? e.message : "保存失败"));
  }

  const meta = (action: string) => ACTIONS.find((a) => a.key === action) ?? ACTIONS[0];

  return (
    <div className="flex flex-col gap-3">
      <div className="text-xs text-mid leading-relaxed">
        截图前会按顺序执行以下动作（最多 30 条）。勾选「可选」的步骤执行失败会自动跳过，适合易变元素；
        未勾选时步骤失败将中断本次执行并记录失败原因。
      </div>

      {loading ? (
        <div className="py-6 text-center text-sm text-mute">加载中…</div>
      ) : (
        <>
          {drafts.map((d, i) => {
            const m = meta(d.action);
            return (
              <div key={i} className="rounded-xl border border-line bg-soft p-3 flex flex-col gap-2">
                <div className="flex items-center gap-2">
                  <span className="tag font-mono">#{i + 1}</span>
                  <select
                    className="input !h-9 !w-40"
                    value={d.action}
                    disabled={!editable}
                    onChange={(e) => patch(i, { action: e.target.value })}
                  >
                    {ACTIONS.map((a) => (
                      <option key={a.key} value={a.key}>
                        {a.label}
                      </option>
                    ))}
                  </select>
                  {m.needSelector && (
                    <input
                      className="input !h-9 flex-1 font-mono"
                      placeholder={m.hint}
                      value={d.selector}
                      disabled={!editable}
                      onChange={(e) => patch(i, { selector: e.target.value })}
                    />
                  )}
                  {m.needValue && (
                    <input
                      className="input !h-9 !w-44"
                      placeholder={m.hint}
                      value={d.value}
                      disabled={!editable}
                      onChange={(e) => patch(i, { value: e.target.value })}
                    />
                  )}
                  {!m.needSelector && !m.needValue && (
                    <span className="text-xs text-mute flex-1">无需额外参数</span>
                  )}
                </div>
                <div className="flex items-center gap-3">
                  <input
                    className="input !h-8 flex-1 text-xs"
                    placeholder="备注（便于团队理解这一步在做什么）"
                    value={d.note}
                    disabled={!editable}
                    onChange={(e) => patch(i, { note: e.target.value })}
                  />
                  <label className="flex items-center gap-1.5 text-xs text-sub whitespace-nowrap">
                    <input
                      type="checkbox"
                      checked={d.optional}
                      disabled={!editable}
                      onChange={(e) => patch(i, { optional: e.target.checked })}
                    />
                    可选（失败跳过）
                  </label>
                  <button
                    className="btn-outline !h-8 !px-2 text-xs"
                    disabled={!editable}
                    onClick={() => move(i, -1)}
                  >
                    ↑
                  </button>
                  <button
                    className="btn-outline !h-8 !px-2 text-xs"
                    disabled={!editable}
                    onClick={() => move(i, 1)}
                  >
                    ↓
                  </button>
                  <button
                    className="btn-danger !h-8 !px-2 text-xs"
                    disabled={!editable}
                    onClick={() => setDrafts((prev) => prev.filter((_, idx) => idx !== i))}
                  >
                    删除
                  </button>
                </div>
              </div>
            );
          })}
          <div className="flex items-center gap-2">
            <button
              className="btn-outline"
              disabled={!editable}
              onClick={() => setDrafts((prev) => [...prev, emptyDraft()])}
            >
              + 添加一步
            </button>
            <button className="btn-primary" disabled={!editable} onClick={save}>
              保存步骤
            </button>
          </div>
        </>
      )}
    </div>
  );
}
