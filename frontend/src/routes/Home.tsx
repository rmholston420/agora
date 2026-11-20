import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { renderMarkdown } from "../lib/markdown";

export function Home() {
  const health = useQuery({ queryKey: ["health"], queryFn: ({ signal }) => api.health(signal) });
  return (
    <main className="card">
      <h1>Agora</h1>
      {health.data ? (
        <p>
          env: {health.data.env} · model: {health.data.model_fake ? "fake" : "live"} · db:{" "}
          {health.data.database}
        </p>
      ) : health.isError ? (
        <p className="muted">API unreachable.</p>
      ) : (
        <p className="muted">loading…</p>
      )}
      <section aria-label="sample-content">
        <h2>Sample (sanitized)</h2>
        <div dangerouslySetInnerHTML={{ __html: renderMarkdown("**hello** <script>alert(1)</script> [x](javascript:alert(1))") }} />
      </section>
    </main>
  );
}
