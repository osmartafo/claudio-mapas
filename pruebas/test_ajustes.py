"""ajustes.py: lo que el dueño elige y lo que el piloto recuerda."""
from pruebas import _entorno
from pruebas._entorno import Base
import json, os, unittest

from story import ajustes


class Horario(Base):
    def test_cada_opcion_da_tantas_horas_como_videos(self):
        for n in ajustes.OPCIONES_POR_DIA:
            h = ajustes.horario(n)
            self.assertEqual(len(h), n, n)
            self.assertEqual(h, sorted(h), n)
            self.assertEqual(len(set(h)), n, f"horas repetidas con {n}")
            self.assertTrue(all(8 * 60 <= m <= 22 * 60 for m in h), (n, h))

    def test_horas_fuertes_para_pocos_videos(self):
        self.assertEqual(ajustes.horario(1), [660])
        self.assertEqual(ajustes.horario(3), [660, 900, 1140])

    def test_con_tolerancia_de_90_minutos_ningun_turno_cruza_medianoche(self):
        for n in ajustes.OPCIONES_POR_DIA:
            self.assertLessEqual(max(ajustes.horario(n)) + 90, 24 * 60)


class Estilo(Base):
    def test_fijar_y_volver_a_automatico(self):
        ajustes.fijar_estilo(111, "look", "satelite")
        ajustes.fijar_estilo(111, "voz", "abc")
        self.assertEqual(ajustes.estilo(111), {"look": "satelite", "voz": "abc"})
        ajustes.fijar_estilo(111, "look", "auto")
        self.assertEqual(ajustes.estilo(111), {"voz": "abc"})
        self.assertEqual(ajustes.estilo(222), {})

    def test_se_escribe_en_la_carpeta_de_datos(self):
        ajustes.fijar_estilo(1, "look", "noche")
        self.assertTrue(os.path.exists(os.path.join(self.datos, "ajustes.json")))
        self.assertFalse(os.path.exists(os.path.join(self.datos, "ajustes.json.tmp")))


class Piloto(Base):
    def test_solo_mapas_se_aplica_una_vez_y_respeta_los_botones(self):
        ajustes.fijar_piloto(activo=True, por_dia=3, secciones=["amor", "terror"])
        self.assertTrue(ajustes.solo_mapas_una_vez())
        p = ajustes.piloto()
        self.assertEqual((p["secciones"], p["activo"], p["por_dia"]), (["mapas"], True, 3))
        ajustes.fijar_piloto(secciones=["mapas", "amor"])
        self.assertFalse(ajustes.solo_mapas_una_vez())
        self.assertEqual(ajustes.piloto()["secciones"], ["mapas", "amor"])

    def test_valores_por_defecto(self):
        p = ajustes.piloto()
        self.assertFalse(p["activo"])
        self.assertEqual(p["por_dia"], 1)
        self.assertEqual(p["destinos"], {"fb": True, "ig": True, "yt": True, "tt": True})

    def test_cambios_parciales_conservan_lo_demas(self):
        ajustes.fijar_piloto(activo=True, chat=111)
        ajustes.fijar_piloto(destinos={"fb": False})
        p = ajustes.piloto()
        self.assertTrue(p["activo"])
        self.assertEqual(p["chat"], 111)
        self.assertEqual(p["destinos"], {"fb": False, "ig": True, "yt": True, "tt": True})


class Temas(Base):
    def test_anotar_sin_repetir_y_con_tope(self):
        ajustes.anotar_tema("a")
        ajustes.anotar_tema("a")
        self.assertEqual(ajustes.temas_hechos(), ["a"])
        for i in range(320):
            ajustes.anotar_tema(f"t{i}")
        t = ajustes.temas_hechos()
        self.assertEqual(len(t), 300)
        self.assertEqual(t[-1], "t319")

    def test_ideas_dadas_con_tope(self):
        ajustes.anotar_ideas([f"i{i}" for i in range(250)])
        self.assertEqual(len(ajustes.ideas_dadas()), 200)

    def test_reserva_del_piloto_salta_las_usadas(self):
        ajustes.guardar_ideas_piloto(["uno", "dos", "tres"])
        self.assertEqual(ajustes.sacar_idea_piloto({"uno"}), "dos")
        self.assertEqual(ajustes.sacar_idea_piloto(set()), "tres")
        self.assertIsNone(ajustes.sacar_idea_piloto(set()))

    def test_contador_del_dia(self):
        self.assertEqual(ajustes.visto_hoy("yt", "2026-12-11"), 0)
        self.assertEqual(ajustes.contar_hoy("yt", "2026-12-11"), 1)
        self.assertEqual(ajustes.contar_hoy("yt", "2026-12-11"), 2)
        self.assertEqual(ajustes.visto_hoy("yt", "2026-12-11"), 2)
        self.assertEqual(ajustes.visto_hoy("yt", "2026-12-12"), 0)


class ArchivoDanado(Base):
    # antes fallaba, error #23 de docs/auditoria.md
    def test_un_archivo_danado_no_borra_todos_los_ajustes(self):
        ajustes.fijar_piloto(activo=True, chat=111)
        for i in range(5):
            ajustes.anotar_tema(f"t{i}")
        with open(ajustes.ARCHIVO, "a") as f:  # una escritura a medias o un disco lleno dejan el JSON roto
            f.write("{")
        ajustes.fijar_estilo(111, "look", "noche")  # el siguiente guardado reescribe el archivo
        self.assertEqual(len(ajustes.temas_hechos()), 5, "se perdieron los temas hechos: el piloto repetirá temas")
