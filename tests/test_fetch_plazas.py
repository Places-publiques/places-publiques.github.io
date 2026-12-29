"""Tests de scripts/fetch_plazas.py (solo stdlib)."""

import contextlib
import copy
import datetime as dt
import io
import json
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import fetch_plazas as fp  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures"
HOY = dt.date(2026, 12, 29)


def cargar(nombre):
    with open(FIX / nombre, encoding="utf-8") as f:
        return json.load(f)


def municipios_muestra():
    return cargar("municipios_muestra.json")["municipios"]


def respuesta_muestra():
    return cargar("cido_muestra.json")


def normalizados():
    return fp.normalizar_respuestas([respuesta_muestra()], municipios_muestra(), HOY)


def por_id(regs):
    return {r["id"]: r for r in regs}


class TestNormalizarNombre(unittest.TestCase):
    def test_acentos_y_mayusculas(self):
        self.assertEqual(fp.normalizar_nombre("Polinyà"), "polinya")
        self.assertEqual(fp.normalizar_nombre("ÀGER"), "ager")

    def test_apostrofos_y_articulos(self):
        esperado = "hospitalet de llobregat"
        for v in ("l'Hospitalet de Llobregat", "L'Hospitalet de Llobregat",
                  "L’Hospitalet de Llobregat", "Hospitalet de Llobregat, l'",
                  "Hospitalet de Llobregat (L')", "hospitalet de llobregat"):
            self.assertEqual(fp.normalizar_nombre(v), esperado, v)

    def test_ametlla_tipografico(self):
        self.assertEqual(fp.normalizar_nombre("L’Ametlla de Mar"),
                         fp.normalizar_nombre("l'Ametlla de Mar"))

    def test_articulo_el_la(self):
        self.assertEqual(fp.normalizar_nombre("el Masnou"), "masnou")
        self.assertEqual(fp.normalizar_nombre("Masnou, el"), "masnou")
        self.assertEqual(fp.normalizar_nombre("Seu d'Urgell (La)"), "seu d urgell")
        self.assertEqual(fp.normalizar_nombre("la Seu d'Urgell"), "seu d urgell")

    def test_sant_abreviado(self):
        self.assertEqual(fp.normalizar_nombre("St. Cugat del Vallès"), "sant cugat del valles")
        self.assertEqual(fp.normalizar_nombre("St Joan Despí"), "sant joan despi")
        self.assertEqual(fp.normalizar_nombre("Sta. Coloma de Gramenet"), "santa coloma de gramenet")

    def test_ela_geminada_y_guiones(self):
        self.assertEqual(fp.normalizar_nombre("Sant Feliu de Pal·lerols"),
                         "sant feliu de pallerols")
        self.assertEqual(fp.normalizar_nombre("Pal.lerols"), "pallerols")
        self.assertEqual(fp.normalizar_nombre("Mont-ral"), "mont ral")

    def test_vacio(self):
        self.assertEqual(fp.normalizar_nombre(None), "")
        self.assertEqual(fp.normalizar_nombre("  "), "")


