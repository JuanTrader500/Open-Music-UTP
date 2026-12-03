"""Acceso a datos de canciones favoritas (RF-016).

El repositorio no hace `commit`: la transacción la controla `FavoriteService`
con `@transactional`.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.models import Artist, Genre, Track
from app.favorites.models import Favorite


class FavoriteRepository:
    """Consultas y escrituras idempotentes sobre `favorites`."""

    def __init__(self, db: Session) -> None:
        """Guarda la sesión de base de datos de la petición."""
        self.db = db

    def list_for_user(self, user_id: uuid.UUID) -> list[tuple[Track, Artist, Genre]]:
        """Devuelve las canciones favoritas del usuario con artista y género."""
        statement = (
            select(Track, Artist, Genre)
            .join(Favorite, Favorite.track_id == Track.track_id)
            .join(Artist, Artist.id == Track.artist_id)
            .join(Genre, Genre.id == Track.genre_id)
            .where(Favorite.user_id == user_id)
            .order_by(Track.title, Track.track_id)
        )
        return list(self.db.execute(statement).all())

    def get(self, user_id: uuid.UUID, track_id: str) -> Favorite | None:
        """Devuelve la relación favorito si existe."""
        return self.db.get(Favorite, (user_id, track_id))

    def add(self, user_id: uuid.UUID, track_id: str) -> bool:
        """Marca una canción como favorita de forma idempotente."""
        if self.get(user_id, track_id) is not None:
            return False
        self.db.add(Favorite(user_id=user_id, track_id=track_id))
        self.db.flush()
        return True

    def remove(self, user_id: uuid.UUID, track_id: str) -> bool:
        """Quita una canción de favoritos de forma idempotente."""
        favorite = self.get(user_id, track_id)
        if favorite is None:
            return False
        self.db.delete(favorite)
        self.db.flush()
        return True
