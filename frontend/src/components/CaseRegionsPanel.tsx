import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiCases } from "../api/client";
import type { IgnoreRegion } from "../api/types";
import { useToast } from "../ui";

const EMPTY_REGION = { name: "", x: 0, y: 0, width: 0, height: 0 };

/**
 * 忽略区域面板（页面内嵌，非浮窗）：截图对比时忽略指定矩形区域，常用于时间戳/轮播图。
 */
export default function CaseRegionsPanel({
  pageId,
  editable,
  onChanged,
}: {
  pageId: number;
  editable: boolean;
  onChanged?: () => void;
}) {
  const toast = useToast();
  const [regions, setRegions] = useState<IgnoreRegion[]>([]);
  const [form, setForm] = useState(EMPTY_REGION);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setRegions(await apiCases.listIgnoreRegions(pageId));
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "加载忽略区域失败");
    } finally {
      setLoading(false);
    }
  }, [pageId, toast]);

  useEffect(() => {
    void load();
  }, [load]);

  async function addRegion(e: FormEvent) {
    e.preventDefault();
    try {
      await apiCases.addIgnoreRegion(pageId, form);
      setForm(EMPTY_REGION);
      await load();
      toast.success("忽略区域已添加");
      onChanged?.();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "添加失败");
    }
  }

  async function removeRegion(regionId: number) {
    try {
      await apiCases.removeIgnoreRegion(pageId, regionId);
      await load();
      toast.success("已移除");
      onChanged?.();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "移除失败");
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="text-xs text-mid leading-relaxed">
        忽略区域用于屏蔽截图中必然变化的元素（时间、轮播、随机数等）。对比时这些矩形内的像素差异不计入差异率，
        坐标以用例配置的视口左上角为原点、单位为像素。
      </div>

      {loading ? (
        <div className="py-6 text-center text-sm text-mute">加载中…</div>
      ) : (
        <>
          <div className="flex flex-col gap-2">
            {regions.length === 0 && <div className="text-xs text-mute">暂无忽略区域</div>}
            {regions.map((r) => (
              <div
                key={r.id}
                className="flex items-center justify-between text-xs text-sub px-3 py-2 rounded-lg bg-soft border border-line"
              >
                <span className="font-mono">
                  {r.name} · ({r.x},{r.y}) {r.width}×{r.height}
                </span>
                {editable && (
                  <button className="text-bad cursor-pointer" onClick={() => removeRegion(r.id)}>
                    移除
                  </button>
                )}
              </div>
            ))}
          </div>

          {editable && (
            <form className="flex gap-2 items-end flex-wrap pt-2 border-t border-line" onSubmit={addRegion}>
              <input
                className="input !h-8 !w-32 text-xs"
                required
                placeholder="区域名称"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
              />
              <input
                className="input !h-8 !w-24 text-xs"
                type="number"
                required
                placeholder="X 坐标"
                title="区域左上角 X 坐标（像素）"
                value={form.x}
                onChange={(e) => setForm({ ...form, x: Number(e.target.value) })}
              />
              <input
                className="input !h-8 !w-24 text-xs"
                type="number"
                required
                placeholder="Y 坐标"
                title="区域左上角 Y 坐标（像素）"
                value={form.y}
                onChange={(e) => setForm({ ...form, y: Number(e.target.value) })}
              />
              <input
                className="input !h-8 !w-24 text-xs"
                type="number"
                required
                placeholder="宽度"
                title="区域宽度（像素）"
                value={form.width}
                onChange={(e) => setForm({ ...form, width: Number(e.target.value) })}
              />
              <input
                className="input !h-8 !w-24 text-xs"
                type="number"
                required
                placeholder="高度"
                title="区域高度（像素）"
                value={form.height}
                onChange={(e) => setForm({ ...form, height: Number(e.target.value) })}
              />
              <button className="btn-primary !h-8 text-xs">添加</button>
            </form>
          )}
        </>
      )}
    </div>
  );
}
