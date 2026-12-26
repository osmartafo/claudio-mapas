# Mapa de funciones de STORY

Bot de Telegram que produce videos cortos (curiosidades en 3D, historia con mapas, cortos de terror y de amor) y los
publica en Facebook, Instagram, YouTube y TikTok, a mano o con el piloto automático. Corre en Railway con el
`Dockerfile` (`python -m story.bot`).

Estado revisado: rama `wip-auditoria`, commit base `c3a4f43`. Los números de línea son de ese commit.

## 1. Vista general

```
Telegram ──► bot.py ──► charla.py (Claude Haiku: platicar, ideas)            ──► Anthropic
   ▲            │  └──► charla.transcribir (notas de voz)                     ──► ElevenLabs STT
   │            ▼
   │        fabrica.hacer_video ─► estilos.elegir
   │            ├─ guion:  guionista.py (mapas, curiosidades) / guion_ficcion.py (terror) / amor.py (amor) ──► Anthropic (+búsqueda web)
   │            ├─ voz:    voz.generar / voz.generar_dialogo                  ──► ElevenLabs TTS
   │            ├─ música: musica.componer (numpy + scipy)   efectos: sfx.componer
   │            ├─ imagen: motor.Short (mapas) / ficcion.Corto (cortos) + looks, identidad, broll, relieve
   │            │          3D: tres.render_paralelo (Chromium + three.js)  catálogo: catalogo.py ──► HuggingFace (Objaverse)
   │            │          relieve en alta: relieve.py ──► AWS Terrain Tiles
   │            ├─ render: motor.render ──► ffmpeg
   │            └─ revisión: revisar_final (ffprobe/ffmpeg) ──► monitor.registrar
   │            ▼
   └──── video + botones ──► publicar_en ──► facebook.py (Reels + Instagram) ──► Meta Graph API
                                         ├─► youtube.py  ──► YouTube Data API
                                         └─► tiktok.py   ──► TikTok Content Posting API
piloto_ciclo (cada 60 s) ──► piloto_uno ──► (mismo camino, sin intervención)
monitor.py: servidor HTTP en $PORT (/salud, /errores, /v/<token>.mp4) y registro de errores
ajustes.py: ajustes.json (estilo, piloto, temas, ideas, contadores) en /data o datos_locales/
```

## 2. Módulos

### `story/__init__.py`
Copia cada variable `FRONTERAS_x` a `STORY_x` si la nueva no existe (compatibilidad con el nombre viejo).

### `story/bot.py` (1122 líneas): el bot de Telegram
Estado en memoria: `cola` (asyncio.Lock: un video a la vez), `estado` (qué se produce), `formato` (vertical u
horizontal por chat), `ideas_guardadas` (id de botón → tema), `contador`, `hechos` (n → video, texto, tema,
horizontal; se guarda en `/data/hechos.json` o `hechos.json` en la raíz, últimos 30).