class TestCasarMunicipios(unittest.TestCase):
    def setUp(self):
        self.idx = fp.indexar_municipios(municipios_muestra())

    def test_por_codigo_sin_cero_inicial(self):
        m = fp.casar_municipio(self.idx, soc=81672, nombre="cualquier cosa")
        self.assertEqual(m["nombre"], "Polinyà")
        m = fp.casar_municipio(self.idx, soc="439057")
        self.assertEqual(m["nombre"], "Salou")

    def test_codigo_manda_sobre_nombre(self):
        m = fp.casar_municipio(self.idx, soc=171181, nombre="Palamós i Sant Joan")
        self.assertEqual(m["nombre"], "Palamós")

    def test_por_nombre_variantes(self):
        casos = {
            "Hospitalet de Llobregat (L')": "l'Hospitalet de Llobregat",
            "L’Hospitalet de Llobregat": "l'Hospitalet de Llobregat",
            "L’Ametlla de Mar": "l'Ametlla de Mar",
            "Masnou (El)": "el Masnou",
            "St. Cugat del Vallès": "Sant Cugat del Vallès",
            "Sta. Coloma de Gramenet": "Santa Coloma de Gramenet",
            "SEU D'URGELL, LA": "la Seu d'Urgell",
        }
        for crudo, oficial in casos.items():
            m = fp.casar_municipio(self.idx, soc=None, nombre=crudo)
            self.assertIsNotNone(m, crudo)
            self.assertEqual(m["nombre"], oficial, crudo)

    def test_sin_casar(self):
        self.assertIsNone(fp.casar_municipio(self.idx, soc=None, nombre="Madrid"))
        self.assertIsNone(fp.casar_municipio(self.idx, soc=None, nombre=None))
        self.assertIsNone(fp.casar_municipio(self.idx, soc=999999, nombre=None))

    def test_dataset_completo_sin_duplicados(self):
        with open(RAIZ / "docs-entrada" / "municipios-cat.json", encoding="utf-8") as f:
            todos = json.load(f)["municipios"]
        self.assertEqual(len(todos), 947)
        claves = [fp.normalizar_nombre(m["nombre"]) for m in todos]
        self.assertEqual(len(set(claves)), 947)
        for m in todos:
            self.assertEqual(fp.normalizar_nombre(m["nombre_indexado"]),
                             fp.normalizar_nombre(m["nombre"]), m["nombre"])

    def test_municipio_por_nombre_de_ente(self):
        m = fp.municipio_en_texto(self.idx, "Agrupació de Municipis de Capafonts i Mont-ral")
        self.assertEqual(m["nombre"], "Capafonts")
        self.assertIsNone(fp.municipio_en_texto(self.idx, "Fundació Bancària La Caixa"))


class TestHaversine(unittest.TestCase):
    def test_un_grado_de_meridiano(self):
        self.assertAlmostEqual(fp.haversine_km(0, 0, 1, 0), 111.195, delta=0.01)

    def test_mismo_punto(self):
        self.assertEqual(fp.haversine_km(41.38, 2.17, 41.38, 2.17), 0.0)

    def test_barcelona_girona(self):
        d = fp.haversine_km(41.382721, 2.177033, 41.983191, 2.824666)
        self.assertAlmostEqual(d, 85.5, delta=1.0)

    def test_paris_londres(self):
        d = fp.haversine_km(48.8566, 2.3522, 51.5074, -0.1278)
        self.assertAlmostEqual(d, 343.5, delta=1.0)

    def test_simetrica(self):
        self.assertAlmostEqual(fp.haversine_km(41.6, 0.6, 42.0, 2.8),
                               fp.haversine_km(42.0, 2.8, 41.6, 0.6))


class TestTipoEnte(unittest.TestCase):
    def test_reglas(self):
        casos = [
            ("Cossos de l'Estat", "Entidad Pública ENAIRE", "estado"),
            ("Altres", "Ministerio de Defensa", "estado"),
            ("Altres", "Empresa de Transformación Agraria, SA, SME", "estado"),
            ("Altres", "Banco de España", "estado"),
            ("Universitats", "Universitat Rovira i Virgili", "universidad"),
            ("Diputacions", "Organisme de Gestió Tributària", "diputacion"),
            ("Altres", "Diputació de Girona", "diputacion"),
            ("Consells comarcals", "Consorci X", "consell_comarcal"),
            ("Altres", "Consell Comarcal de l'Anoia", "consell_comarcal"),
            ("Altres", "Conselh Generau d'Aran", "consell_comarcal"),
            ("Municipis província de Barcelona", "Patronat X", "ayuntamiento"),
            ("Altres", "Ajuntament de Vic", "ayuntamiento"),
            ("Administració autonòmica", "Departament de Salut", "generalitat"),
            ("Altres", "Generalitat de Catalunya", "generalitat"),
            ("Altres", "CatSalut - Regió Sanitària", "generalitat"),
            ("Altres entitats públiques", "Hospital Clínic", "otros"),
            (None, None, "otros"),
        ]
        for ambit, ente, esperado in casos:
            self.assertEqual(fp.tipo_ente(ambit, ente), esperado, (ambit, ente))


