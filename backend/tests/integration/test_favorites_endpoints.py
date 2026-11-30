"""Pruebas de integración de los 3 endpoints de favoritos (RF-016)."""

from __future__ import annotations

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


def _auth_headers(client: TestClient, email: str = "fav@utp.edu.co") -> dict[str, str]:
    client.post(
        "/api/auth/register",
        json={"email": email, "password": "Clave-segura-123", "accept_privacy": True},
    )
    token = client.post(
        "/api/auth/login",
        json={"email": email, "password": "Clave-segura-123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_favoritos_requiere_token(client: TestClient):
    assert client.get("/api/favorites").status_code == 401
    assert client.put("/api/favorites/sim_rock_01").status_code == 401
    assert client.delete("/api/favorites/sim_rock_01").status_code == 401


def test_favoritos_crud_idempotente_y_404(client: TestClient, seeded_catalog):
    headers = _auth_headers(client)

    assert client.get("/api/favorites", headers=headers).json() == {"items": [], "total": 0}
    assert client.put("/api/favorites/no-existe", headers=headers).status_code == 404

    assert client.put("/api/favorites/sim_rock_01", headers=headers).status_code == 204
    assert client.put("/api/favorites/sim_rock_01", headers=headers).status_code == 204

    listed = client.get("/api/favorites", headers=headers).json()
    assert listed["total"] == 1
    assert listed["items"][0]["track_id"] == "sim_rock_01"

    assert client.delete("/api/favorites/sim_rock_01", headers=headers).status_code == 204
    assert client.delete("/api/favorites/sim_rock_01", headers=headers).status_code == 204
    assert client.get("/api/favorites", headers=headers).json()["total"] == 0
