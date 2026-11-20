#!/usr/bin/env bash
# T0.1: Static instruction/contract/spec integrity checks (spec §3.2, §3.3, §3.4).
set -euo pipefail
cd "$(dirname "$0")/.."
fail=0
err() { echo "FAIL: $*"; fail=1; }
ok() { echo "ok: $*"; }

# 1) Canonical instructions exist and are non-empty.
for f in AGENTS.md backend/AGENTS.md frontend/AGENTS.md \
         .agents/skills/agora-verify/SKILL.md .agents/skills/agora-handoff/SKILL.md \
         docs/spec/AGORA_SPEC.md docs/STATUS.md docs/adr/0000-template.md; do
  if [[ -s "$f" ]]; then ok "present: $f"; else err "missing or empty: $f"; fi
done

# 2) No forbidden alternative instruction files (tracked OR ignored/untracked).
for pat in '.hermes.md' 'HERMES.md' 'AGENTS.override.md' 'CLAUDE.md' '.cursorrules' '.cursor/rules'; do
  hits=$(find . -path ./node_modules -prune -o -name "$(basename "$pat")" -print 2>/dev/null \
         | grep -v '^./\.git/' || true)
  if [[ -n "$hits" ]]; then err "forbidden instruction file found: $hits"; else ok "absent: $pat"; fi
done

# 3) No hidden HTML comments in instruction files (no embedded override-like content).
for f in AGENTS.md backend/AGENTS.md frontend/AGENTS.md \
         .agents/skills/agora-verify/SKILL.md .agents/skills/agora-handoff/SKILL.md; do
  if grep -nq '<!--' "$f" 2>/dev/null; then err "hidden HTML comment in $f"; else ok "no hidden comments: $f"; fi
done

# 4) Root AGENTS.md names the canonical spec and branch convention.
grep -q 'docs/spec/AGORA_SPEC.md' AGENTS.md && ok "root AGENTS.md cites canonical spec" || err "root AGENTS.md missing spec citation"
grep -q 'task/<TASK-ID>-<slug>' AGENTS.md && ok "root AGENTS.md cites branch convention" || err "root AGENTS.md missing branch convention"

# 5) Skills have valid frontmatter (name + description).
for s in .agents/skills/agora-verify/SKILL.md .agents/skills/agora-handoff/SKILL.md; do
  head -1 "$s" | grep -q '^---$' && ok "$s frontmatter open" || err "$s missing frontmatter"
  grep -q '^name: ' "$s" && ok "$s has name" || err "$s missing name"
  grep -q '^description: ' "$s" && ok "$s has description" || err "$s missing description"
done

# 6) Spec is canonical and lists the required sections 0–25.
for sec in '## 0. Authority' '## 5. Repository' '## 16. API' '## 22. Step-by-step' '## 24. Definition of done'; do
  grep -q "^$sec" docs/spec/AGORA_SPEC.md && ok "spec section: $sec" || err "spec missing section: $sec"
done

# 7) STATUS board lists every task ID T0.1..T8.2.
for t in T0.1 T0.2 T0.3 T0.4 T0.5 T0.6 T1.1 T1.2 T1.3 T1.4 T1.5 \
         T2.1 T2.2 T2.3 T2.4 T3.1 T3.2 T3.3 T3.4 T3.5 T3.6 T3.7 T3.8 \
         T4.1 T4.2 T4.3 T4.4 T4.5 T4.6 T5.1 T5.2 T5.3 T5.4 T5.5 T5.6 \
         T6.1 T6.2 T6.3 T6.4 T7.1 T7.2 T7.3 T7.4 T8.1 T8.2; do
  grep -q "^| $t " docs/STATUS.md && ok "status: $t" || err "STATUS.md missing task row: $t"
done

# 8) No credentials committed (static placeholders, env var refs, and dev-only
#    example DB passwords are excluded).
cred_hits=$(grep -rniE '(api[_-]?key|secret|password|token)[[:space:]]*[=:][[:space:]]*["'\'']?[A-Za-z0-9._-]{16,}' \
     --include='*.md' --include='*.py' --include='*.ts' --include='*.tsx' --include='*.yaml' --include='*.yml' --include='*.json' --include='*.sh' \
     . 2>/dev/null \
     | grep -v '^./.git/' \
     | grep -vE '(=EMPTY|="EMPTY"|: EMPTY|agora@|AGORA_MODEL_ID|=\$\{|=\$\(|secrets\.|secrets\.py|getenv|environ|os\.environ|secrets\.token|secrets\.SystemRandom|token_urlsafe|token_hex|token_bytes)' \
     || true)
if [[ -n "$cred_hits" ]]; then echo "$cred_hits"; err "possible committed credential (review above)"; else ok "no obvious committed credentials"; fi

if [[ $fail -ne 0 ]]; then echo "check-instructions: FAILED"; exit 1; fi
echo "check-instructions: PASS"
