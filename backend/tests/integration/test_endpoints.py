"""Prueba de integración de punta a punta de la API (30 rutas) con proveedor simulado."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.catalog.providers.music_provider import MusicProvider
from app.catalog.providers.simulated.factory import SimulatedProviderFactory
from app.catalog.seed_importer import SEED_PLAYLISTS
from app.catalog.service import CatalogService
from app.core.config import get_settings


def test_flujo_completo_e2e_y_limite_unplayable(client: TestClient, db_session, catalog_genres):
    settings = get_settings()
    catalog = CatalogService(
        db_session,
        settings,
        provider=MusicProvider(SimulatedProviderFactory(settings)),
    )
    for playlist_id, genre_code in SEED_PLAYLISTS.items():
        catalog.import_seed(playlist_id, genre_code)

    email = "e2e@utp.edu.co"
    password = "Clave-segura-123"
    assert (
        client.post(
            "/api/auth/register",
            json={"email": email, "password": password, "accept_privacy": True},
        ).status_code
        == 201
    )
    token = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    search = client.get("/api/catalog/search", params={"q": "cafeteros", "limit": 10})
    assert search.status_code == 200
    track_id = search.json()["items"][0]["track_id"]

    pl = client.post("/api/playlists", json={"name": "Demo Final"}, headers=headers).json()
    assert (
        client.post(
            f"/api/playlists/{pl['id']}/tracks",
            json={"track_id": track_id},
            headers=headers,
        ).status_code
        == 201
    )
    assert client.put(f"/api/favorites/{track_id}", headers=headers).status_code == 204
    assert (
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
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/listening/events",
            json={
                "track_id": track_id,
                "seconds_listened": 150,
                "duration_s": 215,
                "session_id": str(uuid.uuid4()),
                "started_at": datetime.now(UTC).isoformat(),
            },
            headers=headers,
        ).status_code
        == 201
    )

    rec = client.get("/api/recommendations", headers=headers)
    assert rec.status_code == 200
    assert rec.json()["type"] == "history"

    exported = client.get("/api/auth/export", headers=headers)
    assert exported.status_code == 200
    body = exported.json()
    assert len(body["playlists"]) == 1
    assert len(body["favorites"]) == 1
    assert len(body["listening_events"]) == 1
    assert len(body["preferences"]["genres"]) == 3

    assert client.delete("/api/auth/account", headers=headers).status_code == 204
    assert (
        client.post("/api/auth/login", json={"email": email, "password": password}).status_code
        == 401
    )

    # Verifica límite de tasa en el endpoint público /unplayable (C-03)
    for _ in range(settings.unplayable_reports_per_minute):
        assert client.post("/api/catalog/tracks/sim_rock_03/unplayable").status_code == 204
    blocked = client.post("/api/catalog/tracks/sim_rock_03/unplayable")
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "RATE_LIMITED"
