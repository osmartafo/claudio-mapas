"""Autodiagnóstico, reparaciones y cuenta de gasto. Sin red: cada servicio contesta lo que la prueba le dice."""
from pruebas import _entorno  # noqa: F401
from pruebas._entorno import Base, HTTPFalso, Resp
import os, time, types
from unittest import mock

import requests

from story import ajustes, bot, catalogo, gasto, monitor, salud

CLAUDE, VOZ = "api.anthropic.com", "user/subscription"


class Servicios(Base):
    def red(self, *reglas):
        return HTTPFalso(list(reglas)).instalar(self)

    def test_claude(self):
        for resp, estado, titulo in (
                (Resp(200, {}), "ok", None),
                (Resp(400, {"error": {"message": "Your credit balance is too low to access the API"}}), "mal", "saldo"),
                (Resp(401, {"error": {"message": "invalid x-api-key"}}), "mal", "llave"),
                (Resp(404, {"error": {"message": "model: x"}}), "mal", "modelo"),
                (Resp(529, {"error": {"message": "Overloaded"}}), "aviso", "otro lado")):
            self.red(("post", CLAUDE, resp))
            r = salud.claude()
            self.assertEqual(r["estado"], estado, r)
            if titulo:
                self.assertIn(titulo, r["titulo"])
                self.assertTrue(r["pasos"])

    def test_creditos_de_voz(self):
        for usados, estado in ((0, "ok"), (96000, "aviso"), (99900, "mal")):
            self.red(("get", VOZ, Resp(200, {"character_count": usados, "character_limit": 100000, "next_character_count_reset_unix": 1800000000})))
            self.assertEqual(salud.elevenlabs()["estado"], estado)
        self.red(("get", VOZ, Resp(401, {"detail": {"status": "missing_permissions", "message": "missing the permission user_read"}})))
        self.assertEqual(salud.elevenlabs()["estado"], "aviso", "sin permiso de lectura las voces sí pueden servir")
        self.red(("get", VOZ, Resp(401, {"detail": {"status": "invalid_api_key"}})))
        self.assertEqual(salud.elevenlabs()["estado"], "mal")

    def test_meta(self):
        from story import facebook
        tok = "EAA" + "x" * 100
        with mock.patch.dict(os.environ, {"FACEBOOK_PAGE_ID": "9", "Mi token raro": tok, "INSTAGRAM_ID": "77"}), \
                mock.patch.object(facebook, "_token", return_value=tok):
            bien = {"data": {"is_valid": True, "scopes": list(salud.PERMISOS_META), "expires_at": 0}}
            paginas = [("get", "/77", Resp(200, {"username": "story"})), ("get", "/9", Resp(200, {"name": "STORY"}))]
            self.red(("get", "debug_token", Resp(200, bien)), *paginas)
            self.assertEqual(salud.meta()["estado"], "ok")
            self.red(("get", "debug_token", Resp(200, {"data": dict(bien["data"], expires_at=int(time.time()) + 3 * 86400)})), *paginas)
            self.assertEqual(salud.meta()["estado"], "aviso")
            self.red(("get", "debug_token", Resp(200, {"data": {"is_valid": False}})))
            r = salud.meta()
            self.assertEqual(r["estado"], "mal")
            self.assertTrue(any("Mi token raro" in p for p in r["pasos"]), "dice en qué variable está, sin mostrar el valor")
            self.assertNotIn(tok, str(r))
            self.red(("get", "debug_token", Resp(200, {"data": dict(bien["data"], scopes=["instagram_basic"])})))
            self.assertIn("pages_manage_posts", str(salud.meta()["pasos"]))

    def test_sin_red_ni_una_revision_rota_tumba_el_resto(self):
        with mock.patch.object(salud, "RAPIDAS", (salud.claude, mock.Mock(__name__="rota", side_effect=KeyError("x")), salud.motores)):
            self.red(("post", CLAUDE, requests.ConnectionError("sin red")))
            r = salud.revisar()
        self.assertEqual([x["estado"] for x in r], ["aviso", "aviso", "ok"])

    def test_lo_no_conectado_no_es_un_error(self):
        self.assertEqual([salud.meta()["estado"], salud.tiktok()["estado"]], ["apagado", "apagado"])

    def test_antes_de_producir(self):
        self.red(("post", CLAUDE, Resp(200, {})), ("get", VOZ, Resp(200, {"character_count": 10, "character_limit": 10})))
        self.assertEqual(salud.listo_para_producir()["id"], "voz")
        self.red(("post", CLAUDE, Resp(503, {})), ("get", VOZ, requests.Timeout()))
        self.assertIsNone(salud.listo_para_producir(), "una duda no detiene al piloto")


