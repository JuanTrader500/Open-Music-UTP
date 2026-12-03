"""Contratos Pydantic del módulo favorites (RF-016)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.catalog.schemas import TrackOut


class FavoriteListResponse(BaseModel):
    """Listado de canciones favoritas del usuario autenticado."""

    items: list[TrackOut] = Field(default_factory=list)
    total: int
