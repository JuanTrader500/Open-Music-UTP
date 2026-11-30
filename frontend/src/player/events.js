/**
 * Bus de eventos del reproductor (patrón Observer, RF-009, RF-023, ESC-16/17).
 *
 * Desacopla la emisión de hechos del reproductor (`track:ended`,
 * `track:switched`, `track:unplayable`, `state:changed`) de sus suscriptores:
 * la cola de reproducción, el rastreador de escucha y el manejador de pistas
 * no reproducibles.
 */
export class PlayerEventBus {
  constructor() {
    this._listeners = new Map();
  }

  subscribe(eventName, listener) {
    if (typeof listener !== "function") {
      throw new TypeError("El suscriptor debe ser una función.");
    }
    if (!this._listeners.has(eventName)) {
      this._listeners.set(eventName, new Set());
    }
    const bucket = this._listeners.get(eventName);
    bucket.add(listener);
    return () => {
      bucket.delete(listener);
    };
  }

  emit(eventName, payload) {
    const bucket = this._listeners.get(eventName);
    if (!bucket) return;
    for (const listener of [...bucket]) {
      listener(payload);
    }
  }

  clear() {
    this._listeners.clear();
  }
}