class Memoria(Base):
    def r(self, ident, estado):
        return salud._r(ident, ident, estado, "x")

    def test_solo_avisa_cuando_cambia(self):
        self.assertEqual([len(x) for x in salud.cambios([self.r("claude", "mal")])], [1, 0])
        self.assertEqual([len(x) for x in salud.cambios([self.r("claude", "mal")])], [0, 0])
        self.assertEqual([len(x) for x in salud.cambios([self.r("claude", "aviso")])], [0, 0], "no saber no es estar arreglado")
        self.assertEqual([len(x) for x in salud.cambios([self.r("claude", "ok")])], [0, 1])

    def test_ya_vi_los_errores(self):
        with mock.patch.object(monitor, "ARCHIVO", os.path.join(self.tmp, "errores.json")):
            monitor.registrar("bot", "ElevenLabs dijo 401: quota_exceeded")
            r = salud.errores()
            self.assertEqual(r["estado"], "aviso")
            self.assertIn("créditos", str(r["pasos"]))
            salud.reparar("errores")
            self.assertEqual(salud.errores()["estado"], "ok")
            self.assertEqual(len(monitor._leer()), 1, "el historial se conserva")


class Reparar(Base):
    def test_arregla_solo_sin_borrar_lo_bueno(self):
        modelos = os.path.join(self.tmp, "modelos")
        os.makedirs(modelos)
        bueno = b"glTF" + (2).to_bytes(4, "little") + (12).to_bytes(4, "little")
        for n, c in (("a.glb", bueno), ("b.glb", b"glTF" + (2).to_bytes(4, "little") + (999).to_bytes(4, "little")), ("c.glb", b"<html>")):
            with open(os.path.join(modelos, n), "wb") as f:
                f.write(c)
        with mock.patch.object(catalogo, "MODELOS", modelos), mock.patch.object(catalogo, "indice", return_value={"a": 1}):
            ajustes.fijar_piloto(en_curso={"tema": "x"})
            self.assertEqual(len(salud.autorreparar(produciendo=True)), 1)
            self.assertTrue(ajustes.piloto()["en_curso"], "con un video en curso no se toca")
            self.assertEqual(len(salud.autorreparar()), 1)
            self.assertIsNone(ajustes.piloto()["en_curso"])
            ajustes.fijar_piloto(en_curso={"tema": "x", "desde": int(time.time())})
            self.assertEqual(salud.autorreparar(), [], "acaba de empezar: sigue trabajando")
        self.assertEqual(os.listdir(modelos), ["a.glb"])

    def test_cada_boton_sabe_reparar_algo(self):
        with mock.patch.object(salud.subprocess, "run", return_value=types.SimpleNamespace(returncode=0)), \
                mock.patch.object(catalogo, "preparar_en_segundo_plano"):
            for k in salud.BOTON:
                self.assertNotIn("No conozco", salud.reparar(k))

    def test_recetas(self):
        for texto, titulo in (("Error 400: Your credit balance is too low", "saldo"), ("ElevenLabs dijo 401: quota_exceeded", "créditos"),
                              ("Google dijo Token has been expired or revoked.", "YouTube"), ("Meta dijo: Error validating access token", "Facebook"),
                              ("[Errno 28] No space left on device", "espacio")):
            self.assertIn(titulo, salud.receta(texto)[0])
            self.assertIn("1. ", bot.explica(RuntimeError(texto)))
        self.assertIsNone(salud.receta("ffmpeg falló"))

    def test_la_tarjeta_cabe_en_telegram(self):
        r = [salud._r(k, k, "mal", "x" * 60, k, "disco") for k in salud.PASOS]
        texto, teclado = bot.tarjeta_salud(r, ["algo"])
        self.assertLess(len(texto), 4096)
        self.assertIn("vuelve a revisar", texto)


class Gasto(Base):
    def test_cuenta_claude_y_voz(self):
        uso = types.SimpleNamespace(input_tokens=1_000_00, output_tokens=1_000_000, cache_creation_input_tokens=0, cache_read_input_tokens=0,
                                    server_tool_use=types.SimpleNamespace(web_search_requests=2))
        self.assertAlmostEqual(gasto.costo("claude-haiku-5-5", uso), 0.01 + 0.5 + 0.02)
        self.assertIsNone(gasto.costo("otro-modelo", uso))
        gasto.claude("claude-haiku-5-5", types.SimpleNamespace(usage=uso))
        gasto.voz("hola")
        m = gasto.mes()
        self.assertEqual((m["llamadas"], m["busquedas"], m["letras"]), (1, 2, 4))

    def test_anotar_nunca_detiene_un_video(self):
        r = object()
        self.assertIs(gasto.claude("claude-haiku-5-5", r), r)
        with mock.patch.object(gasto, "_ruta", side_effect=OSError("disco")):
            gasto.voz("hola")


class Ciclo(Base):
    def test_la_revision_automatica_avisa_una_vez(self):
        from pruebas._entorno import BotTG, correr
        app, vueltas = types.SimpleNamespace(bot=BotTG()), []

        async def dormir(s):
            vueltas.append(s)
            if len(vueltas) > 3:
                raise KeyboardInterrupt
        malo = [salud._r("claude", "Claude", "mal", "sin saldo", "claude_saldo")]
        with mock.patch.object(bot.asyncio, "sleep", dormir), mock.patch.object(salud, "revisar", return_value=malo), \
                mock.patch.object(salud, "autorreparar", return_value=[]):
            with self.assertRaises(KeyboardInterrupt):
                correr(bot.salud_ciclo(app))
        self.assertEqual(len(app.bot.enviados), 1)
        self.assertIn("Billing", str(app.bot.enviados))
