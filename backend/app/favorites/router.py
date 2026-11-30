"""Endpoints REST de favoritos (RF-016)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.favorites.schemas import FavoriteListResponse
from app.favorites.service import FavoriteService

router = APIRouter(prefix="/favorites", tags=["favorites"])


def _service(db: Session, settings: Settings) -> FavoriteService:
    """Construye el servicio de favoritos con las dependencias de la petición."""
    return FavoriteService(db, settings)


@router.get(
    "",
    response_model=FavoriteListResponse,
    summary="Listar favoritos",
)
def list_favorites(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FavoriteListResponse:
    """Devuelve las canciones marcadas como favoritas por el usuario (RF-016)."""
    return _service(db, settings).list_favorites(user)


@router.put(
    "/{track_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Marcar canción como favorita",
)
def add_favorite(
    track_id: str = Path(..., min_length=1, max_length=32),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Agrega una canción a favoritos de forma idempotente (RF-016)."""
    _service(db, settings).add_favorite(user, track_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{track_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Quitar canción de favoritos",
)
def remove_favorite(
    track_id: str = Path(..., min_length=1, max_length=32),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Elimina una canción de favoritos de forma idempotente (RF-016)."""
    _service(db, settings).remove_favorite(user, track_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