| Función | Qué hace | La llaman |
|---|---|---|
| `autorizado` (72) | Deja pasar si el usuario está en `TELEGRAM_USUARIOS` **o si la lista está vacía** | casi todos los manejadores |
| `explica` (80) | Traduce errores comunes (saldo, llave) a mensajes | producir, platicar, voz, piloto |
| `tarjeta_progreso`, `barra` | Tarjeta de avance del video | producir |
| `botones_ideas` (114) | Botones `idea:N` y guarda N → tema en memoria | dar_ideas, platicar |
| `botones_video` (124) | Botones de publicar, texto, otra versión, look, auditoría | producir, piloto_uno |
| `texto_estilo`, `botones_estilo`, `menu_estilo` | Pantalla de estilo (tipo, look, narrador, voz) | /estilo, texto, botones |
| `texto_piloto`, `botones_piloto`, `menu_piloto` | Pantalla del piloto | /piloto, texto, botones |
| `reintentar_instagram` (257) | Reintenta Instagram a los 10, 30 y 60 min tras error 2207076 | publicar_en |
| `publicar_en` (271) | Publica en fb/ig/yt/tt y arma líneas ✅/❌ con ligas | botones fb/ig/meta/tt, piloto_uno |
| `piloto_ciclo` (300) | Bucle infinito: cada 60 s ve si toca un turno (hora de México, 90 min de tolerancia) | al_arrancar |
| `piloto_uno` (322) | Un video completo del piloto: tema, producción, publicación, reporte | piloto_ciclo, botón `pil:ya` |
| `inicio`, `ayuda`, `ver_estado` | /start, /ayuda, /estado | comandos y teclado |
| `elegir_formato`, `pedir_tema` | Pantallas simples | comandos, texto, botones |
| `pedido_ideas` (483) | Texto que pide 8 ideas sin repetir | dar_ideas, piloto_uno |
| `menu_tipo` (495) | 3 ideas del banco del tipo elegido + "Sorpréndeme"; deja `modo_pendiente` | teclado, botón `tipo:` |
| `dar_ideas` (528) | Pide ideas a la IA (2 intentos) y si no, banco de temas | /ideas, teclado, botón `mas` |
| `platicar` (562) | Manda el texto a `charla.responder`; si pide video, lanza `producir` | texto_libre, voz |
| `texto_libre` (585) | Enruta el texto: teclado, tema pendiente, OAuth de TikTok/YouTube, plática | MessageHandler TEXT |
| `voz` (637) | Baja la nota de voz, la transcribe y platica | MessageHandler VOICE/AUDIO |
| `producir` (656) | Espera la `cola`, corre `hacer_video` en hilo, manda el video con botones | idea, otra, rlook, platicar, comandos |
| `copia_telegram` (718) | Recomprime a menos de 48 MB para Telegram | producir, piloto_uno |
| `botones` (759) | Todos los callbacks: idea, tipo, mas, propio, fmt, aud, est, estsec, pilmenu, muestras, look, rlook, pil, txt, otra, yt, fb, ig, meta, tt | CallbackQueryHandler |
| `cmd_*` | /video, /horizontal, /ideas, /formato, /youtube, /tiktok, /esqueleto, /auditar, /estilo, /piloto | CommandHandler |
| `avisar_actualizacion` (939) | Avisa versión nueva; **enciende el piloto si `ajustes.json` no tiene "piloto"** | al_arrancar |
| `al_arrancar` (966) | Lanza `piloto_ciclo`, avisa, registra comandos | post_init |
| `texto_auditoria` (995) | Formatea esqueleto, auditoría y guion | botón `aud`, /esqueleto, /auditar |
| `main` (1090) | Arranca monitor, catálogo 3D en segundo plano y el bot (polling, `concurrent_updates(True)`) | `python -m story.bot` |

### `story/fabrica.py`: de tema a video
| Función | Qué hace | La llaman |
|---|---|---|
| `SALIDA` (14) | `STORY_SALIDA` o `/data/videos` o `videos/` (el Dockerfile fija `/app/videos`) | — |
| `_slug`, `nombre_carpeta` | Carpeta `AAAAMMDD-HHMM-primeras-6-palabras` | hacer_video |
| `_previa` (27) | Intento anterior (48 h) con el mismo slug para no pagar dos veces | hacer_video |
| `modo_de` (41) | Clasifica el tema: terror, amor, mapas o curiosidades (palabras clave y nombres de país) | bot, hacer_video |
| `hacer_video` (71) | Flujo completo (ver sección 3) | bot.producir, bot.piloto_uno, CLI |
| `revisar_final` (175) | Mide duración, audio, negros, congelados y LUFS; solo registra en monitor | hacer_video |
| `_limpia`, `_dice` (217) | Quita escenas cuya frase no dice la voz | hacer_video |

