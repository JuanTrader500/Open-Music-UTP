# Documentación de patrones estructurales · Open Music UTP

**Proyecto:** Open Music UTP  
**Documento:** análisis, escenarios de prueba e implementación de patrones estructurales  
**Base:** SRS-RMW-001 v0.4 y RNF-021  
**Alcance:** búsqueda y catálogo, reproducción desde el navegador, caché de cuota,
transacciones de servicios y fachada de playlists  
**Rama de trabajo:** `feat/playlists-facade` (migrado a `docs/` en `feat/entrega-final`)  
**Estado:** implementado y fusionado en `Develop`/`main`

---

## 0. Resumen ejecutivo

Open Music UTP usa patrones estructurales en la capa de integración y en los
servicios del backend. La interfaz web consume esos servicios, pero no
implementa por sí misma los patrones de GoF: su diseño es composición de
componentes Vue.

Los patrones implementados son:

| Patrón | Rol principal | Dónde está |
|---|---|---|
| **Adapter** | Traducir YouTube y `fetch`/IFrame API al contrato interno | `catalog/providers/youtube/adapter.py`, `frontend/src/api/client.js`, `frontend/src/player/playerController.js` |
| **Proxy** | Controlar acceso al proveedor y cachear búsquedas | `catalog/providers/cached_provider.py` |
| **Decorator** | Añadir `commit`/`rollback` a los métodos de servicio | `core/transactions.py` |
| **Facade** | Simplificar el subsistema de playlists y el módulo de catálogo | `playlists/service.py`, `catalog/service.py` |

La búsqueda **no requiere usuario ni playlist**. `GET /api/catalog/search` es
un endpoint público del catálogo; consulta YouTube, persiste canciones nuevas y
las devuelve. Las playlists solo se usan para guardar u organizar canciones.

Durante esta entrega se corrigió además un fallo real del adaptador de YouTube:
con `limit=12`, YouTube podía devolver un resultado sin `id.videoId`, lo que
producía `KeyError: 'videoId'` y terminaba en el mensaje genérico
`Ocurrió un error inesperado. Intenta de nuevo.`.

---

## 1. Contexto de arquitectura

```text
Usuario
  │
  ▼
Frontend Vue + nginx
  │  GET /api/catalog/search
  ▼
FastAPI
  │
  ├── CatalogService ............... fachada del módulo catálogo
  │     ├── @transactional ......... decorador de transacción
  │     └── MusicProviderPort ...... interfaz del proveedor
  │           └── CachedMusicProvider ... proxy de caché/cuota
  │                 └── MusicProvider ... orquesta la familia de clientes
  │                       ├── YouTubeSearchClient
  │                       ├── YouTubeVideoDetailsClient
  │                       └── YouTubePlaylistClient
  │                             └── YouTubeAdapter ... adaptador del SDK
  │                                   └── YouTube Data API v3
  │
  └── PostgreSQL
```

Reglas relevantes:

- La `YOUTUBE_API_KEY` solo vive en el backend.
- El navegador usa la YouTube IFrame Player API para reproducir; esa API no usa
  clave.
- La búsqueda es global: no consulta playlists del usuario.
- Las playlists son una capa de organización posterior; no son un requisito
  para buscar.

---

## 2. Construcción de escenarios

Esta sección actualiza los escenarios de los requerimientos funcionales
adicionados o modificados. Se usa el formato **Given / When / Then**.

### 2.1 Requerimientos impactados

| Requerimiento | Cambio en esta entrega | Patrón relacionado |
|---|---|---|
| **RF-010** Buscar canciones | Se hace tolerante a resultados incompletos de YouTube y se agrega una acción explícita de búsqueda en la interfaz | Adapter, Proxy, Decorator |
| **RF-009** Pistas no reproducibles | El reproductor espera `onReady` antes de cargar el video y muestra errores de embedding | Adapter del frontend |
| **RF-013/014/015** Playlists | Sin cambio funcional; se documenta y prueba la fachada que coordina creación, adición, reordenamiento y eliminación | Facade |
| **RNF-024** Cuota de YouTube | Se documenta y prueba la caché con TTL/LRU y el respaldo ante cuota agotada | Proxy |
| **RNF-021** Patrones de diseño | Se documentan los patrones estructurales y su trazabilidad | Adapter, Proxy, Decorator, Facade |

