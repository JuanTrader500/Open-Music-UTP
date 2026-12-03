"""Acceso a datos de eventos e historial de escucha (RF-023, RF-024).

El repositorio no hace `commit`: la transacción la controla `ListeningService`
con `@transactional`.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.catalog.models import Artist, Genre, Track
from app.listening.models import ListeningEvent


class ListeningRepository:
    """Consultas y escrituras sobre `listening_events`."""

    def __init__(self, db: Session) -> None:
        """Guarda la sesión de base de datos de la petición."""
        self.db = db

    def create_event(
        self,
        *,
        user_id: uuid.UUID,
        track_id: str,
        started_at: datetime,
        seconds_listened: int,
        duration_s: int,
        fraction_listened: Decimal,
        skipped: bool,
        session_id: uuid.UUID,
        is_simulated: bool = False,
    ) -> ListeningEvent:
        """Inserta un evento de escucha y devuelve la entidad persistida."""
        event = ListeningEvent(
            user_id=user_id,
            track_id=track_id,
            started_at=started_at,
            seconds_listened=seconds_listened,
            duration_s=duration_s,
            fraction_listened=fraction_listened,
            skipped=skipped,
            session_id=session_id,
            is_simulated=is_simulated,
        )
        self.db.add(event)
        self.db.flush()
        self.db.refresh(event)
        return event

    def get_event_for_user(
        self,
        event_id: int,
        user_id: uuid.UUID,
    ) -> ListeningEvent | None:
        """Busca un evento de escucha por identificador si pertenece al usuario."""
        statement = select(ListeningEvent).where(
            ListeningEvent.id == event_id,
            ListeningEvent.user_id == user_id,
        )
        return self.db.scalar(statement)

    def list_history(
        self,
        user_id: uuid.UUID,
        *,
        limit: int,
        offset: int,
    ) -> list[tuple[ListeningEvent, Track, Artist, Genre]]:
        """Lista el historial del usuario ordenado del más reciente al más antiguo."""
        statement = (
            select(ListeningEvent, Track, Artist, Genre)
            .join(Track, Track.track_id == ListeningEvent.track_id)
            .join(Artist, Artist.id == Track.artist_id)
            .join(Genre, Genre.id == Track.genre_id)
            .where(ListeningEvent.user_id == user_id)
            .order_by(ListeningEvent.started_at.desc(), ListeningEvent.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.execute(statement).all())

    def count_history(self, user_id: uuid.UUID) -> int:
        """Cuenta los eventos totales de escucha del usuario."""
        total = self.db.scalar(
            select(func.count())
            .select_from(ListeningEvent)
            .where(ListeningEvent.user_id == user_id)
        )
        return int(total or 0)

    def list_valid_events_with_metadata(
        self,
        user_id: uuid.UUID,
    ) -> list[tuple[ListeningEvent, Track, Artist, Genre]]:
        """Devuelve eventos no omitidos con pista, artista y género (RN-005, RN-006)."""
        statement = (
            select(ListeningEvent, Track, Artist, Genre)
            .join(Track, Track.track_id == ListeningEvent.track_id)
            .join(Artist, Artist.id == Track.artist_id)
            .join(Genre, Genre.id == Track.genre_id)
            .where(
                ListeningEvent.user_id == user_id,
                ListeningEvent.skipped.is_(False),
            )
            .order_by(ListeningEvent.started_at.desc(), ListeningEvent.id.desc())
        )
        return list(self.db.execute(statement).all())

    def list_all_for_user(self, user_id: uuid.UUID) -> list[ListeningEvent]:
        """Devuelve todos los eventos del usuario ordenados cronológicamente."""
        statement = (
            select(ListeningEvent)
            .where(ListeningEvent.user_id == user_id)
            .order_by(ListeningEvent.started_at.desc(), ListeningEvent.id.desc())
        )
        return list(self.db.scalars(statement).all())

    def count_valid_events(self, user_id: uuid.UUID) -> int:
        """Cuenta los eventos válidos (no omitidos) del usuario."""
        total = self.db.scalar(
            select(func.count())
            .select_from(ListeningEvent)
            .where(
                ListeningEvent.user_id == user_id,
                ListeningEvent.skipped.is_(False),
            )
        )
        return int(total or 0)

    def sum_valid_seconds(self, user_id: uuid.UUID) -> int:
        """Suma los segundos válidos (no omitidos) escuchados por el usuario."""
        total = self.db.scalar(
            select(func.coalesce(func.sum(ListeningEvent.seconds_listened), 0)).where(
                ListeningEvent.user_id == user_id,
                ListeningEvent.skipped.is_(False),
            )
        )
        return int(total or 0)

    def list_listened_track_ids(self, user_id: uuid.UUID) -> list[str]:
        """Lista los `track_id` distintos escuchados válidamente por el usuario."""
        statement = (
            select(ListeningEvent.track_id)
            .where(
                ListeningEvent.user_id == user_id,
                ListeningEvent.skipped.is_(False),
            )
            .distinct()
        )
        return list(self.db.scalars(statement).all())

    def list_listened_artist_ids(self, user_id: uuid.UUID) -> list[int]:
        """Lista los `artist_id` distintos escuchados válidamente por el usuario."""
        statement = (
            select(Track.artist_id)
            .join(ListeningEvent, ListeningEvent.track_id == Track.track_id)
            .where(
                ListeningEvent.user_id == user_id,
                ListeningEvent.skipped.is_(False),
            )
            .distinct()
        )
        return list(self.db.scalars(statement).all())
