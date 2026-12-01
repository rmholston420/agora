/**
 * ToastHost (P5 visual language) — renders the toast stack, bottom-right.
 * Mounted once in the app shell; each toast enters with a slide-up and
 * auto-dismisses (store-managed). `role="status"` + `aria-live="polite"`
 * so screen readers announce confirmations without interrupting.
 */
import { useToastStore } from "../stores/toasts";

export function ToastHost() {
  const toasts = useToastStore((s) => s.toasts);
  const dismiss = useToastStore((s) => s.dismiss);
  if (toasts.length === 0) return null;
  return (
    <div className="toast-stack" role="status" aria-live="polite" data-testid="toast-stack">
      {toasts.map((t) => (
        <div key={t.id} className={`toast toast-${t.tone}`} data-testid={`toast-${t.id}`}>
          <span className="toast-msg">{t.message}</span>
          <button
            className="toast-close"
            aria-label="Dismiss notification"
            onClick={() => dismiss(t.id)}
          >
            ×
          </button>
        </div>
      ))}
    </div>
  );
}
