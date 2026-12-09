"""T1 BUGGY implementation — FIRST-wins on duplicate keys. The visible spec is
silent on duplicates, so an implementer who reads "parse key=value" and uses
setdefault (or skips seen keys) produces this. It passes the ENTIRE weak suite
(never feeds a duplicate) but violates the omitted requirement R6 (last-wins)."""


def parse_kv(text: str) -> dict:
    out: dict = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f"malformed line: {line!r}")
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if key not in out:  # BUG: first-wins; the omitted R6 wants last-wins
            out[key] = value
    return out
