# Taller: tu Mac ayuda al bot

Con el taller abierto, tu Mac hace dos cosas:
- Escribe los guiones de los cortos con tu sesión de Claude (gasta de tu plan, no de la API).
- Dibuja en Blender las tomas de objetos de los cortos de amor (el anillo que cae, la taza que se enfría), hasta dos por video.

Los lugares con la pareja animada, la voz y el armado siguen en Railway.

1. En Railway: dirección pública para el servicio y la variable `STORY_TALLER_CLAVE` (24 caracteres o más).
2. En la Mac, una sola vez: `python3 mac/taller_mac.py --conectar`. Pide la dirección y la clave. La clave queda en el Llavero.
3. Doble clic en `mac/Abrir taller.command` y deja la ventana abierta. Mientras esté abierta la Mac no se duerme sola.

La Mac necesita Blender, ffmpeg y Claude Code con la sesión iniciada. Si la cierras o se va internet, el video sale igual, hecho en Railway.
La Mac solo hace llamadas hacia afuera. Claude corre sin herramientas: solo contesta texto, no puede abrir tus archivos ni correr nada.
Es para tu propio canal: tu plan de Claude es de uso personal, no para dar servicio a otras personas.
