"""Contratos Pydantic del módulo listening (RF-023, RF-024, RN-005, RN-006)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.catalog.schemas import ArtistOut, GenreOut, TrackOut


class ListeningEventIn(BaseModel):
    """Datos de un evento de escucha reportado por el cliente (RF-023)."""

    track_id: str = Field(min_length=1, max_length=32)
    seconds_listened: int = Field(ge=0)
    duration_s: int = Field(ge=0)
    session_id: uuid.UUID
    started_at: datetime | None = None


class ListeningEventUpdateIn(BaseModel):
    """Actualización incremental del tiempo reproducido en una escucha activa."""

    seconds_listened: int = Field(ge=0)
    duration_s: int = Field(ge=0)


class ListeningEventOut(BaseModel):
    """Evento de escucha persistido con fracción y bandera de omisión."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    track_id: str
    seconds_listened: int
    duration_s: int
    fraction_listened: float
    skipped: bool
    started_at: datetime
    session_id: uuid.UUID
    is_simulated: bool


class ListeningHistoryItem(BaseModel):
    """Elemento del historial de escucha con los metadatos de la pista."""

    id: int
    track: TrackOut
    started_at: datetime
    seconds_listened: int
    duration_s: int
    fraction_listened: float
    skipped: bool
    session_id: uuid.UUID
    is_simulated: bool


class ListeningHistoryResponse(BaseModel):
    """Historial paginado de escucha ordenado del más reciente al más antiguo."""

    items: list[ListeningHistoryItem] = Field(default_factory=list)
    total: int
    limit: int
    offset: int


class GenreSummaryItem(BaseModel):
    """Resumen ponderado por recencia de un género escuchado (RN-006)."""

    genre: GenreOut
    seconds_listened: int
    score: float
    percentage: float


class ArtistSummaryItem(BaseModel):
    """Resumen ponderado por recencia de un artista escuchado (RN-006)."""

    artist: ArtistOut
    seconds_listened: int
    score: float
    percentage: float


class ListeningSummaryResponse(BaseModel):
    """Top 5 géneros y artistas más escuchados según RN-006 (RF-024)."""

    top_genres: list[GenreSummaryItem] = Field(default_factory=list)
    top_artists: list[ArtistSummaryItem] = Field(default_factory=list)
    total_seconds: int
    total_events: int
    valid_events: int
