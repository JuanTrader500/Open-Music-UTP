"""Pruebas unitarias de reglas de escucha, recencia y recomendaciones (RN-005..009)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.listening.prototype import ListeningRecord
from app.listening.service import compute_fraction_listened, compute_recency_score
from app.recommendations.strategies import (
    HistoryStrategy,
    OnboardingStrategy,
    PopularFallbackStrategy,
    select_recommendation_strategy,
)


def test_fraccion_escuchada_y_borde_cero():
    assert compute_fraction_listened(95, 200) == Decimal("0.4750")
    assert compute_fraction_listened(0, 0) == Decimal("0.0000")
    assert compute_fraction_listened(300, 200) == Decimal("1.0000")


def test_puntaje_de_generos_aplica_decaimiento_por_recencia_rn006():
    now = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
    hoy = compute_recency_score(100, now, now=now, half_life_days=14)
    hace_14_dias = compute_recency_score(
        100,
        now - timedelta(days=14),
        now=now,
        half_life_days=14,
    )
    hace_28_dias = compute_recency_score(
        100,
        now - timedelta(days=28),
        now=now,
        half_life_days=14,
    )

    assert hoy == pytest.approx(100.0)
    assert hace_14_dias == pytest.approx(50.0)
    assert hace_28_dias == pytest.approx(25.0)


def test_umbral_pista_omitida_rn005():
    assert ListeningRecord("u1", "t1", 29).is_skipped(30) is True
    assert ListeningRecord("u1", "t1", 30).is_skipped(30) is False


def test_tipo_de_recomendacion_rn008_y_cuotas_rf026():
    guest = select_recommendation_strategy(
        is_authenticated=False,
        has_history=True,
        has_onboarding=True,
        exploration_share=0.30,
    )
    assert isinstance(guest, PopularFallbackStrategy)

    onboarding = select_recommendation_strategy(
        is_authenticated=True,
        has_history=False,
        has_onboarding=True,
        exploration_share=0.30,
    )
    assert isinstance(onboarding, OnboardingStrategy)

    history = select_recommendation_strategy(
        is_authenticated=True,
        has_history=True,
        has_onboarding=False,
        exploration_share=0.30,
    )
    assert isinstance(history, HistoryStrategy)
    assert history._quotas(20, 1) == [20]
    assert history._quotas(20, 2) == [14, 6]
    assert history._quotas(20, 3) == [14, 3, 3]
