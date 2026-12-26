"""¿Suena a persona o a IA? El tercer revisor. Se mide en código, no gasta llamadas.

Usa la idea del parafraseo académico humano: a la IA no la delata una palabra, la delata escribir PAREJO y repetir fórmulas. De ahí se
tomó el criterio, no el estilo de tesis: estos guiones son para decirse en voz alta, así que lo normal al hablar (repetir "le dije",
frases cortas, empezar con "y") no se castiga.
"""
import re, statistics

FORMULAS = (
    "en conclusion", "en resumen", "en definitiva", "en sintesis", "para concluir", "cabe destacar", "cabe senalar", "es importante",
    "es fundamental", "es crucial", "la importancia de", "un papel fundamental", "no solo", "sino tambien", "sin embargo", "no obstante",
    "asimismo", "por lo tanto", "por ende", "en primer lugar", "por un lado", "por otro lado", "sin lugar a dudas", "un testimonio de",
    "un sinfin de", "abre la puerta", "que significa esto", "por que importa esto", "me di cuenta de que", "en ese momento entendi",
    "entendi que", "comprendi que", "nada volvio a ser igual", "nunca volvio a ser igual", "y ahi estaba la verdad", "el silencio lo dijo todo",
    "a veces el amor", "a veces amar", "hay amores que", "hay silencios que", "hay heridas que",
)
GASTADAS = ("significativo", "crucial", "relevante", "profundizar", "fomentar", "potenciar", "facilitar", "utilizar", "realizar", "abordar",
            "robusto", "innovador", "dinamico", "dinamica", "aspectos", "panorama", "tapiz")
VOZ = """QUE SUENE A PERSONA, no a inteligencia artificial
- Nada de frases en espejo ("Uno puso el dinero. El otro puso todo lo demás", "No es miedo. Es costumbre"). Suenan a frase de taza.
- No expliques la lección ni lo que sentiste. Di el siguiente hecho.
- Que no salgan todas las frases del mismo tamaño: una larga que se enreda contando y luego una corta.
- Un dato que nadie inventaría (cuántos pagos, qué día, qué estaba comiendo) vale más que un adjetivo."""


def _plano(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(t or "").lower()) if unicodedata.category(c) != "Mn")


def _frases(t):
    return [f.strip() for f in re.split(r"(?<=[.!?])\s+|\n+", str(t or "")) if re.search(r"\w", f)]


def _palabras(t):
    return re.findall(r"\w+", _plano(t))


_NIEGA = re.compile(r"^(?:y |pero )?no (es|era|fue|son|eran|te|nos|me|se trata de)\b")
_PAREJAS = (("uno", "el otro"), ("una", "la otra"), ("el", "yo"), ("ella", "yo"), ("yo", "el"), ("yo", "ella"), ("antes", "ahora"),
            ("unos", "otros"))


def espejos(texto):
    """Parejas de frases que se contestan: «No te salva llena. Te salva vacía», «Uno puso el dinero. El otro, lo demás»."""
    salida, fr = [], _frases(texto)
    for a, b in zip(fr, fr[1:]):
        pa, pb = " ".join(_palabras(a)), " ".join(_palabras(b))
        if max(len(pa.split()), len(pb.split())) > 12:
            continue
        niega = _NIEGA.match(" ".join(_palabras(re.split(r"[,;:]", a)[-1])))
        pronombre = "?" not in a + b and any(pa.startswith(x + " ") and pb.startswith(y + " ") for x, y in _PAREJAS)
        # con te/me/nos hace falta más: «No te vi. Te marqué» es contar algo, no un espejo
        directo = niega and (pb.startswith(niega.group(1) + " ") or pb.startswith("sino "))
        if pronombre or directo:
            salida.append(f"{a} {b}")
    for f in fr:
        if re.search(r"\bno (?:es|era|fue) [^.,;]{2,40}[,;] (?:es|era|fue|sino) ", _plano(f)):
            salida.append(f)
    return salida


def huellas(texto, cierre=""):
    """Lo que suena a IA, dicho como instrucciones para corregirlo. Lista vacía si suena a persona."""
    malo, fr = [], _frases(texto)
    plano = " " + " ".join(_palabras(str(texto) + " " + str(cierre))) + " "
    usadas = [f for f in FORMULAS if f" {f} " in plano] + [g for g in GASTADAS if f" {g} " in plano]
    if usadas:
        malo.append("Suena a IA: quita estas fórmulas y di un hecho: " + ", ".join(usadas))
    esp = espejos(texto)
    if len(esp) >= 2:
        malo.append("Suena a IA: frases en espejo. Deja una sola y cuenta las demás de corrido: " + " / ".join(esp[:3]))
    if espejos(cierre):
        malo.append(f'El cierre escrito es una frase en espejo ("{cierre}"). Cámbialo por un hecho que siga pasando hoy.')
    largos = [len(_palabras(f)) for f in fr]
    if len(largos) >= 8 and statistics.pstdev(largos) / statistics.mean(largos) < 0.30:
        malo.append("Suena a IA: todas las frases miden casi lo mismo. Une dos con un porque y deja otra muy corta.")
    inicios = [" ".join(_palabras(f)[:2]) for f in fr]
    for i in range(len(inicios) - 2):
        if inicios[i] and inicios[i] == inicios[i + 1] == inicios[i + 2]:
            malo.append(f'Tres frases seguidas empiezan con "{inicios[i]}". Cambia el arranque de dos.')
            break
    if len(re.findall(r"[—–]", str(texto))) >= 2:
        malo.append("Quita las rayas: al hablar no existen.")
    return malo
