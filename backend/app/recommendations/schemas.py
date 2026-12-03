"""Contratos Pydantic de onboarding y recomendaciones (RF-021, RF-025 a RF-027)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.catalog.schemas import ArtistOut, GenreOut, TrackOut


class OnboardingPreferencesIn(BaseModel):
    """Selección inicial de géneros y artistas del usuario (RF-021)."""

    genre_ids: list[int] = Field(default_factory=list)
    artist_ids: list[int] = Field(default_factory=list)


class OnboardingPreferencesOut(BaseModel):
    """Preferencias guardadas del usuario tras el onboarding (RF-021)."""

    genres: list[GenreOut] = Field(default_factory=list)
    artists: list[ArtistOut] = Field(default_factory=list)
    completed: bool


class RecommendationOut(BaseModel):
    """Recomendaciones adaptadas al estado del usuario (RN-008)."""

    type: Literal["guest", "onboarding", "history"]
    tracks: list[TrackOut] = Field(default_factory=list)
    artists: list[ArtistOut] = Field(default_factory=list)
