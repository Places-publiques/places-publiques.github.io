"""Medición del extractor fuera de muestra (holdout etiquetado a mano) y flag extraccion_dudosa."""

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import medir_extractor as me  # noqa: E402

HOLDOUT = RAIZ / "tests" / "fixtures" / "sueldos" / "etiquetas-holdout.csv"
CABECERA = "id_cido,id_doc,cd,ce,bruto_anual,jornada,otros,nota\n"


def ok(cd=(), ce=(), bruto=(), jornadas=False, version=me.sl.EXTRACTOR_VERSION):
    return {"estado": "ok", "extractor": version, "id_doc": "d",
            "valores": {"cd": list(cd), "ce": [[v, "mensual", False] for v in ce], "bruto": list(bruto),
                        "jornadas": jornadas}}


class TestMedir(unittest.TestCase):
    def etiquetas(self, filas):
        d = tempfile.mkdtemp()
        ruta = Path(d) / "e.csv"
        ruta.write_text(CABECERA + "".join(filas), encoding="utf-8")
        return me.leer_etiquetas(ruta)

    def test_precision_y_recall(self):
        et = self.etiquetas([
            "1,d,14,309.35,19277.86,,,\n",       # CE y bruto bien
            "2,d,,,25000.00,,,\n",                # bruto mal (extrae otro)
            "3,d,22,,,,,\n",                      # CD bien; extrae un CE que no existe (FP)
            "4,d,,,30000.00,,,\n",                # dos brutos: ambiguo (no se publica) → FN
            "5,d,,,,,,no_evaluable: descarga fallida\n",
            "6,d,,,41000.00,,,\n",                # sin entrada en la caché
        ])
        cache = {"cido-1": ok(cd=[14], ce=[309.35], bruto=[19277.86]),
                 "cido-2": ok(bruto=[52000.0]),
                 "cido-3": ok(cd=[22], ce=[612.0]),
                 "cido-4": ok(bruto=[30000.0, 31000.0]),
                 "cido-5": ok(bruto=[1.0])}
        m = me.medir(et, cache)
        self.assertEqual((m["n_etiquetadas"], m["n_no_evaluables"], m["n_sin_documento"], m["n_evaluadas"]),
                         (6, 1, 1, 4))
        self.assertEqual(m["campos"]["bruto"], {"vp": 1, "fp": 1, "fn": 2, "ambiguos": 1,
                                                "precision": 0.5, "recall": 0.3333})
        self.assertEqual(m["campos"]["ce"], {"vp": 1, "fp": 1, "fn": 0, "ambiguos": 0,
                                             "precision": 0.5, "recall": 1.0})
        self.assertEqual(m["campos"]["cd"]["precision"], 1.0)
        self.assertTrue(me.dudosa(m))

    def test_dos_jornadas_cuentan_como_acierto(self):
        et = self.etiquetas(["1,d,,,50193.50;46776.44,,,\n"])
        m = me.medir(et, {"cido-1": ok(bruto=[46776.44, 50193.5], jornadas=True)})
        self.assertEqual(m["campos"]["bruto"]["vp"], 1)

    def test_sin_predicciones_no_se_certifica(self):
        et = self.etiquetas(["1,d,,,,,,\n"])
        m = me.medir(et, {"cido-1": ok()})
        self.assertIsNone(m["campos"]["ce"]["precision"])
        self.assertTrue(me.dudosa(m))
        self.assertTrue(me.dudosa(None))

    def test_precision_alta_no_es_dudosa(self):
        et = self.etiquetas(["1,d,,309.35,19277.86,,,\n"])
        self.assertFalse(me.dudosa(me.medir(et, {"cido-1": ok(ce=[309.35], bruto=[19277.86])})))

    def test_actualizar_solo_con_el_holdout_completo_y_la_version_actual(self):
        with tempfile.TemporaryDirectory() as d:
            ruta_et = Path(d) / "e.csv"
            ruta_et.write_text(CABECERA + "1,d,,,25000.00,,,\n2,d,,,,,,no_evaluable: x\n", encoding="utf-8")
            salida = Path(d) / "medicion.json"
            # falta la convocatoria 1 en la caché: no se escribe nada
            self.assertIsNone(me.actualizar(ruta_et, {}, salida))
            self.assertFalse(salida.exists())
            # versión antigua del extractor: tampoco
            self.assertIsNone(me.actualizar(ruta_et, {"cido-1": ok(bruto=[25000.0], version=1)}, salida))
            m = me.actualizar(ruta_et, {"cido-1": ok(bruto=[25000.0])}, salida)
            self.assertEqual(m["campos"]["bruto"]["vp"], 1)
            texto = salida.read_text(encoding="utf-8")
            self.assertEqual(json.loads(texto), m)
            # sin el holdout (convocatorias caducadas) se conserva la medición guardada
            self.assertEqual(me.actualizar(ruta_et, {}, salida), m)
            self.assertEqual(salida.read_text(encoding="utf-8"), texto)


class TestHoldoutEtiquetado(unittest.TestCase):
    def test_holdout_completo_y_bien_formado(self):
        with open(HOLDOUT, encoding="utf-8", newline="") as f:
            filas = list(csv.DictReader(f))
        self.assertEqual(len(filas), 36)
        self.assertEqual(len({r["id_cido"] for r in filas}), 36)
        et = me.leer_etiquetas(HOLDOUT)
        for i, e in et.items():
            self.assertTrue(i.isdigit())
            self.assertTrue(all(1 <= v <= 30 for v in e["cd"]), i)
            self.assertTrue(all(8000 <= v <= 150000 for v in e["bruto"]), i)

    def test_medicion_guardada(self):
        m = json.loads((RAIZ / "data-src" / "medicion-extractor.json").read_text(encoding="utf-8"))
        self.assertEqual(m["muestra"], "holdout")
        self.assertEqual(m["n_etiquetadas"], 36)
        for campo in ("cd", "ce", "bruto"):
            self.assertIn("precision", m["campos"][campo])


if __name__ == "__main__":
    unittest.main()
