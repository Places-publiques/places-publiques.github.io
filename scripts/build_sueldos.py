#!/usr/bin/env python3
"""Genera la base de datos de sueldos de las convocatorias (solo biblioteca estándar).

Entradas: tablas oficiales (data-src/tablas), convocatorias (site/data/plazas.json), documentos
de bases (data-src/cido-documentos.json, lo escribe fetch_plazas.py), caché del extractor
(data-src/cache/bases-extraido.json) y RLT de la Generalitat (dades obertes, cywt-i78c).

Salidas (deterministas: mismas entradas → mismos bytes):
- site/data/sueldos.json            compacto, lo consume la web
- site/data/sueldos-tablas.json     referencias por categoría, nivel y ente
- site/data/sueldos/*.csv           una por tabla del modelo de datos
- site/data/sueldos.sqlite          solo con --solo-sqlite, desde los CSV (no se versiona)

Uso:
  python3 scripts/build_sueldos.py [--limite N] [--presupuesto-min M] [--sin-red]
  python3 scripts/build_sueldos.py --solo-sqlite

Códigos de salida: 0 bien (también si el presupuesto deja la ejecución «parcial»),
2 faltan entradas, 3 guardarraíl (no se sobrescribe nada publicado).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html
import http.client
import io
import ipaddress
import json
import os
import re
import socket
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import medir_extractor as me  # noqa: E402
import sueldos_lib as sl  # noqa: E402
from fetch_plazas import escribir_si_cambia  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
UA = "plazas-publicas-cat/1.0 (datos abiertos)"
RLT_URL = "https://analisi.transparenciacatalunya.cat/resource/cywt-i78c.csv?$limit=60000"
MAX_BYTES = 30 * 1024 * 1024
TIMEOUT_S = 45                # por operación de socket
TIEMPO_MAX_DESCARGA_S = 120   # por documento, de principio a fin (contra el goteo lento)
PDFTOTEXT_TIMEOUT_S = 120
MAX_REDIRECCIONES = 5
INTENTOS_HTTP = 3
PAUSA_HOST_S = 1.0
MAX_RETRY_AFTER_S = 60
MAX_INTENTOS_DOC = 2  # documentos fallidos: se reintentan en una ejecución posterior, luego se dejan
MIN_TEXTO_HTML = 4000
FRACCION_GUARDARRAIL = 0.5

GRUPO_RLT = {"A": "A1", "B": "A2", "C": "C1", "D": "C2", "E": "AP"}

LICENCIAS = {
    "sepg": "Ley 37/2007 y RD 1495/2011: reutilización libre citando la fuente",
    "gencat": "Llicència oberta d'ús d'informació - Catalunya",
    "bases": "Documento oficial (art. 13 LPI): solo cifras y un fragmento breve, con enlace",
}
TITULOS = {
    "sepg": ("Cuantías retributivas 2026 del personal del sector público estatal (SEPG, RDL 14/2025)",
             "sepg", "LPGE 2023 prorrogada; RDL 14/2025, art. 2"),
    "gencat_llei": ("Llei de pressupostos de la Generalitat 2026, art. 26 (retribucions bàsiques i CD)",
                    "gencat", "Llei de pressupostos de la Generalitat 2026, art. 26"),
    "gencat_taula": ("Retribucions del personal funcionari de la Generalitat 2026 (taula general)",
                     "gencat", "Llei de pressupostos de la Generalitat 2026"),
    "gencat_vi": ("Retribucions del personal laboral de la Generalitat 2026 (VI Conveni únic)",
                  "gencat", "VI Conveni col·lectiu únic del personal laboral de la Generalitat"),
    "gencat_mossos": ("Retribucions del cos de Mossos d'Esquadra 2026", "gencat",
                      "Llei de pressupostos de la Generalitat 2026"),
    "gencat_rlt": ("Relació de llocs de treball del personal funcionari de la Generalitat (dades obertes, cywt-i78c)",
                   "gencat", "RLT vigent"),
}
TIPO_FUENTE = {"gencat_rlt": "rpt"}
LICENCIA_BD = ("CC BY 4.0 para la base de datos derivada; cada fuente conserva su licencia "
               "(ver sueldos/LICENCIA.md)")

ESQUEMA_SQL = """
CREATE TABLE fuentes (
  fuente_id TEXT PRIMARY KEY, titulo TEXT NOT NULL, fuente_url TEXT NOT NULL,
  fuente_tipo TEXT NOT NULL CHECK (fuente_tipo IN ('bases','rpt','tabla')),
  base_legal TEXT, licencia TEXT NOT NULL, anio INTEGER NOT NULL, fecha_consulta TEXT NOT NULL,
  sha256 TEXT
);
CREATE TABLE tablas_generales (
  ambito TEXT NOT NULL, anio INTEGER NOT NULL, subgrupo TEXT NOT NULL,
  categoria TEXT NOT NULL DEFAULT '', concepto TEXT NOT NULL, importe_eur REAL NOT NULL,
  periodicidad TEXT NOT NULL, fuente_id TEXT NOT NULL REFERENCES fuentes, fuente_pagina TEXT,
  PRIMARY KEY (ambito, anio, subgrupo, categoria, concepto)
);
CREATE TABLE niveles_cd (
  ambito TEXT NOT NULL, anio INTEGER NOT NULL,
  nivel INTEGER NOT NULL CHECK (nivel BETWEEN 1 AND 30), importe_anual_eur REAL NOT NULL,
  fuente_id TEXT NOT NULL REFERENCES fuentes, fuente_pagina TEXT,
  PRIMARY KEY (ambito, anio, nivel)
);
CREATE TABLE entes (
  ente_id TEXT PRIMARY KEY, nombre TEXT NOT NULL, tipo_ente TEXT NOT NULL,
  ambito_tabla TEXT NOT NULL, tiene_rpt INTEGER NOT NULL DEFAULT 0,
  rpt_fuente_id TEXT REFERENCES fuentes
);
CREATE TABLE puestos_rpt (
  ente_id TEXT NOT NULL REFERENCES entes, anio INTEGER NOT NULL, codigo TEXT NOT NULL,
  denominacion TEXT NOT NULL, subgrupo TEXT, nivel_cd INTEGER, ce_anual_eur REAL,
  unidad_unidad_dep TEXT, localidad TEXT, cuerpos TEXT,
  fuente_id TEXT NOT NULL REFERENCES fuentes,
  PRIMARY KEY (ente_id, anio, codigo)
);
CREATE TABLE convocatorias_sueldo (
  id_cido TEXT PRIMARY KEY, ente_id TEXT REFERENCES entes, subgrupo TEXT, categoria TEXT,
  nivel_cd INTEGER, ce_anual_eur REAL, bruto_publicado_eur REAL,
  bruto_min_eur REAL CHECK (bruto_min_eur IS NOT NULL OR tipo = 'sin_dato'),
  bruto_max_eur REAL CHECK (bruto_max_eur IS NULL OR bruto_max_eur >= bruto_min_eur),
  incompleto INTEGER NOT NULL DEFAULT 0 CHECK (incompleto IN (0, 1)),
  extraccion_dudosa INTEGER NOT NULL DEFAULT 0 CHECK (extraccion_dudosa IN (0, 1)),
  tipo TEXT NOT NULL CHECK (tipo IN ('bases','rpt','tabla','estimacion','sin_dato')),
  desglose_json TEXT NOT NULL, fuente_ids TEXT NOT NULL, fuente_url TEXT NOT NULL,
  extraccion_json TEXT, avisos TEXT, anio_tablas INTEGER NOT NULL, fecha_calculo TEXT NOT NULL,
  CHECK (bruto_max_eur IS NOT NULL OR tipo = 'sin_dato' OR incompleto = 1)
);
CREATE TABLE bases_cache (
  id_doc TEXT NOT NULL, id_cido TEXT NOT NULL, url TEXT, formato TEXT, sha256 TEXT,
  chars INTEGER, extraido_json TEXT, fecha TEXT,
  PRIMARY KEY (id_doc, id_cido)
);
"""

COLUMNAS = {
    "fuentes": ["fuente_id", "titulo", "fuente_url", "fuente_tipo", "base_legal", "licencia", "anio",
                "fecha_consulta", "sha256"],
    "tablas_generales": ["ambito", "anio", "subgrupo", "categoria", "concepto", "importe_eur",
                         "periodicidad", "fuente_id", "fuente_pagina"],
    "niveles_cd": ["ambito", "anio", "nivel", "importe_anual_eur", "fuente_id", "fuente_pagina"],
    "entes": ["ente_id", "nombre", "tipo_ente", "ambito_tabla", "tiene_rpt", "rpt_fuente_id"],
    "puestos_rpt": ["ente_id", "anio", "codigo", "denominacion", "subgrupo", "nivel_cd", "ce_anual_eur",
                    "unidad_unidad_dep", "localidad", "cuerpos", "fuente_id"],
    "convocatorias_sueldo": ["id_cido", "ente_id", "subgrupo", "categoria", "nivel_cd", "ce_anual_eur",
                             "bruto_publicado_eur", "bruto_min_eur", "bruto_max_eur", "incompleto",
                             "extraccion_dudosa", "tipo",
                             "desglose_json", "fuente_ids", "fuente_url", "extraccion_json", "avisos",
                             "anio_tablas", "fecha_calculo"],
    "bases_cache": ["id_doc", "id_cido", "url", "formato", "sha256", "chars", "extraido_json", "fecha"],
}
ENTEROS = {"anio", "nivel", "nivel_cd", "tiene_rpt", "chars", "anio_tablas", "incompleto", "extraccion_dudosa"}
REALES = {"importe_eur", "importe_anual_eur", "ce_anual_eur", "bruto_publicado_eur", "bruto_min_eur",
          "bruto_max_eur"}


class DescargaError(Exception):
    pass


class Rutas:
    def __init__(self, raiz: Path = RAIZ, **otras):
        raiz = Path(raiz)
        self.tablas = raiz / "data-src" / "tablas"
        self.plazas = raiz / "site" / "data" / "plazas.json"
        self.meta_plazas = raiz / "site" / "data" / "meta.json"
        self.docs = raiz / "data-src" / "cido-documentos.json"
        self.cache_json = raiz / "data-src" / "cache" / "bases-extraido.json"
        self.cache_dir = raiz / ".cache"
        self.salida = raiz / "site" / "data"
        self.etiquetas_holdout = raiz / "tests" / "fixtures" / "sueldos" / "etiquetas-holdout.csv"
        self.medicion = raiz / "data-src" / "medicion-extractor.json"
        for k, v in otras.items():
            setattr(self, k, Path(v))

    @property
    def dir_csv(self) -> Path:
        return self.salida / "sueldos"


def _dumps(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _leer_json(ruta: Path, defecto=None):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return defecto


def _clave_id(i: str) -> int:
    s = str(i).removeprefix("cido-")
    return int(s) if s.isdigit() else -1


def _fmt(x) -> str:
    if x is None:
        return ""
    if isinstance(x, bool):
        return "1" if x else "0"
    if isinstance(x, (Decimal, float)):
        return f"{Decimal(str(x)).quantize(sl.CENT)}"
    return str(x)


def slug(texto: str) -> str:
    t = sl.normalizar_conservando(texto or "")
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:80] or "sin-nombre"


# ─────────────────────────────── Red ───────────────────────────────
# Regla 10: solo http(s) hacia hosts públicos. Se comprueba la URL (IP literal o todas las IP que
# devuelve el DNS), cada redirección y, además, la IP real del socket ya conectado (así un DNS que
# cambie entre la comprobación y la conexión tampoco lleva a una IP privada). Sin proxies del
# entorno. Tope de tamaño (30 MB) y de tiempo total por descarga; pdftotext con timeout.

def ip_publica(ip_txt: str) -> bool:
    try:
        ip = ipaddress.ip_address(str(ip_txt).split("%")[0])
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local)


def comprobar_destino(url: str, resolver=socket.getaddrinfo) -> None:
    """DescargaError si la URL no es http(s) o su host no es público (IP literal o resuelta)."""
    try:
        partes = urllib.parse.urlsplit(url or "")
        puerto = partes.port
    except ValueError as exc:
        raise DescargaError("enlace mal formado") from exc
    esquema = partes.scheme.lower()
    if esquema not in ("http", "https"):
        raise DescargaError("enlace no http(s)")
    host = partes.hostname
    if not host:
        raise DescargaError("enlace sin host")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        try:
            infos = resolver(host, puerto or (443 if esquema == "https" else 80), proto=socket.IPPROTO_TCP)
        except (OSError, UnicodeError) as exc:
            raise DescargaError("el host no resuelve") from exc
        ips = {i[4][0] for i in infos}
    else:
        ips = {host}
    if not ips or not all(ip_publica(ip) for ip in ips):
        raise DescargaError("host no público (IP privada, local o reservada)")


def conexion_publica(crear=socket.create_connection):
    """Sustituto de socket.create_connection que rechaza sockets conectados a IP no públicas."""
    def conectar(address, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, source_address=None, **kw):
        sock = crear(address, timeout, source_address, **kw)
        try:
            ip = sock.getpeername()[0]
        except OSError as exc:
            sock.close()
            raise DescargaError("sin dirección remota") from exc
        if not ip_publica(ip):
            sock.close()
            raise DescargaError("conexión a una IP no pública")
        return sock
    return conectar


class RedireccionSegura(urllib.request.HTTPRedirectHandler):
    max_redirections = MAX_REDIRECCIONES

    def __init__(self, resolver=socket.getaddrinfo):
        self.resolver = resolver

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        comprobar_destino(newurl, self.resolver)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _abridor(resolver, crear_conexion):
    conectar = conexion_publica(crear_conexion)

    class ConexionHTTP(http.client.HTTPConnection):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._create_connection = conectar

    class ConexionHTTPS(http.client.HTTPSConnection):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._create_connection = conectar

    class ManejadorHTTP(urllib.request.HTTPHandler):
        def http_open(self, req):
            return self.do_open(ConexionHTTP, req)

    class ManejadorHTTPS(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(ConexionHTTPS, req, context=self._context)

    op = urllib.request.OpenerDirector()  # sin file:, ftp:, data: ni proxies del entorno
    for h in (urllib.request.ProxyHandler({}), ManejadorHTTP(), ManejadorHTTPS(context=ssl.create_default_context()),
              urllib.request.HTTPDefaultErrorHandler(), RedireccionSegura(resolver),
              urllib.request.HTTPErrorProcessor()):
        op.add_handler(h)
    return op


def leer_acotado(r, max_bytes: int, limite: float, reloj) -> bytes:
    """Lee la respuesta por trozos con tope de bytes y de tiempo total (``limite`` en el reloj)."""
    leer = getattr(r, "read1", None) or r.read
    partes, total = [], 0
    while True:
        if reloj() > limite:
            raise DescargaError(f"descarga de más de {TIEMPO_MAX_DESCARGA_S} s")
        trozo = leer(64 * 1024)
        if not trozo:
            return b"".join(partes)
        total += len(trozo)
        if total > max_bytes:
            raise DescargaError(f"documento de más de {max_bytes} bytes")
        partes.append(trozo)


def fetch_urllib(url: str, timeout: float, max_bytes: int, *, resolver=socket.getaddrinfo,
                 crear_conexion=socket.create_connection, reloj=time.monotonic):
    """GET con UA propio y las comprobaciones de la regla 10. Devuelve (status, cabeceras, bytes,
    url_final)."""
    comprobar_destino(url, resolver)
    limite = reloj() + TIEMPO_MAX_DESCARGA_S
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "application/pdf,text/html;q=0.9,*/*;q=0.5"})
    try:
        with _abridor(resolver, crear_conexion).open(req, timeout=timeout) as r:
            cabeceras = {k.lower(): v for k, v in r.headers.items()}
            cl = cabeceras.get("content-length")
            if cl and cl.isdigit() and int(cl) > max_bytes:
                raise DescargaError(f"documento de más de {max_bytes // 2**20} MB")
            datos = leer_acotado(r, max_bytes, limite, reloj)
            return r.status, cabeceras, datos, r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, b"", url
    except urllib.error.URLError as e:
        if isinstance(e.reason, DescargaError):
            raise e.reason
        raise


class Descargador:
    """Descargas corteses: ≥1 s entre peticiones al mismo host, timeout, reintentos con espera
    creciente, respeta 429/503 (Retry-After, máximo 60 s) y corta a 30 MB."""

    def __init__(self, fetch=fetch_urllib, dormir=time.sleep, reloj=time.monotonic):
        self.fetch = fetch
        self.dormir = dormir
        self.reloj = reloj
        self.ultimo = {}
        self.peticiones = 0

    def _esperar_host(self, host: str):
        ultimo = self.ultimo.get(host)
        if ultimo is not None:
            falta = PAUSA_HOST_S - (self.reloj() - ultimo)
            if falta > 0:
                self.dormir(falta)
        self.ultimo[host] = self.reloj()

    def obtener(self, url: str):
        if not re.match(r"^https?://", url or "", re.I):
            raise DescargaError("enlace no http(s)")
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
        ultimo_error = "sin respuesta"
        for intento in range(INTENTOS_HTTP):
            self._esperar_host(host)
            self.peticiones += 1
            espera = 2.0 * (2 ** intento)
            try:
                status, cab, datos, final = self.fetch(url, TIMEOUT_S, MAX_BYTES)
            except DescargaError:
                raise
            except Exception as exc:  # red, DNS, timeout, TLS
                ultimo_error = f"{type(exc).__name__}"
            else:
                if status == 200:
                    if not re.match(r"^https?://", final or url, re.I):
                        raise DescargaError("redirección a un enlace no http(s)")
                    return datos, cab
                ultimo_error = f"HTTP {status}"
                if status in (429, 503):
                    ra = str(cab.get("retry-after", "")).strip()
                    if ra.isdigit():
                        espera = min(MAX_RETRY_AFTER_S, max(espera, int(ra)))
                elif not 500 <= status < 600:
                    raise DescargaError(ultimo_error)
            if intento + 1 < INTENTOS_HTTP:
                self.dormir(espera)
        raise DescargaError(ultimo_error)


# ─────────────────────────────── Documentos ───────────────────────────────

def html_a_texto(datos: bytes, cab: dict | None = None) -> str:
    m = re.search(r"charset=([\w-]+)", (cab or {}).get("content-type", ""), re.I)
    for enc in ([m.group(1)] if m else []) + ["utf-8", "latin-1"]:
        try:
            s = datos.decode(enc)
            break
        except (LookupError, UnicodeDecodeError):
            continue
    s = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1\s*>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d|table|section)\s*>", "\n", s)
    s = re.sub(r"(?i)</t[dh]\s*>", "  ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return "\n".join(re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in s.split("\n"))


def enlaces_pdf(datos: bytes, base: str) -> list[str]:
    s = datos.decode("utf-8", "replace")
    vistos = []
    for href in re.findall(r"""href\s*=\s*["']([^"']+)["']""", s, re.I):
        href = html.unescape(href)
        if not re.search(r"\.pdf\b|pdf", href, re.I):
            continue
        u = urllib.parse.urljoin(base, href)
        if re.match(r"^https?://", u, re.I) and u not in vistos:
            vistos.append(u)
    return vistos


def pdftotext_sistema(ruta: Path, run=subprocess.run) -> str:
    try:
        r = run(["pdftotext", "-layout", "-enc", "UTF-8", str(ruta), "-"],
                capture_output=True, timeout=PDFTOTEXT_TIMEOUT_S, check=False)
    except subprocess.TimeoutExpired as exc:
        raise DescargaError("pdftotext superó el tiempo máximo") from exc
    if r.returncode != 0:
        raise DescargaError("pdftotext falló")
    return r.stdout.decode("utf-8", "replace")


def _nombre_seguro(id_doc: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(id_doc))[:60]


def texto_de_bytes(datos: bytes, cab: dict, ruta_pdf: Path, pdftotext) -> tuple[str, str]:
    """(texto, formato). Los PDF se guardan en ruta_pdf para pdftotext y la caché local."""
    if datos[:5] == b"%PDF-" or datos.lstrip()[:5] == b"%PDF-":
        ruta_pdf.parent.mkdir(parents=True, exist_ok=True)
        ruta_pdf.write_bytes(datos)
        return pdftotext(ruta_pdf), "pdf"
    return html_a_texto(datos, cab), "html"


def descargar_documento(cand: dict, desc: Descargador, dir_docs: Path, pdftotext):
    """Descarga el documento (PDF preferente) y devuelve (texto, formato, url, sha256, bytes)."""
    urls = [u for u in (cand.get("pdf"), cand.get("html")) if u]
    ultimo = DescargaError("sin enlace")
    for url in urls:
        try:
            datos, cab = desc.obtener(url)
        except DescargaError as exc:
            ultimo = exc
            continue
        base = dir_docs / _nombre_seguro(cand["id_doc"])
        texto, formato = texto_de_bytes(datos, cab, base.with_suffix(".pdf"), pdftotext)
        if formato == "html":
            base.with_suffix(".html").parent.mkdir(parents=True, exist_ok=True)
            base.with_suffix(".html").write_bytes(datos)
            if len(re.sub(r"\s", "", texto)) < MIN_TEXTO_HTML:
                for enlace in enlaces_pdf(datos, url)[:1]:
                    try:
                        d2, c2 = desc.obtener(enlace)
                    except DescargaError:
                        break
                    if d2.lstrip()[:5] == b"%PDF-":
                        texto, _ = texto_de_bytes(d2, c2, base.with_suffix(".pdf"), pdftotext)
                        return texto, "html_pdf", enlace, hashlib.sha256(d2).hexdigest(), d2
        return texto, formato, url, hashlib.sha256(datos).hexdigest(), datos
    raise ultimo


def texto_local(cand: dict, dir_docs: Path, pdftotext) -> str | None:
    base = dir_docs / _nombre_seguro(cand["id_doc"])
    if base.with_suffix(".pdf").is_file():
        return pdftotext(base.with_suffix(".pdf"))
    if base.with_suffix(".html").is_file():
        return html_a_texto(base.with_suffix(".html").read_bytes())
    return None


# ─────────────────────────────── Caché del extractor ───────────────────────────────

CAMPOS_VALORES = ("cd", "ce", "ce_puntos", "ce_pagas", "bruto", "brutos_jornada", "grupo", "jornadas", "jornada",
                  "vi_conveni", "subgrupo_vi", "codigos_lloc", "avisos", "metodo", "descartados")


def leer_cache(ruta: Path) -> dict:
    d = _leer_json(ruta, {}) or {}
    return dict(d.get("entradas") or {})


def serializar_cache(entradas: dict) -> str:
    ids = sorted(entradas, key=_clave_id)
    lineas = [_dumps(i) + ":" + _dumps(entradas[i]) for i in ids]
    cuerpo = ",\n".join(lineas)
    return ('{"esquema":1,"extractor":%d,"entradas":{\n' % sl.EXTRACTOR_VERSION + cuerpo
            + ("\n" if cuerpo else "") + "}}\n")


def entrada_cache(cand, url, formato, sha, texto, ex, fecha, intentos=1) -> dict:
    return {"id_doc": cand["id_doc"], "url": url, "formato": formato, "sha256": sha,
            "chars": len(texto or ""), "extractor": sl.EXTRACTOR_VERSION, "estado": "ok",
            "intentos": intentos, "fecha": fecha, "fecha_doc": cand.get("fecha"),
            "valores": {k: ex[k] for k in CAMPOS_VALORES}, "fragmento": ex["fragmento"][:300]}


def vigente(e: dict | None, cand: dict) -> bool:
    return bool(e) and e.get("id_doc") == cand["id_doc"] and e.get("extractor") == sl.EXTRACTOR_VERSION \
        and (e.get("estado") == "ok" or int(e.get("intentos") or 0) >= MAX_INTENTOS_DOC)


def leer_ids(texto: str) -> set[str]:
    return {x.strip() for x in (texto or "").split(",") if x.strip()}


def procesar_bases(plazas: list[dict], docs: dict, cache: dict, tablas: sl.Tablas, *, desc,
                   dir_docs: Path, pdftotext, sin_red: bool, limite, presupuesto_s, reloj, hoy: str,
                   log=print, solo_ids=None) -> dict:
    """Actualiza la caché (en sitio). Devuelve estadísticas."""
    ref = sl.referencias_tabla(tablas)
    inicio = reloj()
    est = {"descargados": 0, "reextraidos": 0, "errores": 0, "pendientes": 0, "en_cache": 0}
    for reg in sorted(plazas, key=lambda r: _clave_id(r["id"]), reverse=True):
        cands = docs.get(reg["id"]) or []
        if not cands:
            continue
        e = cache.get(reg["id"])
        # si la caché se obtuvo con otro candidato (el primero falló), ese es el documento vigente
        cand = next((c for c in cands if e and e.get("estado") == "ok" and c["id_doc"] == e.get("id_doc")),
                    cands[0])
        if vigente(e, cand):
            est["en_cache"] += 1
            continue
        if e and e.get("id_doc") == cand["id_doc"] and e.get("estado") == "ok":
            try:
                texto = texto_local(cand, dir_docs, pdftotext)
            except (DescargaError, OSError, subprocess.SubprocessError) as exc:
                log(f"AVISO: no se pudo reextraer {reg['id']} ({exc}).", file=sys.stderr)
                texto = None
            if texto is not None:  # nueva versión del extractor: se reextrae sin red
                ex = sl.extraer(texto, reg.get("t"), reg.get("g"), ref)
                cache[reg["id"]] = entrada_cache(cand, e["url"], e["formato"], e["sha256"], texto, ex,
                                                 e.get("fecha") or hoy, e.get("intentos", 1))
                est["reextraidos"] += 1
                continue
        if sin_red or (solo_ids is not None and reg["id"] not in solo_ids):
            est["pendientes"] += 1
            continue
        if (limite is not None and est["descargados"] + est["errores"] >= limite) or \
                (presupuesto_s is not None and reloj() - inicio >= presupuesto_s):
            est["pendientes"] += 1
            continue
        intentos = int(e.get("intentos") or 0) + 1 if e and e.get("id_doc") == cand["id_doc"] else 1
        try:
            texto = url = formato = sha = None
            ultimo = None
            for c in cands:
                try:
                    texto, formato, url, sha, _ = descargar_documento(c, desc, dir_docs, pdftotext)
                    cand = c
                    break
                except (DescargaError, OSError, subprocess.SubprocessError) as exc:
                    ultimo = exc
            if texto is None:
                raise DescargaError(str(ultimo) if ultimo else "sin documento")
            if not texto.strip():
                formato = "sin_texto"
            ex = sl.extraer(texto, reg.get("t"), reg.get("g"), ref)
            cache[reg["id"]] = entrada_cache(cand, url, formato, sha, texto, ex, hoy, intentos)
            est["descargados"] += 1
        except DescargaError as exc:
            cache[reg["id"]] = {"id_doc": cands[0]["id_doc"], "url": cands[0].get("pdf") or cands[0].get("html"),
                                "extractor": sl.EXTRACTOR_VERSION, "estado": "error", "error": str(exc)[:80],
                                "intentos": intentos, "fecha": hoy, "fecha_doc": cands[0].get("fecha")}
            est["errores"] += 1
    # «parcial»: quedan bases sin procesar (por --limite, --presupuesto-min o --sin-red)
    est["parcial"] = est["pendientes"] > 0
    return est


def extraccion_de_cache(e: dict | None) -> dict | None:
    if not e or e.get("estado") != "ok" or not sl.es_url_http(e.get("url")):
        return None
    v = dict(e.get("valores") or {})
    v.pop("avisos", None)
    ex = sl.extraccion_vacia(url=e["url"], id_doc=e["id_doc"], formato=e.get("formato"),
                             fragmento=e.get("fragmento", ""))
    for k in CAMPOS_VALORES:
        if k in v:
            ex[k] = v[k]
    ex["avisos"] = list((e.get("valores") or {}).get("avisos") or [])
    return ex


# ─────────────────────────────── RLT de la Generalitat ───────────────────────────────

def _int(s):
    try:
        return int(Decimal(str(s).strip()))
    except Exception:
        return None


def parsear_rlt(texto: str, anio: int) -> tuple[list[dict], int]:
    """Filas de puestos_rpt desde el CSV de dades obertes. Códigos repetidos con valores distintos
    se descartan (no hay cruce inequívoco). Devuelve (filas, n_descartados)."""
    lector = csv.DictReader(io.StringIO(texto))
    por_codigo = {}
    conflictivos = set()
    for f in lector:
        f = {(k or "").strip().lower(): (v or "").strip() for k, v in f.items()}
        codigo = f.get("codi", "")
        if not codigo:
            continue
        grup = f.get("grup", "").upper()
        ce = f.get("complement_espec_fic", "")
        fila = {"ente_id": "gencat-rlt", "anio": anio, "codigo": codigo,
                "denominacion": f.get("nom_lloc", "") or codigo,
                "subgrupo": GRUPO_RLT.get(grup), "nivel_cd": _int(f.get("nivell")),
                "ce_anual_eur": _fmt(Decimal(ce)) if re.fullmatch(r"\d+(?:\.\d+)?", ce) else None,
                "unidad_unidad_dep": " · ".join(x for x in (f.get("departament"), f.get("unitat_directiva")) if x),
                "localidad": f.get("localitat", ""), "cuerpos": f.get("cossos", ""),
                "fuente_id": f"gencat_rlt_{anio}"}
        previo = por_codigo.get(codigo)
        if previo is None:
            por_codigo[codigo] = fila
        elif (previo["subgrupo"], previo["nivel_cd"], previo["ce_anual_eur"]) != \
                (fila["subgrupo"], fila["nivel_cd"], fila["ce_anual_eur"]):
            conflictivos.add(codigo)
    filas = [por_codigo[c] for c in sorted(por_codigo) if c not in conflictivos]
    return filas, len(conflictivos)


def cargar_rlt(rutas: Rutas, desc, sin_red: bool, anio: int, log=print) -> tuple[list[dict], str]:
    """RLT desde la red (caché local .cache/rlt) o, sin red, desde el puestos_rpt.csv anterior."""
    local = rutas.cache_dir / "rlt" / "cywt-i78c.csv"
    texto = None
    origen = "descargada"
    if local.is_file():
        texto = local.read_text(encoding="utf-8")
        origen = "caché local"
    elif not sin_red:
        try:
            datos, _ = desc.obtener(RLT_URL)
            texto = datos.decode("utf-8")
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_text(texto, encoding="utf-8")
        except (DescargaError, UnicodeDecodeError) as exc:
            log(f"AVISO: no se pudo descargar la RLT ({exc}); se usa la copia anterior.", file=sys.stderr)
    if texto:
        filas, conflictivos = parsear_rlt(texto, anio)
        if filas:
            return filas, f"{origen} ({len(filas)} puestos, {conflictivos} códigos ambiguos descartados)"
    previo = rutas.dir_csv / "puestos_rpt.csv"
    if previo.is_file():
        with open(previo, encoding="utf-8", newline="") as f:
            filas = [dict(r) for r in csv.DictReader(f) if r.get("ente_id") == "gencat-rlt"]
        return filas, f"copia anterior ({len(filas)} puestos)"
    return [], "sin RLT"


def rpt_por_codigo(filas: list[dict]) -> dict:
    return {f["codigo"]: {"subgrupo": f["subgrupo"], "nivel_cd": _int(f["nivel_cd"]),
                          "ce_anual_eur": f["ce_anual_eur"] if f["ce_anual_eur"] not in (None, "") else None,
                          "cuerpos": f.get("cuerpos") or None}
            for f in filas if f.get("subgrupo") and f.get("nivel_cd") not in (None, "")}


# ─────────────────────────────── Construcción ───────────────────────────────

def _fuente_id(clave: str, anio: int) -> str:
    return clave if clave.startswith("bases:") else f"{clave}_{anio}"


def departamentos_fuera_de_lista(plazas: list[dict], vi_entes) -> list[str]:
    """Departamentos de la Generalitat con convocatorias que no están en la lista explícita del
    VI Conveni (para revisarla a mano: la lista no se amplía por nombre aproximado)."""
    return sorted({(r.get("e") or "").strip() for r in plazas
                   if (r.get("e") or "").startswith("Generalitat de Catalunya - Departament ")
                   and (r.get("e") or "").strip() not in vi_entes})


def construir(plazas, docs, cache, tablas: sl.Tablas, rlt: list[dict], fecha_datos: str,
              parcial: bool, estado_rlt: str, medicion: dict | None = None) -> dict:
    anio = tablas.anio
    dudosa = me.dudosa(medicion)  # regla 9: precisión fuera de muestra < 90 % → «compruébalo»
    rpt = rpt_por_codigo(rlt)
    p, filas_conv, entes, bases_fuentes, filas_cache = {}, [], {}, {}, []
    conteo = {t: 0 for t in sl.TIPOS + (sl.TIPO_SIN_DATO,)}
    conteo["sin_sueldo"] = 0
    cruce = {"convocatorias_generalitat": 0, "con_bases": 0, "con_codigo": 0, "cruce_unico": 0, "aceptadas": 0}
    for reg in sorted(plazas, key=lambda r: _clave_id(r["id"])):
        nombre = reg.get("e") or "Sin ente"
        ente_id = slug(nombre)
        te = reg.get("te") or "otros"
        if ente_id not in entes:
            es_gen = te == "generalitat"
            entes[ente_id] = {"ente_id": ente_id, "nombre": nombre, "tipo_ente": te,
                              "ambito_tabla": sl.ambito_tabla(te), "tiene_rpt": 1 if es_gen else 0,
                              "rpt_fuente_id": f"gencat_rlt_{anio}" if es_gen else None}
        e = cache.get(reg["id"])
        ex = extraccion_de_cache(e)
        if e and e.get("estado") == "ok":
            filas_cache.append({"id_doc": e["id_doc"], "id_cido": reg["id"], "url": e["url"],
                                "formato": e.get("formato"), "sha256": e.get("sha256"), "chars": e.get("chars"),
                                "extraido_json": _dumps({"valores": e.get("valores"), "fragmento": e.get("fragmento"),
                                                         "extractor": e.get("extractor")}),
                                "fecha": e.get("fecha")})
        r = sl.calcular_plaza(reg, ex, tablas, rpt)
        if te == "generalitat":  # Regla 6: tasa del cruce con la RLT (solo por código de puesto)
            cruce["convocatorias_generalitat"] += 1
            if ex:
                cruce["con_bases"] += 1
                codigos = set(ex.get("codigos_lloc") or [])
                cruce["con_codigo"] += bool(codigos)
                cruce["cruce_unico"] += len([c for c in codigos if c in rpt]) == 1
            cruce["aceptadas"] += bool(r) and r["tipo"] == "rpt"
        if r is None:
            conteo["sin_sueldo"] += 1
            continue
        conteo[r["tipo"]] += 1
        fuentes = [_fuente_id(k, anio) for k in r["fuentes"]]
        for k in r["fuentes"]:
            if k.startswith("bases:") and e:
                bases_fuentes[k] = {"fuente_id": k, "titulo": f"Bases: {reg.get('t') or reg['id']}"[:300],
                                    "fuente_url": e["url"], "fuente_tipo": "bases", "base_legal": None,
                                    "licencia": LICENCIAS["bases"],
                                    "anio": int((e.get("fecha_doc") or str(anio))[:4]),
                                    "fecha_consulta": e.get("fecha") or fecha_datos, "sha256": e.get("sha256")}
        entrada = {"min": r["min"], "max": r["max"], "tipo": r["tipo"], "fuente_url": r["fuente_url"]}
        if r.get("incompleto"):
            entrada["incompleto"] = True
        dudosa_r = dudosa and r["tipo"] == "bases"
        if dudosa_r:
            entrada["extraccion_dudosa"] = True
        if r["desglose"]:
            entrada["desglose"] = r["desglose"]
        if r["avisos"]:
            entrada["avisos"] = r["avisos"]
        p[reg["id"]] = entrada
        filas_conv.append({
            "id_cido": reg["id"], "ente_id": ente_id, "subgrupo": r["subgrupo"], "categoria": r["categoria"],
            "nivel_cd": r["nivel_cd"], "ce_anual_eur": r["ce_anual"], "bruto_publicado_eur": r["bruto_publicado"],
            "bruto_min_eur": r["min"], "bruto_max_eur": r["max"], "incompleto": 1 if r.get("incompleto") else 0,
            "extraccion_dudosa": 1 if dudosa_r else 0, "tipo": r["tipo"],
            "desglose_json": _dumps(r["desglose"]), "fuente_ids": _dumps(fuentes), "fuente_url": r["fuente_url"],
            "extraccion_json": _dumps({k: ex[k] for k in ("cd", "ce", "bruto", "metodo")}) if ex else None,
            "avisos": "; ".join(r["avisos"]) or None, "anio_tablas": anio, "fecha_calculo": fecha_datos})
    entes["gencat-rlt"] = {"ente_id": "gencat-rlt", "nombre": "Generalitat de Catalunya (RLT del personal funcionari)",
                           "tipo_ente": "generalitat", "ambito_tabla": "gencat_funcionaris", "tiene_rpt": 1,
                           "rpt_fuente_id": f"gencat_rlt_{anio}"}
    fuentes_tabla = []
    for clave, (titulo, lic, base_legal) in TITULOS.items():
        fuentes_tabla.append({"fuente_id": _fuente_id(clave, anio), "titulo": titulo, "fuente_url": tablas.urls[clave],
                              "fuente_tipo": TIPO_FUENTE.get(clave, "tabla"), "base_legal": base_legal,
                              "licencia": LICENCIAS[lic], "anio": anio,
                              "fecha_consulta": tablas.consultas[clave], "sha256": None})
    filas_fuentes = sorted(fuentes_tabla, key=lambda f: f["fuente_id"]) + \
        [bases_fuentes[k] for k in sorted(bases_fuentes, key=lambda k: (_clave_id(k.split(":", 1)[1]), k))]
    filas_generales = [dict(f, fuente_id=_fuente_id(f["fuente_id"], anio)) for f in tablas.filas_generales]
    for i, m in enumerate(tablas.mossos, 1):
        filas_generales.append({"ambito": "gencat_mossos", "anio": anio, "subgrupo": m["subgrupo"],
                                "categoria": f"{i:02d} {m['denominacion']} · CD {m['nivel_cd'] or '-'}",
                                "concepto": "complement_especific_anual", "importe_eur": str(m["ce_anual"]),
                                "periodicidad": "anual_14_pagas", "fuente_id": f"gencat_mossos_{anio}",
                                "fuente_pagina": ""})
    filas_cd = [dict(f, fuente_id=_fuente_id(f["fuente_id"], anio)) for f in tablas.filas_cd]
    trienios = {g: float(tablas.trienio_anual(g)) for g in sl.SUBGRUPOS}
    meta = {
        "anio_tablas": anio, "fecha_tablas": tablas.fecha, "etiqueta_tablas": f"tablas {anio}",
        "fecha_datos": fecha_datos, "licencia": LICENCIA_BD, "extractor": sl.EXTRACTOR_VERSION,
        "fuentes": [{"id": f["fuente_id"], "titulo": f["titulo"], "url": f["fuente_url"], "licencia": f["licencia"]}
                    for f in sorted(fuentes_tabla, key=lambda f: f["fuente_id"])],
        "conteo_por_tipo": conteo, "n_convocatorias": len(plazas),
        "n_con_sueldo": len(p) - conteo[sl.TIPO_SIN_DATO], "n_sin_dato": conteo[sl.TIPO_SIN_DATO],
        "parcial": bool(parcial), "rlt": estado_rlt.split(" (")[0],
        "cruce_rpt": dict(cruce, metodo="solo por código de puesto (sin coincidencia por nombre)"),
        "medicion_extractor": medicion, "extraccion_dudosa": dudosa,
        "trienio_anual": trienios,
        "nota": ("Bruto anual sin trienios, productividad ni pluses. "
                 "tipo: bases (cifra de las bases), rpt (RLT del puesto), tabla (tablas oficiales), "
                 "estimacion (rango del subgrupo; referencia: funcionarios de administración general "
                 "de la Generalitat; solo funcionarios de Generalitat, ayuntamientos, consells y "
                 "diputaciones), sin_dato (sueldo no publicado: sin cifra, enlace a las bases o a la "
                 "ficha; no cuenta como «con sueldo»)."),
    }
    if fecha_datos and int(fecha_datos[:4]) > anio:
        meta["aviso_tablas"] = (f"Cifras con las tablas de {anio}: las de {int(fecha_datos[:4])} aún no "
                                "están publicadas y no se ha recalculado nada.")
    return {"meta": meta, "p": p, "tablas": {
        "fuentes": filas_fuentes, "tablas_generales": filas_generales, "niveles_cd": filas_cd,
        "entes": [entes[k] for k in sorted(entes)], "puestos_rpt": rlt,
        "convocatorias_sueldo": filas_conv,
        "bases_cache": sorted(filas_cache, key=lambda f: (f["id_doc"], _clave_id(f["id_cido"])))}}


def serializar_sueldos(meta: dict, p: dict) -> str:
    ids = sorted(p, key=_clave_id)
    lineas = [_dumps(i) + ":" + _dumps(p[i]) for i in ids]
    return '{"meta":' + _dumps(meta) + ',"p":{\n' + ",\n".join(lineas) + ("\n" if lineas else "") + "}}\n"


def serializar_csv(tabla: str, filas: list[dict]) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    cols = COLUMNAS[tabla]
    w.writerow(cols)
    for f in filas:
        w.writerow([_fmt(f.get(c)) if c in REALES else ("" if f.get(c) is None else str(f.get(c)))
                    for c in cols])
    return out.getvalue()


def _percentiles(valores):
    v = sorted(valores)
    if not v:
        return None
    def rango(pct):
        k = max(1, -(-pct * len(v) // 100))
        return v[k - 1]
    return [rango(10), rango(50), rango(90)]


def construir_tablas_web(tablas: sl.Tablas, datos: dict, plazas: list[dict]) -> dict:
    """Referencias para la futura pestaña «Sueldos» (≤ ~400 KB)."""
    anio = tablas.anio
    u = tablas.urls
    subgrupos = []
    for g in sl.SUBGRUPOS:
        s = tablas.sueldos[("estado_age", g)]
        e = tablas.estimacion.get((g, "cos_AG")) if g != "B" else None
        t = tablas.estimacion.get((g, "todos")) if g != "B" else None
        fila = {"subgrupo": g, "sueldo": float(s["sueldo"]), "extras": float(sl.q(2 * s["extra"])),
                "trienio_anual": float(tablas.trienio_anual(g)), "fuente_url": u["sepg"]}
        if e:
            fila["rango_adm_general"] = [float(e["p10"]), float(e["p50"]), float(e["p90"])]
            fila["cd_adm_general"] = [e["nivel_p10"], e["nivel_p50"], e["nivel_p90"]]
        if t:
            fila["rango_todos"] = [float(t["p10"]), float(t["p50"]), float(t["p90"])]
            fila["n_llocs"] = t["n"]
            fila["fuente_url_rango"] = t["fuente_url"]
        subgrupos.append(fila)
    niveles = [{"nivel": n, "cd_anual": float(tablas.cd[n]), "cd_con_extras": float(sl.q(tablas.cd[n] * 14 / 12)),
                "fuente_url": u["sepg"]} for n in sorted(tablas.cd, reverse=True)]
    taula = [{"subgrupo": f["subgrupo"], "nivel": f["nivel"], "fila": f["fila"],
              "ce_anual": float(sl.q(f["ce_mensual"] * 14)), "bruto": float(f["total_anual"]),
              **({"secretaria": True} if f["secretaria"] else {}), "fuente_url": f["fuente_url"]}
             for f in tablas.taula_completa]
    vi = [{"subgrupo": g, "sou_base": float(c["sou_base"]), "complement_grup": float(c["complement_grup"]),
           "bruto": float(c["total"]), "fuente_url": u["gencat_vi"]} for g, c in sorted(tablas.vi.items())]
    mossos = []
    for m in tablas.mossos:
        fila = {"denominacion": m["denominacion"], "subgrupo": m["subgrupo"], "nivel_cd": m["nivel_cd"],
                "ce_anual": float(m["ce_anual"]), "fuente_url": m["fuente_url"]}
        if m["nivel_cd"]:
            fila["bruto"] = float(sl.bruto_funcionario(tablas, "gencat_funcionaris", m["subgrupo"], m["nivel_cd"],
                                                        m["ce_anual"])["bruto"])
        mossos.append(fila)
    # RLT: por cuerpo y subgrupo, y por departamento y subgrupo
    grupos_c, grupos_d = {}, {}
    for f in datos["tablas"]["puestos_rpt"]:
        g, n, ce = f.get("subgrupo"), _int(f.get("nivel_cd")), f.get("ce_anual_eur")
        if not g or not n or not 1 <= n <= 30 or ce in (None, ""):
            continue
        b = float(sl.bruto_funcionario(tablas, "gencat_funcionaris", g, n, Decimal(str(ce)))["bruto"])
        cuerpo = (f.get("cuerpos") or "").strip() or "sin cuerpo"
        dep = (f.get("unidad_unidad_dep") or "").split(" · ")[0].strip() or "sin departamento"
        grupos_c.setdefault((cuerpo, g), []).append((n, b))
        grupos_d.setdefault((dep, g), []).append((n, b))

    def resumen(grupos, clave, minimo):
        filas = []
        for (nombre, g), v in sorted(grupos.items()):
            if len(v) < minimo:
                continue
            niveles_v = sorted(x[0] for x in v)
            filas.append({clave: nombre[:160], "subgrupo": g, "n": len(v), "cd": [niveles_v[0], niveles_v[-1]],
                          "bruto": _percentiles([x[1] for x in v]), "fuente_url": u["gencat_rlt"]})
        return filas

    cuerpos = resumen(grupos_c, "cuerpo", 5)
    departamentos = resumen(grupos_d, "departamento", 5)
    # Resumen por ente
    por_ente = {}
    orden_tipo = {t: i for i, t in enumerate(sl.TIPOS)}
    nombre_de = {r["id"]: (r.get("e") or "Sin ente", r.get("te") or "otros") for r in plazas}
    for r in plazas:
        nombre, te = nombre_de[r["id"]]
        d = por_ente.setdefault(nombre, {"ente": nombre, "tipo_ente": te, "n": 0, "n_con_sueldo": 0,
                                         "n_sin_dato": 0, "tipos": {}, "_min": None, "_max": None,
                                         "_mejor": None})
        d["n"] += 1
        e = datos["p"].get(r["id"])
        if not e:
            continue
        d["tipos"][e["tipo"]] = d["tipos"].get(e["tipo"], 0) + 1
        if e["tipo"] == sl.TIPO_SIN_DATO:
            d["n_sin_dato"] += 1
            continue
        d["n_con_sueldo"] += 1
        d["_min"] = e["min"] if d["_min"] is None else min(d["_min"], e["min"])
        tope = e["max"] if e["max"] is not None else e["min"]  # incompleto: solo el «desde»
        d["_max"] = tope if d["_max"] is None else max(d["_max"], tope)
        clave = (orden_tipo[e["tipo"]], _clave_id(r["id"]) * -1)
        if d["_mejor"] is None or clave < d["_mejor"][0]:
            d["_mejor"] = (clave, e["fuente_url"])
    entes = []
    for nombre in sorted(por_ente):
        d = por_ente[nombre]
        fila = {k: v for k, v in d.items() if not k.startswith("_")}
        if d["_min"] is not None:
            fila["rango"] = [d["_min"], d["_max"]]
            fila["fuente_url"] = d["_mejor"][1]
        entes.append(fila)
    return {"meta": {"anio_tablas": anio, "fecha_tablas": tablas.fecha, "fecha_datos": datos["meta"]["fecha_datos"],
                     "licencia": LICENCIA_BD, "fuentes": datos["meta"]["fuentes"],
                     "nota": "Importes en € brutos anuales sin trienios. CE anual en 14 pagas."},
            "subgrupos": subgrupos, "niveles_cd": niveles, "taula_general": taula, "laborales_vi_conveni": vi,
            "mossos": mossos, "cuerpos_rlt": cuerpos, "departamentos_rlt": departamentos, "entes": entes}


def serializar_tablas_web(d: dict) -> str:
    partes = []
    for k in d:
        v = d[k]
        if isinstance(v, list):
            partes.append(_dumps(k) + ":[\n" + ",\n".join(_dumps(x) for x in v) + "\n]")
        else:
            partes.append(_dumps(k) + ":" + _dumps(v))
    return "{" + ",\n".join(partes) + "}\n"


# ─────────────────────────────── Guardarraíl y escritura ───────────────────────────────

class GuardarrailError(Exception):
    pass


def comprobar_guardarrail(nuevo: dict, ruta_previa: Path) -> None:
    previo = _leer_json(ruta_previa)
    if not previo:
        return  # primera ejecución
    c = (previo.get("meta") or {}).get("conteo_por_tipo") or {}
    n_prev = int(c.get("bases", 0)) + int(c.get("rpt", 0))
    n_nuevo = nuevo["bases"] + nuevo["rpt"]
    if n_prev > 0 and n_nuevo < n_prev * FRACCION_GUARDARRAIL:
        raise GuardarrailError(f"Las convocatorias con cifra de bases o RPT caen de {n_prev} a {n_nuevo} (>50 %).")


def escribir_salidas(rutas: Rutas, textos: dict) -> list[str]:
    cambiados = []
    for rel, texto in textos.items():
        ruta = rutas.salida / rel
        ruta.parent.mkdir(parents=True, exist_ok=True)
        if escribir_si_cambia(ruta, texto):
            cambiados.append(rel)
    return cambiados


def construir_sqlite(dir_csv: Path, destino: Path) -> dict:
    """Crea la base SQLite desde los CSV (orden fijo, claves y CHECK del modelo, VACUUM)."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=destino.parent, prefix=".sueldos-", suffix=".sqlite")
    os.close(fd)
    os.unlink(tmp)
    try:
        conteos = _llenar_sqlite(dir_csv, tmp)
        os.replace(tmp, destino)
    except BaseException:
        # mJ5: un fallo a medias no deja el temporal oculto (podría acabar en el artefacto de Pages)
        for resto in (tmp, tmp + "-journal"):
            try:
                os.unlink(resto)
            except FileNotFoundError:
                pass
        raise
    return conteos


