"""Lo que se oye y lo que el bot escucha: la música bajo la reflexión final y las notas de voz."""
from pruebas import _entorno  # noqa: F401
from pruebas._entorno import Base
import os, re, subprocess, types
from unittest import mock

from story import charla, motor, salud


class Final(Base):
    def test_la_musica_sigue_cuando_ya_nadie_habla(self):
        """El compresor cortaba la música al acabarse la voz: los finales salían mudos."""
        voz, mus, fx = (os.path.join(self.tmp, f) for f in ("v.wav", "m.wav", "x.wav"))
        for ruta, tono, seg in ((voz, 440, 3), (mus, 200, 12), (fx, 900, 1)):
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine={tono}:d={seg}", ruta], check=True)
        for efectos in (None, fx):
            s = types.SimpleNamespace(W=64, H=64, duracion=9.0, voz=types.SimpleNamespace(duracion=3.0))
            s._volumen_musica = lambda s=s: motor.Short._volumen_musica(s)
            with mock.patch.object(motor.subprocess, "Popen", side_effect=RuntimeError("alto")) as p, self.assertRaises(RuntimeError):
                motor.Short.render(s, os.path.join(self.tmp, "o.mp4"), voz, mus, sfx_wav=efectos)
            orden = p.call_args.args[0]
            i = orden.index("-filter_complex")
            entradas = [a for n in range(len(orden)) if orden[n] == "-i" and orden[n + 1] != "-" for a in ("-i", orden[n + 1])]
            grafo = re.sub(r"\[(\d):a\]", lambda m: f"[{int(m.group(1)) - 1}:a]", orden[i + 1])
            sale = os.path.join(self.tmp, "o.wav")
            subprocess.run(["ffmpeg", "-y", "-v", "error", *entradas, "-filter_complex", grafo, "-map", "[aud]", "-t", "9", sale], check=True)
            r = subprocess.run(["ffmpeg", "-i", sale, "-ss", "6", "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
            self.assertGreater(float(re.search(r"mean_volume: (\S+)", r).group(1)), -30)


class NotasDeVoz(Base):
    def test_sin_permiso_dice_que_hacer(self):
        r = mock.Mock(ok=False, status_code=401, reason="Unauthorized")
        r.json.return_value = {"detail": {"status": "missing_permissions", "message": "falta speech_to_text"}}
        with mock.patch.dict(os.environ, {"ELEVENLABS_API_KEY": "x"}), mock.patch.object(charla.requests, "post", return_value=r), self.assertRaises(RuntimeError) as c:
            charla.transcribir(b"x")
        titulo, pasos = salud.receta(c.exception)
        self.assertIn("escuchar", titulo)
        self.assertIn("Speech to Text", " ".join(pasos))