### Guion
- `guionista.py`: `escribir` (mapas; reintenta compacto con 1 búsqueda), `_escribir` (una llamada en streaming con
  búsqueda web, `STORY_TOKENS`=32000), `escribir_curiosidad` (3 pasos: guion con búsqueda → auditoría Zepfilms →
  dirección 3D), `auditar_texto` (/auditar), `esqueleto` (/esqueleto), `_llamar` (pide JSON; si no llega, repite
  con el doble de tokens), `_una_llamada` (manda `output_config.effort` y lo quita si la API lo rechaza).
  Prompts: `SISTEMA`, `SISTEMA_CURIOSIDADES`, `PASO_GUION`, `PASO_AUDITORIA`, `PASO_DIRECCION`, `DOPAMINA`.
  Servicio: Anthropic (`STORY_MODELO`, por defecto `claude-haiku-5-5`).
- `guion_ficcion.py`: `escribir_ficcion` (corto en 3 pasos, el primero con 2 intentos), `_normalizar_lineas`
  (acepta varias formas de diálogo), `_plantilla`. Prompts `PASO_FICCION`, `PASO_AUDITORIA`, `PASO_DIRECCION`,
  `LEYES`, `ESTRUCTURA_TERROR`, `DOPAMINA_FICCION`. Usa `guionista._llamar`.
- `charla.py`: `responder(chat_id, texto)` (Claude Haiku, `STORY_MODELO_CHARLA`, historial de 16 mensajes por chat,
  regresa respuesta, pedido de video e ideas), `transcribir` (ElevenLabs speech-to-text `scribe_v1`).
- `banco_temas.py`: listas `CURIOSIDADES` (60), `MAPAS` (20), `TERROR` (12), `AMOR` (20) de reserva.
- `cerebros.py`: los dos auditores de contenido (criterio de Zepfilms y de Rexan). `preparar` propone cuatro historias, las califica y escoge una;
  `auditar` lee solo el texto y exige la frase exacta que prueba cada cosa (se comprueba en código). Si la IA falla, el video sigue.
- `humano.py`: ¿suena a persona o a IA? `huellas` mide en código (sin llamadas) fórmulas, frases en espejo, ritmo parejo y arranques repetidos; `VOZ` va en el pedido de los guionistas.
- `mundos.py`: el menú de lugares vivos y acciones de la pareja, y cómo se ve cada quien. Se dibuja en `assets/tres/mundo.html` y
  `assets/tres/mundo/` (`lugares.js`, `gente.js`, `cuerpo.js`, `acciones.js`, `base.js`).
- `amor.py`: cortos de amor. `LUGARES` (detalles de objetos, para Blender), `elegir` (turna parejas y formas), `revisar` (reglas en código), `escribir`, `armar`.
  Modelos fijos en `assets/amor/modelos.json`, los baja `catalogo.obtener_fijo`.
- `generos.py`: `APAGADOS` (`STORY_APAGADOS`, por defecto ninguno), `apagado`, `aviso`.
- `estilos.py`: `CEREBROS` (narradores), `VOCES` (+`STORY_VOCES`), `PALETAS`, `GRAFICOS`, `elegir` (no repite lo
  reciente; historial en `estilos_usados.json`), `describir`, `instrucciones_guion`, `_look`.

### Audio
- `voz.py`: `generar` (ElevenLabs `with-timestamps`, prueba voz×modelo hasta que una funcione; quita acotaciones
  entre corchetes), `a_palabras`, `generar_dialogo` (una toma por línea con 3 hilos, une con pausas; reparto en
  `REPARTO` o `STORY_REPARTO`).
- `musica.py`: `componer` (dron, cuerdas y piano; `_terror`, `_amor`), usa `scipy.signal`.
- `sfx.py`: `componer` con whoosh, golpe, tic, riser, pop según `eventos()` del video.

