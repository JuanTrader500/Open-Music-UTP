# Entrega Final · Patrones de Comportamiento y Producto Integrado

**Proyecto:** Open Music UTP  
**Documento:** análisis de requerimientos, escenarios `Given/When/Then`, selección e implementación de patrones de comportamiento y guía de demostración  
**Base documental:** [SRS-open_music.md](SRS-open_music.md) (`SRS-RMW-001`), [documentacion_patrones_estructurales.md](documentacion_patrones_estructurales.md), [decisiones.md](decisiones.md) y `RNF-021`  
**Rama de trabajo:** `feat/entrega-final` (desde `Develop`)

---

## 0. Resumen ejecutivo

Con esta entrega final se cierra el ciclo incremental de arquitectura del proyecto:

1. **Creacionales (Entrega 1):** `Abstract Factory`, `Builder`, `Factory Method`, `Prototype`, `Singleton`.
2. **Estructurales (Entrega 2):** `Adapter`, `Proxy`, `Decorator`, `Facade` (migrados a [`docs/documentacion_patrones_estructurales.md`](documentacion_patrones_estructurales.md)).
3. **Comportamiento (Entrega Final):** `Chain of Responsibility`, `Strategy` (con plantilla común en `RecommendationStrategy`), `State` y `Observer`, aplicados tanto para **refactorizar lógica existente** como para **coordinar los módulos pendientes** (`listening`, `recommendations`, `favorites`, `simulation` y el reproductor/UI).

Además se completan los **30 endpoints activos** del backend (21 previos + 3 de `favorites` + 3 de `listening` + 3 de `recommendations`, ajustando `P-09` según decisión `D-22`), la exportación completa de privacidad (`RF-022`), el generador reproducible de simulación (`RF-028`) y el flujo demostrable en el frontend Vue.

---

## 1. Análisis de Requerimientos (Punto 1)

### 1.1 Revisión de los requerimientos existentes (`RF-001` a `RF-028`)

Tras auditar los 28 requisitos funcionales del SRS contra el estado real del código (`backend/` y `frontend/`), se observó que:

- Los bloques de **búsqueda y catálogo** (`RF-010`–`RF-012`), **cuentas y sesión** (`RF-017`, `RF-018`) y **playlists persistentes** (`RF-013`–`RF-015`) estaban cubiertos en la API, pero solo 6 requisitos (`RF-001`, `RF-002`, `RF-005`, `RF-010`, `RF-011`, `RF-012`) operaban de extremo a extremo en la interfaz.
- Los módulos `favorites`, `listening`, `recommendations` y `simulation` (`RF-016`, `RF-021`, `RF-023`–`RF-028`) contaban con tablas ORM y stubs `TODO`, sin lógica ni endpoints expuestos.
- El reproductor web carecía de cola (`RF-003`, `RF-004`, `RF-007`, `RF-008`), control de volumen (`RF-006`) y manejo automático de videos bloqueados (`RF-009`).

### 1.2 Inconsistencias, omisiones y correcciones aplicadas

