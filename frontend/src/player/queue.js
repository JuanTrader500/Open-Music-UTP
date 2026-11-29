/**
 * Cola de reproducción y reglas de navegación (RF-003, RF-004, RF-007, RF-008,
 * RN-001, RN-011, ESC-18).
 *
 * Implementado deliberadamente con funciones puras y dos banderas independientes
 * (`shuffle` y `repeatMode`), sin patrón de comportamiento, porque aleatorio y
 * repetir se combinan ortogonalmente.
 */

export const REPEAT_MODES = ["off", "all", "one"];

/**
 * RN-001: si han transcurrido más de `thresholdSeconds` (5 s por defecto),
 * pulsar «anterior» reinicia la canción actual; si no, vuelve a la anterior.
 */
export function shouldRestartOnPrevious(elapsedSeconds, thresholdSeconds = 5) {
  return Number(elapsedSeconds) > Number(thresholdSeconds);
}

/**
 * Construye una permutación aleatoria sin repetir pistas hasta recorrer toda
 * la lista (RN-011), manteniendo `anchorIndex` al inicio si es válido.
 */
export function buildShuffleOrder(length, anchorIndex = 0, rng = Math.random) {
  if (length <= 0) return [];
  const remaining = [];
  for (let i = 0; i < length; i += 1) {
    if (i !== anchorIndex) remaining.push(i);
  }
  for (let i = remaining.length - 1; i > 0; i -= 1) {
    const j = Math.floor(rng() * (i + 1));
    [remaining[i], remaining[j]] = [remaining[j], remaining[i]];
  }
  if (anchorIndex >= 0 && anchorIndex < length) {
    return [anchorIndex, ...remaining];
  }
  return remaining;
}

export class PlaybackQueue {
  constructor({ rng = Math.random, previousThresholdS = 5 } = {}) {
    this.rng = rng;
    this.previousThresholdS = previousThresholdS;
    this.tracks = [];
    this.currentIndex = -1;
    this.shuffle = false;
    this.repeatMode = "off";
    this.order = [];
    this.orderCursor = -1;
  }

  get currentTrack() {
    if (this.currentIndex < 0 || this.currentIndex >= this.tracks.length) {
      return null;
    }
    return this.tracks[this.currentIndex];
  }

  get orderedTracks() {
    if (!this.tracks.length) return [];
    if (!this.shuffle) return [...this.tracks];
    return this.order.map((idx) => this.tracks[idx]).filter(Boolean);
  }

  setList(tracks, startTrackId = null) {
    this.tracks = [...(tracks ?? [])];
    if (!this.tracks.length) {
      this.currentIndex = -1;
      this.order = [];
      this.orderCursor = -1;
      return null;
    }
    const found = startTrackId
      ? this.tracks.findIndex((item) => item.track_id === startTrackId)
      : 0;
    this.currentIndex = found >= 0 ? found : 0;
    this._rebuildOrder();
    return this.currentTrack;
  }

  enqueue(track) {
    if (!track) return;
    if (!this.tracks.length) {
      this.setList([track], track.track_id);
      return;
    }
    const newIndex = this.tracks.length;
    this.tracks.push(track);
    if (this.shuffle) {
      this.order.push(newIndex);
    } else {
      this.order = this.tracks.map((_, idx) => idx);
    }
  }

  addNext(track) {
    if (!track) return;
    if (!this.tracks.length || this.currentIndex < 0) {
      this.setList([track], track.track_id);
      return;
    }
    const insertAt = this.currentIndex + 1;
    this.tracks.splice(insertAt, 0, track);
    if (this.shuffle) {
      this.order = this.order.map((idx) => (idx >= insertAt ? idx + 1 : idx));
      this.order.splice(this.orderCursor + 1, 0, insertAt);
    } else {
      this.order = this.tracks.map((_, idx) => idx);
      this.orderCursor = this.currentIndex;
    }
  }

  removeAt(index) {
    if (index < 0 || index >= this.tracks.length) return;
    const wasCurrent = index === this.currentIndex;
    this.tracks.splice(index, 1);
    if (!this.tracks.length) {
      this.currentIndex = -1;
      this.order = [];
      this.orderCursor = -1;
      return;
    }
    if (index < this.currentIndex) {
      this.currentIndex -= 1;
    } else if (wasCurrent) {
      this.currentIndex = Math.min(index, this.tracks.length - 1);
    }
    this._rebuildOrder();
  }

  removeByTrackId(trackId) {
    for (let i = this.tracks.length - 1; i >= 0; i -= 1) {
      if (this.tracks[i].track_id === trackId) {
        this.removeAt(i);
      }
    }
  }

  setShuffle(enabled) {
    this.shuffle = Boolean(enabled);
    this._rebuildOrder();
    return this.shuffle;
  }

  toggleShuffle() {
    return this.setShuffle(!this.shuffle);
  }

  cycleRepeatMode() {
    const idx = REPEAT_MODES.indexOf(this.repeatMode);
    this.repeatMode = REPEAT_MODES[(idx + 1) % REPEAT_MODES.length];
    return this.repeatMode;
  }

  setRepeatMode(mode) {
    if (!REPEAT_MODES.includes(mode)) {
      throw new Error(`Modo de repetición inválido: ${mode}`);
    }
    this.repeatMode = mode;
    return this.repeatMode;
  }

  next({ manual = false } = {}) {
    if (!this.tracks.length || this.currentIndex < 0) {
      return { action: "stop", track: null };
    }
    if (!manual && this.repeatMode === "one") {
      return { action: "replay", track: this.currentTrack };
    }

    if (this.orderCursor + 1 < this.order.length) {
      this.orderCursor += 1;
      this.currentIndex = this.order[this.orderCursor];
      return { action: "play", track: this.currentTrack };
    }

    if (this.repeatMode === "all" || (manual && this.repeatMode === "one" && this.tracks.length > 1)) {
      if (this.shuffle) {
        this.order = buildShuffleOrder(this.tracks.length, -1, this.rng);
      }
      this.orderCursor = 0;
      this.currentIndex = this.order[0];
      return { action: "play", track: this.currentTrack };
    }

    if (manual && this.repeatMode === "one") {
      return { action: "replay", track: this.currentTrack };
    }

    return { action: "stop", track: null };
  }

  previous(elapsedSeconds = 0) {
    if (!this.tracks.length || this.currentIndex < 0) {
      return { action: "stop", track: null };
    }
    if (shouldRestartOnPrevious(elapsedSeconds, this.previousThresholdS)) {
      return { action: "restart", track: this.currentTrack };
    }
    if (this.orderCursor > 0) {
      this.orderCursor -= 1;
      this.currentIndex = this.order[this.orderCursor];
      return { action: "play", track: this.currentTrack };
    }
    if (this.repeatMode === "all") {
      this.orderCursor = this.order.length - 1;
      this.currentIndex = this.order[this.orderCursor];
      return { action: "play", track: this.currentTrack };
    }
    return { action: "restart", track: this.currentTrack };
  }

  _rebuildOrder() {
    if (!this.tracks.length) {
      this.order = [];
      this.orderCursor = -1;
      return;
    }
    if (this.shuffle) {
      this.order = buildShuffleOrder(this.tracks.length, this.currentIndex, this.rng);
      this.orderCursor = 0;
    } else {
      this.order = this.tracks.map((_, idx) => idx);
      this.orderCursor = Math.max(0, this.currentIndex);
    }
  }
}
