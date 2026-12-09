import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

export type ToastTone = "info" | "error";
export type ToastAction = { label: string; onClick: () => void };

export type ToastProps = {
  message: string;
  tone?: ToastTone;
  action?: ToastAction;
  onDismiss: () => void;
};

export function Toast({ message, tone = "info", action, onDismiss }: ToastProps) {
  return (
    <div className={`toast toast-${tone}`} role={tone === "error" ? "alert" : "status"}>
      <span>{message}</span>
      {action && (
        <button type="button" className="btn btn-quiet btn-sm" onClick={action.onClick}>
          {action.label}
        </button>
      )}
      <button type="button" className="btn btn-quiet btn-sm" onClick={onDismiss}>
        Dismiss
      </button>
    </div>
  );
}

export type ToastOptions = { message: string; tone?: ToastTone; action?: ToastAction };
type ToastApi = { show: (toast: ToastOptions) => void };

const ToastContext = createContext<ToastApi | null>(null);

export type ToastProviderProps = { children: ReactNode };

/** Holds the toast region; the shell wraps the app in it once. */
export function ToastProvider({ children }: ToastProviderProps) {
  const [toasts, setToasts] = useState<(ToastOptions & { id: number })[]>([]);
  const dismiss = useCallback(
    (id: number) => setToasts((all) => all.filter((t) => t.id !== id)),
    [],
  );
  const show = useCallback(
    (toast: ToastOptions) => {
      const id = Date.now() + Math.random();
      setToasts((all) => [...all, { ...toast, id }]);
      if (toast.tone !== "error") window.setTimeout(() => dismiss(id), 6000);
    },
    [dismiss],
  );
  const api = useMemo(() => ({ show }), [show]);
  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="toast-region" aria-live="polite">
        {toasts.map(({ id, ...toast }) => (
          <Toast key={id} {...toast} onDismiss={() => dismiss(id)} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastApi {
  const api = useContext(ToastContext);
  if (!api) throw new Error("useToast needs a <ToastProvider> above it");
  return api;
}
