/**
 * Rastreador del tiempo real de escucha (RF-023, RN-005, ESC-16).
 *
 * Acumula únicamente los segundos reproducidos mientras el estado es `playing`
 * (sin contar pausas ni desplazamientos) y los envía al backend al terminar,
 * saltar o cambiar de pista cuando hay una sesión autenticada.
 */

export function generateSessionId() {
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  return "00000000-0000-4000-8000-000000000001";
}

export class ListeningTracker {
  constructor({ api, isAuthenticated, now = () => Date.now(), onRecorded } = {}) {
    this.api = api;
    this.isAuthenticated = isAuthenticated ?? (() => false);
    this.now = now;
    this.onRecorded = onRecorded;
    this.sessionId = generateSessionId();
    this.activeTrack = null;
    this.startedAt = null;
    this.accumulatedMs = 0;
    this.playingSinceMs = null;
    this.activeEventId = null;
    this.lastSyncedSeconds = 0;
    this._playSeq = 0;
    this._syncPromise = null;
  }

  startTrack(track) {
    this._playSeq += 1;
    this._syncPromise = null;
    this.activeTrack = track ?? null;
    this.startedAt = track ? new Date(this.now()).toISOString() : null;
    this.accumulatedMs = 0;
    this.playingSinceMs = null;
    this.activeEventId = null;
    this.lastSyncedSeconds = 0;
  }

  setPlaying(isPlaying) {
    if (!this.activeTrack) return;
    const currentMs = this.now();
    if (isPlaying) {
      if (this.playingSinceMs === null) {
        this.playingSinceMs = currentMs;
      }
    } else if (this.playingSinceMs !== null) {
      this.accumulatedMs += Math.max(0, currentMs - this.playingSinceMs);
      this.playingSinceMs = null;
    }
  }

  getElapsedSeconds() {
    let totalMs = this.accumulatedMs;
    if (this.playingSinceMs !== null) {
      totalMs += Math.max(0, this.now() - this.playingSinceMs);
    }
    return Math.floor(totalMs / 1000);
  }

  _persistEvent({ track, eventId, secondsListened, durationS, startedAt, keepalive = false }) {
    if (eventId !== null && typeof this.api?.updateListeningEvent === "function") {
      const updatePayload = {
        seconds_listened: secondsListened,
        duration_s: durationS,
      };
      return keepalive
        ? this.api.updateListeningEvent(eventId, updatePayload, { keepalive: true })
        : this.api.updateListeningEvent(eventId, updatePayload);
    }
    if (typeof this.api?.recordListeningEvent === "function") {
      const createPayload = {
        track_id: track.track_id,
        seconds_listened: secondsListened,
        duration_s: durationS,
        session_id: this.sessionId,
        started_at: startedAt,
      };
      return keepalive
        ? this.api.recordListeningEvent(createPayload, { keepalive: true })
        : this.api.recordListeningEvent(createPayload);
    }
    return null;
  }

  /**
   * Guarda o actualiza en el backend el progreso acumulado sin detener el rastreo actual.
   * Evita duplicar eventos de una misma reproducción reutilizando el `id` persistido.
   */
  async sync({ keepalive = false } = {}) {
    if (!this.activeTrack?.track_id || !this.isAuthenticated()) {
      return null;
    }

    if (this._syncPromise && !keepalive) {
      try {
        await this._syncPromise;
      } catch {
        // Permite reintentar si el checkpoint anterior falló.
      }
    }

    const track = this.activeTrack;
    if (!track?.track_id || !this.isAuthenticated()) {
      return null;
    }

    const durationS = Math.max(0, Number(track.duration_s) || 0);
    const rawSeconds = this.getElapsedSeconds();
    const secondsListened = durationS > 0 ? Math.min(rawSeconds, durationS) : rawSeconds;
    if (secondsListened <= 0) {
      return null;
    }
    if (this.activeEventId !== null && secondsListened <= this.lastSyncedSeconds) {
      return null;
    }

    const seq = this._playSeq;
    const startedAt = this.startedAt || new Date(this.now()).toISOString();
    const eventId = this.activeEventId;

    const run = async () => {
      try {
        const requestPromise = this._persistEvent({
          track,
          eventId,
          secondsListened,
          durationS,
          startedAt,
          keepalive,
        });
        if (!requestPromise) return null;
        const saved = await requestPromise;
        if (saved && this._playSeq === seq) {
          if (saved.id !== undefined && saved.id !== null) {
            this.activeEventId = saved.id;
          }
          this.lastSyncedSeconds = Math.max(this.lastSyncedSeconds, secondsListened);
          this.onRecorded?.(saved, { checkpoint: true });
        }
        return saved ?? null;
      } catch {
        return null;
      }
    };

    const promise = run();
    if (!keepalive) {
      this._syncPromise = promise;
    }
    try {
      return await promise;
    } finally {
      if (this._syncPromise === promise) {
        this._syncPromise = null;
      }
    }
  }

  async flush({ keepalive = false } = {}) {
    const track = this.activeTrack;
    if (!track?.track_id) return null;

    this.setPlaying(false);
    const durationS = Math.max(0, Number(track.duration_s) || 0);
    const rawSeconds = this.getElapsedSeconds();
    const secondsListened = durationS > 0 ? Math.min(rawSeconds, durationS) : rawSeconds;
    const startedAt = this.startedAt || new Date(this.now()).toISOString();
    const inFlightSync = this._syncPromise;
    let eventId = this.activeEventId;
    let lastSyncedSeconds = this.lastSyncedSeconds;

    this._playSeq += 1;
    this._syncPromise = null;
    this.activeTrack = null;
    this.startedAt = null;
    this.accumulatedMs = 0;
    this.playingSinceMs = null;
    this.activeEventId = null;
    this.lastSyncedSeconds = 0;

    if (secondsListened <= 0 || !this.isAuthenticated()) {
      return null;
    }

    if (inFlightSync && !keepalive) {
      const prevSaved = await inFlightSync.catch(() => null);
      if (prevSaved?.id !== undefined && prevSaved?.id !== null && eventId === null) {
        eventId = prevSaved.id;
        lastSyncedSeconds = Math.max(lastSyncedSeconds, Number(prevSaved.seconds_listened) || 0);
      }
    }

    if (eventId !== null && secondsListened <= lastSyncedSeconds) {
      return null;
    }

    try {
      const requestPromise = this._persistEvent({
        track,
        eventId,
        secondsListened,
        durationS,
        startedAt,
        keepalive,
      });
      if (!requestPromise) return null;
      const saved = await requestPromise;
      this.onRecorded?.(saved, { checkpoint: false });
      return saved;
    } catch {
      return null;
    }
  }
}
