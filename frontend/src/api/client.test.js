import { describe, expect, it, vi } from "vitest";

import { ApiError, createApiClient } from "./client";

function fakeResponse(payload, { ok = true, status = 200 } = {}) {
  return {
    ok,
    status,
    json: vi.fn().mockResolvedValue(payload),
  };
}

describe("createApiClient", () => {
  it("construye la búsqueda, codifica los parámetros y devuelve el JSON", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(
      fakeResponse({
        items: [{ track_id: "abc123", title: "Rock" }],
        total: 1,
        query: "rock & roll",
      }),
    );
    const client = createApiClient({ baseUrl: "/api/", fetchImpl });

    const result = await client.searchTracks("rock & roll", { limit: 8 });

    expect(fetchImpl).toHaveBeenCalledWith(
      "/api/catalog/search?q=rock+%26+roll&limit=8",
      expect.objectContaining({
        headers: expect.objectContaining({ Accept: "application/json" }),
      }),
    );
    expect(result.items[0].track_id).toBe("abc123");
  });

  it("convierte una respuesta de error del backend en ApiError", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(
      fakeResponse(
        { code: "SERVICE_UNAVAILABLE", message: "La base de datos no responde." },
        { ok: false, status: 503 },
      ),
    );
    const client = createApiClient({ baseUrl: "/api", fetchImpl });

    await expect(client.searchTracks("rock")).rejects.toMatchObject({
      name: "ApiError",
      message: "La base de datos no responde.",
      status: 503,
      code: "SERVICE_UNAVAILABLE",
    });
  });

  it("informa un error de red con un mensaje entendible", async () => {
    const fetchImpl = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    const client = createApiClient({ baseUrl: "/api", fetchImpl });

    await expect(client.searchTracks("rock")).rejects.toBeInstanceOf(ApiError);
    await expect(client.searchTracks("rock")).rejects.toThrow(
      "No fue posible conectar con el servidor.",
    );
  });

  it("codifica el identificador al pedir el detalle", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(fakeResponse({ track_id: "a/b" }));
    const client = createApiClient({ baseUrl: "/api", fetchImpl });

    await client.getTrack("a/b");

    expect(fetchImpl).toHaveBeenCalledWith(
      "/api/catalog/tracks/a%2Fb",
      expect.any(Object),
    );
  });

  it("adjunta el token Bearer en rutas protegidas y soporta 204 sin cuerpo", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(fakeResponse(null, { status: 204 }));
    const client = createApiClient({
      baseUrl: "/api",
      fetchImpl,
      getToken: () => "jwt-token-demo",
    });

    const out = await client.addFavorite("sim_rock_01");

    expect(out).toBeNull();
    expect(fetchImpl).toHaveBeenCalledWith(
      "/api/favorites/sim_rock_01",
      expect.objectContaining({
        method: "PUT",
        headers: expect.objectContaining({
          Authorization: "Bearer jwt-token-demo",
        }),
      }),
    );
  });

  it("envía JSON en eventos de escucha y onboarding", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(fakeResponse({ type: "onboarding", tracks: [] }));
    const client = createApiClient({ baseUrl: "/api", fetchImpl });
    client.setToken("tok-1");

    await client.saveOnboarding({ genre_ids: [1, 2, 3], artist_ids: [] });
    await client.getRecommendations({ limit: 8 });

    expect(fetchImpl).toHaveBeenNthCalledWith(
      1,
      "/api/recommendations/onboarding",
      expect.objectContaining({
        method: "PUT",
        body: JSON.stringify({ genre_ids: [1, 2, 3], artist_ids: [] }),
      }),
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      2,
      "/api/recommendations?limit=8",
      expect.any(Object),
    );
  });

  it("permite actualizar eventos con keepalive y excluir pistas al refrescar recomendaciones", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(fakeResponse({ id: 9, tracks: [] }));
    const client = createApiClient({ baseUrl: "/api", fetchImpl });
    client.setToken("tok-1");

    await client.recordListeningEvent(
      { track_id: "t1", seconds_listened: 10, duration_s: 120, session_id: "s1" },
      { keepalive: true },
    );
    await client.updateListeningEvent(
      9,
      { seconds_listened: 35, duration_s: 120 },
      { keepalive: true },
    );
    await client.getRecommendations({ limit: 8, excludeTrackIds: ["t1", "t2"] });

    expect(fetchImpl).toHaveBeenNthCalledWith(
      1,
      "/api/listening/events",
      expect.objectContaining({ method: "POST", keepalive: true }),
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      2,
      "/api/listening/events/9",
      expect.objectContaining({ method: "PUT", keepalive: true }),
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      3,
      "/api/recommendations?limit=8&exclude_track_ids=t1%2Ct2",
      expect.any(Object),
    );
  });
});