def _llenar_sqlite(dir_csv: Path, tmp: str) -> dict:
    conteos = {}
    con = sqlite3.connect(tmp)
    try:
        con.execute("PRAGMA foreign_keys = ON")
        con.executescript(ESQUEMA_SQL)
        for tabla, cols in COLUMNAS.items():
            ruta = dir_csv / f"{tabla}.csv"
            with open(ruta, encoding="utf-8", newline="") as f:
                lector = csv.reader(f)
                cabecera = next(lector)
                if cabecera != cols:
                    raise ValueError(f"{ruta.name}: columnas inesperadas")
                filas = []
                for fila in lector:
                    vals = []
                    for c, v in zip(cols, fila):
                        if v == "":
                            vals.append("" if c == "categoria" else None)
                        elif c in ENTEROS:
                            vals.append(int(v))
                        elif c in REALES:
                            vals.append(float(v))
                        else:
                            vals.append(v)
                    filas.append(vals)
            con.executemany(f"INSERT INTO {tabla} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", filas)
            conteos[tabla] = len(filas)
        con.commit()
        con.execute("VACUUM")
    finally:
        con.close()
    return conteos


# ─────────────────────────────── Orquestación ───────────────────────────────

def hoy_iso() -> str:
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("Europe/Madrid")).date().isoformat()
    except Exception:
        return dt.datetime.now(dt.timezone.utc).date().isoformat()


