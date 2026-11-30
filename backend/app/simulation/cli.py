"""CLI reproducible para poblar usuarios demo y escuchas simuladas (RF-028).

Uso:
    python -m app.simulation.cli --seed 42 --users 20 --events-per-user 10
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence

from app.core.config import get_settings
from app.core.database import SessionLocal, get_engine
from app.simulation.generator import SimulationRunner

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    """Construye el parser CLI del generador de simulación."""
    parser = argparse.ArgumentParser(
        description="Genera usuarios demo y escuchas simuladas reproducibles (RF-028).",
    )
    parser.add_argument("--seed", type=int, default=42, help="Semilla pseudoaleatoria.")
    parser.add_argument("--users", type=int, default=20, help="Cantidad de usuarios demo.")
    parser.add_argument(
        "--events-per-user",
        type=int,
        default=10,
        help="Eventos de escucha por cada usuario.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Ejecuta el generador y reporta el resultado."""
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    settings = get_settings()
    session = SessionLocal(bind=get_engine())
    try:
        report = SimulationRunner(session, settings).run(
            seed=args.seed,
            users_count=args.users,
            events_per_user=args.events_per_user,
        )
        logger.info(
            "Simulación seed=%s: %s usuarios nuevos (%s existentes), %s eventos.",
            report.seed,
            report.users_created,
            report.users_reused,
            report.events_created,
        )
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
