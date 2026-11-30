# Especificación de Requisitos de Software (SRS)

| Campo | Valor |
|---|---|
| Proyecto | open music |
| Identificador | SRS-RMW-001 |
| Fecha | 13 de octubre de 2026 |
| Elaborado por | Equipo del proyecto, Universidad Tecnológica de Pereira (UTP) |
| Norma de referencia | ISO/IEC/IEEE 29148, estructura de contenido de la SRS |
| Licencia del producto | MIT |

**Historial de versiones**

| Versión | Fecha | Cambio |
|---|---|---|
| 0.1 | 12-oct-2026 | Borrador inicial con RF, RNF y RN |
| 0.2 | 12-oct-2026 | Reestructurado según la SRS de ISO/IEC/IEEE 29148, con atributos, verificación y trazabilidad |
| 0.3 | 13-oct-2026 | Depuración del documento para la entrega |
| 0.4 | 13-oct-2026 | Se eliminaron los RF de modo mini y ampliado del reproductor, agregar canción por enlace, catálogo compartido con caché de búsquedas y duplicar playlist, junto con los RNF y RN que dependían de ellos. Se renumeraron los RF, RNF, RN y TBD restantes |

**Nota de aplicación de la norma.** Este documento adopta la estructura de contenido de la SRS de ISO/IEC/IEEE 29148 y sus reglas de redacción de requisitos. Es una alineación con la norma, no una certificación de conformidad.

---

## Contenido

1. Introducción
2. Referencias
3. Requisitos específicos
4. Verificación
5. Apéndices

---

## 1. Introducción

### 1.1 Propósito

Este documento especifica los requisitos del sistema con el detalle suficiente para que el equipo lo diseñe, lo implemente y lo pruebe, y para que el docente evaluador verifique su cumplimiento. Es la base de los criterios de aceptación de las entregas del curso.

Audiencia: equipo de desarrollo, docente evaluador y operador del sistema.

### 1.2 Alcance

**Producto:** aplicación web que reproduce música buscada en YouTube, con cuentas de usuario, playlists, registro de escucha y recomendaciones.

**El sistema hará:**

- Buscar y reproducir canciones mediante el reproductor embebido de YouTube.
- Gestionar la reproducción (reproducir, pausar, siguiente, anterior, progreso, volumen, cola, aleatorio y repetir).
- Gestionar playlists y favoritos, y permitir el uso como invitado sin cuenta.
- Gestionar cuentas con correo y contraseña, con un onboarding de géneros y artistas.
- Registrar el tiempo de escucha y generar recomendaciones con reglas estáticas, sin aprendizaje automático.
- Generar usuarios demo simulados y reproducibles.

**El sistema no hará (fuera de alcance de esta versión):**

- Aprendizaje automático, descarga de audio, modo offline, ecualizador, gapless ni crossfade.
- Inicio de sesión con redes sociales ni recuperación de contraseña (ver TBD-09).
- Reproducción de archivos de audio propios del usuario.

**Objetivos:** ofrecer una experiencia de reproducción y descubrimiento de música simple y atractiva, que funcione en escritorio y en celular, y que sirva de base académica para aplicar patrones de diseño.

### 1.3 Visión general del producto

#### 1.3.1 Perspectiva del producto

El producto es un sistema autónomo desplegado con Docker Compose en tres servicios (frontend, backend y base de datos), que depende de dos APIs externas de YouTube.

```mermaid
flowchart LR
  U["Usuario: invitado o registrado"] -->|HTTPS| FE["Frontend estático (Nginx)"]
  FE -->|"REST JSON"| BE["Backend FastAPI (monolito modular)"]
  BE --> DB[("PostgreSQL (volumen Docker)")]
  BE -->|"Data API v3, clave del proyecto"| YT[("YouTube Data API")]
  FE -->|"IFrame Player API"| YP[("Reproductor embebido de YouTube")]
```

**APIs de YouTube utilizadas**

| API | Recurso | Para qué se usa |
|---|---|---|
| YouTube Data API v3 | `search.list` | Buscar canciones por texto dentro de la categoría música |
| YouTube Data API v3 | `videos.list` | Obtener por lotes el título, canal, duración, vistas, likes y miniaturas de las canciones |
| YouTube Data API v3 | `playlistItems.list` | Leer las playlists semilla para llenar el catálogo |
| YouTube IFrame Player API | Reproductor embebido | Reproducir, pausar, desplazar y controlar el volumen desde la interfaz |

**Módulos del backend:** `auth`, `catalog`, `playlists`, `listening`, `recommendations` y la herramienta de línea de comandos `simulation`. **Módulos del frontend:** `player` (control del reproductor) y `ui`.

#### 1.3.2 Funciones del producto

| Grupo | Resumen | Requisitos |
|---|---|---|
| Reproducción | Controles, cola, modos y pistas no reproducibles | RF-001 a RF-009 |
| Búsqueda y catálogo | Búsqueda, género e imágenes | RF-010 a RF-012 |
| Playlists | Crear, editar y favoritos | RF-013 a RF-016 |
| Usuarios | Registro, sesión, invitado, onboarding y privacidad | RF-017 a RF-022 |
| Escucha y recomendaciones | Registro, resumen, recomendaciones y simulación | RF-023 a RF-028 |

#### 1.3.3 Características de los usuarios