| ID afectado | Hallazgo detectado | Decisión / Ajuste realizado | Justificación |
|---|---|---|---|
| **RN-008** | No contemplaba qué recomendar a un **usuario registrado que omite el onboarding y aún no tiene historial** | Fallback automático a `PopularFallbackStrategy` (`type="guest"`) (`D-25`) | Evita devolver recomendaciones vacías al iniciar una cuenta recién creada sin gustos declarados |
| **RN-007** | Indicaba que el peso inicial se reduce a la mitad cada 120 minutos, sin precisar si es por género o total | Se define sobre la **escucha real válida total del usuario**: `peso × 0.5^(min_totales / 120)` (`D-26`) | Garantiza convergencia uniforme del arranque en frío hacia el comportamiento real |
| **RF-026** | Exigía dedicar «el 30 % de la lista a los géneros 2 y 3» sin definir cómo dividir ese cupo | Reparto `15 % + 15 %` cuando hay 3+ géneros, `30 %` al segundo cuando hay 2, y `100 %` al primero cuando solo hay 1 (`D-26`) | Elimina ambigüedad en los cupos de exploración y vuelve verificable la fórmula |
| **RF-024 / RN-006** | El enunciado pide porcentajes y el criterio de aceptación ordena por segundos | El ranking de `/api/listening/summary` ordena por puntaje `RN-006` (segundos ponderados por recencia), exponiendo segundos y porcentaje del total | Unifica consistencia matemática entre historial reciente y antiguo |
| **RF-023** *(Modificado)* | No especificaba **cuándo** se calcula y envía el evento ni qué ocurre con el invitado | `ListeningTracker` acumula segundos únicamente en estado `playing` (sin pausas ni seeks) y envía `POST /api/listening/events` al finalizar, cambiar o fallar la pista, solo con sesión JWT | Impide inflación de métricas al pausar o dejar una pestaña abierta |
| **RF-019 / RF-020** *(Modificados)* | Exigían playlists locales efímeras de invitado e importación (`P-09`) no implementadas en la arquitectura actual | Se ajusta el alcance (`D-22`): el invitado busca, reproduce, usa la cola y ve tendencias sin cuenta; las playlists, favoritos e historial requieren cuenta JWT | Evita duplicar lógica de almacenamiento en navegador/servidor y mantiene una frontera clara entre invitado y registrado |
| **RF-029** *(Nuevo)* | `RF-001`/`RF-003`/`RF-008` no definían de qué lista se alimenta la cola al pulsar una canción | **RF-029 · Origen de la cola:** al reproducir una pista desde resultados, recomendaciones, favoritos o playlist, la cola se inicializa con esa lista desde la pista elegida | Hace predecibles «siguiente» y «anterior» en cualquier pantalla de la UI |
| **RF-009 (`C-03`)** | `POST /api/catalog/tracks/{track_id}/unplayable` es público y podría usarse para deshabilitar todo el catálogo | Se protege con límite de tasa por IP (`UNPLAYABLE_REPORTS_PER_MINUTE=30`) | Mitiga abuso sin exigir sesión al reproductor embebido |
| **RNF-014 / RF-006** | `App.vue` consultaba el progreso cada `500 ms` (violando `RNF-014`: máx. 1/s) y faltaba volumen | Se ajusta el intervalo a `1000 ms` y se agrega control de volumen/silencio persistido en `localStorage` | Cumple `RNF-014` y `RF-006` en el reproductor integrado |
| **RNF-032 (`D-07`)** | `accept_privacy=true` no guarda columna `privacy_accepted_at` en BD | Se mantiene validado en registro sin alterar el esquema v6 | Conserva paridad ORM ↔ PostgreSQL (`test_orm_parity.py`) |

---

## 2. Construcción de Escenarios `Given/When/Then` (Punto 2)

Los escenarios `ESC-01` a `ESC-05` (creacionales) viven en [requerimientos-funcionales.md](requerimientos-funcionales.md) y `ESC-06` a `ESC-13` (estructurales) en [documentacion_patrones_estructurales.md](documentacion_patrones_estructurales.md). A continuación se definen los escenarios nuevos y modificados (`ESC-14` a `ESC-21`):

### ESC-14 · RF-011 / RN-009 — Resolución en cadena del género (`Chain of Responsibility`)

```gherkin
Given una cadena de prioridad Seed -> ExistingSeed -> Artist -> YouTubeCategory -> Unclassified
When se persiste una pista importada desde una playlist semilla de "rock"
Then SeedGenreHandler resuelve genre_source = "seed"
  And ArtistGenreHandler no ejecuta consultas adicionales a la base de datos

Given una pista nueva sin semilla cuyo artista ya tiene pistas clasificadas en "salsa"
When se persiste la pista
Then ArtistGenreHandler asigna "salsa" con genre_source = "artist"
```

### ESC-15 · RF-025/026/027 / RN-008 — Estrategia de recomendaciones (`Strategy`)

```gherkin
Given un visitante invitado o un usuario registrado sin onboarding ni historial
When solicita GET /api/recommendations
Then PopularFallbackStrategy devuelve type = "guest" con las pistas embebibles más vistas

Given un usuario registrado con onboarding de 3 géneros y sin historial
When solicita GET /api/recommendations
Then OnboardingStrategy devuelve type = "onboarding" priorizando esos géneros

Given un usuario con historial válido en rock (principal), pop y salsa
When solicita GET /api/recommendations?limit=20
Then HistoryStrategy devuelve type = "history" excluyendo pistas ya escuchadas
  And asigna 14 cupos a rock (70 %) y 3 + 3 cupos a pop y salsa (15 % + 15 %)
```

