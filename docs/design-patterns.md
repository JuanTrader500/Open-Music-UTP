# Patrones de diseño (RNF-021)

Registro vivo de los patrones aplicados. Cómo se implementa cada uno:
`docs/requerimientos-funcionales.md` (ESC-01 a ESC-05) y `docs/abstract-factory.md`.

| Tipo | Patrón | Dónde | Estado |
|---|---|---|---|
| Creacional | Abstract Factory | `catalog/providers/` (familia YouTube/simulada, ESC-01 RF-010/011) | Implementado |
| Creacional | Builder | `playlists/builder.py` (ESC-02 RF-013) | Implementado |
| Creacional | Factory Method | `auth/factory.py` (ESC-03 RF-017/018) | Implementado |
| Creacional | Prototype | `listening/prototype.py` (ESC-04 RF-023/024) | Implementado |
| Creacional | Singleton | `core/config.py:get_settings` (acceso real, `lru_cache`; ESC-05 RNF-031); `core/singleton.py` + `AppRuntime` como demostración de RNF-021 | Implementado |
| Estructural | Adapter | `catalog/providers/youtube/adapter.py`; `frontend/src/api/client.js`; `frontend/src/player/playerController.js` | Implementado |
| Estructural | Proxy | `catalog/providers/cached_provider.py` (caché y cuota) | Implementado |
| Estructural | Decorator | `core/transactions.py` (`@transactional`) | Implementado |
| Estructural | Facade | `playlists/service.py`; `catalog/service.py`; `listening/service.py`; `recommendations/service.py` | Implementado |
| Comportamiento | Chain of Responsibility | `catalog/genres.py` + `catalog/service.py` (resolución perezosa de género, ESC-14, RF-011) | Implementado |
| Comportamiento | Strategy | `recommendations/strategies.py` (Guest/Onboarding/History, ESC-15, RF-025..027) | Implementado |
| Comportamiento | State | `frontend/src/player/playerState.js` (ciclo de vida del reproductor, ESC-17, RF-001/002/009) | Implementado |
| Comportamiento | Observer | `frontend/src/player/events.js` + suscriptores (`Queue`, `ListeningTracker`, `UnplayableHandler`, ESC-16/17) | Implementado |

La sustentación detallada de los patrones estructurales, sus escenarios
Given/When/Then y su trazabilidad están en
[`docs/documentacion_patrones_estructurales.md`](documentacion_patrones_estructurales.md).
La documentación de la entrega final (análisis de requisitos, escenarios
`ESC-14` a `ESC-21`, patrones de comportamiento y casos sin patrón) vive en
[`docs/entrega-3-patrones-comportamiento.md`](entrega-3-patrones-comportamiento.md).
