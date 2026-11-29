import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App.vue";

const mocks = vi.hoisted(() => ({
  searchTracks: vi.fn(),
  getRecommendations: vi.fn(),
  login: vi.fn(),
  getMe: vi.fn(),
  listFavorites: vi.fn(),
  listPlaylists: vi.fn(),
  createPlaylist: vi.fn(),
  addTrackToPlaylist: vi.fn(),
  recordListeningEvent: vi.fn(),
  updateListeningEvent: vi.fn(),
  getListeningHistory: vi.fn(),
  getListeningSummary: vi.fn(),
  emitPlayerState: null,
  play: vi.fn(),
  resume: vi.fn(),
  pause: vi.fn(),
  seekTo: vi.fn(),
  setVolume: vi.fn((v) => v),
  setMuted: vi.fn((m) => m),
  getCurrentTime: vi.fn(() => 0),
  getDuration: vi.fn(() => 0),
  destroy: vi.fn(),
}));

vi.mock("./api/client", () => ({
  createApiClient: () => ({
    setToken: vi.fn(),
    searchTracks: mocks.searchTracks,
    getRecommendations: mocks.getRecommendations,
    login: mocks.login,
    getMe: mocks.getMe,
    listFavorites: mocks.listFavorites,
    listPlaylists: mocks.listPlaylists,
    createPlaylist: mocks.createPlaylist,
    addTrackToPlaylist: mocks.addTrackToPlaylist,
    recordListeningEvent: mocks.recordListeningEvent,
    updateListeningEvent: mocks.updateListeningEvent,
    getListeningHistory: mocks.getListeningHistory,
    getListeningSummary: mocks.getListeningSummary,
  }),
}));

vi.mock("./player/playerController", () => ({
  YouTubePlayer: class {
    constructor(opts = {}) {
      mocks.emitPlayerState = (code) => opts.onStateChange?.(code);
    }
    ready = false;
    volume = 100;
    muted = false;
    play = mocks.play;
    resume = mocks.resume;
    pause = mocks.pause;
    seekTo = mocks.seekTo;
    setVolume = mocks.setVolume;
    setMuted = mocks.setMuted;
    getCurrentTime = mocks.getCurrentTime;
    getDuration = mocks.getDuration;
    destroy = mocks.destroy;
  },
}));

const track = {
  track_id: "abc123",
  title: "Fuego en la Avenida",
  artist: { id: 1, name: "Los Cafeteros Eléctricos" },
  genre: { id: 1, code: "rock", name: "Rock" },
  duration_s: 215,
  view_count: 1200000,
  like_count: 40000,
  thumbnail_url: "https://i.ytimg.com/vi/abc123/mqdefault.jpg",
  is_embeddable: true,
};

async function searchFor(wrapper, query = "rock") {
  await wrapper.find("#track-query").setValue(query);
  await wrapper.find("form").trigger("submit");
  await flushPromises();
}

