# Auditoría de STORY

Revisión línea por línea de `story/*.py`, `Dockerfile`, `requirements.txt`, `.env.example`, `.gitignore`, `LEEME.md`,
`pruebas/` y `docs/`. Commit revisado: `c3a4f43` (rama `wip-auditoria`). No se cambió nada de `story/`.

Cada hallazgo trae archivo:línea, qué falla, cómo se reproduce y la corrección propuesta. Los que tienen prueba
automática lo dicen; esas pruebas están marcadas con `expectedFailure` y pasarán a "unexpected success" (y la
batería fallará) cuando se corrija el error, para que quien arregle quite la marca.

Lo que no se pudo comprobar desde el código: si el servicio de Railway tiene un volumen montado en `/data` (no hay
`VOLUME` en el Dockerfile ni `railway.toml`), el comportamiento exacto de la librería real `json_repair` y de las
APIs reales (se usaron simulaciones).

## Resumen

| Gravedad | Números |
|---|---|
| Crítico | 1, 2, 3 |
| Alto | 4 a 14 |
| Medio | 15 a 27 |
| Bajo | 28 a 32 |

---

## Crítico

### 1. Sin `TELEGRAM_USUARIOS` el bot queda abierto a cualquiera
- **Dónde:** `story/bot.py:21`, `story/bot.py:72-73`; `.env.example:6` lo deja vacío.
- **Qué falla:** `autorizado()` regresa `True` cuando la lista está vacía. Cualquier persona que encuentre el bot
  puede pedir videos (Claude, ElevenLabs), publicar en las cuatro redes con los botones, cambiar el piloto y
  conectar su propia cuenta de YouTube o TikTok. Además, un valor no numérico (`@osmar`) tumba el arranque con
  `ValueError` en la línea 21.
- **Reproducir:** arrancar sin `TELEGRAM_USUARIOS` y escribirle desde otra cuenta. Prueba
  `test_bot.Permisos.test_sin_lista_de_usuarios_nadie_entra`.
- **Corrección:** fallar cerrado: sin lista, nadie usa el bot salvo `/start` (que muestra el número de usuario).
  Validar cada valor con `isdigit()` y registrar los inválidos sin tumbar el bot.

### 2. Instagram publica el mismo reel varias veces
- **Dónde:** `story/facebook.py:150-152` (`media_publish` y luego `permalink`), `story/facebook.py:229-252`
  (caminos 0, 1, 2), `story/facebook.py:208-217` (2 recetas × 2 intentos), y además `story/bot.py:257-269`.
- **Qué falla:** si `media_publish` sí publicó pero la consulta del `permalink` falla (red, 5xx, límite de tasa) o
  si `media_publish` expira por tiempo después de publicar, la excepción cae al siguiente camino o intento, que
  crea otro contenedor y vuelve a publicar. En la simulación salieron 4 publicaciones del mismo video antes de llegar
  al camino 2 (que habría subido un video oculto a Facebook y publicado otra vez). `reintentar_instagram` también
  vuelve a publicar si el error llega después de publicar.
- **Reproducir:** prueba `test_publicacion.Instagram.test_si_falla_la_liga_despues_de_publicar_no_publica_otra_vez`
  (4 llamadas a `media_publish`).
- **Corrección:** en cuanto `media_publish` regresa un id, la publicación terminó: pedir el permalink en un
  `try` aparte y, si falla, regresar `https://www.instagram.com/` o la liga por id. Ante un timeout de
  `media_publish`, consultar `/{ig}/media?fields=id,timestamp,caption` y buscar el reel antes de reintentar.
  Guardar en `hechos` qué redes ya se publicaron por video (ver 11).

### 3. Sin volumen en `/data` se pierde todo en cada deploy y el piloto se vuelve a encender
- **Dónde:** `story/ajustes.py:9`, `story/monitor.py:13`, `story/estilos.py:14`, `story/youtube.py:17`,
  `story/tiktok.py:18`, `story/bot.py:28`, `story/catalogo.py:15`, `story/bot.py:939-947`, `Dockerfile` (sin
  `VOLUME`).
- **Qué falla:** si `/data` no existe, todo se guarda dentro del contenedor (`datos_locales/` o la raíz del repo) y
  se borra con cada deploy:
  - `avisar_actualizacion` ve un `ajustes.json` sin "piloto" y **vuelve a encender el piloto** aunque el dueño lo
    haya apagado (línea 946).
  - Se pierden `temas` e `ideas_dadas` (el piloto repite temas), la reserva `cola_piloto` ya pagada, los contadores
    de YouTube, y `ultimo` (un deploy dentro de los 90 min después de un turno produce y publica otra vez ese turno).
  - Se pierde `tiktok.json` (TikTok se desconecta en cada deploy; no hay variable de respaldo) y `youtube.json`
    (salvo que exista `YOUTUBE_REFRESH_TOKEN`).
  - El índice del catálogo 3D (Objaverse) se vuelve a bajar en cada arranque.
- **Reproducir:** correr el contenedor sin volumen, apagar el piloto, reiniciar el contenedor: queda encendido.
- **Corrección:** declarar el volumen en Railway y fallar ruidosamente si `/data` no existe en producción (por
  ejemplo, si `RAILWAY_ENVIRONMENT` está definida y no hay `/data`, avisar por Telegram y no encender el piloto).
  Guardar un indicador "ya se configuró una vez" junto a los tokens. Centralizar la carpeta de datos en un solo
  módulo (hoy hay 7 reglas distintas, ver 28).

