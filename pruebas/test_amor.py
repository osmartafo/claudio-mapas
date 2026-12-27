"""Cortos de amor (story/amor.py): sin gastar créditos."""
from pruebas import _entorno
from pruebas._entorno import Base
import copy, json, os
from unittest import mock

from story import amor, catalogo, cerebros, ficcion, generos, mundos, taller

MUESTRAS = json.load(open(os.path.join(os.path.dirname(__file__), "amor_muestras.json"), encoding="utf-8"))

CON_SET = list(amor.LUGARES)


def borrador(pareja="mujer_y_hombre"):
    return copy.deepcopy(MUESTRAS[pareja])


class Lugares(Base):
    def test_todo_lo_que_usan_los_lugares_existe(self):
        mods = amor.modelos()
        for nombre in CON_SET:
            for momento in ("antes", "ahora"):
                s = amor.escenario(nombre, momento)
                ids = [o["id"] for o in s["objetos"]]
                self.assertEqual(len(ids), len(set(ids)), f"{nombre} {momento}: ids repetidos")
                for o in s["objetos"]:
                    self.assertNotIn("solo", o)
                    if "fijo" in o:
                        self.assertIn(o["fijo"], mods)
                    if o.get("sobre"):
                        self.assertIn(o["sobre"], ids[:ids.index(o["id"])], "lo que sostiene va antes")
                self.assertFalse([o for o in s["objetos"] if o.get("forma") == "personaje"], "en amor no hay muñecos")

    def test_antes_y_ahora_son_distintos_en_todos(self):
        for nombre in CON_SET:
            a, b = amor.escenario(nombre, "antes"), amor.escenario(nombre, "ahora")
            self.assertNotEqual(a["ambiente"], b["ambiente"])

    def test_cada_modelo_trae_autor_y_licencia(self):
        for k, m in amor.modelos().items():
            for campo in ("uid", "ruta", "nombre", "licencia", "url"):
                self.assertTrue(m.get(campo), f"{k} sin {campo}")