No se agregó un requerimiento funcional nuevo de usuario o playlist. La
búsqueda de canciones que no están en una playlist ya forma parte de RF-010.

### 2.2 ESC-06 · RF-010 Búsqueda de una canción nueva

**Módulo:** `catalog` · **Patrón:** Adapter  
**Precondición:** el proveedor es `youtube`, la clave está configurada y la base
tiene el catálogo base.

```gherkin
Given un usuario en la pantalla de búsqueda
  And la canción "bad bunny" no está en ninguna playlist del usuario
When el usuario escribe "bad bunny" y envía la búsqueda
Then el frontend llama GET /api/catalog/search?q=bad+bunny&limit=12
  And el backend consulta YouTube Data API v3
  And el adaptador devuelve solo IDs de video válidos
  And la respuesta HTTP es 200
  And se muestran hasta 12 tarjetas con título, artista, género, duración y miniatura
  And las canciones nuevas quedan persistidas en el catálogo
  But no se crea ninguna playlist automáticamente
```

**Evidencia de implementación:** `backend/app/catalog/providers/youtube/adapter.py`,
`backend/app/catalog/service.py`, `frontend/src/App.vue`.

**Evidencia de prueba:** `frontend/src/App.test.js` y prueba manual con
`curl "http://localhost:7845/api/catalog/search?q=bad+bunny&limit=12"`.

### 2.3 ESC-07 · RF-010 Resultado de YouTube incompleto

**Módulo:** `catalog/providers/youtube` · **Patrón:** Adapter  
**Origen:** fallo detectado al buscar con `limit=12`; YouTube devolvió un ítem
sin `id.videoId`.

```gherkin
Given una respuesta de YouTube con varios resultados
  And al menos un resultado no tiene id.videoId
When el adaptador procesa la respuesta
Then descarta únicamente los resultados sin videoId
  And conserva el orden de los resultados válidos
  And no lanza KeyError
  And la búsqueda continúa y responde 200
```

**Evidencia de implementación:** extracción defensiva de `videoId` en
`YouTubeAdapter.search_video_ids()`.

**Evidencia de prueba:**
`backend/tests/catalog/test_provider_adapter.py::test_adapter_search_skips_items_without_video_id`.

### 2.4 ESC-08 · RF-010 Búsqueda desde el botón de la lupa

**Módulo:** `frontend` · **Patrón:** Adapter del cliente HTTP  
**Origen:** el icono de búsqueda era decorativo; solo se podía enviar con Enter.

```gherkin
Given un usuario en la pantalla principal
  And hay una consulta escrita en el buscador
When el usuario pulsa el botón de la lupa
Then el formulario ejecuta la misma acción que el envío con Enter
  And se muestra el estado "Buscando..."
  And al terminar se muestran los resultados o un mensaje de error comprensible
```

**Evidencia de implementación:** botón `.search-form__icon` en
`frontend/src/App.vue`, conectado a `search()`.

**Evidencia de prueba:** `frontend/src/App.test.js`, caso
`envía la búsqueda al pulsar el botón de la lupa`.

### 2.5 ESC-09 · RF-010 Consulta demasiado corta

```gherkin
Given un usuario en el buscador
When intenta buscar con un solo carácter
Then el frontend muestra "Escribe al menos 2 caracteres para buscar."
  And no llama al endpoint de búsqueda
  And no consume cuota de YouTube
```

**Evidencia de prueba:** `frontend/src/App.test.js`, caso
`valida que la búsqueda tenga al menos dos caracteres`.

### 2.6 ESC-10 · RNF-024 Caché y protección de cuota

**Módulo:** `catalog/providers` · **Patrón:** Proxy