describe("App", () => {
  beforeEach(() => {
    localStorage.clear();
    mocks.searchTracks.mockReset();
    mocks.getRecommendations.mockReset();
    mocks.login.mockReset();
    mocks.getMe.mockReset();
    mocks.listFavorites.mockReset();
    mocks.listPlaylists.mockReset();
    mocks.createPlaylist.mockReset();
    mocks.addTrackToPlaylist.mockReset();
    mocks.recordListeningEvent.mockReset();
    mocks.updateListeningEvent.mockReset();
    mocks.getListeningHistory.mockReset();
    mocks.getListeningSummary.mockReset();
    mocks.getListeningHistory.mockResolvedValue({ items: [], total: 0 });
    mocks.getListeningSummary.mockResolvedValue({
      top_genres: [],
      top_artists: [],
      total_seconds: 0,
      total_events: 0,
      valid_events: 0,
    });
    mocks.play.mockReset();
    mocks.resume.mockReset();
    mocks.pause.mockReset();
    mocks.seekTo.mockReset();
    mocks.setVolume.mockClear();
    mocks.setMuted.mockClear();
    mocks.getCurrentTime.mockReset();
    mocks.getDuration.mockReset();
    mocks.destroy.mockReset();
    mocks.getCurrentTime.mockReturnValue(0);
    mocks.getDuration.mockReturnValue(0);
    mocks.searchTracks.mockResolvedValue({ items: [], total: 0, query: "" });
    mocks.getRecommendations.mockResolvedValue({ type: "guest", tracks: [], artists: [] });
  });

  it("carga las tendencias al abrir la página", async () => {
    const wrapper = mount(App);
    await flushPromises();

    expect(mocks.searchTracks).toHaveBeenCalledWith("rock", { limit: 12 });
    expect(wrapper.text()).toContain("Tendencias desde YouTube");

    wrapper.unmount();
  });

  it("envía la búsqueda al pulsar el botón de la lupa", async () => {
    const wrapper = mount(App);
    await flushPromises();
    mocks.searchTracks.mockClear();

    await wrapper.find("#track-query").setValue("salsa");
    await wrapper.find(".search-form__icon").trigger("click");
    await flushPromises();

    expect(mocks.searchTracks).toHaveBeenCalledWith("salsa", { limit: 12 });
    wrapper.unmount();
  });

  it("muestra la miniatura y reproduce la tarjeta seleccionada", async () => {
    mocks.searchTracks.mockResolvedValue({
      items: [track],
      total: 1,
      query: "rock",
    });
    const wrapper = mount(App);
    await flushPromises();

    await searchFor(wrapper);

    expect(mocks.searchTracks).toHaveBeenCalledWith("rock", { limit: 12 });
    expect(wrapper.find(".track-card__thumb img").attributes("src")).toBe(
      track.thumbnail_url,
    );
    expect(wrapper.text()).toContain("Los Cafeteros Eléctricos");
    expect(wrapper.text()).toContain("3:35");

    await wrapper.find(".track-card__button").trigger("click");
    await flushPromises();

    expect(mocks.play).toHaveBeenCalledWith("abc123");
    expect(wrapper.find(".player__details").text()).toContain(track.title);

    wrapper.unmount();
    expect(mocks.destroy).toHaveBeenCalled();
  });

  it("muestra el error del backend", async () => {
    mocks.searchTracks.mockRejectedValue(new Error("La base de datos no responde."));
    const wrapper = mount(App);
    await flushPromises();

    await searchFor(wrapper);

    expect(wrapper.find(".alert").text()).toBe("La base de datos no responde.");
  });

  it("valida que la búsqueda tenga al menos dos caracteres", async () => {
    const wrapper = mount(App);
    await flushPromises();
    mocks.searchTracks.mockClear();

    await searchFor(wrapper, "a");

    expect(mocks.searchTracks).not.toHaveBeenCalled();
    expect(wrapper.find(".alert").text()).toContain("al menos 2 caracteres");
  });

  it("muestra recomendaciones reales y controles de volumen y cola", async () => {
    mocks.getRecommendations.mockResolvedValue({
      type: "guest",
      tracks: [track],
      artists: [{ id: 1, name: "Los Cafeteros Eléctricos" }],
    });
    const wrapper = mount(App);
    await flushPromises();

    expect(wrapper.text()).toContain("Recomendaciones para ti");
    expect(wrapper.text()).toContain("Populares del catálogo");

    const volumeInput = wrapper.find(".player-bar__volume");
    await volumeInput.setValue("55");
    expect(mocks.setVolume).toHaveBeenCalledWith(55);

    wrapper.unmount();
  });

  it("permite abrir el modal de inicio de sesión y autenticar", async () => {
    mocks.login.mockResolvedValue({ access_token: "tok-123", expires_in: 3600 });
    mocks.getMe.mockResolvedValue({ id: "u1", email: "ana@utp.edu.co", is_simulated: false });
    mocks.listFavorites.mockResolvedValue({ items: [], total: 0 });
    mocks.listPlaylists.mockResolvedValue({ items: [], total: 0 });

    const wrapper = mount(App);
    await flushPromises();

    const loginBtn = wrapper.findAll("button").find((b) => b.text().includes("Iniciar sesión"));
    await loginBtn.trigger("click");
    await wrapper.find('.modal-form input[type="email"]').setValue("ana@utp.edu.co");
    await wrapper.find('.modal-form input[type="password"]').setValue("Clave-segura-123");
    await wrapper.find(".modal-form").trigger("submit");
    await flushPromises();

    expect(mocks.login).toHaveBeenCalledWith({
      email: "ana@utp.edu.co",
      password: "Clave-segura-123",
    });
    expect(wrapper.text()).toContain("ana@utp.edu.co");

    wrapper.unmount();
  });

  it("rota recomendaciones al pulsar Actualizar excluyendo las ya vistas", async () => {
    const secondTrack = { ...track, track_id: "xyz999", title: "Otra Canción" };
    mocks.getRecommendations
      .mockResolvedValueOnce({
        type: "guest",
        tracks: [track],
        artists: [{ id: 1, name: "Los Cafeteros Eléctricos" }],
      })
      .mockResolvedValueOnce({
        type: "guest",
        tracks: [secondTrack],
        artists: [{ id: 2, name: "Otro Artista" }],
      });

    const wrapper = mount(App);
    await flushPromises();
    expect(wrapper.text()).toContain("Fuego en la Avenida");

    const refreshBtn = wrapper
      .findAll("button")
      .find((b) => b.text().trim() === "Actualizar");
    await refreshBtn.trigger("click");
    await flushPromises();

    expect(mocks.getRecommendations).toHaveBeenLastCalledWith({
      limit: 8,
      excludeTrackIds: ["abc123"],
    });
    expect(wrapper.text()).toContain("Otra Canción");
    expect(wrapper.text()).toContain("Lista actualizada.");

    wrapper.unmount();
  });

  it("permite abrir + Playlist desde tarjeta o reproductor y crear playlist desde el modal", async () => {
    mocks.login.mockResolvedValue({ access_token: "tok-123", expires_in: 3600 });
    mocks.getMe.mockResolvedValue({ id: "u1", email: "ana@utp.edu.co", is_simulated: false });
    mocks.listFavorites.mockResolvedValue({ items: [], total: 0 });
    mocks.listPlaylists.mockResolvedValue({ items: [], total: 0 });
    mocks.createPlaylist.mockResolvedValue({
      id: "pl-1",
      name: "Mi Mix UTP",
      track_count: 0,
      tracks: [],
    });
    mocks.addTrackToPlaylist.mockResolvedValue({
      id: "pl-1",
      name: "Mi Mix UTP",
      track_count: 1,
      tracks: [{ ...track, playlist_track_id: 1, position: 1 }],
    });
    mocks.searchTracks.mockResolvedValue({ items: [track], total: 1, query: "rock" });

    const wrapper = mount(App);
    await flushPromises();

    // Autenticarse primero
    await wrapper.findAll("button").find((b) => b.text().includes("Iniciar sesión")).trigger("click");
    await wrapper.find('.modal-form input[type="email"]').setValue("ana@utp.edu.co");
    await wrapper.find('.modal-form input[type="password"]').setValue("Clave-segura-123");
    await wrapper.find(".modal-form").trigger("submit");
    await flushPromises();

    const playlistBtn = wrapper.findAll("button").find((b) => b.text().trim() === "+ Playlist");
    expect(playlistBtn).toBeTruthy();
    await playlistBtn.trigger("click");

    await wrapper.find(".modal-quick-playlist input").setValue("Mi Mix UTP");
    await wrapper.find(".modal-quick-playlist").trigger("submit");
    await flushPromises();

    expect(mocks.createPlaylist).toHaveBeenCalledWith("Mi Mix UTP");
    expect(mocks.addTrackToPlaylist).toHaveBeenCalledWith("pl-1", "abc123", false);
    expect(wrapper.text()).toContain("Agregada a “Mi Mix UTP”.");

    wrapper.unmount();
  });

  it("sincroniza escucha en curso al abrir Tu biblioteca", async () => {
    vi.useFakeTimers();
    try {
      mocks.login.mockResolvedValue({ access_token: "tok-123", expires_in: 3600 });
      mocks.getMe.mockResolvedValue({ id: "u1", email: "ana@utp.edu.co", is_simulated: false });
      mocks.listFavorites.mockResolvedValue({ items: [], total: 0 });
      mocks.listPlaylists.mockResolvedValue({ items: [], total: 0 });
      mocks.searchTracks.mockResolvedValue({ items: [track], total: 1, query: "rock" });
      mocks.recordListeningEvent.mockResolvedValue({
        id: 11,
        track_id: "abc123",
        seconds_listened: 35,
        duration_s: 215,
        skipped: false,
      });

      const wrapper = mount(App);
      await flushPromises();

      await wrapper.findAll("button").find((b) => b.text().includes("Iniciar sesión")).trigger("click");
      await wrapper.find('.modal-form input[type="email"]').setValue("ana@utp.edu.co");
      await wrapper.find('.modal-form input[type="password"]').setValue("Clave-segura-123");
      await wrapper.find(".modal-form").trigger("submit");
      await flushPromises();

      await wrapper.find(".track-card__button").trigger("click");
      await flushPromises();
      mocks.emitPlayerState(1);
      vi.advanceTimersByTime(35_000);
      await flushPromises();

      const libBtn = wrapper.findAll("button").find((b) => b.text().includes("Tu biblioteca"));
      await libBtn.trigger("click");
      await flushPromises();

      expect(mocks.recordListeningEvent).toHaveBeenCalledWith(
        expect.objectContaining({
          track_id: "abc123",
        }),
      );

      wrapper.unmount();
    } finally {
      vi.useRealTimers();
    }
  });
});
