"""T1 reference solution — KNOWN CORRECT (last-wins on duplicate keys)."""


def parse_kv(text: str) -> dict:
    out: dict = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f"malformed line: {line!r}")
        key, _, value = line.partition("=")
        out[key.strip()] = value.strip()
    return out