### ESC-16 · RF-023 / RN-005 — Registro efectivo de escucha y omisión (`Observer`)

```gherkin
Given un usuario autenticado reproduciendo una canción de 200 s
When escucha 20 s, pausa durante 60 s, reanuda otros 25 s y cambia de pista
Then ListeningTracker acumula 45 s reales (sin contar la pausa)
  And POST /api/listening/events guarda skipped = false y fraction_listened = 0.2250

Given una escucha de 12 s (menor al umbral configurable de 30 s)
When se registra el evento
Then el servidor marca skipped = true y la omite del puntaje RN-006
```

### ESC-17 · RF-001/002/009 — Ciclo de vida del reproductor y salto en error (`State` + `Observer`)

```gherkin
Given un reproductor en IdleState con una cola de 2 canciones
When el usuario reproduce la primera pista y YouTube notifica estado 1 y luego 2
Then PlayerStateMachine transiciona LoadingState -> PlayingState -> PausedState

Given una canción en reproducción cuyo iframe dispara el error 150
When el controlador notifica el fallo
Then PlayerStateMachine pasa a FailedState
  And PlayerEventBus emite "track:unplayable"
  And UnplayableHandler llama POST /api/catalog/tracks/{id}/unplayable y avanza a la siguiente pista
```

### ESC-18 · RF-004/007/008 / RN-001/011 — Regla de «anterior» y modos combinados de cola (*sin patrón*)

```gherkin
Given una cola ["t1", "t2", "t3"] con "t2" sonando en el segundo 8
When el usuario pulsa "anterior"
Then la cola reinicia "t2" al segundo 0 (8 s > umbral 5 s)

Given la misma pista en el segundo 3
When el usuario pulsa "anterior"
Then la cola retrocede a "t1"

Given shuffle = true y repeatMode = "all" combinados
When se avanza por toda la lista
Then se recorren todas las pistas sin repetir ninguna antes de volver a mezclar
```

### ESC-19 · RF-016 — Favoritos idempotentes (*sin patrón*)

```gherkin
Given un usuario autenticado y la pista existente "sim_rock_01"
When invoca PUT /api/favorites/sim_rock_01 dos veces seguidas
Then ambas peticiones responden 204
  And GET /api/favorites lista "sim_rock_01" una sola vez
```

### ESC-20 · RF-022 / RN-015 — Exportación integral y eliminación en cascada (*sin patrón*)

```gherkin
Given un usuario con playlist, favorito, preferencias de onboarding y un evento de escucha
When consulta GET /api/auth/export
Then recibe sus datos completos en JSON incluyendo las 4 colecciones

When confirma DELETE /api/auth/account
Then sus datos se borran en cascada y POST /api/auth/login responde 401
```

### ESC-21 · RF-028 / RN-014 — Simulación reproducible con semilla (`Prototype` + `Factory Method`)

```gherkin
Given un catálogo con pistas embebibles y la semilla 42
When se ejecuta el generador de simulación dos veces con 5 usuarios y 4 eventos cada uno
Then ambos planes producen exactamente los mismos correos, preferencias y eventos clonados
  And todos quedan marcados con is_simulated = true
```

---

## 3. Análisis y Selección de Patrones (Punto 3)

### 3.1 Patrones estructurales vigentes en los módulos nuevos

En línea con la Entrega 2, los módulos nuevos mantienen los patrones estructurales establecidos:
- **Facade:** `FavoriteService`, `ListeningService` y `RecommendationService` actúan como única puerta de entrada de sus módulos; ningún router ni servicio accede al repositorio de otro módulo.
- **Decorator (`@transactional`):** garantiza atomicidad en `FavoriteService`, `ListeningService.record_event` y `RecommendationService.save_onboarding`.
- **Adapter:** `frontend/src/api/client.js` adapta `fetch` y el token JWT para todas las rutas nuevas.

### 3.2 Chain of Responsibility (`backend/app/catalog/genres.py` y `catalog/service.py`)

- **Problema:** `_persist_track` decidía el género con `if/else` anidados y `resolve_genre` obligaba a consultar el género del artista incluso cuando ya existía una semilla.
- **Solución:** cadena explícita `SeedGenreHandler -> ExistingSeedGenreHandler -> ArtistGenreHandler -> YouTubeCategoryGenreHandler -> UnclassifiedFallbackHandler` sobre un `GenreResolutionContext` con funciones de consulta perezosas.

