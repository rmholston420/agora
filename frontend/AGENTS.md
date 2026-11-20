# Frontend conventions
- pnpm and TypeScript strict; no explicit any.
- TanStack Query owns server state; Zustand owns UI-only state.
- Consume room events through src/api/useRoomStream.ts.
- Render Markdown through the sanitized renderer; never render supplied raw HTML.
- Disable remote images by default.
- Virtualize lists that can exceed 200 rows.
- Components live in src/components/<area>/; routes live in src/routes/.
- Run pnpm lint, pnpm typecheck, and pnpm test --run.
