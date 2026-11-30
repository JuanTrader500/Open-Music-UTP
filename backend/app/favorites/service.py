"""Fachada y reglas de negocio de favoritos (RF-016).

No requiere patrón de comportamiento: es una operación asociativa idempotente
sobre `(user_id, track_id)` sin estados complejos ni múltiples algoritmos.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.auth.models import User
from app.catalog.schemas import ArtistOut, GenreOut, TrackOut
from app.catalog.service import CatalogService
from app.core.config import Settings
from app.core.exceptions import ValidationFailedError
from app.core.transactions import transactional
from app.favorites.repository import FavoriteRepository
from app.favorites.schemas import FavoriteListResponse


class FavoriteService:
    """Única puerta de entrada del módulo `favorites`."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        *,
        repository: FavoriteRepository | None = None,
        catalog: CatalogService | None = None,
    ) -> None:
        """Recibe la sesión, configuración y dependencias inyectables."""
        self.db = db
        self.settings = settings
        self.repository = repository or FavoriteRepository(db)
        self.catalog = catalog or CatalogService(db, settings)

    def list_favorites(self, user: User) -> FavoriteListResponse:
        """Lista las canciones favoritas del usuario autenticado (RF-016)."""
        rows = self.repository.list_for_user(user.id)
        items = [
            TrackOut(
                track_id=track.track_id,
                title=track.title,
                artist=ArtistOut.model_validate(artist),
                genre=GenreOut.model_validate(genre),
                duration_s=track.duration_s,
                view_count=track.view_count,
                like_count=track.like_count,
                thumbnail_url=track.thumbnail_url,
                is_embeddable=track.is_embeddable,
            )
            for track, artist, genre in rows
        ]
        return FavoriteListResponse(items=items, total=len(items))

    @transactional
    def add_favorite(self, user: User, track_id: str) -> None:
        """Marca una pista existente como favorita de forma idempotente."""
        cleaned = track_id.strip()
        if not cleaned:
            raise ValidationFailedError("El identificador de la pista es obligatorio.")
        self.catalog.get_track(cleaned)
        self.repository.add(user.id, cleaned)

    @transactional
    def remove_favorite(self, user: User, track_id: str) -> None:
        """Desmarca una pista de favoritos de forma idempotente."""
        cleaned = track_id.strip()
        if not cleaned:
            raise ValidationFailedError("El identificador de la pista es obligatorio.")
        self.repository.remove(user.id, cleaned)