class TestNormalizador(unittest.TestCase):
    def setUp(self):
        self.regs = por_id(normalizados())

    def test_descarta_caducadas_y_conserva_hoy(self):
        self.assertNotIn("cido-900008", self.regs)
        self.assertIn("cido-900010", self.regs)  # fin_plazo == hoy
        self.assertEqual(len(self.regs), 13)

    def test_registro_real_polinya(self):
        r = self.regs["cido-16716582"]
        self.assertEqual(r["titulo"], "1 plaça de Tècnic auxiliar d'informàtica")
        self.assertEqual(r["ente"], "Ajuntament de Polinyà")
        self.assertEqual(r["tipo_ente"], "ayuntamiento")
        self.assertEqual(r["municipio"], "Polinyà")
        self.assertEqual(r["codi_idescat"], "081672")
        self.assertEqual(r["comarca"], "Vallès Occidental")
        self.assertEqual(r["provincia"], "Barcelona")
        self.assertTrue(r["en_cataluna"])
        self.assertEqual((r["lat"], r["lon"]), (41.55746, 2.156196))
        self.assertEqual(r["geo_origen"], "sede_ente")
        self.assertEqual(r["grupo"], "C1")
        self.assertEqual(r["vinculo"], "funcionario_carrera")
        self.assertTrue(r["bolsa"])
        self.assertEqual(r["acceso"], "concurso_oposicion")
        self.assertEqual(r["num_plazas"], 1)
        self.assertEqual(r["estado"], "abierta")
        self.assertEqual(r["fin_plazo"], "2027-01-26")
        self.assertEqual(r["fecha_publicacion"], "2026-12-20")
        self.assertEqual(r["fecha_ultima_publicacion"], "2026-12-28")
        self.assertEqual(r["enlace_cido"], "https://cido.diba.cat/oposicions/16716582")
        self.assertEqual(r["enlace_convocatoria"],
                         "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-27075")
        self.assertEqual(r["boletin_convocatoria"], "BOE")
        self.assertEqual(r["requisitos"], "Nivell C1 de català")
        self.assertEqual(r["titulacion"], "Batxillerat o equivalent")
        self.assertEqual(r["expediente"], "5447/2026")
        self.assertNotIn("sueldo", r)

    def test_grupo_a_sin_precisar_laboral_bolsa_sin_plazas(self):
        r = self.regs["cido-900001"]
        self.assertEqual(r["grupo"], "A")
        self.assertEqual(r["vinculo"], "laboral")
        self.assertIsNone(r["num_plazas"])
        self.assertTrue(r["bolsa"])
        self.assertEqual(r["acceso"], "concurso")
        self.assertEqual(r["municipio"], "l'Hospitalet de Llobregat")
        self.assertEqual(r["hora_fin_plazo"], "14:00")
        self.assertEqual(r["inicio_plazo"], "2026-12-15")

    def test_estatal_sin_ubicacion(self):
        r = self.regs["cido-900002"]
        self.assertEqual(r["tipo_ente"], "estado")
        self.assertIsNone(r["lat"])
        self.assertIsNone(r["lon"])
        self.assertIsNone(r["municipio"])
        self.assertFalse(r["en_cataluna"])
        self.assertEqual(r["sede_ente_municipio"], "Madrid")
        self.assertEqual(r["geo_origen"], "estatal_sin_ubicacion")
        self.assertEqual(r["acceso"], "oposicion")

    def test_toponimo_en_titulo(self):
        r = self.regs["cido-900003"]
        self.assertEqual(r["geo_origen"], "toponimo_titulo")
        self.assertEqual(r["municipio"], "Girona")
        self.assertEqual((r["lat"], r["lon"]), (41.983191, 2.824666))
        self.assertEqual(r["vinculo"], "laboral_temporal")

    def test_catalunya_generica(self):
        r = self.regs["cido-900004"]
        self.assertEqual(r["geo_origen"], "cataluna_sin_municipio")
        self.assertIsNone(r["lat"])
        self.assertIsNone(r["fin_plazo"])
        self.assertEqual(r["observaciones_plazo"], "20 dies hàbils des de la publicació")

    def test_sin_ubicacion_y_nulos(self):
        r = self.regs["cido-900005"]
        self.assertEqual(r["geo_origen"], "sin_ubicacion")
        self.assertEqual(r["tipo_ente"], "otros")
        self.assertIsNone(r["grupo"])
        self.assertIsNone(r["vinculo"])
        self.assertIsNone(r["acceso"])
        self.assertIsNone(r["num_plazas"])

    def test_centroide_municipio(self):
        r = self.regs["cido-900006"]
        self.assertEqual(r["geo_origen"], "centroide_municipio")
        self.assertEqual((r["lat"], r["lon"]), (41.93049, 2.25434))
        self.assertEqual(r["vinculo"], "funcionario_interino")
        self.assertEqual(r["grupo"], "AP")

    def test_nombre_del_ente(self):
        r = self.regs["cido-900007"]
        self.assertEqual(r["geo_origen"], "nombre_ente")
        self.assertEqual(r["municipio"], "Capafonts")

    def test_pendiente_libre_designacion_grupo_nulo(self):
        r = self.regs["cido-900009"]
        self.assertEqual(r["estado"], "pendiente")
        self.assertEqual(r["acceso"], "libre_designacion")
        self.assertEqual(r["vinculo"], "interino_temporal")
        self.assertIsNone(r["grupo"])
        self.assertEqual(r["tipo_ente"], "universidad")

    def test_consell_por_nombre_con_articulo(self):
        r = self.regs["cido-900010"]
        self.assertEqual(r["tipo_ente"], "consell_comarcal")
        self.assertEqual(r["municipio"], "la Seu d'Urgell")
        self.assertEqual(r["vinculo"], "estatutario_fijo")
        self.assertEqual(r["grupo"], "A2")

    def test_grupo_por_titulo_y_estatutario_temporal(self):
        r = self.regs["cido-900011"]
        self.assertEqual(r["grupo"], "A2")
        self.assertEqual(r["vinculo"], "estatutario_temporal")
        self.assertEqual(r["tipo_ente"], "generalitat")

    def test_alta_direccion_grupo_b_y_codigo_sobre_nombre(self):
        r = self.regs["cido-900012"]
        self.assertEqual(r["vinculo"], "alta_direccion")
        self.assertEqual(r["grupo"], "B")
        self.assertEqual(r["municipio"], "Palamós")
        self.assertEqual(r["sede_ente_municipio"], "Palamós i Sant Joan")

    def test_diputacion(self):
        self.assertEqual(self.regs["cido-900013"]["tipo_ente"], "diputacion")

    def test_ubicados_dentro_de_cataluna(self):
        for r in self.regs.values():
            if r["lat"] is not None:
                self.assertTrue(fp.en_rectangulo_cataluna(r["lat"], r["lon"]), r["id"])


