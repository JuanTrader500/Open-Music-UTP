<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue";

import TrackCard from "./components/TrackCard.vue";
import { createApiClient } from "./api/client";
import { createUnplayableHandler } from "./player/errorHandler";
import { PlayerEventBus } from "./player/events";
import { ListeningTracker } from "./player/listeningTracker";
import { YouTubePlayer } from "./player/playerController";
import { PlayerStateMachine } from "./player/playerState";
import { PlaybackQueue } from "./player/queue";
import { formatDuration } from "./utils/format";

const TOKEN_STORAGE_KEY = "openmusic.auth.token";
const GITHUB_URL = "https://github.com/JuanTrader500/Open-Music-UTP";
const DEFAULT_QUERY = "rock";

function readStoredToken() {
  try {
    return globalThis.localStorage?.getItem?.(TOKEN_STORAGE_KEY) || "";
  } catch {
    return "";
  }
}

function persistStoredToken(token) {
  try {
    if (token) {
      globalThis.localStorage?.setItem?.(TOKEN_STORAGE_KEY, token);
    } else {
      globalThis.localStorage?.removeItem?.(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Almacenamiento no disponible en entornos restringidos.
  }
}

const authToken = ref(readStoredToken());
const api = createApiClient({ getToken: () => authToken.value });
api.setToken?.(authToken.value);

// Navegación y estado de usuario
const activeView = ref("home"); // "home" | "library"
const libraryTab = ref("playlists"); // "playlists" | "favorites" | "listening"
const user = ref(null);
const notice = ref("");

// Búsqueda y catálogo
const query = ref("");
const activeQuery = ref("");
const tracks = ref([]);
const loading = ref(false);
const searched = ref(false);
const hasUserSearched = ref(false);
const error = ref("");

// Recomendaciones
const recType = ref("guest");
const recTracks = ref([]);
const recArtists = ref([]);
const recLoading = ref(false);
const recSeenIds = ref([]);
const recStatus = ref("");

// Reproductor, máquina de estados, bus de eventos y cola
const currentTrack = ref(null);
const playerStateName = ref("idle");
const playerStatus = ref("Selecciona una canción para empezar.");
const playerError = ref("");
const isPlaying = ref(false);
const currentTime = ref(0);
const duration = ref(0);
const volume = ref(100);
const muted = ref(false);
const showQueue = ref(false);
const queueVersion = ref(0);
const queueShuffle = ref(false);
const queueRepeat = ref("off");

// Biblioteca del usuario
const favorites = ref([]);
const playlists = ref([]);
const selectedPlaylist = ref(null);
const newPlaylistName = ref("");
const renameValue = ref("");
const confirmDeletePlaylistId = ref(null);
const listeningHistory = ref([]);
const listeningSummary = ref(null);
const libraryError = ref("");

// Modales: Auth, Onboarding, Agregar a Playlist, Privacidad
const showAuthModal = ref(false);
const authMode = ref("login"); // "login" | "register"
const authEmail = ref("");
const authPassword = ref("");
const acceptPrivacy = ref(true);
const authBusy = ref(false);
const authError = ref("");

const showOnboardingModal = ref(false);
const allGenres = ref([]);
const onboardingGenreIds = ref([]);
const onboardingArtists = ref([]);
const onboardingArtistIds = ref([]);
const onboardingBusy = ref(false);
const onboardingError = ref("");

const playlistTargetTrack = ref(null);
const duplicatePlaylistId = ref(null);
const quickPlaylistName = ref("");
const playlistModalBusy = ref(false);
const playlistModalError = ref("");

const showPrivacyModal = ref(false);
const confirmDeleteAccount = ref(false);
const privacyBusy = ref(false);
const privacyMessage = ref("");

let progressTimer = null;
let syncTimer = null;
const LISTENING_SYNC_INTERVAL_MS = 15_000;

const quickSearches = [
  { label: "Mix diario", hint: "Explora rock clásico", query: "rock", mark: "01", tone: "lime" },
  { label: "Mix de estudio", hint: "Música para concentrarte", query: "study music", mark: "02", tone: "violet" },
  { label: "Enfoque", hint: "Para estudiar o programar", query: "instrumental", mark: "03", tone: "amber" },
  { label: "Relajación", hint: "Baja el ritmo después de clase", query: "chill", mark: "04", tone: "blue" },
  { label: "Noche", hint: "Sonidos para cerrar el día", query: "night", mark: "05", tone: "rose" },
  { label: "Descubrimiento", hint: "Algo nuevo cada día", query: "music", mark: "06", tone: "graphite" },
];

const shortcuts = [
  { label: "Rock", query: "rock", tone: "lime" },
  { label: "Salsa", query: "salsa", tone: "amber" },
  { label: "Pop", query: "pop", tone: "rose" },
  { label: "The Beatles", query: "The Beatles", tone: "blue" },
];

const greeting = computed(() => {
  const hour = new Date().getHours();
  if (hour < 12) return "Buenos días";
  if (hour < 19) return "Buenas tardes";
  return "Buenas noches";
});

const isAuthenticated = computed(() => Boolean(user.value && authToken.value));
const favoriteIds = computed(() => new Set(favorites.value.map((item) => item.track_id)));
const listeningCount = computed(
  () => listeningSummary.value?.total_events ?? listeningHistory.value.length,
);
const selectedId = computed(() => currentTrack.value?.track_id ?? "");
const elapsedLabel = computed(() => formatDuration(Math.floor(currentTime.value)));
const durationLabel = computed(() =>
  formatDuration(Math.floor(duration.value || currentTrack.value?.duration_s || 0)),
);
const progressPercent = computed(() => {
  if (!duration.value) return 0;
  return Math.min(100, Math.max(0, (currentTime.value / duration.value) * 100));
});
const resultsTitle = computed(() =>
  hasUserSearched.value && activeQuery.value
    ? `Resultados para “${activeQuery.value}”`
    : "Tendencias desde YouTube",
);
const resultsHint = computed(() => {
  if (loading.value) return "Buscando…";
  if (tracks.value.length) return `${tracks.value.length} canciones`;
  return "Busca para descubrir música";
});
const recommendationBadge = computed(() => {
  if (recType.value === "history") return "Basado en tu escucha";
  if (recType.value === "onboarding") return "Según tus gustos";
  return "Populares del catálogo";
});
const repeatLabel = computed(() => {
  if (queueRepeat.value === "one") return "Repetir 1";
  if (queueRepeat.value === "all") return "Repetir todo";
  return "Sin repetir";
});
const queueItems = computed(() => {
  void queueVersion.value;
  return queue.orderedTracks;
});

// ---------------- Patrones State + Observer + Cola ----------------
const eventBus = new PlayerEventBus();
const queue = new PlaybackQueue({ previousThresholdS: 5 });

const stateMachine = new PlayerStateMachine({
  onTransition: (snapshot) => {
    playerStateName.value = snapshot.stateName;
    playerStatus.value = snapshot.statusLabel;
    isPlaying.value = snapshot.isPlaying;
    playerError.value = snapshot.errorMessage;
    tracker.setPlaying(snapshot.isPlaying);
    eventBus.emit("state:changed", snapshot);
    if (
      snapshot.stateName === "paused" &&
      isAuthenticated.value &&
      tracker.getElapsedSeconds() >= 1
    ) {
      void tracker.sync();
    }
  },
});

const tracker = new ListeningTracker({
  api,
  isAuthenticated: () => isAuthenticated.value,
  onRecorded: (_saved, meta) => {
    if (!isAuthenticated.value) return;
    if (!meta?.checkpoint || recType.value !== "history") {
      loadRecommendations();
    }
    if (activeView.value === "library" || !meta?.checkpoint) {
      loadListeningData();
    }
  },
});

const player = new YouTubePlayer({
  onStateChange: (code) => {
    if (code === 1 && currentTrack.value && !tracker.activeTrack) {
      tracker.startTrack(currentTrack.value);
    }
    stateMachine.handleSdkState(code);

    if (code === 1 || code === 3) {
      startProgress();
      if (code === 1) {
        startListeningSync();
      }
    } else if (code === 2 || code === 0) {
      stopProgress();
      stopListeningSync();
    }

    if (code === 0 && currentTrack.value) {
      currentTime.value = 0;
      eventBus.emit("track:ended", { track: currentTrack.value });
    }
  },
  onError: (message, errorCode) => {
    stateMachine.handleSdkError(message);
    stopProgress();
    stopListeningSync();
    if (currentTrack.value) {
      eventBus.emit("track:unplayable", {
        track: currentTrack.value,
        errorCode,
        message,
      });
    }
  },
});

volume.value = Number(player.volume ?? 100);
muted.value = Boolean(player.muted);

const unplayableHandler = createUnplayableHandler({
  api,
  onNotice: (msg) => {
    notice.value = msg;
  },
  onTrackMarked: (trackId) => {
    tracks.value = tracks.value.filter((item) => item.track_id !== trackId);
    recTracks.value = recTracks.value.filter((item) => item.track_id !== trackId);
    queue.removeByTrackId(trackId);
    queueVersion.value += 1;
  },
  onAdvance: async () => {
    await playNext({ manual: false });
  },
});

eventBus.subscribe("track:ended", async () => {
  await tracker.flush();
  await playNext({ manual: false });
});

eventBus.subscribe("track:switched", async () => {
  await tracker.flush();
});

eventBus.subscribe("track:unplayable", async (payload) => {
  await tracker.flush();
  await unplayableHandler(payload);
});

// ---------------- Reproducción ----------------
async function startTrackPlayback(track) {
  if (!track) return;
  if (currentTrack.value && currentTrack.value.track_id !== track.track_id) {
    eventBus.emit("track:switched", { track: currentTrack.value });
  } else if (currentTrack.value) {
    await tracker.flush();
  }

  currentTrack.value = track;
  duration.value = Number(track.duration_s) || 0;
  currentTime.value = 0;
  notice.value = "";
  stateMachine.requestPlay(track);
  tracker.startTrack(track);

  try {
    await nextTick();
    await player.play(track.track_id);
  } catch (playbackError) {
    const message = playbackError?.message || "No fue posible iniciar la reproducción.";
    stateMachine.handleSdkError(message);
  }
}

async function playTrack(track, sourceList = tracks.value) {
  const list = Array.isArray(sourceList) && sourceList.length ? sourceList : [track];
  queue.setList(list, track.track_id);
  queueVersion.value += 1;
  await startTrackPlayback(track);
}

async function togglePlayback() {
  if (!currentTrack.value) return;
  try {
    await stateMachine.toggle(player);
  } catch (playbackError) {
    stateMachine.handleSdkError(
      playbackError?.message || "No fue posible reanudar la reproducción.",
    );
  }
}

async function playNext({ manual = true } = {}) {
  const step = queue.next({ manual });
  queueVersion.value += 1;
  if (step.action === "stop" || !step.track) {
    stopProgress();
    return;
  }
  await startTrackPlayback(step.track);
}

async function playPrevious() {
  if (!currentTrack.value) return;
  const elapsed = Number(player.getCurrentTime?.() ?? currentTime.value ?? 0);
  const step = queue.previous(elapsed);
  queueVersion.value += 1;
  if (step.action === "restart") {
    currentTime.value = 0;
    player.seekTo?.(0);
    return;
  }
  if (step.track) {
    await startTrackPlayback(step.track);
  }
}

function enqueueTrack(track) {
  queue.enqueue(track);
  queueVersion.value += 1;
  notice.value = `“${track.title}” se agregó a la cola.`;
}

function enqueueNext(track) {
  queue.addNext(track);
  queueVersion.value += 1;
  notice.value = `“${track.title}” sonará a continuación.`;
}

function removeFromQueue(index) {
  queue.removeAt(index);
  queueVersion.value += 1;
}

function toggleShuffle() {
  queueShuffle.value = queue.toggleShuffle();
  queueVersion.value += 1;
}

function cycleRepeat() {
  queueRepeat.value = queue.cycleRepeatMode();
}

function seekTo(event) {
  const seconds = Number(event.target.value);
  if (!Number.isFinite(seconds)) return;
  currentTime.value = seconds;
  player.seekTo(seconds);
}

function updateVolume(event) {
  const next = Number(event.target.value);
  if (!Number.isFinite(next)) return;
  volume.value = player.setVolume?.(next) ?? next;
  muted.value = Boolean(player.muted);
}

function toggleMute() {
  muted.value = Boolean(player.setMuted?.(!muted.value));
}

function syncProgress() {
  const nextTime = Number(player.getCurrentTime?.() ?? 0);
  const nextDuration = Number(player.getDuration?.() ?? 0);
  if (Number.isFinite(nextTime)) {
    currentTime.value = Math.max(0, nextTime);
  }
  if (Number.isFinite(nextDuration) && nextDuration > 0) {
    duration.value = nextDuration;
  }
}

function startProgress() {
  if (progressTimer || typeof window === "undefined") return;
  // RNF-014: máximo 1 consulta por segundo al progreso del reproductor.
  progressTimer = window.setInterval(syncProgress, 1000);
}

function stopProgress() {
  if (!progressTimer) return;
  window.clearInterval(progressTimer);
  progressTimer = null;
}

function startListeningSync() {
  if (syncTimer || typeof window === "undefined") return;
  syncTimer = window.setInterval(() => {
    if (isPlaying.value && isAuthenticated.value) {
      void tracker.sync();
    }
  }, LISTENING_SYNC_INTERVAL_MS);
}

function stopListeningSync() {
  if (!syncTimer) return;
  window.clearInterval(syncTimer);
  syncTimer = null;
}

function handlePageHideSync() {
  if (isAuthenticated.value && tracker.activeTrack) {
    void tracker.sync({ keepalive: true });
  }
}

function handleVisibilitySync() {
  if (typeof document !== "undefined" && document.visibilityState === "hidden") {
    handlePageHideSync();
  }
}

// ---------------- Catálogo y Recomendaciones ----------------
async function runSearch(rawQuery = query.value, { userInitiated = true } = {}) {
  const cleaned = rawQuery.trim();
  if (cleaned.length < 2) {
    error.value = "Escribe al menos 2 caracteres para buscar.";
    tracks.value = [];
    searched.value = false;
    return;
  }

  if (userInitiated) {
    query.value = cleaned;
    hasUserSearched.value = true;
    activeView.value = "home";
  }
  activeQuery.value = cleaned;
  loading.value = true;
  error.value = "";
  playerError.value = "";

  try {
    const result = await api.searchTracks(cleaned, { limit: 12 });
    tracks.value = result.items ?? [];
    searched.value = true;
  } catch (requestError) {
    tracks.value = [];
    searched.value = false;
    error.value = requestError?.message || "No fue posible buscar canciones.";
  } finally {
    loading.value = false;
  }
}

function search() {
  return runSearch(query.value, { userInitiated: true });
}

function quickSearch(term) {
  query.value = term;
  return runSearch(term, { userInitiated: true });
}

function clearSearch() {
  query.value = "";
  activeQuery.value = "";
  tracks.value = [];
  searched.value = false;
  hasUserSearched.value = false;
  error.value = "";
}

async function loadRecommendations() {
  if (typeof api.getRecommendations !== "function") return;
  recLoading.value = true;
  recStatus.value = "";
  try {
    const data = await api.getRecommendations({ limit: 8 });
    recType.value = data?.type || "guest";
    recTracks.value = data?.tracks ?? [];
    recArtists.value = data?.artists ?? [];
    recSeenIds.value = recTracks.value.map((item) => item.track_id);
  } catch {
    // Mantiene las tendencias visibles si falla recomendaciones.
  } finally {
    recLoading.value = false;
  }
}

async function refreshRecommendations() {
  if (typeof api.getRecommendations !== "function" || recLoading.value) return;
  recLoading.value = true;
  recStatus.value = "";
  const previousIds = recTracks.value.map((item) => item.track_id);
  const excludeIds = [...new Set([...recSeenIds.value, ...previousIds])];
  try {
    const data = await api.getRecommendations({
      limit: 8,
      excludeTrackIds: excludeIds,
    });
    const nextTracks = data?.tracks ?? [];
    const nextIds = nextTracks.map((item) => item.track_id);
    recType.value = data?.type || recType.value;
    recTracks.value = nextTracks;
    recArtists.value = data?.artists ?? [];

    const excludeSet = new Set(excludeIds);
    const wrappedAround = nextIds.some((id) => excludeSet.has(id));
    recSeenIds.value = wrappedAround ? nextIds : [...excludeIds, ...nextIds];

    const sameBatch =
      previousIds.length === nextIds.length &&
      previousIds.every((id, index) => id === nextIds[index]);
    recStatus.value = sameBatch
      ? "Mostrando todas las sugerencias disponibles."
      : "Lista actualizada.";
  } catch {
    recStatus.value = "No se pudo actualizar.";
  } finally {
    recLoading.value = false;
  }
}

// ---------------- Autenticación y Onboarding ----------------
function openAuthModal(mode = "login") {
  authMode.value = mode;
  authError.value = "";
  showAuthModal.value = true;
}

function clearSessionState() {
  authToken.value = "";
  persistStoredToken("");
  api.setToken?.(null);
  user.value = null;
  favorites.value = [];
  playlists.value = [];
  selectedPlaylist.value = null;
  listeningHistory.value = [];
  listeningSummary.value = null;
}

async function hydrateAuthenticatedSession({ openOnboardingIfPending = false } = {}) {
  if (!authToken.value || typeof api.getMe !== "function") return;
  try {
    user.value = await api.getMe();
    await Promise.all([
      loadFavorites(),
      loadPlaylists(),
      loadListeningData(),
      loadRecommendations(),
    ]);
    if (openOnboardingIfPending && typeof api.getOnboarding === "function") {
      const onboarding = await api.getOnboarding();
      if (!onboarding?.completed) {
        await openOnboarding();
      }
    }
  } catch {
    clearSessionState();
  }
}

async function submitAuth() {
  authError.value = "";
  const cleanedEmail = authEmail.value.trim();
  if (!cleanedEmail || !authPassword.value) {
    authError.value = "Ingresa tu correo y contraseña.";
    return;
  }
  authBusy.value = true;
  try {
    let isNewUser = false;
    if (authMode.value === "register") {
      if (!acceptPrivacy.value) {
        authError.value = "Debes aceptar la política de privacidad.";
        return;
      }
      await api.register({
        email: cleanedEmail,
        password: authPassword.value,
        accept_privacy: true,
      });
      isNewUser = true;
    }
    const tokenData = await api.login({ email: cleanedEmail, password: authPassword.value });
    authToken.value = tokenData.access_token;
    persistStoredToken(authToken.value);
    api.setToken?.(authToken.value);
    showAuthModal.value = false;
    authPassword.value = "";
    await hydrateAuthenticatedSession({ openOnboardingIfPending: isNewUser });
  } catch (err) {
    authError.value = err?.message || "No fue posible autenticar.";
  } finally {
    authBusy.value = false;
  }
}

async function logout() {
  await tracker.flush();
  try {
    await api.logout?.();
  } catch {
    // JWT sin estado: el cliente siempre descarta el token.
  }
  clearSessionState();
  activeView.value = "home";
  await loadRecommendations();
}

async function openOnboarding() {
  if (!isAuthenticated.value || typeof api.listGenres !== "function") return;
  onboardingError.value = "";
  showOnboardingModal.value = true;
  try {
    const [genres, current] = await Promise.all([
      api.listGenres(),
      api.getOnboarding?.() ?? Promise.resolve(null),
    ]);
    allGenres.value = (genres ?? []).filter((g) => g.code !== "sin_clasificar");
    onboardingGenreIds.value = (current?.genres ?? []).map((g) => g.id);
    onboardingArtistIds.value = (current?.artists ?? []).map((a) => a.id);
    await refreshOnboardingArtists();
  } catch (err) {
    onboardingError.value = err?.message || "No se pudieron cargar los géneros.";
  }
}

async function refreshOnboardingArtists() {
  if (!onboardingGenreIds.value.length || typeof api.listArtists !== "function") {
    onboardingArtists.value = [];
    return;
  }
  try {
    const res = await api.listArtists({ genreIds: onboardingGenreIds.value, limit: 24 });
    onboardingArtists.value = res?.items ?? [];
  } catch {
    onboardingArtists.value = [];
  }
}

async function toggleOnboardingGenre(genreId) {
  const idx = onboardingGenreIds.value.indexOf(genreId);
  if (idx >= 0) {
    onboardingGenreIds.value.splice(idx, 1);
  } else if (onboardingGenreIds.value.length < 5) {
    onboardingGenreIds.value.push(genreId);
  }
  await refreshOnboardingArtists();
}

function toggleOnboardingArtist(artistId) {
  const idx = onboardingArtistIds.value.indexOf(artistId);
  if (idx >= 0) {
    onboardingArtistIds.value.splice(idx, 1);
  } else {
    onboardingArtistIds.value.push(artistId);
  }
}

async function saveOnboardingPreferences() {
  onboardingError.value = "";
  if (onboardingGenreIds.value.length < 3 || onboardingGenreIds.value.length > 5) {
    onboardingError.value = "Selecciona entre 3 y 5 géneros.";
    return;
  }
  onboardingBusy.value = true;
  try {
    await api.saveOnboarding({
      genre_ids: onboardingGenreIds.value,
      artist_ids: onboardingArtistIds.value,
    });
    showOnboardingModal.value = false;
    notice.value = "Preferencias musicales guardadas.";
    await loadRecommendations();
  } catch (err) {
    onboardingError.value = err?.message || "No se pudieron guardar tus gustos.";
  } finally {
    onboardingBusy.value = false;
  }
}

// ---------------- Biblioteca: Favoritos, Playlists y Escucha ----------------
async function loadFavorites() {
  if (!isAuthenticated.value || typeof api.listFavorites !== "function") return;
  try {
    const data = await api.listFavorites();
    favorites.value = data?.items ?? [];
  } catch {
    favorites.value = [];
  }
}

async function toggleFavorite(track) {
  if (!isAuthenticated.value) {
    notice.value = "Inicia sesión para guardar canciones en favoritos.";
    openAuthModal("login");
    return;
  }
  const currentlyFav = favoriteIds.value.has(track.track_id);
  try {
    if (currentlyFav) {
      await api.removeFavorite(track.track_id);
      favorites.value = favorites.value.filter((item) => item.track_id !== track.track_id);
    } else {
      await api.addFavorite(track.track_id);
      await loadFavorites();
    }
  } catch (err) {
    notice.value = err?.message || "No se pudo actualizar favoritos.";
  }
}

async function loadPlaylists() {
  if (!isAuthenticated.value || typeof api.listPlaylists !== "function") return;
  try {
    const data = await api.listPlaylists();
    playlists.value = data?.items ?? [];
  } catch {
    playlists.value = [];
  }
}

async function openPlaylistDetail(playlistId) {
  libraryError.value = "";
  confirmDeletePlaylistId.value = null;
  try {
    selectedPlaylist.value = await api.getPlaylist(playlistId);
    renameValue.value = selectedPlaylist.value.name;
  } catch (err) {
    libraryError.value = err?.message || "No se pudo abrir la playlist.";
  }
}

async function createPlaylist() {
  libraryError.value = "";
  if (!newPlaylistName.value.trim()) {
    libraryError.value = "Escribe un nombre para la playlist.";
    return;
  }
  try {
    const created = await api.createPlaylist(newPlaylistName.value.trim());
    newPlaylistName.value = "";
    await loadPlaylists();
    selectedPlaylist.value = created;
    renameValue.value = created.name;
  } catch (err) {
    libraryError.value = err?.message || "No se pudo crear la playlist.";
  }
}

async function renameActivePlaylist() {
  if (!selectedPlaylist.value) return;
  libraryError.value = "";
  try {
    const updated = await api.renamePlaylist(selectedPlaylist.value.id, renameValue.value.trim());
    selectedPlaylist.value = updated;
    await loadPlaylists();
  } catch (err) {
    libraryError.value = err?.message || "No se pudo renombrar la playlist.";
  }
}

async function deleteActivePlaylist() {
  if (!selectedPlaylist.value) return;
  if (confirmDeletePlaylistId.value !== selectedPlaylist.value.id) {
    confirmDeletePlaylistId.value = selectedPlaylist.value.id;
    return;
  }
  try {
    await api.deletePlaylist(selectedPlaylist.value.id, true);
    selectedPlaylist.value = null;
    confirmDeletePlaylistId.value = null;
    await loadPlaylists();
  } catch (err) {
    libraryError.value = err?.message || "No se pudo eliminar la playlist.";
  }
}

async function removePlaylistTrack(playlistTrackId) {
  if (!selectedPlaylist.value) return;
  try {
    await api.removeTrackFromPlaylist(selectedPlaylist.value.id, playlistTrackId);
    await openPlaylistDetail(selectedPlaylist.value.id);
    await loadPlaylists();
  } catch (err) {
    libraryError.value = err?.message || "No se pudo quitar la canción.";
  }
}

async function movePlaylistTrack(index, delta) {
  if (!selectedPlaylist.value) return;
  const items = [...selectedPlaylist.value.tracks];
  const target = index + delta;
  if (target < 0 || target >= items.length) return;
  const [moved] = items.splice(index, 1);
  items.splice(target, 0, moved);
  try {
    selectedPlaylist.value = await api.reorderPlaylistTracks(
      selectedPlaylist.value.id,
      items.map((item) => item.playlist_track_id),
    );
  } catch (err) {
    libraryError.value = err?.message || "No se pudo reordenar la playlist.";
  }
}

function openAddToPlaylistModal(track) {
  if (!isAuthenticated.value) {
    notice.value = "Inicia sesión para guardar canciones en tus playlists.";
    openAuthModal("login");
    return;
  }
  playlistTargetTrack.value = track;
  duplicatePlaylistId.value = null;
  quickPlaylistName.value = "";
  playlistModalError.value = "";
}

async function createPlaylistAndAddTrack() {
  if (!playlistTargetTrack.value) return;
  playlistModalError.value = "";
  const cleanedName = quickPlaylistName.value.trim();
  if (!cleanedName) {
    playlistModalError.value = "Escribe un nombre para la playlist.";
    return;
  }
  playlistModalBusy.value = true;
  try {
    const created = await api.createPlaylist(cleanedName);
    quickPlaylistName.value = "";
    await addTargetTrackToPlaylist(created.id, false);
  } catch (err) {
    playlistModalError.value = err?.message || "No se pudo crear la playlist.";
  } finally {
    playlistModalBusy.value = false;
  }
}

async function addTargetTrackToPlaylist(playlistId, confirmDuplicate = false) {
  if (!playlistTargetTrack.value) return;
  playlistModalError.value = "";
  playlistModalBusy.value = true;
  try {
    const updated = await api.addTrackToPlaylist(
      playlistId,
      playlistTargetTrack.value.track_id,
      confirmDuplicate,
    );
    if (selectedPlaylist.value?.id === playlistId) {
      selectedPlaylist.value = updated;
    }
    await loadPlaylists();
    notice.value = `Agregada a “${updated.name}”.`;
    playlistTargetTrack.value = null;
    duplicatePlaylistId.value = null;
  } catch (err) {
    if (err?.code === "DUPLICATE_TRACK") {
      duplicatePlaylistId.value = playlistId;
      playlistModalError.value =
        "Esa canción ya está en la playlist. Pulsa confirmar si deseas duplicarla.";
    } else {
      playlistModalError.value = err?.message || "No se pudo agregar la canción.";
    }
  } finally {
    playlistModalBusy.value = false;
  }
}

async function loadListeningData() {
  if (!isAuthenticated.value || typeof api.getListeningHistory !== "function") return;
  try {
    const [hist, summary] = await Promise.all([
      api.getListeningHistory({ limit: 15 }),
      api.getListeningSummary(),
    ]);
    listeningHistory.value = hist?.items ?? [];
    listeningSummary.value = summary ?? null;
  } catch {
    // Silencioso si no hay datos aún.
  }
}

async function openListeningTab() {
  libraryTab.value = "listening";
  if (isAuthenticated.value) {
    await tracker.sync();
    await loadListeningData();
  }
}

async function openLibrary() {
  activeView.value = "library";
  if (isAuthenticated.value) {
    await tracker.sync();
    await Promise.all([loadPlaylists(), loadFavorites(), loadListeningData()]);
  }
}

// ---------------- Privacidad (Exportar / Eliminar cuenta) ----------------
async function exportAccountData() {
  privacyBusy.value = true;
  privacyMessage.value = "";
  try {
    const payload = await api.exportData();
    const text = JSON.stringify(payload, null, 2);
    if (typeof Blob !== "undefined" && typeof URL?.createObjectURL === "function") {
      const blob = new Blob([text], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "open-music-utp-datos.json";
      anchor.click();
      URL.revokeObjectURL(url);
    }
    privacyMessage.value = "Exportación generada en formato JSON.";
  } catch (err) {
    privacyMessage.value = err?.message || "No se pudieron exportar tus datos.";
  } finally {
    privacyBusy.value = false;
  }
}

async function deleteAccount() {
  if (!confirmDeleteAccount.value) {
    confirmDeleteAccount.value = true;
    return;
  }
  privacyBusy.value = true;
  try {
    await api.deleteAccount();
    showPrivacyModal.value = false;
    confirmDeleteAccount.value = false;
    clearSessionState();
    activeView.value = "home";
    notice.value = "Tu cuenta y datos asociados fueron eliminados.";
    await loadRecommendations();
  } catch (err) {
    privacyMessage.value = err?.message || "No se pudo eliminar la cuenta.";
  } finally {
    privacyBusy.value = false;
  }
}

function youtubeUrl(trackId) {
  return `https://www.youtube.com/watch?v=${encodeURIComponent(trackId)}`;
}

function focusSearch() {
  activeView.value = "home";
  document.getElementById("track-query")?.focus();
}

function scrollToTop() {
  activeView.value = "home";
  window.scrollTo?.({ top: 0, behavior: "smooth" });
}

onMounted(async () => {
  if (typeof window !== "undefined") {
    window.addEventListener("pagehide", handlePageHideSync);
  }
  if (typeof document !== "undefined") {
    document.addEventListener("visibilitychange", handleVisibilitySync);
  }
  await runSearch(DEFAULT_QUERY, { userInitiated: false });
  if (authToken.value) {
    await hydrateAuthenticatedSession({ openOnboardingIfPending: false });
  } else {
    await loadRecommendations();
  }
});

onBeforeUnmount(() => {
  if (typeof window !== "undefined") {
    window.removeEventListener("pagehide", handlePageHideSync);
  }
  if (typeof document !== "undefined") {
    document.removeEventListener("visibilitychange", handleVisibilitySync);
  }
  void tracker.flush({ keepalive: true });
  stopProgress();
  stopListeningSync();
  eventBus.clear();
  player.destroy();
});
</script>

<template>
  <div class="app-shell">
    <aside class="sidebar" aria-label="Navegación principal">
      <div class="sidebar__panel sidebar__brand-panel">
        <button class="brand" type="button" @click="scrollToTop">
          <span class="brand__mark" aria-hidden="true">&lt;/&gt;</span>
          <span class="brand__text">Open Music <strong>UTP</strong></span>
        </button>
      </div>

      <div class="sidebar__panel sidebar__nav-panel">
        <nav class="nav" aria-label="Secciones">
          <button
            class="nav__item"
            :class="{ 'nav__item--active': activeView === 'home' }"
            type="button"
            @click="scrollToTop"
          >
            <span class="nav__icon" aria-hidden="true">⌂</span>
            Inicio
          </button>
          <button class="nav__item" type="button" @click="focusSearch">
            <span class="nav__icon" aria-hidden="true">⌕</span>
            Buscar
          </button>
          <button
            class="nav__item"
            :class="{ 'nav__item--active': activeView === 'library' }"
            type="button"
            @click="openLibrary"
          >
            <span class="nav__icon" aria-hidden="true">▤</span>
            Tu biblioteca
            <span v-if="!isAuthenticated" class="nav__soon">Cuenta</span>
          </button>
        </nav>
      </div>

      <div class="sidebar__panel sidebar__shortcuts">
        <p class="sidebar__label">Búsquedas rápidas</p>
        <button
          v-for="item in shortcuts"
          :key="item.query"
          class="shortcut"
          type="button"
          @click="quickSearch(item.query)"
        >
          <span class="shortcut__cover" :class="`shortcut__cover--${item.tone}`" aria-hidden="true"></span>
          <span class="shortcut__copy">
            <span class="shortcut__title">{{ item.label }}</span>
            <span class="shortcut__hint">Búsqueda</span>
          </span>
        </button>
        <p v-if="!isAuthenticated" class="sidebar__note">
          Modo invitado: busca y usa la cola. Inicia sesión para guardar playlists, favoritos e historial.
        </p>
        <p v-else class="sidebar__note">Sesión activa: {{ user.email }}</p>
      </div>

      <div class="sidebar__footer">
        <span class="chip">MIT</span>
        <span class="chip">UTP</span>
        <span class="chip">self-hosted</span>
      </div>
    </aside>

    <div class="main">
      <header class="topbar">
        <form class="search-form" role="search" @submit.prevent="search">
          <button
            class="search-form__icon"
            type="button"
            :disabled="loading"
            aria-label="Buscar canciones"
            title="Buscar"
            @click="search"
          >
            <span aria-hidden="true">⌕</span>
          </button>
          <label class="sr-only" for="track-query">Buscar canciones</label>
          <input
            id="track-query"
            v-model="query"
            type="search"
            name="q"
            placeholder="¿Qué quieres escuchar?"
            autocomplete="off"
            :disabled="loading"
          />
          <kbd class="search-form__kbd" aria-hidden="true">↵</kbd>
        </form>

        <div class="topbar__actions">
          <template v-if="!isAuthenticated">
            <button
              class="topbar__button topbar__button--ghost"
              type="button"
              @click="openAuthModal('login')"
            >
              Iniciar sesión
            </button>
            <button
              class="topbar__button topbar__button--accent"
              type="button"
              @click="openAuthModal('register')"
            >
              Crear cuenta
            </button>
          </template>
          <template v-else>
            <button
              class="topbar__button topbar__button--ghost"
              type="button"
              @click="openOnboarding"
            >
              Gustos
            </button>
            <button
              class="topbar__button topbar__button--ghost"
              type="button"
              @click="showPrivacyModal = true; confirmDeleteAccount = false; privacyMessage = ''"
            >
              Privacidad
            </button>
            <button
              class="topbar__button topbar__button--accent"
              type="button"
              @click="logout"
            >
              Salir
            </button>
          </template>
          <span class="avatar" :title="user?.email || 'Modo invitado'">
            {{ user?.email ? user.email.slice(0, 2).toUpperCase() : "UTP" }}
          </span>
        </div>
      </header>

      <div class="main__content">
        <p v-if="notice" class="notice-banner" role="status">
          <span>{{ notice }}</span>
          <button class="notice-banner__close" type="button" @click="notice = ''">✕</button>
        </p>

        <p v-if="error" class="alert" role="alert">{{ error }}</p>

        <section v-if="currentTrack" class="now-playing" aria-label="Canción actual">
          <div class="now-playing__video">
            <div id="youtube-player"></div>
            <div class="now-playing__video-badge">Video de YouTube</div>
          </div>
          <div class="player__details now-playing__details">
            <p class="eyebrow">Ahora suena · {{ playerStateName }}</p>
            <h2>{{ currentTrack.title }}</h2>
            <p class="now-playing__meta">
              {{ currentTrack.artist.name }} <span aria-hidden="true">·</span> {{ currentTrack.genre.name }}
            </p>
            <p class="now-playing__status" role="status">{{ playerStatus }}</p>
            <p v-if="playerError" class="player__error" role="alert">{{ playerError }}</p>
            <div class="now-playing__links">
              <a
                class="now-playing__link"
                :href="youtubeUrl(currentTrack.track_id)"
                target="_blank"
                rel="noreferrer"
              >
                Abrir en YouTube ↗
              </a>
              <button
                class="now-playing__link"
                type="button"
                @click="toggleFavorite(currentTrack)"
              >
                {{ favoriteIds.has(currentTrack.track_id) ? "♥ En favoritos" : "♡ Guardar favorito" }}
              </button>
              <button
                class="now-playing__link now-playing__link--accent"
                type="button"
                @click="openAddToPlaylistModal(currentTrack)"
              >
                + Guardar en playlist
              </button>
            </div>
          </div>
        </section>

        <!-- ==================== VISTA INICIO ==================== -->
        <template v-if="activeView === 'home'">
          <section class="hero" aria-labelledby="greeting-title">
            <p class="hero__eyebrow">Tu música, tu ritmo</p>
            <h1 id="greeting-title">{{ greeting }}</h1>
            <p class="hero__subtitle">
              Busca canciones reales de YouTube y escúchalas sin salir de la página.
            </p>

            <div class="quick-grid">
              <button
                v-for="item in quickSearches"
                :key="item.label"
                class="quick-card"
                :class="`quick-card--${item.tone}`"
                type="button"
                @click="quickSearch(item.query)"
              >
                <span class="quick-card__mark" aria-hidden="true">{{ item.mark }}</span>
                <span class="quick-card__copy">
                  <span class="quick-card__label">{{ item.label }}</span>
                  <span class="quick-card__hint">{{ item.hint }}</span>
                </span>
                <span class="quick-card__arrow" aria-hidden="true">↗</span>
              </button>
            </div>
          </section>

          <section v-if="recTracks.length || recArtists.length" class="section" aria-labelledby="for-you-title">
            <div class="section__header">
              <h2 id="for-you-title" class="section__title">Recomendaciones para ti</h2>
              <div class="section__actions">
                <span class="section__hint">{{ recommendationBadge }}</span>
                <span v-if="recStatus" class="section__status" role="status">{{ recStatus }}</span>
                <button
                  class="section__clear"
                  type="button"
                  :disabled="recLoading"
                  @click="refreshRecommendations"
                >
                  {{ recLoading ? "Actualizando…" : "Actualizar" }}
                </button>
              </div>
            </div>

            <div v-if="recArtists.length" class="artist-chips">
              <button
                v-for="artist in recArtists"
                :key="artist.id"
                class="artist-chip"
                type="button"
                @click="quickSearch(artist.name)"
              >
                ★ {{ artist.name }}
              </button>
            </div>

            <div v-if="recTracks.length" class="track-grid">
              <TrackCard
                v-for="track in recTracks"
                :key="`rec-${track.track_id}`"
                :track="track"
                :active="track.track_id === selectedId"
                :can-save="isAuthenticated"
                :is-favorite="favoriteIds.has(track.track_id)"
                @play="(t) => playTrack(t, recTracks)"
                @enqueue="enqueueTrack"
                @enqueue-next="enqueueNext"
                @toggle-favorite="toggleFavorite"
                @add-to-playlist="openAddToPlaylistModal"
              />
            </div>
          </section>

          <section class="section results" aria-labelledby="results-title">
            <div class="section__header">
              <h2 id="results-title" class="section__title">{{ resultsTitle }}</h2>
              <div class="section__actions">
                <span class="section__hint">{{ resultsHint }}</span>
                <button v-if="hasUserSearched" class="section__clear" type="button" @click="clearSearch">
                  Limpiar
                </button>
              </div>
            </div>

            <div v-if="loading" class="state state--loading" role="status">
              <span class="state__spinner" aria-hidden="true"></span>
              Buscando canciones…
            </div>

            <div v-else-if="searched && !tracks.length && !error" class="state">
              No encontramos canciones embebibles para esa búsqueda.
            </div>

            <div v-else-if="tracks.length" class="track-grid">
              <TrackCard
                v-for="track in tracks"
                :key="track.track_id"
                :track="track"
                :active="track.track_id === selectedId"
                :can-save="isAuthenticated"
                :is-favorite="favoriteIds.has(track.track_id)"
                @play="(t) => playTrack(t, tracks)"
                @enqueue="enqueueTrack"
                @enqueue-next="enqueueNext"
                @toggle-favorite="toggleFavorite"
                @add-to-playlist="openAddToPlaylistModal"
              />
            </div>

            <div v-else class="state state--empty">
              <span class="state__icon" aria-hidden="true">♪</span>
              <p class="state__title">Descubre tu próxima canción</p>
              <p>Prueba con rock, salsa o The Beatles.</p>
              <div class="state__chips">
                <button type="button" @click="quickSearch('rock')">rock</button>
                <button type="button" @click="quickSearch('salsa')">salsa</button>
                <button type="button" @click="quickSearch('The Beatles')">The Beatles</button>
              </div>
            </div>
          </section>

          <section class="promo">
            <p class="promo__code">
              <span>$ git clone open-music-utp</span>
              <span>$ docker compose up</span>
            </p>
            <div class="promo__copy">
              <h2>Código abierto. Música de todos.</h2>
              <p>
                Open Music UTP es software libre bajo licencia MIT. Revisa el código,
                repórtalo, mejóralo o hospédalo tú mismo.
              </p>
            </div>
            <a class="promo__button" :href="GITHUB_URL" target="_blank" rel="noreferrer">
              Ver repositorio
            </a>
          </section>
        </template>

        <!-- ==================== VISTA BIBLIOTECA ==================== -->
        <section v-else class="section library-view" aria-label="Tu biblioteca">
          <div class="section__header">
            <h2 class="section__title">Tu biblioteca</h2>
            <button class="section__clear" type="button" @click="activeView = 'home'">
              Volver al inicio
            </button>
          </div>

          <div v-if="!isAuthenticated" class="state state--empty">
            <p class="state__title">Inicia sesión para gestionar tu biblioteca</p>
            <p>Las playlists, favoritos y el historial se guardan únicamente en cuentas registradas.</p>
            <div class="state__chips">
              <button type="button" @click="openAuthModal('login')">Iniciar sesión</button>
              <button type="button" @click="openAuthModal('register')">Crear cuenta</button>
            </div>
          </div>

          <template v-else>
            <div class="library-tabs">
              <button
                class="library-tab"
                :class="{ 'library-tab--active': libraryTab === 'playlists' }"
                type="button"
                @click="libraryTab = 'playlists'"
              >
                Playlists ({{ playlists.length }})
              </button>
              <button
                class="library-tab"
                :class="{ 'library-tab--active': libraryTab === 'favorites' }"
                type="button"
                @click="libraryTab = 'favorites'"
              >
                Favoritos ({{ favorites.length }})
              </button>
              <button
                class="library-tab"
                :class="{ 'library-tab--active': libraryTab === 'listening' }"
                type="button"
                @click="openListeningTab"
              >
                Mi escucha ({{ listeningCount }})
              </button>
            </div>

            <p v-if="libraryError" class="alert" role="alert">{{ libraryError }}</p>

            <!-- Tab Playlists -->
            <div v-if="libraryTab === 'playlists'" class="library-panel">
              <form class="inline-form" @submit.prevent="createPlaylist">
                <input
                  v-model="newPlaylistName"
                  type="text"
                  maxlength="80"
                  placeholder="Nombre de la nueva playlist"
                />
                <button class="topbar__button topbar__button--accent" type="submit">
                  Crear playlist
                </button>
              </form>

              <div class="library-split">
                <div class="playlist-list">
                  <button
                    v-for="pl in playlists"
                    :key="pl.id"
                    class="playlist-item"
                    :class="{ 'playlist-item--active': selectedPlaylist?.id === pl.id }"
                    type="button"
                    @click="openPlaylistDetail(pl.id)"
                  >
                    <strong>{{ pl.name }}</strong>
                    <span>{{ pl.track_count }} pistas</span>
                  </button>
                  <p v-if="!playlists.length" class="muted-text">Aún no tienes playlists.</p>
                </div>

                <div v-if="selectedPlaylist" class="playlist-detail">
                  <div class="playlist-detail__head">
                    <form class="inline-form" @submit.prevent="renameActivePlaylist">
                      <input v-model="renameValue" type="text" maxlength="80" />
                      <button class="section__clear" type="submit">Renombrar</button>
                    </form>
                    <div class="playlist-detail__actions">
                      <button
                        v-if="selectedPlaylist.tracks.length"
                        class="topbar__button topbar__button--accent"
                        type="button"
                        @click="playTrack(selectedPlaylist.tracks[0], selectedPlaylist.tracks)"
                      >
                        ▶ Reproducir lista
                      </button>
                      <button
                        class="btn-danger"
                        type="button"
                        @click="deleteActivePlaylist"
                      >
                        {{
                          confirmDeletePlaylistId === selectedPlaylist.id
                            ? "Confirmar eliminación"
                            : "Eliminar"
                        }}
                      </button>
                    </div>
                  </div>

                  <ul v-if="selectedPlaylist.tracks.length" class="track-rows">
                    <li
                      v-for="(item, index) in selectedPlaylist.tracks"
                      :key="item.playlist_track_id"
                      class="track-row"
                    >
                      <button
                        class="track-row__play"
                        type="button"
                        @click="playTrack(item, selectedPlaylist.tracks)"
                      >
                        <span>{{ item.position }}.</span>
                        <strong>{{ item.title }}</strong>
                        <small>{{ item.artist.name }} · {{ item.genre.name }}</small>
                      </button>
                      <div class="track-row__controls">
                        <button
                          type="button"
                          :disabled="index === 0"
                          aria-label="Subir"
                          @click="movePlaylistTrack(index, -1)"
                        >
                          ↑
                        </button>
                        <button
                          type="button"
                          :disabled="index === selectedPlaylist.tracks.length - 1"
                          aria-label="Bajar"
                          @click="movePlaylistTrack(index, 1)"
                        >
                          ↓
                        </button>
                        <button
                          type="button"
                          aria-label="Quitar de la playlist"
                          @click="removePlaylistTrack(item.playlist_track_id)"
                        >
                          ✕
                        </button>
                      </div>
                    </li>
                  </ul>
                  <p v-else class="muted-text">
                    Esta playlist no tiene canciones todavía. Agrégalas con el botón «+ Playlist» en cualquier canción o desde «Ahora suena».
                  </p>
                </div>
              </div>
            </div>

            <!-- Tab Favoritos -->
            <div v-else-if="libraryTab === 'favorites'" class="library-panel">
              <div v-if="favorites.length" class="track-grid">
                <TrackCard
                  v-for="track in favorites"
                  :key="`fav-${track.track_id}`"
                  :track="track"
                  :active="track.track_id === selectedId"
                  :can-save="true"
                  :is-favorite="true"
                  @play="(t) => playTrack(t, favorites)"
                  @enqueue="enqueueTrack"
                  @enqueue-next="enqueueNext"
                  @toggle-favorite="toggleFavorite"
                  @add-to-playlist="openAddToPlaylistModal"
                />
              </div>
              <p v-else class="muted-text">Aún no has guardado canciones favoritas.</p>
            </div>

            <!-- Tab Escucha -->
            <div v-else class="library-panel">
              <div v-if="listeningSummary" class="summary-grid">
                <div class="summary-card">
                  <h3>Top 5 Géneros (RN-006)</h3>
                  <ul v-if="listeningSummary.top_genres.length" class="summary-list">
                    <li v-for="item in listeningSummary.top_genres" :key="item.genre.id">
                      <span>{{ item.genre.name }}</span>
                      <strong>{{ item.percentage }} % ({{ item.seconds_listened }} s)</strong>
                    </li>
                  </ul>
                  <p v-else class="muted-text">Sin escuchas válidas (≥ 30 s) aún.</p>
                </div>
                <div class="summary-card">
                  <h3>Top 5 Artistas (RN-006)</h3>
                  <ul v-if="listeningSummary.top_artists.length" class="summary-list">
                    <li v-for="item in listeningSummary.top_artists" :key="item.artist.id">
                      <span>{{ item.artist.name }}</span>
                      <strong>{{ item.percentage }} % ({{ item.seconds_listened }} s)</strong>
                    </li>
                  </ul>
                  <p v-else class="muted-text">Sin artistas registrados aún.</p>
                </div>
              </div>

              <h3>Historial reciente</h3>
              <ul v-if="listeningHistory.length" class="track-rows">
                <li v-for="ev in listeningHistory" :key="ev.id" class="track-row">
                  <button
                    class="track-row__play"
                    type="button"
                    @click="playTrack(ev.track, [ev.track])"
                  >
                    <strong>{{ ev.track.title }}</strong>
                    <small>
                      {{ ev.track.artist.name }} · {{ ev.seconds_listened }}/{{ ev.duration_s }} s
                      · {{ ev.skipped ? "Omitida (<30s)" : "Completa" }}
                    </small>
                  </button>
                  <div class="track-row__controls">
                    <button
                      type="button"
                      title="Agregar a la cola"
                      aria-label="Agregar a la cola"
                      @click="enqueueTrack(ev.track)"
                    >
                      + Cola
                    </button>
                    <button
                      type="button"
                      :title="
                        favoriteIds.has(ev.track.track_id)
                          ? 'Quitar de favoritos'
                          : 'Agregar a favoritos'
                      "
                      :aria-label="
                        favoriteIds.has(ev.track.track_id)
                          ? 'Quitar de favoritos'
                          : 'Agregar a favoritos'
                      "
                      @click="toggleFavorite(ev.track)"
                    >
                      {{ favoriteIds.has(ev.track.track_id) ? "♥" : "♡" }}
                    </button>
                    <button
                      type="button"
                      title="Guardar en playlist"
                      aria-label="Guardar en playlist"
                      @click="openAddToPlaylistModal(ev.track)"
                    >
                      + Playlist
                    </button>
                  </div>
                </li>
              </ul>
              <p v-else class="muted-text">Aún no hay eventos de escucha registrados.</p>
            </div>
          </template>
        </section>
      </div>
    </div>

    <!-- ==================== PANEL COLA ==================== -->
    <aside v-if="showQueue" class="queue-drawer" aria-label="Cola de reproducción">
      <div class="queue-drawer__head">
        <h3>Cola ({{ queueItems.length }})</h3>
        <button class="section__clear" type="button" @click="showQueue = false">Cerrar</button>
      </div>
      <ul v-if="queueItems.length" class="queue-drawer__list">
        <li
          v-for="(item, idx) in queueItems"
          :key="`q-${idx}-${item.track_id}`"
          class="queue-drawer__item"
          :class="{ 'queue-drawer__item--active': item.track_id === selectedId }"
        >
          <button type="button" @click="playTrack(item, queueItems)">
            <strong>{{ item.title }}</strong>
            <small>{{ item.artist.name }}</small>
          </button>
          <button
            class="queue-drawer__remove"
            type="button"
            aria-label="Quitar de la cola"
            @click="removeFromQueue(idx)"
          >
            ✕
          </button>
        </li>
      </ul>
      <p v-else class="muted-text">La cola está vacía.</p>
    </aside>

    <!-- ==================== BARRA REPRODUCTOR ==================== -->
    <footer class="player-bar" aria-label="Reproductor de música">
      <div class="player-bar__track">
        <div class="player-bar__cover" :class="{ 'player-bar__cover--active': currentTrack }">
          <img
            v-if="currentTrack?.thumbnail_url"
            :src="currentTrack.thumbnail_url"
            alt=""
            aria-hidden="true"
          />
          <span v-else aria-hidden="true">♪</span>
        </div>
        <div class="player-bar__copy">
          <p class="player-bar__title">{{ currentTrack?.title || "Nada reproduciéndose" }}</p>
          <p class="player-bar__artist">
            {{ currentTrack?.artist.name || "Selecciona una canción de la lista" }}
          </p>
        </div>
      </div>

      <div class="player-bar__center">
        <div class="player-bar__controls">
          <button
            class="player-bar__icon-btn"
            :class="{ 'player-bar__icon-btn--active': queueShuffle }"
            type="button"
            :aria-pressed="queueShuffle"
            aria-label="Modo aleatorio"
            title="Aleatorio"
            @click="toggleShuffle"
          >
            ⇄
          </button>
          <button
            class="player-bar__icon-btn"
            type="button"
            :disabled="!currentTrack"
            aria-label="Canción anterior"
            title="Anterior"
            @click="playPrevious"
          >
            ⏮
          </button>
          <button
            class="player-bar__play"
            type="button"
            :disabled="!currentTrack"
            :aria-label="isPlaying ? 'Pausar canción' : 'Reproducir canción'"
            @click="togglePlayback"
          >
            <span v-if="isPlaying" aria-hidden="true">❚❚</span>
            <span v-else aria-hidden="true">▶</span>
          </button>
          <button
            class="player-bar__icon-btn"
            type="button"
            :disabled="!queueItems.length"
            aria-label="Siguiente canción"
            title="Siguiente"
            @click="playNext({ manual: true })"
          >
            ⏭
          </button>
          <button
            class="player-bar__icon-btn"
            :class="{ 'player-bar__icon-btn--active': queueRepeat !== 'off' }"
            type="button"
            :aria-label="repeatLabel"
            :title="repeatLabel"
            @click="cycleRepeat"
          >
            {{ queueRepeat === "one" ? "↻1" : "↻" }}
          </button>
        </div>
        <div class="player-bar__timeline">
          <span>{{ elapsedLabel }}</span>
          <input
            class="player-bar__range"
            type="range"
            min="0"
            :max="duration || 0"
            step="1"
            :value="currentTime"
            :disabled="!currentTrack || !duration"
            aria-label="Progreso de la canción"
            :style="{ '--progress': `${progressPercent}%` }"
            @input="seekTo"
          />
          <span>{{ durationLabel }}</span>
        </div>
      </div>

      <div class="player-bar__right">
        <button
          class="player-bar__icon-btn"
          type="button"
          :aria-label="muted ? 'Activar sonido' : 'Silenciar'"
          :title="muted ? 'Activar sonido' : 'Silenciar'"
          @click="toggleMute"
        >
          {{ muted || volume === 0 ? "🔇" : "🔊" }}
        </button>
        <input
          class="player-bar__volume"
          type="range"
          min="0"
          max="100"
          step="1"
          :value="muted ? 0 : volume"
          aria-label="Volumen"
          @input="updateVolume"
        />
        <button
          v-if="currentTrack"
          class="player-bar__source"
          type="button"
          title="Guardar canción actual en playlist"
          @click="openAddToPlaylistModal(currentTrack)"
        >
          + Playlist
        </button>
        <button
          class="player-bar__source"
          type="button"
          @click="showQueue = !showQueue"
        >
          Cola ({{ queueItems.length }})
        </button>
        <a
          v-if="currentTrack"
          class="player-bar__link"
          :href="youtubeUrl(currentTrack.track_id)"
          target="_blank"
          rel="noreferrer"
          aria-label="Abrir la canción en YouTube"
        >
          ↗
        </a>
        <span class="player-bar__status" role="status">{{ playerStatus }}</span>
      </div>
    </footer>

    <!-- ==================== MODAL AUTH ==================== -->
    <div v-if="showAuthModal" class="modal-backdrop" role="dialog" aria-modal="true">
      <div class="modal-card">
        <div class="modal-card__head">
          <h3>{{ authMode === "login" ? "Iniciar sesión" : "Crear cuenta" }}</h3>
          <button type="button" @click="showAuthModal = false">✕</button>
        </div>
        <div class="library-tabs">
          <button
            class="library-tab"
            :class="{ 'library-tab--active': authMode === 'login' }"
            type="button"
            @click="authMode = 'login'; authError = ''"
          >
            Entrar
          </button>
          <button
            class="library-tab"
            :class="{ 'library-tab--active': authMode === 'register' }"
            type="button"
            @click="authMode = 'register'; authError = ''"
          >
            Registrarme
          </button>
        </div>
        <p v-if="authError" class="alert" role="alert">{{ authError }}</p>
        <form class="modal-form" @submit.prevent="submitAuth">
          <label>
            Correo electrónico
            <input v-model="authEmail" type="email" required placeholder="estudiante@utp.edu.co" />
          </label>
          <label>
            Contraseña (mínimo 8 caracteres)
            <input v-model="authPassword" type="password" required minlength="8" />
          </label>
          <label v-if="authMode === 'register'" class="modal-checkbox">
            <input v-model="acceptPrivacy" type="checkbox" />
            <span>Acepto el tratamiento de mis datos personales (Ley 1581).</span>
          </label>
          <button
            class="topbar__button topbar__button--accent"
            type="submit"
            :disabled="authBusy"
          >
            {{ authBusy ? "Procesando..." : authMode === "login" ? "Iniciar sesión" : "Registrarme" }}
          </button>
        </form>
      </div>
    </div>

    <!-- ==================== MODAL ONBOARDING ==================== -->
    <div v-if="showOnboardingModal" class="modal-backdrop" role="dialog" aria-modal="true">
      <div class="modal-card modal-card--wide">
        <div class="modal-card__head">
          <h3>Elige entre 3 y 5 géneros que te gusten</h3>
          <button type="button" @click="showOnboardingModal = false">✕</button>
        </div>
        <p class="muted-text">
          Seleccionados: {{ onboardingGenreIds.length }} / 5. Opcionalmente elige artistas.
        </p>
        <p v-if="onboardingError" class="alert" role="alert">{{ onboardingError }}</p>

        <div class="chip-picker">
          <button
            v-for="genre in allGenres"
            :key="genre.id"
            type="button"
            class="pick-chip"
            :class="{ 'pick-chip--selected': onboardingGenreIds.includes(genre.id) }"
            @click="toggleOnboardingGenre(genre.id)"
          >
            {{ genre.name }}
          </button>
        </div>

        <template v-if="onboardingArtists.length">
          <h4>Artistas sugeridos</h4>
          <div class="chip-picker">
            <button
              v-for="artist in onboardingArtists"
              :key="artist.id"
              type="button"
              class="pick-chip"
              :class="{ 'pick-chip--selected': onboardingArtistIds.includes(artist.id) }"
              @click="toggleOnboardingArtist(artist.id)"
            >
              {{ artist.name }}
            </button>
          </div>
        </template>

        <div class="modal-card__footer">
          <button class="section__clear" type="button" @click="showOnboardingModal = false">
            Omitir por ahora
          </button>
          <button
            class="topbar__button topbar__button--accent"
            type="button"
            :disabled="onboardingBusy"
            @click="saveOnboardingPreferences"
          >
            Guardar preferencias
          </button>
        </div>
      </div>
    </div>

    <!-- ==================== MODAL AGREGAR A PLAYLIST ==================== -->
    <div v-if="playlistTargetTrack" class="modal-backdrop" role="dialog" aria-modal="true">
      <div class="modal-card">
        <div class="modal-card__head">
          <h3>Agregar “{{ playlistTargetTrack.title }}”</h3>
          <button type="button" @click="playlistTargetTrack = null">✕</button>
        </div>
        <p v-if="playlistModalError" class="alert" role="alert">{{ playlistModalError }}</p>
        <div class="playlist-list">
          <div v-for="pl in playlists" :key="pl.id" class="playlist-pick-row">
            <button
              class="playlist-item"
              type="button"
              :disabled="playlistModalBusy"
              @click="addTargetTrackToPlaylist(pl.id, false)"
            >
              <strong>{{ pl.name }}</strong>
              <span>{{ pl.track_count }} pistas</span>
            </button>
            <button
              v-if="duplicatePlaylistId === pl.id"
              class="topbar__button topbar__button--accent"
              type="button"
              :disabled="playlistModalBusy"
              @click="addTargetTrackToPlaylist(pl.id, true)"
            >
              Confirmar duplicado
            </button>
          </div>
          <p v-if="!playlists.length" class="muted-text">
            Aún no tienes playlists. Crea una aquí abajo para guardar la canción al instante.
          </p>
        </div>
        <form class="inline-form modal-quick-playlist" @submit.prevent="createPlaylistAndAddTrack">
          <input
            v-model="quickPlaylistName"
            type="text"
            maxlength="80"
            placeholder="Nombre de nueva playlist"
            :disabled="playlistModalBusy"
          />
          <button
            class="topbar__button topbar__button--accent"
            type="submit"
            :disabled="playlistModalBusy"
          >
            Crear y agregar
          </button>
        </form>
      </div>
    </div>

    <!-- ==================== MODAL PRIVACIDAD ==================== -->
    <div v-if="showPrivacyModal" class="modal-backdrop" role="dialog" aria-modal="true">
      <div class="modal-card">
        <div class="modal-card__head">
          <h3>Privacidad y datos personales</h3>
          <button type="button" @click="showPrivacyModal = false">✕</button>
        </div>
        <p class="muted-text">Cuenta: {{ user?.email }}</p>
        <p v-if="privacyMessage" class="notice-banner">{{ privacyMessage }}</p>
        <div class="modal-form">
          <button
            class="topbar__button topbar__button--ghost"
            type="button"
            :disabled="privacyBusy"
            @click="exportAccountData"
          >
            Exportar mis datos (JSON)
          </button>
          <button
            class="btn-danger"
            type="button"
            :disabled="privacyBusy"
            @click="deleteAccount"
          >
            {{
              confirmDeleteAccount
                ? "Confirmar eliminación definitiva de mi cuenta"
                : "Eliminar mi cuenta y datos"
            }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