```mermaid
flowchart LR
  C["TrackMetadata"] --> S["SeedGenreHandler"]
  S -- "no aplica" --> ES["ExistingSeedGenreHandler"]
  ES -- "no aplica" --> A["ArtistGenreHandler (consulta BD)"]
  A -- "no aplica" --> YC["YouTubeCategoryGenreHandler"]
  YC -- "no aplica" --> U["UnclassifiedFallbackHandler"]
```

- **Evidencia y prueba:** [`genres.py`](../backend/app/catalog/genres.py), [`service.py`](../backend/app/catalog/service.py), [`test_behavioral_patterns.py`](../backend/tests/unit/test_behavioral_patterns.py).

### 3.3 Strategy (`backend/app/recommendations/strategies.py`)

- **Problema:** `RN-008` exige algoritmos distintos para invitados/sin datos, onboarding sin historial y usuarios con historial (`RF-025`–`RF-027`). Mezclar las tres lógicas en `RecommendationService` generaría un método monolítico difícil de extender o probar por separado.
- **Solución:** `RecommendationStrategy` define la plantilla común `recommend(context)` (selección de pistas, artistas y deduplicación hasta `limit`) y delega el criterio específico a `PopularFallbackStrategy`, `OnboardingStrategy` e `HistoryStrategy`.

```mermaid
flowchart TD
  Sel["select_recommendation_strategy()"] -->|"invitado o sin datos"| P["PopularFallbackStrategy"]
  Sel -->|"onboarding sin historial"| O["OnboardingStrategy"]
  Sel -->|"con historial válido"| H["HistoryStrategy (70% / 15% / 15%)"]
```

- **Evidencia y prueba:** [`strategies.py`](../backend/app/recommendations/strategies.py), [`recommendations/service.py`](../backend/app/recommendations/service.py), [`test_recommendations_endpoints.py`](../backend/tests/integration/test_recommendations_endpoints.py).

### 3.4 State (`frontend/src/player/playerState.js`)

- **Problema:** `App.vue` gobernaba el reproductor mezclando booleanos (`isPlaying` y `player.ready`), volviendo frágiles `togglePlayback`, los reintentos tras error y las transiciones del SDK de YouTube.
- **Solución:** `PlayerStateMachine` encapsula las transiciones entre `IdleState`, `LoadingState`, `PlayingState`, `PausedState`, `EndedState` y `FailedState`, delegando `toggle()` al estado activo.

```mermaid
stateDiagram-v2
  [*] --> Idle
  Idle --> Loading: requestPlay
  Loading --> Playing: YT=1
  Loading --> Failed: onError
  Playing --> Paused: YT=2
  Paused --> Playing: YT=1
  Playing --> Ended: YT=0
  Playing --> Failed: onError
  Ended --> Loading: replay
  Failed --> Loading: retry
```

### 3.5 Observer (`frontend/src/player/events.js`, `listeningTracker.js`, `errorHandler.js`)

- **Problema:** cuando una pista termina, se cambia o falla (`101/150`), deben reaccionar la cola (avanzar), el registro de escucha (enviar segundos efectivos a la API) y el manejador de errores (marcar no reproducible en catálogo). Acoplarlos dentro del callback de YouTube rompe la separación de responsabilidades.
- **Solución:** `PlayerEventBus` publica `track:ended`, `track:switched`, `track:unplayable` y `state:changed`; cada módulo se suscribe de forma independiente.

### 3.6 Escenarios que NO requieren patrón de comportamiento (justificación técnica)

| Escenario | Decisión | Justificación técnica |
|---|---|---|
| Modos aleatorio / repetir (`RF-007`, `RN-011`) | Sin patrón (funciones puras + banderas) | `shuffle` y `repeatMode` (`off/all/one`) son ortogonales y se combinan; usar `State` o `Strategy` multiplicaría clases por cada combinación |
| Regla de «anterior» `< 5 s` (`RN-001`) | Función pura (`shouldRestartOnPrevious`) | Es una comparación simple contra un umbral configurable de `Settings` |
| Favoritos (`RF-016`) | Sin patrón (CRUD idempotente en `FavoriteService`) | Relación binaria `(user_id, track_id)` sin máquina de estados ni variantes algorítmicas |
| Exportación y borrado de cuenta (`RF-022`, `RN-015`) | Sin patrón | La eliminación la resuelve PostgreSQL (`ON DELETE CASCADE`) y la exportación agrega lecturas desde `AuthService` |
| Volumen persistente (`RF-006`) | Helpers en `playerController.js` | Lectura/escritura directa en `localStorage` |
| CLI de simulación (`RF-028`) | `Command` descartado | Ejecuta un flujo secuencial determinista con semilla; la creación de registros ya usa `Prototype` (`ListeningRecord.clone()`) y `Factory Method` |
| `Mediator`, `Memento`, `Iterator`, `Visitor`, `Interpreter` | Descartados | No existe historial de undo/redo, árboles heterogéneos ni DSL en el dominio |

