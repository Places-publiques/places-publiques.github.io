"""build_sueldos.py: contrato del JSON, determinismo, guardarraíl, SQLite y caché por id.

Sin red real: la descarga se simula con un ``fetch`` inyectado.
"""

import csv
import json
import shutil
import socket
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import build_sueldos as bs  # noqa: E402
import sueldos_lib as sl  # noqa: E402

PLAZAS = [
    {"id": "cido-100", "t": "1 plaça d'Auxiliar administratiu", "e": "Ajuntament de Prova", "te": "ayuntamiento",
     "g": "C1", "v": "funcionario_carrera"},
    {"id": "cido-101", "t": "1 plaça de Tècnic superior", "e": "Generalitat de Catalunya - Departament de Prova",
     "te": "generalitat", "g": "A1", "v": "funcionario_interino"},
    {"id": "cido-102", "t": "Borsa d'Agent", "e": "Ajuntament de Prova", "te": "ayuntamiento", "g": "C2",
     "v": "funcionario_interino"},
    {"id": "cido-103", "t": "Beques", "e": "Fundació <b>Prova</b>", "te": "otros"},
    {"id": "cido-104", "t": "1 plaça de Tècnic mitjà", "e": "Generalitat de Catalunya - Departament de Prova",
     "te": "generalitat", "g": "A2", "v": "funcionario_interino"},
    {"id": "cido-105", "t": "1 plaça de Metge", "e": "Ministeri de Prova", "te": "estado", "g": "A",
     "v": "funcionario_carrera", "u": "https://cido.diba.cat/oposicions/105"},
    {"id": "cido-106", "t": "1 plaça d'Arquitecte", "e": "Ajuntament de Prova", "te": "ayuntamiento", "g": "A1",
     "v": "laboral"},
    {"id": "cido-107", "t": "1 plaça d'Arquitecte", "e": "Ajuntament de Prova", "te": "ayuntamiento", "g": "A",
     "v": "funcionario_carrera"},
]


def doc(i, fecha="2026-12-01"):
    return [{"id_doc": f"d{i}", "fase": "Bases específiques", "fecha": fecha, "pdf": f"https://bop.example.cat/{i}.pdf"}]


DOCS = {"cido-100": doc(100), "cido-101": doc(101), "cido-104": doc(104), "cido-106": doc(106)}


def entrada(i, **valores):
    ex = sl.extraccion_vacia()
    ex.update(valores)
    return bs.entrada_cache(doc(i)[0], f"https://bop.example.cat/{i}.pdf", "pdf", "0" * 64, "texto", ex,
                            "2026-12-02")


CACHE = {"cido-100": entrada(100, bruto=[25000.0]), "cido-101": entrada(101, cd=[22]),
         "cido-104": entrada(104, codigos_lloc=["X123"]), "cido-106": entrada(106)}

RLT_CSV = ('"codi","nom_lloc","departament","unitat_directiva","localitat","grup","nivell",'
           '"complement_espec_fic","cossos"\n'
           '"X123","Tècnic/a mitjà/ana","Departament de Prova","SG","Barcelona","B","20","9000.00","Cos de gestió"\n'
           '"X124","Cap de secció","Departament de Prova","SG","Girona","A","26","20000","Cos superior"\n'
           '"X124","Cap de secció","Departament de Prova","SG","Girona","A","27","20000","Cos superior"\n'
           '"X125","Auxiliar","Departament de Prova","SG","Lleida","CD","14","5000","Cos auxiliar"\n')


class FetchFalso:
    """fetch inyectable: responde según un dict url → (status, cabeceras, bytes) o lanza."""

    def __init__(self, respuestas=None, error=None):
        self.respuestas = respuestas or {}
        self.error = error
        self.llamadas = []

    def __call__(self, url, timeout, max_bytes):
        self.llamadas.append(url)
        if self.error:
            raise self.error
        status, cab, datos = self.respuestas.get(url, (404, {}, b""))
        return status, cab, datos, url


class Reloj:
    def __init__(self):
        self.t = 0.0
        self.esperas = []

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.esperas.append(round(s, 3))
        self.t += s


def descargador(fetch):
    r = Reloj()
    return bs.Descargador(fetch=fetch, dormir=r.dormir, reloj=r), r


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self.tmp.name)
        shutil.copytree(RAIZ / "data-src" / "tablas", self.raiz / "data-src" / "tablas")
        self.rutas = bs.Rutas(self.raiz)
        self.escribir_json(self.rutas.plazas, {"esquema": 1, "plazas": PLAZAS})
        self.escribir_json(self.rutas.meta_plazas, {"generado": "2026-12-29T05:20:00+00:00"})
        self.escribir_json(self.rutas.docs, {"esquema": 1, "docs": DOCS})
        self.rutas.cache_json.parent.mkdir(parents=True, exist_ok=True)
        self.rutas.cache_json.write_text(bs.serializar_cache(dict(CACHE)), encoding="utf-8")
        rlt = self.rutas.cache_dir / "rlt" / "cywt-i78c.csv"
        rlt.parent.mkdir(parents=True)
        rlt.write_text(RLT_CSV, encoding="utf-8")
        self.logs = []

    def tearDown(self):
        self.tmp.cleanup()

    def escribir_json(self, ruta, obj):
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")

    def log(self, *a, **k):
        self.logs.append(" ".join(str(x) for x in a))

    def ejecutar(self, **kw):
        kw.setdefault("sin_red", True)
        kw.setdefault("desc", descargador(FetchFalso(error=AssertionError("sin red en los tests")))[0])
        kw.setdefault("pdftotext", lambda ruta: "")
        kw.setdefault("hoy", lambda: "2026-12-29")
        return bs.ejecutar(self.rutas, log=self.log, **kw)

    def sueldos(self):
        return json.loads((self.rutas.salida / "sueldos.json").read_text(encoding="utf-8"))

    def salidas(self):
        d = self.rutas.salida
        rutas = [d / "sueldos.json", d / "sueldos-tablas.json"] + sorted((d / "sueldos").glob("*.csv"))
        return {p.relative_to(d).as_posix(): p.read_bytes() for p in rutas}


