"""Fachada y reglas de negocio de escucha (RF-023, RF-024, RN-005, RN-006)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.auth.models import User
from app.catalog.genres import UNCLASSIFIED_CODE
from app.catalog.schemas import ArtistOut, GenreOut, TrackOut
from app.catalog.service import CatalogService
from app.core.config import Settings
from app.core.exceptions import NotFoundError, ValidationFailedError
from app.core.transactions import transactional
from app.listening.prototype import ListeningRecord
from app.listening.repository import ListeningRepository
from app.listening.schemas import (
    ArtistSummaryItem,
    GenreSummaryItem,
    ListeningEventIn,
    ListeningEventOut,
    ListeningEventUpdateIn,
    ListeningHistoryItem,
    ListeningHistoryResponse,
    ListeningSummaryResponse,
)


def compute_fraction_listened(seconds_listened: int, duration_s: int) -> Decimal:
    """Calcula la fracción escuchada en [0, 1] con cuatro decimales."""
    if duration_s <= 0:
        return Decimal("0.0000")
    ratio = min(1.0, max(0.0, seconds_listened / duration_s))
    return Decimal(f"{ratio:.4f}")


def compute_recency_score(
    seconds_listened: int,
    started_at: datetime,
    *,
    now: datetime,
    half_life_days: int,
) -> float:
    """Aplica decaimiento por recencia según RN-006: `segundos * 0.5^(días/hl)`."""
    started_utc = started_at if started_at.tzinfo else started_at.replace(tzinfo=UTC)
    now_utc = now if now.tzinfo else now.replace(tzinfo=UTC)
    elapsed_days = max(0.0, (now_utc - started_utc).total_seconds() / 86400.0)
    return float(seconds_listened) * (0.5 ** (elapsed_days / half_life_days))


class ListeningService:
    """Única puerta de entrada del módulo `listening`."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        *,
        repository: ListeningRepository | None = None,
        catalog: CatalogService | None = None,
    ) -> None:
        """Recibe la sesión, la configuración y las dependencias inyectables."""
        self.db = db
        self.settings = settings
        self.repository = repository or ListeningRepository(db)
        self.catalog = catalog or CatalogService(db, settings)

    def _compute_metrics(
        self,
        user: User,
        track: TrackOut,
        *,
        seconds_listened: int,
        duration_s: int,
    ) -> tuple[Decimal, bool]:
        """Valida duración y calcula fracción escuchada y bandera de omisión."""
        if seconds_listened > duration_s:
            raise ValidationFailedError(
                "El tiempo escuchado no puede superar la duración de la pista."
            )
        try:
            prototype = ListeningRecord(
                user_id=str(user.id),
                track_id=track.track_id,
                seconds_listened=seconds_listened,
                genre=track.genre.code,
                artist=track.artist.name,
            )
        except ValueError as exc:
            raise ValidationFailedError(str(exc)) from exc

        skipped = prototype.is_skipped(self.settings.skipped_threshold_s)
        fraction = compute_fraction_listened(seconds_listened, duration_s)
        return fraction, skipped

    @transactional
    def record_event(
        self,
        user: User,
        data: ListeningEventIn,
        *,
        is_simulated: bool | None = None,
    ) -> ListeningEventOut:
        """Registra un evento de escucha calculando omisión y fracción (RF-023)."""
        track_id = data.track_id.strip()
        if not track_id:
            raise ValidationFailedError("El identificador de la pista es obligatorio.")

        track = self.catalog.get_track(track_id)
        fraction, skipped = self._compute_metrics(
            user,
            track,
            seconds_listened=data.seconds_listened,
            duration_s=data.duration_s,
        )
        started_at = data.started_at or datetime.now(UTC)
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=UTC)

        simulated_flag = user.is_simulated if is_simulated is None else is_simulated
        event = self.repository.create_event(
            user_id=user.id,
            track_id=track.track_id,
            started_at=started_at,
            seconds_listened=data.seconds_listened,
            duration_s=data.duration_s,
            fraction_listened=fraction,
            skipped=skipped,
            session_id=data.session_id,
            is_simulated=simulated_flag,
        )
        return ListeningEventOut.model_validate(event)

    @transactional
    def update_event(
        self,
        user: User,
        event_id: int,
        data: ListeningEventUpdateIn,
    ) -> ListeningEventOut:
        """Actualiza los segundos acumulados de una escucha en curso sin duplicarla."""
        event = self.repository.get_event_for_user(event_id, user.id)
        if event is None:
            raise NotFoundError("El evento de escucha no existe.")

        track = self.catalog.get_track(event.track_id)
        effective_seconds = max(event.seconds_listened, data.seconds_listened)
        effective_duration = max(event.duration_s, data.duration_s)
        fraction, skipped = self._compute_metrics(
            user,
            track,
            seconds_listened=effective_seconds,
            duration_s=effective_duration,
        )
        event.seconds_listened = effective_seconds
        event.duration_s = effective_duration
        event.fraction_listened = fraction
        event.skipped = skipped
        self.db.flush()
        self.db.refresh(event)
        return ListeningEventOut.model_validate(event)

    def get_history(
        self,
        user: User,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> ListeningHistoryResponse:
        """Devuelve el historial reciente paginado del usuario (RF-024)."""
        rows = self.repository.list_history(user.id, limit=limit, offset=offset)
        total = self.repository.count_history(user.id)
        items = [
            ListeningHistoryItem(
                id=event.id,
                track=TrackOut(
                    track_id=track.track_id,
                    title=track.title,
                    artist=ArtistOut.model_validate(artist),
                    genre=GenreOut.model_validate(genre),
                    duration_s=track.duration_s,
                    view_count=track.view_count,
                    like_count=track.like_count,
                    thumbnail_url=track.thumbnail_url,
                    is_embeddable=track.is_embeddable,
                ),
                started_at=event.started_at,
                seconds_listened=event.seconds_listened,
                duration_s=event.duration_s,
                fraction_listened=float(event.fraction_listened),
                skipped=event.skipped,
                session_id=event.session_id,
                is_simulated=event.is_simulated,
            )
            for event, track, artist, genre in rows
        ]
        return ListeningHistoryResponse(items=items, total=total, limit=limit, offset=offset)

    def get_summary(
        self,
        user: User,
        *,
        now: datetime | None = None,
    ) -> ListeningSummaryResponse:
        """Calcula el top 5 de géneros y artistas aplicando recencia RN-006 (RF-024)."""
        reference = now or datetime.now(UTC)
        total_events = self.repository.count_history(user.id)
        rows = self.repository.list_valid_events_with_metadata(user.id)

        genre_totals: dict[int, tuple[GenreOut, int, float]] = {}
        artist_totals: dict[int, tuple[ArtistOut, int, float]] = {}
        total_seconds = 0

        for event, _track, artist, genre in rows:
            total_seconds += event.seconds_listened
            weight = compute_recency_score(
                event.seconds_listened,
                event.started_at,
                now=reference,
                half_life_days=self.settings.recency_half_life_days,
            )

            g_out = GenreOut.model_validate(genre)
            prev_g = genre_totals.get(genre.id)
            if prev_g is None:
                genre_totals[genre.id] = (g_out, event.seconds_listened, weight)
            else:
                genre_totals[genre.id] = (
                    prev_g[0],
                    prev_g[1] + event.seconds_listened,
                    prev_g[2] + weight,
                )

            a_out = ArtistOut.model_validate(artist)
            prev_a = artist_totals.get(artist.id)
            if prev_a is None:
                artist_totals[artist.id] = (a_out, event.seconds_listened, weight)
            else:
                artist_totals[artist.id] = (
                    prev_a[0],
                    prev_a[1] + event.seconds_listened,
                    prev_a[2] + weight,
                )

        total_genre_score = sum(entry[2] for entry in genre_totals.values())
        total_artist_score = sum(entry[2] for entry in artist_totals.values())

        top_genres = [
            GenreSummaryItem(
                genre=g_out,
                seconds_listened=seconds,
                score=round(score, 2),
                percentage=(
                    round((score / total_genre_score) * 100, 1) if total_genre_score else 0.0
                ),
            )
            for g_out, seconds, score in sorted(
                genre_totals.values(),
                key=lambda item: (-item[2], -item[1], item[0].id),
            )[:5]
        ]

        top_artists = [
            ArtistSummaryItem(
                artist=a_out,
                seconds_listened=seconds,
                score=round(score, 2),
                percentage=(
                    round((score / total_artist_score) * 100, 1) if total_artist_score else 0.0
                ),
            )
            for a_out, seconds, score in sorted(
                artist_totals.values(),
                key=lambda item: (-item[2], -item[1], item[0].id),
            )[:5]
        ]

        return ListeningSummaryResponse(
            top_genres=top_genres,
            top_artists=top_artists,
            total_seconds=total_seconds,
            total_events=total_events,
            valid_events=len(rows),
        )

    # ------------------------- Contratos internos entre módulos -------------------------
    def has_valid_history(self, user_id: uuid.UUID) -> bool:
        """Indica si el usuario tiene al menos una escucha válida (no omitida)."""
        return self.repository.count_valid_events(user_id) > 0

    def total_valid_minutes(self, user_id: uuid.UUID) -> float:
        """Devuelve los minutos totales de escucha válida para el decaimiento RN-007."""
        return self.repository.sum_valid_seconds(user_id) / 60.0

    def get_genre_scores_for_recommendations(
        self,
        user_id: uuid.UUID,
        *,
        now: datetime | None = None,
    ) -> dict[int, float]:
        """Puntajes por género (en segundos ponderados) excluyendo `sin_clasificar` (RN-009)."""
        reference = now or datetime.now(UTC)
        rows = self.repository.list_valid_events_with_metadata(user_id)
        scores: dict[int, float] = {}
        for event, _track, _artist, genre in rows:
            if genre.code == UNCLASSIFIED_CODE:
                continue
            weight = compute_recency_score(
                event.seconds_listened,
                event.started_at,
                now=reference,
                half_life_days=self.settings.recency_half_life_days,
            )
            scores[genre.id] = scores.get(genre.id, 0.0) + weight
        return scores

    def get_listened_track_ids(self, user_id: uuid.UUID) -> list[str]:
        """Devuelve los identificadores de pistas ya escuchadas válidamente."""
        return self.repository.list_listened_track_ids(user_id)

    def get_listened_artist_ids(self, user_id: uuid.UUID) -> list[int]:
        """Devuelve los identificadores de artistas ya escuchados válidamente."""
        return self.repository.list_listened_artist_ids(user_id)

    def export_events(self, user: User) -> list[ListeningEventOut]:
        """Devuelve todos los eventos del usuario para exportación de datos (RF-022)."""
        return [
            ListeningEventOut.model_validate(event)
            for event in self.repository.list_all_for_user(user.id)
        ]
