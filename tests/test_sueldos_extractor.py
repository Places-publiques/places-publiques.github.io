"""Extractor de CD, CE y bruto anual desde el texto de las bases (SPEC §2).

Se evalúa con las ventanas de texto reales de 72 bases etiquetadas a mano
(tests/fixtures/sueldos) y con casos sintéticos de falsos positivos conocidos.
Criterio: lo que se publicaría como ``bases`` (un único valor) debe coincidir con la etiqueta
manual; cuando hay varios importes, la convocatoria no se publica como ``bases``.
"""

import csv
import json
import re
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import sueldos_lib as sl  # noqa: E402

FIX = RAIZ / "tests" / "fixtures" / "sueldos"
TABLAS = RAIZ / "data-src" / "tablas"


def _num(s):
    return [round(float(x), 2) for x in (s or "").split(";") if x.strip()]


def cargar_muestra():
    etiquetas = {}
    with open(FIX / "etiquetas-manuales.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            etiquetas[r["id_cido"]] = r
    muestra = {}
    with open(FIX / "muestra-bases.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            muestra[r["id_cido"]] = r
    casos = []
    with open(FIX / "ventanas.jsonl", encoding="utf-8") as f:
        for linea in f:
            v = json.loads(linea)
            e = etiquetas[v["id"]]
            if (e["nota"] or "").startswith("no_evaluable"):
                continue
            casos.append({
                "id": v["id"], "titulo": v["titulo"], "texto": "\n\n".join(v["ventanas"]),
                "grupo": muestra[v["id"]]["grupo_cido"] or None,
                "cd": [int(x) for x in _num(e["cd"])], "ce": _num(e["ce"]), "bruto": _num(e["bruto_anual"]),
            })
    return casos


class TestExtractorMuestraReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tablas = sl.cargar_tablas(TABLAS)
        cls.ref = sl.referencias_tabla(cls.tablas)
        cls.casos = cargar_muestra()
        cls.ex = {c["id"]: sl.extraer(c["texto"], c["titulo"], c["grupo"], cls.ref) for c in cls.casos}

    def test_la_muestra_tiene_casos_evaluables(self):
        self.assertGreaterEqual(len(self.casos), 60)

    def test_ningun_valor_unico_contradice_la_etiqueta(self):
        errores = []
        for c in self.casos:
            ex = self.ex[c["id"]]
            if len(ex["bruto"]) == 1 and ex["bruto"][0] not in c["bruto"]:
                errores.append((c["id"], "bruto", ex["bruto"], c["bruto"]))
            if len(ex["cd"]) == 1 and ex["cd"][0] not in c["cd"]:
                errores.append((c["id"], "cd", ex["cd"], c["cd"]))
            ces = {v[0] for v in ex["ce"]}
            if len(ces) == 1 and ces - set(c["ce"]):
                errores.append((c["id"], "ce", sorted(ces), c["ce"]))
        self.assertEqual(errores, [])

    def test_cobertura_minima(self):
        # Solo cuentan los valores que aparecen en las ventanas guardadas: algunas etiquetas
        # manuales se tomaron de partes del documento que no están en la fixture.
        def presente(c, campo):
            if campo == "cd":
                return all(re.search(rf"(?i)(?:nivel+|\bCD\b|destinaci)[^0-9]{{0,40}}\b{v}\b", c["texto"])
                           for v in c["cd"])
            return all(f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") in c["texto"]
                       or f"{v:.2f}" in c["texto"] for v in c[campo])

        def cobertura(campo):
            con = [c for c in self.casos if c[campo] and presente(c, campo)]
            ok = [c for c in con if {(v[0] if campo == "ce" else v) for v in self.ex[c["id"]][campo]}
                  == set(c[campo])]
            return len(ok), len(con), sorted(set(x["id"] for x in con) - set(x["id"] for x in ok))
        cd, ce, bruto = cobertura("cd"), cobertura("ce"), cobertura("bruto")
        msg = f"cd {cd} · ce {ce} · bruto {bruto}"
        self.assertGreaterEqual(cd[0] / cd[1], 0.85, msg)
        self.assertGreaterEqual(ce[0] / ce[1], 0.70, msg)
        self.assertGreaterEqual(bruto[0] / bruto[1], 0.85, msg)

    def test_tabla_retributiva_de_tarrega(self):
        ex = self.ex["20881923"]
        self.assertEqual(ex["cd"], [14])
        self.assertEqual(ex["ce"], [[309.35, "mensual", False]])
        self.assertEqual(ex["bruto"], [19277.86])

    def test_dos_jornadas(self):
        ex = self.ex["22545383"]
        self.assertEqual(ex["bruto"], [46776.44, 50193.5])
        self.assertTrue(ex["jornadas"])

    def test_otras_plazas_del_mismo_anuncio_quedan_ambiguas(self):
        # Olot: cinco plazas con su bruto; la ventana de la fixture no trae la denominación del
        # puesto, así que el extractor no debe elegir ninguna (no se publica como «bases»).
        ex = self.ex["19106869"]
        self.assertGreater(len(ex["bruto"]), 1)
        self.assertIn(21978.54, ex["bruto"])
        self.assertFalse(ex["jornadas"])

    def test_otras_plazas_del_mismo_anuncio_por_subgrupo(self):
        ex = self.ex["22484862"]
        self.assertEqual(ex["cd"], [22])
        self.assertEqual([v[0] for v in ex["ce"]], [19564.15])

    def test_nivel_laboral_no_es_cd(self):
        ex = self.ex["22691869"]
        self.assertEqual(ex["cd"], [])
        self.assertEqual(ex["bruto"], [38401.2])

    def test_nivel_atri_con_decimal(self):
        ex = self.ex["22629770"]
        self.assertEqual(ex["cd"], [24])
        self.assertEqual([v[0] for v in ex["ce"]], [23943.0])

    def test_fragmento_acotado(self):
        for ex in self.ex.values():
            self.assertLessEqual(len(ex["fragmento"]), 300)


class TestRegla3PeriodicidadDelCE(unittest.TestCase):
    """Si el CE no dice «mensual» ni «anual», no se infiere para dar una cifra cerrada (el error
    sería de 14 veces): se trata como CE no publicado, salvo que el bruto de las bases lo confirme."""

    @classmethod
    def setUpClass(cls):
        cls.tablas = sl.cargar_tablas(TABLAS)
        cls.ref = sl.referencias_tabla(cls.tablas)

    def test_caso_real_consell_comarcal_del_girones(self):
        caso = next(c for c in cargar_muestra() if c["id"] == "22723159")
        ex = sl.extraer(caso["texto"], caso["titulo"], caso["grupo"], self.ref)
        self.assertEqual(ex["cd"], [22])
        self.assertEqual(ex["ce"], [[433.87, "mensual", True]])  # periodicidad inferida
        ex["url"] = "https://ssl4.ddgi.cat/bopV1/pdf/2026/248/2026248011263.pdf"
        reg = {"id": "cido-22723159", "g": "A2", "te": "consell_comarcal", "v": "funcionario_interino",
               "e": "Consell Comarcal del Gironès"}
        e = sl.calcular_plaza(reg, ex, self.tablas, {})
        self.assertEqual(e["tipo"], "tabla")
        self.assertTrue(e["incompleto"])
        self.assertIsNone(e["max"])
        self.assertIsNone(e["desglose"]["ce"])
        self.assertIn("periodicidad del CE no consta: se trata como CE no publicado", e["avisos"])

    def test_el_bruto_de_las_bases_confirma_el_ce(self):
        # Tàrrega: CD 14 y CE 309,35 sin periodicidad, pero el total anual de las bases cuadra
        ex = sl.extraccion_vacia(url="https://bop.cat/t.pdf")
        ex.update(cd=[14], ce=[[309.35, "mensual", True]], bruto=[19277.86])
        reg = {"id": "cido-1", "g": "AP", "te": "ayuntamiento", "v": "funcionario_carrera"}
        e = sl.calcular_plaza(reg, ex, self.tablas, {})
        self.assertEqual((e["tipo"], e["min"], e["max"]), ("bases", 19277.86, 19277.86))
        self.assertEqual(e["desglose"]["ce"], 4330.9)
        self.assertNotIn("incompleto", e)
        self.assertIn("periodicidad del CE confirmada por el bruto de las bases", e["avisos"])
        # si el bruto no cuadra (±1 %), se publica el bruto, pero sin el desglose inferido
        ex["bruto"] = [25000.0]
        e = sl.calcular_plaza(reg, ex, self.tablas, {})
        self.assertEqual((e["tipo"], e["min"]), ("bases", 25000.0))
        self.assertNotIn("ce", e["desglose"])


class TestFalsosPositivosSinteticos(unittest.TestCase):
    def test_tasas_no_son_sueldo(self):
        ex = sl.extraer("Els drets d'examen són de 30,00 € i la taxa d'inscripció 45.000,00 € anual "
                        "segons l'ordenança fiscal.")
        self.assertEqual(ex["bruto"], [])
        self.assertEqual(ex["ce"], [])

    def test_nivel_de_catala_no_es_cd(self):
        ex = sl.extraer("Cal acreditar el nivell C1 de català. Nivell de suficiència C2.")
        self.assertEqual(ex["cd"], [])

    def test_directiva_ce_no_es_complemento(self):
        ex = sl.extraer("D'acord amb la Directiva 2005/36/CE i el Reial decret 1837/2008.")
        self.assertEqual((ex["cd"], ex["ce"], ex["bruto"]), ([], [], []))

    def test_limfocits_cd4_no_es_cd(self):
        # H-B2 (cido-22329601): cuadro de exclusiones médicas de la Policia Local.
        for texto in ("14.2 Sida i infecció per VIH: tenir una xifra de limfòcits CD4 inferior a 350 cèl./μl.",
                      "Recompte de limfòcits CD 4 inferior a 200 cèl./μl.",
                      "Linfocitos CD4: 350 células/μl."):
            self.assertEqual(sl.extraer(texto)["cd"], [], texto)

    def test_cd_con_contexto_retributivo_se_mantiene(self):
        for texto, cd in (("Subgrup C1. CD: 18. Complement específic: 900,00 € mensuals.", [18]),
                          ("Retribucions: grup A1, CD 26.", [26]),
                          ("Complement de destí: nivell 14.", [14])):
            self.assertEqual(sl.extraer(texto)["cd"], cd, texto)

    def test_cd_fuera_de_rango(self):
        ex = sl.extraer("Complement de destinació: nivell 45.")
        self.assertEqual(ex["cd"], [])

    def test_bruto_fuera_de_rango(self):
        ex = sl.extraer("Retribució bruta anual: 1.200,00 €.")
        self.assertEqual(ex["bruto"], [])
        ex = sl.extraer("Retribució bruta anual: 250.000,00 €.")
        self.assertEqual(ex["bruto"], [])

    def test_decimal_con_punto(self):
        ex = sl.extraer("Complement específic: 834.90 euros mensuals.")
        self.assertEqual(ex["ce"], [[834.9, "mensual", False]])

    def test_periodicidad_del_ce_inferida(self):
        ex = sl.extraer("Complement específic: 433,87 €")
        self.assertEqual(ex["ce"], [[433.87, "mensual", True]])
        ex = sl.extraer("Complement específic: 11.903,92 €")
        self.assertEqual(ex["ce"], [[11903.92, "anual", True]])

    def test_ce_anual_explicito(self):
        ex = sl.extraer("Complement específic de 5.355,78 euros anuals.")
        self.assertEqual(ex["ce"], [[5355.78, "anual", False]])

    def test_varias_plazas_sin_titulo_quedan_ambiguas(self):
        texto = ("Plaça 1. Retribució bruta anual: 30.000,00 €.\n\n"
                 "Plaça 2. Retribució bruta anual: 40.000,00 €.")
        ex = sl.extraer(texto)
        self.assertEqual(ex["bruto"], [30000.0, 40000.0])
        self.assertFalse(ex["jornadas"])

    def test_varias_plazas_con_titulo_toma_la_suya(self):
        texto = ("Plaça d'auxiliar administratiu. Retribució bruta anual: 24.000,00 €. " + "x " * 800 +
                 "\n\nPlaça de tècnic de medi ambient. Retribució bruta anual: 38.500,00 €.")
        ex = sl.extraer(texto, titulo="1 plaça de Tècnic/a de medi ambient")
        self.assertEqual(ex["bruto"], [38500.0])

    def test_vi_conveni_y_codigo_de_lloc(self):
        ex = sl.extraer("Personal laboral del VI Conveni únic. Subgrup: C1. Codi del lloc: ABC12345.")
        self.assertTrue(ex["vi_conveni"])
        self.assertEqual(ex["subgrupo_vi"], ["C1"])
        self.assertEqual(ex["codigos_lloc"], ["ABC12345"])

    def test_codigo_de_la_ficha_atri(self):
        ficha = ("Denominació: Auxiliar administratiu/iva Codi: 0029882 Grup: C Subgrup: C2 Nivell: 12 "
                 "Jornada: normal")
        self.assertEqual(sl.extraer(ficha)["codigos_lloc"], ["0029882"])
        self.assertEqual(sl.extraer("Codi postal: 0802912 Codi de verificació: 1234567")["codigos_lloc"], [])

    def test_fragmento_de_la_linea_atri(self):
        ex = sl.extraer("Denominació: Tècnic superior\nNivell: 21\nÒrgan: Direcció de Serveis\n")
        self.assertEqual(ex["cd"], [21])
        self.assertIn("Nivell: 21", ex["fragmento"])

    def test_jornada_parcial_con_cifra(self):
        self.assertEqual(sl.extraer("Contracte laboral amb una jornada parcial del 50 % de la jornada ordinària.")
                         ["jornada"], "50 %")
        self.assertEqual(sl.extraer("Jornada: 20 hores setmanals, de dilluns a divendres.")["jornada"],
                         "20 h/setmana")
        self.assertEqual(sl.extraer("La jornada será de 25 horas semanales.")["jornada"], "25 h/semana")
        self.assertEqual(sl.extraer("Jornada de treball al 66,66% de la jornada completa.")["jornada"], "66,66 %")

    def test_jornada_completa_o_sin_cifra_no_es_parcial(self):
        for texto in ("La jornada ordinària és de 37,5 hores setmanals.",
                      "Jornada de 35 hores setmanals.",
                      "En cas de jornada parcial, les retribucions seran proporcionals.",
                      "Curs de formació de 20 hores.",
                      "Jornada laboral: 37, 5 hores setmanals",            # decimales partidos (casos reales)
                      "Jornada laboral completa: 37’5 hores setmanals en horari flexible.",
                      "Jornada del 37'5 % de dedicació docent?",
                      ""):
            self.assertIsNone(sl.extraer(texto)["jornada"], texto)

    def test_dos_jornadas_completas_no_son_parciales(self):
        ex = sl.extraer("Retribució bruta anual: 50.193,50 € per a una jornada de 37,5 hores setmanals "
                        "o 46.776,44 € per a una jornada de 35 hores setmanals.")
        self.assertIsNone(ex["jornada"])

    def test_jornadas_parciales_distintas_quedan_como_parcial(self):
        ex = sl.extraer("Plaça A: jornada del 50 %. Plaça B: jornada del 75 %.")
        self.assertEqual(ex["jornada"], "parcial (varias jornadas)")

    def test_el_fragmento_no_guarda_correos(self):
        ex = sl.extraer("Retribució bruta anual: 30.000,00 €. Consultes a plazas-publicas@example.invalid "
                        "o al telèfon de l'Ajuntament.")
        self.assertEqual(ex["bruto"], [30000.0])
        self.assertNotIn("@", ex["fragmento"])
        self.assertIn("[correo]", ex["fragmento"])

    def test_jornada_en_horas_por_semana_con_barra_y_decimales(self):
        # Revisión H (H-B1): «hores/setmana», «h setmanals» y sus formas en castellano.
        casos = {
            "Jornada laboral anual de 20 hores/setmana.": "20 h/setmana",
            "Contracte laboral de 27,87 hores/setmana.": "27,87 h/setmana",
            "Jornada de 20 hores / setmana.": "20 h/setmana",
            "Jornada: 25 h/setmana.": "25 h/setmana",
            "Jornada: 20 h setmanals.": "20 h/setmana",
            "Jornada de 30 horas/semana.": "30 h/semana",
            "Jornada de 22,5 horas semanales.": "22,5 h/semana",
            "Jornada: 18 h semanales.": "18 h/semana",
            "Jornada: 15 h/semana.": "15 h/semana",
            "La plaça té una jornada parcial del 57,14 %.": "57,14 %",
            "Jornada parcial de 68,60%.": "68,60 %",
        }
        for texto, esperado in casos.items():
            self.assertEqual(sl.extraer(texto)["jornada"], esperado, texto)

    def test_bases_bilingues_son_una_sola_jornada(self):
        # Caso real (bases en catalán y castellano): la misma jornada no son «varias jornadas».
        ex = sl.extraer("Jornada: Parcial (20 h / setmana). ... Jornada: Parcial (20 h/semana).")
        self.assertEqual(ex["jornada"], "20 h/setmana")

    def test_jornada_completa_con_barra_no_es_parcial(self):
        for texto in ("Jornada de 37,5 hores/setmana.", "Jornada de 40 horas/semana.",
                      "Jornada: 35 h/setmana.", "Jornada laboral: 37, 5 hores/setmana"):
            self.assertIsNone(sl.extraer(texto)["jornada"], texto)

    def test_jornada_de_los_casos_reales_de_la_revision(self):
        # Fragmentos literales de las bases de cido-22705258 y cido-22697195 (Recerca Sant Pau).
        ex = sl.extraer("Jornada laboral anual de 20 hores/setmana. Retribució segons conveni "
                        "(10.663,06 € bruts anuals). Incorporació al Campus d’Aprenentatge.")
        self.assertEqual((ex["jornada"], ex["bruto"]), ("20 h/setmana", [10663.06]))
        ex = sl.extraer("Contracte laboral de 27,87 hores/setmana. Retribució segons conveni: "
                        "25.405,67 € bruts anuals. Vinculat a la Unitat de Malalties Neuromusculars.")
        self.assertEqual((ex["jornada"], ex["bruto"]), ("27,87 h/setmana", [25405.67]))

    def test_texto_vacio(self):
        ex = sl.extraer("")
        self.assertEqual((ex["cd"], ex["ce"], ex["bruto"], ex["fragmento"]), ([], [], [], ""))


if __name__ == "__main__":
    unittest.main()