class TestContrato(Base):
    def test_tipos_y_reglas(self):
        self.assertEqual(self.ejecutar(), 0, self.logs)
        p = self.sueldos()["p"]
        self.assertEqual(p["cido-100"]["tipo"], "bases")
        self.assertEqual((p["cido-100"]["min"], p["cido-100"]["max"]), (25000.0, 25000.0))
        self.assertEqual(p["cido-100"]["fuente_url"], "https://bop.example.cat/100.pdf")
        self.assertEqual(p["cido-101"]["tipo"], "tabla")
        self.assertIn("CE no publicado", p["cido-101"]["avisos"])
        self.assertIs(p["cido-101"]["incompleto"], True)
        self.assertIsNone(p["cido-101"]["max"])
        self.assertIsNone(p["cido-101"]["desglose"]["ce"])
        self.assertEqual(p["cido-102"]["tipo"], "estimacion")
        self.assertNotIn("cido-103", p)
        self.assertEqual(p["cido-104"]["tipo"], "rpt")
        self.assertEqual(p["cido-104"]["min"],
                         float(sl.bruto_anual("14394.24", "874.83", "6600.12", "9000")))
        # Estado sin nivel en las bases: sin cifra, enlace a la ficha
        self.assertEqual(p["cido-105"], {"tipo": "sin_dato", "min": None, "max": None,
                                         "fuente_url": "https://cido.diba.cat/oposicions/105",
                                         "avisos": p["cido-105"]["avisos"]})
        # laboral de un ayuntamiento con bases sin cifras: sin cifra, enlace a las bases
        self.assertEqual(p["cido-106"]["tipo"], "sin_dato")
        self.assertEqual(p["cido-106"]["fuente_url"], "https://bop.example.cat/106.pdf")
        self.assertIn("grupo sin precisar", p["cido-107"]["avisos"])
        self.assertEqual(p["cido-107"]["tipo"], "estimacion")

    def test_contrato_del_json(self):
        self.ejecutar()
        d = self.sueldos()
        self.validar_contrato(d, {r["id"] for r in PLAZAS})
        m = d["meta"]
        self.assertEqual(m["anio_tablas"], 2026)
        self.assertEqual(m["conteo_por_tipo"], {"bases": 1, "rpt": 1, "tabla": 1, "estimacion": 2, "sin_dato": 2,
                                                "sin_sueldo": 1})
        self.assertEqual((m["n_con_sueldo"], m["n_sin_dato"]), (5, 2))
        self.assertEqual(m["trienio_anual"]["A1"], 706.6)
        self.assertFalse(m["parcial"])
        self.assertTrue(all(sl.es_url_http(f["url"]) for f in m["fuentes"]))

    def validar_contrato(self, d, ids):
        if ids is not None:
            self.assertLessEqual(set(d["p"]), ids)
        for i, e in d["p"].items():
            self.assertIn(e["tipo"], sl.TIPOS + ("sin_dato",), i)
            self.assertRegex(e["fuente_url"], r"^https?://\S+$", i)
            if e["tipo"] == "sin_dato":
                self.assertIsNone(e["min"], i)
                self.assertIsNone(e["max"], i)
                continue
            self.assertGreater(e["min"], 0, i)
            if e["max"] is not None:
                self.assertLessEqual(e["min"], e["max"], i)
            else:
                self.assertTrue(e.get("incompleto"), i)
            self.assertLessEqual(set(e), {"min", "max", "tipo", "desglose", "fuente_url", "avisos", "incompleto",
                                          "extraccion_dudosa"}, i)

    def test_json_publicado_cumple_el_contrato(self):
        real = RAIZ / "site" / "data" / "sueldos.json"
        if not real.exists():
            self.skipTest("todavía no hay sueldos.json publicado")
        d = json.loads(real.read_text(encoding="utf-8"))
        # Sin exigir ids ⊆ plazas.json: si un día falla el job de sueldos, sueldos.json va por detrás
        # de las convocatorias y la web lo tolera. Este test corre antes de descargar el CIDO en el
        # workflow diario y no debe bloquear las convocatorias. La construcción sí lo garantiza
        # (test_contrato_del_json, con la salida recién generada).
        self.validar_contrato(d, None)

    def test_contrato_publicado_no_depende_de_que_coincidan_los_ids(self):
        d = {"p": {"cido-999999999": {"tipo": "sin_dato", "min": None, "max": None,
                                      "fuente_url": "https://cido.diba.cat/oposicions/999999999"}}}
        self.validar_contrato(d, None)
        with self.assertRaises(AssertionError):
            self.validar_contrato(d, {"cido-1"})

    def test_tablas_web(self):
        self.ejecutar()
        t = json.loads((self.rutas.salida / "sueldos-tablas.json").read_text(encoding="utf-8"))
        self.assertEqual([s["subgrupo"] for s in t["subgrupos"]], list(sl.SUBGRUPOS))
        self.assertEqual(len(t["niveles_cd"]), 30)
        self.assertTrue(any(r["bruto"] == 80325.64 for r in t["taula_general"]))
        ente = next(e for e in t["entes"] if e["ente"] == "Ajuntament de Prova")
        self.assertEqual((ente["n"], ente["n_con_sueldo"], ente["n_sin_dato"]), (4, 3, 1))
        self.assertEqual(ente["tipos"], {"bases": 1, "estimacion": 2, "sin_dato": 1})
        self.assertEqual(ente["fuente_url"], "https://bop.example.cat/100.pdf")
        for seccion in ("subgrupos", "niveles_cd", "taula_general", "laborales_vi_conveni", "mossos", "entes"):
            for fila in t[seccion]:
                if "rango" in fila or seccion != "entes":
                    self.assertRegex(fila["fuente_url"], r"^https?://", seccion)
        self.assertLess((self.rutas.salida / "sueldos-tablas.json").stat().st_size, 400_000)

    def test_csv_por_tabla(self):
        self.ejecutar()
        for tabla, cols in bs.COLUMNAS.items():
            with open(self.rutas.dir_csv / f"{tabla}.csv", encoding="utf-8", newline="") as f:
                filas = list(csv.reader(f))
            self.assertEqual(filas[0], cols, tabla)
        texto = (self.rutas.dir_csv / "convocatorias_sueldo.csv").read_bytes()
        self.assertNotIn(b"\r\n", texto)
        with open(self.rutas.dir_csv / "puestos_rpt.csv", encoding="utf-8", newline="") as f:
            codigos = [r["codigo"] for r in csv.DictReader(f)]
        self.assertEqual(codigos, ["X123", "X125"])  # X124 ambiguo: descartado

    def test_extraccion_dudosa_segun_la_medicion_del_holdout(self):
        # sin medición fuera de muestra no se certifica el extractor: las cifras de bases se marcan
        self.assertEqual(self.ejecutar(), 0)
        d = self.sueldos()
        self.assertIs(d["p"]["cido-100"]["extraccion_dudosa"], True)
        self.assertNotIn("extraccion_dudosa", d["p"]["cido-104"])  # rpt: no sale del extractor de cifras
        self.assertIsNone(d["meta"]["medicion_extractor"])
        self.assertTrue(d["meta"]["extraccion_dudosa"])
        # con precisión ≥ 90 % en CE y bruto, no
        buena = {"muestra": "holdout", "n_etiquetadas": 10, "campos": {
            c: {"vp": 9, "fp": 0, "fn": 1, "ambiguos": 0, "precision": 1.0, "recall": 0.9}
            for c in ("cd", "ce", "bruto")}}
        self.escribir_json(self.rutas.medicion, buena)
        self.assertEqual(self.ejecutar(), 0)
        d = self.sueldos()
        self.assertNotIn("extraccion_dudosa", d["p"]["cido-100"])
        self.assertEqual(d["meta"]["medicion_extractor"]["campos"]["bruto"]["precision"], 1.0)
        self.assertFalse(d["meta"]["extraccion_dudosa"])

    def test_tasa_del_cruce_rpt_en_meta(self):
        plazas = PLAZAS + [
            # código que no está en la RLT y título idéntico a la denominación de X123: no cruza
            {"id": "cido-108", "t": "Tècnic/a mitjà/ana", "e": "Generalitat de Catalunya - Departament de Prova",
             "te": "generalitat", "g": "A2", "v": "funcionario_interino"},
            {"id": "cido-109", "t": "1 plaça", "e": "Generalitat de Catalunya - Departament de Prova",
             "te": "generalitat", "g": "C1", "v": "funcionario_interino"}]
        self.escribir_json(self.rutas.plazas, {"esquema": 1, "plazas": plazas})
        self.escribir_json(self.rutas.docs, {"esquema": 1, "docs": dict(DOCS, **{"cido-108": doc(108)})})
        cache = dict(CACHE, **{"cido-108": entrada(108, codigos_lloc=["Z999"])})
        self.rutas.cache_json.write_text(bs.serializar_cache(cache), encoding="utf-8")
        self.assertEqual(self.ejecutar(), 0)
        d = self.sueldos()
        self.assertNotEqual(d["p"]["cido-108"]["tipo"], "rpt")
        self.assertEqual(d["meta"]["cruce_rpt"], {
            "convocatorias_generalitat": 4, "con_bases": 3, "con_codigo": 2, "cruce_unico": 1, "aceptadas": 1,
            "metodo": "solo por código de puesto (sin coincidencia por nombre)"})

    def test_avisa_de_departamentos_fuera_de_la_lista_del_vi_conveni(self):
        plazas = PLAZAS + [{"id": "cido-9", "e": "Generalitat de Catalunya - Departament de Recerca i Universitats",
                            "te": "generalitat"},
                           {"id": "cido-8", "e": "Generalitat de Catalunya - Departament de Salut", "te": "generalitat"}]
        self.assertEqual(bs.departamentos_fuera_de_lista(plazas, {"Generalitat de Catalunya - Departament de Salut"}),
                         ["Generalitat de Catalunya - Departament de Prova",
                          "Generalitat de Catalunya - Departament de Recerca i Universitats"])
        self.ejecutar()
        self.assertTrue(any("VI Conveni" in x and "Departament de Prova" in x for x in self.logs))

    def test_anio_siguiente_sin_tablas_avisa(self):
        self.escribir_json(self.rutas.meta_plazas, {"generado": "2027-01-04T05:20:00+00:00"})
        self.assertEqual(self.ejecutar(), 0)
        m = self.sueldos()["meta"]
        self.assertEqual(m["etiqueta_tablas"], "tablas 2026")
        self.assertIn("2027", m["aviso_tablas"])
        self.assertTrue(any("AVISO" in x for x in self.logs))


