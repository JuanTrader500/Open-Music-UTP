"""Pruebas de integración de los 3 endpoints de escucha (RF-023, RF-024, RN-005/006)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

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


def _auth_headers(client: TestClient, email: str = "listen@utp.edu.co") -> dict[str, str]:
    client.post(
        "/api/auth/register",
        json={"email": email, "password": "Clave-segura-123", "accept_privacy": True},
    )
    token = client.post(
        "/api/auth/login",
        json={"email": email, "password": "Clave-segura-123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_registro_escucha_historial_y_resumen(client: TestClient, seeded_catalog):
    headers = _auth_headers(client)
    sid = str(uuid.uuid4())
    now = datetime.now(UTC)

    skipped = client.post(
        "/api/listening/events",
        json={
            "track_id": "sim_pop_01",
            "seconds_listened": 15,
            "duration_s": 187,
            "session_id": sid,
            "started_at": (now - timedelta(minutes=10)).isoformat(),
        },
        headers=headers,
    )
    assert skipped.status_code == 201
    assert skipped.json()["skipped"] is True

    valid = client.post(
        "/api/listening/events",
        json={
            "track_id": "sim_rock_01",
            "seconds_listened": 180,
            "duration_s": 215,
            "session_id": sid,
            "started_at": now.isoformat(),
        },
        headers=headers,
    )
    assert valid.status_code == 201
    assert valid.json()["skipped"] is False
    assert valid.json()["fraction_listened"] == pytest.approx(180 / 215, abs=0.001)

    history = client.get("/api/listening/history", headers=headers)
    assert history.status_code == 200
    assert history.json()["total"] == 2
    assert history.json()["items"][0]["track"]["track_id"] == "sim_rock_01"

    summary = client.get("/api/listening/summary", headers=headers)
    assert summary.status_code == 200
    body = summary.json()
    assert body["total_events"] == 2
    assert body["valid_events"] == 1
    assert body["total_seconds"] == 180
    assert [item["genre"]["code"] for item in body["top_genres"]] == ["rock"]


def test_escucha_rechaza_segundos_mayores_a_duracion_y_track_inexistente(
    client: TestClient, seeded_catalog
):
    headers = _auth_headers(client, email="listen-err@utp.edu.co")
    sid = str(uuid.uuid4())

    invalid = client.post(
        "/api/listening/events",
        json={
            "track_id": "sim_rock_01",
            "seconds_listened": 250,
            "duration_s": 215,
            "session_id": sid,
        },
        headers=headers,
    )
    assert invalid.status_code == 422

    missing = client.post(
        "/api/listening/events",
        json={
            "track_id": "no-existe",
            "seconds_listened": 40,
            "duration_s": 200,
            "session_id": sid,
        },
        headers=headers,
    )
    assert missing.status_code == 404


def test_actualizar_evento_escucha_incremental_y_permisos(client: TestClient, seeded_catalog):
    headers_owner = _auth_headers(client, email="listen-upd@utp.edu.co")
    headers_other = _auth_headers(client, email="listen-other@utp.edu.co")
    sid = str(uuid.uuid4())

    created = client.post(
        "/api/listening/events",
        json={
            "track_id": "sim_rock_01",
            "seconds_listened": 15,
            "duration_s": 215,
            "session_id": sid,
        },
        headers=headers_owner,
    )
    assert created.status_code == 201
    event_id = created.json()["id"]
    assert created.json()["skipped"] is True

    updated = client.put(
        f"/api/listening/events/{event_id}",
        json={"seconds_listened": 60, "duration_s": 215},
        headers=headers_owner,
    )
    assert updated.status_code == 200
    assert updated.json()["id"] == event_id
    assert updated.json()["seconds_listened"] == 60
    assert updated.json()["skipped"] is False

    history = client.get("/api/listening/history", headers=headers_owner)
    assert history.status_code == 200
    assert history.json()["total"] == 1
    assert history.json()["items"][0]["seconds_listened"] == 60

    forbidden = client.put(
        f"/api/listening/events/{event_id}",
        json={"seconds_listened": 80, "duration_s": 215},
        headers=headers_other,
    )
    assert forbidden.status_code == 404

    invalid = client.put(
        f"/api/listening/events/{event_id}",
        json={"seconds_listened": 999, "duration_s": 215},
        headers=headers_owner,
    )
    assert invalid.status_code == 422
