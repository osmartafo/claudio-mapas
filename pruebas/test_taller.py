"""taller.py: la fila de escenas entre Railway y la Mac. Servidor real en 127.0.0.1; el papel de la Mac lo hace la prueba."""
from pruebas import _entorno
from pruebas._entorno import Base
import http.client, importlib.util, json, os, shutil, subprocess, tempfile, threading, time, unittest, urllib.error
from http.server import ThreadingHTTPServer
from unittest import mock

from story import amor, monitor, taller

CLAVE = "clave-de-prueba-que-no-sirve-en-ningun-lado"
ESCENA = {"ambiente": "ausencia", "camara": [{"t": 0, "pos": [0, 1, 2], "mira": [0, 1, 0]}], "objetos": [{"id": "cama", "archivo": "modelos/" + "a" * 32 + ".glb"}]}


class ConServidor(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {"STORY_TALLER_CLAVE": CLAVE})
        p.start(); self.addCleanup(p.stop)
        taller._trabajos.clear(); taller._textos.clear(); taller._visto["t"] = 0
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), monitor._Web)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close); self.addCleanup(self.srv.shutdown)
        self.dir = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.dir, True)

    def pedir(self, metodo, ruta, cuerpo=None, clave=CLAVE):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=30)
        c.request(metodo, ruta, cuerpo, {"X-Taller": clave} if clave else {})
        r = c.getresponse(); d = r.read(); c.close()
        return r.status, json.loads(d) if d else {}

    def video(self, cuadros):
        v = os.path.join(self.dir, f"v{cuadros}.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc=s=720x1280:r=15:d={cuadros / 15}", "-pix_fmt", "yuv420p", v], check=True)
        return open(v, "rb").read()

    def en_fila(self, n=1, seg=0.4):
        taller._visto["t"] = time.time()
        tomas, res = [(ESCENA, seg, os.path.join(self.dir, f"e{i}")) for i in range(n)], {}
        h = threading.Thread(target=lambda: res.update(ok=taller.dibujar(tomas, 15)), daemon=True)
        h.start()
        return tomas, res, h


class Seguridad(ConServidor):
    def test_sin_clave_o_con_otra_no_existe(self):
        for c in (None, "", "otra", CLAVE + "x"):
            for m, r in (("GET", "/taller/trabajo"), ("PUT", "/taller/resultado/x"), ("POST", "/taller/avance/x"), ("GET", "/taller/modelo/" + "a" * 32 + ".glb")):
                self.assertEqual(self.pedir(m, r, b"{}" if m != "GET" else None, c)[0], 404)

    def test_la_clave_no_vale_en_la_direccion(self):
        self.assertEqual(self.pedir("GET", "/taller/trabajo?clave=" + CLAVE, clave=None)[0], 404)

    def test_sin_variable_o_con_una_corta_queda_apagado(self):
        for v in ("", "corta"):
            with mock.patch.dict(os.environ, {"STORY_TALLER_CLAVE": v}):
                self.assertFalse(taller.permitido(v))
                self.assertFalse(taller.conectada())

    def test_solo_entrega_modelos_de_escenas_pendientes(self):
        for n in ("../../.env", "b" * 32 + ".glb", "%2e%2e/x.glb"):
            self.assertEqual(self.pedir("GET", "/taller/modelo/" + n)[0], 404)

    def test_no_acepta_videos_que_nadie_pidio_ni_gigantes(self):
        self.assertEqual(self.pedir("PUT", "/taller/resultado/" + "0" * 24, b"x")[0], 409)
        _, _, h = self.en_fila()
        t = self.pedir("GET", "/taller/trabajo")[1]
        with mock.patch.object(taller, "MAX_SUBIDA", 10):
            self.assertEqual(self.pedir("PUT", "/taller/resultado/" + t["id"], b"x" * 11)[0], 409)
        for _ in range(2):
            self.pedir("POST", "/taller/falla/" + t["id"], b"{}"); self.pedir("GET", "/taller/trabajo") if _ == 0 else None
        h.join(8)


