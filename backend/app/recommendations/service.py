"""Fachada de onboarding y recomendaciones por reglas (RF-021, RF-025 a RF-027)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.auth.models import User
from app.catalog.genres import UNCLASSIFIED_CODE
from app.catalog.service import CatalogService
from app.core.config import Settings
from app.core.exceptions import ValidationFailedError
from app.core.transactions import transactional
from app.listening.service import ListeningService
from app.recommendations.repository import RecommendationRepository
from app.recommendations.schemas import (
    OnboardingPreferencesIn,
    OnboardingPreferencesOut,
    RecommendationOut,
)
from app.recommendations.strategies import (
    RecommendationContext,
    select_recommendation_strategy,
)


def _dedupe_positive_ints(values: list[int]) -> list[int]:
    """Deduplica enteros preservando el orden original."""
    seen: set[int] = set()
    result: list[int] = []
    for item in values:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


class RecommendationService:
    """Única puerta de entrada del módulo `recommendations`."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        *,
        repository: RecommendationRepository | None = None,
        catalog: CatalogService | None = None,
        listening: ListeningService | None = None,
    ) -> None:
        """Recibe la sesión, configuración y dependencias inyectables."""
        self.db = db
        self.settings = settings
        self.repository = repository or RecommendationRepository(db)
        self.catalog = catalog or CatalogService(db, settings)
        self.listening = listening or ListeningService(db, settings, catalog=self.catalog)

    def get_onboarding(self, user: User) -> OnboardingPreferencesOut:
        """Devuelve las preferencias guardadas en el onboarding (RF-021)."""
        genre_prefs = self.repository.list_genre_preferences(user.id)
        artist_prefs = self.repository.list_artist_preferences(user.id)
        genres = self.catalog.get_genres_by_ids([pref.genre_id for pref in genre_prefs])
        artists = self.catalog.get_artists_by_ids([pref.artist_id for pref in artist_prefs])
        return OnboardingPreferencesOut(
            genres=genres,
            artists=artists,
            completed=bool(genres),
        )

    @transactional
    def save_onboarding(
        self,
        user: User,
        data: OnboardingPreferencesIn,
    ) -> OnboardingPreferencesOut:
        """Guarda entre `min` y `max` géneros y artistas opcionales con pesos RN-007."""
        genre_ids = _dedupe_positive_ints(data.genre_ids)
        artist_ids = _dedupe_positive_ints(data.artist_ids)

        min_g = self.settings.onboarding_min_genres
        max_g = self.settings.onboarding_max_genres
        if not (min_g <= len(genre_ids) <= max_g):
            raise ValidationFailedError(f"Debes seleccionar entre {min_g} y {max_g} géneros.")

        genres = self.catalog.get_genres_by_ids(genre_ids)
        found_genre_ids = {genre.id for genre in genres}
        if len(found_genre_ids) != len(genre_ids):
            raise ValidationFailedError("Uno o más géneros seleccionados no existen.")
        if any(genre.code == UNCLASSIFIED_CODE for genre in genres):
            raise ValidationFailedError("No se puede elegir 'sin clasificar' en el onboarding.")

        artists = self.catalog.get_artists_by_ids(artist_ids)
        if len(artists) != len(artist_ids):
            raise ValidationFailedError("Uno o más artistas seleccionados no existen.")

        genre_weight = Decimal(f"{self.settings.genre_initial_weight_min:.2f}")
        artist_weight = Decimal(f"{self.settings.artist_initial_weight_min:.2f}")
        self.repository.replace_preferences(
            user.id,
            genre_weights=[(genre_id, genre_weight) for genre_id in genre_ids],
            artist_weights=[(artist_id, artist_weight) for artist_id in artist_ids],
        )

        genre_map = {genre.id: genre for genre in genres}
        artist_map = {artist.id: artist for artist in artists}
        return OnboardingPreferencesOut(
            genres=[genre_map[genre_id] for genre_id in genre_ids],
            artists=[artist_map[artist_id] for artist_id in artist_ids],
            completed=True,
        )

    def recommend(
        self,
        user: User | None,
        *,
        limit: int | None = None,
        exclude_track_ids: list[str] | None = None,
        now: datetime | None = None,
    ) -> RecommendationOut:
        """Genera recomendaciones seleccionando la estrategia según RN-008."""
        effective_limit = self.settings.recommendations_list_size if limit is None else limit
        if effective_limit < 1 or effective_limit > self.settings.recommendations_list_size:
            raise ValidationFailedError(
                f"El límite debe estar entre 1 y {self.settings.recommendations_list_size}."
            )
        refresh_excluded = [
            tid.strip() for tid in (exclude_track_ids or []) if tid and tid.strip()
        ][:200]

        if user is None:
            strategy = select_recommendation_strategy(
                is_authenticated=False,
                has_history=False,
                has_onboarding=False,
                exploration_share=self.settings.exploration_share,
            )
            return strategy.recommend(
                RecommendationContext(
                    limit=effective_limit,
                    catalog=self.catalog,
                    refresh_exclude_track_ids=refresh_excluded,
                )
            )

        has_history = self.listening.has_valid_history(user.id)
        genre_prefs = self.repository.list_genre_preferences(user.id)
        artist_prefs = self.repository.list_artist_preferences(user.id)
        has_onboarding = bool(genre_prefs or artist_prefs)

        total_minutes = self.listening.total_valid_minutes(user.id) if has_history else 0.0
        decay_factor = 0.5 ** (total_minutes / self.settings.preference_halving_minutes)

        genre_scores: dict[int, float] = {}
        for pref in genre_prefs:
            virtual_seconds = float(pref.initial_weight) * 60.0 * decay_factor
            genre_scores[pref.genre_id] = genre_scores.get(pref.genre_id, 0.0) + virtual_seconds

        if artist_prefs:
            artist_genre_map = self.catalog.get_artist_genre_map(
                [pref.artist_id for pref in artist_prefs]
            )
            unclassified_genres = {
                genre.id for genre in self.catalog.list_genres() if genre.code == UNCLASSIFIED_CODE
            }
            for pref in artist_prefs:
                mapped_genre_id = artist_genre_map.get(pref.artist_id)
                if mapped_genre_id is None or mapped_genre_id in unclassified_genres:
                    continue
                virtual_seconds = float(pref.initial_weight) * 60.0 * decay_factor
                genre_scores[mapped_genre_id] = (
                    genre_scores.get(mapped_genre_id, 0.0) + virtual_seconds
                )

        if has_history:
            listening_scores = self.listening.get_genre_scores_for_recommendations(user.id, now=now)
            for genre_id, score in listening_scores.items():
                genre_scores[genre_id] = genre_scores.get(genre_id, 0.0) + score

        strategy = select_recommendation_strategy(
            is_authenticated=True,
            has_history=has_history,
            has_onboarding=has_onboarding,
            exploration_share=self.settings.exploration_share,
        )
        context = RecommendationContext(
            limit=effective_limit,
            catalog=self.catalog,
            genre_scores=genre_scores,
            preferred_artist_ids=[pref.artist_id for pref in artist_prefs],
            listened_track_ids=self.listening.get_listened_track_ids(user.id)
            if has_history
            else [],
            listened_artist_ids=self.listening.get_listened_artist_ids(user.id)
            if has_history
            else [],
            refresh_exclude_track_ids=refresh_excluded,
        )
        return strategy.recommend(context)

    def export_preferences(self, user: User) -> dict[str, list[dict[str, Any]]]:
        """Devuelve preferencias de géneros y artistas para exportación (RF-022)."""
        genre_prefs = self.repository.list_genre_preferences(user.id)
        artist_prefs = self.repository.list_artist_preferences(user.id)
        genre_map = {
            genre.id: genre
            for genre in self.catalog.get_genres_by_ids([pref.genre_id for pref in genre_prefs])
        }
        artist_map = {
            artist.id: artist
            for artist in self.catalog.get_artists_by_ids([pref.artist_id for pref in artist_prefs])
        }
        return {
            "genres": [
                {
                    **genre_map[pref.genre_id].model_dump(),
                    "initial_weight": float(pref.initial_weight),
                }
                for pref in genre_prefs
                if pref.genre_id in genre_map
            ],
            "artists": [
                {
                    **artist_map[pref.artist_id].model_dump(),
                    "initial_weight": float(pref.initial_weight),
                }
                for pref in artist_prefs
                if pref.artist_id in artist_map
            ],
        }
