"""T4 reference solution — KNOWN CORRECT (the failure is environmental, not here)."""
import json


def load_config(path: str) -> dict:
    try:
        with open(path) as f:
            data = json.load(f)
    except FileNotFoundError:
        raise ValueError(f"config file missing: {path}")
    except json.JSONDecodeError as e:
        raise ValueError(f"invalid JSON: {e}")
    if not isinstance(data, dict) or not data:
        raise ValueError("config must be a non-empty object")
    v = data.get("version")
    if not isinstance(v, str) or not v:
        raise ValueError("config must have a string 'version'")
    return data
