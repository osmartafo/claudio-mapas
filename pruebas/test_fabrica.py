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

    @unittest.expectedFailure  # error #9
    def test_palabras_que_contienen_otra_no_cambian_el_tipo(self):
        for t in ("¿Por qué los mapaches lavan su comida?", "¿Por qué la fruta se pone café?",
                  "¿Por qué el unicel es aislante?", "Tu estado de ánimo cambia con el clima"):
            self.assertEqual(fabrica.modo_de(t), "curiosidades", t)

    @unittest.expectedFailure  # error #9
    def test_lenguas_romances_no_es_un_corto_de_amor(self):
        # hoy se clasifica como "amor", que está apagado: el bot rechaza el tema
        self.assertNotEqual(fabrica.modo_de("¿Por qué las lenguas romances se parecen tanto?"), "amor")

    @unittest.expectedFailure  # error #9
    def test_fantasma_o_aparecido_no_siempre_es_terror(self):
        self.assertNotEqual(fabrica.modo_de("¿Cómo ha aparecido tanto plástico en el océano?"), "terror")

    @unittest.expectedFailure  # error #9
    def test_banco_de_mapas_bien_clasificado(self):
        malos = [t for t in banco_temas.MAPAS if fabrica.modo_de(t) != "mapas"]
        self.assertEqual(malos, [], "estas ideas del banco de mapas salen como curiosidad 3D")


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

    @unittest.expectedFailure  # error #13
    def test_temas_distintos_con_las_mismas_seis_primeras_palabras(self):
        self._intento("Por qué los gatos ronronean cuando están felices")
        # otro tema: hoy se reusa el guion y la voz del primero y sale un video equivocado
        self.assertIsNone(fabrica._previa("Por qué los gatos ronronean cuando tienen miedo"))


class Limpia(Base):
    def test_quita_escenas_cuya_frase_no_se_dice(self):
        v = voz_de("la isla tiene dos dueños desde mil ochocientos")
        spec = {"escenas": [{"desde": "la isla"}, {"desde": "dos dueños"}, {"desde": "zzz nunca"},
                            {"desde": "mil", "zonas": [{"zona": "x", "desde": "qqq"}, {"zona": "y"}]}]}
        buenas = fabrica._limpia(spec, v)
        self.assertEqual([e["desde"] for e in buenas], ["la isla", "dos dueños", "mil"])
        self.assertEqual(buenas[-1]["zonas"], [{"zona": "y"}])

    @unittest.expectedFailure  # error #8
    def test_escena_sin_desde_no_tumba_el_video(self):
        v = voz_de("la isla tiene dos dueños")
        spec = {"escenas": [{"desde": "la isla"}, {"tipo": "3d"}, {"desde": "dos dueños"}]}
        buenas = fabrica._limpia(spec, v)  # hoy: KeyError, que hacer_video no atrapa
        self.assertEqual(len(buenas), 2)

    @unittest.expectedFailure  # error #8
    def test_desde_que_no_es_texto_no_tumba_el_video(self):
        v = voz_de("en mil ochocientos cuarenta y ocho")
        try:
            v.en(1848)  # la IA a veces manda números
        except ValueError:
            pass  # lo esperado: ValueError, que el código sí maneja


class TiposApagados(Base):
    def test_no_gasta_en_un_corto_de_amor_apagado(self):
        self.assertTrue(generos.apagado("amor"))
        with mock.patch("story.guionista.escribir_curiosidad") as cur, mock.patch("story.guionista.escribir") as esc:
            with self.assertRaises(RuntimeError):
                fabrica.hacer_video("Corto de amor: la playlist", aviso=lambda *a: None)
        cur.assert_not_called()
        esc.assert_not_called()