class Guion(Base):
    def test_las_muestras_pasan_la_revision(self):
        for p, m in MUESTRAS.items():
            self.assertEqual(amor.revisar(amor.normalizar(m), m["reflexion"], m["objeto"], p, m["forma"]), [], p)

    def test_la_revision_caza_lo_que_no_gusta(self):
        m = borrador()
        m["lineas"][3]["texto"] = "Mi alma se rompió en pedazos cuando supe que nuestro destino era estar separados toda la vida y que ya no habría nada más que pudiéramos hacer."
        malo = " ".join(amor.revisar(amor.normalizar(m), "Suelta.", "guitarra", "dos_mujeres", "dos_lados"))
        for pista in ("26 palabras", "alma", "ella", "cierre escrito", "guitarra", "ex"):
            self.assertIn(pista, malo)

    def test_no_deja_pasar_un_telegrama(self):
        """Lo que hizo horroroso al guion anterior: frases sueltas de tres palabras, sin causa y sin que nadie hable."""
        frases = ["Él se fue.", "Ya es agosto. Queda una taza.", "No la lavo.", "La luz sigue igual. El vaso también.", "Nadie llama. Nadie viene."] * 5
        l = amor.normalizar({"lineas": [{"texto": f, "lugar": "depa", "accion": "lugar"} for f in frases]})
        malo = " ".join(amor.revisar(l, "Una taza que nadie usa.", "taza", "mujer_y_hombre", "una_voz"))
        for pista in ("telégrafo", "encadenan", "Nadie habla"):
            self.assertIn(pista, malo)

    def test_contenido_borrador_auditores_y_lector(self):
        """Cuatro llamadas: qué contar, escribirlo, auditarlo y corregirlo con lo que pidieron."""
        contenido = {"historias": [dict(confesion=c, hace_mal="b", le_cuesta="c", notas={k: n for k in cerebros.NOTAS}) for c, n in (("floja", 2), ("fuerte", 4))]}
        juicio = {"pruebas": {}, "notas": {k: 3 for k in cerebros.NOTAS}, "ordenes": ["Que mienta otra vez"]}
        llamar = mock.Mock(side_effect=[contenido, borrador(), juicio, borrador()])
        with mock.patch.object(amor, "elegir", return_value=("mujer_y_hombre", "una_voz")):
            spec = amor.escribir("todavía compro dos cafés", None, llamar)
        pedidos = [c.args[2] for c in llamar.call_args_list]
        self.assertIn("Confesión: fuerte", pedidos[1])
        self.assertNotIn("fuerte", pedidos[2], "los auditores leen sin saber qué se quería contar")
        self.assertIn("Que mienta otra vez", pedidos[3])
        self.assertIn("Falta en el texto", pedidos[3])
        self.assertEqual((llamar.call_count, spec["contenido"]["confesion"], spec["cerebros"]["aprobado"]), (4, "fuerte", False))

    def test_si_los_cerebros_no_contestan_el_corto_sale_igual(self):
        llamar = mock.Mock(return_value=borrador())
        with mock.patch.object(amor, "elegir", return_value=("mujer_y_hombre", "una_voz")):
            spec = amor.escribir("todavía compro dos cafés", None, llamar)
        self.assertEqual(llamar.call_count, 5, "dos intentos de contenido, borrador, auditores y lector")
        self.assertEqual(spec["revision"], [])
        self.assertEqual(spec["cierre"]["tipo"], "reflexion")

    def test_corrige_una_vez_y_no_mas(self):
        mala = borrador()
        mala["reflexion"] = "Sanar."
        llamar = mock.Mock(side_effect=[ValueError("x"), mala, ValueError("x"), borrador()])
        with mock.patch.object(amor, "elegir", return_value=("mujer_y_hombre", "una_voz")):
            spec = amor.escribir("idea", None, llamar)
        self.assertEqual(llamar.call_count, 4)
        self.assertEqual(spec["revision"], [])

    def test_la_version_corregida_no_se_tira_por_un_detalle(self):
        """Si los auditores no aprobaron el borrador, se corrige lo que quede en vez de volver al borrador."""
        juicio = {"pruebas": {}, "notas": {k: 3 for k in cerebros.NOTAS}, "ordenes": ["Que mienta otra vez"]}
        con_detalle, final = borrador(), borrador()
        con_detalle.update(reflexion="Algo quedó.", titulo="corregido")
        final["titulo"] = "final"
        for ultima, titulo in ((final, "final"), (con_detalle, "corregido")):
            llamar = mock.Mock(side_effect=[ValueError("x"), borrador(), juicio, con_detalle, ultima])
            with mock.patch.object(amor, "elegir", return_value=("mujer_y_hombre", "una_voz")), mock.patch.object(amor, "armar", side_effect=lambda d, *a: {"titulo": d["titulo"]}):
                self.assertEqual(amor.escribir("idea", None, llamar)["titulo"], titulo)
            self.assertIn("corregido", llamar.call_args_list[4].args[2])

    def test_conserva_la_comilla_de_lo_que_alguien_dijo(self):
        for t, q in (('Me dijo: "Nos alcanza."', 'Me dijo: "Nos alcanza."'), ('"Toda la línea."', "Toda la línea."), ('"Ya voy", le dije. "Espera."', '"Ya voy", le dije. "Espera."')):
            self.assertEqual(amor._sin_marco(t), q)

    def test_el_remitente_no_se_corta(self):
        for d, q in (("Karla, hermana de Ernesto", "Karla"), ("Su hermana", "Su hermana"), ("La mamá de mi exnovio", "La mamá de mi"), (None, "")):
            self.assertEqual(amor._remitente(d), q)

    def test_el_mensaje_del_celular_no_se_corta_a_media_frase(self):
        entero = "En junio quería parar y le dijiste que el seguro no lo permitía"
        self.assertEqual(amor._mensaje(entero), entero)
        self.assertRegex(amor._mensaje("palabra larga " * 20), r"(palabra|larga)…$")

    def test_si_la_correccion_falla_usa_el_borrador(self):
        mala = borrador()
        mala["reflexion"] = "Sanar."
        with mock.patch.object(amor, "elegir", return_value=("mujer_y_hombre", "una_voz")):
            spec = amor.escribir("idea", None, mock.Mock(side_effect=[ValueError("x"), mala, ValueError("x"), ValueError("sin red")]))
        self.assertEqual(spec["cierre"]["texto"], "Sanar.")
        self.assertTrue(spec["revision"])

    def test_lugares_y_tomas_inventados_no_rompen_nada(self):
        m = borrador()
        for l in m["lineas"]:
            l.update(lugar="luna", toma="dron", momento="mañana", quien="narrador")
        spec = amor.armar(m, "mujer_y_hombre", "una_voz")
        for e in spec["escenas"]:
            self.assertIn(e["set"], spec["sets"])

    def test_vacio_se_rechaza(self):
        for d in ({}, {"lineas": None}, {"lineas": ["texto suelto"]}):
            with self.assertRaises(ValueError):
                amor.armar(d, "dos_hombres", "una_voz")

    def test_ninguna_escena_va_sin_gente_ni_accion(self):
        """La queja que originó esto: un video de amor con puros muebles quietos."""
        for p, m in MUESTRAS.items():
            spec = amor.armar(m, p, m["forma"])
            acc = [e["mundo"]["accion"] for e in spec["escenas"]]
            self.assertNotIn("lugar", acc)
            self.assertGreaterEqual(sum(a in amor._JUNTOS for a in acc), len(acc) / 3, p)
            for a, b in zip(spec["escenas"], spec["escenas"][1:]):
                self.assertNotEqual((a["set"], a["mundo"]["accion"], a["mundo"]["toma"]), (b["set"], b["mundo"]["accion"], b["mundo"]["toma"]))

    def test_acciones_inventadas_repetidas_o_fuera_de_su_momento_se_cambian(self):
        m = borrador()
        for l in m["lineas"]:
            l.update(lugar="calle", accion="abrazo", momento="antes")
        m["lineas"][5].update(accion="explota")
        m["lineas"][6].update(accion="recargados")  # en la calle no hay dónde sentarse
        m["lineas"][7].update(accion="llega_mensaje", mensaje="")  # sin frase no hay aviso
        l = amor.normalizar(m)
        acc = [x["accion"] for x in l]
        self.assertLessEqual(acc.count("abrazo"), 3)
        self.assertFalse([1 for a, b in zip(acc, acc[1:]) if a == b])
        self.assertNotIn("llega_mensaje", acc)
        for x in l:
            self.assertIn(x["accion"], mundos.acciones_de(x["lugar"], x["momento"]))
        self.assertEqual(l[-1]["momento"], "ahora")

    def test_el_mensaje_llega_a_la_escena(self):
        spec = amor.armar(MUESTRAS["dos_mujeres"], "dos_mujeres", "ultima_linea")
        avisos = [e["mundo"] for e in spec["escenas"] if e["mundo"]["accion"] == "llega_mensaje"]
        self.assertEqual([(a["mensaje"], a["de"]) for a in avisos], [("Audio (0:14)", "Ella")])

    def test_los_detalles_de_blender_son_pocos_y_solo_con_la_mac(self):
        m = borrador()
        for i in (0, 3, 5, 7, 9):
            m["lineas"][i].update(lugar="pastel", accion="cae_anillo", momento="ahora")
        l = amor.normalizar(m)
        self.assertEqual([i for i, x in enumerate(l) if x["lugar"] == "pastel"], [3, 5])
        self.assertNotIn("cae_anillo", amor._menu_lugares())
        self.assertIn("cae_anillo", amor._menu_lugares(True))
        s = amor.armar(m, "mujer_y_hombre", "una_voz")
        self.assertTrue(s["escenas"][3]["actos"] and s["sets"][s["escenas"][3]["set"]]["objetos"])