class TestDeterminismo(Base):
    def test_dos_ejecuciones_mismos_bytes(self):
        self.ejecutar()
        primera = self.salidas()
        cache = self.rutas.cache_json.read_bytes()
        self.ejecutar()
        self.assertEqual(self.salidas(), primera)
        self.assertEqual(self.rutas.cache_json.read_bytes(), cache)
        self.assertGreaterEqual(len(primera), 9)

    def test_desde_cero_en_otro_directorio_mismos_bytes(self):
        self.ejecutar()
        primera = self.salidas()
        otro = Base("run")
        otro.setUp()
        try:
            otro.ejecutar()
            self.assertEqual(otro.salidas(), primera)
        finally:
            otro.tearDown()


class TestGuardarrail(Base):
    def test_sin_tabla_general_no_toca_nada(self):
        self.ejecutar()
        antes = self.salidas()
        (self.rutas.tablas / "estado_2026_sueldo_trienios.csv").unlink()
        self.assertEqual(self.ejecutar(), 3)
        self.assertEqual(self.salidas(), antes)
        self.assertTrue(any("guardarraíl" in x for x in self.logs))

    def test_sin_tablas_en_la_primera_ejecucion_no_escribe(self):
        (self.rutas.tablas / "gencat_funcionaris_2026_ce.csv").unlink()
        self.assertEqual(self.ejecutar(), 3)
        self.assertFalse((self.rutas.salida / "sueldos.json").exists())

    def test_caida_de_mas_del_50_por_ciento(self):
        self.ejecutar()
        antes = self.salidas()
        cache = dict(CACHE)
        del cache["cido-100"], cache["cido-104"]
        self.rutas.cache_json.write_text(bs.serializar_cache(cache), encoding="utf-8")
        self.assertEqual(self.ejecutar(), 3)
        self.assertEqual(self.salidas(), antes)

    def test_caida_menor_pasa(self):
        self.ejecutar()
        cache = dict(CACHE)
        del cache["cido-104"]
        self.rutas.cache_json.write_text(bs.serializar_cache(cache), encoding="utf-8")
        self.assertEqual(self.ejecutar(), 0)


