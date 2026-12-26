"""fabrica.py: tipo de video, carpetas, reuso de intentos y limpieza de escenas."""
from pruebas import _entorno
from pruebas._entorno import Base
import json, os, time, unittest
from unittest import mock

from story import fabrica, banco_temas, generos
from story.motor import Voz


def voz_de(texto):
    palabras = [{"p": w, "t0": i * 0.4, "t1": i * 0.4 + 0.35} for i, w in enumerate(texto.split())]
    return Voz(palabras, len(palabras) * 0.4)


class Nombres(Base):
    def test_slug_sin_acentos_ni_signos_y_seis_palabras(self):
        self.assertEqual(fabrica._slug("¿Por qué Bolivia no tiene mar? Una historia larga"), "por-que-bolivia-no-tiene-mar")

    def test_nombre_de_carpeta_con_fecha(self):
        n = fabrica.nombre_carpeta("Hola mundo")
        self.assertRegex(n, r"^\d{8}-\d{4}-hola-mundo$")


class ModoDe(Base):
    def test_prefijos_de_cortos(self):
        self.assertEqual(fabrica.modo_de("Corto de terror: el taquero de las dos"), "terror")
        self.assertEqual(fabrica.modo_de("Corto de amor: la playlist"), "amor")
        self.assertEqual(fabrica.modo_de("una leyenda urbana del metro"), "terror")

    def test_geografia_y_curiosidades(self):
        self.assertEqual(fabrica.modo_de("¿Por qué Bolivia no tiene mar?"), "mapas")
        self.assertEqual(fabrica.modo_de("La frontera más rara del mundo"), "mapas")
        self.assertEqual(fabrica.modo_de("Esa ranura de tu llave no está de adorno"), "curiosidades")
        self.assertEqual(fabrica.modo_de("Los billetes de Canadá huelen a maple"), "curiosidades")

    def test_banco_de_curiosidades_y_terror_bien_clasificado(self):
        for t in banco_temas.CURIOSIDADES:
            self.assertEqual(fabrica.modo_de(t), "curiosidades", t)
        for t in banco_temas.TERROR:
            self.assertEqual(fabrica.modo_de(t), "terror", t)

    # error #9
    def test_palabras_que_contienen_otra_no_cambian_el_tipo(self):
        for t in ("¿Por qué los mapaches lavan su comida?", "¿Por qué la fruta se pone café?",
                  "¿Por qué el unicel es aislante?", "Tu estado de ánimo cambia con el clima"):
            self.assertEqual(fabrica.modo_de(t), "curiosidades", t)

    # error #9
    def test_lenguas_romances_no_es_un_corto_de_amor(self):
        # hoy se clasifica como "amor", que está apagado: el bot rechaza el tema
        self.assertNotEqual(fabrica.modo_de("¿Por qué las lenguas romances se parecen tanto?"), "amor")

    # error #9
    def test_fantasma_o_aparecido_no_siempre_es_terror(self):
        self.assertNotEqual(fabrica.modo_de("¿Cómo ha aparecido tanto plástico en el océano?"), "terror")

    # error #9
    def test_banco_de_mapas_bien_clasificado(self):
        malos = [t for t in banco_temas.MAPAS if fabrica.modo_de(t) != "mapas"]
        self.assertEqual(malos, [], "estas ideas del banco de mapas salen como curiosidad 3D")


    def test_palabras_completas_siguen_siendo_mapas(self):  # error #9
        self.assertEqual(fabrica.modo_de("¿Por qué el capitalismo ganó?"), "curiosidades")
        self.assertEqual(fabrica.modo_de("¿Por qué la capital de Brasil está en medio de la nada?"), "mapas")
        self.assertEqual(fabrica.modo_de("El Estado de México rodea a la capital"), "mapas")
        self.assertEqual(fabrica.modo_de("Los fantasmas del convento de Puebla"), "terror")


class Previa(Base):
    def _intento(self, tema, horas_atras=0, nombre=None):
        carpeta = os.path.join(fabrica.SALIDA, nombre or ("20261201-1200-" + fabrica._slug(tema)))
        os.makedirs(carpeta, exist_ok=True)
        ruta = os.path.join(carpeta, "spec.json")
        json.dump({"titulo": tema}, open(ruta, "w"))
        t = time.time() - horas_atras * 3600
        os.utime(ruta, (t, t))
        return carpeta

    def test_reusa_el_intento_del_mismo_tema(self):
        c = self._intento("¿Por qué Bolivia no tiene mar?")
        self.assertEqual(fabrica._previa("¿Por qué Bolivia no tiene mar?"), c)

    def test_no_reusa_intentos_de_mas_de_48_horas(self):
        self._intento("Tema viejo", horas_atras=49)
        self.assertIsNone(fabrica._previa("Tema viejo"))

    # error #13
    def test_temas_distintos_con_las_mismas_seis_primeras_palabras(self):
        self._intento("Por qué los gatos ronronean cuando están felices")
        # otro tema: hoy se reusa el guion y la voz del primero y sale un video equivocado
        self.assertIsNone(fabrica._previa("Por qué los gatos ronronean cuando tienen miedo"))


    def test_reusa_por_el_tema_guardado_aunque_el_titulo_sea_otro(self):  # error #13
        c = self._intento("Por qué los gatos ronronean cuando están felices")
        json.dump({"titulo": "El motor secreto del gato", "tema": "Por qué los gatos ronronean cuando están felices"},
                  open(os.path.join(c, "spec.json"), "w"))
        self.assertEqual(fabrica._previa("Por qué los gatos ronronean cuando están felices"), c)