---

## 4. Trazabilidad Completa (`ESC-14` a `ESC-21`)

| Escenario | RF / RN | Patrón | Implementación | Prueba |
|---|---|---|---|---|
| `ESC-14` | `RF-011`, `RN-009` | **Chain of Responsibility** | `catalog/genres.py`, `catalog/service.py` | `test_behavioral_patterns.py`, `test_behavioral_acceptance.py::test_esc14_*` |
| `ESC-15` | `RF-025`–`027`, `RN-008` | **Strategy** | `recommendations/strategies.py`, `recommendations/service.py` | `test_behavioral_patterns.py`, `test_recommendations_endpoints.py`, `test_esc15_*` |
| `ESC-16` | `RF-023`, `RN-005` | **Observer** (`ListeningTracker`) | `frontend/src/player/listeningTracker.js`, `listening/service.py` | `behavioralPatterns.test.js`, `test_listening_endpoints.py`, `test_esc16_*` |
| `ESC-17` | `RF-001/002/009`, `RN-012` | **State** + **Observer** | `frontend/src/player/playerState.js`, `events.js`, `errorHandler.js` | `behavioralPatterns.test.js` |
| `ESC-18` | `RF-003/004/007/008`, `RN-001/011` | Sin patrón (justificado) | `frontend/src/player/queue.js` | `behavioralPatterns.test.js` |
| `ESC-19` | `RF-016` | Sin patrón (justificado) | `favorites/service.py`, `favorites/router.py` | `test_favorites_endpoints.py`, `test_esc19_*` |
| `ESC-20` | `RF-022`, `RN-015` | Sin patrón (justificado) | `auth/service.py`, `playlists/service.py` | `test_endpoints.py`, `test_esc20_*` |
| `ESC-21` | `RF-028`, `RN-014` | `Prototype` + `Factory Method` | `simulation/generator.py`, `simulation/cli.py` | `test_behavioral_patterns.py`, `test_esc21_*` |

---

## 5. Guion de Demostración del Producto Final (Punto 5)

1. **Arranque reproducible (Docker o local):** levantar PostgreSQL + backend + frontend, aplicar migraciones (`alembic upgrade head`), sembrar catálogo (`python -m app.catalog.seed_importer --all` o con YouTube real) y poblar historial demo reproducible (`python -m app.simulation.cli --seed 42 --users 10 --events-per-user 8`).
2. **Contratos HTTP en Postman:** ejecutar en orden las carpetas `00 Health` → `01 Auth` → `02 Catalog` → `03 Playlists` → `04 Favorites` → `05 Listening` → `06 Recommendations` → `08 Negative/Errors` → `07 Privacy`.
3. **Flujo en vivo desde la interfaz web:**
   - Mostrar modo invitado: búsqueda de canciones, recomendaciones `Populares`, uso de cola (`Siguiente`, `+ Cola`, `Aleatorio`, `Repetir`, regla `> 5 s` en `Anterior`) y control de volumen (`RF-006`).
   - Registrar una cuenta nueva aceptando privacidad → completar **Onboarding** de 3–5 géneros → ver sección **«Recomendaciones para ti»** cambiar a `Según tus gustos` (`OnboardingStrategy`).
   - Reproducir una canción ≥ 30 s y cambiar a la siguiente → comprobar en **Tu biblioteca → Mi escucha** el evento guardado y el resumen `RN-006`, y ver cómo las recomendaciones pasan a `Basado en tu escucha` (`HistoryStrategy`).
   - Guardar favoritos (`♥`), crear/reordenar una playlist y exportar los datos personales en JSON desde **Privacidad**.
