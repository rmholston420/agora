/**
 * Control rail (T4.5, spec §15 / §17.1 / §17.3).
 *
 * Header controls: Pause / Step / Resume / Stop. §17.3: controls are keyboard
 * accessible (native <button>), carry clear disabled reasons (from
 * `controlAvailability`), and show ACKNOWLEDGED server state — the button is
 * disabled while a command is in flight, and the acknowledgement line shows
 * the committed control state + epoch returned by the server, never an
 * optimistic "paused" claim.
 */
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { controlAvailability, type ControlKind, type RoomStatus } from "../lib/controls";

interface Props {
  roomId: string;
  status: RoomStatus;
  hasRun: boolean;
  held: boolean;
}

interface Ack {
  command: string;
  status: string;
  epoch: number;
}

const ORDER: ControlKind[] = ["pause", "step", "resume", "stop"];

export function ControlRail({ roomId, status, hasRun, held }: Props) {
  const qc = useQueryClient();
  const [busy, setBusy] = useState<ControlKind | null>(null);
  const [ack, setAck] = useState<Ack | null>(null);
  const [error, setError] = useState<string | null>(null);

  const avail = controlAvailability({ status, hasRun, held });

  const send = async (kind: ControlKind) => {
    setBusy(kind);
    setError(null);
    try {
      const res = (await api.roomCommand(roomId, kind)) as {
        status?: string;
        control_epoch?: number;
      };
      setAck({
        command: kind,
        status: res.status ?? status,
        epoch: res.control_epoch ?? 0,
      });
      // The command is acknowledged: refetch the room so the rail reflects the
      // committed server state (no optimistic status flip).
      await qc.invalidateQueries({ queryKey: ["room", roomId] });
      qc.invalidateQueries({ queryKey: ["run"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="controls" role="group" aria-label="run controls">
      {ORDER.map((kind) => {
        const c = avail[kind];
        const disabled = !c.enabled || busy !== null;
        return (
          <button
            key={kind}
            type="button"
            data-testid={`control-${kind}`}
            disabled={disabled}
            title={c.reason ?? undefined}
            aria-disabled={disabled}
            onClick={() => void send(kind)}
          >
            {kind}
          </button>
        );
      })}
      {busy !== null && (
        <span className="muted" data-testid="control-busy" role="status">
          {busy}…
        </span>
      )}
      {ack !== null && (
        <span className="muted" data-testid="control-ack">
          {ack.command} acknowledged: {ack.status} (epoch {ack.epoch})
        </span>
      )}
      {error !== null && (
        <span role="alert" data-testid="control-error">
          {error}
        </span>
      )}
    </div>
  );
}