```gherkin
Given una búsqueda "rock" ya respondida y almacenada en caché
When el usuario repite la misma búsqueda dentro del TTL
Then el proxy devuelve la entrada cacheada
  And no se vuelve a llamar a YouTube
  And el log registra "catalog cache=hit"

Given la cuota de YouTube está agotada
  And existe una entrada vencida para la misma consulta
When el usuario repite esa consulta
Then el proxy devuelve la entrada vencida como respaldo
  And la aplicación no falla por completo

Given la cuota está agotada
  And no existe una entrada para la consulta
When el usuario busca una consulta nueva
Then la API responde con QUOTA_EXCEEDED y el mensaje correspondiente
```

**Evidencia de implementación:**
`backend/app/catalog/providers/cached_provider.py`.

**Evidencia de prueba:** `backend/tests/unit/test_cached_provider.py`.

### 2.7 ESC-11 · Atomicidad de servicios

**Módulo:** `core` · **Patrón:** Decorator

```gherkin
Given un método de servicio decorado con @transactional
When el método termina correctamente
Then la sesión hace commit una sola vez

Given un método de servicio decorado con @transactional
When el método lanza una excepción
Then la sesión hace rollback
  And la excepción original se propaga
  And no se hace commit
```

**Evidencia de implementación:** `backend/app/core/transactions.py`.

**Evidencia de prueba:** `backend/tests/unit/test_transaction_decorator.py`.

### 2.8 ESC-12 · Fachada de playlists

**Módulo:** `playlists` · **Patrón:** Facade

```gherkin
Given un usuario autenticado
When crea una playlist con nombre válido
Then la fachada valida el nombre con PlaylistBuilder
  And verifica el límite de playlists
  And persiste la playlist mediante PlaylistRepository
  And devuelve el detalle de la playlist

Given una playlist con una canción X
When el usuario intenta agregar X sin confirmar el duplicado
Then la fachada responde DUPLICATE_TRACK
  And no duplica la canción

Given una playlist con pistas ["A", "B", "C"]
When el usuario envía un orden que no contiene exactamente las pistas actuales
Then la fachada rechaza la operación
  And no modifica el orden
```

**Evidencia de implementación:** `backend/app/playlists/service.py`.

**Evidencia de prueba:** `backend/tests/unit/test_playlist_service.py` y
`backend/tests/integration/test_playlist_endpoints.py`.

### 2.9 ESC-13 · RF-009 Adaptador de reproducción del frontend

**Módulo:** `frontend/player` · **Patrón:** Adapter

```gherkin
Given una tarjeta de canción seleccionada
When el usuario pulsa reproducir
Then YouTubePlayer crea el iframe una sola vez
  And espera el evento onReady
  And solo después llama loadVideoById(track_id)
  And la barra muestra "Reproduciendo" y el progreso avanza

Given que YouTube devuelve el error 101 o 150
When el reproductor lo recibe
Then la interfaz muestra "El propietario no permite reproducir esta canción fuera de YouTube."
  And no se presenta como un error de búsqueda ni como falta de API key
```

**Evidencia de implementación:** `frontend/src/player/playerController.js`.

**Evidencia de prueba:** `frontend/src/player/playerController.test.js`.

### 2.10 Escenarios que no requieren patrón estructural

No todos los requerimientos necesitan un patrón de esta categoría. Se
justifican así:

| Caso | Decisión | Justificación |
|---|---|---|
| Tarjetas `TrackCard.vue` | Composición de componentes Vue | Es una unidad de presentación; no hay adaptación de interfaz ni control de acceso que justifique un patrón GoF |
| `App.vue` | Composición y estado reactivo | Coordina la pantalla, pero la lógica de negocio está en los servicios; no se necesita una fachada adicional en el cliente |
| `CatalogRepository` | Repositorio simple | Es acceso a datos con una responsabilidad concreta; no se necesita Composite ni Bridge |
| `formatDuration` | Función pura | No hay estructura de objetos que patronar |
| `TrackCard` con imagen de respaldo | Lógica de UI | Se resuelve con un `v-if` y un evento `error`; un Decorator o Proxy añadiría complejidad sin beneficio |

---

## 3. Análisis y selección de patrones estructurales

### 3.1 Necesidades de diseño identificadas

