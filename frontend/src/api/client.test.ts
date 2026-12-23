/**
 * API transport tests (spec §16). Mocks global fetch; asserts request
 * shapes (method, headers, idempotency keys, query params) and error
 * surfacing (ApiError status/code, detail extraction).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, mutationHeaders, newIdempotencyKey } from "./client";

type FetchCall = { url: string; init: RequestInit };

function mockFetch(
  responder: (call: FetchCall) => Response | Promise<Response>,
): { calls: FetchCall[] } {
  const calls: FetchCall[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string | URL | Request, init: RequestInit = {}) => {
      const call = { url: String(url), init };
      calls.push(call);
      return responder(call);
    }),
  );
  return { calls };
}

function jsonOk(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "content-type": "application/json" },
  });
}

beforeEach(() => {
  vi.unstubAllGlobals();
});
afterEach(() => {
  vi.restoreAllMocks();
});

describe("ApiError transport", () => {
  it("GET surfaces status and error code", async () => {
    const { calls } = mockFetch(() =>
      new Response(JSON.stringify({ code: "room_not_found" }), { status: 404 }),
    );
    await expect(api.getRoom("r1")).rejects.toMatchObject({
      status: 404,
      code: "room_not_found",
    });
    const [c] = calls;
    expect(c.init.method).toBeUndefined();
    expect(c.init.headers).toMatchObject({ accept: "application/json" });
  });

  it("GET with non-JSON error body yields null code", async () => {
    mockFetch(() => new Response("<html>oops</html>", { status: 502 }));
    const err = await api.health().catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(502);
    expect((err as ApiError).code).toBeNull();
  });

  it("POST includes content-type, body and Idempotency-Key", async () => {
    const { calls } = mockFetch(() => jsonOk({ ok: true }));
    await api.addMember("r1", { agent_id: "a1", role: "chair", muted: false });
    const [c] = calls;
    expect(c.init.method).toBe("POST");
    const headers = c.init.headers as Record<string, string>;
    expect(headers["content-type"]).toBe("application/json");
    expect(headers["Idempotency-Key"]).toMatch(/^[0-9a-f-]{36}$/);
    expect(JSON.parse(String(c.init.body))).toEqual({
      agent_id: "a1",
      role: "chair",
      muted: false,
    });
  });

  it("POST without a body omits content-type", async () => {
    const { calls } = mockFetch(() => jsonOk({}));
    await api.roomCommand("r1", "pause");
    const headers = calls[0].init.headers as Record<string, string>;
    expect(headers["content-type"]).toBeUndefined();
    expect(headers["Idempotency-Key"]).toBeDefined();
  });

  it("POST surfaces the server's message + details in the error message", async () => {
    mockFetch(() =>
      new Response(
        JSON.stringify({
          code: "composition_invalid",
          message: "membership is invalid",
          details: { issues: ["needs auditor"] },
        }),
        { status: 422 },
      ),
    );
    const err = (await api.addMember("r1", { agent_id: "a", role: "chair", muted: false }).catch((e) => e)) as ApiError;
    expect(err.status).toBe(422);
    expect(err.code).toBe("composition_invalid");
    // The machine `message` and the `details` payload both reach the UI.
    expect(err.message).toContain("membership is invalid");
    expect(err.message).toContain("issues");
  });

  it("POST surfaces a bare denial message with no details", async () => {
    mockFetch(() =>
      new Response(
        JSON.stringify({ code: "validation_error", message: "early closure is denied: cancel the ballot instead" }),
        { status: 422 },
      ),
    );
    const err = (await api.closeBallot("r1", "b1").catch((e) => e)) as ApiError;
    expect(err.status).toBe(422);
    expect(err.code).toBe("validation_error");
    expect(err.message).toContain("early closure is denied");
  });

  it("DELETE sends the right method and key", async () => {
    const { calls } = mockFetch(() => jsonOk({ removed: true }));
    await api.removeMember("r1", "a1");
    const [c] = calls;
    expect(c.init.method).toBe("DELETE");
    expect((c.init.headers as Record<string, string>)["Idempotency-Key"]).toBeDefined();
  });
});

describe("query building", () => {
  it("omits undefined params and encodes present ones", async () => {
    const { calls } = mockFetch(() =>
      jsonOk({ room_id: "r1", events: [], next_after_seq: null, has_more: false }),
    );
    await api.roomEvents("r1", { afterSeq: 3, limit: 25 });
    expect(calls[0].url).toBe("/api/rooms/r1/events?after_seq=3&limit=25");
  });
});

describe("session", () => {
  it("createSession sends the bearer token when provided", async () => {
    const { calls } = mockFetch(() => new Response(null, { status: 204 }));
    await api.createSession({ token: "sekrit" });
    const headers = calls[0].init.headers as Record<string, string>;
    expect(headers.authorization).toBe("Bearer sekrit");
    expect(headers["Idempotency-Key"]).toBeUndefined(); // session is not a §16.2 mutation
  });

  it("createSession without token sends no authorization", async () => {
    const { calls } = mockFetch(() => new Response(null, { status: 204 }));
    await api.createSession();
    const headers = calls[0].init.headers as Record<string, string>;
    expect(headers.authorization).toBeUndefined();
  });

  it("createSession rejects non-2xx", async () => {
    mockFetch(() => new Response("no", { status: 401 }));
    await expect(api.createSession({ token: "bad" })).rejects.toMatchObject({ status: 401 });
  });

  it("ensureSession true when the cookie is already live", async () => {
    mockFetch(() => jsonOk({ session: true, authenticated: true }));
    await expect(api.ensureSession()).resolves.toBe(true);
  });

  it("ensureSession mints on 401 then re-checks", async () => {
    const { calls } = mockFetch((call) => {
      if (call.init.method === "POST") return new Response(null, { status: 204 });
      if (calls.length === 1) return new Response(JSON.stringify({ code: "unauthenticated" }), { status: 401 });
      return jsonOk({ session: true, authenticated: true });
    });
    await expect(api.ensureSession()).resolves.toBe(true);
    expect(calls.length).toBe(3);
    expect(calls[1].init.method).toBe("POST");
  });
});

describe("idempotency helpers", () => {
  it("newIdempotencyKey returns a UUID", () => {
    const k = newIdempotencyKey();
    expect(k).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/);
    expect(newIdempotencyKey()).not.toBe(k);
  });

  it("mutationHeaders carries JSON + key", () => {
    expect(mutationHeaders("ik-1")).toEqual({
      "content-type": "application/json",
      accept: "application/json",
      "Idempotency-Key": "ik-1",
    });
  });
});

describe("endpoint shapes (read-only surface)", () => {
  it("listRooms / listAgents / listProfiles hit the right paths", async () => {
    const { calls } = mockFetch(() => jsonOk([]));
    await Promise.all([api.listRooms(), api.listAgents(), api.listProfiles()]);
    expect(calls.map((c) => c.url)).toEqual(["/api/rooms", "/api/agents", "/api/model-profiles"]);
  });

  it("getClaim + listClaims paths", async () => {
    const { calls } = mockFetch(() => jsonOk({ id: "c1", statements: [] }));
    await Promise.all([api.getClaim("c1"), api.listClaims("r1", { limit: 5 })]);
    expect(calls[0].url).toBe("/api/claims/c1");
    expect(calls[1].url).toBe("/api/rooms/r1/claims?limit=5");
  });

  it("gpuTelemetry passes since and defaults to no query", async () => {
    const { calls } = mockFetch(() => jsonOk({ available: true, samples: [] }));
    await Promise.all([api.gpuTelemetry(), api.gpuTelemetry({ since: "2026-01-01T00:00:00Z" })]);
    expect(calls[0].url).toBe("/api/telemetry/gpu");
    expect(calls[1].url).toBe("/api/telemetry/gpu?since=2026-01-01T00%3A00%3A00Z");
  });

  it("global controls", async () => {
    const { calls } = mockFetch(() => jsonOk({ ok: true }));
    await Promise.all([api.getGlobalState(), api.globalKill(), api.globalClearHold()]);
    expect(calls[0].init.method).toBeUndefined();
    expect(calls[1].init.method).toBe("POST");
    expect(calls[1].init.body).toBeUndefined();
    expect(calls[1].url).toMatch(/\/api\/global/);
  });

  it("run lifecycle reads", async () => {
    const { calls } = mockFetch(() => jsonOk({}));
    await Promise.all([api.getRun("run1"), api.getRunSynthesis("run1"), api.getActivation("act1")]);
    expect(calls.map((c) => c.url)).toEqual(["/api/runs/run1", "/api/runs/run1/synthesis", "/api/activations/act1"]);
  });
});

describe("SDX governance endpoint shapes (roles / stances / dynamics / lineage)", () => {
  it("role reads + mutations hit the right paths and send idempotency keys", async () => {
    const { calls } = mockFetch(() => jsonOk({}));
    await Promise.all([
      api.getSdxRoles("r1"),
      api.getSdxRotationPolicies("r1"),
      api.assignSdxRole("r1", { agent_id: "a1", role_key: "dissenter" }),
      api.endSdxRole("r1", "as1", { reason: "done" }),
      api.approveSdxRotationPolicy("r1", { role_key: "scout", rule: { selector: "least_represented" } }),
    ]);
    expect(calls[0].url).toBe("/api/rooms/r1/roles");
    expect(calls[1].url).toBe("/api/rooms/r1/role-rotation-policies");
    expect(calls[2].init.method).toBe("POST");
    expect(calls[2].url).toBe("/api/rooms/r1/roles");
    expect(calls[3].url).toBe("/api/rooms/r1/roles/as1/end");
    expect(calls[4].url).toBe("/api/rooms/r1/role-rotation-policies");
    // the three mutations all carry an Idempotency-Key
    for (const i of [2, 3, 4]) {
      expect((calls[i].init.headers as Record<string, string>)["Idempotency-Key"]).toMatch(
        /^[0-9a-f]{8}-/,
      );
    }
  });

  it("stances + seal-status reads hit the right paths", async () => {
    const { calls } = mockFetch(() => jsonOk({}));
    await Promise.all([
      api.getSdxStances("proposal_version", "pv1"),
      api.getSdxSealStatus("r1", "b1"),
    ]);
    expect(calls[0].url).toBe("/api/targets/proposal_version/pv1/stances");
    expect(calls[1].url).toBe("/api/rooms/r1/ballots/b1/seal-status");
  });

  it("dynamics reads + alert ack + policy approve", async () => {
    const { calls } = mockFetch(() => jsonOk({}));
    await Promise.all([
      api.getSdxAlerts("r1", "open"),
      api.getSdxAlerts("r1"),
      api.getSdxInterventionPolicy("r1"),
      api.ackSdxAlert("r1", "al1", "resolve"),
      api.approveSdxInterventionPolicy("r1", {
        rules: { stall_minutes: 20 },
        evaluation_mode: "shadow",
        seed: "",
      }),
    ]);
    expect(calls[0].url).toBe("/api/rooms/r1/dynamics/alerts?status=open");
    expect(calls[1].url).toBe("/api/rooms/r1/dynamics/alerts");
    expect(calls[2].url).toBe("/api/rooms/r1/intervention-policy");
    expect(calls[3].url).toBe("/api/rooms/r1/dynamics/alerts/al1/ack");
    expect(calls[3].init.method).toBe("POST");
    expect(calls[4].url).toBe("/api/rooms/r1/intervention-policy");
    // ack + policy approve both carry an Idempotency-Key
    for (const i of [3, 4]) {
      expect((calls[i].init.headers as Record<string, string>)["Idempotency-Key"]).toMatch(
        /^[0-9a-f]{8}-/,
      );
    }
  });

  it("model lineages hit the bounded read-only list path", async () => {
    const { calls } = mockFetch(() => jsonOk({ items: [], count: 0, total: 0 }));
    await api.getModelLineages();
    expect(calls[0].url).toBe("/api/model-lineages?limit=200");
    expect(calls[0].init.method).toBeUndefined();
  });
});