class Mundos(Base):
    def test_la_pagina_conoce_todo_el_menu(self):
        import re
        lug, acc, html = (open(f"assets/tres/{f}", encoding="utf-8").read() for f in ("mundo/lugares.js", "mundo/acciones.js", "mundo.html"))
        for n in mundos.LUGARES:
            self.assertRegex(lug, rf"\nfunction {n}\(")
        for n, (_, _, tomas, _) in mundos.ACCIONES.items():
            if n != "llega_mensaje":
                self.assertRegex(acc, rf"\n  {n}: \(")
            for t in tomas:
                self.assertRegex(html, rf"'{t}'|{t}: \[")

    def test_la_pareja_es_la_misma_en_todo_el_video_y_no_se_confunde(self):
        for tipo in amor.PAREJAS:
            for semilla in range(40):
                g = mundos.pareja(tipo, semilla)
                self.assertEqual(g, mundos.pareja(tipo, semilla))
                self.assertNotEqual(g["yo"]["arriba"], g["ex"]["arriba"])
                self.assertNotEqual(g["yo"]["corte"], g["ex"]["corte"])
            self.assertEqual([g["yo"]["hombre"], g["ex"]["hombre"]], [amor.PAREJAS[tipo][i].startswith("hombre") for i in (0, 1)])


