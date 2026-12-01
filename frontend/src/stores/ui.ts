/** UI (client) state in Zustand. Server state belongs in TanStack Query (AGENTS.md). */
import { create } from "zustand";
import { persist } from "zustand/middleware";

interface UiState {
  globalKillVisible: boolean;
  setGlobalKillVisible: (v: boolean) => void;
  sidebarOpen: boolean;
  toggleSidebar: () => void;
  /**
   * GUI redesign P4: the global Expert-mode toggle. Plain (default) hides
   * the operator-jargon surfaces (budget bars, run summary, frame JSON,
   * claim ledger, raw event stream); Expert shows everything. Persisted so a
   * technical operator's preference survives reloads — the non-technical
   * default stays plain.
   */
  expertMode: boolean;
  setExpertMode: (v: boolean) => void;
  toggleExpertMode: () => void;
}

export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      globalKillVisible: true, // SEC-9: kill is visible from every page
      setGlobalKillVisible: (v) => set({ globalKillVisible: v }),
      sidebarOpen: true,
      toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),
      expertMode: false,
      setExpertMode: (v) => set({ expertMode: v }),
      toggleExpertMode: () => set((s) => ({ expertMode: !s.expertMode })),
    }),
    { name: "agora-ui" },
  ),
);