class TestIdsValidados(unittest.TestCase):
    """El id del CIDO acaba en atributos HTML de la web: solo se aceptan dígitos."""

    def test_descarta_id_no_numerico_y_avisa(self):
        resp = respuesta_muestra()
        hostil = 'cido-1"><img src=x onerror="alert(1)">'
        original = resp["data"][0]["id"]
        resp["data"][0]["id"] = hostil
        resp["data"][1]["id"] = " 12 "
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            regs = fp.normalizar_respuestas([resp], municipios_muestra(), HOY)
        ids = {r["id"] for r in regs}
        self.assertNotIn(f"cido-{original}", ids)
        self.assertFalse(any("<" in i or '"' in i or " " in i for i in ids))
        for r in regs:
            self.assertRegex(r["id"], r"^cido-\d+$")
        self.assertIn("id no numérico", err.getvalue())

    def test_id_valido(self):
        self.assertTrue(fp.id_valido("16716582"))
        self.assertTrue(fp.id_valido(16716582))
        for v in ("", None, "12a", "1 2", "١٢", "-3", "cido-1"):
            self.assertFalse(fp.id_valido(v), v)


class TestEsquemaCompacto(unittest.TestCase):
    def test_claves_cortas_unicas_y_reversibles(self):
        cortos = list(fp.CAMPOS_CORTOS.values())
        self.assertEqual(len(cortos), len(set(cortos)))
        r = normalizados()[0]
        c = fp.compactar(r)
        self.assertTrue(set(c).issubset(set(cortos)))
        self.assertNotIn(None, c.values())

    def test_esquema_documentado(self):
        doc = (RAIZ / "docs" / "ESQUEMA-DATOS.md").read_text(encoding="utf-8")
        for largo, corto in fp.CAMPOS_CORTOS.items():
            self.assertIn(f"`{corto}`", doc, corto)
            self.assertIn(largo, doc, largo)


