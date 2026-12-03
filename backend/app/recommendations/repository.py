"""Acceso a datos de preferencias de onboarding (RF-021, RN-007).

El repositorio no hace `commit`: la transacción la controla
`RecommendationService` con `@transactional`.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.recommendations.models import UserArtistPreference, UserGenrePreference


class RecommendationRepository:
    """Consultas y escrituras sobre preferencias de géneros y artistas."""

    def __init__(self, db: Session) -> None:
        """Guarda la sesión de base de datos de la petición."""
        self.db = db

    def list_genre_preferences(self, user_id: uuid.UUID) -> list[UserGenrePreference]:
        """Devuelve los géneros elegidos por el usuario en onboarding."""
        statement = (
            select(UserGenrePreference)
            .where(UserGenrePreference.user_id == user_id)
            .order_by(UserGenrePreference.genre_id)
        )
        return list(self.db.scalars(statement).all())

    def list_artist_preferences(self, user_id: uuid.UUID) -> list[UserArtistPreference]:
        """Devuelve los artistas elegidos por el usuario en onboarding."""
        statement = (
            select(UserArtistPreference)
            .where(UserArtistPreference.user_id == user_id)
            .order_by(UserArtistPreference.artist_id)
        )
        return list(self.db.scalars(statement).all())

    def has_preferences(self, user_id: uuid.UUID) -> bool:
        """Indica si el usuario tiene al menos un género o artista configurado."""
        genre_count = int(
            self.db.scalar(
                select(func.count())
                .select_from(UserGenrePreference)
                .where(UserGenrePreference.user_id == user_id)
            )
            or 0
        )
        if genre_count > 0:
            return True
        artist_count = int(
            self.db.scalar(
                select(func.count())
                .select_from(UserArtistPreference)
                .where(UserArtistPreference.user_id == user_id)
            )
            or 0
        )
        return artist_count > 0

    def replace_preferences(
        self,
        user_id: uuid.UUID,
        *,
        genre_weights: list[tuple[int, Decimal]],
        artist_weights: list[tuple[int, Decimal]],
    ) -> None:
        """Reemplaza las preferencias del usuario de forma idempotente."""
        self.db.execute(delete(UserGenrePreference).where(UserGenrePreference.user_id == user_id))
        self.db.execute(delete(UserArtistPreference).where(UserArtistPreference.user_id == user_id))
        for genre_id, weight in genre_weights:
            self.db.add(
                UserGenrePreference(
                    user_id=user_id,
                    genre_id=genre_id,
                    initial_weight=weight,
                )
            )
        for artist_id, weight in artist_weights:
            self.db.add(
                UserArtistPreference(
                    user_id=user_id,
                    artist_id=artist_id,
                    initial_weight=weight,
                )
            )
        self.db.flush()
