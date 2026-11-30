"""Endpoints REST de onboarding y recomendaciones (RF-021, RF-025 a RF-027)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, get_optional_user
from app.auth.models import User
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.recommendations.schemas import (
    OnboardingPreferencesIn,
    OnboardingPreferencesOut,
    RecommendationOut,
)
from app.recommendations.service import RecommendationService

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


def _service(db: Session, settings: Settings) -> RecommendationService:
    """Construye el servicio de recomendaciones con las dependencias de la petición."""
    return RecommendationService(db, settings)


@router.get(
    "",
    response_model=RecommendationOut,
    summary="Obtener recomendaciones",
)
def get_recommendations(
    limit: int | None = Query(default=None, ge=1, description="Cantidad máxima de recomendaciones"),
    exclude_track_ids: str | None = Query(
        default=None,
        description="Identificadores separados por comas ya mostrados para rotar al actualizar",
    ),
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RecommendationOut:
    """Devuelve recomendaciones para invitado, onboarding o historial (RN-008)."""
    parsed_excludes = (
        [item.strip() for item in exclude_track_ids.split(",") if item.strip()]
        if exclude_track_ids
        else None
    )
    return _service(db, settings).recommend(
        user,
        limit=limit,
        exclude_track_ids=parsed_excludes,
    )


@router.get(
    "/onboarding",
    response_model=OnboardingPreferencesOut,
    summary="Consultar preferencias de onboarding",
)
def get_onboarding(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OnboardingPreferencesOut:
    """Devuelve géneros y artistas elegidos por el usuario en el onboarding (RF-021)."""
    return _service(db, settings).get_onboarding(user)


@router.put(
    "/onboarding",
    response_model=OnboardingPreferencesOut,
    summary="Guardar preferencias de onboarding",
)
def save_onboarding(
    payload: OnboardingPreferencesIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OnboardingPreferencesOut:
    """Guarda los géneros y artistas iniciales del usuario autenticado (RF-021, RN-007)."""
    return _service(db, settings).save_onboarding(user, payload)
