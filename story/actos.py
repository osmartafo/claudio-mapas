"""Lo que hacen las cosas en una escena 3D (assets/tres/vida.js). Son maneras de moverse, no escenas hechas: peso, material
que cede, luz y aire. La IA pide un verbo sobre un objeto de su escena y aquí se revisa que exista y que los números sean sanos."""

VERBOS = {  # verbo -> (necesita objeto, qué hace)
    "cae": (True, 'cae de "alto" metros, rebota y se acomoda'),
    "desliza": (True, 'alguien que no se ve lo empuja: "hacia": [x,y,z] en metros'),
    "mece": (True, "cuelga y se queda meciéndose"),
    "suena": (True, "vibra a ráfagas, como un despertador o un teléfono"),
    "hunde": (True, 'cama o sillón: el cojín se hunde como si alguien se sentara; "sale": true si se levanta'),
    "vapor": (True, "sale vapor de algo caliente"),
    "parpadea": (True, 'un foco falla; "muere": true si al final se apaga'),
    "polvo": (False, "polvo flotando en la luz"),
    "lluvia": (False, "llueve, solo en exteriores"),
}
_NUMEROS = {"t": (0, 8), "alto": (0.03, 2.5), "rebote": (0.05, 0.6), "dura": (0.2, 6), "grados": (1, 40), "hz": (0.2, 3), "escala": (0.3, 6),
            "fuerza": (0.02, 1), "acaba": (0.3, 8), "radio": (0.05, 1.2), "hondo": (0.01, 0.3)}
MAXIMO = 3


def limpiar(actos, objetos):
    """Solo actos que se pueden dibujar sobre los objetos de esta escena, máximo 3."""
    ids, salida = {o.get("id") for o in objetos or [] if isinstance(o, dict)}, []
    for a in actos if isinstance(actos, list) else []:
        v = VERBOS.get(a.get("verbo")) if isinstance(a, dict) else None
        if not v or v[0] and a.get("id") not in ids:
            continue
        limpio = {"verbo": a["verbo"], **({"id": a["id"]} if v[0] else {})}
        for k, (lo, hi) in _NUMEROS.items():
            if isinstance(a.get(k), (int, float)) and not isinstance(a.get(k), bool):
                limpio[k] = min(hi, max(lo, a[k]))
        for k in ("sale", "muere"):
            if a.get(k) is True:
                limpio[k] = True
        h = a.get("hacia")
        if isinstance(h, list) and len(h) == 3 and all(isinstance(x, (int, float)) for x in h):
            limpio["hacia"] = [min(2, max(-2, x)) for x in h]
        elif a["verbo"] == "desliza":
            continue
        salida.append(limpio)
    return salida[:MAXIMO]


def menu():
    return "\n".join(f'- "{k}": {d}' for k, (_, d) in VERBOS.items())