| Necesidad | Situación concreta | Patrón elegido |
|---|---|---|
| Aislar una API externa | El dominio no debe depender de `googleapiclient`, sus excepciones ni su formato de respuesta | **Adapter** |
| Controlar acceso y costo | Las búsquedas repetidas gastan cuota; se necesita caché sin cambiar el cliente | **Proxy** |
| Añadir comportamiento transversal | Los servicios repiten `commit`/`rollback` | **Decorator** |
| Simplificar un subsistema | El router de playlists no debe conocer Builder, catálogo y repositorio | **Facade** |
| Adaptar el navegador | `fetch` y `YT.Player` tienen contratos externos distintos al de la app | **Adapter** en el frontend |

### 3.2 Adapter

**Problema:** `googleapiclient` devuelve diccionarios, usa `HttpError` y obliga a
construir peticiones con su propia API. El resto del sistema solo debe conocer
`TrackMetadata`, listas de IDs y errores del dominio.

**Solución:** `YouTubeAdapter` implementa la traducción:

```text
YouTubeAdapter
  search_video_ids()       -> list[str]
  get_video_details()      -> list[TrackMetadata]
  list_playlist_video_ids()-> list[str]
  _execute()               -> traduce HttpError/OSError
```

**Por qué Adapter y no Facade:** una Facade simplifica un subsistema, pero no
cambia la interfaz de un objeto externo. Aquí sí hay una interfaz incompatible
que debe traducirse. Además, el Adapter encapsula los errores de YouTube.

**Corrección aplicada:** la búsqueda no asume que todos los ítems tienen
`id.videoId`; descarta los incompletos.

### 3.3 Proxy

**Problema:** cada búsqueda nueva cuesta 100 unidades de cuota. Repetir la misma
consulta no debería volver a llamar a YouTube, y una caída de cuota no debería
romper una búsqueda que ya tenía resultados.

**Solución:** `CachedMusicProvider` implementa la misma interfaz
`MusicProviderPort` y envuelve a `MusicProvider`:

```text
CatalogService
      │
      ▼
MusicProviderPort
      │
      ▼
CachedMusicProvider  ← Proxy
      │
      ▼
MusicProvider
```

Características:

- Caché en memoria por proceso.
- TTL configurable (`CATALOG_CACHE_TTL_S`).
- LRU con límite (`CATALOG_CACHE_MAX_ENTRIES`).
- `threading.Lock` para concurrencia.
- Respaldo de la entrada vencida si YouTube agota la cuota para la misma clave.
- Una sola instancia por proceso mediante `get_music_provider()`.

**Por qué Proxy y no Decorator:** el Proxy controla el acceso y conserva la
misma interfaz; el cliente no sabe que hay caché. Un Decorator se usaría si
quisiéramos añadir una responsabilidad visible o acumulable; aquí la semántica
es “interceptar acceso”.

### 3.4 Decorator

**Problema:** los métodos de escritura repetían el mismo bloque:

```python
try:
    ...
    db.commit()
except Exception:
    db.rollback()
    raise
```

**Solución:** `@transactional` envuelve el método y centraliza la política.

```text
CatalogService.search()  ──►  wrapper @transactional
                                  │
                                  ├── ejecuta search()
                                  ├── commit si termina
                                  └── rollback si falla
```

**Por qué Decorator:** añade una responsabilidad transversal a un método sin
modificar su código ni la interfaz del servicio. No es un Proxy porque no
controla el acceso a un recurso: añade comportamiento alrededor de la llamada.

### 3.5 Facade

**Problema:** crear, renombrar, agregar, quitar, reordenar y eliminar playlists
requiere coordinar:

- `PlaylistBuilder` para validar el nombre y las pistas.
- `CatalogService` para comprobar que una canción existe.
- `PlaylistRepository` para persistir.
- `Settings` para los límites.
- `@transactional` para atomicidad.

**Solución:** `PlaylistService` es la única puerta de entrada del módulo.

```text
PlaylistService (Facade)
   ├── PlaylistBuilder
   ├── CatalogService
   ├── PlaylistRepository
   └── Settings
```