---

## Alto

### 4. Tokens de Meta en los registros de Railway y en Telegram
- **Dónde:** `story/facebook.py:25, 90, 101, 129, 133, 141, 151` mandan `access_token` en la URL (GET con
  `params`); `story/facebook.py:206, 213, 234, 245` imprimen la excepción; `story/bot.py:295-296` la registra con
  `logging.exception` y la manda al chat; igual en `story/bot.py:624, 632, 904`.
- **Qué falla:** un `requests.ConnectionError` trae el texto
  `Max retries exceeded with url: /v21.0/...&access_token=EAA...`. Ese texto se imprime tal cual en stdout (los logs
  de Railway) y se manda al chat de Telegram. `monitor.limpiar` solo se aplica al archivo `errores.json`.
- **Reproducir:** prueba `test_bot.Publicar.test_el_token_no_sale_en_el_mensaje_de_error`.
- **Corrección:** mandar el token en el encabezado `Authorization: Bearer` también en los GET; pasar todo texto de
  error por `monitor.limpiar` antes de `print`, `logging` y Telegram; instalar un `logging.Filter` global que limpie
  `record.msg` y `record.exc_text`.

### 5. Los videos viven en disco efímero: botones muertos tras cada deploy, pagos dobles y disco que se llena
- **Dónde:** `Dockerfile:10` (`ENV STORY_SALIDA=/app/videos`), `story/fabrica.py:14`, `story/bot.py:31-37`,
  `story/fabrica.py:27-33`.