class Recorrido(ConServidor):
    def test_la_mac_dibuja_todo(self):
        tomas, res, h = self.en_fila(2)
        for _ in tomas:
            t = self.pedir("GET", "/taller/trabajo")[1]
            self.assertEqual((t["cuadros"], t["escena"]["_dur"]), (6, 0.4))
            self.assertTrue(self.pedir("POST", "/taller/avance/" + t["id"], b'{"hechos": 3}')[1]["sigue"])
            self.assertEqual(self.pedir("PUT", "/taller/resultado/" + t["id"], self.video(6))[0], 200)
        h.join(10)
        self.assertTrue(res["ok"])
        for _, _, c in tomas:
            self.assertEqual(sorted(os.listdir(c)), [f"c{i:05d}.jpg" for i in range(6)])
        self.assertFalse(taller._trabajos)

    def test_un_video_incompleto_se_repite_y_a_la_segunda_pasa_a_railway(self):
        tomas, res, h = self.en_fila(2)
        buena = self.pedir("GET", "/taller/trabajo")[1]
        self.assertEqual(self.pedir("PUT", "/taller/resultado/" + buena["id"], self.video(6))[0], 200)
        for _ in range(2):
            t = self.pedir("GET", "/taller/trabajo")[1]
            self.assertEqual(self.pedir("PUT", "/taller/resultado/" + t["id"], self.video(4))[0], 409)
        h.join(10)
        self.assertFalse(res["ok"])
        self.assertFalse(any(os.path.exists(c) for _, _, c in tomas))  # nunca se mezclan los dos estilos

    def test_si_la_mac_se_duerme_no_se_queda_esperando(self):
        with mock.patch.object(taller, "CALLADA", 0.5), mock.patch.object(taller, "VIVA", 1):
            _, res, h = self.en_fila()
            self.assertTrue(self.pedir("GET", "/taller/trabajo")[1]["id"])
            h.join(15)
        self.assertFalse(res["ok"])
        self.assertFalse(h.is_alive())

    def test_si_la_mac_va_muy_lenta_no_se_pierde_una_hora(self):
        with mock.patch.object(taller, "PRONOSTICO", 0.5), mock.patch.dict(os.environ, {"STORY_TALLER_LIMITE": "20"}):
            ini = time.time()
            _, res, h = self.en_fila()
            self.pedir("GET", "/taller/trabajo")
            h.join(12)
        self.assertFalse(res["ok"])
        self.assertLess(time.time() - ini, 10)

    def test_un_trabajo_cancelado_se_suelta(self):
        self.assertFalse(self.pedir("POST", "/taller/avance/" + "0" * 24, b'{"hechos": 1}')[1]["sigue"])

    def test_apagada_no_hace_esperar(self):
        ini = time.time()
        self.assertFalse(taller.dibujar([(ESCENA, 1, self.dir + "/x")], 15))
        self.assertLess(time.time() - ini, 1)


class Guiones(ConServidor):
    def test_el_guion_lo_escribe_la_mac_sin_gastar_api(self):
        from story import guionista
        taller._visto["t"], res = time.time(), {}
        h = threading.Thread(target=lambda: res.update(d=guionista._llamar(None, "sistema", "pedido", 100)), daemon=True)  # sin cliente: la API ni se toca
        h.start()
        t = self.pedir("GET", "/taller/trabajo")[1]
        self.assertEqual((t["que"], t["sistema"]), ("texto", "sistema"))
        self.assertTrue(self.pedir("POST", "/taller/texto/" + t["id"], json.dumps({"texto": 'Va: {"titulo": "ñ"}'}).encode())[1]["ok"])
        h.join(5)
        self.assertEqual(res["d"], {"titulo": "ñ"})
        self.assertFalse(self.pedir("POST", "/taller/texto/" + t["id"], b'{"texto": "tarde"}')[1]["ok"])

    def test_si_la_mac_no_puede_o_no_contesta_sigue_la_api(self):
        taller._visto["t"], res = time.time(), {}
        h = threading.Thread(target=lambda: res.update(t=taller.escribir("s", "p")), daemon=True)
        h.start()
        t = self.pedir("GET", "/taller/trabajo")[1]
        self.pedir("POST", "/taller/texto/" + t["id"], b'{"texto": ""}')
        h.join(5)
        self.assertIsNone(res["t"])
        with mock.patch.object(taller, "RECOGE", 0.3):
            self.assertIsNone(taller.escribir("s", "p"))
        self.assertFalse(taller._textos)

    def test_sin_mac_no_espera(self):
        ini = time.time()
        self.assertIsNone(taller.escribir("s", "p"))
        self.assertLess(time.time() - ini, 1)


