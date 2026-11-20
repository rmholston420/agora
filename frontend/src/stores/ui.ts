/** UI (client) state in Zustand. Server state belongs in TanStack Query (AGENTS.md). */
import { create } from "zustand";

interface UiState {
  globalKillVisible: boolean;
  setGlobalKillVisible: (v: boolean) => void;
  sidebarOpen: boolean;
  toggleSidebar: () => void;
}

export const useUiStore = create<UiState>((set) => ({
  globalKillVisible: true, // SEC-9: kill is visible from every page
  setGlobalKillVisible: (v) => set({ globalKillVisible: v }),
  sidebarOpen: true,
  toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),
}));
