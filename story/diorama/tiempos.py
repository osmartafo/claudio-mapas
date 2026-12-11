"""Tiempos de la voz sin depender de skia (copia fiel de motor.Voz, para que el diorama y sus pruebas
no tengan que importar el motor clásico)."""
import json
import unicodedata


def _n(s):
    s = unicodedata.normalize("NFD", str(s).lower())
    return "".join(c for c in s if c.isalnum())


class Voz:
    def __init__(self, palabras, duracion):
        self.palabras, self.duracion = palabras, duracion
        self._lista = [_n(w["p"]) for w in palabras]

    @classmethod
    def de_archivo(cls, ruta):
        d = json.load(open(ruta))
        return cls(d["palabras"], d["duracion"])

    def en(self, frase, desde_t=0.0):
        """Segundo en que la voz empieza a decir la frase (la primera vez después de desde_t)."""
        obj = [x for x in (_n(p) for p in str(frase).split()) if x]
        for i in range(len(self._lista) - len(obj) + 1):
            if obj and self.palabras[i]["t0"] >= desde_t - 0.01 and self._lista[i:i + len(obj)] == obj:
                return self.palabras[i]["t0"]
        for i, w in enumerate(self._lista):
            if self.palabras[i]["t0"] >= desde_t - 0.01 and obj and w == obj[0]:
                return self.palabras[i]["t0"]
        raise ValueError(f"La voz no dice «{frase}»")

    def corte(self, frase, desde_t=0.0):
        t = self.en(frase, desde_t)
        prev = max((w["t1"] for w in self.palabras if w["t1"] <= t + 1e-3), default=0.0)
        return round(max(prev + 0.04, t - 0.25, desde_t), 3)

    def dice(self, frase, desde_t=0.0):
        try:
            self.en(frase, desde_t)
            return True
        except ValueError:
            return False