**Por qué Facade y no Mediator:** la fachada coordina en una sola dirección
(router → fachada → subsistema). Un Mediator se usaría si las piezas del
subsistema necesitaran comunicarse entre sí. Aquí no ocurre.

`CatalogService` también actúa como fachada del módulo catálogo: el router no
conoce proveedores, repositorios ni modelos ORM.

### 3.6 Patrones descartados

| Patrón | ¿Por qué no se usó? |
|---|---|
| **Composite** | Las playlists son listas planas de pistas; no hay una jerarquía de árbol que recorrer uniformemente |
| **Bridge** | No hay dos jerarquías independientes que varíen por separado; la selección de proveedor ya se resuelve con Abstract Factory + Adapter |
| **Flyweight** | No hay miles de objetos inmutables compartidos en memoria; las canciones se persisten en PostgreSQL |
| **Mediator** | Las piezas del subsistema no se comunican entre sí; la fachada solo las coordina para el cliente |

### 3.7 Decisión sobre el frontend

La pantalla tipo Spotify **no necesita un patrón estructural de GoF** para su
composición visual. `App.vue` compone `TrackCard.vue` y la barra del
reproductor; eso es composición de componentes.

Sí hay dos Adapter en los bordes del frontend:

1. `createApiClient` adapta `fetch` al contrato de la aplicación.
2. `YouTubePlayer` adapta `YT.Player` y sus eventos al contrato del reproductor.

Esa separación permite probar la UI con mocks y evita que `App.vue` conozca
detalles de YouTube o de `fetch`.

---

## 4. Implementación de los patrones de diseño

### 4.1 Mapa de archivos

| Patrón | Archivo | Elemento |
|---|---|---|
| Adapter | `backend/app/catalog/providers/youtube/adapter.py` | `YouTubeAdapter` |
| Adapter | `backend/app/catalog/providers/youtube/clients.py` | `YouTubeSearchClient`, `YouTubeVideoDetailsClient`, `YouTubePlaylistClient` |
| Adapter | `frontend/src/api/client.js` | `createApiClient`, `ApiError` |
| Adapter | `frontend/src/player/playerController.js` | `YouTubePlayer`, `mapPlayerError` |
| Proxy | `backend/app/catalog/providers/cached_provider.py` | `CachedMusicProvider` |
| Proxy | `backend/app/catalog/providers/registry.py` | `get_music_provider`, `build_music_provider` |
| Decorator | `backend/app/core/transactions.py` | `@transactional` |
| Facade | `backend/app/playlists/service.py` | `PlaylistService` |
| Facade | `backend/app/catalog/service.py` | `CatalogService` |

### 4.2 Flujo de búsqueda con los patrones en acción

```text
1. App.vue
   └── createApiClient.searchTracks()          ← Adapter del frontend
         └── GET /api/catalog/search

2. catalog/router.py
   └── CatalogService.search()                 ← Facade del catálogo
         ├── @transactional                    ← Decorator
         └── CachedMusicProvider.search_tracks() ← Proxy
               └── MusicProvider.search_tracks()
                     ├── YouTubeSearchClient
                     │     └── YouTubeAdapter.search_video_ids() ← Adapter
                     └── YouTubeVideoDetailsClient
                           └── YouTubeAdapter.get_video_details()

3. CatalogService
   ├── persiste artistas/canciones/género
   └── devuelve SearchResponse
```

### 4.3 Código clave del Adapter

La corrección de la búsqueda quedó así:

```python
response = self._execute(self._resource.search().list(**params))

video_ids: list[str] = []
for item in response.get("items", []):
    item_id = item.get("id") if isinstance(item, dict) else None
    video_id = item_id.get("videoId") if isinstance(item_id, dict) else None
    if video_id:
        video_ids.append(video_id)
return video_ids
```

Esto evita que un resultado incompleto tumbe toda la búsqueda.

### 4.4 Código clave del Proxy