class Escenas(Base):
    def test_todos_los_lugares_de_amor_se_pueden_en_blender(self):
        for l, acc in amor.ACCIONES.items():
            for n, v in acc.items():
                for m in v["momentos"]:
                    e = amor.escenario(l, m, bool(v.get("lampara")))
                    a, x = amor.actuar(l, m, n, "hola", "Ana")
                    objs = [dict(o, archivo="x") if o.get("fijo") else o for o in e["objetos"] + x]
                    self.assertTrue(taller.soportado(dict(e, objetos=objs, camara=ESCENA["camara"])), (l, n))
                    ids = {o["id"] for o in objs}
                    self.assertFalse([q for q in e["actos"] + a if q.get("id") and q["id"] not in ids], (l, m, n))

    def test_blender_conoce_todos_los_verbos_de_la_pagina(self):
        import re
        js, py = open("assets/tres/vida.js").read(), open("mac/escena_blender.py").read()
        usados = {a["verbo"] for acc in amor.ACCIONES.values() for v in acc.values() for a in v["actos"]} | {"se_acaba", "polvo", "respira", "cortina"}
        for v in usados:
            self.assertRegex(js, rf"\n    {v}\(a")
            self.assertIn(f"def a_{v}(", py)

    def test_la_gente_no_va_a_blender(self):
        self.assertFalse(taller.soportado({"mundo": "parque", "objetos": [], "camara": ESCENA["camara"]}))

    def test_personajes_y_letreros_se_quedan_en_railway(self):
        self.assertFalse(taller.soportado(dict(ESCENA, objetos=[{"id": "a", "forma": "personaje"}])))
        self.assertFalse(taller.soportado(dict(ESCENA, etiquetas=[{"texto": "x"}])))
        self.assertFalse(taller.soportado(dict(ESCENA, ambiente="terror")))