### Imagen y render
- `motor.py`: utilidades (`col`, `suave`, `rampa`…), `Voz` (tiempos por palabra: `en`, `corte`), `Geo` (zonas de
  `geo.json.gz`), fuentes y texto, `aplicar_paleta` (cambia globales del módulo), `_base_lista` (mapa base teñido),
  `_ajuste_luz`, `_sin_relampagos`, clase `Short` (`_resolver` tiempos, `preparar_3d`, `_resolver_catalogo`,
  `_sin_figuras`, `_resolver_broll`, `camara`, `dibujar`, `eventos`, `foto`, `render` → ffmpeg por tubería).
- `ficcion.py`: `Corto(Short)` para terror y amor: sets, tiempos por línea, personajes que hablan, pantallas de
  celular, subtítulos por género, tarjeta final. `_resolver_broll` está vacío.
- `salud.py`: autodiagnóstico, reparaciones y pasos para el dueño (`/salud`). `gasto.py`: cuenta aproximada del mes.
- `actos.py`: lo que saben hacer los objetos (caer, mecerse, vibrar, hundirse, humear). La página que los mueve es `assets/tres/vida.js`.
- `taller.py`: fila de trabajo para la Mac del dueño (`mac/taller_mac.py`): dibuja en Blender los detalles de objetos
  (`mac/escena_blender.py`) y escribe los guiones de los cortos con su sesión de Claude. Si no está o falla, lo hace Railway.
- `tres.py`: servidor local de `assets/tres`, `render_escenas` (Playwright + Chromium, un JPEG por cuadro),
  `render_paralelo` (ProcessPoolExecutor con `spawn`). Solo se corta si pasan 240 s sin un cuadro nuevo o al llegar a una hora.
- `catalogo.py`: índice de Objaverse (HuggingFace) en `/data/objaverse` o `datos_locales/objaverse`;
  `preparar_en_segundo_plano`, `categorias_para`, `precargar`, `obtener`.
- `looks.py` (`LOOKS`, `preparar`, `fondo_extra`, `marco`, `acabado`, `duotono`), `identidad.py` (barras, marca de
  agua, sello, tarjeta final), `broll.py` (dibujos de línea: `MOTIVOS`, `SINONIMOS`), `relieve.py` (relieve en alta
  desde AWS Terrain Tiles; `capas`, `plan`).
- Preparación fuera de línea (no se usan al producir): `satelite.py`, `atlas.py` (sí lo importa `relieve.py` para
  el look atlas), `basemap.py`.
- `marca.py`: `NOMBRE` y `LEMA` (`STORY_MARCA`, `STORY_LEMA`).

### Publicación
- `facebook.py`: `_token` (canjea token de usuario por token de página; se guarda en memoria para siempre),
  `_token_crudo` (busca cualquier variable que empiece con `EAA`), `configurado`, `publicar_reel` (start → rupload →
  finish), `instagram_id`, `publicar_instagram` (recetas de ffmpeg × 2 intentos; caminos: URL propia del bot,
  subida resumable, URL alojada en Facebook), `_esperar_y_publicar` (espera FINISHED, `media_publish`, permalink),
  `_diagnostico_instagram`, `_url_en_facebook`, `_copia_para_instagram`. `instagram_configurado` no se usa.
- `youtube.py`: OAuth "app de escritorio" con redirección a `localhost:8765`; `enlace_conexion`, `parece_respuesta`,
  `conectar` (guarda `youtube.json`), `_refresh` (la variable `YOUTUBE_REFRESH_TOKEN` gana sobre el archivo),
  `_acceso`, `canal`, `subir` (subida resumable en una sola petición PUT; privado por defecto).
- `tiktok.py`: OAuth con página de regreso en GitHub Pages (`docs/tiktok.html`); `conectar`, `_token` (guarda
  `tiktok.json`), `_acceso` (renueva si venció), `_post`, `cuenta`, `subir` (init, trozos, consulta de estado 5 min).