class TestGuardarrail(unittest.TestCase):
    def test_cero_registros_falla(self):
        with self.assertRaises(fp.GuardarrailError):
            fp.comprobar_guardarrail(0, 1500)
        with self.assertRaises(fp.GuardarrailError):
            fp.comprobar_guardarrail(0, None)

    def test_caida_mayor_del_50_falla(self):
        with self.assertRaises(fp.GuardarrailError):
            fp.comprobar_guardarrail(700, 1500)

    def test_caida_menor_del_50_ok(self):
        fp.comprobar_guardarrail(800, 1500)
        fp.comprobar_guardarrail(750, 1500)  # exactamente el 50 % no es «más del 50 %»
        fp.comprobar_guardarrail(2000, 1500)

    def test_primera_ejecucion_sin_previo(self):
        fp.comprobar_guardarrail(10, None)


class TestDeterminismo(unittest.TestCase):
    def test_mismo_input_mismo_output(self):
        a = fp.serializar_plazas(normalizados())
        resp = respuesta_muestra()
        barajada = copy.deepcopy(resp)
        random.Random(7).shuffle(barajada["data"])
        random.Random(8).shuffle(barajada["included"])
        b = fp.serializar_plazas(
            fp.normalizar_respuestas([barajada], municipios_muestra(), HOY))
        self.assertEqual(a, b)

    def test_ordenado_por_id_numerico_y_sin_timestamps(self):
        regs = normalizados()
        ids = [int(r["id"].split("-")[1]) for r in regs]
        self.assertEqual(ids, sorted(ids))
        texto = fp.serializar_plazas(regs)
        self.assertNotIn("generado", texto)
        datos = json.loads(texto)
        self.assertEqual(len(datos["plazas"]), 13)
        # claves ordenadas en cada registro
        primera = texto.splitlines()[2]
        obj = json.loads(primera.rstrip(","))
        self.assertEqual(list(obj), sorted(obj))


class TestMunicipiosCompactos(unittest.TestCase):
    def test_compactar_municipios(self):
        texto = fp.serializar_municipios(cargar("municipios_muestra.json"))
        d = json.loads(texto)
        self.assertIn("fuente", d)
        self.assertEqual(d["campos"], ["codi_idescat", "nombre", "comarca", "provincia", "lat", "lon"])
        self.assertEqual(len(d["municipios"]), 18)
        self.assertIn(["081672", "Polinyà", "Vallès Occidental", "Barcelona", 41.557633, 2.156559],
                      d["municipios"])
        self.assertEqual(texto, fp.serializar_municipios(cargar("municipios_muestra.json")))


