/**
 * SDX S2 (T2.x) — sealed-ballot reveal window (spec §6.3): the seal open/close
 * timestamps, whether it has been revealed, and the count of sealed stances.
 * Rendered inline under a ballot tally in the forum console. A 404 (no sealed
 * phase on this ballot) is a muted note, not an error.
 */
import { useQuery } from "@tanstack/react-query";
import { api, ApiError } from "../api/client";

export function SdxSealStatus({ roomId, ballotId }: { roomId: string; ballotId: string }) {
  const seal = useQuery({
    queryKey: ["social", roomId, "ballot", ballotId, "seal-status"],
    queryFn: ({ signal }) => api.getSdxSealStatus(roomId, ballotId, signal),
    retry: false,
  });

  if (seal.isLoading) return null;
  if (seal.error) {
    // 404 = the ballot has no sealed phase (a plain open ballot).
    const nf = seal.error instanceof ApiError && seal.error.status === 404;
    return (
      <p className="muted" data-testid="ballot-seal-note">
        {nf ? "No sealed phase for this ballot." : `Seal status unavailable: ${seal.error.message}`}
      </p>
    );
  }
  const s = seal.data!;
  const revealed = s.revealed_at !== null;
  return (
    <p data-testid="ballot-seal-status" data-revealed={revealed}>
      <span className="muted">sealed phase:</span>{" "}
      {s.sealed_stance_count} sealed stance{s.sealed_stance_count === 1 ? "" : "s"}
      {s.sealed_opens_at && <span className="muted"> · opens {s.sealed_opens_at}</span>}
      {s.sealed_closes_at && <span className="muted"> · closes {s.sealed_closes_at}</span>}
      {revealed ? (
        <span data-testid="ballot-seal-revealed"> · revealed {s.revealed_at}</span>
      ) : (
        <span className="muted" data-testid="ballot-seal-pending">
          · awaiting reveal
        </span>
      )}
    </p>
  );
}
