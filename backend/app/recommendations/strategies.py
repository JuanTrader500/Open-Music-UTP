"""Estrategias de recomendación por reglas estáticas (RF-025 a RF-027, RN-006 a RN-009).

Implementa el patrón de comportamiento **Strategy** (con plantilla común en
`RecommendationStrategy.recommend`):
- `PopularFallbackStrategy` (`guest`): más vistas del catálogo embebible.
- `OnboardingStrategy` (`onboarding`): preferencias iniciales sin historial.
- `HistoryStrategy` (`history`): puntaje RN-006 + preferencias con decaimiento RN-007
  y reparto 70 % género principal / 30 % exploración (15 % + 15 % entre géneros 2 y 3).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from app.catalog.schemas import ArtistOut, TrackOut
from app.catalog.service import CatalogService
from app.recommendations.schemas import RecommendationOut


@dataclass(frozen=True)
class RecommendationContext:
    """Datos preparados por `RecommendationService` para ejecutar una estrategia."""

    limit: int
    catalog: CatalogService
    genre_scores: dict[int, float] = field(default_factory=dict)
    preferred_artist_ids: list[int] = field(default_factory=list)
    listened_track_ids: list[str] = field(default_factory=list)
    listened_artist_ids: list[int] = field(default_factory=list)
    refresh_exclude_track_ids: list[str] = field(default_factory=list)


def _dedupe_strs(values: Sequence[str]) -> list[str]:
    """Elimina cadenas repetidas preservando el orden."""
    seen: set[str] = set()
    result: list[str] = []
    for item in values:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def _ranked_genre_ids(genre_scores: dict[int, float]) -> list[int]:
    """Ordena los géneros de mayor a menor puntaje."""
    return [
        genre_id
        for genre_id, score in sorted(genre_scores.items(), key=lambda item: (-item[1], item[0]))
        if score > 0
    ]


def _dedupe_tracks(tracks: list[TrackOut], limit: int) -> list[TrackOut]:
    """Conserva el orden eliminando pistas duplicadas hasta `limit`."""
    seen: set[str] = set()
    unique: list[TrackOut] = []
    for track in tracks:
        if track.track_id in seen:
            continue
        seen.add(track.track_id)
        unique.append(track)
        if len(unique) >= limit:
            break
    return unique


def _dedupe_artists(artists: list[ArtistOut], limit: int) -> list[ArtistOut]:
    """Conserva el orden eliminando artistas duplicados hasta `limit`."""
    seen: set[int] = set()
    unique: list[ArtistOut] = []
    for artist in artists:
        if artist.id in seen:
            continue
        seen.add(artist.id)
        unique.append(artist)
        if len(unique) >= limit:
            break
    return unique


def _fill_by_genres_and_popular(
    context: RecommendationContext,
    collected: list[TrackOut],
    ranked_genres: list[int],
    excluded_ids: list[str],
) -> None:
    """Completa hasta `context.limit` primero por géneros elegibles y luego populares."""
    running_excluded = list(excluded_ids)
    if len(collected) < context.limit and ranked_genres:
        by_genre = context.catalog.list_popular_tracks_by_genres(
            genre_ids=ranked_genres,
            limit=context.limit - len(collected),
            exclude_track_ids=running_excluded,
        )
        collected.extend(by_genre)
        running_excluded = _dedupe_strs([*running_excluded, *(t.track_id for t in by_genre)])

    if len(collected) < context.limit:
        popular = context.catalog.list_popular_tracks(
            limit=context.limit - len(collected),
            exclude_track_ids=running_excluded,
        )
        collected.extend(popular)


class RecommendationStrategy(ABC):
    """Estrategia base con esqueleto común de ensamblado y deduplicación."""

    strategy_type: Literal["guest", "onboarding", "history"]

    def recommend(self, context: RecommendationContext) -> RecommendationOut:
        """Ejecuta el algoritmo seleccionado y normaliza el contrato de salida."""
        tracks = _dedupe_tracks(self._select_tracks(context), context.limit)
        artists = _dedupe_artists(self._select_artists(context), min(context.limit, 10))
        return RecommendationOut(
            type=self.strategy_type,
            tracks=tracks,
            artists=artists,
        )

    @abstractmethod
    def _select_tracks(self, context: RecommendationContext) -> list[TrackOut]:
        """Selecciona canciones candidatas para la estrategia."""

    @abstractmethod
    def _select_artists(self, context: RecommendationContext) -> list[ArtistOut]:
        """Selecciona artistas candidatos para la estrategia."""


class PopularFallbackStrategy(RecommendationStrategy):
    """Para invitados (RF-027) y usuarios registrados sin preferencias ni historial (D-25)."""

    strategy_type = "guest"

    def _select_tracks(self, context: RecommendationContext) -> list[TrackOut]:
        hard_excluded = list(context.listened_track_ids)
        refresh_excluded = _dedupe_strs([*hard_excluded, *context.refresh_exclude_track_ids])
        tracks = context.catalog.list_popular_tracks(
            limit=context.limit,
            exclude_track_ids=refresh_excluded,
        )
        if len(tracks) < context.limit and context.refresh_exclude_track_ids:
            wrap_excluded = _dedupe_strs([*hard_excluded, *(t.track_id for t in tracks)])
            tracks.extend(
                context.catalog.list_popular_tracks(
                    limit=context.limit - len(tracks),
                    exclude_track_ids=wrap_excluded,
                )
            )
        return tracks

    def _select_artists(self, context: RecommendationContext) -> list[ArtistOut]:
        return context.catalog.list_popular_artists(limit=min(context.limit, 10))


class OnboardingStrategy(RecommendationStrategy):
    """Para usuarios registrados con onboarding y sin historial de escucha (RF-025)."""

    strategy_type = "onboarding"

    def _select_tracks(self, context: RecommendationContext) -> list[TrackOut]:
        ranked_genres = _ranked_genre_ids(context.genre_scores)
        refresh_excluded = _dedupe_strs(context.refresh_exclude_track_ids)
        collected: list[TrackOut] = []
        _fill_by_genres_and_popular(context, collected, ranked_genres, refresh_excluded)
        if len(collected) < context.limit and refresh_excluded:
            picked = [track.track_id for track in collected]
            _fill_by_genres_and_popular(context, collected, ranked_genres, picked)
        return collected

    def _select_artists(self, context: RecommendationContext) -> list[ArtistOut]:
        ranked_genres = _ranked_genre_ids(context.genre_scores)
        artists = context.catalog.list_popular_artists_by_genres(
            genre_ids=ranked_genres,
            limit=min(context.limit, 10),
        )
        if not artists:
            return context.catalog.list_popular_artists(limit=min(context.limit, 10))
        return artists


class HistoryStrategy(RecommendationStrategy):
    """Para usuarios con historial válido de escucha (RF-026, RN-006, RN-007)."""

    strategy_type = "history"

    def __init__(self, *, exploration_share: float = 0.30) -> None:
        self.exploration_share = exploration_share

    def _quotas(self, limit: int, num_genres: int) -> list[int]:
        """Calcula los cupos para género 1 y exploración entre géneros 2 y 3 (D-26)."""
        if num_genres <= 0 or limit <= 0:
            return []
        if num_genres == 1:
            return [limit]
        primary = max(1, round(limit * (1.0 - self.exploration_share)))
        remaining = max(0, limit - primary)
        if num_genres == 2:
            return [primary, remaining]
        second = (remaining + 1) // 2
        third = remaining - second
        return [primary, second, third]

    def _select_tracks(self, context: RecommendationContext) -> list[TrackOut]:
        ranked_genres = _ranked_genre_ids(context.genre_scores)
        hard_excluded = list(context.listened_track_ids)
        excluded_ids = _dedupe_strs([*hard_excluded, *context.refresh_exclude_track_ids])
        collected: list[TrackOut] = []

        target_genres = ranked_genres[:3]
        for genre_id, quota in zip(
            target_genres,
            self._quotas(context.limit, len(target_genres)),
            strict=True,
        ):
            if quota <= 0:
                continue
            batch = context.catalog.list_popular_tracks_by_genres(
                genre_ids=[genre_id],
                limit=quota,
                exclude_track_ids=excluded_ids,
            )
            collected.extend(batch)
            excluded_ids = _dedupe_strs([*excluded_ids, *(track.track_id for track in batch)])

        _fill_by_genres_and_popular(context, collected, ranked_genres, excluded_ids)
        if len(collected) < context.limit and context.refresh_exclude_track_ids:
            wrap_excluded = _dedupe_strs([*hard_excluded, *(track.track_id for track in collected)])
            _fill_by_genres_and_popular(context, collected, ranked_genres, wrap_excluded)
        return collected

    def _select_artists(self, context: RecommendationContext) -> list[ArtistOut]:
        ranked_genres = _ranked_genre_ids(context.genre_scores)
        if not ranked_genres:
            return context.catalog.list_popular_artists(limit=min(context.limit, 10))
        artists = context.catalog.list_popular_artists_by_genres(
            genre_ids=[ranked_genres[0]],
            limit=min(context.limit, 10),
            exclude_artist_ids=context.listened_artist_ids,
        )
        if not artists and len(ranked_genres) > 1:
            artists = context.catalog.list_popular_artists_by_genres(
                genre_ids=ranked_genres[1:],
                limit=min(context.limit, 10),
                exclude_artist_ids=context.listened_artist_ids,
            )
        return artists


def select_recommendation_strategy(
    *,
    is_authenticated: bool,
    has_history: bool,
    has_onboarding: bool,
    exploration_share: float,
) -> RecommendationStrategy:
    """Elige la estrategia concreta según el estado del usuario (RN-008, D-25)."""
    if not is_authenticated:
        return PopularFallbackStrategy()
    if has_history:
        return HistoryStrategy(exploration_share=exploration_share)
    if has_onboarding:
        return OnboardingStrategy()
    return PopularFallbackStrategy()
