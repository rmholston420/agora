/**
 * Toast notifications (P5 visual language) — lightweight, dependency-free.
 *
 * Actions surface a short confirmation ("Discussion created", "Participant
 * added") so user-initiated changes are acknowledged without navigation.
 * Toasts auto-dismiss; no persistence (they are transient by nature).
 */
import { create } from "zustand";

export interface Toast {
  id: number;
  /** Plain confirmation text (the user already did the action; this is the receipt). */
  message: string;
  /** "success" or "error" — controls the accent rail color. */
  tone: "success" | "error";
}

interface ToastState {
  toasts: Toast[];
  push: (message: string, tone?: Toast["tone"]) => void;
  dismiss: (id: number) => void;
}

let nextId = 1;
const AUTO_DISMISS_MS = 4200;

export const useToastStore = create<ToastState>((set) => ({
  toasts: [],
  push: (message, tone = "success") => {
    const id = nextId++;
    set((s) => ({ toasts: [...s.toasts, { id, message, tone }].slice(-4) })); // cap the stack
    window.setTimeout(() => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })), AUTO_DISMISS_MS);
  },
  dismiss: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
}));

/** Test helper: clear any pending toasts between tests. */
export function resetToasts() {
  useToastStore.setState({ toasts: [] });
}
