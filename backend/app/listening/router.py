"""Endpoints REST de registro de escucha, historial y resumen (RF-023, RF-024)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.listening.schemas import (
    ListeningEventIn,
    ListeningEventOut,
    ListeningEventUpdateIn,
    ListeningHistoryResponse,
    ListeningSummaryResponse,
)
from app.listening.service import ListeningService

router = APIRouter(prefix="/listening", tags=["listening"])


def _service(db: Session, settings: Settings) -> ListeningService:
    """Construye el servicio de escucha con las dependencias de la petición."""
    return ListeningService(db, settings)


@router.post(
    "/events",
    response_model=ListeningEventOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar evento de escucha",
)
def record_event(
    payload: ListeningEventIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ListeningEventOut:
    """Registra el tiempo escuchado y marca si fue omitido según RN-005 (RF-023)."""
    return _service(db, settings).record_event(user, payload)


@router.put(
    "/events/{event_id}",
    response_model=ListeningEventOut,
    summary="Actualizar evento de escucha en curso",
)
def update_event(
    payload: ListeningEventUpdateIn,
    event_id: int = Path(..., ge=1),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ListeningEventOut:
    """Actualiza los segundos acumulados de un evento del usuario (RF-023, RN-005)."""
    return _service(db, settings).update_event(user, event_id, payload)


@router.get(
    "/history",
    response_model=ListeningHistoryResponse,
    summary="Historial de escucha",
)
def get_history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ListeningHistoryResponse:
    """Devuelve el historial reciente ordenado del más nuevo al más antiguo (RF-024)."""
    return _service(db, settings).get_history(user, limit=limit, offset=offset)


@router.get(
    "/summary",
    response_model=ListeningSummaryResponse,
    summary="Resumen de géneros y artistas escuchados",
)
def get_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ListeningSummaryResponse:
    """Devuelve el top 5 de géneros y artistas con decaimiento por recencia (RF-024)."""
    return _service(db, settings).get_summary(user)
