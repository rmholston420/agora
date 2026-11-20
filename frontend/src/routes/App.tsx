import { Outlet } from "react-router-dom";
import { useUiStore } from "../stores/ui";

export function AppLayout() {
  const killVisible = useUiStore((s) => s.globalKillVisible);
  return (
    <div>
      {killVisible && (
        <div role="status" aria-label="global-kill-banner" style={{ color: "var(--danger)" }}>
          Global controls: available (P3).
        </div>
      )}
      <Outlet />
    </div>
  );
}