```python
class CachedMusicProvider:
    def search_tracks(self, query, max_results=None):
        key = (query.strip(), self._normalize_max_results(max_results))
        fresh = self._get_fresh(key, self._clock())
        if fresh is not None:
            return fresh
        try:
            tracks = self._provider.search_tracks(key[0], key[1])
        except QuotaExceededError:
            stale = self._get_stale(key, self._clock())
            if stale is not None:
                return stale
            raise
        self._store(key, tracks, self._clock())
        return list(tracks)
```

### 4.5 Código clave del Decorator

```python
def wrapper(*args, **kwargs):
    db = getattr(args[0], "db")
    try:
        result = method(*args, **kwargs)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return result
```

### 4.6 Código clave de la Facade

`PlaylistService` concentra las operaciones del módulo:

```text
list_playlists()
get_playlist()
create_playlist()
rename_playlist()
delete_playlist()
add_track()
remove_track()
reorder_tracks()
```

El router solo valida el contrato HTTP y llama a la fachada.

### 4.7 Botón de búsqueda en el frontend

El icono de la lupa ahora es un botón real:

```html
<button
  class="search-form__icon"
  type="button"
  :disabled="loading"
  aria-label="Buscar canciones"
  title="Buscar"
  @click="search"
>
  <span aria-hidden="true">⌕</span>
</button>
```

El formulario mantiene `@submit.prevent="search"`, por lo que Enter sigue
funcionando.

### 4.8 Reproductor como Adapter

`YouTubePlayer` encapsula:

- Carga única de `https://www.youtube.com/iframe_api`.
- Creación de `YT.Player`.
- Espera de `onReady` antes de `loadVideoById`.
- `play`, `pause`, `resume`, `seekTo`, `getCurrentTime`, `getDuration`.
- Traducción de errores 2, 5, 100, 101 y 150 a mensajes en español.

Esto permite que `App.vue` no hable directamente con la API de YouTube.

### 4.9 Evidencia de pruebas

| Prueba | Comando | Resultado esperado |
|---|---|---|
| Adaptador tolerante a resultados incompletos | `pytest backend/tests/catalog/test_provider_adapter.py -q` | 15 passed |
| Suite completa del backend | `pytest -q` con base de pruebas | 187 passed |
| Frontend completo | `npm test` | 15 passed |
| Build de producción | `npm run build` | build correcto |
| Búsqueda con 12 resultados | `curl ".../api/catalog/search?q=bad+bunny&limit=12"` | HTTP 200 |
| Búsqueda vía nginx | `curl "...:8956/api/catalog/search?q=bad+bunny&limit=12"` | HTTP 200 |
| Reproducción real | Chrome + clic en tarjeta | estado `Reproduciendo`, tiempo avanzando |

Comandos de verificación:

```bash
cd backend
pytest tests/catalog/test_provider_adapter.py -q

cd ../frontend
npm test
npm run build

cd ..
docker compose up -d --build
curl -sS -G \
  --data-urlencode "q=bad bunny" \
  --data-urlencode "limit=12" \
  http://localhost:7845/api/catalog/search
```

### 4.10 Trazabilidad completa

| Escenario | RF/RNF | Patrón | Código | Prueba |
|---|---|---|---|---|
| ESC-06 | RF-010 | Adapter | `youtube/adapter.py`, `clients.py` | `test_adapter_search_returns_video_ids_in_order` |
| ESC-07 | RF-010 | Adapter | `youtube/adapter.py` | `test_adapter_search_skips_items_without_video_id` |
| ESC-08 | RF-010 | Adapter frontend | `api/client.js`, `App.vue` | `App.test.js` |
| ESC-09 | RF-010 | — | `App.vue` | `valida que la búsqueda tenga al menos dos caracteres` |
| ESC-10 | RNF-024 | Proxy | `cached_provider.py` | `tests/unit/test_cached_provider.py` |
| ESC-11 | RNF-021 | Decorator | `core/transactions.py` | `tests/unit/test_transaction_decorator.py` |
| ESC-12 | RF-013/014/015 | Facade | `playlists/service.py` | `test_playlist_service.py`, `test_playlist_endpoints.py` |
| ESC-13 | RF-009 | Adapter | `playerController.js` | `playerController.test.js` |

---