| Clase | Descripción | Privilegios | Nivel técnico |
|---|---|---|---|
| Invitado | Usa el sistema sin cuenta | Buscar, reproducir, cola y playlists locales; nada se guarda en el servidor | Ninguno |
| Usuario registrado | Tiene cuenta con correo y contraseña | Todo lo anterior, más playlists y favoritos persistentes, historial y recomendaciones personalizadas | Ninguno |
| Operador | Despliega y mantiene el sistema | Configura variables de entorno, la clave de YouTube y la base de datos | Básico en Docker y Linux |

#### 1.3.4 Limitaciones

- La reproducción se realiza únicamente con el reproductor embebido de YouTube (IFrame Player API).
- La cuota diaria de la YouTube Data API es limitada: la búsqueda cuesta 100 unidades y la consulta de detalles 1 (ver RNF-024).
- Algunos videos no se pueden reproducir de forma embebida o están restringidos por región o edad.
- Los navegadores exigen una interacción del usuario antes de iniciar el primer sonido.
- No existe modo offline ni reproducción en segundo plano garantizada.

#### 1.3.5 Supuestos y dependencias

Ver el Apéndice B.

### 1.4 Definiciones, acrónimos y abreviaturas

| Término | Definición |
|---|---|
| Invitado | Visitante que usa el sistema sin autenticarse |
| Pista o canción | Video de música de YouTube registrado en el catálogo |
| Catálogo | Conjunto global de canciones y metadatos almacenados, compartido por todos los usuarios |
| Cola | Lista ordenada de pistas pendientes de reproducir |
| Playlist | Lista de pistas con nombre creada por un usuario |
| Género | Categoría musical de una lista cerrada definida por el equipo |
| Playlist semilla | Playlist pública de YouTube elegida por el equipo para llenar el catálogo con un género asignado |
| Onboarding | Selección inicial de géneros y artistas al crear la cuenta |
| Evento de escucha | Registro del tiempo realmente reproducido de una pista por un usuario |
| Pista omitida | Pista de la que se escuchó menos de 30 s (RN-005) |
| Cuota | Unidades diarias de uso permitidas por la clave de la YouTube Data API |
| Proveedor | Componente que entrega canciones y metadatos (YouTube o simulado) |
| Semilla aleatoria | Número que fija la secuencia pseudoaleatoria para reproducir una simulación |
| MoSCoW | Priorización: Must (Alta), Should (Media), Could (Baja) |
| SRS | Software Requirements Specification |
| TBD | Por determinar: decisión pendiente (ver Apéndice C) |
| API, REST, JSON | Interfaz de programación, estilo de servicios web e intercambio de datos |
| CORS, XSS | Compartición de recursos entre orígenes, y ataque de inyección de scripts |
| WCAG | Pautas de accesibilidad para el contenido web |
| OpenAPI | Formato estándar de descripción de APIs REST |

### 1.5 Convenciones del documento

