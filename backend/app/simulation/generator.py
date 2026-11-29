"""Generador reproducible de usuarios demo y eventos simulados (RF-028, RN-014).

Reutiliza `RegisteredCreator` (Factory Method) y `ListeningRecord.clone()`
(Prototype) para construir lotes idénticos dada la misma semilla.
"""

from __future__ import annotations

import random
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.auth.factory import RegisteredCreator
from app.auth.repository import AuthRepository
from app.catalog.genres import UNCLASSIFIED_CODE
from app.catalog.schemas import GenreOut, TrackOut
from app.catalog.service import CatalogService
from app.core.config import Settings
from app.core.exceptions import ValidationFailedError
from app.core.security import hash_password
from app.listening.prototype import ListeningRecord
from app.listening.schemas import ListeningEventIn
from app.listening.service import ListeningService
from app.recommendations.schemas import OnboardingPreferencesIn
from app.recommendations.service import RecommendationService

_BASE_SIM_REFERENCE_TIME = datetime(2026, 11, 1, 12, 0, 0, tzinfo=UTC)


@dataclass(frozen=True)
class SimulatedEventPlan:
    """Evento determinista generado a partir de un prototipo `ListeningRecord`."""

    track_id: str
    seconds_listened: int
    duration_s: int
    session_id: uuid.UUID
    started_at: datetime
    skipped: bool


@dataclass(frozen=True)
class SimulatedUserPlan:
    """Usuario demo reproducible con preferencias y eventos planificados."""

    email: str
    genre_ids: tuple[int, ...]
    events: tuple[SimulatedEventPlan, ...]


@dataclass(frozen=True)
class SimulationReport:
    """Resumen de ejecución del generador de simulación."""

    seed: int
    users_created: int
    users_reused: int
    events_created: int


def build_simulation_plan(
    *,
    seed: int,
    users_count: int,
    events_per_user: int,
    tracks: Sequence[TrackOut],
    genres: Sequence[GenreOut],
    skipped_threshold_s: int = 30,
    onboarding_min_genres: int = 3,
    onboarding_max_genres: int = 5,
    min_password_length: int = 8,
) -> list[SimulatedUserPlan]:
    """Construye un lote reproducible usando `RegisteredCreator` y `ListeningRecord.clone()`."""
    if users_count < 1:
        raise ValidationFailedError("La cantidad de usuarios debe ser al menos 1.")
    if events_per_user < 0:
        raise ValidationFailedError("La cantidad de eventos por usuario no puede ser negativa.")
    if not tracks:
        raise ValidationFailedError("Se requiere al menos una pista embebible para simular.")

    rng = random.Random(seed)
    selectable_genres = [genre.id for genre in genres if genre.code != UNCLASSIFIED_CODE]
    prototype = ListeningRecord(
        user_id="sim_proto",
        track_id=tracks[0].track_id,
        seconds_listened=120,
        genre=tracks[0].genre.code,
        artist=tracks[0].artist.name,
    )

    plan: list[SimulatedUserPlan] = []
    for idx in range(1, users_count + 1):
        email = f"sim_{seed}_{idx:03d}@sim.openmusic.utp"
        candidate = RegisteredCreator(
            email=email,
            password=f"SimClave_{seed}_{idx:03d}",
            min_password_length=min_password_length,
        ).create_user()

        chosen_genres: tuple[int, ...] = ()
        if len(selectable_genres) >= onboarding_min_genres:
            k = rng.randint(
                onboarding_min_genres,
                min(onboarding_max_genres, len(selectable_genres)),
            )
            chosen_genres = tuple(rng.sample(selectable_genres, k))

        session_id = uuid.UUID(int=rng.getrandbits(128), version=4)
        events: list[SimulatedEventPlan] = []
        for ev_idx in range(events_per_user):
            track = rng.choice(tracks)
            duration_s = max(1, track.duration_s)
            is_skip_case = rng.random() < 0.25
            if is_skip_case and skipped_threshold_s > 1:
                seconds = rng.randint(1, min(duration_s, skipped_threshold_s - 1))
            else:
                low = min(duration_s, skipped_threshold_s)
                seconds = rng.randint(low, duration_s)

            cloned = prototype.clone(
                user_id=candidate.email,
                track_id=track.track_id,
                seconds_listened=seconds,
                genre=track.genre.code,
                artist=track.artist.name,
            )
            days_ago = rng.randint(0, 21)
            minutes_offset = rng.randint(0, 600) + ev_idx
            started_at = _BASE_SIM_REFERENCE_TIME - timedelta(
                days=days_ago,
                minutes=minutes_offset,
            )
            events.append(
                SimulatedEventPlan(
                    track_id=cloned.track_id,
                    seconds_listened=cloned.seconds_listened,
                    duration_s=duration_s,
                    session_id=session_id,
                    started_at=started_at,
                    skipped=cloned.is_skipped(skipped_threshold_s),
                )
            )
        plan.append(
            SimulatedUserPlan(
                email=candidate.email,
                genre_ids=chosen_genres,
                events=tuple(events),
            )
        )
    return plan


class SimulationRunner:
    """Persiste un lote reproducible de simulación en la base de datos."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.auth_repo = AuthRepository(db)
        self.catalog = CatalogService(db, settings)
        self.listening = ListeningService(db, settings, catalog=self.catalog)
        self.recommendations = RecommendationService(
            db, settings, catalog=self.catalog, listening=self.listening
        )

    def run(
        self,
        *,
        seed: int = 42,
        users_count: int = 20,
        events_per_user: int = 10,
    ) -> SimulationReport:
        """Genera y persiste usuarios simulados, onboarding y escuchas marcadas."""
        tracks = self.catalog.list_popular_tracks(limit=200)
        genres = self.catalog.list_genres()
        plans = build_simulation_plan(
            seed=seed,
            users_count=users_count,
            events_per_user=events_per_user,
            tracks=tracks,
            genres=genres,
            skipped_threshold_s=self.settings.skipped_threshold_s,
            onboarding_min_genres=self.settings.onboarding_min_genres,
            onboarding_max_genres=self.settings.onboarding_max_genres,
            min_password_length=self.settings.password_min_length,
        )

        users_created = 0
        users_reused = 0
        events_created = 0
        sim_password_hash = hash_password(f"SimDemo-{seed}-Clave")

        for user_plan in plans:
            user = self.auth_repo.get_by_email(user_plan.email)
            if user is None:
                user = self.auth_repo.create(
                    email=user_plan.email,
                    password_hash=sim_password_hash,
                    is_simulated=True,
                )
                self.db.commit()
                users_created += 1
            else:
                users_reused += 1

            if user_plan.genre_ids:
                self.recommendations.save_onboarding(
                    user,
                    OnboardingPreferencesIn(
                        genre_ids=list(user_plan.genre_ids),
                        artist_ids=[],
                    ),
                )

            for ev in user_plan.events:
                self.listening.record_event(
                    user,
                    ListeningEventIn(
                        track_id=ev.track_id,
                        seconds_listened=ev.seconds_listened,
                        duration_s=ev.duration_s,
                        session_id=ev.session_id,
                        started_at=ev.started_at,
                    ),
                    is_simulated=True,
                )
                events_created += 1

        return SimulationReport(
            seed=seed,
            users_created=users_created,
            users_reused=users_reused,
            events_created=events_created,
        )