### Persistencia y monitoreo
- `ajustes.py`: `ajustes.json` en `/data` o `datos_locales/` con escritura atómica (`tmp` + `os.replace`) y candado
  de hilo. Funciones: `estilo`/`fijar_estilo`, `piloto`/`fijar_piloto`, `temas_hechos`/`anotar_tema` (300),
  `OPCIONES_POR_DIA`, `horario`, `contar_hoy`/`visto_hoy`, `ideas_dadas`/`anotar_ideas` (200),
  `guardar_ideas_piloto`/`sacar_idea_piloto` (40).
- `monitor.py`: `limpiar` (quita secretos conocidos), `registrar` (`errores.json`, últimos 200), `_Captura` (handler
  de logging para ERROR), `_Web` (`/salud`, `/errores`, `/v/<token>.mp4` con rangos), `compartir_video` (liga
  pública temporal de 2 h para que Instagram baje el video), `arrancar`.

Archivos que se escriben y dónde quedan:

| Archivo | Con `/data` | Sin `/data` (y en Railway sin volumen) |
|---|---|---|
| `ajustes.json`, `errores.json` | `/data` | `datos_locales/` (se pierde en cada deploy) |
| `hechos.json` | `/data` | raíz del repo |
| `estilos_usados.json` | `/data` | raíz del repo |
| `youtube.json` | `/data` (o `STORY_DATOS`) | raíz del repo (no está en `.gitignore`) |
| `tiktok.json` | `/data` | raíz del repo (no está en `.gitignore`) |
| videos | `STORY_SALIDA`=`/app/videos` por el Dockerfile, aunque exista `/data` | igual |
| índice y modelos 3D | `/data/objaverse` | `datos_locales/objaverse` |

## 3. Flujo de un video pedido por Telegram

1. **Entrada.** Texto (`texto_libre`), nota de voz (`voz` → `charla.transcribir`), comando (`/video tema`) o botón
   (`idea:N`, `otra:N`, `rlook:N:look`). Cada manejador revisa `autorizado` (salvo `/start`, `/ayuda`, `/estado` y
   `/ideas`).
2. **Plática.** `platicar` → `charla.responder` (Claude Haiku). Si regresa `ideas`, se muestran como botones
   (`botones_ideas`); si regresa `video: {tema, modo, horizontal}`, se lanza `producir` en una tarea aparte con el
   estilo del chat y el modo pedido.
3. **Fila.** `producir` revisa que el tipo no esté apagado (`modo_de`, `generos`) y espera `cola`. Pone
   `estado["ahora"]` y `monitor.estado_bot["ahora"]`, manda la tarjeta de progreso y corre `hacer_video` en un hilo.
4. **Guion** (`hacer_video`). `_previa` busca un intento del mismo slug de menos de 48 h (si `nuevo=False`, que es
   el valor por defecto) y reusa `spec.json`. Si no hay, `estilos.elegir` y según el modo:
   terror → `guion_ficcion.escribir_ficcion` (5 a 10 llamadas); amor → `amor.escribir` (4 a 6 llamadas); curiosidades → `guionista.escribir_curiosidad`
   (4 a 7 llamadas, la primera con búsqueda web); mapas → `guionista.escribir` (1 a 2 llamadas con búsqueda) y si
   falla, `escribir_curiosidad`. Se guarda `spec.json`.
5. **Modelos 3D.** En segundo plano, `catalogo.precargar` baja los modelos que pide el guion.
6. **Voz.** Si no hay `voz.mp3` y `palabras.json`: `voz.generar` (narrador) o `voz.generar_dialogo` (cortos).
7. **Música** (`musica.componer`) y luego la clase de video: `ficcion.Corto` o `motor.Short` (si una escena pide una
   frase que la voz no dijo, `_limpia` la quita y se reintenta).
8. **3D.** Si hay escenas `3d`: `Short.preparar_3d` → `tres.render_paralelo` (Chromium); si falla, esas escenas pasan
   a tarjeta ilustrada (en cortos, a fondo casi negro).
9. **Efectos y render.** `sfx.componer`, `Short.render` (cuadro por cuadro con skia, por tubería a ffmpeg, mezcla con
   loudnorm a −14 LUFS) → `video_<look>_<hora>.mp4`.
