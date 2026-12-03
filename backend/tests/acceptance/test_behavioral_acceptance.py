"""Pruebas de aceptación Given/When/Then para la Entrega Final (ESC-14 a ESC-21)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.catalog.genres import GenreResolutionContext, build_genre_resolution_chain
from app.catalog.providers.music_provider import MusicProvider
from app.catalog.providers.simulated.factory import SimulatedProviderFactory
from app.catalog.schemas import GenreOut
from app.catalog.seed_importer import SEED_PLAYLISTS
from app.catalog.service import CatalogService
from app.core.config import get_settings
from app.listening.prototype import ListeningRecord
from app.recommendations.strategies import (
    HistoryStrategy,
    OnboardingStrategy,
    PopularFallbackStrategy,
    select_recommendation_strategy,
)
from app.simulation.cli import build_parser
from app.simulation.generator import SimulationRunner, build_simulation_plan


def _seed_and_auth(client: TestClient, db_session, catalog_genres, email: str = "esc@utp.edu.co"):
    settings = get_settings()
    catalog = CatalogService(
        db_session,
        settings,
        provider=MusicProvider(SimulatedProviderFactory(settings)),
    )
    for playlist_id, genre_code in SEED_PLAYLISTS.items():
        catalog.import_seed(playlist_id, genre_code)
    assert (
        client.post(
            "/api/auth/register",
            json={"email": email, "password": "Clave-segura-123", "accept_privacy": True},
        ).status_code
        == 201
    )
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "Clave-segura-123"},
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def test_esc14_cadena_resolucion_genero():
    # Given una cadena de prioridad RF-011 y un artista con género conocido
    artist_queries = []

    def lookup_artist(artist_id: int) -> int | None:
        artist_queries.append(artist_id)
        return 2

    chain = build_genre_resolution_chain()

    # When la pista viene de una playlist semilla
    seed_res = chain.handle(
        GenreResolutionContext(
            artist_id=10,
            seed_genre_id=1,
            find_artist_genre=lookup_artist,
            unclassified_genre_id=45,
        )
    )
    # Then gana semilla y no consulta género de artista
    assert seed_res.genre_id == 1 and seed_res.source == "seed"
    assert artist_queries == []

    # When no tiene semilla pero su artista sí tiene género previo
    artist_res = chain.handle(
        GenreResolutionContext(
            artist_id=10,
            find_artist_genre=lookup_artist,
            unclassified_genre_id=45,
        )
    )
    # Then hereda el género del artista
    assert artist_res.genre_id == 2 and artist_res.source == "artist"


def test_esc15_recomendaciones_por_tipo_usuario():
    # Given un visitante invitado o un usuario sin onboarding ni historial
    assert isinstance(
        select_recommendation_strategy(
            is_authenticated=False,
            has_history=False,
            has_onboarding=False,
            exploration_share=0.30,
        ),
        PopularFallbackStrategy,
    )
    assert isinstance(
        select_recommendation_strategy(
            is_authenticated=True,
            has_history=False,
            has_onboarding=False,
            exploration_share=0.30,
        ),
        PopularFallbackStrategy,
    )
    # When tiene onboarding sin historial
    assert isinstance(
        select_recommendation_strategy(
            is_authenticated=True,
            has_history=False,
            has_onboarding=True,
            exploration_share=0.30,
        ),
        OnboardingStrategy,
    )
    # When tiene historial válido
    assert isinstance(
        select_recommendation_strategy(
            is_authenticated=True,
            has_history=True,
            has_onboarding=True,
            exploration_share=0.30,
        ),
        HistoryStrategy,
    )


def test_esc16_registro_escucha_y_omision():
    # Given una escucha de 12 s (menor a 30 s) y otra de 180 s
    skipped_rec = ListeningRecord("u1", "sim_rock_01", 12, genre="rock")
    valid_rec = ListeningRecord("u1", "sim_rock_01", 180, genre="rock")
    # Then la primera se marca omitida y la segunda no
    assert skipped_rec.is_skipped(30) is True
    assert valid_rec.is_skipped(30) is False


def test_esc19_favoritos_idempotente(client: TestClient, db_session, catalog_genres):
    token = _seed_and_auth(client, db_session, catalog_genres)
    headers = {"Authorization": f"Bearer {token}"}

    # When marca la misma canción dos veces como favorita
    assert client.put("/api/favorites/sim_rock_01", headers=headers).status_code == 204
    assert client.put("/api/favorites/sim_rock_01", headers=headers).status_code == 204

    # Then aparece una sola vez en su lista
    listing = client.get("/api/favorites", headers=headers)
    assert listing.status_code == 200
    assert [item["track_id"] for item in listing.json()["items"]] == ["sim_rock_01"]


def test_esc20_exportacion_y_borrado_completo(client: TestClient, db_session, catalog_genres):
    token = _seed_and_auth(client, db_session, catalog_genres, email="export@utp.edu.co")
    headers = {"Authorization": f"Bearer {token}"}

    # Given una playlist, un favorito, onboarding y un evento de escucha
    pl = client.post("/api/playlists", json={"name": "Favoritas"}, headers=headers).json()
    client.post(
        f"/api/playlists/{pl['id']}/tracks",
        json={"track_id": "sim_rock_01"},
        headers=headers,
    )
    client.put("/api/favorites/sim_pop_01", headers=headers)
    client.put(
        "/api/recommendations/onboarding",
        json={
            "genre_ids": [
                catalog_genres["rock"].id,
                catalog_genres["pop"].id,
                catalog_genres["salsa"].id,
            ],
            "artist_ids": [],
        },
        headers=headers,
    )
    client.post(
        "/api/listening/events",
        json={
            "track_id": "sim_rock_01",
            "seconds_listened": 120,
            "duration_s": 215,
            "session_id": str(uuid.uuid4()),
            "started_at": datetime.now(UTC).isoformat(),
        },
        headers=headers,
    )

    # When exporta sus datos
    exported = client.get("/api/auth/export", headers=headers)
    assert exported.status_code == 200
    body = exported.json()
    assert len(body["playlists"]) == 1
    assert [f["track_id"] for f in body["favorites"]] == ["sim_pop_01"]
    assert len(body["listening_events"]) == 1
    assert len(body["preferences"]["genres"]) == 3

    # When elimina la cuenta
    assert client.delete("/api/auth/account", headers=headers).status_code == 204
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_esc21_simulacion_reproducible_semilla_42(db_session, catalog_genres):
    settings = get_settings()
    catalog = CatalogService(
        db_session,
        settings,
        provider=MusicProvider(SimulatedProviderFactory(settings)),
    )
    for playlist_id, genre_code in SEED_PLAYLISTS.items():
        catalog.import_seed(playlist_id, genre_code)
    tracks = catalog.list_popular_tracks(limit=50)
    genres = [GenreOut.model_validate(g) for g in catalog_genres.values()]

    run_a = build_simulation_plan(
        seed=42, users_count=3, events_per_user=5, tracks=tracks, genres=genres
    )
    run_b = build_simulation_plan(
        seed=42, users_count=3, events_per_user=5, tracks=tracks, genres=genres
    )
    assert run_a == run_b

    args = build_parser().parse_args(["--seed", "42", "--users", "2", "--events-per-user", "3"])
    assert (args.seed, args.users, args.events_per_user) == (42, 2, 3)

    report = SimulationRunner(db_session, settings).run(
        seed=args.seed, users_count=args.users, events_per_user=args.events_per_user
    )
    assert report.users_created == 2
    assert report.events_created == 6
