# Qué hace el despliegue de la rama story-replanteo

Nada de esto se ha subido a GitHub ni a Railway. La rama vive lista para cuando Osmar dé el sí.

## Lo que cambia al desplegar

1. El paquete se llama story y el contenedor arranca con python -m story.bot. Las variables viejas FRONTERAS_algo de Railway siguen sirviendo, se copian solas a STORY_algo.
2. Los videos de mapas salen con el motor de relieve (STORY_MOTOR=diorama, calidad rápida). Si el relieve falla, el bot hace el video con el motor de antes y lo anota. Un short de 55 s tarda unos 33 minutos en 2 vCPU.
3. El Dockerfile agrega OpenGL por software (mesa, EGL y xvfb de respaldo) y moderngl. La imagen del contenedor crece un poco (no lo medí).
4. El guionista usa el Método Eslabón en tres pasos (investigación con fuentes, guion, dirección) más un revisor en código y un filtro anticopia. Son 3 llamadas a Claude en el mejor caso y 5 en el peor.
5. El bot falla cerrado. Si TELEGRAM_USUARIOS está vacía nadie lo usa y /start le dice a cada quien su número.
6. Instagram ya no publica dos veces el mismo reel.
7. Si no hay volumen en /data el bot avisa por Telegram y no enciende el piloto solo. Los videos se guardan en /data/videos y los archivos pesados de más de 14 días se borran (STORY_DIAS_VIDEOS).
8. El piloto no publica un video que falló la revisión final (negro, sin audio o con duración rara) y se lo manda al dueño.
9. Un video que tarda más del límite (90 min en calidad rápida, STORY_LIMITE_VIDEO_MIN) se detiene y suelta la cola.

## Lo que hay que revisar en Railway antes de desplegar

- Que TELEGRAM_USUARIOS tenga el número de Osmar, o nadie podrá usar el bot.
- Que exista un volumen montado en /data.
- Si existe STORY_APAGADOS o FRONTERAS_APAGADOS con "amor", quitarle "amor": si no, los cortos de amor siguen apagados.
- STORY_MONITOR_CLAVE con una clave larga si algo lee /errores desde fuera (la revisión de cada 48 horas). Va en la dirección como ?clave=... o en la cabecera X-Clave.
- Si existe FRONTERAS_SALIDA o STORY_SALIDA apuntando a /app/videos, quitarla para que los videos vivan en /data/videos.
- Opcional STORY_CALIDAD=normal si se pasa a una máquina con más núcleos.

## Cómo regresar

Volver a desplegar el commit fed1f80 de main. Los archivos de /data no cambian de formato, salvo publicados.json, que es nuevo y el código viejo ignora.

## Pruebas

python3 -m pytest pruebas -q corre 236 pruebas sin red. Pasan 235 y una se omite. Los errores medios 15 a 27 de docs/auditoria.md están corregidos.
