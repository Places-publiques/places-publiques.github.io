"""Cálculo del bruto anual y reglas de «tipo» (scripts/sueldos_lib.py, solo stdlib).

Los tres casos de referencia se recalcularon a mano contra data-src/tablas/*.csv:
- Tàrrega, AP nivel 14, CE 309,35 €/mes:
  8.232,84 + 2 × 686,07 + 4.578,84 × 14/12 + 309,35 × 14
  = 8.232,84 + 1.372,14 + 5.341,98 + 4.330,90 = 19.277,86 €
- Generalitat, A1 nivel 30, primera fila de la taula general (CE 3.214,42 €/mes):
  16.646,88 + 1.712,10 + 14.541,24 × 14/12 + 3.214,42 × 14
  = 16.646,88 + 1.712,10 + 16.964,78 + 45.001,88 = 80.325,64 €
- Estado, A1 nivel 21, CE 8.359,44 €/año:
  16.646,88 + 1.712,10 + 7.105,32 × 14/12 + 8.359,44
  = 16.646,88 + 1.712,10 + 8.289,54 + 8.359,44 = 35.007,96 € (redondeado: 35.008 €)
"""

import sys
import unittest
from decimal import Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import sueldos_lib as sl  # noqa: E402

TABLAS = RAIZ / "data-src" / "tablas"
D = Decimal


