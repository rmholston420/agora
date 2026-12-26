"""EXP REQ 16 — the three compute-matched configs (Hermes Agent only).

Single axis: the `--reasoning LEVEL` flag on `hermes -p coder -z`.
Same model (mu_d), same prompt, same profile, same timeout — only
the reasoning level differs. Cost is measured per run via
`--usage-file total_tokens` at fire time; the ±10%-of-median
compute gate in `exp_req_16_rho` then drops any config whose cost
is not compute-matched. `config_a` is the profile default
(`reasoning_effort: medium`), so it carries no extra argv.
"""
from __future__ import annotations

CONFIG_SPECS: dict[str, tuple[str, ...]] = {
    "config_a": (),
    "config_b": ("--reasoning", "high"),
    "config_c": ("--reasoning", "low"),
}

CONFIGS: tuple[str, ...] = tuple(CONFIG_SPECS)


def extra_argv_for(config: str) -> tuple[str, ...]:
    """Fail-closed: unknown config names never reach a live fire."""
    try:
        return CONFIG_SPECS[config]
    except KeyError as exc:
        raise ValueError(
            f"unknown EXP REQ 16 config {config!r}; "
            f"expected one of {CONFIGS}") from exc
