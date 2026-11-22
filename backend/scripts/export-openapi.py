#!/usr/bin/env python3
"""Export the live OpenAPI document to ``frontend/openapi.json``.

Run from the backend package (``uv run scripts/export-openapi.py``). T4.1 uses
this as the type-generation source: ``frontend/pnpm typegen`` converts the
document into ``src/api/generated/openapi.d.ts``.

The app is built in fake mode (no model endpoint required) — the exported
schema is the wire contract, which is mode-independent.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("AGORA_MODEL_FAKE", "true")
os.environ.setdefault("AGORA_MODEL_BASE_URL", "http://127.0.0.1:9/v1")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from agora.main import create_app  # noqa: E402
from agora.settings import load_settings  # noqa: E402

out = Path(__file__).resolve().parent.parent.parent / "frontend" / "openapi.json"
app = create_app(load_settings())
doc = app.openapi()
out.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
print(
    f"exported {len(doc.get('components', {}).get('schemas', {}))} schemas, "
    f"{len(doc.get('paths', {}))} paths -> {out}"
)
