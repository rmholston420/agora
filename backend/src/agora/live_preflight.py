"""Live preflight authorization gate (spec §21.1, T0.6).

Explicit live invocations (model at :8090, public network) cannot proceed
without operator authorization:

  AGORA_LIVE=1            — operator acknowledges live mode for this run
  AGORA_LIVE_AUTH=<token> — must equal AgoraSettings.AGORA_OPERATOR_TOKEN
                            (the per-machine operator token), proving the
                            command was run by the operator, not by code.

Both must be set; either missing/mismatched raises LiveNotAuthorized.
"""

from __future__ import annotations

import os


class LiveNotAuthorized(RuntimeError):
    """Raised when a live endpoint/network use is attempted without operator authorization."""


def require_live(kind: str) -> None:
    """Authorize live `kind` use ("model" or "net") or raise LiveNotAuthorized."""
    if os.environ.get("AGORA_LIVE") != "1":
        raise LiveNotAuthorized(f"live {kind} invocation requires AGORA_LIVE=1 (operator acknowledgment)")
    auth = os.environ.get("AGORA_LIVE_AUTH", "")
    token = os.environ.get("AGORA_OPERATOR_TOKEN", "")
    if not auth or not token or auth != token:
        raise LiveNotAuthorized(
            f"live {kind} invocation requires AGORA_LIVE_AUTH to match AGORA_OPERATOR_TOKEN "
            "(operator proof-of-authorization)"
        )


def live_authorized(kind: str = "model") -> bool:
    """Non-raising predicate for UI/logic use."""
    try:
        require_live(kind)
        return True
    except LiveNotAuthorized:
        return False