10. **Revisión.** `revisar_final` mide el video y anota problemas en `errores.json`; no detiene nada.
11. **Entrega.** Se arma `descripcion.txt` (título, descripción, fuentes, créditos), `producir` anota el tema, guarda
    `hechos[n]`, manda el video (copia de menos de 48 MB) con `botones_video(n)`.
12. **Publicación manual.** Botones `meta:n`, `fb:n`, `ig:n`, `tt:n` → `publicar_en`; `yt:n` → `youtube.subir`
    directo. Instagram con error 2207076 se reintenta solo en 10, 30 y 60 min (`reintentar_instagram`).

## 4. Flujo del piloto automático

1. `al_arrancar` crea `piloto_ciclo`; la primera vez que `ajustes.json` no tiene "piloto", `avisar_actualizacion`
   lo enciende para el primer usuario de `TELEGRAM_USUARIOS`.
2. `piloto_ciclo`: cada 60 s, con hora de la Ciudad de México, toma el turno más reciente de `ajustes.horario(n)`
   que llegó hace 0 a 90 min. Si el piloto está activo, hay chat y la `cola` está libre, forma la clave
   `"AAAA-MM-DD H:MM"`; si no está en `ultimo`, la marca **antes** de producir y espera `piloto_uno`.
3. `piloto_uno`: tema de la reserva pagada (`sacar_idea_piloto`, sin temas hechos ni ideas ya dadas ni tipos
   apagados); si no hay, 2 intentos con `charla.responder(pedido_ideas())` y guarda las sobrantes; si no, banco de
   temas (70 % curiosidades). Anota el tema, avisa, toma la `cola`, corre `hacer_video(nuevo=True)` y si falla
   `hacer_video(nuevo=False)`. Luego: destinos activos y configurados; YouTube solo si no se pasó de
   `YOUTUBE_MAX_DIA` (cuenta con la fecha del servidor, antes de subir); `publicar_en`; manda el video y el resumen
   de ligas.
4. Botón `pil:ya`: corre `piloto_uno` de inmediato (publica en los destinos del piloto).

## 5. Comandos y servicios externos

Comandos: `/start`, `/ayuda`, `/ideas`, `/video`, `/horizontal`, `/formato`, `/estado`, `/youtube`, `/estilo`,
`/tiktok`, `/esqueleto`, `/auditar`, `/piloto`.

| Servicio | Módulo | Variables |
|---|---|---|
| Telegram Bot API | bot.py | `TELEGRAM_TOKEN`, `TELEGRAM_USUARIOS` |
| Anthropic (guion, plática, ideas) | guionista, guion_ficcion, charla | `ANTHROPIC_API_KEY`, `STORY_MODELO`, `STORY_MODELO_CHARLA`, `STORY_TOKENS`, `STORY_BUSQUEDAS*`, `STORY_ESFUERZO` |
| ElevenLabs (voz y transcripción) | voz, charla | `ELEVENLABS_API_KEY`, `STORY_VOZ*`, `STORY_MODELO_VOZ`, `STORY_REPARTO` |
| Meta Graph v21.0 | facebook | `FACEBOOK_PAGE_ID`, `FACEBOOK_PAGE_TOKEN`, `INSTAGRAM_ID`, `RAILWAY_PUBLIC_DOMAIN`/`STORY_DOMINIO` |
| YouTube Data API v3 + OAuth Google | youtube | `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`, `YOUTUBE_PRIVACIDAD`, `YOUTUBE_MAX_DIA` |
| TikTok Content Posting API | tiktok | `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `TIKTOK_PUBLICO` |
| HuggingFace (Objaverse) | catalogo | `STORY_MODELO_MAX_MB` |
| AWS Terrain Tiles | relieve | `STORY_RELIEVE` |
| GitHub Pages (página de regreso de TikTok) | docs/tiktok.html | — |