## 5. Guion de demostración para la sustentación

### 5.1 Búsqueda de una canción que no está en playlists

1. Abrir <http://localhost:8956>.
2. Escribir `bad bunny`.
3. Pulsar Enter o el botón de la lupa.
4. Mostrar que aparecen canciones nuevas con miniatura, artista, duración y
   género.
5. Señalar que no se creó ninguna playlist y que la búsqueda fue pública.

### 5.2 Adapter tolerante a resultados incompletos

1. Mostrar el test:

   ```bash
   pytest backend/tests/catalog/test_provider_adapter.py -q
   ```

2. Explicar que YouTube puede devolver un ítem sin `videoId`.
3. Mostrar que el adaptador lo descarta y conserva los IDs válidos.
4. Mostrar `curl` con `limit=12` y respuesta 200.

### 5.3 Proxy de caché

1. Buscar `rock` dos veces.
2. Revisar los logs:

   ```bash
   docker compose logs backend | grep "catalog cache"
   ```

3. Mostrar `cache=miss` y luego `cache=hit`.
4. Explicar que la segunda búsqueda no consume cuota.

### 5.4 Decorator de transacciones

1. Abrir `backend/app/core/transactions.py`.
2. Mostrar `@transactional` aplicado en `CatalogService.search()` y
   `PlaylistService`.
3. Mostrar las pruebas de commit/rollback.

### 5.5 Facade de playlists

1. Abrir Swagger: <http://localhost:7845/api/docs>.
2. Crear una playlist, agregar una canción, reordenar y eliminar.
3. Explicar que el router no conoce Builder, catálogo ni repositorio; solo
   llama a `PlaylistService`.

### 5.6 Adaptador del reproductor

1. Hacer clic en una tarjeta.
2. Mostrar que el video aparece y que la barra indica `Reproduciendo`.
3. Mostrar que el progreso avanza y que play/pausa funciona.
4. Explicar que la IFrame API no usa `YOUTUBE_API_KEY`.

---

## 6. Conclusiones

1. Los patrones estructurales están implementados y son observables en el
   backend y en los bordes del frontend.
2. **Adapter** aísla YouTube y `fetch`/IFrame API del dominio.
3. **Proxy** protege la cuota y acelera búsquedas repetidas.
4. **Decorator** garantiza atomicidad sin duplicar `commit`/`rollback`.
5. **Facade** simplifica el subsistema de playlists y el módulo de catálogo.
6. La búsqueda de canciones nuevas no requiere usuario ni playlist; es una
   operación pública de catálogo.
7. La interfaz tipo Spotify no necesita patrones estructurales de GoF; su
   aporte es de composición de componentes y experiencia de usuario.
8. El fallo de búsqueda con `limit=12` era un caso real de robustez del Adapter
   y quedó cubierto con una prueba de regresión.

---

## Anexo A · Archivos relevantes

```text
backend/app/catalog/providers/youtube/adapter.py
backend/app/catalog/providers/youtube/clients.py
backend/app/catalog/providers/cached_provider.py
backend/app/catalog/providers/registry.py
backend/app/catalog/service.py
backend/app/core/transactions.py
backend/app/playlists/service.py
backend/tests/catalog/test_provider_adapter.py
backend/tests/unit/test_cached_provider.py
backend/tests/unit/test_transaction_decorator.py
backend/tests/unit/test_playlist_service.py
frontend/src/App.vue
frontend/src/api/client.js
frontend/src/player/playerController.js
frontend/src/components/TrackCard.vue
frontend/src/App.test.js
frontend/src/player/playerController.test.js
```

## Anexo B · Glosario mínimo

- **Adapter:** convierte la interfaz de una clase externa en la interfaz que
  espera el sistema.
- **Proxy:** interpone un objeto con la misma interfaz para controlar acceso,
  caché o costo.
- **Decorator:** añade responsabilidades a un objeto/método sin modificar su
  código.
- **Facade:** ofrece una interfaz simple para un subsistema con varias piezas.
- **Given/When/Then:** formato de escenario de aceptación que describe contexto,
  acción y resultado esperado.