- **Qué falla:** aunque exista `/data`, el Dockerfile manda los videos a `/app/videos`. Tras un deploy,
  `_cargar_hechos` descarta todos los videos cuyo archivo no existe (todos sus botones dicen "es de antes de una
  actualización") y `_previa` ya no encuentra el guion ni la voz pagados, así que "Intentar de nuevo" paga todo
  otra vez. Nada borra videos, copias `_ig`/`_tg` ni los miles de JPEG de escenas 3D: con el piloto a 8 a 12
  videos por día, el disco se llena sin aviso.
- **Reproducir:** producir un video, reiniciar el contenedor, tocar "Subir a YouTube".
- **Corrección:** `STORY_SALIDA=/data/videos` (o quitar la variable del Dockerfile) y una limpieza diaria que borre
  cuadros 3D y copias al publicar, y carpetas de más de N días; revisar espacio libre antes de producir.

### 6. Una escena 3D trabada deja el bot sin producir para siempre
- **Dónde:** `story/tres.py:46-49` (`page.evaluate` no tiene tiempo límite), `story/tres.py:76-82` (`while True`
  sin límite), `story/bot.py:312` (el piloto solo arranca si `cola` está libre).
- **Qué falla:** si Chromium/WebGL se cuelga sin morir (pasa con swiftshader y poca memoria compartida), el hilo de
  `hacer_video` nunca termina, la `cola` queda tomada, todos los pedidos se quedan "en fila" y el piloto deja de
  producir sin avisar. `/salud` sigue diciendo "vivo".
- **Reproducir:** que `window.cuadro` regrese una promesa que nunca se resuelve.
- **Corrección:** tiempo límite total por escena (por ejemplo `wait(futuros, timeout=...)` acumulado y
  `ex.shutdown(cancel_futures=True)` matando los procesos), `pag.set_default_timeout` y `Promise.race` con un
  temporizador dentro de `evaluate`; si vence, la escena cae a tarjeta. En `bot.producir`, un tiempo límite global
  con `asyncio.wait_for` y aviso.

### 7. Se publican videos negros o defectuosos sin que nadie los vea
- **Dónde:** `story/ficcion.py:194-195` (`_resolver_broll` vacío), `story/ficcion.py:443-451`,
  `story/motor.py:479-485`, `story/fabrica.py:161` y `175-214`.
- **Qué falla:** en los cortos, si el render 3D falla, las escenas pasan a "ilustración", pero `Corto` no dibuja
  ilustraciones: el fondo queda `#05050A` (casi negro) todo el video, con subtítulos encima. `revisar_final` detecta
  tramos negros, congelados, falta de audio o duración equivocada, pero solo lo anota en `errores.json`; el piloto lo
  publica igual en las cuatro redes.
- **Reproducir:** correr un corto de terror sin Chromium disponible.
- **Corrección:** que `revisar_final` regrese los problemas y que `hacer_video` levante una excepción (o marque el
  video) si hay negro de más de 3 s, sin audio o duración muy distinta; en el piloto, no publicar un video marcado y
  avisar. En `Corto`, si no hay 3D, usar un fondo de respaldo (set 2D o tarjeta) y no negro.

### 8. Una escena sin `"desde"` (o con un número) tumba el video después de pagar guion y voz
- **Dónde:** `story/motor.py:412` (`e["desde"]`), `story/motor.py:100` (`frase.split()`), `story/fabrica.py:139-144`
  (solo atrapa `ValueError`), `story/fabrica.py:217-229` (`_limpia` también hace `e["desde"]`),
  `story/guionista.py:226-229` y `430-432` (no validan escenas).
- **Qué falla:** el guion de la IA se acepta con contar escenas; cualquier escena (que no sea la primera) sin
  `desde`, o con `desde` numérico, lanza `KeyError`/`AttributeError` en `Short`, que nadie atrapa. El video falla
  después de pagar voz y guion; el reintento del piloto reusa el mismo `spec.json` y falla igual.
- **Reproducir:** pruebas `test_fabrica.Limpia.test_escena_sin_desde_no_tumba_el_video`,
  `test_fabrica.Limpia.test_desde_que_no_es_texto_no_tumba_el_video`,
  `test_guionista.Mapas.test_escenas_sin_desde_se_rechazan`,
  `test_guionista.Curiosidad.test_escenas_sin_desde_se_rechazan_antes_de_pagar_la_voz`.
- **Corrección:** validar el spec al recibirlo (cada escena es dict, `desde` es texto no vacío salvo la primera,
  listas de zonas, etiquetas y pines son de dicts); convertir a `str`; en `_limpia` y `_resolver` tratar
  `KeyError`/`TypeError` como escena inválida y quitarla.

### 9. `modo_de` clasifica mal temas comunes
- **Dónde:** `story/fabrica.py:36-68`.
- **Qué falla:** busca subcadenas sin límites de palabra: "**mapa**ches", "f**ruta**", "a**isla**nte",
  "**estado de** ánimo", "**capital**ismo" salen como mapas; "lenguas **romance**s" sale como **amor** (apagado: el
  bot rechaza el tema y el piloto lo descarta); "**fantasma**", "**aparecido**", empezar con "**leyenda**" salen como
  terror. Al revés, 5 de los 20 temas de `banco_temas.MAPAS` salen como curiosidad 3D (Chile, Egipto, Gibraltar,
  Hawái, Mónaco), así que "Historia con mapa" puede entregar un video 3D.
- **Reproducir:** pruebas `test_fabrica.ModoDe.*` marcadas (4).
- **Corrección:** comparar por palabras completas (`re.search(r"\b...\b")` sobre texto sin acentos); listas de
  exclusión ("lenguas romances"); que el banco de temas guarde el tipo junto al tema; y que los botones de
  `menu_tipo` pasen `forzar={"modo": modo}` a `producir`.

### 10. Una falla se cobra dos y hasta cuatro veces
- **Dónde:** `story/bot.py:359-365` (segundo `hacer_video` del piloto), `story/guionista.py:205-212` y `381-400`,
  `story/fabrica.py:103-108`, `story/guion_ficcion.py:275-286`, `story/voz.py:116-129`.
- **Qué falla:** el comentario del piloto dice que el segundo intento reusa lo pagado, pero si la falla ocurre
  antes de guardar `spec.json` (cualquier error del guion), el segundo intento vuelve a escribir todo. Peor caso de
  un turno del piloto en mapas: 2 llamadas de `escribir` con búsqueda web y 32 000 tokens + 6 de la curiosidad de
  respaldo, por dos = 16 llamadas, 8 con búsqueda web. En cortos: hasta 8 llamadas por intento. En diálogos, si
  una línea de voz falla, el reintento regraba todas (la carpeta temporal es nueva cada vez).
- **Reproducir:** prueba `test_piloto.Uno.test_si_falla_el_guion_no_se_paga_dos_veces` (2 en lugar de 1).
- **Corrección:** no repetir el guion si el error fue del guion (el segundo intento solo tiene sentido si ya hay
  `spec.json`); guardar cada paso intermedio (`base.json`, `auditoria.json`) para reanudar; guardar los audios de
  diálogo en la carpeta del video y reusar los que ya existen; tope de gasto por día.

### 11. Tocar dos veces publica o produce dos veces
- **Dónde:** `story/bot.py:881-886` (`otra`), `887-904` (`yt`), `905-922` (`fb`, `ig`, `meta`, `tt`),
  `767-778` (`idea`), `862-866` (`pil:ya`).
- **Qué falla:** ningún botón guarda que ya se usó. Dos toques (o tocar el botón del mensaje de ayer) suben el mismo
  video dos veces a YouTube, publican dos reels o pagan dos videos. La subida manual a YouTube no cuenta para
  `YOUTUBE_MAX_DIA`, así que puede agotar la cuota del piloto.
- **Reproducir:** prueba `test_bot.Publicar.test_doble_toque_no_sube_dos_veces`.
- **Corrección:** guardar por video `publicado = {"yt": liga, ...}` en `hechos.json`; si ya existe, responder con la
  liga; candado por (video, destino) mientras sube; quitar el botón del teclado al tocarlo; contar las subidas
  manuales a YouTube.

### 12. `/ideas` gasta sin pedir autorización y otras pantallas quedan abiertas
- **Dónde:** `story/bot.py:749-750`; también `inicio` (402), `ayuda` (425) y `ver_estado` (443).
- **Qué falla:** cualquiera puede mandar `/ideas` en bucle y cada vez son hasta 2 llamadas a Claude. `/estado`
  muestra a extraños qué tema se está produciendo y si Facebook está conectado.
- **Reproducir:** prueba `test_bot.Permisos.test_extrano_no_pide_ideas_a_la_ia`.
- **Corrección:** `if not autorizado(update): return` en `cmd_ideas` y `ver_estado`; `/start` y `/ayuda` pueden
  quedar abiertos pero sin datos internos.

### 13. `_previa` reusa el guion de otro tema
- **Dónde:** `story/fabrica.py:17-33`; `story/bot.py:656` (`nuevo=False` por defecto).
- **Qué falla:** la carpeta se reconoce por las 6 primeras palabras. "Por qué los gatos ronronean cuando están
  felices" y "… cuando tienen miedo" comparten slug; el segundo pedido dentro de 48 h sale con el guion, la voz y el
  título del primero.
- **Reproducir:** prueba `test_fabrica.Previa.test_temas_distintos_con_las_mismas_seis_primeras_palabras`.
- **Corrección:** guardar el tema exacto en `spec.json` y comparar `spec["tema"] == tema` (o usar un hash del tema
  completo en el nombre de la carpeta).

### 14. El "tema pendiente" del menú de tipo convierte cualquier texto en un video pagado
- **Dónde:** `story/bot.py:508` (se guarda `modo_pendiente`), `story/bot.py:595-603` (se consume con el siguiente
  texto de más de 3 letras), `story/bot.py:767-778` (tocar una idea no lo borra).
- **Qué falla:** tras abrir "🧩 Curiosidad 3D" y tocar una de sus ideas, el siguiente mensaje cualquiera ("gracias,
  quedó muy bien") se produce como video. También se come la dirección de YouTube o TikTok pegada para conectar,
  y "dame ideas de cocina" se vuelve un video llamado así.
- **Reproducir:** prueba `test_bot.Produccion.test_tocar_una_idea_del_menu_de_tipo_no_deja_un_tema_pendiente`.
- **Corrección:** borrar `modo_pendiente` al tocar cualquier botón o comando; darle vencimiento (2 min); revisar
  OAuth (`parece_respuesta`) antes del tema pendiente; pedir confirmación con un botón "Hacer video sobre …".

---

## Medio

### 15. `/salud` dice "produciendo" para siempre
**Corregido (25 de diciembre de 2026):** se limpia en el `finally`.

- **Dónde:** `story/bot.py:676` pone `monitor.estado_bot["ahora"]` y el `finally` de `715` no lo limpia; si
  `msg.reply_text` de la línea 679 falla, tampoco se limpia `estado["ahora"]`.
- **Reproducir:** prueba `test_bot.Produccion.test_salud_deja_de_decir_produciendo_al_terminar`.
- **Corrección:** limpiar ambos en el `finally` y meter la tarjeta dentro del `try`.

### 16. Botones de ideas viejos producen otra idea después de reiniciar
**Corregido (25 de diciembre de 2026):** los botones llevan un número al azar: uno viejo ya no produce otra idea.

- **Dónde:** `story/bot.py:26, 50, 114-121, 768`.
- **Qué falla:** `ideas_guardadas` y `contador["idea"]` viven en memoria; tras reiniciar, el id 1 vuelve a usarse,
  así que el botón "idea:1" de ayer produce la idea nueva número 1 (se paga un video que nadie pidió). El aviso de
  "botón de antes de una actualización" solo sale si el id no existe.
- **Reproducir:** prueba `test_bot.Produccion.test_boton_de_idea_viejo_no_produce_otra_idea_tras_reiniciar`.
- **Corrección:** guardar las ideas en `ajustes` o poner el tema (o su hash) en `callback_data` con un prefijo de
  arranque (`idea:<arranque>:<n>`).

### 17. Piloto: cuentas y horarios
**Corregido (25 de diciembre de 2026):** el cupo se cuenta al subir con éxito y con la fecha de YouTube; publicar ya no frena los turnos; avisa si se reinició a media producción.

- **Dónde:** `story/bot.py:313-319`, `378-383`, `300-320`.
- **Qué falla:**
  - El cupo de YouTube se cuenta antes de subir: una subida fallida gasta cupo (prueba
    `test_piloto.Uno.test_una_subida_fallida_no_gasta_el_cupo_de_youtube`).
  - La fecha del cupo es la del servidor (UTC en Railway), no la de México ni la del reinicio de cuota de YouTube
    (medianoche del Pacífico).
  - `piloto_ciclo` espera a `piloto_uno` completo, incluida la publicación; con los reintentos de Instagram
    (hasta decenas de minutos) se saltan turnos de más de 90 min con 8 a 12 videos al día.
  - El turno se marca hecho antes de producir: si el contenedor se reinicia a media producción, ese turno se pierde
    sin aviso (es preferible a publicar doble, pero debería avisarse).
  - `ultimo` guarda solo 40 claves; `PILOTO_BASE["horas"]` ya no se usa (ver 28).
- **Corrección:** contar después de subir con éxito; fecha con `ZoneInfo("America/Los_Angeles")` para el cupo;
  publicar en una tarea aparte para no bloquear el ciclo; guardar "en curso" y avisar al reiniciar.

### 18. YouTube
**Corregido (25 de diciembre de 2026):** el permiso recién conectado gana sobre la variable; la subida se reanuda sin duplicar.

- **Dónde:** `story/youtube.py:33-35`, `69-70`, `92-115`, `17`; `.gitignore`.
- **Qué falla:**
  - `YOUTUBE_REFRESH_TOKEN` gana sobre el permiso recién conectado: si la variable vence o se revoca, reconectar con
    `/youtube` no sirve y el bot pide reconectar sin fin (prueba
    `test_publicacion.YouTube.test_reconectar_gana_sobre_la_variable_vieja`).
  - No quita `<` ni `>` del título y la descripción, que YouTube rechaza (prueba
    `test_publicacion.YouTube.test_titulo_sin_signos_que_youtube_rechaza`).
  - Sin reintento ni reanudación: la subida es un solo PUT de todo el archivo con 900 s; un 5xx o corte pierde la
    subida (y la cuota de 1600 unidades).
  - Agrega `#Shorts` también a videos horizontales.
  - `youtube.json` y `tiktok.json` caen en la raíz del repo sin `/data` y no están en `.gitignore`: un `git add .`
    local sube el refresh token al repositorio.
- **Corrección:** el archivo gana sobre la variable (o borrar la variable al conectar y avisar); limpiar `<>`;
  reintentos con espera para 5xx y reanudación con `Content-Range`; `#Shorts` solo en vertical; agregar ambos
  archivos a `.gitignore` y guardarlos con escritura atómica.

### 19. TikTok
**Corregido (25 de diciembre de 2026):** espera el resultado real y la liga lleva el usuario correcto.

- **Dónde:** `story/tiktok.py:124-132`, `128`, `56-61`, `18`.
- **Qué falla:** si la publicación sigue "procesando" a los 5 minutos, regresa `https://www.tiktok.com/` como si
  hubiera salido bien y el bot pone ✅ (prueba `test_publicacion.TikTok.test_si_sigue_procesando_no_lo_reporta_como_publicado`).
  La liga `https://www.tiktok.com/@/video/<id>` no lleva usuario. El token se guarda sin escritura atómica (un corte
  a medias deja TikTok desconectado). `r.json()` sobre una página de error HTML da un error confuso. `CARPETA`
  ignora `STORY_DATOS`, a diferencia de YouTube.
- **Corrección:** regresar un estado "pendiente" con el `publish_id` y revisar después; armar la liga con el
  `username` de `cuenta()`; escritura atómica; manejar respuestas no JSON.

### 20. Facebook: token en memoria para siempre y reintentos inútiles
**Corregido (25 de diciembre de 2026):** el token se renueva cada hora y los errores definitivos no se reintentan.

- **Dónde:** `story/facebook.py:19-31`, `34-41`, `79-94`, `194-218`, `60-73`.
- **Qué falla:** si el canje del token de página falla una vez (red), se guarda el token crudo para siempre (prueba
  `test_publicacion.Facebook.test_un_fallo_de_red_al_canjear_el_token_no_se_queda_para_siempre`). `_token_crudo`
  toma cualquier variable que empiece con `EAA` (puede ser de otra app). Errores definitivos (token vencido, permiso
  faltante) se reintentan 4 veces con esperas y recompresión. Cada camino 2 sube un video oculto nuevo a la página
  si el reel no se subió en este proceso. Si `finish` del reel expira pero sí publicó, el usuario vuelve a tocar y
  sale duplicado.
- **Corrección:** cachear solo un canje exitoso y con vencimiento; usar solo `FACEBOOK_PAGE_TOKEN`; no reintentar
  códigos 190, 10, 200; antes de reintentar un reel, consultar el estado del `video_id`.

### 21. Servidor del monitor
**Corregido (25 de diciembre de 2026):** `/errores` pide clave (`STORY_MONITOR_CLAVE`) y `/salud` ya no enseña el tema.

- **Dónde:** `story/monitor.py:104-114`, `134-144`, `72`, `35-43`.
- **Qué falla:** `/errores` y `/salud` son públicos si se genera dominio en Railway (muestran temas, rutas y
  trazas); rangos `bytes=-N` dan los primeros bytes en lugar de los últimos; un rango fuera del archivo responde 206
  con largo negativo en vez de 416; un `Range` mal formado lanza excepción; `errores.json` se escribe sin escritura
  atómica; `limpiar` no conoce los tokens que solo viven en archivos (`1//…` de Google, `act.…` de TikTok).
- **Reproducir:** pruebas `test_monitor.*` marcadas (4).
- **Corrección:** clave en la consulta (`/errores?clave=$STORY_MONITOR_CLAVE`); parsear rangos según RFC 7233 con
  416; escritura atómica; agregar patrones `1//[\w-]+`, `ya29\.[\w.-]+`, `act\.[\w.]+`, `rft\.[\w.]+`.

### 22. Plática: historial y respuestas raras
**Corregido (25 de diciembre de 2026):** el historial siempre queda en orden.

- **Dónde:** `story/charla.py:48-72`, `story/bot.py:576-578`.
- **Qué falla:** con `deque(maxlen=16)`, desde el noveno mensaje el historial que se manda empieza con un mensaje
  del asistente (si la API exige empezar con el usuario, la plática da 400 hasta reiniciar). Si una llamada falla, el
  mensaje del usuario queda sin respuesta en el historial. Si la IA manda `"video": "Alaska"` (texto en lugar de
  objeto), `pedido.get` truena y el usuario ve un error.
- **Reproducir:** pruebas `test_charla.Responder.test_historial_largo_empieza_con_mensaje_del_usuario` y
  `test_bot.Comandos.test_platica_con_video_como_texto_no_truena`.
- **Corrección:** recortar por pares y asegurar que el primero sea `user`; sacar el mensaje del usuario si la llamada
  falla; aceptar `video` como texto (`{"tema": video}`) o ignorarlo si no es dict.

### 23. Un `ajustes.json` dañado borra todos los ajustes
**Corregido (25 de diciembre de 2026):** se guarda respaldo y se rescata lo que se pueda.

- **Dónde:** `story/ajustes.py:24-28` (`_leer` regresa `{}` ante cualquier error) y `31-35`; `story/bot.py:949`
  escribe sin candado.
- **Qué falla:** si el archivo queda ilegible, el siguiente guardado escribe solo la llave nueva: se pierden temas,
  piloto, contadores y estilos (y el piloto se vuelve a encender, ver 3).
- **Reproducir:** prueba `test_ajustes.ArchivoDanado.test_un_archivo_danado_no_borra_todos_los_ajustes`.
- **Corrección:** si el archivo existe y no se puede leer, renombrarlo a `ajustes.json.danado-<fecha>`, avisar y no
  sobrescribir; `fsync` antes de `os.replace`; usar las funciones con candado en `avisar_actualizacion`.

### 24. Cortos: personajes inventados y guiones que truenan al final
**Corregido (25 de diciembre de 2026):** los personajes mal formados se arreglan antes de pagar el resto.

- **Dónde:** `story/guion_ficcion.py:252-253`, `297`, `322`.
- **Qué falla:** una línea en texto con dos puntos ("Eran las 2:00 de la mañana…") se parte en personaje
  `eran_las_2` y texto "00 de la mañana…"; ese personaje recibe voz propia. Si la IA manda personajes sin `id` (o
  como texto), la línea 322 lanza `KeyError`/`TypeError` después de pagar tres llamadas.
- **Reproducir:** pruebas `test_guion_ficcion.Normalizar.test_hora_con_dos_puntos_no_inventa_personaje` y
  `test_guion_ficcion.Corto.test_personajes_sin_id_no_tumban_el_corto`.
- **Corrección:** partir en `:` solo si lo de antes es un nombre corto conocido o de máximo 3 palabras sin dígitos;
  normalizar personajes (texto → `{"id": slug, "nombre": texto}`, generar `id` faltante) antes de usarlos.

### 25. Voz: acotaciones en los subtítulos y temporales sin borrar
**Corregido (25 de diciembre de 2026):** las acotaciones no llegan a los subtítulos.

- **Dónde:** `story/voz.py:58`, `story/voz.py:116`.
- **Qué falla:** el filtro quita palabras con corchete, pero en "[en voz baja]" la palabra "voz" no tiene corchete y
  aparece en los subtítulos y en los tiempos. Cada corto deja una carpeta `dialogo_*` en `/tmp` que nunca se borra.
- **Reproducir:** prueba `test_voz.Generar.test_acotacion_de_varias_palabras_no_sale_en_subtitulos`.
- **Corrección:** quitar las acotaciones a nivel de caracteres (todo lo que está entre `[` y `]`) antes de
  `a_palabras`; usar `tempfile.TemporaryDirectory()` o la carpeta del video.

### 26. Render: procesos y archivos que quedan colgados
**Corregido (25 de diciembre de 2026):** se cierran procesos y se borran temporales aunque falle.

- **Dónde:** `story/motor.py:1153-1166`, `story/bot.py:727-728`.
- **Qué falla:** si `dibujar` lanza una excepción a media animación, el `ffmpeg` de `Popen` sigue vivo esperando
  datos y queda `*.tmp.mp4`. En `copia_telegram`, si `ffprobe` responde `N/A`, `float()` lanza `ValueError` y el
  video hecho no se entrega.
- **Corrección:** `try/finally` con `pr.stdin.close(); pr.kill()` y borrar el temporal; en `copia_telegram`, usar la
  duración de la voz o 90 s si `ffprobe` no da número.

### 27. Lo que escribe la IA se publica sin filtro
**Corregido (25 de diciembre de 2026):** sin ligas ni menciones ajenas; el piloto puede pedir tu visto bueno.

- **Dónde:** `story/fabrica.py:162-171`, `story/guionista.py:39` (búsqueda web), `story/bot.py:377-385`.
- **Qué falla:** título, descripción y "fuentes" salen de la IA después de leer páginas web y el piloto los publica
  en cuatro redes sin revisión. Una página con instrucciones ocultas puede meter ligas, menciones o texto ajeno en la
  descripción (inyección indirecta). No hay límite de largo del título para Facebook ni filtro de URLs.
- **Corrección:** validar el spec: título de máximo 100 caracteres sin `<>`, fuentes solo como dominio, sin URLs
  ni `@` en descripción salvo las fuentes; en el piloto, opción de "pedir visto bueno" antes de publicar.

---

## Bajo

### 28. Código muerto y duplicado
- Muerto: `facebook.instagram_configurado` (109-116) no se llama; `ajustes.PILOTO_BASE["horas"]` (17) y el comentario
  de `ultimo` (20) describen un formato viejo; `bot.B_NUEVO` (52) no está en `TECLADO` (57) pero se atiende en
  `texto_libre` (605); el botón heredado "🎨 Estilo y narrador" (`bot.py:592`); `musica._paso_bajo` deja variables sin
  uso (`y`, `acc`, 33-34); `basemap.py` y `satelite.py` solo sirven para preparar mapas fuera de línea.
- Duplicado: armado de botones de idea en `botones_ideas` (114), `menu_tipo` (510-517) y `producir` (710-712);
  respaldo del banco de temas en `dar_ideas` (546-552) y `piloto_uno` (343-350); publicación a YouTube en el botón
  `yt` (887-904) y en `publicar_en`; `sfx._filtro` (19-26) es un filtro de un polo en Python puro, el mismo que
  `musica._paso_bajo` hace con `lfilter`; siete reglas distintas para la carpeta de datos (`ajustes`, `monitor`,
  `estilos`, `youtube` con `STORY_DATOS`, `tiktok` sin él, `catalogo`, `bot._HECHOS`).
- **Corrección:** borrar lo muerto, un módulo `rutas.py` con la carpeta de datos, una sola función de botones de idea.

### 29. Documentación y configuración desalineadas
- `.env.example:8` propone `STORY_MODELO=claude-sonnet-5-5` y el código usa `claude-haiku-5-5` por defecto
  (`guionista.py:6`); no lista YouTube, TikTok, `STORY_APAGADOS`, `YOUTUBE_MAX_DIA` ni `STORY_DOMINIO`.
- `LEEME.md` menciona solo parte de los comandos y la ruta vieja `claudio-mapas` (también en `tiktok.py:16`).
- `.gitignore` no tiene `youtube.json`, `tiktok.json`, `*_tg.mp4`, `*_ig*.mp4`; repite `datos_locales/`.

### 30. `Voz.en` con frase vacía o tolerancia muy laxa
- **Dónde:** `story/motor.py:98-108`.
- **Qué falla:** con frase vacía y sin palabras lanza `IndexError`; la tolerancia por "primera palabra" hace que
  `"el imperio"` caiga en el primer "el" del guion y la escena entre antes de tiempo.
- **Corrección:** exigir al menos 2 palabras en la tolerancia o buscar la mejor coincidencia parcial.

### 31. `estilos.elegir` acepta un look forzado que no existe y escribe sin candado
- **Dónde:** `story/estilos.py:130` y `134-137`.
- **Corrección:** validar contra `looks.LOOKS`; escritura atómica del historial.

### 32. `hechos.json` se escribe sin escritura atómica
- **Dónde:** `story/bot.py:40-45` (`open(..., "w")` sin cerrar ni `os.replace`).
- **Corrección:** igual que `ajustes._escribir`.

---

## Gastos de API: resumen

| Acción | Llamadas a Claude (peor caso) | Búsqueda web | ElevenLabs |
|---|---|---|---|
| Video de mapas que falla el guion | 2 + 6 de la curiosidad de respaldo = 8 | 4 llamadas con búsqueda | — |
| Lo mismo en el piloto (segundo intento) | 16 | 8 | — |
| Curiosidad 3D | 3 a 6 | 1 a 2 | 1 toma (hasta 6 combinaciones voz×modelo si fallan) |
| Corto de terror | 3 a 8 | 0 | una toma por línea (12 a 22); el reintento regraba todas |
| Tocar "Más ideas" | 2 | 0 | — |
| `/ideas` de un extraño | 2 (ver 12) | 0 | — |

Secretos: no se imprimen llaves de Anthropic ni ElevenLabs; el riesgo real es el token de Meta en URLs (4) y los
tokens de Google y TikTok que `limpiar` no conoce (21). `logging.getLogger("httpx")` en WARNING evita que se imprima el
token del bot de Telegram.

Inyección por texto: el texto del dueño y de la IA se escapa con `html.escape` antes de mandarse con HTML a Telegram;
las rutas de carpeta usan solo letras y números (`_slug`), sin riesgo de salir de la carpeta. El riesgo está en lo
que la IA publica (27) y en el tema pendiente (14).

---

## Pruebas

Batería offline en `pruebas/test_*.py` (stdlib `unittest`, corre también con pytest). No usa red: `_entorno.py`
bloquea toda conexión que no sea a 127.0.0.1, y Claude, ElevenLabs, Telegram, Meta, YouTube y TikTok están
simulados. Los paquetes que no están instalados (`telegram`, `anthropic`, `json_repair`, `skia`, `scipy`) tienen
módulos falsos en `pruebas/stubs/`, que se agregan al final de `sys.path` (si el paquete real existe, se usa el real).
Cada prueba escribe en su propia carpeta temporal y no toca `datos_locales/`, `videos/` ni la raíz del repo.

Cómo se corren, desde la raíz del repositorio:

```
python -m pytest pruebas -q
python -m unittest discover -s pruebas -t .
```

`pruebas/prueba_total.py` y `pruebas/fotos_corto.py` no son parte de la batería (necesitan ffmpeg, skia y Chromium
reales).

Resultado (Python 3.12, 25 de diciembre de 2026): 235 pasan, 1 omitida, 0 fallas.

`test_recorrido.py` abre los 13 comandos y toca todos los botones que van apareciendo (59 distintos).

| Archivo | Qué cubre | Pruebas | Fallas esperadas (error) |
|---|---|---|---|
| `test_ajustes.py` | horario, estilo, piloto, temas, ideas, contadores | 12 | 1 (#23) |
| `test_generos_estilos.py` | tipos apagados, elegir estilo, historial, voces | 8 | 0 |
| `test_fabrica.py` | slug, `modo_de`, `_previa`, `_limpia`, tipos apagados | 16 | 7 (#8, #9, #13) |
| `test_guionista.py` | JSON con texto, cortado, reintentos, esfuerzo, 3 pasos, validación | 15 | 2 (#8) |
| `test_guion_ficcion.py` | normalizar diálogo, corto completo, reintentos | 6 | 2 (#24) |
| `test_voz.py` | palabras, voz de respaldo, errores, acotaciones | 4 | 1 (#25) |
| `test_charla.py` | ideas, video, texto sin JSON, esfuerzo, historial | 4 | 1 (#22) |
| `test_publicacion.py` | Facebook, Instagram, YouTube, TikTok con HTTP simulado | 17 | 5 (#2, #18, #19, #20) |
| `test_monitor.py` | limpiar secretos, registro, servidor y rangos | 10 | 4 (#21) |
| `test_bot.py` | permisos, comandos, botones, producir, publicar | 26 | 8 (#1, #4, #11, #12, #14, #15, #16, #22) |
| `test_piloto.py` | turnos, no repetir, apagado, tolerancia, cola, excepción, temas, cupo | 13 | 2 (#10, #17) |
| **Total** | | **131** | **33** |

Cuando se corrija un error, su prueba marcada empezará a pasar y la batería reportará "unexpected success": hay que
quitar el `@unittest.expectedFailure` de esa prueba.


---

## Revisión del 25 de diciembre de 2026

- **Amor, rehecho y prendido.** No quedó escrito por qué se apagó. Los cortos viejos usaban muñecos de caricatura sobre cajas grises, ropa
  de colores, plática y música alegre: lo contrario de lo que pide el canal. Ahora no hay personas: habla alguien que ya terminó y se ven
  8 lugares armados con modelos reales, en "antes" (cálido, están las dos cosas) y "ahora" (frío, falta una). Ver `story/amor.py`.
- **Crítico, nuevo y corregido.** Desde el 11 de diciembre las curiosidades verticales se dibujaban con el motor de mapas, que ignora los objetos
  3D: salían como un mapa vacío con subtítulos. `diorama.crear_short` ahora solo acepta mapas, y `prueba_total` revisa que haya imagen.
- **Alto, nuevo y corregido.** El catálogo 3D entregaba el modelo más popular aunque fuera otra cosa: para "guitar" daba a Stitch de Disney y para
  "blanket" un cadáver. Ahora se descartan personajes y marcas conocidas y se prefiere el objeto pedido y realista. La lista no puede ser completa.
- **Terror, pendiente.** Sigue con los mismos muñecos de caricatura y con objetos hechos de figuras simples (el trompo es un cilindro). Rompe la
  regla de estilo del canal. El camino natural es hacer lo mismo que en amor.
- **3D.** El servidor local de archivos solo aceptaba 5 conexiones a la vez y algunas escenas con muchos modelos se caían. Corregido.

---

## Cambios del 26 de diciembre de 2026

- **Tres motores nuevos** (`story/motores.py`, `assets/motores/`): lugares completos (calle, mar, jardín, pueblo), un monitor que escribe una
  frase y palabras de gelatina, pastel o plastilina. Máximo dos escenas por video (`STORY_MUNDOS_MAX`), porque sin tarjeta gráfica son lentas.
- **Dibujo 3D tolerante.** Una escena que falla se repite sola una vez; si vuelve a fallar se cubre con otra, sin perder las demás. La luz se
  revisa con tres cuadros antes de dibujar la toma. Los barnices de espejo ya no queman la imagen en blanco.
- **Autodiagnóstico** (`story/salud.py`, `/salud`): revisa servicios y piezas, repara lo que no necesita permiso y explica lo demás paso a paso.
  Se corre solo cada 6 horas (`STORY_SALUD_HORAS`, 0 lo apaga) y solo escribe cuando algo cambia. `/diagnostico` en la web pide `STORY_MONITOR_CLAVE`.
- **Piloto.** Antes de pagar un guion revisa saldo, voz y disco; si algo falta, avisa una vez y sigue solo cuando se arregla. Un video fallido se
  reintenta una vez a los 15 minutos con lo ya pagado. Si el bot se reinicia antes de publicar, retoma el video solo.
- **Gasto** (`story/gasto.py`): cuenta aproximada de Claude y de letras de voz por mes. Curiosidades busca 2 veces en vez de 3.
- **Pendiente:** terror sigue con muñecos y figuras simples.

**Actualización (26 de diciembre de 2026):** los tres motores de arriba (`story/motores.py`, `assets/motores/`, `STORY_MUNDOS_MAX`) se quitaron:
eran escenas copiadas de las referencias. Quedó solo la técnica, en `assets/tres/vida.js`, con escenas propias.
