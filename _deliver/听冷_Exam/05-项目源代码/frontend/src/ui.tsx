import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";

type ToastType = "success" | "error";
interface Toast {
  id: number;
  type: ToastType;
  message: string;
}

const ToastContext = createContext<{
  success: (msg: string) => void;
  error: (msg: string) => void;
}>({ success: () => {}, error: () => {} });

let nextId = 1;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const push = useCallback((type: ToastType, message: string) => {
    const id = nextId++;
    setToasts((prev) => [...prev, { id, type, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 2600);
  }, []);

  const value = useMemo(
    () => ({
      success: (msg: string) => push("success", msg),
      error: (msg: string) => push("error", msg),
    }),
    [push],
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="fixed top-4 left-1/2 -translate-x-1/2 z-50 flex flex-col gap-2">
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`px-4 py-2.5 rounded-lg text-[13px] text-white shadow-lg ${
              t.type === "success" ? "bg-ok" : "bg-bad"
            }`}
          >
            {t.message}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}

interface ModalProps {
  open: boolean;
  title: string;
  children: ReactNode;
  footer?: ReactNode;
  width?: string;
  onClose: () => void;
}

/** 统一风格的自定义弹窗（替代浏览器原生 confirm/prompt） */
export function Modal({ open, title, children, footer, width = "w-[420px]", onClose }: ModalProps) {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-40 bg-[var(--c-overlay)] flex items-center justify-center"
      onClick={onClose}
    >
      <div
        className={`${width} max-w-[92vw] max-h-[88vh] overflow-auto bg-surface rounded-2xl border border-line shadow-[0_16px_48px_-8px_rgba(23,33,61,0.35)] p-6 flex flex-col gap-4`}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <span className="text-[15px] font-semibold text-fg">{title}</span>
          <button
            className="w-7 h-7 rounded-md text-mute hover:bg-soft2 cursor-pointer text-sm leading-none"
            onClick={onClose}
          >
            ✕
          </button>
        </div>
        <div className="text-[13px] text-sub">{children}</div>
        <div className="flex justify-end gap-3 pt-1">{footer}</div>
      </div>
    </div>
  );
}

interface ConfirmState {
  open: boolean;
  title: string;
  message: string;
  confirmText?: string;
  tone?: "primary" | "success" | "danger";
  requireNote?: boolean;
  notePlaceholder?: string;
  onConfirm?: (note?: string) => void;
}

/** 确认弹窗 Hook：替代 window.confirm / window.prompt */
export function useConfirm() {
  const [state, setState] = useState<ConfirmState>({
    open: false,
    title: "",
    message: "",
  });
  const [note, setNote] = useState("");

  const confirm = (cfg: Omit<ConfirmState, "open">) => {
    setNote("");
    setState({ ...cfg, open: true });
  };

  const element = (
    <Modal
      open={state.open}
      title={state.title}
      onClose={() => setState((s) => ({ ...s, open: false }))}
      footer={
        <>
          <button
            className="btn-outline"
            onClick={() => setState((s) => ({ ...s, open: false }))}
          >
            取消
          </button>
          <button
            className={
              state.tone === "danger"
                ? "btn-danger"
                : state.tone === "success"
                  ? "btn-success"
                  : "btn-primary"
            }
            onClick={() => {
              if (state.requireNote && !note.trim()) return;
              setState((s) => ({ ...s, open: false }));
              state.onConfirm?.(note.trim() || undefined);
            }}
          >
            {state.confirmText ?? "确认"}
          </button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        <div>{state.message}</div>
        {state.requireNote && (
          <>
            <textarea
              className="input !h-20 py-2 resize-none"
              placeholder={state.notePlaceholder ?? "请填写说明（必填）"}
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
            {state.requireNote && !note.trim() && (
              <span className="text-xs text-mute">说明为必填项</span>
            )}
          </>
        )}
      </div>
    </Modal>
  );

  return { confirm, confirmElement: element };
}
