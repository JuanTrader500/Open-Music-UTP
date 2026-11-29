export class ApiError extends Error {
  constructor(message, { status = 0, code = null } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function readError(response) {
  try {
    const payload = await response.json();
    return {
      message: payload?.message || payload?.detail || `Error HTTP ${response.status}`,
      code: payload?.code ?? null,
    };
  } catch {
    return {
      message: `Error HTTP ${response.status}`,
      code: null,
    };
  }
}

/**
 * Cliente REST (patrón Adapter sobre `fetch`). En producción el frontend vive
 * detrás de nginx y llama rutas relativas `/api`; en desarrollo Vite redirige
 * al backend 7845.
 */
export function createApiClient({
  baseUrl = import.meta.env?.VITE_API_BASE_URL || "/api",
  fetchImpl = globalThis.fetch,
  getToken = null,
} = {}) {
  if (typeof fetchImpl !== "function") {
    throw new Error("fetch no está disponible en este entorno.");
  }

  const normalizedBase = baseUrl.replace(/\/$/, "");
  let runtimeToken = null;

  function resolveToken() {
    if (typeof getToken === "function") {
      return getToken() || runtimeToken;
    }
    return runtimeToken;
  }

  async function request(path, options = {}) {
    const { headers, json, body, keepalive = false, ...rest } = options;
    const serializedBody = json !== undefined ? JSON.stringify(json) : body;
    const token = resolveToken();
    let response;

    try {
      response = await fetchImpl(`${normalizedBase}${path}`, {
        ...rest,
        ...(keepalive ? { keepalive: true } : {}),
        ...(serializedBody !== undefined ? { body: serializedBody } : {}),
        headers: {
          Accept: "application/json",
          ...(serializedBody !== undefined ? { "Content-Type": "application/json" } : {}),
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...headers,
        },
      });
    } catch (error) {
      if (error?.name === "AbortError") {
        throw error;
      }
      throw new ApiError("No fue posible conectar con el servidor.", {
        code: "NETWORK_ERROR",
      });
    }

    if (!response.ok) {
      const { message, code } = await readError(response);
      throw new ApiError(message, { status: response.status, code });
    }

    if (response.status === 204) {
      return null;
    }
    return response.json();
  }

  return {
    setToken(token) {
      runtimeToken = token || null;
    },

    // ------------------------- Catálogo -------------------------
    searchTracks(query, { limit = 12, signal } = {}) {
      const params = new URLSearchParams({
        q: query,
        limit: String(limit),
      });
      return request(`/catalog/search?${params.toString()}`, { signal });
    },

    getTrack(trackId, { signal } = {}) {
      return request(`/catalog/tracks/${encodeURIComponent(trackId)}`, { signal });
    },

    markUnplayable(trackId) {
      return request(`/catalog/tracks/${encodeURIComponent(trackId)}/unplayable`, {
        method: "POST",
      });
    },

    listGenres({ signal } = {}) {
      return request("/catalog/genres", { signal });
    },

    listArtists({ genreIds, query, limit = 50, offset = 0, signal } = {}) {
      const params = new URLSearchParams({
        limit: String(limit),
        offset: String(offset),
      });
      if (genreIds?.length) {
        params.set("genre_ids", genreIds.join(","));
      }
      if (query) {
        params.set("q", query);
      }
      return request(`/catalog/artists?${params.toString()}`, { signal });
    },

    // ------------------------- Auth & Privacidad -------------------------
    register({ email, password, accept_privacy = true }) {
      return request("/auth/register", {
        method: "POST",
        json: { email, password, accept_privacy },
      });
    },

    login({ email, password }) {
      return request("/auth/login", {
        method: "POST",
        json: { email, password },
      });
    },

    logout() {
      return request("/auth/logout", { method: "POST" });
    },

    getMe({ signal } = {}) {
      return request("/auth/me", { signal });
    },

    exportData() {
      return request("/auth/export");
    },

    deleteAccount() {
      return request("/auth/account", { method: "DELETE" });
    },

    // ------------------------- Playlists -------------------------
    listPlaylists() {
      return request("/playlists");
    },

    createPlaylist(name) {
      return request("/playlists", {
        method: "POST",
        json: { name },
      });
    },

    getPlaylist(playlistId) {
      return request(`/playlists/${encodeURIComponent(playlistId)}`);
    },

    renamePlaylist(playlistId, name) {
      return request(`/playlists/${encodeURIComponent(playlistId)}`, {
        method: "PATCH",
        json: { name },
      });
    },

    deletePlaylist(playlistId, confirm = true) {
      const params = new URLSearchParams({ confirm: String(confirm) });
      return request(`/playlists/${encodeURIComponent(playlistId)}?${params.toString()}`, {
        method: "DELETE",
      });
    },

    addTrackToPlaylist(playlistId, trackId, confirmDuplicate = false) {
      return request(`/playlists/${encodeURIComponent(playlistId)}/tracks`, {
        method: "POST",
        json: { track_id: trackId, confirm_duplicate: confirmDuplicate },
      });
    },

    reorderPlaylistTracks(playlistId, playlistTrackIds) {
      return request(`/playlists/${encodeURIComponent(playlistId)}/tracks/order`, {
        method: "PUT",
        json: { playlist_track_ids: playlistTrackIds },
      });
    },

    removeTrackFromPlaylist(playlistId, playlistTrackId) {
      return request(
        `/playlists/${encodeURIComponent(playlistId)}/tracks/${encodeURIComponent(playlistTrackId)}`,
        { method: "DELETE" },
      );
    },

    // ------------------------- Favoritos -------------------------
    listFavorites() {
      return request("/favorites");
    },

    addFavorite(trackId) {
      return request(`/favorites/${encodeURIComponent(trackId)}`, {
        method: "PUT",
      });
    },

    removeFavorite(trackId) {
      return request(`/favorites/${encodeURIComponent(trackId)}`, {
        method: "DELETE",
      });
    },

    // ------------------------- Escucha -------------------------
    recordListeningEvent(payload, { keepalive = false } = {}) {
      return request("/listening/events", {
        method: "POST",
        json: payload,
        keepalive,
      });
    },

    updateListeningEvent(eventId, payload, { keepalive = false } = {}) {
      return request(`/listening/events/${encodeURIComponent(eventId)}`, {
        method: "PUT",
        json: payload,
        keepalive,
      });
    },

    getListeningHistory({ limit = 20, offset = 0 } = {}) {
      const params = new URLSearchParams({
        limit: String(limit),
        offset: String(offset),
      });
      return request(`/listening/history?${params.toString()}`);
    },

    getListeningSummary() {
      return request("/listening/summary");
    },

    // ------------------------- Recomendaciones -------------------------
    getRecommendations({ limit, excludeTrackIds, signal } = {}) {
      const params = new URLSearchParams();
      if (limit) {
        params.set("limit", String(limit));
      }
      if (excludeTrackIds?.length) {
        params.set("exclude_track_ids", excludeTrackIds.join(","));
      }
      const query = params.toString();
      return request(`/recommendations${query ? `?${query}` : ""}`, { signal });
    },

    getOnboarding() {
      return request("/recommendations/onboarding");
    },

    saveOnboarding({ genre_ids, artist_ids = [] }) {
      return request("/recommendations/onboarding", {
        method: "PUT",
        json: { genre_ids, artist_ids },
      });
    },
  };
}
