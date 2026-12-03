"""Pruebas unitarias de los patrones de comportamiento y simulación (sin BD)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.catalog.genres import (
    ArtistGenreHandler,
    ExistingSeedGenreHandler,
    GenreResolutionContext,
    SeedGenreHandler,
    UnclassifiedFallbackHandler,
    YouTubeCategoryGenreHandler,
    build_genre_resolution_chain,
)
from app.catalog.schemas import ArtistOut, GenreOut, TrackOut
from app.recommendations.strategies import (
    HistoryStrategy,
    OnboardingStrategy,
    PopularFallbackStrategy,
    RecommendationContext,
    select_recommendation_strategy,
)
from app.simulation.generator import build_simulation_plan


def _track(
    track_id: str,
    *,
    genre_id: int = 1,
    genre_code: str = "rock",
    artist_id: int = 1,
    artist_name: str = "Artista 1",
    views: int = 1000,
) -> TrackOut:
    return TrackOut(
        track_id=track_id,
        title=f"Canción {track_id}",
        artist=ArtistOut(id=artist_id, name=artist_name),
        genre=GenreOut(id=genre_id, code=genre_code, name=genre_code.title()),
        duration_s=200,
        view_count=views,
        like_count=100,
        thumbnail_url=f"https://example.com/{track_id}.jpg",
        is_embeddable=True,
    )


class _FakeCatalog:
    """Doble de prueba para probar estrategias sin base de datos."""

    def __init__(self, tracks: list[TrackOut]) -> None:
        self.tracks = tracks

    def list_popular_tracks(self, *, limit: int, exclude_track_ids=()):
        excluded = set(exclude_track_ids)
        return [
            t
            for t in sorted(self.tracks, key=lambda item: -item.view_count)
            if t.track_id not in excluded
        ][:limit]

    def list_popular_tracks_by_genres(self, *, genre_ids, limit: int, exclude_track_ids=()):
        allowed = set(genre_ids)
        excluded = set(exclude_track_ids)
        return [
            t
            for t in sorted(self.tracks, key=lambda item: -item.view_count)
            if t.genre.id in allowed and t.track_id not in excluded
        ][:limit]

    def list_popular_artists(self, *, limit: int):
        seen: dict[int, ArtistOut] = {}
        for t in sorted(self.tracks, key=lambda item: -item.view_count):
            seen.setdefault(t.artist.id, t.artist)
        return list(seen.values())[:limit]

    def list_popular_artists_by_genres(self, *, genre_ids, limit: int, exclude_artist_ids=()):
        allowed = set(genre_ids)
        excluded = set(exclude_artist_ids)
        seen: dict[int, ArtistOut] = {}
        for t in sorted(self.tracks, key=lambda item: -item.view_count):
            if t.genre.id in allowed and t.artist.id not in excluded:
                seen.setdefault(t.artist.id, t.artist)
        return list(seen.values())[:limit]


# ---------------------- Chain of Responsibility (ESC-14) ----------------------
def test_cadena_corta_sin_consultar_artista_si_hay_semilla():
    calls = {"artist": 0, "unclassified": 0}

    def fake_artist(_artist_id: int) -> int | None:
        calls["artist"] += 1
        return 2

    def fake_unclassified() -> int:
        calls["unclassified"] += 1
        return 45

    chain = build_genre_resolution_chain()
    result = chain.handle(
        GenreResolutionContext(
            artist_id=7,
            seed_genre_id=1,
            find_artist_genre=fake_artist,
            find_unclassified_genre_id=fake_unclassified,
        )
    )

    assert result.genre_id == 1
    assert result.source == "seed"
    assert calls["artist"] == 0
    assert calls["unclassified"] == 0


def test_cadena_conserva_semilla_existente_sin_consultar_artista():
    calls = {"artist": 0}

    def fake_artist(_artist_id: int) -> int | None:
        calls["artist"] += 1
        return 3

    chain = build_genre_resolution_chain()
    result = chain.handle(
        GenreResolutionContext(
            artist_id=7,
            existing_genre_id=1,
            existing_genre_source="seed",
            find_artist_genre=fake_artist,
            unclassified_genre_id=45,
        )
    )

    assert result.genre_id == 1
    assert result.source == "seed"
    assert calls["artist"] == 0


def test_cadena_eslabones_individuales_en_orden():
    chain = SeedGenreHandler()
    (
        chain.set_next(ExistingSeedGenreHandler())
        .set_next(ArtistGenreHandler())
        .set_next(YouTubeCategoryGenreHandler())
        .set_next(UnclassifiedFallbackHandler())
    )

    by_artist = chain.handle(
        GenreResolutionContext(
            artist_id=9,
            find_artist_genre=lambda _aid: 2,
            existing_genre_id=10,
            existing_genre_source="youtube_category",
            unclassified_genre_id=45,
        )
    )
    assert by_artist.genre_id == 2 and by_artist.source == "artist"

    by_cat = chain.handle(
        GenreResolutionContext(
            artist_id=9,
            find_artist_genre=lambda _aid: None,
            existing_genre_id=10,
            existing_genre_source="youtube_category",
            unclassified_genre_id=45,
        )
    )
    assert by_cat.genre_id == 10 and by_cat.source == "youtube_category"

    fallback = chain.handle(
        GenreResolutionContext(
            artist_id=9,
            find_artist_genre=lambda _aid: None,
            find_unclassified_genre_id=lambda: 45,
        )
    )
    assert fallback.genre_id == 45 and fallback.source == "unclassified"


# ---------------------------- Strategy (ESC-15) -------------------------------
def test_selector_de_estrategias_cubre_todos_los_casos_rn008():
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
    assert isinstance(
        select_recommendation_strategy(
            is_authenticated=True,
            has_history=False,
            has_onboarding=True,
            exploration_share=0.30,
        ),
        OnboardingStrategy,
    )
    assert isinstance(
        select_recommendation_strategy(
            is_authenticated=True,
            has_history=True,
            has_onboarding=True,
            exploration_share=0.30,
        ),
        HistoryStrategy,
    )


def test_history_strategy_reparte_70_15_15_y_excluye_escuchadas():
    catalog = _FakeCatalog(
        [
            _track("r0", genre_id=1, genre_code="rock", artist_id=1, views=9000),
            *[
                _track(f"r{i}", genre_id=1, genre_code="rock", artist_id=2, views=5000 - i)
                for i in range(1, 16)
            ],
            *[
                _track(f"p{i}", genre_id=2, genre_code="pop", artist_id=3, views=4000 - i)
                for i in range(1, 6)
            ],
            *[
                _track(f"s{i}", genre_id=3, genre_code="salsa", artist_id=4, views=3000 - i)
                for i in range(1, 6)
            ],
        ]
    )
    strategy = HistoryStrategy(exploration_share=0.30)
    out = strategy.recommend(
        RecommendationContext(
            limit=20,
            catalog=catalog,
            genre_scores={1: 1000.0, 2: 500.0, 3: 300.0},
            listened_track_ids=["r0"],
            listened_artist_ids=[1],
        )
    )

    assert out.type == "history"
    assert len(out.tracks) == 20
    assert all(t.track_id != "r0" for t in out.tracks)
    by_genre = {gid: sum(1 for t in out.tracks if t.genre.id == gid) for gid in (1, 2, 3)}
    assert by_genre == {1: 14, 2: 3, 3: 3}
    assert all(a.id != 1 for a in out.artists)


# -------------------------- Simulación (RF-028 / RN-014) ----------------------
def test_simulacion_con_misma_semilla_es_100_por_ciento_reproducible():
    tracks = [
        _track("t1", genre_id=1, genre_code="rock", views=100),
        _track("t2", genre_id=2, genre_code="pop", views=200),
        _track("t3", genre_id=3, genre_code="salsa", views=300),
    ]
    genres = [
        GenreOut(id=1, code="rock", name="Rock"),
        GenreOut(id=2, code="pop", name="Pop"),
        GenreOut(id=3, code="salsa", name="Salsa"),
        GenreOut(id=4, code="jazz", name="Jazz"),
    ]

    first = build_simulation_plan(
        seed=42,
        users_count=5,
        events_per_user=4,
        tracks=tracks,
        genres=genres,
    )
    second = build_simulation_plan(
        seed=42,
        users_count=5,
        events_per_user=4,
        tracks=tracks,
        genres=genres,
    )

    assert first == second
    assert len(first) == 5
    assert all(len(u.events) == 4 for u in first)
    assert all(3 <= len(u.genre_ids) <= 5 for u in first)
    # Verifica consistencia con recencia (fechas anteriores o iguales a referencia)
    assert first[0].events[0].started_at <= datetime(2026, 11, 2, tzinfo=UTC)
    assert first[0].events[0].started_at >= datetime(2026, 10, 1, tzinfo=UTC) - timedelta(days=5)
