"""Recorre TODOS los comandos y TODOS los botones del bot, como un dedo que toca todo lo que ve. Sin red ni créditos."""
from pruebas import _entorno
from pruebas._entorno import actualizacion, contexto, correr
from pruebas.test_bot import BaseBot
import asyncio, json, os, re
from unittest import mock

from story import bot, ajustes, charla, guionista

COMANDOS = {"start": bot.inicio, "ayuda": bot.ayuda, "ideas": bot.cmd_ideas, "video": bot.cmd_video, "horizontal": bot.cmd_horizontal,
            "formato": bot.cmd_formato, "estado": bot.ver_estado, "youtube": bot.cmd_youtube, "estilo": bot.cmd_estilo, "tiktok": bot.cmd_tiktok,
            "esqueleto": bot.cmd_esqueleto, "auditar": bot.cmd_auditar, "piloto": bot.cmd_piloto, "salud": bot.cmd_salud}
CON_TEMA = {"video", "horizontal", "esqueleto", "auditar"}


def _tarjetas(enviados):
    for x in enviados:
        k = x[-1]
        marca = k.get("reply_markup") if isinstance(k, dict) else None
        for fila in getattr(marca, "inline_keyboard", None) or []:
            for b in fila:
                if getattr(b, "callback_data", None):
                    yield b.text, b.callback_data


class Recorrido(BaseBot):
    def setUp(self):
        super().setUp()
        with open(os.path.join(self.tmp, "spec.json"), "w") as f:
            json.dump({"modo": "terror", "auditoria": {"calificacion": 8, "problemas": ["p"], "funciona": ["f"]}, "lineas": [], "guion": "g"}, f)
        self.producidos, self.publicados = [], []

        def hacer(tema, *a, **k):
            self.producidos.append(tema)
            return self.video, "Título\n\nDescripción"

        async def publicar(destinos, *a, **k):
            self.publicados.append(tuple(destinos))
            return ["ok"], []
        esq = {"titulo": "t", "gancho": "g", "escaleta": ["a", "b"], "calificacion": 7, "problemas": [], "funciona": [], "guion": "uno dos"}
        rev = [{"id": "disco", "nombre": "Disco", "estado": "mal", "detalle": "lleno", "titulo": "Lleno", "pasos": ["Toca"], "reparar": r}
               for r in bot.salud.BOTON]
        for p in (mock.patch.object(bot.salud, "revisar", return_value=rev), mock.patch.object(bot.salud, "autorreparar", return_value=["algo"]),
                  mock.patch.object(bot.salud, "reparar", return_value="Listo"), mock.patch.object(bot, "hacer_video", side_effect=hacer), mock.patch.object(bot, "publicar_en", side_effect=publicar),
                  mock.patch.object(bot.youtube, "subir", return_value="https://youtu.be/x"),
                  mock.patch.object(bot.youtube, "tiene_cliente", return_value=True),
                  mock.patch.object(bot.youtube, "enlace_conexion", return_value="https://accounts.google.com/x"),
                  mock.patch.object(charla, "responder", return_value=("Aquí van", None, ["Idea uno", "Idea dos"])),
                  mock.patch.object(guionista, "esqueleto", return_value=esq),
                  mock.patch.object(guionista, "auditar_texto", return_value=esq)):
            p.start()
            self.addCleanup(p.stop)

    def _tocar(self, funcion, u, ctx):
        async def uno():
            await funcion(u, ctx)
            for _ in range(200):
                otras = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
                if not otras:
                    break
                await asyncio.wait(otras, timeout=0.05)
        with self.assertNoLogs(level="ERROR"):
            correr(uno())
        salidas = list(u.effective_message.enviados) + list(ctx.bot.enviados)
        contestado = salidas or (u.callback_query and u.callback_query.respuestas)
        return salidas, contestado

    def test_cada_comando_contesta(self):
        fuente = open(bot.__file__, encoding="utf-8").read()
        self.assertEqual(set(re.findall(r'CommandHandler\("(\w+)"', fuente)), set(COMANDOS), "hay un comando sin probar")
        for nombre, f in COMANDOS.items():
            for args in ([], ["los", "faros"]) if nombre in CON_TEMA else ([],):
                with self.subTest(comando=nombre, args=args):
                    u = actualizacion(111, f"/{nombre} " + " ".join(args))
                    self.assertTrue(self._tocar(f, u, contexto(args))[1], "no contestó nada")

    def test_cada_boton_contesta(self):
        bot.hechos[7] = (self.video, "Título\n\nDescripción", "Alaska", False)
        por_tocar, vistos, familias = [], set(), set()

        def anotar(enviados):
            for texto, dato in _tarjetas(enviados):
                # las ideas y los videos cambian de número: se toca uno de cada familia por pantalla
                clave = re.sub(r"^(idea|otra|aud|fb|ig|meta|tt|yt|txt|look|apr):\d+", r"\1:n", re.sub(r"^rlook:\d+", "rlook:n", dato))
                if clave not in vistos:
                    vistos.add(clave)
                    por_tocar.append((texto, dato))
        for nombre, f in COMANDOS.items():
            u = actualizacion(111, f"/{nombre} los faros")
            ctx = contexto(["los", "faros"] if nombre in CON_TEMA else [])
            anotar(self._tocar(f, u, ctx)[0])
        for fila in bot.TECLADO.keyboard:  # el teclado fijo llega como texto
            for b in fila:
                u = actualizacion(111, getattr(b, "text", b))
                salidas, ok = self._tocar(bot.texto_libre, u, contexto())
                self.assertTrue(ok, f"la tecla {getattr(b, 'text', b)} no contestó")
                anotar(salidas)
        for dato in ("apr:7", "tt:7", "meta:7", "aud:7", "yt:7", "fb:7", "ig:7", "txt:7", "look:7", "otra:7"):  # según las redes conectadas
            anotar([("x", {"reply_markup": bot.Botones([[bot.Boton("x", callback_data=dato)]])})])
        while por_tocar:
            texto, dato = por_tocar.pop(0)
            familias.add(dato.partition(":")[0])
            with self.subTest(boton=texto, dato=dato):
                u, ctx = actualizacion(111, datos=dato), contexto()
                salidas, ok = self._tocar(bot.botones, u, ctx)
                self.assertTrue(ok, "el botón no hizo nada")
                anotar(salidas)
            self.assertLess(len(vistos), 400, "botones sin fin")
        atendidas = set(re.findall(r'accion == "(\w+)"', open(bot.__file__, encoding="utf-8").read())) | {"fb", "ig", "meta", "tt", "apr", "idea", "otra"}
        self.assertEqual(atendidas - familias, set(), "familias de botones que nunca se tocaron")
        self.assertIn("tipo:amor", vistos)
        self.assertTrue(self.producidos and self.publicados)
        print(f"{len(vistos)} botones distintos")
