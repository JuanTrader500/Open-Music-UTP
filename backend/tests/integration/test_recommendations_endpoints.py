"""Pruebas de integración de onboarding y recomendaciones (RF-021, RF-025..027)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.catalog.providers.music_provider import MusicProvider
from app.catalog.providers.simulated.factory import SimulatedProviderFactory
from app.catalog.seed_importer import SEED_PLAYLISTS
from app.catalog.service import CatalogService
from app.core.config import get_settings


@pytest.fixture
def seeded_catalog(db_session, catalog_genres):
    settings = get_settings()
    service = CatalogService(
        db_session,
        settings,
        provider=MusicProvider(SimulatedProviderFactory(settings)),
    )
    for playlist_id, genre_code in SEED_PLAYLISTS.items():
        service.import_seed(playlist_id, genre_code)
    return catalog_genres


def _auth_headers(client: TestClient, email: str = "rec@utp.edu.co") -> dict[str, str]:
    client.post(
        "/api/auth/register",
        json={"email": email, "password": "Clave-segura-123", "accept_privacy": True},
    )
    token = client.post(
        "/api/auth/login",
        json={"email": email, "password": "Clave-segura-123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_recomendaciones_invitado_y_registrado_sin_datos(client: TestClient, seeded_catalog):
    guest_rec = client.get("/api/recommendations", params={"limit": 5})
    assert guest_rec.status_code == 200
    assert guest_rec.json()["type"] == "guest"
    assert len(guest_rec.json()["tracks"]) == 5

    headers = _auth_headers(client)
    fallback_rec = client.get("/api/recommendations", params={"limit": 5}, headers=headers)
    assert fallback_rec.status_code == 200
    assert fallback_rec.json()["type"] == "guest"


def test_onboarding_y_transicion_a_historial(client: TestClient, seeded_catalog):
    headers = _auth_headers(client, email="rec-flow@utp.edu.co")
    genre_ids = [
        seeded_catalog["rock"].id,
        seeded_catalog["pop"].id,
        seeded_catalog["salsa"].id,
    ]

    # Menos de 3 géneros debe fallar (RF-021)
    bad = client.put(
        "/api/recommendations/onboarding",
        json={"genre_ids": genre_ids[:2], "artist_ids": []},
        headers=headers,
    )
    assert bad.status_code == 422

    # Sin clasificar no se permite
    bad_unclass = client.put(
        "/api/recommendations/onboarding",
        json={"genre_ids": [genre_ids[0], genre_ids[1], seeded_catalog["sin_clasificar"].id]},
        headers=headers,
    )
    assert bad_unclass.status_code == 422

    artists_resp = client.get("/api/catalog/artists", params={"limit": 1})
    artist_ids = [artists_resp.json()["items"][0]["id"]]
    saved = client.put(
        "/api/recommendations/onboarding",
        json={"genre_ids": genre_ids, "artist_ids": artist_ids},
        headers=headers,
    )
    assert saved.status_code == 200
    assert saved.json()["completed"] is True
    assert len(saved.json()["artists"]) == 1

    get_onb = client.get("/api/recommendations/onboarding", headers=headers)
    assert get_onb.status_code == 200
    assert len(get_onb.json()["genres"]) == 3

    onb_rec = client.get("/api/recommendations", params={"limit": 5}, headers=headers)
    assert onb_rec.status_code == 200
    assert onb_rec.json()["type"] == "onboarding"

    # Tras escuchar una pista válida, cambia a estrategia history y la excluye
    client.post(
        "/api/listening/events",
        json={
            "track_id": "sim_rock_01",
            "seconds_listened": 200,
            "duration_s": 215,
            "session_id": str(uuid.uuid4()),
            "started_at": datetime.now(UTC).isoformat(),
        },
        headers=headers,
    )

    hist_rec = client.get("/api/recommendations", params={"limit": 5}, headers=headers)
    assert hist_rec.status_code == 200
    assert hist_rec.json()["type"] == "history"
    assert all(t["track_id"] != "sim_rock_01" for t in hist_rec.json()["tracks"])


def test_actualizar_recomendaciones_rota_y_hace_wrap_around(client: TestClient, seeded_catalog):
    first = client.get("/api/recommendations", params={"limit": 4})
    assert first.status_code == 200
    first_ids = [t["track_id"] for t in first.json()["tracks"]]
    assert len(first_ids) == 4

    second = client.get(
        "/api/recommendations",
        params={"limit": 4, "exclude_track_ids": ",".join(first_ids)},
    )
    assert second.status_code == 200
    second_ids = [t["track_id"] for t in second.json()["tracks"]]
    assert len(second_ids) == 4
    # Con 7 canciones semilla en catálogo, pide 3 restantes + 1 de respaldo sin repetir en el lote
    assert any(tid not in first_ids for tid in second_ids)
    assert len(set(second_ids)) == 4
