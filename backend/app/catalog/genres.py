"""Resolución del género de una canción (RF-011, RN-009, ESC-14).

Implementa el patrón de comportamiento **Chain of Responsibility**:
`SeedGenreHandler -> ExistingSeedGenreHandler -> ArtistGenreHandler ->`
`YouTubeCategoryGenreHandler -> UnclassifiedFallbackHandler`.

Cada eslabón evalúa su fuente de prioridad y detiene la cadena en cuanto
resuelve el género, evitando consultas innecesarias a la base de datos.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass

#: Código del género comodín que no entra en recomendaciones por género (RN-009).
UNCLASSIFIED_CODE = "sin_clasificar"


@dataclass(frozen=True)
class GenreResolution:
    """Género elegido y la fuente que lo justifica."""

    genre_id: int
    source: str


@dataclass(frozen=True)
class GenreResolutionContext:
    """Contexto perezoso que recorre los eslabones de resolución de género."""

    artist_id: int = 0
    seed_genre_id: int | None = None
    existing_genre_id: int | None = None
    existing_genre_source: str | None = None
    artist_genre_id: int | None = None
    category_genre_id: int | None = None
    unclassified_genre_id: int | None = None
    find_artist_genre: Callable[[int], int | None] | None = None
    find_unclassified_genre_id: Callable[[], int] | None = None


class GenreHandler(ABC):
    """Eslabón base de la cadena de responsabilidad para asignar género."""

    def __init__(self) -> None:
        self._next: GenreHandler | None = None

    def set_next(self, handler: GenreHandler) -> GenreHandler:
        """Encadena el siguiente eslabón y lo devuelve para composición fluida."""
        self._next = handler
        return handler

    def handle(self, context: GenreResolutionContext) -> GenreResolution:
        """Resuelve el género en este eslabón o delega al siguiente."""
        resolution = self._try_resolve(context)
        if resolution is not None:
            return resolution
        if self._next is None:
            raise RuntimeError("La cadena de resolución de género terminó sin respaldo.")
        return self._next.handle(context)

    @abstractmethod
    def _try_resolve(self, context: GenreResolutionContext) -> GenreResolution | None:
        """Intenta resolver el género para su fuente específica."""


class SeedGenreHandler(GenreHandler):
    """Prioridad 1: género asignado explícitamente por la playlist semilla."""

    def _try_resolve(self, context: GenreResolutionContext) -> GenreResolution | None:
        if context.seed_genre_id is not None:
            return GenreResolution(genre_id=context.seed_genre_id, source="seed")
        return None


class ExistingSeedGenreHandler(GenreHandler):
    """Prioridad 1b: conserva el género de semilla si la canción ya lo tenía."""

    def _try_resolve(self, context: GenreResolutionContext) -> GenreResolution | None:
        if context.existing_genre_source == "seed" and context.existing_genre_id is not None:
            return GenreResolution(genre_id=context.existing_genre_id, source="seed")
        return None


class ArtistGenreHandler(GenreHandler):
    """Prioridad 2: infiere el género de otras canciones clasificadas del artista."""

    def _try_resolve(self, context: GenreResolutionContext) -> GenreResolution | None:
        artist_genre_id = context.artist_genre_id
        if artist_genre_id is None and context.find_artist_genre is not None:
            artist_genre_id = context.find_artist_genre(context.artist_id)
        if artist_genre_id is not None:
            return GenreResolution(genre_id=artist_genre_id, source="artist")
        return None


class YouTubeCategoryGenreHandler(GenreHandler):
    """Prioridad 3: conserva o usa la categoría equivalente de YouTube."""

    def _try_resolve(self, context: GenreResolutionContext) -> GenreResolution | None:
        category_id = context.category_genre_id
        if (
            category_id is None
            and context.existing_genre_source == "youtube_category"
            and context.existing_genre_id is not None
        ):
            category_id = context.existing_genre_id
        if category_id is not None:
            return GenreResolution(genre_id=category_id, source="youtube_category")
        return None


class UnclassifiedFallbackHandler(GenreHandler):
    """Prioridad 4 (terminal): asigna el género comodín `sin_clasificar`."""

    def _try_resolve(self, context: GenreResolutionContext) -> GenreResolution | None:
        unclassified_id = context.unclassified_genre_id
        if unclassified_id is None and context.find_unclassified_genre_id is not None:
            unclassified_id = context.find_unclassified_genre_id()
        if unclassified_id is None:
            raise ValueError("Falta el identificador de género 'sin_clasificar'.")
        return GenreResolution(genre_id=unclassified_id, source="unclassified")


def build_genre_resolution_chain() -> GenreHandler:
    """Construye la cadena estándar de prioridad de RF-011."""
    seed = SeedGenreHandler()
    (
        seed.set_next(ExistingSeedGenreHandler())
        .set_next(ArtistGenreHandler())
        .set_next(YouTubeCategoryGenreHandler())
        .set_next(UnclassifiedFallbackHandler())
    )
    return seed


def normalize_artist_name(name: str) -> str:
    """Normaliza el nombre del artista como lo exige el esquema v6."""
    return name.strip().lower()


def resolve_genre(
    *,
    seed_genre_id: int | None,
    artist_genre_id: int | None,
    category_genre_id: int | None,
    unclassified_genre_id: int,
) -> GenreResolution:
    """Aplica la prioridad de fuentes de género de RF-011 mediante la cadena."""
    chain = build_genre_resolution_chain()
    return chain.handle(
        GenreResolutionContext(
            seed_genre_id=seed_genre_id,
            artist_genre_id=artist_genre_id,
            category_genre_id=category_genre_id,
            unclassified_genre_id=unclassified_genre_id,
        )
    )
