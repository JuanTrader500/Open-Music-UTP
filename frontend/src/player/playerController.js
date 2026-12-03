const IFRAME_API_URL = "https://www.youtube.com/iframe_api";
const VOLUME_STORAGE_KEY = "openmusic.player.volume";
const MUTED_STORAGE_KEY = "openmusic.player.muted";

let iframeApiPromise = null;

const STATE_LABELS = {
  "-1": "Listo para reproducir",
  0: "Finalizado",
  1: "Reproduciendo",
  2: "En pausa",
  3: "Cargando",
  5: "En cola",
};

export function resetIframeApiForTests() {
  iframeApiPromise = null;
}

export function loadSavedVolume(storage = globalThis.localStorage) {
  try {
    const raw = storage?.getItem?.(VOLUME_STORAGE_KEY);
    if (raw === null || raw === undefined || raw === "") return 100;
    const parsed = Number(raw);
    if (!Number.isFinite(parsed)) return 100;
    return Math.min(100, Math.max(0, Math.round(parsed)));
  } catch {
    return 100;
  }
}

export function saveVolume(level, storage = globalThis.localStorage) {
  const clamped = Math.min(100, Math.max(0, Math.round(Number(level) || 0)));
  try {
    storage?.setItem?.(VOLUME_STORAGE_KEY, String(clamped));
  } catch {
    // Almacenamiento bloqueado o no disponible.
  }
  return clamped;
}

export function loadSavedMuted(storage = globalThis.localStorage) {
  try {
    return storage?.getItem?.(MUTED_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

export function saveMuted(muted, storage = globalThis.localStorage) {
  const flag = Boolean(muted);
  try {
    storage?.setItem?.(MUTED_STORAGE_KEY, String(flag));
  } catch {
    // Almacenamiento bloqueado o no disponible.
  }
  return flag;
}

/**
 * Carga la IFrame Player API una sola vez y reutiliza la promesa.
 * La reproducción no necesita YOUTUBE_API_KEY: la clave solo la usa el backend.
 */
export function loadIframeApi({ documentRef = document, windowRef = window } = {}) {
  if (windowRef.YT?.Player) {
    return Promise.resolve(windowRef.YT);
  }
  if (iframeApiPromise) {
    return iframeApiPromise;
  }

  iframeApiPromise = new Promise((resolve, reject) => {
    const previousReady = windowRef.onYouTubeIframeAPIReady;
    windowRef.onYouTubeIframeAPIReady = () => {
      if (typeof previousReady === "function") {
        previousReady();
      }
      if (windowRef.YT?.Player) {
        resolve(windowRef.YT);
      } else {
        reject(new Error("YouTube no expuso la IFrame Player API."));
      }
    };

    const existing = documentRef.querySelector(`script[src="${IFRAME_API_URL}"]`);
    if (existing) {
      return;
    }

    const script = documentRef.createElement("script");
    script.src = IFRAME_API_URL;
    script.async = true;
    script.onerror = () => {
      iframeApiPromise = null;
      reject(new Error("No fue posible cargar el reproductor de YouTube."));
    };
    documentRef.head.appendChild(script);
  });

  return iframeApiPromise;
}

export class YouTubePlayer {
  constructor({
    elementId = "youtube-player",
    loadApi = loadIframeApi,
    storage = globalThis.localStorage,
    onReady,
    onStateChange,
    onError,
  } = {}) {
    this.elementId = elementId;
    this.loadApi = loadApi;
    this.storage = storage;
    this.onReady = onReady;
    this.onStateChange = onStateChange;
    this.onError = onError;
    this.player = null;
    this.ready = false;
    this.readyPromise = null;
    this.resolveReady = null;
    this.rejectReady = null;
    this.volume = loadSavedVolume(storage);
    this.muted = loadSavedMuted(storage);
  }

  async mount() {
    if (this.player && this.ready) {
      return this.player;
    }

    if (this.player && this.readyPromise) {
      await this.readyPromise;
      return this.player;
    }

    const YT = await this.loadApi();
    if (!YT?.Player) {
      throw new Error("La IFrame Player API de YouTube no está disponible.");
    }

    this.readyPromise = new Promise((resolve, reject) => {
      this.resolveReady = resolve;
      this.rejectReady = reject;
    });

    try {
      this.player = new YT.Player(this.elementId, {
        width: "100%",
        height: "100%",
        playerVars: {
          autoplay: 0,
          controls: 1,
          rel: 0,
          playsinline: 1,
          origin: window.location.origin,
        },
        events: {
          onReady: () => {
            this.ready = true;
            this._applyAudioPreferences();
            this.resolveReady?.(this.player);
            this.resolveReady = null;
            this.rejectReady = null;
            this.onReady?.();
          },
          onStateChange: (event) => {
            this.onStateChange?.(event.data, playerStateLabel(event.data));
          },
          onError: (event) => {
            if (!this.ready && this.rejectReady) {
              this.rejectReady(new Error(mapPlayerError(event.data)));
              this.rejectReady = null;
            }
            this.onError?.(mapPlayerError(event.data), event.data);
          },
        },
      });
    } catch (error) {
      this.player = null;
      this.readyPromise = null;
      this.resolveReady = null;
      this.rejectReady = null;
      throw error;
    }

    if (!this.player) {
      this.readyPromise = null;
      throw new Error("No fue posible crear el reproductor de YouTube.");
    }

    await this.readyPromise;
    return this.player;
  }

  async play(trackId) {
    if (!trackId) {
      throw new Error("La canción no tiene identificador de YouTube.");
    }
    const player = await this.mount();
    player.loadVideoById(trackId);
  }

  async resume() {
    const player = await this.mount();
    player.playVideo?.();
  }

  pause() {
    this.player?.pauseVideo?.();
  }

  seekTo(seconds) {
    this.player?.seekTo?.(seconds, true);
  }

  setVolume(level) {
    this.volume = saveVolume(level, this.storage);
    if (this.volume > 0 && this.muted) {
      this.muted = saveMuted(false, this.storage);
      this.player?.unMute?.();
    }
    this.player?.setVolume?.(this.volume);
    return this.volume;
  }

  setMuted(muted) {
    this.muted = saveMuted(muted, this.storage);
    if (this.muted) {
      this.player?.mute?.();
    } else {
      this.player?.unMute?.();
      this.player?.setVolume?.(this.volume);
    }
    return this.muted;
  }

  getCurrentTime() {
    return this.player?.getCurrentTime?.() ?? 0;
  }

  getDuration() {
    return this.player?.getDuration?.() ?? 0;
  }

  _applyAudioPreferences() {
    this.player?.setVolume?.(this.volume);
    if (this.muted) {
      this.player?.mute?.();
    } else {
      this.player?.unMute?.();
    }
  }

  destroy() {
    this.player?.destroy?.();
    this.player = null;
    this.ready = false;
    this.readyPromise = null;
    this.resolveReady = null;
    this.rejectReady = null;
  }
}

export function mapPlayerError(code) {
  switch (Number(code)) {
    case 2:
      return "El identificador de la canción no es válido.";
    case 5:
      return "El navegador no puede reproducir este video.";
    case 100:
      return "La canción no existe o es privada.";
    case 101:
    case 150:
      return "El propietario no permite reproducir esta canción fuera de YouTube.";
    default:
      return "No fue posible reproducir esta canción.";
  }
}

export function playerStateLabel(code) {
  return STATE_LABELS[String(code)] ?? "Listo para reproducir";
}