- Se usa «deberá» en los requisitos obligatorios (prioridad Alta y Media) y «podrá» en los opcionales (prioridad Baja).
- Cada requisito tiene un identificador único: `RF-###` (funcionales), `RNF-###` (no funcionales) y `RN-###` (reglas de negocio).
- **Prioridad:** Alta (Must), Media (Should), Baja (Could).
- **Verificación:** I = inspección, A = análisis, D = demostración, T = prueba (ver sección 4).
- **Fuente:** necesidad de las partes interesadas (NEC-##) del Apéndice A.1.
- Los criterios de aceptación usan el formato Dado/Cuando/Entonces.
- Los parámetros marcados como configurables viven en un archivo de configuración, no en el código.

---

## 2. Referencias

1. ISO/IEC/IEEE 29148, *Systems and software engineering: Life cycle processes: Requirements engineering*.
2. Google, *YouTube Data API v3*, documentación oficial.
3. Google, *YouTube IFrame Player API*, documentación oficial.
4. W3C, *Web Content Accessibility Guidelines (WCAG) 2.1*.
5. República de Colombia, *Ley 1581 de 2012*, protección de datos personales.
6. OWASP, *Top 10*, riesgos de seguridad en aplicaciones web.
7. Docker, *Compose specification*.
8. Open Source Initiative, *Licencia MIT*.

---

## 3. Requisitos específicos

### 3.1 Interfaces externas

#### 3.1.1 Interfaces de usuario

| ID | Enunciado | Prioridad | Verif. | Fuente |
|---|---|---|---|---|
| RNF-001 | La interfaz deberá adaptarse a anchos de ventana de 360 a 1920 px sin desplazamiento horizontal de la página, con elementos interactivos de al menos 44 × 44 px en pantallas táctiles. | Alta | T, D | NEC-06 |
| RNF-002 | La interfaz deberá funcionar en las dos últimas versiones estables de Chrome, Firefox, Edge y Safari de escritorio, y en Chrome para Android y Safari para iOS. | Alta | T | NEC-06 |

#### 3.1.2 Interfaces de hardware

El sistema no define interfaces de hardware propias. Requiere un dispositivo con navegador, salida de audio y conexión a internet.

#### 3.1.3 Interfaces de software

| ID | Enunciado | Prioridad | Verif. | Fuente |
|---|---|---|---|---|
| RNF-003 | El sistema deberá consumir la YouTube Data API v3 únicamente desde el backend, con la clave leída desde una variable de entorno, usando los recursos `search`, `videos` y `playlistItems`. | Alta | I, T | NEC-09 |
| RNF-004 | El sistema deberá reproducir el contenido mediante la YouTube IFrame Player API. | Alta | I, D | NEC-09 |
| RNF-005 | El backend deberá exponer una API REST con intercambio JSON, documentada automáticamente en formato OpenAPI. | Alta | I, T | NEC-08 |

#### 3.1.4 Interfaces de comunicaciones

| ID | Enunciado | Prioridad | Verif. | Fuente |
|---|---|---|---|---|
| RNF-006 | Las comunicaciones del cliente con el sistema deberán usar HTTPS (TLS 1.2 o superior) en producción, JSON codificado en UTF-8 y códigos de estado HTTP estándar. | Alta | I, T | NEC-07 |

### 3.2 Funciones (requisitos funcionales)

#### 3.2.1 Reproducción

**RF-001 · Reproducir canción**
- **Enunciado:** el sistema deberá iniciar la reproducción de la canción que el usuario seleccione desde los resultados de búsqueda, una playlist o la cola, mediante el reproductor embebido de YouTube.
- **Prioridad:** Alta · **Verificación:** T, D · **Fuente:** NEC-02
- **Criterio de aceptación:** dado un usuario con una canción seleccionada, cuando pulsa reproducir, entonces el reproductor pasa al estado «reproduciendo» y el control cambia a pausa.

**RF-002 · Pausar y reanudar**
- **Enunciado:** el sistema deberá permitir pausar la reproducción en curso y reanudarla desde la misma posición.
- **Prioridad:** Alta · **Verificación:** T, D · **Fuente:** NEC-02
- **Criterio de aceptación:** dada una canción en reproducción, cuando pulsa pausa y luego reproducir, entonces la reproducción continúa desde la posición donde se detuvo (con una diferencia máxima de 1 s).

**RF-003 · Siguiente canción**
- **Enunciado:** el sistema deberá reproducir la siguiente pista de la cola o playlist activa al pulsar «siguiente» y al terminar la pista actual.
- **Prioridad:** Alta · **Verificación:** T · **Fuente:** NEC-02
- **Criterio de aceptación:** dada una cola de 3 canciones con la primera sonando, cuando pulsa siguiente, entonces suena la segunda; dada la última pista sin repetición activa, cuando termina, entonces el reproductor se detiene.

**RF-004 · Canción anterior**
- **Enunciado:** el sistema deberá, al pulsar «anterior», reiniciar la pista si han transcurrido más de 5 s de reproducción, y reproducir la pista anterior de la cola si han transcurrido 5 s o menos; si no existe pista anterior, deberá reiniciar la actual. El umbral es configurable (RN-001).
- **Prioridad:** Alta · **Verificación:** T · **Fuente:** NEC-02
- **Criterio de aceptación:** dada una canción con 8 s reproducidos, cuando pulsa anterior, entonces se reinicia; dada una con 3 s reproducidos y una pista previa en la cola, cuando pulsa anterior, entonces suena la pista previa.

**RF-005 · Progreso y desplazamiento**
- **Enunciado:** el sistema deberá mostrar el tiempo transcurrido y el total de la pista, y permitir desplazarse a cualquier punto mediante una barra de progreso.
- **Prioridad:** Alta · **Verificación:** T, D · **Fuente:** NEC-02
- **Criterio de aceptación:** dada una canción de 200 s, cuando el usuario ubica la barra al 50 %, entonces la reproducción continúa desde 100 s (con una diferencia máxima de 2 s).

**RF-006 · Volumen y silencio**
- **Enunciado:** el sistema deberá permitir ajustar el volumen en un rango de 0 a 100, silenciar y restablecer el sonido, y conservar el último valor entre visitas desde el mismo navegador. El valor inicial por defecto es 100.
- **Prioridad:** Alta · **Verificación:** T, D · **Fuente:** NEC-02
- **Criterio de aceptación:** cuando el usuario fija el volumen en 40 y recarga la página, entonces el control muestra 40 y el audio respeta ese nivel.

**RF-007 · Aleatorio y repetir**
- **Enunciado:** el sistema deberá ofrecer los modos aleatorio, repetir una pista y repetir todas las pistas de la lista, que pueden combinarse según RN-011.
- **Prioridad:** Media · **Verificación:** T · **Fuente:** NEC-02
- **Criterio de aceptación:** con «repetir una» activo, cuando la pista termina, entonces vuelve a reproducirse la misma pista.

**RF-008 · Cola de reproducción**
- **Enunciado:** el sistema deberá permitir agregar una pista a la cola como siguiente o al final, quitar pistas y reordenarlas.
- **Prioridad:** Media · **Verificación:** T · **Fuente:** NEC-02
- **Criterio de aceptación:** cuando el usuario agrega una canción como «siguiente», entonces es la que suena justo después de la actual.

**RF-009 · Pistas no reproducibles**
- **Enunciado:** el sistema deberá, ante un error de reproducción (video eliminado, no embebible o restringido), mostrar un aviso breve, marcar la pista como no reproducible y pasar a la siguiente de la cola.
- **Prioridad:** Alta · **Verificación:** T · **Fuente:** NEC-01
- **Criterio de aceptación:** dado un video no embebible en la cola, cuando el reproductor devuelve el error, entonces se muestra el aviso, la pista queda marcada y suena la siguiente.

#### 3.2.2 Búsqueda y catálogo

**RF-010 · Buscar canciones**
- **Enunciado:** el sistema deberá permitir buscar canciones por texto (mínimo 2 caracteres) y devolver hasta 20 resultados de la categoría música reproducibles de forma embebida, con miniatura, título, artista y duración.
- **Prioridad:** Alta · **Verificación:** T, D · **Fuente:** NEC-01
- **Criterio de aceptación:** dada la consulta «rock», cuando el usuario busca, entonces recibe hasta 20 resultados con sus cuatro datos; dada una consulta de 1 carácter, entonces recibe un mensaje de validación y no se consulta a YouTube.

**RF-011 · Género de cada canción**
- **Enunciado:** el sistema deberá asignar a cada canción un género de la lista cerrada, en este orden: el de la playlist semilla de origen, el heredado del artista, el equivalente a la categoría de tema de YouTube, o «sin clasificar». Deberá registrar el origen de esa asignación.
- **Prioridad:** Alta · **Verificación:** T, I · **Fuente:** NEC-05
- **Criterio de aceptación:** dada una canción importada desde una playlist semilla de rock, entonces su género es rock y su origen es «semilla».

**RF-012 · Imágenes de canciones**
- **Enunciado:** el sistema deberá mostrar miniaturas de las canciones en resultados, listas y reproductor, con carga diferida, dimensiones reservadas y una imagen de respaldo si falla la carga.
- **Prioridad:** Media · **Verificación:** T, D · **Fuente:** NEC-06
- **Criterio de aceptación:** dada una miniatura cuya URL falla, cuando se intenta cargar, entonces se muestra la imagen de respaldo sin alterar el diseño de la lista.

#### 3.2.3 Playlists

**RF-013 · Crear playlist**
- **Enunciado:** el sistema deberá permitir crear playlists con un nombre de 1 a 80 caracteres. Para el invitado, la playlist existe solo en su navegador; para el usuario registrado, se guarda en la base de datos.
- **Prioridad:** Alta · **Verificación:** T, D · **Fuente:** NEC-03, NEC-04
- **Criterio de aceptación:** dado un usuario, cuando crea una playlist con un nombre válido, entonces aparece en su biblioteca; dado un nombre vacío, entonces se rechaza con un mensaje.

**RF-014 · Agregar y quitar canciones**
- **Enunciado:** el sistema deberá permitir agregar canciones a una playlist, que se añaden al final, y quitarlas; si la canción ya está en la playlist, deberá solicitar confirmación antes de duplicarla.
- **Prioridad:** Alta · **Verificación:** T · **Fuente:** NEC-03
- **Criterio de aceptación:** dada una playlist que contiene la canción X, cuando se intenta agregar X de nuevo, entonces se pide confirmación y, si se rechaza, no se duplica.

**RF-015 · Renombrar, reordenar y eliminar playlist**
- **Enunciado:** el sistema deberá permitir renombrar una playlist, reordenar sus canciones y eliminarla con confirmación previa.
- **Prioridad:** Media · **Verificación:** T · **Fuente:** NEC-03
- **Criterio de aceptación:** cuando el usuario confirma la eliminación de una playlist, entonces desaparece de su biblioteca y sus canciones no se eliminan del catálogo.

**RF-016 · Favoritos**
- **Enunciado:** el sistema deberá permitir al usuario registrado marcar y desmarcar canciones como favoritas y consultar su lista de favoritos.
- **Prioridad:** Media · **Verificación:** T · **Fuente:** NEC-03
- **Criterio de aceptación:** cuando el usuario marca una canción como favorita, entonces aparece en su lista de favoritos y permanece tras cerrar sesión y volver a iniciarla.

#### 3.2.4 Usuarios y sesión

**RF-017 · Registro**
- **Enunciado:** el sistema deberá permitir registrar una cuenta con correo electrónico y contraseña (mínimo 8 caracteres), y rechazar correos con formato inválido o ya registrados.
- **Prioridad:** Alta · **Verificación:** T · **Fuente:** NEC-04
- **Criterio de aceptación:** dado un correo ya registrado, cuando se intenta registrar de nuevo, entonces el sistema responde con un error de conflicto y no crea otra cuenta.

**RF-018 · Inicio y cierre de sesión**
- **Enunciado:** el sistema deberá autenticar al usuario con su correo y contraseña y permitir cerrar la sesión. Ante credenciales incorrectas, deberá mostrar un mensaje genérico que no revele si el correo existe.
- **Prioridad:** Alta · **Verificación:** T · **Fuente:** NEC-04
- **Criterio de aceptación:** dadas credenciales incorrectas, cuando intenta iniciar sesión, entonces recibe el mismo mensaje tanto si el correo existe como si no.

**RF-019 · Modo invitado**
- **Enunciado:** el sistema deberá permitir buscar, reproducir, usar la cola y crear playlists locales sin autenticación, mostrando un botón «Iniciar sesión» en una esquina y un aviso de que lo creado se pierde al cerrar la pestaña.
- **Prioridad:** Alta · **Verificación:** T, D · **Fuente:** NEC-04
- **Criterio de aceptación:** dado un invitado con una playlist creada, cuando cierra la pestaña y vuelve a abrir el sistema, entonces la playlist ya no existe.

**RF-020 · Importar datos de invitado**
- **Enunciado:** el sistema deberá ofrecer al invitado que inicia sesión o se registra importar sus playlists locales a su cuenta.
- **Prioridad:** Media · **Verificación:** T · **Fuente:** NEC-04
- **Criterio de aceptación:** dado un invitado con una playlist local, cuando inicia sesión y acepta la importación, entonces la playlist queda guardada en su cuenta.

**RF-021 · Onboarding de preferencias**
- **Enunciado:** el sistema deberá, tras el primer registro, presentar la selección de 3 a 5 géneros de la lista cerrada y de artistas del catálogo pertenecientes a esos géneros, guardar la elección y permitir omitir el paso.
- **Prioridad:** Alta · **Verificación:** T, D · **Fuente:** NEC-05
- **Criterio de aceptación:** dado un usuario nuevo que eligió rock y salsa, cuando abre su pantalla de inicio, entonces ve recomendaciones de esos géneros sin haber escuchado ninguna canción.

**RF-022 · Privacidad de datos**
- **Enunciado:** el sistema deberá permitir al usuario exportar sus datos en formato JSON y eliminar su cuenta con todos sus datos asociados (RN-015).
- **Prioridad:** Media · **Verificación:** T · **Fuente:** NEC-07
- **Criterio de aceptación:** cuando el usuario confirma la eliminación de su cuenta, entonces se borran su historial, playlists, favoritos y preferencias, y no puede iniciar sesión de nuevo.

#### 3.2.5 Escucha y recomendaciones

**RF-023 · Registro de escucha**
- **Enunciado:** el sistema deberá registrar, para el usuario registrado, el tiempo realmente reproducido de cada pista (sin contar pausas ni desplazamientos), con su duración, fecha y si fue omitida.
- **Prioridad:** Alta · **Verificación:** T · **Fuente:** NEC-05
- **Criterio de aceptación:** dada una pista de 200 s, cuando el usuario la escucha 95 s y la pausa, entonces se guarda un evento con 95 s y una fracción de 0,475.

**RF-024 · Historial y resumen de escucha**
- **Enunciado:** el sistema deberá mostrar el historial reciente y un resumen con los 5 géneros y los artistas más escuchados, con su porcentaje, calculados según RN-006.
- **Prioridad:** Media · **Verificación:** T · **Fuente:** NEC-05
- **Criterio de aceptación:** dado un historial de rock 600 s, pop 300 s y salsa 200 s, cuando pide su resumen, entonces el género número 1 es rock y el listado va ordenado por segundos.

**RF-025 · Recomendaciones iniciales**
- **Enunciado:** el sistema deberá generar recomendaciones para un usuario sin historial a partir de las preferencias de su onboarding, según RN-007 y RN-008.
- **Prioridad:** Alta · **Verificación:** T · **Fuente:** NEC-05
- **Criterio de aceptación:** dado un usuario sin eventos de escucha con preferencia por rock, cuando abre su inicio, entonces recibe canciones y artistas populares de rock.

**RF-026 · Recomendaciones por escucha**
- **Enunciado:** el sistema deberá recomendar al usuario con historial artistas del género principal que aún no ha escuchado y las canciones con más vistas de ese género que no ha escuchado, dedicando el 30 % de la lista a los géneros 2 y 3.
- **Prioridad:** Alta · **Verificación:** T · **Fuente:** NEC-05
- **Criterio de aceptación:** dado que su género número 1 es rock y que ya escuchó al artista A, cuando pide recomendaciones, entonces recibe artistas de rock distintos de A, ordenados por vistas.

**RF-027 · Recomendaciones para invitados**
- **Enunciado:** el sistema deberá mostrar al invitado las canciones con más vistas del catálogo.
- **Prioridad:** Media · **Verificación:** T · **Fuente:** NEC-05
- **Criterio de aceptación:** dado un invitado, cuando abre el inicio, entonces ve el listado de las canciones del catálogo ordenado por vistas.

**RF-028 · Usuarios demo y simulación**
- **Enunciado:** el sistema deberá incluir una herramienta de línea de comandos que genere usuarios demo y eventos de escucha simulados, reproducibles mediante una semilla aleatoria y marcados como simulados (RN-014).
- **Prioridad:** Media · **Verificación:** T, D · **Fuente:** NEC-10
- **Criterio de aceptación:** dada la semilla 42 y 20 usuarios, cuando se ejecuta la herramienta dos veces, entonces genera exactamente los mismos eventos en ambas ejecuciones.

### 3.3 Requisitos de usabilidad

| ID | Enunciado | Prioridad | Verif. | Fuente |
|---|---|---|---|---|
| RNF-007 | La interfaz deberá cumplir el nivel AA de WCAG 2.1 en navegación por teclado, contraste de color y etiquetas ARIA en los controles del reproductor. | Media | I, T | NEC-06 |
| RNF-008 | El sistema deberá mostrar un indicador visual en toda operación que tarde más de 300 ms, y mensajes de error en lenguaje claro sin detalles técnicos. | Alta | T, D | NEC-06 |
| RNF-009 | Un usuario deberá poder reproducir una canción desde la pantalla de inicio en no más de 3 interacciones (clic o toque). | Media | D | NEC-06 |

### 3.4 Requisitos de desempeño

| ID | Enunciado | Prioridad | Verif. | Fuente |
|---|---|---|---|---|
| RNF-010 | Las consultas resueltas desde la base de datos deberán responder en menos de 500 ms (percentil 95) con 50 usuarios concurrentes. | Media | T | NEC-06 |
| RNF-011 | Los controles de pausa, reanudar y volumen deberán responder en menos de 200 ms desde la acción del usuario. | Alta | T | NEC-02 |
| RNF-012 | El inicio de la reproducción deberá ocurrir en menos de 3 s en el 95 % de los casos con conexión de al menos 10 Mbps (tiempo dependiente de YouTube). | Media | T | NEC-02 |
| RNF-013 | La carga inicial de JavaScript y CSS no deberá superar 500 KB comprimidos, con imágenes de carga diferida. | Media | T | NEC-06 |
| RNF-014 | El cliente no deberá consultar el progreso del reproductor con una frecuencia mayor a 1 vez por segundo. | Baja | I | NEC-06 |

### 3.5 Requisitos lógicos de la base de datos

| ID | Enunciado | Prioridad | Verif. | Fuente |
|---|---|---|---|---|
| RNF-015 | La base de datos deberá garantizar integridad referencial mediante claves foráneas y unicidad del correo (normalizado en minúsculas) y del identificador de video. | Alta | I, T | NEC-07 |
| RNF-016 | Los datos de PostgreSQL deberán residir en un volumen persistente de Docker y sobrevivir al reinicio y a la recreación de los contenedores. | Alta | D, T | NEC-08 |
| RNF-017 | Los cambios en el esquema deberán aplicarse mediante migraciones versionadas (herramienta por confirmar, TBD-02). | Alta | I | NEC-08 |

**Modelo lógico de datos (entidades principales)**

| Entidad | Atributos principales | Restricciones |
|---|---|---|
| `users` | id, email, password_hash, created_at | email único |
| `artists` | id, name | name normalizado único |
| `genres` | id, code, name | lista cerrada |
| `tracks` | video_id, title, artist_id, genre_id, genre_source, duration_s, view_count, like_count, thumbnail_url, is_embeddable | video_id único |
| `genre_seeds` | playlist_id, genre_id | playlist_id único |
| `user_preferences` | user_id, kind (género o artista), ref_id, initial_weight | (user_id, kind, ref_id) único |
| `listening_events` | id, user_id, video_id, started_at, seconds_listened, duration_s, skipped, session_id, is_simulated | seconds_listened ≥ 0 |
| `playlists` | id, user_id, name, created_at | máx. 50 por usuario (RN-010) |
| `playlist_tracks` | playlist_id, video_id, position | máx. 500 por playlist (RN-010) |
| `favorites` | user_id, video_id | par único |

### 3.6 Restricciones de diseño

| ID | Enunciado | Prioridad | Verif. | Fuente |
|---|---|---|---|---|
| RNF-018 | El sistema deberá implementarse con Python 3 y FastAPI en el backend, HTML, CSS y JavaScript en el frontend (framework por confirmar, TBD-01) y PostgreSQL como base de datos. | Alta | I | NEC-08 |
| RNF-019 | El despliegue deberá usar Docker Compose con tres servicios: backend, frontend y base de datos. | Alta | I, D | NEC-08 |
| RNF-020 | El backend deberá estructurarse como monolito modular con los módulos `auth`, `catalog`, `playlists`, `listening` y `recommendations`, que dependen unos de otros solo a través de interfaces definidas. | Alta | I | NEC-10 |
| RNF-021 | El diseño deberá aplicar patrones de diseño creacionales, estructurales y de comportamiento, definidos a medida que avanza el desarrollo y documentados en un documento de diseño aparte. | Alta | I | NEC-10 |
| RNF-022 | El repositorio deberá ser público con licencia MIT y no deberá contener claves ni credenciales; deberá incluir un archivo `.env.example`. | Alta | I | NEC-08 |

### 3.7 Atributos del sistema

#### 3.7.1 Confiabilidad

| ID | Enunciado | Prioridad | Verif. | Fuente |
|---|---|---|---|---|
| RNF-023 | Un error o una caída de YouTube no deberá detener la aplicación; el sistema deberá mostrar un mensaje claro y registrar el error. | Alta | T | NEC-09 |
| RNF-024 | Si se agota la cuota diaria, el sistema deberá seguir operando con el catálogo almacenado y avisar que la búsqueda nueva no está disponible. | Alta | T | NEC-09 |

#### 3.7.2 Disponibilidad

| ID | Enunciado | Prioridad | Verif. | Fuente |
|---|---|---|---|---|
| RNF-025 | Cada servicio de Docker Compose deberá declarar un chequeo de salud y una política de reinicio automático. En esta versión no se define un acuerdo de nivel de servicio. | Media | I, D | NEC-08 |

#### 3.7.3 Seguridad

| ID | Enunciado | Prioridad | Verif. | Fuente |
|---|---|---|---|---|
| RNF-026 | Las contraseñas deberán almacenarse con un algoritmo de hash robusto (Argon2id o bcrypt) y nunca en claro ni en los registros. | Alta | I, T | NEC-07 |
| RNF-027 | Las sesiones o tokens deberán tener caducidad (mecanismo por confirmar, TBD-04). | Alta | T | NEC-07 |
| RNF-028 | El sistema deberá validar todas las entradas, sanitizar el texto que provenga de YouTube para evitar XSS y usar consultas parametrizadas. | Alta | I, T | NEC-07 |
| RNF-029 | El sistema deberá limitar los intentos de inicio de sesión a 5 por minuto por dirección IP y por correo (valor configurable). | Media | T | NEC-07 |
| RNF-030 | El backend deberá restringir CORS a los orígenes autorizados y enviar las cabeceras de seguridad básicas. | Media | I, T | NEC-07 |
| RNF-031 | La clave de YouTube y las credenciales deberán configurarse mediante variables de entorno. | Alta | I | NEC-08 |

#### 3.7.4 Privacidad

| ID | Enunciado | Prioridad | Verif. | Fuente |
|---|---|---|---|---|
| RNF-032 | El sistema deberá recolectar solo los datos necesarios, informar al usuario y obtener su aceptación al registrarse, y permitir su eliminación. Se deberá validar el cumplimiento de la Ley 1581 de 2012. | Alta | I, A | NEC-07 |

#### 3.7.5 Mantenibilidad

| ID | Enunciado | Prioridad | Verif. | Fuente |
|---|---|---|---|---|
| RNF-033 | La lógica de dominio deberá tener al menos 70 % de cobertura de pruebas automatizadas, y el sistema deberá incluir un proveedor simulado que permita ejecutar las pruebas sin llamar a YouTube. | Alta | T, I | NEC-10 |
| RNF-034 | El sistema deberá generar registros estructurados con nivel de severidad y sin datos personales sensibles. | Media | I | NEC-08 |

#### 3.7.6 Portabilidad

| ID | Enunciado | Prioridad | Verif. | Fuente |
|---|---|---|---|---|
| RNF-035 | El comando `docker compose up` deberá levantar un sistema funcional en Linux x86_64 sin más pasos manuales que definir las variables de entorno. | Alta | D | NEC-08 |
| RNF-036 | Los formatos y códecs de audio los resuelve el reproductor de YouTube. El sistema no ofrece modo offline ni descargas, y no garantiza la reproducción en segundo plano. | Alta | I | NEC-09 |

### 3.8 Reglas de negocio (información de soporte)

| ID | Regla | Justificación | Req. relacionados | Verif. |
|---|---|---|---|---|
| RN-001 | Anterior: si pasaron más de 5 s se reinicia la pista; si pasaron 5 s o menos, se va a la anterior. El umbral es configurable. | Convención de los reproductores | RF-004 | T |
| RN-002 | El invitado no persiste contenido en el servidor: sus playlists viven en el navegador y se pierden al cerrar la pestaña, con un aviso visible. Las preferencias de interfaz (por ejemplo el volumen) no se consideran datos de usuario. | Decisión del equipo | RF-013, RF-019 | T |
| RN-003 | Las playlists, favoritos, preferencias e historial del usuario registrado se guardan en la base de datos. | Persistencia por cuenta | RF-013, RF-016, RF-023 | T |
| RN-004 | El correo es único y se normaliza a minúsculas; la contraseña tiene al menos 8 caracteres. | Seguridad básica | RF-017 | T |
| RN-005 | Un evento de escucha es omitido si se escucharon menos de 30 s. Las omitidas no suman al puntaje (umbral configurable). | Un salto rápido indica rechazo | RF-023, RF-024 | T |
| RN-006 | Puntaje de un género = suma de los segundos escuchados × 0,5^(días/14), de modo que lo reciente pesa más. | Relevancia reciente | RF-024, RF-026 | T, A |
| RN-007 | Cada género elegido en el onboarding suma 10 minutos virtuales y cada artista 5 minutos a su género. Ese peso se reduce a la mitad por cada 120 minutos de escucha real. | Arranque en frío | RF-021, RF-025 | T |
| RN-008 | Tipo de recomendación según el usuario: sin sesión, populares; con preferencias y sin historial, preferencias declaradas; con historial, escucha real más preferencias. | Recomendar según los datos disponibles | RF-025, RF-026, RF-027 | T |
| RN-009 | Toda canción debe tener un género de la lista cerrada. Las «sin clasificar» no entran en las recomendaciones por género. | Calidad de las recomendaciones | RF-011, RF-026 | T |
| RN-010 | Límite por usuario: 50 playlists y 500 canciones por playlist (configurable). | Protección de recursos | RF-013, RF-014 | T |
| RN-011 | El modo aleatorio no repite una pista hasta recorrer todas las de la lista o cola. | Experiencia de reproducción | RF-007 | T |
| RN-012 | Los videos no embebibles se marcan y se excluyen de nuevos resultados; al fallar uno, se salta al siguiente. | Evitar pistas rotas | RF-009, RF-010 | T |
| RN-013 | El repositorio es público con licencia MIT y no contiene claves. Quien despliegue el sistema usa su propia clave de API. | Publicación abierta | RNF-022 | I |
| RN-014 | Los usuarios y eventos simulados llevan una marca y no se mezclan con las métricas reales. | Integridad de los datos | RF-028 | T |
| RN-015 | Al eliminar la cuenta se borran sus eventos, preferencias, favoritos y playlists. | Privacidad | RF-022, RNF-032 | T |

---

## 4. Verificación

### 4.1 Métodos

| Código | Método | Aplicación |
|---|---|---|
| I | Inspección | Revisión de código, configuración y documentos (por ejemplo, ausencia de claves en el repositorio) |
| A | Análisis | Cálculos y revisión de fórmulas (por ejemplo, puntaje de géneros) |
| D | Demostración | Ejecución guiada del sistema, observando su comportamiento |
| T | Prueba | Pruebas automatizadas o manuales con datos y resultados esperados |

### 4.2 Niveles y entornos de prueba

| Nivel | Qué verifica | Entorno | Herramientas sugeridas |
|---|---|---|---|
| Unitarias | Lógica de dominio: puntajes, regla de «anterior», selección del tipo de recomendación | Local, sin red | pytest |
| Integración | Endpoints y base de datos con el proveedor simulado | Docker Compose de pruebas | pytest, httpx |
| Aceptación | Los criterios Dado/Cuando/Entonces de cada RF | Entorno completo con el proveedor simulado | pytest-bdd o escenarios manuales |
| Interfaz y accesibilidad | RNF-001, RNF-002, RNF-007 | Navegadores reales | Lighthouse, axe |
| Carga | RNF-010 | Entorno de pruebas | Locust |

Las pruebas automatizadas no deben llamar a la API real de YouTube; se usa el proveedor simulado (RNF-033). La verificación contra YouTube se hace mediante demostración manual con una clave de desarrollo.

### 4.3 Criterio de cierre

Un requisito se considera verificado cuando su método tiene un resultado aprobado documentado. La matriz de la sección A.2 indica el método de cada RF.

---

## 5. Apéndices

### Apéndice A. Trazabilidad

#### A.1 Necesidades de las partes interesadas

| ID | Necesidad | Parte interesada |
|---|---|---|
| NEC-01 | Escuchar música buscada sin instalar nada | Usuarios |
| NEC-02 | Controlar la reproducción (reproducir, pausar, siguiente, anterior, progreso y volumen) | Usuarios |
| NEC-03 | Organizar la música en playlists y favoritos | Usuarios registrados |
| NEC-04 | Usar el sistema sin registrarse y conservar datos solo con una cuenta | Invitados y usuarios registrados |
| NEC-05 | Recibir recomendaciones desde el inicio y que mejoren con el uso | Usuarios registrados |
| NEC-06 | Interfaz atractiva con imágenes, usable en celular y en escritorio | Usuarios |
| NEC-07 | Privacidad, seguridad y control de los datos personales | Usuarios |
| NEC-08 | Despliegue reproducible y repositorio abierto | Equipo y operador |
| NEC-09 | Operar dentro de la cuota diaria de las APIs de YouTube | Operador |
| NEC-10 | Aplicar patrones de diseño y contar con escenarios de prueba verificables | Docente evaluador y equipo |

#### A.2 Matriz de trazabilidad de requisitos funcionales

| RF | Necesidad | Módulo | Verificación |
|---|---|---|---|
| RF-001 | NEC-02 | player | T, D |
| RF-002 | NEC-02 | player | T, D |
| RF-003 | NEC-02 | player | T |
| RF-004 | NEC-02 | player | T |
| RF-005 | NEC-02 | player | T, D |
| RF-006 | NEC-02 | player | T, D |
| RF-007 | NEC-02 | player | T |
| RF-008 | NEC-02 | player | T |
| RF-009 | NEC-01 | player, catalog | T |
| RF-010 | NEC-01 | catalog | T, D |
| RF-011 | NEC-05 | catalog | T, I |
| RF-012 | NEC-06 | ui | T, D |
| RF-013 | NEC-03, NEC-04 | playlists | T, D |
| RF-014 | NEC-03 | playlists | T |
| RF-015 | NEC-03 | playlists | T |
| RF-016 | NEC-03 | playlists | T |
| RF-017 | NEC-04 | auth | T |
| RF-018 | NEC-04 | auth | T |
| RF-019 | NEC-04 | ui, playlists | T, D |
| RF-020 | NEC-04 | auth, playlists | T |
| RF-021 | NEC-05 | recommendations | T, D |
| RF-022 | NEC-07 | auth | T |
| RF-023 | NEC-05 | listening | T |
| RF-024 | NEC-05 | listening | T |
| RF-025 | NEC-05 | recommendations | T |
| RF-026 | NEC-05 | recommendations | T |
| RF-027 | NEC-05 | recommendations | T |
| RF-028 | NEC-10 | simulation | T, D |

### Apéndice B. Supuestos y dependencias

**Supuestos**

| ID | Supuesto |
|---|---|
| A-01 | Los usuarios disponen de un navegador moderno y conexión a internet |
| A-02 | YouTube mantiene la Data API v3 y la IFrame Player API con su comportamiento actual |
| A-03 | La cuota por defecto es de 10.000 unidades diarias (a verificar en la consola de Google Cloud) |
| A-04 | El docente aceptó el uso de una API externa (confirmado por el equipo) |
| A-05 | El equipo domina Python y FastAPI y tiene conocimientos básicos de HTML, CSS y JavaScript |

**Dependencias**

| ID | Dependencia |
|---|---|
| D-01 | Proyecto de Google Cloud con la YouTube Data API v3 habilitada y una clave de API |
| D-02 | Docker y Docker Compose en el entorno de despliegue |
| D-03 | Playlists públicas de YouTube disponibles para usar como semillas de género |

### Apéndice C. Pendientes de decisión (TBD)

| ID | Pendiente | Propuesta actual |
|---|---|---|
| TBD-01 | Framework del frontend | Vue 3 con Vite, servido como archivos estáticos por Nginx |
| TBD-02 | Herramienta de migraciones | Alembic, ejecutada al iniciar el contenedor |
| TBD-03 | Almacenamiento local del invitado | `sessionStorage` |
| TBD-04 | Mecanismo de sesión | Token de corta duración con renovación, o cookie HttpOnly |
| TBD-05 | Umbral de «anterior» (se escribió «5 minutos» pero se describe en segundos) | 5 segundos |
| TBD-06 | Si el onboarding incluye elegir playlists además de géneros y artistas | Solo géneros y artistas |
| TBD-07 | Lista cerrada de géneros y playlists semilla | 8 a 10 géneros, 1 a 2 playlists por género |
| TBD-08 | Idioma de la interfaz | Español |
| TBD-09 | Recuperación de contraseña | Fuera del alcance de esta versión |

### Apéndice D. Riesgos conocidos

| ID | Riesgo | Mitigación |
|---|---|---|
| R-01 | Agotamiento de la cuota diaria | Catálogo semilla y RNF-024 |
| R-02 | Cambios en las APIs de YouTube | Proveedor de música desacoplado del resto del sistema |
| R-03 | Videos no embebibles o eliminados | RF-009, RN-012 |
| R-04 | Los datos simulados no reflejan gustos reales | Declararlo en la sustentación y marcar los datos (RN-014) |
| R-05 | Filtración de la clave de API | RNF-022 y RNF-031 |
| R-06 | Complejidad del frontend para el equipo | Decidir TBD-01 con criterio de curva de aprendizaje |
| R-07 | Incumplimiento de la normativa de datos personales | RNF-032, RF-022 y RN-015 |