class Ruido(Base):
    def test_apagarse_no_cuenta_como_error(self):
        import logging
        from story import monitor
        with mock.patch.object(monitor, "registrar") as r:
            for texto in ("Task was destroyed but it is pending!\ntask: <Task pending name='x'>", "voz"):
                monitor._Captura().emit(logging.LogRecord("asyncio", logging.ERROR, "", 0, texto, None, None))
        self.assertEqual([c.args[1] for c in r.call_args_list], ["voz"])


class Parejas(Base):
    def test_las_parejas_cambian_de_un_video_a_otro(self):
        elenco = []
        for i in range(24):
            tipo = list(amor.PAREJAS)[i % 4]
            edad = amor.elegir_edad("la taza que nadie usa", tipo, elenco)
            previas = [g for _, _, g in elenco][-6:]
            g = mundos.pareja(tipo, f"video {i}", edad, previas)
            for p in previas:
                self.assertGreaterEqual(mundos.distancia(g, p), 8)
            elenco.append((tipo, edad, g))
        self.assertEqual({(t, e) for t, e, _ in elenco}, {(t, e) for t in amor.PAREJAS for e in mundos.EDADES})
        gente = [p for _, _, g in elenco for p in g.values()]
        self.assertGreaterEqual(len({p["piel"] for p in gente}), 7)
        self.assertGreaterEqual(len({p["cuerpo"] for p in gente}), 4)

    def test_la_edad_la_dice_la_idea_y_la_voz_la_sigue(self):
        from story import voz
        self.assertEqual(amor.elegir_edad("dos abuelos y una banca", "dos_hombres", []), "mayor")
        self.assertEqual(amor.elegir_edad("veinte años de casados", "mujer_y_hombre", []), "maduro")
        for tipo, (yo, ex, _, _) in amor.PAREJAS.items():
            for edad in mundos.EDADES:
                a, b = amor._voz(yo, edad), amor._voz(ex, edad)
                self.assertNotEqual(voz.REPARTO[a][0], voz.REPARTO[b][0])
                self.assertEqual(edad == "joven", "joven" in a)

    def test_la_idea_manda(self):
        self.assertEqual(amor.elegir("dos hombres y una sola almohada")[0], "dos_hombres")
        self.assertEqual(amor.elegir("ella y su novia escogieron ese sillón")[0], "dos_mujeres")

    def test_se_turnan_todas(self):
        hist, vistas = [], []
        for i in range(8):
            with mock.patch.object(amor, "_historial", return_value=list(hist)):
                p, f = amor.elegir("la taza que nadie usa")
            hist.append((i, p, f))
            vistas.append(p)
        self.assertEqual(set(vistas[:4]), set(amor.PAREJAS))
        self.assertEqual(set(vistas[4:]), set(amor.PAREJAS))

    def test_dos_voces_distintas_y_del_genero_correcto(self):
        for p, (yo, ex, pronombre, _) in amor.PAREJAS.items():
            self.assertNotEqual(yo, ex)
            self.assertTrue(ex.startswith("hombre" if pronombre == "él" else "mujer"), p)


class Prendido(Base):
    def test_amor_viene_prendido(self):
        self.assertFalse(generos.apagado("amor"))

    def test_fijo_se_pide_por_nombre_sin_indice(self):
        with mock.patch.object(catalogo, "_bajar", return_value=("/x.glb", "crédito", "u")) as b, \
                mock.patch.object(catalogo, "indice", side_effect=AssertionError("no hace falta")):
            self.assertEqual(catalogo.obtener_fijo("cama")[2], "u")
            self.assertIsNone(catalogo.obtener_fijo("no existe"))
        b.assert_called_once()
