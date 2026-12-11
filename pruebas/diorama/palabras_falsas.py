"""Tiempos por palabra plausibles para una voz de unos 45 s (sin llamar a ElevenLabs)."""
import json, sys


def palabras(guion, ritmo=1.0):
    out, t = [], 0.12
    for w in guion.split():
        limpia = w.strip(".,;:¿?¡!")
        dur = (0.075 + 0.058 * len(limpia)) * ritmo
        out.append({"p": w, "t0": round(t, 3), "t1": round(t + dur, 3)})
        t += dur + 0.035
        if w.endswith((".", "?", "!")):
            t += 0.34
        elif w.endswith((",", ";", ":")):
            t += 0.17
    return {"duracion": round(out[-1]["t1"] + 0.3, 3), "palabras": out}


if __name__ == "__main__":
    spec = json.load(open(sys.argv[1]))
    d = palabras(spec["guion"])
    json.dump(d, open(sys.argv[2], "w"), ensure_ascii=False)
    print("duración", d["duracion"], "palabras", len(d["palabras"]))
