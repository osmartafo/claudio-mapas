# Taller: tu Mac dibuja en Blender

Railway escribe el guion, graba la voz y arma el video. Tu Mac dibuja las escenas de los cortos de amor en Blender y las regresa.
Terror y curiosidades se siguen dibujando en Railway.

1. En Railway: dirección pública para el servicio y la variable `STORY_TALLER_CLAVE` (24 caracteres o más).
2. En la Mac, una sola vez: `python3 mac/taller_mac.py --conectar`. Pide la dirección y la clave. La clave queda en el Llavero.
3. Doble clic en `mac/Abrir taller.command` y deja la ventana abierta. Mientras esté abierta la Mac no se duerme sola.

La Mac necesita Blender y ffmpeg. Si la cierras o se va internet, el video sale igual, dibujado en Railway.
La Mac solo hace llamadas hacia afuera y solo recibe datos y modelos 3D, nunca programas.
