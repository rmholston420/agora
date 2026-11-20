# Backend conventions
- Python 3.12+, uv, SQLAlchemy async, one AsyncSession per request or step.
- core/ contains pure domain logic and imports no I/O layers.
- Generate UUIDv7 through agora.core.ids.new_id().
- Use timezone-aware UTC timestamps.
- Workflow bodies are deterministic; I/O, time, and randomness belong in steps.
- All logical domain effects use transactional mutation and stable effect keys.
- Freeze instruction/profile/schema versions for activations.
- Contract changes require explicit schema versioning and compatibility review.
- Run uv run pytest, uv run ruff check, and uv run pyright.