class TestBrutoAMano(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = sl.cargar_tablas(TABLAS)

    def test_tarrega_ap_nivel_14(self):
        b = sl.bruto_funcionario(self.t, "gencat_funcionaris", "AP", 14, D("309.35") * 14)
        self.assertEqual(b["bruto"], D("19277.86"))
        self.assertEqual(b["desglose"], {"sueldo": D("8232.84"), "extras": D("1372.14"),
                                         "cd": D("5341.98"), "ce": D("4330.90")})

    def test_generalitat_a1_nivel_30_primera_fila(self):
        ce_mes = self.t.ce_taula("A1", 30)[0]
        self.assertEqual(ce_mes, D("3214.42"))
        b = sl.bruto_funcionario(self.t, "gencat_funcionaris", "A1", 30, ce_mes * 14)
        self.assertEqual(b["bruto"], D("80325.64"))

    def test_estado_a1_nivel_21_con_ce_de_la_rlt(self):
        b = sl.bruto_funcionario(self.t, "estado_age", "A1", 21, D("8359.44"))
        self.assertEqual(b["bruto"], D("35007.96"))
        self.assertEqual(round(b["bruto"]), 35008)

    def test_formula_basica(self):
        self.assertEqual(sl.bruto_anual(D("100"), D("10"), D("1200"), D("50")),
                         D("100") + D("20") + D("1400") + D("50"))

    def test_taula_general_completa_cuadra_con_la_formula(self):
        """Cada fila oficial (sou + CD + CE) da el mismo total anual que nuestra fórmula."""
        filas = self.t.taula_completa
        self.assertGreater(len(filas), 60)
        for f in filas:
            b = sl.bruto_funcionario(self.t, "gencat_funcionaris", f["subgrupo"], f["nivel"],
                                     f["ce_mensual"] * 14)
            self.assertEqual(b["bruto"], f["total_anual"], f)


class TestCargaDeTablas(unittest.TestCase):
    def test_estado_y_generalitat_iguales_en_2026(self):
        t = sl.cargar_tablas(TABLAS)
        for g in ("A1", "A2", "C1", "C2", "AP"):
            self.assertEqual(t.sueldo("estado_age", g), t.sueldo("gencat_funcionaris", g), g)
        self.assertEqual(t.anio, 2026)
        self.assertEqual(t.fecha, "2026-12-29")

    def test_falta_la_tabla_general_falla(self):
        import shutil
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for p in TABLAS.glob("*.csv"):
                if p.name != "estado_2026_sueldo_trienios.csv":
                    shutil.copy(p, d)
            with self.assertRaises(sl.TablasError):
                sl.cargar_tablas(Path(d))

    def test_falta_una_cifra_clave_falla(self):
        import shutil
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for p in TABLAS.glob("*.csv"):
                shutil.copy(p, d)
            ruta = Path(d) / "estado_2026_complemento_destino.csv"
            lineas = ruta.read_text(encoding="utf-8").splitlines(keepends=True)
            ruta.write_text("".join(l for l in lineas if not l.startswith("estado_age,2026,21,")),
                            encoding="utf-8")
            with self.assertRaises(sl.TablasError):
                sl.cargar_tablas(Path(d))


def reg(**kw):
    base = {"id": "cido-1", "t": "Plaça", "e": "Ajuntament de Prova", "te": "ayuntamiento",
            "v": "funcionario_carrera", "u": "https://cido.diba.cat/oposicions/1"}
    base.update(kw)
    return base


DEP_SALUT = "Generalitat de Catalunya - Departament de Salut"


class TestRegla1Estimacion(unittest.TestCase):
    """La estimación (p10-p50 de la RLT) describe a funcionarios de administración general de la
    Generalitat: solo se aplica a vínculo funcionario de Generalitat, ayuntamientos, consells y
    diputaciones. El resto, sin cifra: «sin_dato» con enlace a las bases o a la ficha."""

    @classmethod
    def setUpClass(cls):
        cls.t = sl.cargar_tablas(TABLAS)

    def calc(self, r, ex=None, rpt=None):
        return sl.calcular_plaza(r, ex, self.t, rpt or {})

    def test_funcionarios_de_entes_admitidos_tienen_estimacion(self):
        for te in ("generalitat", "ayuntamiento", "consell_comarcal", "diputacion"):
            for v in ("funcionario_carrera", "funcionario_interino"):
                e = self.calc(reg(g="C1", te=te, v=v))
                self.assertEqual(e["tipo"], "estimacion", (te, v))
                self.assertIn("referencia: Generalitat (administración general, funcionarios)", e["avisos"])

    def test_vinculos_no_funcionarios_quedan_sin_dato(self):
        for v in ("laboral", "laboral_temporal", "interino_temporal", "estatutario_fijo",
                  "estatutario_temporal", "alta_direccion", None):
            e = self.calc(reg(g="C1", v=v))
            self.assertEqual(e["tipo"], "sin_dato", v)
            self.assertIsNone(e["min"], v)
            self.assertIsNone(e["max"], v)
            self.assertEqual(e["fuente_url"], "https://cido.diba.cat/oposicions/1")

    def test_entes_no_admitidos_quedan_sin_dato(self):
        for te in ("estado", "universidad", "otros"):
            e = self.calc(reg(g="A1", te=te))
            self.assertEqual(e["tipo"], "sin_dato", te)

    def test_sin_dato_enlaza_a_las_bases_si_las_hay(self):
        ex = sl.extraccion_vacia(url="https://bop.cat/l.pdf")
        e = self.calc(reg(g="C2", v="laboral_temporal"), ex)
        self.assertEqual((e["tipo"], e["fuente_url"]), ("sin_dato", "https://bop.cat/l.pdf"))

    def test_sin_dato_sin_enlace_no_tiene_entrada(self):
        self.assertIsNone(self.calc(reg(g="C2", v="laboral", u=None)))
        self.assertIsNone(self.calc(reg(g="C2", v="laboral", u="javascript:alert(1)")))

    def test_funcionario_sin_grupo_sigue_sin_entrada(self):
        self.assertIsNone(self.calc(reg()))

    def test_bases_con_cifra_valen_para_cualquier_vinculo(self):
        ex = sl.extraccion_vacia(url="https://bop.cat/x.pdf")
        ex["bruto"] = [21978.54]
        e = self.calc(reg(g="C2", v="laboral_temporal", te="otros"), ex)
        self.assertEqual(e["tipo"], "bases")

    def test_vi_conveni_solo_entes_de_la_lista(self):
        self.assertIn(DEP_SALUT, self.t.vi_entes)
        self.assertNotIn("Forestal Catalana, SA", self.t.vi_entes)
        ex = sl.extraccion_vacia(url="https://dogc.cat/l.pdf")
        ex["vi_conveni"] = True
        ex["subgrupo_vi"] = ["C1"]
        e = self.calc(reg(g="C1", te="generalitat", e=DEP_SALUT, v="laboral"), ex)
        self.assertEqual(e["tipo"], "tabla")
        for ente in ("Forestal Catalana, SA", "Generalitat de Catalunya - Gestió de Serveis Sanitaris (GSS)",
                     DEP_SALUT.lower(), DEP_SALUT + " (Barcelona)"):
            e = self.calc(reg(g="C1", te="generalitat", e=ente, v="laboral"), ex)
            self.assertEqual(e["tipo"], "sin_dato", ente)


class TestTipo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = sl.cargar_tablas(TABLAS)

    def calc(self, r, ex=None, rpt=None):
        return sl.calcular_plaza(r, ex, self.t, rpt or {})

    def test_bases_con_bruto_unico(self):
        ex = sl.extraccion_vacia(url="https://bop.cat/x.pdf")
        ex["bruto"] = [21978.54]
        e = self.calc(reg(g="C2"), ex)
        self.assertEqual(e["tipo"], "bases")
        self.assertEqual((e["min"], e["max"]), (21978.54, 21978.54))
        self.assertEqual(e["fuente_url"], "https://bop.cat/x.pdf")

    def test_bases_con_cd_y_ce(self):
        # CE mensual de las bases que dicen «14 pagues» (J-B1: si no lo dicen, es un rango)
        ex = sl.extraccion_vacia(url="https://bop.cat/t.pdf")
        ex["cd"] = [14]
        ex["ce"] = [[309.35, "mensual", False]]
        ex["ce_pagas"] = [14]
        e = self.calc(reg(g="AP"), ex)
        self.assertEqual(e["tipo"], "bases")
        self.assertEqual(e["min"], 19277.86)
        self.assertEqual(e["desglose"]["ce"], 4330.9)

    def test_ce_con_periodicidad_inferida_no_da_cifra_cerrada(self):
        ex = sl.extraccion_vacia(url="https://bop.cat/t.pdf")
        ex["cd"] = [22]
        ex["ce"] = [[433.87, "mensual", True]]
        e = self.calc(reg(g="A1"), ex)
        self.assertEqual(e["tipo"], "tabla")
        self.assertTrue(e["incompleto"])
        self.assertIn("periodicidad del CE no consta: se trata como CE no publicado", e["avisos"])
        # sin CD tampoco hay cifra: cae a la estimación del funcionario (o sin_dato)
        ex["cd"] = []
        self.assertEqual(self.calc(reg(g="A1"), ex)["tipo"], "estimacion")
        self.assertEqual(self.calc(reg(g="A1", v="laboral"), ex)["tipo"], "sin_dato")

    def test_varios_importes_no_publica_bases(self):
        ex = sl.extraccion_vacia(url="https://bop.cat/o.pdf")
        ex["bruto"] = [18274.76, 21978.54]
        e = self.calc(reg(g="C2"), ex)
        # Regla 4: ni bases, ni tabla, ni estimación por debajo: sin cifra y a las bases
        self.assertEqual((e["tipo"], e["min"], e["max"]), ("sin_dato", None, None))
        self.assertEqual(e["fuente_url"], "https://bop.cat/o.pdf")
        self.assertIn("Varios importes: consulta las bases", e["avisos"])

    def test_varios_importes_no_caen_a_tabla_ni_a_bases_cd_ce(self):
        casos = [
            {"bruto": [18274.76, 21978.54], "cd": [14], "ce": [[309.35, "mensual", False]]},  # CD+CE únicos
            {"bruto": [18274.76, 21978.54], "cd": [14]},                                       # tabla solo CD
            {"cd": [14, 18]},
            {"cd": [14], "ce": [[309.35, "mensual", False], [512.0, "mensual", False]]},
        ]
        for valores in casos:
            ex = sl.extraccion_vacia(url="https://bop.cat/o.pdf")
            ex.update(valores)
            e = self.calc(reg(g="AP"), ex)
            self.assertEqual(e["tipo"], "sin_dato", valores)
            self.assertIn("Varios importes: consulta las bases", e["avisos"], valores)

    def test_importes_asignados_por_subgrupo_no_bastan(self):
        # sin denominación ni código que ate el importe al puesto, el bloque del subgrupo no basta
        ex = sl.extraccion_vacia(url="https://dogc.cat/s.pdf")
        ex.update(cd=[22], ce=[[19564.15, "anual", False]], avisos=["importe tomado del bloque del subgrupo"])
        e = self.calc(reg(g="A1", te="generalitat"), ex)
        self.assertEqual(e["tipo"], "sin_dato")
        self.assertIn("Varios importes: consulta las bases", e["avisos"])
        ex["avisos"] = ["importe tomado del bloque del puesto"]  # por la denominación: sí
        self.assertEqual(self.calc(reg(g="A1", te="generalitat"), ex)["tipo"], "bases")

    def test_varios_ce_con_codigo_de_puesto_unico_admiten_rpt(self):
        rpt = {"0001234": {"codigo": "0001234", "subgrupo": "A2", "nivel_cd": 20, "ce_anual_eur": 9000.0}}
        ex = sl.extraccion_vacia(url="https://dogc.cat/r.pdf")
        ex.update(codigos_lloc=["0001234"], ce=[[300.0, "mensual", False], [400.0, "mensual", False]])
        self.assertEqual(self.calc(reg(g="A2", te="generalitat"), ex, rpt)["tipo"], "rpt")

    def test_jornada_parcial_va_junto_a_la_cifra(self):
        ex = sl.extraccion_vacia(url="https://bop.cat/x.pdf")
        ex.update(bruto=[12000.0], jornada="50 %")
        e = self.calc(reg(g="C2"), ex)
        self.assertEqual((e["tipo"], e["desglose"]["jornada"]), ("bases", "50 %"))
        self.assertIn("jornada parcial (50 %)", e["avisos"])
        # el bruto es el de las bases: no se dice que esté calculado a jornada completa
        self.assertFalse([a for a in e["avisos"] if "jornada completa" in a])
        # cifra calculada solo con las tablas (sueldo + CD): es a jornada completa y se dice
        ex = sl.extraccion_vacia(url="https://bop.cat/t.pdf")
        ex.update(cd=[14], jornada="20 h/setmana")
        e = self.calc(reg(g="AP"), ex)
        self.assertEqual(e["tipo"], "tabla")
        self.assertEqual(e["desglose"]["jornada"], "20 h/setmana")
        self.assertIn("jornada parcial (20 h/setmana): cifra calculada a jornada completa", e["avisos"])
        # sin cifra no hay desglose que mostrar
        ex = sl.extraccion_vacia(url="https://bop.cat/l.pdf")
        ex["jornada"] = "50 %"
        self.assertEqual(self.calc(reg(g="C2", v="laboral"), ex).get("desglose"), {})

    def test_ce_de_las_bases_con_jornada_parcial_no_se_suma_a_tablas_de_jornada_completa(self):
        # H-B1 (cido-16840391): el CE de las bases corresponde a la jornada parcial y el sueldo y
        # el CD de las tablas son de jornada completa. No se suman: «Varios importes».
        for v in ("funcionario_carrera", "laboral"):
            ex = sl.extraccion_vacia(url="https://www.dipta.cat/bopt/web/anunci/descarrega-pdf/367343")
            ex.update(cd=[14], ce=[[870.6, "anual", False]], jornada="20 h/setmana")
            e = self.calc(reg(g="AP", te="consell_comarcal", v=v), ex)
            self.assertEqual((e["tipo"], e["min"], e["max"]), ("sin_dato", None, None), v)
            self.assertIn("Varios importes: consulta las bases", e["avisos"], v)
            self.assertFalse([a for a in e["avisos"] if "jornada completa" in a], v)
        # sin jornada parcial, CD + CE de las bases (con las pagas dichas) siguen dando la cifra cerrada
        ex = sl.extraccion_vacia(url="https://bop.cat/t.pdf")
        ex.update(cd=[14], ce=[[309.35, "mensual", False]], ce_pagas=[14])
        self.assertEqual(self.calc(reg(g="AP"), ex)["min"], 19277.86)

    def test_caso_real_netejador_baix_ebre(self):
        texto = ("• Jornada de treball: parcial, de 20 hores setmanals (57,14%) • Complement de destí: "
                 "nivell 14 • Complement específic: 870,60 € bruts anuals, distribuïts en 14 pagues, "
                 "corresponents a la jornada parcial de 20 hores setmanals • Adscripció orgànica: Àrea "
                 "de Governació")
        ex = sl.extraer(texto, "1 plaça de netejador/a", "AP", sl.referencias_tabla(self.t))
        ex["url"] = "https://www.dipta.cat/bopt/web/anunci/descarrega-pdf/367343"
        e = self.calc(reg(g="AP", te="consell_comarcal", v="laboral"), ex)
        self.assertEqual(e["tipo"], "sin_dato")
        self.assertIn("Varios importes: consulta las bases", e["avisos"])

    def test_intervalos_de_nivel_incluyen_la_taula_general(self):
        # H-B2: los intervalos de nivel por subgrupo no pueden excluir niveles oficiales.
        for (g, nivel) in self.t.ce:
            lo, hi = sl.RANGO_CD[g]
            self.assertTrue(lo <= nivel <= hi, (g, nivel))
        self.assertEqual(sl.RANGO_CD["C1"], (11, 22))

    def test_cd_fuera_del_intervalo_del_subgrupo_no_se_usa(self):
        # H-B2 (cido-22329601): Agent de la Policia Local, C1, sin nivel de CD en las bases.
        ex = sl.extraccion_vacia(url="https://www.dipta.cat/bopt/web/anunci/descarrega-pdf/365879")
        ex["cd"] = [4]
        e = self.calc(reg(g="C1", te="ayuntamiento", v="funcionario_carrera"), ex)
        self.assertEqual(e["tipo"], "estimacion")
        self.assertNotEqual(e["min"], 14855.28)
        self.assertEqual(self.calc(reg(g="C1", v="laboral"), ex)["tipo"], "sin_dato")
        # en los límites del intervalo, sí
        for cd, tipo in ((11, "tabla"), (22, "tabla"), (10, "estimacion"), (23, "estimacion")):
            ex["cd"] = [cd]
            self.assertEqual(self.calc(reg(g="C1"), ex)["tipo"], tipo, cd)

    def test_cd_fuera_de_intervalo_tampoco_vale_en_bases_ni_en_rpt(self):
        ex = sl.extraccion_vacia(url="https://bop.cat/t.pdf")
        ex.update(cd=[4], ce=[[309.35, "mensual", False]])  # AP: 7–14
        self.assertNotEqual(self.calc(reg(g="AP"), ex)["tipo"], "bases")
        ex.update(cd=[14], bruto=[19277.86])
        self.assertEqual(self.calc(reg(g="AP"), ex)["desglose"]["cd"], 5341.98)
        ex["cd"] = [28]
        e = self.calc(reg(g="AP"), ex)
        self.assertEqual((e["tipo"], e["min"]), ("bases", 19277.86))  # el bruto publicado sigue
        self.assertNotIn("cd", e["desglose"])
        rpt = {"0001234": {"codigo": "0001234", "subgrupo": "A2", "nivel_cd": 30, "ce_anual_eur": 9000.0}}
        ex = sl.extraccion_vacia(url="https://dogc.cat/r.pdf")
        ex["codigos_lloc"] = ["0001234"]
        self.assertNotEqual(self.calc(reg(g="A2", te="generalitat"), ex, rpt)["tipo"], "rpt")

    def test_caso_real_agent_policia_local(self):
        texto = ("14.2 Sida i infecció per VIH: queden exclosos els portadors en fase de malaltia o amb "
                 "risc oportunista, establert pel fet de tenir una xifra de limfòcits CD4 inferior a 350 "
                 "cèl./μl. 14.3 Processos hereditaris amb repercussió permanent. Grup C, subgrup C1.")
        ex = sl.extraer(texto, "6 places d'Agent de la Policia Local", "C1", sl.referencias_tabla(self.t))
        self.assertEqual(ex["cd"], [])
        ex["url"] = "https://www.dipta.cat/bopt/web/anunci/descarrega-pdf/365879"
        e = self.calc(reg(g="C1", te="ayuntamiento", v="funcionario_carrera"), ex)
        self.assertEqual(e["tipo"], "estimacion")

    def test_laborales_locales_con_solo_cd_quedan_sin_dato(self):
        # m3 (decisión del coordinador): al personal laboral de ayuntamientos, consells y
        # diputaciones no se le supone el sueldo base de funcionario aunque las bases den el CD.
        for te in ("ayuntamiento", "consell_comarcal", "diputacion"):
            for v in ("laboral", "laboral_temporal"):
                ex = sl.extraccion_vacia(url="https://bop.cat/l.pdf")
                ex["cd"] = [18]
                e = self.calc(reg(g="C1", te=te, v=v), ex)
                self.assertEqual((e["tipo"], e["min"], e["max"]), ("sin_dato", None, None), (te, v))
                self.assertEqual(e["fuente_url"], "https://bop.cat/l.pdf")
                self.assertNotIn("incompleto", e)
        # funcionarios del mismo ente: siguen siendo «tabla» incompleta
        ex = sl.extraccion_vacia(url="https://bop.cat/f.pdf")
        ex["cd"] = [18]
        for v in ("funcionario_carrera", "funcionario_interino"):
            self.assertEqual(self.calc(reg(g="C1", v=v), ex)["tipo"], "tabla", v)

    def test_ce_en_puntos_no_se_convierte(self):
        # m1 (Reus, cido-22421568): «Complement específic: 608 punts (20,97 euros/punt)».
        ex = sl.extraccion_vacia(url="https://www.dipta.cat/bopt/web/anunci/descarrega-pdf/366854")
        ex.update(cd=[23], ce_puntos=[608.0])
        e = self.calc(reg(g="A2", te="ayuntamiento", v="funcionario_carrera"), ex)
        self.assertEqual(e["tipo"], "tabla")
        self.assertTrue(e["incompleto"])
        self.assertIsNone(e["max"])
        self.assertIsNone(e["desglose"]["ce"])
        self.assertEqual(e["desglose"]["ce_puntos"], 608.0)
        self.assertIn("CE en puntos, no convertido", e["avisos"])
        self.assertNotIn("CE no publicado", e["avisos"])

    def test_caso_real_reus_ce_en_puntos(self):
        texto = ("Número fitxa a la RLT: 166 - Grup A subgrup A2 - Complement de destí: 23 - Complement "
                 "específic: 608 punts (20,97 euros/punts o vigent) • Número de places convocades: 1")
        ex = sl.extraer(texto, "1 plaça de Tècnic/a mitjà/ana", "A2", sl.referencias_tabla(self.t))
        self.assertEqual((ex["cd"], ex["ce"], ex["ce_puntos"]), ([23], [], [608.0]))
        ex["url"] = "https://www.dipta.cat/bopt/web/anunci/descarrega-pdf/366854"
        e = self.calc(reg(g="A2", te="ayuntamiento", v="funcionario_carrera"), ex)
        self.assertEqual((e["tipo"], e["desglose"]["ce_puntos"]), ("tabla", 608.0))
        self.assertIn("CE en puntos, no convertido", e["avisos"])

    def test_el_valor_del_punto_no_es_el_ce(self):
        ex = sl.extraer("Complement específic: 900 punts (60,50 euros/punt).")
        self.assertEqual((ex["ce"], ex["ce_puntos"]), ([], [900.0]))

    def test_dos_jornadas_dan_rango_bases(self):
        ex = sl.extraccion_vacia(url="https://x.cat/b.pdf")
        ex["bruto"] = [46776.44, 50193.50]
        ex["jornadas"] = True
        e = self.calc(reg(g="A1"), ex)
        self.assertEqual(e["tipo"], "bases")
        self.assertEqual((e["min"], e["max"]), (46776.44, 50193.5))

    def test_tabla_con_solo_cd(self):
        ex = sl.extraccion_vacia(url="https://dogc.cat/a.pdf")
        ex["cd"] = [22]
        e = self.calc(reg(g="A1", te="generalitat", e="Departament de Salut"), ex)
        self.assertEqual(e["tipo"], "tabla")
        minimo = float(sl.bruto_anual(D("16646.88"), D("856.05"), D("7652.76"), D(0)))
        # Regla 2: no es un sueldo cerrado. «Desde» min + CE no publicado; sin máximo oficial.
        self.assertTrue(e["incompleto"])
        self.assertEqual(e["min"], minimo)
        self.assertIsNone(e["max"])
        self.assertIsNone(e["desglose"]["ce"])
        self.assertEqual(e["desglose"]["ce_referencia_p90"], round(1035.17 * 14, 2))  # fila más alta de A1-22
        self.assertIn("CE no publicado", e["avisos"])
        self.assertIn("el CE de referencia (p90 de la taula general) no es una cifra oficial del puesto",
                      e["avisos"])
        self.assertEqual(e["fuente_url"], "https://dogc.cat/a.pdf")

    def test_solo_las_entradas_con_solo_cd_son_incompletas(self):
        ex = sl.extraccion_vacia(url="https://bop.cat/x.pdf")
        ex["bruto"] = [21978.54]
        self.assertNotIn("incompleto", self.calc(reg(g="C2"), ex))
        self.assertNotIn("incompleto", self.calc(reg(g="C2")))

    def test_estimacion_por_subgrupo(self):
        e = self.calc(reg(g="C1"))
        self.assertEqual(e["tipo"], "estimacion")
        self.assertEqual((e["min"], e["max"]), (23835.04, 24777.62))
        self.assertTrue(e["fuente_url"].startswith("https://"))

    def test_grupo_a_sin_precisar(self):
        e = self.calc(reg(g="A"))
        self.assertEqual(e["tipo"], "estimacion")
        self.assertEqual((e["min"], e["max"]), (30484.86, 35007.96))
        self.assertIn("grupo sin precisar", e["avisos"])

    def test_sin_grupo_sin_entrada(self):
        self.assertIsNone(self.calc(reg()))
        self.assertIsNone(self.calc(reg(g="B")))

    def test_estado_usa_su_tabla(self):
        ex = sl.extraccion_vacia(url="https://boe.es/x")
        ex["cd"] = [21]
        ex["ce"] = [[8359.44, "anual", False]]
        e = self.calc(reg(g="A1", te="estado", e="Ministerio de Defensa"), ex)
        self.assertEqual(e["min"], 35007.96)

    def test_laborales_vi_conveni(self):
        ex = sl.extraccion_vacia(url="https://dogc.cat/l.pdf")
        ex["vi_conveni"] = True
        ex["subgrupo_vi"] = ["C1"]
        e = self.calc(reg(g="C1", te="generalitat", e=DEP_SALUT, v="laboral"), ex)
        self.assertEqual(e["tipo"], "tabla")
        self.assertEqual((e["min"], e["max"]), (25619.12, 25619.12))

    def test_rpt_solo_con_cruce_inequivoco(self):
        rpt = {"0001234": {"codigo": "0001234", "subgrupo": "A2", "nivel_cd": 20, "ce_anual_eur": 9000.0}}
        ex = sl.extraccion_vacia(url="https://dogc.cat/r.pdf")
        ex["codigos_lloc"] = ["0001234"]
        e = self.calc(reg(g="A2", te="generalitat", e="Departament de Salut"), ex, rpt)
        self.assertEqual(e["tipo"], "rpt")
        esperado = float(sl.bruto_anual(D("14394.24"), D("874.83"), D("6600.12"), D("9000")))
        self.assertEqual(e["min"], esperado)
        # el enlace lleva a la fila del puesto en la RLT, no al CSV entero
        self.assertEqual(e["fuente_url"],
                         "https://analisi.transparenciacatalunya.cat/resource/cywt-i78c.csv?codi=0001234")
        ex["codigos_lloc"] = ["0001234", "0009999"]
        rpt["0009999"] = dict(rpt["0001234"], codigo="0009999")
        self.assertNotEqual(self.calc(reg(g="A2", te="generalitat"), ex, rpt)["tipo"], "rpt")

    def test_rpt_nunca_por_nombre(self):
        rpt = {"0001234": {"codigo": "0001234", "denominacion": "Tècnic/a mitjà/ana", "subgrupo": "A2",
                           "nivel_cd": 20, "ce_anual_eur": 9000.0}}
        ex = sl.extraccion_vacia(url="https://dogc.cat/r.pdf")
        e = self.calc(reg(g="A2", te="generalitat", t="Tècnic/a mitjà/ana"), ex, rpt)
        self.assertNotEqual(e["tipo"], "rpt")

    def test_rpt_descarta_si_el_cd_de_las_bases_no_coincide(self):
        rpt = {"0001234": {"codigo": "0001234", "subgrupo": "A2", "nivel_cd": 20, "ce_anual_eur": 9000.0}}
        ex = sl.extraccion_vacia(url="https://dogc.cat/r.pdf")
        ex["codigos_lloc"] = ["0001234"]
        ex["cd"] = [22]
        e = self.calc(reg(g="A2", te="generalitat"), ex, rpt)
        self.assertEqual(e["tipo"], "tabla")
        ex["cd"] = [20]
        self.assertEqual(self.calc(reg(g="A2", te="generalitat"), ex, rpt)["tipo"], "rpt")

    def test_ce_mensual_sin_pagas_es_rango(self):
        ex = sl.extraccion_vacia(url="https://bop.cat/t.pdf")
        ex.update(cd=[14], ce=[[309.35, "mensual", False]])
        e = self.calc(reg(g="AP"), ex)
        # 8.232,84 + 1.372,14 + 5.341,98 + 309,35 × 12 (3.712,20) | × 14 (4.330,90)
        self.assertEqual((e["tipo"], e["min"], e["max"]), ("bases", 18659.16, 19277.86))

    def test_min_no_supera_max_y_fuente_http(self):
        for g in ("A1", "A2", "C1", "C2", "AP", "A"):
            e = self.calc(reg(g=g))
            self.assertLessEqual(e["min"], e["max"])
            self.assertRegex(e["fuente_url"], r"^https?://")


AVISO_PAGAS = "Las bases no dicen si el complemento se cobra en 12 o 14 pagas"
# Fragmento real de las bases de cido-22627390 (Ajuntament de la Secuita, Administratiu C1).
FRAG_22627390 = ("t de la plantilla com a personal laboral fix. Retribucions: Complement de destí: nivell 22 "
                 "Complement específic: 565,94€ / mensual Incompatibilitats: El lloc està subjecte al règim "
                 "general d'incompatibilitats")
REG_22627390 = {"id": "cido-22627390", "t": "1 plaça d'Administratiu", "e": "Ajuntament de la Secuita",
                "te": "ayuntamiento", "v": "laboral", "g": "C1"}
URL_22627390 = "https://www.dipta.cat/bopt/web/anunci/descarrega-pdf/367395"


class TestJB1PagasDelCE(unittest.TestCase):
    """J-B1: CE «mensual» cuyas bases no dicen el número de pagas y sin bruto publicado que lo
    confirme → rango: mínimo con CE × 12 y máximo con CE × 14 (sueldo, CD y extras no cambian)."""

    @classmethod
    def setUpClass(cls):
        cls.t = sl.cargar_tablas(TABLAS)
        cls.ref = sl.referencias_tabla(cls.t)

    def calc(self, r, ex):
        return sl.calcular_plaza(r, ex, self.t, {})

    def ex_real(self, texto=FRAG_22627390):
        ex = sl.extraer(texto, REG_22627390["t"], "C1", self.ref)
        ex["url"] = URL_22627390
        return ex

    def test_caso_real_cido_22627390_es_rango_12_14_pagas(self):
        ex = self.ex_real()
        self.assertEqual((ex["cd"], ex["ce"]), ([22], [[565.94, "mensual", False]]))
        self.assertEqual(ex["ce_pagas"], [])
        e = self.calc(REG_22627390, ex)
        # 10.807,56 + 1.556,84 + 8.928,22 + 565,94 × 12 (6.791,28) | × 14 (7.923,16)
        self.assertEqual((e["tipo"], e["min"], e["max"]), ("bases", 28083.9, 29215.78))
        self.assertNotIn("incompleto", e)
        self.assertIn(AVISO_PAGAS, e["avisos"])

    def test_el_desglose_no_presenta_el_ce_como_cifra_cerrada(self):
        e = self.calc(REG_22627390, self.ex_real())
        d = e["desglose"]
        self.assertNotIn("ce", d)
        self.assertEqual((d["ce_min"], d["ce_max"]), (6791.28, 7923.16))
        self.assertEqual((d["sueldo"], d["extras"], d["cd"]), (10807.56, 1556.84, 8928.22))
        self.assertIsNone(e["ce_anual"])  # ni en la CSV como cifra única

    def test_si_las_bases_dicen_14_pagas_la_cifra_es_cerrada(self):
        for texto in ("Complement específic: 565,94 € mensuals, distribuïts en 14 pagues.",
                      "Complemento específico: 565,94 euros mensuales en catorce pagas."):
            ex = self.ex_real("Complement de destí: nivell 22. " + texto)
            self.assertEqual(ex["ce_pagas"], [14], texto)
            e = self.calc(REG_22627390, ex)
            self.assertEqual((e["min"], e["max"]), (29215.78, 29215.78), texto)
            self.assertEqual(e["desglose"]["ce"], 7923.16)
            self.assertNotIn(AVISO_PAGAS, e["avisos"])

    def test_si_las_bases_dicen_12_pagas_se_multiplica_por_12(self):
        ex = self.ex_real("Complement de destí: nivell 22. Complement específic: 565,94 € mensuals "
                          "(12 pagues).")
        self.assertEqual(ex["ce_pagas"], [12])
        e = self.calc(REG_22627390, ex)
        self.assertEqual((e["min"], e["max"]), (28083.9, 28083.9))
        self.assertEqual(e["desglose"]["ce"], 6791.28)

    def test_ce_anual_no_cambia(self):
        ex = sl.extraccion_vacia(url="https://boe.es/x")
        ex.update(cd=[21], ce=[[8359.44, "anual", False]])
        e = self.calc(reg(g="A1", te="estado", e="Ministerio de Defensa"), ex)
        self.assertEqual((e["min"], e["max"]), (35007.96, 35007.96))
        self.assertNotIn(AVISO_PAGAS, e["avisos"])

    def test_control_tarrega_cifra_cerrada_por_el_bruto_publicado(self):
        # cido-20881923: el bruto de sus bases (19.277,86) confirma las 14 pagas.
        from test_sueldos_extractor import cargar_muestra
        caso = next(c for c in cargar_muestra() if c["id"] == "20881923")
        ex = sl.extraer(caso["texto"], caso["titulo"], caso["grupo"], self.ref)
        ex["url"] = "https://ebop.diputaciolleida.cat/aplicacions/bop/bopV1/fitxers/pdf/2026/238/2026238010439.pdf"
        r = {"id": "cido-20881923", "t": caso["titulo"], "e": "Ajuntament de Tàrrega", "te": "ayuntamiento",
             "v": "laboral", "g": "AP"}
        e = self.calc(r, ex)
        self.assertEqual((e["tipo"], e["min"], e["max"]), ("bases", 19277.86, 19277.86))
        self.assertEqual(e["desglose"]["ce"], 4330.9)
        self.assertNotIn(AVISO_PAGAS, e["avisos"])


# Texto real (pdftotext -layout) de las bases de cido-22722551 (CPNL, dos plazas de dos jornadas).
TEXTO_22722551 = """S’ofereixen dues places de Tècnic/a de prevenció de riscos laborals, amb les
dedicacions horàries següents:

   •     Una plaça de 37,5 hores setmanals.
   •     Una plaça de 25 hores setmanals.

Tipus de contracte i retribucions
   •     Contracte temporal d'interinitat per plaça vacant fins a la provisió amb caràcter
         definitiu.
   •     Retribució bruta anual: 38.658,26 € ( jornada 37,5 h)
                                 25.772,17 € ( jornada 25 h)

                                                                                           1
Perfil sol·licitat
  Titulació requerida:
la candidatura a la plaça de 37,5 hores setmanals o a la de 25 hores setmanals.
"""
REG_22722551 = {"id": "cido-22722551", "t": "2 places de Tècnic de prevenció de riscos laborals",
                "e": "Consorci per a la Normalització Lingüística (CNL)", "te": "generalitat",
                "v": "laboral_temporal", "g": "A1"}
URL_22722551 = ("https://www.cpnl.cat/media/upload/arxius/rh/"
                "T%C3%A8cnic%20de%20prevenci%C3%B3%20de%20riscos%20laborals.pdf")


class TestJB2DosImportesConSuJornada(unittest.TestCase):
    """J-B2: «38.658,26 € (jornada 37,5 h) 25.772,17 € (jornada 25 h)»: cada importe con su
    jornada; nunca un importe con la jornada de otro."""

    @classmethod
    def setUpClass(cls):
        cls.t = sl.cargar_tablas(TABLAS)
        cls.ref = sl.referencias_tabla(cls.t)

    def ex(self, texto=TEXTO_22722551):
        ex = sl.extraer(texto, REG_22722551["t"], "A1", self.ref)
        ex["url"] = URL_22722551
        return ex

    def test_el_extractor_capta_los_dos_importes_y_su_jornada(self):
        ex = self.ex()
        self.assertEqual(ex["bruto"], [25772.17, 38658.26])
        self.assertTrue(ex["jornadas"])
        self.assertEqual(ex["brutos_jornada"], [[38658.26, "37,5 h/setmana"], [25772.17, "25 h/setmana"]])

    def test_se_publican_los_dos_importes_cada_uno_con_su_jornada(self):
        e = sl.calcular_plaza(REG_22722551, self.ex(), self.t, {})
        self.assertEqual((e["tipo"], e["min"], e["max"]), ("bases", 25772.17, 38658.26))
        self.assertEqual(e["desglose"]["jornadas"], [{"jornada": "37,5 h/setmana", "bruto": 38658.26},
                                                     {"jornada": "25 h/setmana", "bruto": 25772.17}])
        # la cifra que usan el filtro y el orden (el máximo) es la de 37,5 h: no se marca como 25 h
        self.assertNotIn("jornada", e["desglose"])
        self.assertFalse([a for a in e["avisos"] if a.startswith("jornada parcial")], e["avisos"])

    def test_si_las_dos_jornadas_son_parciales_la_del_maximo_va_junto_a_la_cifra(self):
        texto = TEXTO_22722551.replace("37,5 h)", "30 h)").replace("37,5 hores", "30 hores")
        e = sl.calcular_plaza(REG_22722551, self.ex(texto), self.t, {})
        self.assertEqual(e["desglose"]["jornada"], "30 h/setmana")
        self.assertEqual(e["desglose"]["jornadas"][0], {"jornada": "30 h/setmana", "bruto": 38658.26})

    def test_sin_asociacion_coherente_varios_importes(self):
        # más sueldo con menos horas: no se puede asociar sin duda → «Varios importes»
        texto = TEXTO_22722551.replace("( jornada 37,5 h)", "( jornada 2X h)") \
            .replace("( jornada 25 h)", "( jornada 37,5 h)").replace("( jornada 2X h)", "( jornada 25 h)")
        ex = self.ex(texto)
        self.assertEqual(ex["brutos_jornada"], [])
        e = sl.calcular_plaza(REG_22722551, ex, self.t, {})
        self.assertEqual((e["tipo"], e["min"], e["max"]), ("sin_dato", None, None))
        self.assertIn("Varios importes: consulta las bases", e["avisos"])

    def test_otras_dos_jornadas_sin_par_importe_jornada_no_cambian(self):
        # «… o 46.776,44 € per a una jornada de 35 hores» (cido-22545383): rango como antes
        ex = sl.extraccion_vacia(url="https://x.cat/b.pdf")
        ex.update(bruto=[46776.44, 50193.5], jornadas=True)
        e = sl.calcular_plaza(reg(g="A1"), ex, self.t, {})
        self.assertEqual((e["tipo"], e["min"], e["max"]), ("bases", 46776.44, 50193.5))
        self.assertNotIn("jornadas", e["desglose"])

    def test_la_cache_conserva_los_pares(self):
        import build_sueldos as bs
        ex = self.ex()
        cand = {"id_doc": "22719977", "fecha": "2026-12-24"}
        e = bs.entrada_cache(cand, URL_22722551, "pdf", "0" * 64, TEXTO_22722551, ex, "2026-12-29")
        self.assertEqual(bs.extraccion_de_cache(e)["brutos_jornada"], ex["brutos_jornada"])


if __name__ == "__main__":
    unittest.main()
