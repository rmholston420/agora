import { describe, expect, it } from "vitest";
import { useUiStore } from "./ui";

describe("ui store", () => {
  it("toggles sidebar", () => {
    const before = useUiStore.getState().sidebarOpen;
    useUiStore.getState().toggleSidebar();
    expect(useUiStore.getState().sidebarOpen).toBe(!before);
    useUiStore.getState().toggleSidebar();
    expect(useUiStore.getState().sidebarOpen).toBe(before);
  });

  it("global kill is visible by default (SEC-9)", () => {
    expect(useUiStore.getState().globalKillVisible).toBe(true);
  });

  it("expert mode defaults to plain and toggles", () => {
    expect(useUiStore.getState().expertMode).toBe(false);
    useUiStore.getState().toggleExpertMode();
    expect(useUiStore.getState().expertMode).toBe(true);
    useUiStore.getState().toggleExpertMode();
    expect(useUiStore.getState().expertMode).toBe(false);
  });
});