class TestSqlite(Base):
    def test_sqlite_desde_csv(self):
        self.ejecutar()
        destino = self.raiz / "site" / "data" / "sueldos.sqlite"
        conteos = bs.construir_sqlite(self.rutas.dir_csv, destino)
        con = sqlite3.connect(destino)
        try:
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])
            for tabla in bs.COLUMNAS:
                with open(self.rutas.dir_csv / f"{tabla}.csv", encoding="utf-8", newline="") as f:
                    n = sum(1 for _ in csv.reader(f)) - 1
                self.assertEqual(con.execute(f"SELECT count(*) FROM {tabla}").fetchone()[0], n, tabla)
                self.assertEqual(conteos[tabla], n)
            fila = con.execute("SELECT tipo, bruto_min_eur, fuente_url FROM convocatorias_sueldo "
                               "WHERE id_cido='cido-100'").fetchone()
            self.assertEqual(fila, ("bases", 25000.0, "https://bop.example.cat/100.pdf"))
            fila = con.execute("SELECT tipo, bruto_min_eur, bruto_max_eur FROM convocatorias_sueldo "
                               "WHERE id_cido='cido-106'").fetchone()
            self.assertEqual(fila, ("sin_dato", None, None))
            fila = con.execute("SELECT tipo, bruto_max_eur, incompleto FROM convocatorias_sueldo "
                               "WHERE id_cido='cido-101'").fetchone()
            self.assertEqual(fila, ("tabla", None, 1))
            with self.assertRaises(sqlite3.IntegrityError):  # solo sin_dato admite el mínimo vacío
                con.execute("INSERT INTO convocatorias_sueldo (id_cido, bruto_min_eur, bruto_max_eur, tipo, "
                            "desglose_json, fuente_ids, fuente_url, anio_tablas, fecha_calculo) "
                            "VALUES ('y', NULL, NULL, 'bases', '{}', '[]', 'https://a', 2026, '2026-12-29')")
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("INSERT INTO convocatorias_sueldo (id_cido, bruto_min_eur, bruto_max_eur, tipo, "
                            "desglose_json, fuente_ids, fuente_url, anio_tablas, fecha_calculo) "
                            "VALUES ('x', 1, 2, 'inventado', '{}', '[]', 'https://a', 2026, '2026-12-29')")
        finally:
            con.close()
        self.assertEqual([p.name for p in destino.parent.glob(".sueldos-*")], [])

    def test_un_fallo_no_deja_el_temporal(self):
        # mJ5: si la SQLite falla a medias, se borra site/data/.sueldos-*.sqlite y se relanza el error
        self.ejecutar()
        destino = self.raiz / "site" / "data" / "sueldos.sqlite"
        csv_conv = self.rutas.dir_csv / "convocatorias_sueldo.csv"
        lineas = csv_conv.read_text(encoding="utf-8").splitlines(keepends=True)
        csv_conv.write_text(lineas[0] + lineas[1] + lineas[1], encoding="utf-8")  # clave repetida
        with self.assertRaises(sqlite3.IntegrityError):
            bs.construir_sqlite(self.rutas.dir_csv, destino)
        self.assertEqual([p.name for p in destino.parent.glob(".sueldos-*")], [])
        self.assertFalse(destino.exists())
        # columnas inesperadas (fallo antes de insertar): tampoco queda el temporal
        csv_conv.write_text("otra,cabecera\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            bs.construir_sqlite(self.rutas.dir_csv, destino)
        self.assertEqual([p.name for p in destino.parent.glob(".sueldos-*")], [])


class TestCachePorId(Base):
    def test_segunda_ejecucion_con_red_caida_no_descarga(self):
        fetch = FetchFalso(error=OSError("red caída"))
        desc, _ = descargador(fetch)
        self.assertEqual(self.ejecutar(sin_red=False, desc=desc), 0)
        self.assertEqual(fetch.llamadas, [])
        self.assertEqual(self.sueldos()["p"]["cido-100"]["tipo"], "bases")

    def test_descarga_nueva_y_reutiliza(self):
        docs = dict(DOCS, **{"cido-102": doc(102)})
        self.escribir_json(self.rutas.docs, {"esquema": 1, "docs": docs})
        html = "<html><body><p>Retribució bruta anual: 21.500,00 €</p></body></html>".encode()
        fetch = FetchFalso({"https://bop.example.cat/102.pdf": (200, {"content-type": "text/html"}, html)})
        desc, _ = descargador(fetch)
        self.assertEqual(self.ejecutar(sin_red=False, desc=desc), 0)
        self.assertEqual(fetch.llamadas, ["https://bop.example.cat/102.pdf"])
        e = self.sueldos()["p"]["cido-102"]
        self.assertEqual((e["tipo"], e["min"]), ("bases", 21500.0))
        cache = bs.leer_cache(self.rutas.cache_json)
        self.assertEqual(cache["cido-102"]["id_doc"], "d102")
        self.assertEqual(len(cache["cido-102"]["sha256"]), 64)
        self.assertLessEqual(len(cache["cido-102"]["fragmento"]), 300)
        fetch2 = FetchFalso(error=OSError("red caída"))
        self.assertEqual(self.ejecutar(sin_red=False, desc=descargador(fetch2)[0]), 0)
        self.assertEqual(fetch2.llamadas, [])

    def test_la_jornada_se_guarda_en_la_cache_y_llega_al_json(self):
        cache = dict(CACHE, **{"cido-100": entrada(100, bruto=[12500.0], jornada="50 %")})
        self.rutas.cache_json.write_text(bs.serializar_cache(cache), encoding="utf-8")
        self.assertEqual(self.ejecutar(), 0)
        self.assertEqual(self.sueldos()["p"]["cido-100"]["desglose"]["jornada"], "50 %")
        self.assertEqual(bs.leer_cache(self.rutas.cache_json)["cido-100"]["valores"]["jornada"], "50 %")

    def test_el_ce_en_puntos_se_guarda_en_la_cache_y_llega_al_json(self):
        # m1: el CE en puntos no se convierte a euros; la caché lo conserva y el desglose lo dice.
        cache = dict(CACHE, **{"cido-101": entrada(101, cd=[22], ce_puntos=[608.0])})
        self.rutas.cache_json.write_text(bs.serializar_cache(cache), encoding="utf-8")
        self.assertEqual(self.ejecutar(), 0)
        e = self.sueldos()["p"]["cido-101"]
        self.assertEqual((e["tipo"], e["desglose"]["ce_puntos"]), ("tabla", 608.0))
        self.assertIn("CE en puntos, no convertido", e["avisos"])
        self.assertEqual(bs.leer_cache(self.rutas.cache_json)["cido-101"]["valores"]["ce_puntos"], [608.0])

    def test_error_se_reintenta_una_vez_y_luego_se_deja(self):
        docs = dict(DOCS, **{"cido-102": doc(102)})
        self.escribir_json(self.rutas.docs, {"esquema": 1, "docs": docs})
        llamadas = []
        for _ in range(3):
            fetch = FetchFalso({"https://bop.example.cat/102.pdf": (404, {}, b"")})
            self.assertEqual(self.ejecutar(sin_red=False, desc=descargador(fetch)[0]), 0)
            llamadas.append(len(fetch.llamadas))
        self.assertEqual(llamadas, [1, 1, 0])
        self.assertEqual(bs.leer_cache(self.rutas.cache_json)["cido-102"]["estado"], "error")
        self.assertEqual(self.sueldos()["p"]["cido-102"]["tipo"], "estimacion")

    def test_limite_y_parcial(self):
        docs = dict(DOCS, **{"cido-102": doc(102), "cido-105": doc(105)})
        self.escribir_json(self.rutas.docs, {"esquema": 1, "docs": docs})
        fetch = FetchFalso()
        self.assertEqual(self.ejecutar(sin_red=False, desc=descargador(fetch)[0], limite=1), 0)
        self.assertEqual(fetch.llamadas, ["https://bop.example.cat/105.pdf"] * 1)  # el más reciente primero
        self.assertTrue(self.sueldos()["meta"]["parcial"])

    def test_caché_obtenida_con_el_segundo_candidato_es_vigente(self):
        # el primer documento falló y la caché guarda el segundo: no hay que volver a descargar
        segundo = {"id_doc": "d106b", "fase": "Bases", "fecha": "2026-12-01", "pdf": "https://bop.example.cat/106b.pdf"}
        self.escribir_json(self.rutas.docs, {"esquema": 1, "docs": dict(DOCS, **{"cido-106": doc(106) + [segundo]})})
        e = bs.entrada_cache(segundo, segundo["pdf"], "pdf", "0" * 64, "texto", sl.extraccion_vacia(), "2026-12-02")
        cache = dict(CACHE, **{"cido-106": e})
        self.rutas.cache_json.write_text(bs.serializar_cache(cache), encoding="utf-8")
        fetch = FetchFalso(error=OSError("red caída"))
        self.assertEqual(self.ejecutar(sin_red=False, desc=descargador(fetch)[0]), 0)
        self.assertEqual(fetch.llamadas, [])
        self.assertFalse(self.sueldos()["meta"]["parcial"])
        # y con una versión nueva del extractor se reextrae sin red desde el fichero del segundo
        cache["cido-106"] = dict(e, extractor=sl.EXTRACTOR_VERSION - 1)
        self.rutas.cache_json.write_text(bs.serializar_cache(cache), encoding="utf-8")
        pdf = self.rutas.cache_dir / "bases" / "d106b.pdf"
        pdf.parent.mkdir(parents=True)
        pdf.write_bytes(b"%PDF-1.4 falso")
        self.assertEqual(self.ejecutar(pdftotext=lambda ruta: "Retribució bruta anual: 41.000,00 €"), 0)
        self.assertEqual(bs.leer_cache(self.rutas.cache_json)["cido-106"]["extractor"], sl.EXTRACTOR_VERSION)
        self.assertEqual(bs.leer_cache(self.rutas.cache_json)["cido-106"]["id_doc"], "d106b")

    def test_solo_ids_descarga_solo_esas(self):
        docs = dict(DOCS, **{"cido-102": doc(102), "cido-105": doc(105)})
        self.escribir_json(self.rutas.docs, {"esquema": 1, "docs": docs})
        fetch = FetchFalso()
        self.assertEqual(self.ejecutar(sin_red=False, desc=descargador(fetch)[0], solo_ids={"cido-102"}), 0)
        self.assertEqual(fetch.llamadas, ["https://bop.example.cat/102.pdf"])
        self.assertTrue(self.sueldos()["meta"]["parcial"])  # cido-105 queda pendiente
        self.assertEqual(bs.leer_ids("cido-1, cido-2,,"), {"cido-1", "cido-2"})

    def test_sin_red_con_bases_pendientes_es_parcial(self):
        docs = dict(DOCS, **{"cido-102": doc(102)})
        self.escribir_json(self.rutas.docs, {"esquema": 1, "docs": docs})
        self.assertEqual(self.ejecutar(), 0)
        self.assertTrue(self.sueldos()["meta"]["parcial"])
        self.assertTrue(any("caché local" in x for x in self.logs))

    def test_nueva_version_del_extractor_reextrae_sin_red(self):
        cache = dict(CACHE)
        cache["cido-106"] = dict(cache["cido-106"], extractor=sl.EXTRACTOR_VERSION - 1)
        self.rutas.cache_json.write_text(bs.serializar_cache(cache), encoding="utf-8")
        pdf = self.rutas.cache_dir / "bases" / "d106.pdf"
        pdf.parent.mkdir(parents=True)
        pdf.write_bytes(b"%PDF-1.4 falso")
        fetch = FetchFalso(error=OSError("red caída"))
        self.ejecutar(sin_red=False, desc=descargador(fetch)[0],
                      pdftotext=lambda ruta: "Retribució bruta anual: 41.000,00 €")
        self.assertEqual(fetch.llamadas, [])
        self.assertEqual(self.sueldos()["p"]["cido-106"]["min"], 41000.0)
        self.assertEqual(bs.leer_cache(self.rutas.cache_json)["cido-106"]["extractor"], sl.EXTRACTOR_VERSION)


class TestDescargaCortes(unittest.TestCase):
    def test_pausa_de_un_segundo_por_host(self):
        fetch = FetchFalso({"https://a.cat/1": (200, {}, b"x"), "https://a.cat/2": (200, {}, b"y"),
                            "https://b.cat/1": (200, {}, b"z")})
        desc, reloj = descargador(fetch)
        desc.obtener("https://a.cat/1")
        desc.obtener("https://b.cat/1")
        desc.obtener("https://a.cat/2")
        self.assertEqual(reloj.esperas, [1.0])

    def test_429_respeta_retry_after(self):
        respuestas = [(429, {"retry-after": "7"}, b""), (200, {}, b"ok")]

        def fetch(url, timeout, max_bytes):
            s, c, d = respuestas.pop(0)
            return s, c, d, url
        desc, reloj = descargador(fetch)
        self.assertEqual(desc.obtener("https://a.cat/x")[0], b"ok")
        self.assertIn(7.0, reloj.esperas)

    def test_retry_after_acotado(self):
        fetch = FetchFalso({"https://a.cat/x": (503, {"retry-after": "3600"}, b"")})
        desc, reloj = descargador(fetch)
        with self.assertRaises(bs.DescargaError):
            desc.obtener("https://a.cat/x")
        self.assertEqual(len(fetch.llamadas), bs.INTENTOS_HTTP)
        self.assertLessEqual(max(reloj.esperas), bs.MAX_RETRY_AFTER_S)

    def test_404_sin_reintentos_y_errores_de_red_con_espera_creciente(self):
        fetch = FetchFalso({"https://a.cat/x": (404, {}, b"")})
        desc, _ = descargador(fetch)
        with self.assertRaises(bs.DescargaError):
            desc.obtener("https://a.cat/x")
        self.assertEqual(len(fetch.llamadas), 1)
        fetch = FetchFalso(error=TimeoutError())
        desc, reloj = descargador(fetch)
        with self.assertRaises(bs.DescargaError):
            desc.obtener("https://a.cat/y")
        self.assertEqual(reloj.esperas, [2.0, 4.0])

    def test_solo_http(self):
        desc, _ = descargador(FetchFalso())
        for url in ("file:///etc/passwd", "javascript:alert(1)", "ftp://a/b"):
            with self.assertRaises(bs.DescargaError):
                desc.obtener(url)

    def test_html_a_texto_y_enlaces_pdf(self):
        h = (b'<html><script>var x="Retribuci\xc3\xb3 bruta anual: 99.999,00 \xe2\x82\xac"</script>'
             b'<p>Sou <b>base</b></p><a href="/docs/bases.pdf">Bases</a><a href="javascript:x.pdf">x</a></html>')
        self.assertNotIn("99.999", bs.html_a_texto(h))
        self.assertIn("Sou base", bs.html_a_texto(h))
        self.assertEqual(bs.enlaces_pdf(h, "https://seu.example.cat/anunci/1"),
                         ["https://seu.example.cat/docs/bases.pdf"])


def resolvedor(tabla):
    """getaddrinfo falso: host → lista de IP (o excepción)."""
    def resolver(host, puerto, *a, **k):
        ips = tabla.get(host)
        if ips is None:
            raise socket.gaierror("no resuelve")
        return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, puerto))
                for ip in ips]
    return resolver


