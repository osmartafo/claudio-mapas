"""Si se pide un coche, que salga uno de la calle y no el de una película."""
from pruebas import _entorno  # noqa: F401
from pruebas._entorno import Base
from unittest import mock

from story import catalogo


class Coches(Base):
    def test_un_coche_normal_gana(self):
        def m(nombre, uid, p=50):
            return {"nombre": nombre, "uid": uid, "p": p, "tam": 900_000}
        ind = {"car_(automobile)": [m("Gen 11 Car (Clean)", "cine", 9999), m("Wrecked Car", "chocado"), m("Steampunk hot rod", "raro"),
                                    m("Automobile (WIP)", "borrador"), m("Vehicle - Peugeot 206", "normal")]}
        with mock.patch.object(catalogo, "indice", return_value=ind), mock.patch.object(catalogo, "_bajar", side_effect=lambda x: ("r", "c", x["uid"])):
            self.assertEqual(catalogo.obtener("car_(automobile)")[2], "normal")
            ind["minivan"] = [m("2014 Nissan Rogue (X- Trail)", "e32dd7e9aa")]
            self.assertEqual(catalogo.obtener("car_(automobile)")[2], "e32dd7e9aa", "el revisado a ojo va primero")
            self.assertEqual(catalogo.obtener("car_(automobile)", evitar=("e32dd7e9aa",))[2], "normal")