def ejecutar(rutas: Rutas, *, limite=None, presupuesto_min=None, sin_red=False, desc=None,
             pdftotext=pdftotext_sistema, reloj=time.monotonic, hoy=hoy_iso, log=print, solo_ids=None) -> int:
    t0 = reloj()
    try:
        tablas = sl.cargar_tablas(rutas.tablas)
    except (sl.TablasError, OSError, ValueError, KeyError) as exc:
        log(f"ERROR guardarraíl: tablas oficiales incompletas: {exc} No se sobrescribe nada.", file=sys.stderr)
        return 3
    plazas_json = _leer_json(rutas.plazas)
    if not plazas_json or not plazas_json.get("plazas"):
        log("ERROR: falta site/data/plazas.json.", file=sys.stderr)
        return 2
    plazas = plazas_json["plazas"]
    ids = {r["id"] for r in plazas}
    docs = {k: v for k, v in ((_leer_json(rutas.docs, {}) or {}).get("docs") or {}).items() if k in ids}
    meta_plazas = _leer_json(rutas.meta_plazas, {}) or {}
    fecha_datos = str(meta_plazas.get("generado") or tablas.fecha)[:10]

    cache = leer_cache(rutas.cache_json)
    desc = desc or Descargador()
    est = procesar_bases(plazas, docs, cache, tablas, desc=desc, dir_docs=rutas.cache_dir / "bases",
                         pdftotext=pdftotext, sin_red=sin_red, limite=limite,
                         presupuesto_s=None if presupuesto_min is None else presupuesto_min * 60,
                         reloj=reloj, hoy=hoy(), log=log, solo_ids=solo_ids)
    cache = {k: v for k, v in cache.items() if k in ids}  # solo convocatorias vigentes
    rutas.cache_json.parent.mkdir(parents=True, exist_ok=True)
    escribir_si_cambia(rutas.cache_json, serializar_cache(cache))

    medicion = me.actualizar(rutas.etiquetas_holdout, cache, rutas.medicion)
    rlt, estado_rlt = cargar_rlt(rutas, desc, sin_red, tablas.anio, log=log)
    datos = construir(plazas, docs, cache, tablas, rlt, fecha_datos, est["parcial"], estado_rlt, medicion)
    try:
        comprobar_guardarrail(datos["meta"]["conteo_por_tipo"], rutas.salida / "sueldos.json")
    except GuardarrailError as exc:
        log(f"ERROR guardarraíl: {exc} No se sobrescriben sueldos.json ni los CSV.", file=sys.stderr)
        return 3
    textos = {"sueldos.json": serializar_sueldos(datos["meta"], datos["p"]),
              "sueldos-tablas.json": serializar_tablas_web(construir_tablas_web(tablas, datos, plazas))}
    for tabla in COLUMNAS:
        textos[f"sueldos/{tabla}.csv"] = serializar_csv(tabla, datos["tablas"][tabla])
    cambiados = escribir_salidas(rutas, textos)
    c = datos["meta"]["conteo_por_tipo"]
    if "aviso_tablas" in datos["meta"]:
        log(f"AVISO: {datos['meta']['aviso_tablas']}", file=sys.stderr)
    fuera = departamentos_fuera_de_lista(plazas, tablas.vi_entes)
    if fuera:
        log(f"AVISO: departamentos fuera de la lista del VI Conveni ({sl.FICHERO_VI_ENTES}): "
            + "; ".join(fuera), file=sys.stderr)
    log(f"OK: {len(plazas)} convocatorias, {datos['meta']['n_con_sueldo']} con sueldo "
        f"(bases {c['bases']}, rpt {c['rpt']}, tabla {c['tabla']}, estimación {c['estimacion']}; "
        f"sin dato {c['sin_dato']}, sin grupo {c['sin_sueldo']}). Bases: {est['descargados']} descargadas, {est['errores']} con error, "
        f"{est['reextraidos']} reextraídas, {est['en_cache']} en caché, {est['pendientes']} pendientes"
        f"{' (parcial)' if est['parcial'] else ''}. RLT: {estado_rlt}. "
        f"{len(cambiados)} ficheros actualizados en {reloj() - t0:.0f} s.")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Base de datos de sueldos de las convocatorias.")
    ap.add_argument("--limite", type=int, default=None, help="máximo de documentos de bases a descargar")
    ap.add_argument("--presupuesto-min", type=float, default=None, help="minutos máximos de descarga")
    ap.add_argument("--sin-red", action="store_true", help="solo caché y copias locales")
    ap.add_argument("--solo-sqlite", action="store_true", help="solo genera site/data/sueldos.sqlite desde los CSV")
    ap.add_argument("--solo-ids", default=None,
                    help="descarga solo estas convocatorias (cido-N separados por comas); el resto, de la caché")
    a = ap.parse_args(argv)
    rutas = Rutas()
    if a.solo_sqlite:
        try:
            conteos = construir_sqlite(rutas.dir_csv, rutas.salida / "sueldos.sqlite")
        except (OSError, ValueError, sqlite3.Error) as exc:
            print(f"ERROR: no se pudo crear la base SQLite: {exc}", file=sys.stderr)
            return 2
        print("OK: sueldos.sqlite · " + ", ".join(f"{k} {v}" for k, v in conteos.items()))
        return 0
    return ejecutar(rutas, limite=a.limite, presupuesto_min=a.presupuesto_min, sin_red=a.sin_red,
                    solo_ids=leer_ids(a.solo_ids) if a.solo_ids is not None else None)


if __name__ == "__main__":
    sys.exit(main())
