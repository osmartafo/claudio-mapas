"""json_repair falso con lo mínimo: quita texto después del JSON y cierra cadenas, listas y objetos cortados."""
import json


def _cerrar(t):
    pila, en_cadena, escape = [], False, False
    for ch in t:
        if en_cadena:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                en_cadena = False
            continue
        if ch == '"':
            en_cadena = True
        elif ch in "{[":
            pila.append("}" if ch == "{" else "]")
        elif ch in "}]" and pila:
            pila.pop()
    t = t + ('"' if en_cadena else "")
    t = t.rstrip().rstrip(",")
    if t.endswith(":"):
        t += " null"
    return t + "".join(reversed(pila))


def repair_json(texto, **k):
    texto = (texto or "").strip()
    try:
        json.loads(texto)
        return texto
    except Exception:
        pass
    # recorta al último cierre que deja un JSON válido
    for fin in range(len(texto), 0, -1):
        if texto[fin - 1] in "}]":
            try:
                json.loads(texto[:fin])
                return texto[:fin]
            except Exception:
                continue
    try:
        reparado = _cerrar(texto)
        json.loads(reparado)
        return reparado
    except Exception:
        return '""'