class TestDocumentosDeBases(unittest.TestCase):
    """Fichero auxiliar con el documento de bases de cada convocatoria (para la base de sueldos)."""

    def doc(self, i, fase, fecha, pdf=None, html=None):
        return (str(i), {"fase": fase, "dataPublicacio": fecha, "urlPdf": pdf, "urlHtml": html})

    def test_prioridad_bases_especificas_y_mas_reciente(self):
        docs = [
            self.doc(1, "Convocatòria", "2026-12-01", pdf="https://a.cat/1.pdf"),
            self.doc(2, "Bases específiques. Convocatòria", "2026-11-01", pdf="https://a.cat/2.pdf"),
            self.doc(3, "Bases específiques", "2026-12-10", html="https://a.cat/3"),
            self.doc(4, "Resolució de bases específiques", "2026-12-20", pdf="https://a.cat/4.pdf"),
            self.doc(5, "Llista provisional d'admesos", "2026-12-28", pdf="https://a.cat/5.pdf"),
            self.doc(6, "Bases", "2026-12-15", pdf="https://a.cat/6.pdf"),
            self.doc(7, "Anunci de referència", "2026-12-16", pdf="https://a.cat/7.pdf"),
        ]
        cands = fp.documentos_bases(docs)
        self.assertEqual([c["id_doc"] for c in cands], ["3", "2", "6"])
        self.assertEqual(cands[0], {"id_doc": "3", "fase": "Bases específiques", "fecha": "2026-12-10",
                                    "html": "https://a.cat/3"})

    def test_solo_enlaces_http(self):
        docs = [self.doc(1, "Bases", "2026-12-01", pdf="javascript:alert(1)", html="ftp://x/y"),
                self.doc(2, "Bases", "2026-11-01", pdf="http://a.cat/2.pdf", html="mailto:a@b.c")]
        self.assertEqual(fp.documentos_bases(docs),
                         [{"id_doc": "2", "fase": "Bases", "fecha": "2026-11-01", "pdf": "http://a.cat/2.pdf"}])

    def test_sin_documentos(self):
        self.assertEqual(fp.documentos_bases([]), [])

    def test_ejecutar_escribe_el_fichero_determinista(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            docs = tmp / "cido-documentos.json"
            for _ in range(2):
                rc = fp.ejecutar(salida=tmp, origen_municipios=FIX / "municipios_muestra.json",
                                 descargar=lambda: [respuesta_muestra()], hoy=HOY,
                                 ahora=dt.datetime.fromisoformat("2026-12-29T05:20:00+00:00"),
                                 salida_docs=docs)
                self.assertEqual(rc, 0)
            texto = docs.read_text(encoding="utf-8")
            d = json.loads(texto)
            self.assertEqual(d["esquema"], 1)
            self.assertEqual([c["id_doc"] for c in d["docs"]["cido-16716582"]], ["74238", "74237"])
            self.assertEqual(d["docs"]["cido-16716582"][1]["pdf"], "https://bop.diba.cat/exemple.pdf")
            plazas = json.loads((tmp / "plazas.json").read_text(encoding="utf-8"))
            self.assertLessEqual(set(d["docs"]), {p["id"] for p in plazas["plazas"]})
            self.assertEqual(texto, fp.serializar_documentos(d["docs"]))
            self.assertNotIn("generado", texto)

    def test_guardarrail_no_toca_el_fichero(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            docs = tmp / "cido-documentos.json"
            docs.write_text("previo", encoding="utf-8")
            vacia = respuesta_muestra()
            vacia["data"] = []
            vacia["meta"]["totalResourceCount"] = 0
            rc = fp.ejecutar(salida=tmp, origen_municipios=FIX / "municipios_muestra.json",
                             descargar=lambda: [vacia], hoy=HOY,
                             ahora=dt.datetime.fromisoformat("2026-12-29T05:20:00+00:00"),
                             salida_docs=docs)
            self.assertNotEqual(rc, 0)
            self.assertEqual(docs.read_text(encoding="utf-8"), "previo")


class TestMainConDescargaInyectada(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.muni = FIX / "municipios_muestra.json"

    def tearDown(self):
        self.tmp.cleanup()

    def ejecutar(self, respuesta, ahora="2026-12-29T05:20:00+00:00"):
        return fp.ejecutar(
            salida=self.dir, origen_municipios=self.muni,
            descargar=lambda: [respuesta], hoy=HOY,
            ahora=dt.datetime.fromisoformat(ahora))

    def test_primera_ejecucion_escribe_todo(self):
        rc = self.ejecutar(respuesta_muestra())
        self.assertEqual(rc, 0)
        plazas = json.loads((self.dir / "plazas.json").read_text(encoding="utf-8"))
        meta = json.loads((self.dir / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(len(plazas["plazas"]), 13)
        self.assertEqual(meta["n_registros"], 13)
        self.assertEqual(meta["n_ubicados"], 10)
        self.assertEqual(meta["generado"], "2026-12-29T05:20:00+00:00")
        self.assertTrue(any("cido.diba.cat" in f["url"] for f in meta["fuentes"]))
        self.assertTrue(all("licencia" in f for f in meta["fuentes"]))
        self.assertTrue((self.dir / "municipios.json").exists())
        self.assertEqual([p.name for p in self.dir.iterdir() if p.name.endswith(".tmp")], [])

    def test_sin_cambios_no_reescribe_meta(self):
        self.ejecutar(respuesta_muestra())
        antes = (self.dir / "meta.json").read_text(encoding="utf-8")
        rc = self.ejecutar(respuesta_muestra(), ahora="2026-12-30T05:20:00+00:00")
        self.assertEqual(rc, 0)
        self.assertEqual((self.dir / "meta.json").read_text(encoding="utf-8"), antes)

    def test_comprobado_en_la_primera_ejecucion(self):
        self.ejecutar(respuesta_muestra())
        meta = json.loads((self.dir / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["comprobado"], "2026-12-29T05:20:00+00:00")

    def test_sin_cambios_refresca_comprobado_cada_dos_dias(self):
        """M9: el aviso de antigüedad mide la última ejecución correcta, no el último cambio."""
        self.ejecutar(respuesta_muestra())
        plazas = (self.dir / "plazas.json").read_text(encoding="utf-8")
        rc = self.ejecutar(respuesta_muestra(), ahora="2026-12-31T05:10:00+00:00")
        self.assertEqual(rc, 0)
        meta = json.loads((self.dir / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["generado"], "2026-12-29T05:20:00+00:00")
        self.assertEqual(meta["comprobado"], "2026-12-31T05:10:00+00:00")
        self.assertEqual((self.dir / "plazas.json").read_text(encoding="utf-8"), plazas)

    def test_meta_antiguo_sin_comprobado_conserva_generado(self):
        self.ejecutar(respuesta_muestra())
        ruta = self.dir / "meta.json"
        meta = json.loads(ruta.read_text(encoding="utf-8"))
        del meta["comprobado"]
        ruta.write_text(fp.texto_meta(meta), encoding="utf-8")
        self.ejecutar(respuesta_muestra(), ahora="2026-12-30T05:20:00+00:00")
        meta = json.loads(ruta.read_text(encoding="utf-8"))
        self.assertEqual(meta["generado"], "2026-12-29T05:20:00+00:00")
        self.assertEqual(meta["comprobado"], "2026-12-30T05:20:00+00:00")

    def test_con_cambios_reescribe_meta(self):
        self.ejecutar(respuesta_muestra())
        resp = respuesta_muestra()
        resp["data"][0]["attributes"]["titol"] = "Títol canviat"
        rc = self.ejecutar(resp, ahora="2026-12-30T05:20:00+00:00")
        self.assertEqual(rc, 0)
        meta = json.loads((self.dir / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["generado"], "2026-12-30T05:20:00+00:00")
        self.assertEqual(meta["comprobado"], "2026-12-30T05:20:00+00:00")

    def test_cero_registros_no_sobrescribe(self):
        self.ejecutar(respuesta_muestra())
        antes = (self.dir / "plazas.json").read_text(encoding="utf-8")
        vacia = {"data": [], "included": [], "meta": {"totalResourceCount": 0}}
        rc = self.ejecutar(vacia)
        self.assertNotEqual(rc, 0)
        self.assertEqual((self.dir / "plazas.json").read_text(encoding="utf-8"), antes)

    def test_caida_fuerte_no_sobrescribe(self):
        self.ejecutar(respuesta_muestra())
        antes = (self.dir / "plazas.json").read_text(encoding="utf-8")
        resp = respuesta_muestra()
        resp["data"] = resp["data"][:4]
        resp["meta"]["totalResourceCount"] = 4
        rc = self.ejecutar(resp)
        self.assertNotEqual(rc, 0)
        self.assertEqual((self.dir / "plazas.json").read_text(encoding="utf-8"), antes)

    def test_total_inconsistente_falla(self):
        resp = respuesta_muestra()
        resp["meta"]["totalResourceCount"] = 99
        rc = self.ejecutar(resp)
        self.assertNotEqual(rc, 0)
        self.assertFalse((self.dir / "plazas.json").exists())

    def test_error_de_descarga_rc_distinto_de_cero(self):
        def falla():
            raise OSError("sin red")
        rc = fp.ejecutar(salida=self.dir, origen_municipios=self.muni, descargar=falla,
                         hoy=HOY, ahora=dt.datetime(2026, 12, 29, tzinfo=dt.timezone.utc))
        self.assertNotEqual(rc, 0)
        self.assertFalse((self.dir / "plazas.json").exists())


class TestEscrituraAtomica(unittest.TestCase):
    def test_tmp_y_rename(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.json"
            fp.escribir_atomico(p, "uno\n")
            fp.escribir_atomico(p, "dos\n")
            self.assertEqual(p.read_text(encoding="utf-8"), "dos\n")
            self.assertEqual(os.listdir(d), ["x.json"])


class TestPrivacidadScript(unittest.TestCase):
    def test_user_agent_generico(self):
        self.assertNotIn("@", fp.USER_AGENT)
        self.assertNotIn("github.com/", fp.USER_AGENT)

    def test_url_una_peticion(self):
        self.assertIn("page%5Blimit%5D=2000", fp.URL_CIDO)
        self.assertIn("include=institucio%2Cdocuments", fp.URL_CIDO)


if __name__ == "__main__":
    unittest.main()
