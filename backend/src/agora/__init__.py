"""Agora backend — local multi-agent research & debate platform.

Module layout follows spec §5. Domain code lives in `core/` (pure, no
framework imports); `api/` is the FastAPI edge; `runtime/` is DBOS;
`llm/` is the model gateway (fake by default); `tools/` is the durable
tool surface.
"""

__version__ = "0.1.0"
