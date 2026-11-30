/**
 * Manejador de pistas no reproducibles (RF-009, RN-012, ESC-17).
 *
 * Actúa como suscriptor de `PlayerEventBus` ante el evento `track:unplayable`:
 * muestra aviso, marca la canción en el backend (`POST /unplayable`) y solicita
 * avanzar a la siguiente pista de la cola.
 */

const MARKABLE_YT_ERROR_CODES = new Set([2, 5, 100, 101, 150]);

export function createUnplayableHandler({
  api,
  onTrackMarked,
  onNotice,
  onAdvance,
} = {}) {
  return async function handleUnplayable({ track, errorCode, message } = {}) {
    if (!track?.track_id) return;

    onNotice?.(message || "Pista no reproducible; saltando a la siguiente.");

    const numericCode = Number(errorCode);
    if (
      typeof api?.markUnplayable === "function" &&
      (!errorCode || MARKABLE_YT_ERROR_CODES.has(numericCode))
    ) {
      try {
        await api.markUnplayable(track.track_id);
        onTrackMarked?.(track.track_id);
      } catch {
        // No bloquea el salto automático si el backend falla al marcar.
      }
    }

    await onAdvance?.(track);
  };
}