class Revision(Base):
    """error #7: revisar_final deja las fallas graves junto al video para que el piloto no lo publique."""
    def correr(self, ffprobe, stderr=""):
        import subprocess
        def falso(args, **k):
            salida = ffprobe if args[0] == "ffprobe" else ""
            return subprocess.CompletedProcess(args, 0, stdout=salida, stderr=stderr if args[0] == "ffmpeg" else "")
        video = os.path.join(self.tmp, "video_noche.mp4")
        with mock.patch("subprocess.run", side_effect=falso), mock.patch("story.monitor.registrar"):
            fabrica.revisar_final(video, 40.0)
        return fabrica.fallas_graves(video)

    def test_sin_audio_es_grave(self):
        graves = self.correr(json.dumps({"format": {"duration": "40.0"}, "streams": [{"codec_type": "video"}]}))
        self.assertEqual(graves, ["no tiene audio"])

    def test_mucho_negro_es_grave_y_un_poco_no(self):
        ok = json.dumps({"format": {"duration": "40.0"}, "streams": [{"codec_type": "video"}, {"codec_type": "audio"}]})
        poco = "[blackdetect @ 0x1] black_start:0 black_end:1.6 black_duration:1.6"
        self.assertEqual(self.correr(ok, poco), [])
        mucho = poco + "\n[blackdetect @ 0x1] black_start:10 black_end:30 black_duration:20"
        self.assertEqual(self.correr(ok, mucho), ["21.6 s en negro"])

    def test_archivo_ilegible_es_grave(self):
        self.assertEqual(self.correr(""), ["el archivo de video no se puede leer"])


class Limpia(Base):
    def test_quita_escenas_cuya_frase_no_se_dice(self):
        v = voz_de("la isla tiene dos dueños desde mil ochocientos")
        spec = {"escenas": [{"desde": "la isla"}, {"desde": "dos dueños"}, {"desde": "zzz nunca"},
                            {"desde": "mil", "zonas": [{"zona": "x", "desde": "qqq"}, {"zona": "y"}]}]}
        buenas = fabrica._limpia(spec, v)
        self.assertEqual([e["desde"] for e in buenas], ["la isla", "dos dueños", "mil"])
        self.assertEqual(buenas[-1]["zonas"], [{"zona": "y"}])

    # error #8
    def test_escena_sin_desde_no_tumba_el_video(self):
        v = voz_de("la isla tiene dos dueños")
        spec = {"escenas": [{"desde": "la isla"}, {"tipo": "3d"}, {"desde": "dos dueños"}]}
        buenas = fabrica._limpia(spec, v)
        self.assertEqual(len(buenas), 2)

    # error #8. Antes la prueba solo llamaba v.en(1848) y no comprobaba nada (el AttributeError tumbaba la prueba,
    # así que el expectedFailure "pasaba" por un error y no por una afirmación). Ahora comprueba lo que importa:
    # un número es "la voz no lo dice" (ValueError) y _limpia quita esa escena sin tronar.
    def test_desde_que_no_es_texto_no_tumba_el_video(self):
        v = voz_de("en mil ochocientos cuarenta y ocho")
        with self.assertRaises(ValueError):
            v.en(1848)
        spec = {"escenas": [{"desde": "en mil"}, {"desde": 1848}, {"desde": None}, "no es dict", {"desde": "cuarenta y ocho"}]}
        self.assertEqual([e["desde"] for e in fabrica._limpia(spec, v)], ["en mil", "cuarenta y ocho"])

    def test_el_motor_clasico_quita_la_escena_sin_desde(self):  # error #8
        from story.motor import Short
        v = voz_de("la isla tiene dos dueños")
        spec = {"escenas": [{"desde": "la isla"}, {"tipo": "3d"}, {"desde": "dos dueños"}]}
        import types
        with self.assertRaises(ValueError):  # antes KeyError; ValueError lo atrapa hacer_video y manda a _limpia
            Short._resolver(types.SimpleNamespace(spec=spec, voz=v, escenas=[]))


class TiposApagados(Base):
    def test_no_gasta_en_un_corto_de_amor_apagado(self):
        with mock.patch.object(generos, "APAGADOS", {"amor"}), mock.patch("story.guionista.escribir_curiosidad") as cur, mock.patch("story.guionista.escribir") as esc:
            with self.assertRaises(RuntimeError):
                fabrica.hacer_video("Corto de amor: la playlist", aviso=lambda *a: None)
        cur.assert_not_called()
        esc.assert_not_called()


class ModoDeTemasDelCanal(unittest.TestCase):
    """Temas típicos del canal que no deben caer en otro tipo."""
    def test_historia_de_paises_es_mapa(self):
        from story.fabrica import modo_de
        for t in ("¿Por qué México perdió Texas?", "¿Por qué México vendió La Mesilla?", "¿Por qué Guatemala reclama Belice?"):
            self.assertEqual(modo_de(t), "mapas", t)

    def test_leyendas_mexicanas_son_terror(self):
        from story.fabrica import modo_de
        for t in ("Leyenda de la Llorona", "La leyenda del Charro Negro"):
            self.assertEqual(modo_de(t), "terror", t)

    def test_cosas_de_casa_son_curiosidad(self):
        from story.fabrica import modo_de
        for t in ("¿Por qué los mapaches lavan su comida?", "¿Por qué Canadá compró tanto maíz?"):
            self.assertEqual(modo_de(t), "curiosidades", t)
