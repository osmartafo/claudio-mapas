"""Piloto automático: horarios, no publicar dos veces, sobrevivir errores, temas sin repetir y cupo de YouTube."""
from pruebas import _entorno
from pruebas._entorno import Base, BotTG, correr
import datetime as _dt, os, types, unittest
from unittest import mock
from zoneinfo import ZoneInfo

from story import bot, ajustes, charla, guionista, banco_temas


class Alto(Exception):
    """Corta el ciclo infinito del piloto después de unas vueltas."""


def reloj(hora, minuto):
    class Fijo(_dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return _dt.datetime(2026, 12, 11, hora, minuto, tzinfo=ZoneInfo("America/Mexico_City"))
    return Fijo


class Ciclo(Base):
    impide = None

    def correr_ciclo(self, hora, minuto, vueltas=3, piloto_uno=None):
        llamadas = {"sleep": 0}
        ceder = bot.asyncio.sleep  # el de verdad: deja correr al piloto, que va en segundo plano

        async def dormir(seg):
            llamadas["sleep"] += 1
            for _ in range(3):
                await ceder(0)
            if llamadas["sleep"] > vueltas:
                raise Alto()

        uno = piloto_uno or mock.AsyncMock()
        app = self.app = types.SimpleNamespace(bot=BotTG())
        with mock.patch.object(bot, "datetime", reloj(hora, minuto)), mock.patch.object(bot.asyncio, "sleep", dormir), \
                mock.patch.object(bot, "piloto_uno", uno), mock.patch.object(bot, "_algo_impide", mock.AsyncMock(return_value=self.impide)):
            with self.assertRaises(Alto):
                correr(bot.piloto_ciclo(app))
        return uno

    def test_produce_una_sola_vez_por_turno(self):
        ajustes.fijar_piloto(activo=True, chat=111, por_dia=1)
        uno = self.correr_ciclo(11, 5, vueltas=4)
        self.assertEqual(uno.await_count, 1)
        self.assertIn("2026-12-11 11:00", ajustes.piloto()["ultimo"])

    def test_tras_reiniciar_no_repite_el_turno(self):
        ajustes.fijar_piloto(activo=True, chat=111, por_dia=1)
        self.correr_ciclo(11, 5)
        self.assertEqual(self.correr_ciclo(11, 40).await_count, 0)

    def test_apagado_no_produce(self):
        ajustes.fijar_piloto(activo=False, chat=111)
        self.assertEqual(self.correr_ciclo(11, 5).await_count, 0)

    def test_respeta_el_horario_y_la_tolerancia(self):
        ajustes.fijar_piloto(activo=True, chat=111, por_dia=1)
        self.assertEqual(self.correr_ciclo(10, 59).await_count, 0)
        self.assertEqual(self.correr_ciclo(12, 31).await_count, 0)  # más de 90 minutos tarde
        self.assertEqual(self.correr_ciclo(12, 30).await_count, 1)

    def test_sin_saldo_no_gasta_avisa_una_vez_y_sigue_solo(self):
        ajustes.fijar_piloto(activo=True, chat=111, por_dia=1)
        self.impide = {"id": "claude", "nombre": "Claude", "detalle": "sin saldo", "pasos": ["Recarga"]}
        self.assertEqual(self.correr_ciclo(11, 5).await_count, 0)
        self.assertEqual(len(self.app.bot.enviados), 1)
        self.assertIn("Recarga", str(self.app.bot.enviados))
        ajustes.fijar_piloto(reintento=dict(ajustes.piloto()["reintento"], desde=0))
        self.assertEqual(self.correr_ciclo(13, 0, vueltas=2).await_count, 0)
        self.assertEqual(self.app.bot.enviados, [], "ya lo había avisado")
        self.impide = None
        ajustes.fijar_piloto(reintento=dict(ajustes.piloto()["reintento"], desde=0))
        self.assertEqual(self.correr_ciclo(14, 0).await_count, 1, "arreglado, sigue solo y una sola vez")
        self.assertIsNone(ajustes.piloto()["espera"])

    def test_un_turno_fallido_queda_anotado(self):
        ajustes.fijar_piloto(activo=True, chat=111, por_dia=1)
        self.correr_ciclo(11, 5, piloto_uno=mock.AsyncMock(return_value=False))
        self.assertEqual(ajustes.piloto()["ultimo"]["2026-12-11 11:00"], "falló")

    def test_no_empieza_si_hay_un_video_en_curso(self):
        ajustes.fijar_piloto(activo=True, chat=111, por_dia=1)
        with mock.patch.object(bot.cola, "locked", return_value=True):
            self.assertEqual(self.correr_ciclo(11, 5).await_count, 0)

    def test_sobrevive_a_una_excepcion(self):
        ajustes.fijar_piloto(activo=True, chat=111, por_dia=2)
        uno = mock.AsyncMock(side_effect=[RuntimeError("se cayó"), None])
        with self.assertLogs(level="ERROR"):
            self.correr_ciclo(11, 5, vueltas=2, piloto_uno=uno)
            self.correr_ciclo(19, 5, vueltas=2, piloto_uno=uno)
        self.assertEqual(uno.await_count, 2)


class Uno(Base):
    def setUp(self):
        super().setUp()
        self.video = os.path.join(self.tmp, "v.mp4")
        open(self.video, "wb").write(b"\x00" * 100)
        self.app = types.SimpleNamespace(bot=BotTG())
        self.publicados = []
        for p in (mock.patch.dict(bot.hechos, clear=True), mock.patch.dict(bot.contador),
                  mock.patch.object(bot.facebook, "configurado", return_value=True),
                  mock.patch.object(bot.youtube, "configurado", return_value=True),
                  mock.patch.object(bot.tiktok, "configurado", return_value=False),
                  mock.patch.object(bot.facebook, "publicar_reel", side_effect=lambda v, t: self.publicados.append("fb") or "https://fb/1"),
                  mock.patch.object(bot.facebook, "publicar_instagram", side_effect=lambda v, t: self.publicados.append("ig") or "https://ig/1"),
                  mock.patch.object(bot.youtube, "subir", side_effect=lambda v, t, p=None: self.publicados.append("yt") or "https://yt/1")):
            p.start()
            self.addCleanup(p.stop)
        ajustes.fijar_piloto(activo=True, chat=111)

    def hacer(self, *a):
        return self.video, "Título\n\nDesc"

    def test_usa_la_reserva_sin_repetir_y_publica(self):
        ajustes.anotar_tema("Ya hecho")
        ajustes.guardar_ideas_piloto(["Ya hecho", "Esa ranura de tu llave no está de adorno"])
        with mock.patch.object(bot, "hacer_video", side_effect=self.hacer) as hv, mock.patch.object(charla, "responder") as resp:
            correr(bot.piloto_uno(self.app, 111))
        resp.assert_not_called()
        self.assertEqual(hv.call_args.args[0], "Esa ranura de tu llave no está de adorno")
        self.assertEqual(sorted(self.publicados), ["fb", "ig", "yt"])
        self.assertIn("Esa ranura de tu llave no está de adorno", ajustes.temas_hechos())
        self.assertTrue(any(t == "video" for t, *_ in self.app.bot.enviados))

    def test_pide_ideas_y_guarda_las_sobrantes(self):
        ideas = ["¿Por qué el pan se pone duro?", "¿Por qué bostezamos?", "Corto de amor: no se usa"]
        with mock.patch.object(bot.generos, "APAGADOS", {"amor"}), mock.patch.object(bot, "hacer_video", side_effect=self.hacer) as hv, \
                mock.patch.object(charla, "responder", return_value=("ok", None, ideas)):
            correr(bot.piloto_uno(self.app, 111))
        self.assertEqual(hv.call_args.args[0], ideas[0])
        self.assertEqual(ajustes.sacar_idea_piloto(set()), ideas[1])
        self.assertIsNone(ajustes.sacar_idea_piloto(set()), "las ideas de un tipo apagado no se guardan")

    def test_si_la_ia_falla_usa_el_banco(self):
        with mock.patch.object(bot, "hacer_video", side_effect=self.hacer) as hv, \
                mock.patch.object(charla, "responder", side_effect=RuntimeError("sin red")), self.assertLogs(level="ERROR"):
            correr(bot.piloto_uno(self.app, 111))
        self.assertIn(hv.call_args.args[0], banco_temas.CURIOSIDADES + banco_temas.MAPAS)

    def test_respeta_el_cupo_diario_de_youtube(self):
        ajustes.guardar_ideas_piloto(["¿Por qué bostezamos?"])
        hoy = bot.dia_youtube()
        for _ in range(bot.YT_MAX_DIA):
            ajustes.contar_hoy("yt", hoy)
        with mock.patch.object(bot, "hacer_video", side_effect=self.hacer):
            correr(bot.piloto_uno(self.app, 111))
        self.assertNotIn("yt", self.publicados)

    def guion_pagado(self, tema):
        """Deja un spec.json del tema, como si el guion ya se hubiera pagado en el primer intento."""
        import json
        from story import fabrica
        carpeta = os.path.join(fabrica.SALIDA, fabrica.nombre_carpeta(tema))
        os.makedirs(carpeta, exist_ok=True)
        json.dump({"tema": tema}, open(os.path.join(carpeta, "spec.json"), "w"))

    def test_si_el_video_falla_dos_veces_avisa_y_no_publica(self):
        # el segundo intento solo se hace cuando ya hay un guion pagado que reusar (error #10)
        ajustes.guardar_ideas_piloto(["¿Por qué bostezamos?"])
        self.guion_pagado("¿Por qué bostezamos?")
        with mock.patch.object(bot, "hacer_video", side_effect=RuntimeError("ffmpeg falló")) as hv, self.assertLogs(level="ERROR"):
            correr(bot.piloto_uno(self.app, 111))
        self.assertEqual(hv.call_count, 2)
        self.assertEqual(hv.call_args_list[1].args[3], False, "el segundo intento reusa lo pagado")
        self.assertEqual(self.publicados, [])
        self.assertFalse(bot.cola.locked())

    def test_lo_reintenta_una_vez_mas_tarde_sin_repagar(self):
        ajustes.guardar_ideas_piloto(["¿Por qué bostezamos?"])
        with mock.patch.object(bot, "hacer_video", side_effect=RuntimeError("Bad gateway")), self.assertLogs(level="ERROR"):
            self.assertIs(correr(bot.piloto_uno(self.app, 111)), False)
        r = ajustes.piloto()["reintento"]
        self.assertEqual((r["tema"], r["intentos"]), ("¿Por qué bostezamos?", 1))
        ajustes.fijar_piloto(reintento=None)
        with mock.patch.object(bot, "hacer_video", side_effect=RuntimeError("otra vez")) as hv, self.assertLogs(level="ERROR"):
            correr(bot.piloto_uno(self.app, 111, r["tema"], r["intentos"]))
        self.assertIs(hv.call_args.args[3], False, "reusa guion y voz")
        self.assertIsNone(ajustes.piloto()["reintento"], "no insiste para siempre")

    def test_tras_reiniciarse_retoma_solo_lo_que_no_habia_publicado(self):
        for fase, solo in (("haciendo", True), ("entregando", False)):
            ajustes.fijar_piloto(reintento=None, en_curso={"tema": "Alaska", "desde": 1, "fase": fase, "intentos": 0})
            with mock.patch.object(bot, "PERMITIDOS", {111}):
                correr(bot.avisar_actualizacion(self.app))
            self.assertEqual(bool(ajustes.piloto()["reintento"]), solo, fase)

    def test_video_con_fallas_graves_no_se_publica_y_avisa(self):  # error #7
        ajustes.guardar_ideas_piloto(["¿Por qué bostezamos?"])
        with mock.patch.object(bot, "hacer_video", side_effect=self.hacer), \
                mock.patch.object(bot, "fallas_graves", return_value=["no tiene audio"]), self.assertLogs(level="ERROR"):
            correr(bot.piloto_uno(self.app, 111))
        self.assertEqual(self.publicados, [])
        videos = [c for t, _, c, _ in self.app.bot.enviados if t == "video"]
        self.assertEqual(len(videos), 1, "el dueño recibe el video para revisarlo")
        self.assertIn("⚠️", videos[0])

    def test_video_trabado_libera_la_cola_y_no_reintenta(self):  # error #6
        import time as _t
        ajustes.guardar_ideas_piloto(["¿Por qué bostezamos?"])
        self.guion_pagado("¿Por qué bostezamos?")
        with mock.patch.object(bot, "LIMITE_VIDEO", 0.2), \
                mock.patch.object(bot, "hacer_video", side_effect=lambda *a: _t.sleep(1)) as hv, self.assertLogs(level="ERROR"):
            correr(bot.piloto_uno(self.app, 111))
        self.assertEqual(hv.call_count, 1)
        self.assertFalse(bot.cola.locked())
        self.assertEqual(self.publicados, [])

    # error #10
    def test_si_falla_el_guion_no_se_paga_dos_veces(self):
        ajustes.guardar_ideas_piloto(["¿Por qué bostezamos?"])
        with mock.patch.object(guionista, "escribir_curiosidad", side_effect=ValueError("El director no armó suficientes escenas")) as cur, \
                self.assertLogs(level="ERROR"):
            correr(bot.piloto_uno(self.app, 111))
        self.assertEqual(cur.call_count, 1, "el segundo intento vuelve a escribir y cobrar el guion completo")

    # antes fallaba, error #17
    def test_una_subida_fallida_no_gasta_el_cupo_de_youtube(self):
        ajustes.guardar_ideas_piloto(["¿Por qué bostezamos?"])
        with mock.patch.object(bot, "hacer_video", side_effect=self.hacer), \
                mock.patch.object(bot.youtube, "subir", side_effect=RuntimeError("YouTube dijo 500")), self.assertLogs(level="ERROR"):
            correr(bot.piloto_uno(self.app, 111))
        self.assertEqual(ajustes.visto_hoy("yt", bot.dia_youtube()), 0)