class LadoMac(Base):
    def test_claude_corre_sin_herramientas_ni_llaves(self):
        ok = subprocess.CompletedProcess([], 0, '{"result": "hola"}', "")
        with mock.patch.object(self.m, "claude", return_value="/x/claude"), mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x", "STORY_TALLER_CLAVE": CLAVE}), \
                mock.patch.object(self.m.subprocess, "run", return_value=ok) as run:
            self.assertEqual(self.m.redactar("s", "secreto del pedido"), "hola")
        orden, k = run.call_args.args[0], run.call_args.kwargs
        self.assertEqual(orden[orden.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", orden)
        self.assertNotIn("secreto del pedido", orden)
        self.assertFalse([v for v in k["env"] if v.startswith(("ANTHROPIC", "STORY"))])

    def setUp(self):
        super().setUp()
        s = importlib.util.spec_from_file_location("taller_mac", "mac/taller_mac.py")
        self.m = importlib.util.module_from_spec(s); s.loader.exec_module(self.m)

    def test_el_acabado_no_pinta_la_imagen(self):
        with tempfile.TemporaryDirectory() as d:
            for i, c in enumerate(("0x303030", "0x808080", "0xE0E0E0")):
                r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color={c}:s=180x320:d=0.2:r=15", "-vf", self.m.ACABADO + ",scale=1:1:flags=area,format=rgb24",
                                    "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
                self.assertLess(max(r[:3]) - min(r[:3]), 8, (c, list(r[:3])))

    def test_sin_blender_solo_recibe_textos(self):
        with mock.patch.dict(taller._trabajos, {"a" * 24: {"id": "a" * 24, "estado": "espera"}}, clear=True), mock.patch.dict(taller._visto), \
                mock.patch.object(taller, "clave", return_value="x" * 24):
            self.assertIsNone(taller.tomar("Mac", espera=0, dibuja=False))
            self.assertTrue(taller.conectada())
            self.assertFalse(taller.dibuja())

    def test_una_clave_mala_no_se_guarda(self):
        with mock.patch.object(self.m, "de_la_carpeta", return_value="https://x.test"), mock.patch.object(self.m.getpass, "getpass", return_value="k" * 30), \
                mock.patch.object(self.m.Taller, "json", side_effect=urllib.error.HTTPError("", 404, "", {}, None)), mock.patch.object(self.m.subprocess, "run") as run:
            self.assertRaises(SystemExit, self.m.conectar)
        run.assert_not_called()

    def test_solo_https(self):
        self.assertEqual(self.m.revisar_direccion("algo.up.railway.app"), "https://algo.up.railway.app")
        for u in ("http://algo.com", "https://a@b.com", "ftp://x"):
            self.assertRaises(ValueError, self.m.revisar_direccion, u)

    def test_no_acepta_nombres_ni_numeros_raros(self):
        t = self.m.Taller("http://127.0.0.1:1", "x")
        self.assertRaises(ValueError, t.modelo, "../../x.glb")
        for malo in ({"id": "../x"}, {"cuadros": 10 ** 9}, {"ancho": 99999}):
            self.assertRaises(ValueError, t.hacer, dict({"id": "a" * 24, "cuadros": 5, "fps": 15, "ancho": 720, "alto": 1280, "escena": {}}, **malo))


class Estudio(ConServidor):
    """Escenas completas hechas en el Blender de la Mac. El cliente es el de verdad; Blender lo imita un programa corto."""
    PEDIDO = {"archivos": {"escena.py": "print(1)"}, "principal": "escena.py", "cuadros": [7], "ancho": 108, "alto": 192}

    def setUp(self):
        super().setUp()
        taller._encargos.clear(); self.addCleanup(taller._encargos.clear)
        p = mock.patch.object(taller, "carpeta_estudio", return_value=os.path.join(self.dir, "estudio")); p.start(); self.addCleanup(p.stop)
        s = importlib.util.spec_from_file_location("taller_mac", "mac/taller_mac.py")
        self.m = importlib.util.module_from_spec(s); s.loader.exec_module(self.m)
        self.mac = self.m.Taller(f"http://127.0.0.1:{self.srv.server_address[1]}", CLAVE)

    def encarga(self, **k):
        r, d = self.pedir("POST", "/taller/encargo", json.dumps(dict(self.PEDIDO, **k)))
        self.assertEqual(r, 200, d)
        return d["id"]

    def test_solo_con_clave_y_con_datos_sanos(self):
        self.assertEqual(self.pedir("POST", "/taller/encargo", json.dumps(self.PEDIDO), clave="otra")[0], 404)
        for malo in ({"archivos": {"../x.py": ""}}, {"principal": "no.py"}, {"cuadros": []}, {"ancho": 9999}, {"archivos": {"escena.py": "x" * (taller.MAX_ENCARGO + 1)}}):
            self.assertEqual(self.pedir("POST", "/taller/encargo", json.dumps(dict(self.PEDIDO, **malo)))[0], 400, list(malo))

    def test_un_taller_viejo_no_lo_recibe(self):
        self.encarga()
        self.assertIsNone(taller.tomar("Mac", espera=0))
        self.assertEqual(taller.tomar("Mac", espera=0, estudio=True)["que"], "estudio")

    def test_si_la_mac_se_duerme_vuelve_a_la_fila_una_vez(self):
        i = self.encarga()
        for _ in range(2):
            self.assertEqual(taller.tomar("Mac", espera=0, estudio=True)["id"], i)
            taller._encargos[i]["t"] -= taller.OLVIDO + 1
        self.assertIsNone(taller.tomar("Mac", espera=0, estudio=True))
        self.assertEqual(taller.como_va(i)["estado"], "falló")

    def test_la_falla_trae_el_error_y_un_archivo_raro_no_entra(self):
        i = self.encarga(); taller.tomar("Mac", espera=0, estudio=True)
        self.assertTrue(self.pedir("POST", "/taller/falla/" + i, json.dumps({"por": "NameError: linea 3"}))[1]["ok"])
        self.assertIn("NameError", self.pedir("GET", "/taller/estudio/" + i)[1]["error"])
        i = self.encarga(); taller.tomar("Mac", espera=0, estudio=True)
        self.assertEqual(self.pedir("PUT", "/taller/estudio/" + i, b"no soy imagen")[0], 409)
        self.assertIsNone(taller.resultado_encargo(i))

    @unittest.skipUnless(shutil.which("sandbox-exec"), "solo en Mac")
    def test_ida_y_vuelta_encerrado(self):
        falso = os.path.join(self.dir, "blender")
        with open(falso, "w") as f:  # intenta salir de su carpeta, a internet y a los documentos; luego dibuja
            f.write("""#!/usr/bin/python3
import json, os, socket, struct, sys, zlib
d = json.load(open(sys.argv[-1]))
for prueba in (lambda: open(os.path.expanduser("~/no_debe_existir_taller"), "w"), lambda: os.listdir(os.path.expanduser("~/.ssh")), lambda: socket.create_connection(("127.0.0.1", %d), 2)):
    try:
        prueba(); print("SE SALIO"); sys.exit(3)
    except OSError:
        pass
c = lambda t, b: struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b))
for i, q in enumerate(d["cuadros"]):
    w, h = d["ancho"], d["alto"]
    open(os.path.join(d["salida"], "%%05d.png" %% q), "wb").write(b"\\x89PNG\\r\\n\\x1a\\n" + c(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + c(b"IDAT", zlib.compress((b"\\0" + b"\\x80" * 3 * w) * h)) + c(b"IEND", b""))
    print("CUADRO", i + 1, flush=True)
""" % self.srv.server_address[1])
        os.chmod(falso, 0o755)
        with mock.patch.object(self.m, "blender", return_value=falso):
            for cuadros, cabeza in (([7], b"\x89PNG"), ([1, 2, 3], None)):
                i = self.encarga(cuadros=cuadros)
                self.assertEqual(self.mac.estudio(self.mac.json("GET", "trabajo")), "lista")
                e = self.pedir("GET", "/taller/estudio/" + i)[1]
                self.assertEqual((e["estado"], e["hechos"], e["estudio"]), ("listo", len(cuadros), True))
                with self.mac.pedir("GET", "hecho/" + i) as r:
                    b = r.read()
                self.assertTrue(b.startswith(cabeza) if cabeza else b[4:8] == b"ftyp")
        self.assertFalse(os.path.exists(os.path.expanduser("~/no_debe_existir_taller")))


if __name__ == "__main__":
    unittest.main()
