"""La plática del bot. Entiende lo que le escribes (o le dices por audio) y decide si platicar o hacer un video."""
import os
from collections import defaultdict, deque

import anthropic
import requests
from json_repair import repair_json
import json

MODELO = os.environ.get("STORY_MODELO_CHARLA", "claude-haiku-5-5")

SISTEMA = """Eres el asistente de un canal de YouTube de shorts de curiosidades, cultura general y "por qué las cosas son como son",
que también hace videos de historia y geografía con mapas. Hablas con el dueño del canal por Telegram, en español de México,
como un colega amable y directo.

REGLAS
- Respuestas CORTAS. Máximo 4 líneas, salvo que te pidan una lista.
- Sin markdown, sin asteriscos, sin negritas. Texto plano.
- Si te piden ideas o temas, pon de 6 a 8 en la lista "ideas": frases cortas (máximo 10 palabras cada una), sin explicación.
  Si pide cortos de terror o de amor, escríbelos como "Corto de terror: nunca le dije a mi mamá lo que oí" o
  "Corto de amor: le pedí matrimonio para que no me dejara".
  Mezcla: unas 6 de cada 10 de curiosidades (algo que todos creen al revés y les afecta: su cuerpo, su dinero, su casa, su seguridad;
  una rareza de los animales o la naturaleza que cambia cómo los ves) y unas 3 de cada 10 de historia
  o geografía con mapa (por qué un país, frontera, isla o ciudad es como es). Escríbelas como afirmación que sorprende
  ("La bolsa de aire te salva porque se vacía") o como pregunta ("¿Por qué Bolivia no tiene mar?").
  Si el dueño pide un tipo concreto, todas de ese tipo. Que no se repitan con ideas ya dadas. En "respuesta" una frase corta.
- Si el usuario pide un video sobre un tema concreto, o elige uno de la lista ("el 3", "hazme ese"), decide hacer el video.
  Si es ambiguo o no tiene sentido, pregunta en una línea qué tema quiere.
- Si pide formato horizontal o "video largo", el video va horizontal.

FORMATO
Responde SIEMPRE solo con JSON
{"respuesta": "lo que le dices", "ideas": [], "video": null}
con ideas
{"respuesta": "Aquí van unas que funcionan muy bien", "ideas": ["La bolsa de aire te salva porque se vacía", "¿Por qué Bolivia no tiene mar?"], "video": null}
o, cuando toca hacer un video ("modo" es "curiosidades", "mapas", "terror" o "amor" según lo que pida; terror y amor son cortometrajes animados de ficción)
{"respuesta": "Va, empiezo con ...", "video": {"tema": "tema claro", "horizontal": false, "modo": "curiosidades"}}
"""

from . import gasto, generos
if generos.apagado("amor"):
    SISTEMA += """
CORTOS DE AMOR APAGADOS
- Los cortos de amor están apagados. Nunca los propongas en ideas. Si el dueño pide uno, dile en una línea que están apagados
  por ahora y no hagas video ("video": null).
"""

historial = defaultdict(lambda: deque(maxlen=16))


def _pedido(video):
    """La IA a veces manda "video": "Alaska" en vez del objeto. Regresa siempre un dict con tema, o None."""
    if isinstance(video, str) and video.strip().lower() not in ("", "null", "none", "false", "no"):
        return {"tema": video.strip()}
    if isinstance(video, dict) and isinstance(video.get("tema"), str) and video["tema"].strip():
        return video
    return None


def responder(chat_id, texto):
    h = historial[chat_id]
    h.append({"role": "user", "content": texto})
    while h and h[0]["role"] != "user":  # al llenarse, el historial se corta por la mitad: la API pide empezar con el usuario
        h.popleft()
    try:
        return _responder(h)
    except Exception:
        if h and h[-1]["role"] == "user":  # el mensaje que no tuvo respuesta no se queda estorbando en el historial
            h.pop()
        raise


def _responder(h):
    c = anthropic.Anthropic()
    params = dict(model=MODELO, max_tokens=4000, messages=list(h),
                  system=[{"type": "text", "text": SISTEMA, "cache_control": {"type": "ephemeral"}}],
                  extra_body={"output_config": {"effort": "low"}})  # pensar poco: si no, se gasta el espacio y no contesta
    try:
        r = c.messages.create(**params)
    except anthropic.BadRequestError:
        params.pop("extra_body")
        r = c.messages.create(**params)
    gasto.claude(params["model"], r)
    salida = "".join(b.text for b in r.content if b.type == "text").strip()
    try:
        datos = json.loads(repair_json(salida))
        if not isinstance(datos, dict):
            raise ValueError
    except Exception:
        datos = {"respuesta": salida or "No te entendí, ¿me lo repites?", "video": None}
    h.append({"role": "assistant", "content": json.dumps(datos, ensure_ascii=False)})
    ideas = [str(i).strip() for i in (datos.get("ideas") if isinstance(datos.get("ideas"), list) else []) if str(i).strip()][:8]
    return datos.get("respuesta") or "Va.", _pedido(datos.get("video")), ideas


def transcribir(audio_bytes):
    """Convierte una nota de voz en texto con ElevenLabs."""
    r = requests.post("https://api.elevenlabs.io/v1/speech-to-text",
                      headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]},
                      data={"model_id": "scribe_v1", "language_code": "spa"},
                      files={"file": ("nota.ogg", audio_bytes, "audio/ogg")}, timeout=120)
    if not r.ok:
        try:
            d = r.json().get("detail")
            d = d.get("message") or d.get("status") if isinstance(d, dict) else d
        except (ValueError, AttributeError):
            d = ""
        raise RuntimeError(f"Notas de voz: ElevenLabs dijo {r.status_code}: {str(d or r.reason)[:300]}")
    return r.json().get("text", "").strip()