class RespuestaFalsa:
    def __init__(self, trozos, reloj=None, paso=0.0):
        self.trozos = list(trozos)
        self.reloj = reloj
        self.paso = paso

    def read1(self, n):
        if self.reloj:
            self.reloj.t += self.paso
        return self.trozos.pop(0) if self.trozos else b""


class TestDescargaSegura(unittest.TestCase):
    """Regla 10: solo http(s) hacia hosts públicos, sin IP privadas ni redirecciones a ellas, con
    tope de tamaño y de tiempo; pdftotext con timeout."""

    PUBLICO = staticmethod(resolvedor({
        "bop.example.cat": ["93.184.216.34"], "intranet.example.cat": ["10.1.2.3"],
        "mixto.example.cat": ["93.184.216.34", "127.0.0.1"], "v6.example.cat": ["fd00::1"],
        "localhost": ["127.0.0.1", "::1"]}))

    def test_ip_literales_no_publicas(self):
        for url in ("http://127.0.0.1/x", "http://10.0.0.5/", "http://172.16.3.4/", "http://169.254.169.254/latest",
                    "http://100.64.0.1/", "http://0.0.0.0/", "http://224.0.0.1/", "http://[::1]/", "http://[fe80::1]/",
                    "http://[fd12::1]/", "http://[::ffff:127.0.0.1]/", "https://2130706433/"):
            with self.assertRaises(bs.DescargaError, msg=url):
                bs.comprobar_destino(url, self.PUBLICO)
        bs.comprobar_destino("https://93.184.216.34/bases.pdf", self.PUBLICO)

    def test_resolucion_dns(self):
        bs.comprobar_destino("https://bop.example.cat/a.pdf", self.PUBLICO)
        for url in ("https://intranet.example.cat/a.pdf", "https://mixto.example.cat/a.pdf",
                    "http://v6.example.cat/", "http://localhost:8080/", "https://no-existe.example.cat/"):
            with self.assertRaises(bs.DescargaError, msg=url):
                bs.comprobar_destino(url, self.PUBLICO)

    def test_esquemas_y_urls_raras(self):
        for url in ("file:///etc/passwd", "ftp://bop.example.cat/a", "javascript:alert(1)", "data:text/plain,x",
                    "http:///sin-host", "http://bop.example.cat:99999/", ""):
            with self.assertRaises(bs.DescargaError, msg=url):
                bs.comprobar_destino(url, self.PUBLICO)

    def test_redirecciones_hacia_hosts_no_publicos(self):
        import urllib.request
        h = bs.RedireccionSegura(self.PUBLICO)
        req = urllib.request.Request("https://bop.example.cat/a")
        for destino in ("http://127.0.0.1/admin", "http://intranet.example.cat/", "ftp://bop.example.cat/x",
                        "file:///etc/passwd"):
            with self.assertRaises(bs.DescargaError, msg=destino):
                h.redirect_request(req, None, 302, "Found", {}, destino)
        nuevo = h.redirect_request(req, None, 302, "Found", {}, "https://bop.example.cat/b.pdf")
        self.assertEqual(nuevo.full_url, "https://bop.example.cat/b.pdf")
        self.assertLessEqual(h.max_redirections, 5)

    def test_la_conexion_comprueba_la_ip_real(self):
        # contra el «DNS rebinding»: se verifica la IP del socket ya conectado
        class Sock:
            cerrado = False

            def __init__(self, ip):
                self.ip = ip

            def getpeername(self):
                return (self.ip, 443)

            def close(self):
                self.cerrado = True
        s = Sock("10.0.0.7")
        conectar = bs.conexion_publica(lambda *a, **k: s)
        with self.assertRaises(bs.DescargaError):
            conectar(("bop.example.cat", 443), 5, None)
        self.assertTrue(s.cerrado)
        s = Sock("93.184.216.34")
        self.assertIs(bs.conexion_publica(lambda *a, **k: s)(("bop.example.cat", 443), 5, None), s)

    def test_fetch_real_rechaza_loopback_sin_llegar_a_conectar(self):
        import http.server
        import threading
        peticiones = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                peticiones.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"%PDF-1.4")

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        hilo = threading.Thread(target=srv.serve_forever, daemon=True)
        hilo.start()
        try:
            puerto = srv.server_address[1]
            for url in (f"http://127.0.0.1:{puerto}/bases.pdf", f"http://localhost:{puerto}/bases.pdf"):
                with self.assertRaises(bs.DescargaError, msg=url):
                    bs.fetch_urllib(url, 5, 1000)
            # y aunque el DNS mienta («público»), la IP real del socket lo delata
            with self.assertRaises(bs.DescargaError):
                bs.fetch_urllib(f"http://bop.example.cat:{puerto}/bases.pdf", 5, 1000,
                                resolver=resolvedor({"bop.example.cat": ["93.184.216.34"]}),
                                crear_conexion=lambda addr, *a, **k: socket.create_connection(
                                    ("127.0.0.1", addr[1]), *a, **k))
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(peticiones, [])

    def test_tope_de_tamano(self):
        r = Reloj()
        datos = bs.leer_acotado(RespuestaFalsa([b"a" * 10, b"b" * 10]), 20, 100, r)
        self.assertEqual(len(datos), 20)
        with self.assertRaises(bs.DescargaError):
            bs.leer_acotado(RespuestaFalsa([b"a" * 10, b"b" * 11]), 20, 100, r)

    def test_tope_de_tiempo_total(self):
        r = Reloj()
        lenta = RespuestaFalsa([b"x"] * 50, reloj=r, paso=10.0)  # goteo: cada trozo llega «a tiempo»
        with self.assertRaises(bs.DescargaError):
            bs.leer_acotado(lenta, 10_000, 120, r)
        self.assertLessEqual(r.t, 140)
        self.assertLessEqual(bs.TIEMPO_MAX_DESCARGA_S, 300)

    def test_pdftotext_con_timeout(self):
        import subprocess
        llamadas = []

        def run(cmd, **kw):
            llamadas.append(kw)
            raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))
        with self.assertRaises(bs.DescargaError):
            bs.pdftotext_sistema(Path("x.pdf"), run=run)
        self.assertTrue(0 < llamadas[0]["timeout"] <= 120)

    def test_reextraccion_con_pdftotext_colgado_no_rompe_la_ejecucion(self):
        b = Base("run")
        b.setUp()
        try:
            cache = dict(CACHE)
            cache["cido-106"] = dict(cache["cido-106"], extractor=sl.EXTRACTOR_VERSION - 1)
            b.rutas.cache_json.write_text(bs.serializar_cache(cache), encoding="utf-8")
            pdf = b.rutas.cache_dir / "bases" / "d106.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"%PDF-1.4 falso")

            def colgado(ruta):
                raise bs.DescargaError("pdftotext superó el tiempo máximo")
            self.assertEqual(b.ejecutar(pdftotext=colgado), 0)
        finally:
            b.tearDown()


if __name__ == "__main__":
    unittest.main()
