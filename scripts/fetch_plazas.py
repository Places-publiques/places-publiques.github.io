#!/usr/bin/env python3
"""Descarga las convocatorias vigentes del CIDO y genera los JSON estáticos de la web.

Solo biblioteca estándar. Importable: las funciones puras (normalizar, casar municipios,
haversine, guardarraíl) se prueban con unittest; ``main()`` solo se ejecuta como script.

Salida (en ``site/data/``):
- ``plazas.json``: convocatorias normalizadas, esquema compacto (ver docs/ESQUEMA-DATOS.md).
- ``municipios.json``: municipios de Cataluña compactos (lista del hogar).
- ``meta.json``: fecha de generación, recuentos, fuentes y licencias.

Reglas de seguridad:
- Si la fuente devuelve 0 registros o cae más de un 50 % respecto al JSON anterior, termina con
  rc != 0 y NO toca el JSON bueno.
- Escritura atómica (fichero temporal + rename).
- Salida determinista: mismo input, mismo output (orden por id, claves ordenadas, sin marcas de
  tiempo por registro). ``meta.json`` solo se reescribe si cambia algo más que la fecha.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

BASE_CIDO = "https://api.diba.cat/dadesobertes/cido/v1/"
URL_CIDO = BASE_CIDO + "oposicions?" + urllib.parse.urlencode([
    ("filter[idEstat]", "2,3"),
    ("page[limit]", "2000"),
    ("include", "institucio,documents"),
    ("sort", "id"),
])
USER_AGENT = "plazas-publicas-cat/1.0 (generador de datos abiertos; sin seguimiento)"
ESQUEMA = 1

PROVINCIAS_CAT = ("Barcelona", "Girona", "Lleida", "Tarragona")
# Rectángulo amplio de Cataluña (lat, lon).
RECT_CAT = (40.45, 42.95, 0.10, 3.40)

# --- Mapeos de códigos de la API del CIDO ------------------------------------------------

GRUPOS = {1: "A1", 2: "A2", 3: "C1", 4: "C2", 5: "AP", 6: None, 7: "A", 8: "B"}
VINCULOS = {
    5: "funcionario_carrera",
    12: "funcionario_interino",
    10: "laboral",  # el CIDO dice «Laboral»: no se afirma que sea fijo
    8: "laboral_temporal",
    13: "interino_temporal",
    2: "estatutario_fijo",
    3: "estatutario_temporal",
    6229878: "alta_direccion",
}
VINCULOS_TEXTO = {
    "funcionari": "funcionario_carrera",
    "funcionari de carrera": "funcionario_carrera",
    "funcionari interi": "funcionario_interino",
    "laboral": "laboral",
    "laboral temporal": "laboral_temporal",
    "interi o temporal": "interino_temporal",
    "estatutari fix": "estatutario_fijo",
    "estatutari temporal": "estatutario_temporal",
    "alta direccio": "alta_direccion",
}
ACCESOS = {2: "concurso", 4: "concurso_oposicion", 6: "oposicion", 15541162: "libre_designacion"}
ESTADOS = {3: "abierta", 2: "pendiente"}
ESTADOS_TEXTO = {"termini obert": "abierta", "pendent de termini": "pendiente"}

# Campo largo -> clave corta del JSON publicado (documentado en docs/ESQUEMA-DATOS.md).
CAMPOS_CORTOS = {
    "id": "id",
    "titulo": "t",
    "ente": "e",
    "tipo_ente": "te",
    "municipio": "m",
    "codi_idescat": "ci",
    "comarca": "co",
    "provincia": "pr",
    "sede_ente_municipio": "sm",
    "en_cataluna": "cat",
    "lat": "la",
    "lon": "lo",
    "geo_origen": "go",
    "grupo": "g",
    "vinculo": "v",
    "bolsa": "b",
    "acceso": "ac",
    "num_plazas": "n",
    "estado": "es",
    "fecha_publicacion": "fp",
    "fecha_ultima_publicacion": "fu",
    "inicio_plazo": "ip",
    "fin_plazo": "fin",
    "hora_fin_plazo": "hf",
    "observaciones_plazo": "op",
    "titulacion": "ti",
    "requisitos": "rq",
    "enlace_cido": "u",
    "enlace_convocatoria": "uc",
    "boletin_convocatoria": "bc",
    "enlace_tramite": "ut",
    "web_ente": "w",
    "expediente": "ex",
}

FUENTES = [
    {
        "id": "cido",
        "nombre": "CIDO – Diputació de Barcelona",
        "url": "https://cido.diba.cat/",
        "api": BASE_CIDO,
        "licencia": "CC BY 4.0",
        "licencia_url": "https://creativecommons.org/licenses/by/4.0/deed.es",
    },
    {
        "id": "municipios",
        "nombre": "Caps de municipi de Catalunya georeferenciats (ICGC) – Dades obertes de Catalunya",
        "url": "https://analisi.transparenciacatalunya.cat/Sector-P-blic/Caps-de-municipi-de-Catalunya-georeferenciats/wpyq-we8x",
        "licencia": "Llicència oberta d'ús d'informació – Catalunya",
        "actualizado": "2024-11-27",
    },
    {
        "id": "osm",
        "nombre": "OpenStreetMap (teselas del mapa)",
        "url": "https://www.openstreetmap.org/copyright",
        "licencia": "ODbL",
    },
]


class GuardarrailError(Exception):
    """La descarga parece incompleta: no se debe sobrescribir el JSON bueno."""


class FuenteError(Exception):
    """Respuesta de la fuente inválida o incoherente."""


# --- Nombres ------------------------------------------------------------------------------

_ARTICULOS = {"l'", "s'", "el", "la", "els", "les", "lo", "los", "sa", "ses", "es",
              "eth", "era", "eths", "eras"}
_RE_ART_INICIAL = re.compile(r"^(?:els|les|los|eths|eras|el|la|lo|sa|ses|es|eth|era)\s+")


def _es_articulo(texto: str) -> bool:
    return texto.strip().lower().replace("’", "'") in _ARTICULOS


def _sin_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto)
                   if unicodedata.category(c) != "Mn")


def normalizar_nombre(texto: str | None) -> str:
    """Clave de comparación para topónimos: sin acentos, apóstrofos, artículos ni puntuación."""
    if not texto:
        return ""
    s = str(texto).strip()
    for ap in ("’", "‘", "´", "`", "ʼ"):
        s = s.replace(ap, "'")
    # Forma del CIDO con el artículo entre paréntesis: «Hospitalet de Llobregat (L')».
    m = re.match(r"^(.*?)\s*\(([^()]*)\)\s*$", s)
    if m and _es_articulo(m.group(2)):
        s = f"{m.group(2)} {m.group(1)}"
    # Forma indexada del Nomenclàtor: «Masnou, el».
    m = re.match(r"^(.*?),\s*([^,]+)$", s)
    if m and _es_articulo(m.group(2)):
        s = f"{m.group(2)} {m.group(1)}"
    s = _sin_acentos(s).lower()
    s = s.replace("l·l", "ll").replace("l.l", "ll").replace("ŀl", "ll")
    s = re.sub(r"^(?:l|s)'\s*", "", s)
    s = _RE_ART_INICIAL.sub("", s)
    s = re.sub(r"\bsta\.?\s+", "santa ", s)
    s = re.sub(r"\bst\.?\s+", "sant ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return s.strip()


# --- Municipios ---------------------------------------------------------------------------

def indexar_municipios(municipios: list[dict]) -> dict:
    por_codigo, por_nombre = {}, {}
    for m in municipios:
        por_codigo[str(m["codi_idescat"]).zfill(6)] = m
        for campo in ("nombre", "nombre_indexado"):
            clave = normalizar_nombre(m.get(campo))
            if clave:
                por_nombre.setdefault(clave, m)
    largos = sorted(((k, m) for k, m in por_nombre.items() if len(k) >= 5),
                    key=lambda km: (-len(km[0]), km[0]))
    return {"por_codigo": por_codigo, "por_nombre": por_nombre, "largos": largos}


def casar_municipio(indice: dict, soc=None, nombre: str | None = None) -> dict | None:
    """Primero por código IDESCAT (``institucions.soc`` sin cero inicial); si no, por nombre."""
    if soc not in (None, ""):
        try:
            clave = str(int(soc)).zfill(6)
        except (TypeError, ValueError):
            clave = None
        if clave and clave in indice["por_codigo"]:
            return indice["por_codigo"][clave]
    clave = normalizar_nombre(nombre)
    if clave:
        return indice["por_nombre"].get(clave)
    return None


def municipio_en_texto(indice: dict, texto: str | None) -> dict | None:
    """Municipio de nombre más largo (≥5 caracteres) contenido como palabras en el texto."""
    norm = f" {normalizar_nombre(texto)} "
    if not norm.strip():
        return None
    for clave, m in indice["largos"]:
        if f" {clave} " in norm:
            return m
    return None


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def en_rectangulo_cataluna(lat, lon) -> bool:
    if lat is None or lon is None:
        return False
    return RECT_CAT[0] <= lat <= RECT_CAT[1] and RECT_CAT[2] <= lon <= RECT_CAT[3]


# --- Normalización ------------------------------------------------------------------------

def tipo_ente(ambit: str | None, ente: str | None) -> str:
    a = (ambit or "").strip().lower()
    e = (ente or "").strip()
    el = e.lower()
    if (a.startswith("cossos") or el.startswith("ministerio") or ", sme" in el
            or "banco de españa" in el):
        return "estado"
    if el.startswith("universitat"):
        return "universidad"
    if el.startswith("diputació") or a.startswith("diputacions"):
        return "diputacion"
    if (el.startswith("consell comarcal") or el.startswith("conselh generau")
            or a.startswith("consells")):
        return "consell_comarcal"
    if el.startswith("ajuntament") or a.startswith("municipis"):
        return "ayuntamiento"
    if a.startswith("administració autonòmica") or el.startswith("generalitat") or "catsalut" in el:
        return "generalitat"
    return "otros"


def _texto(v):
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _entero(v):
    if v in (None, ""):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _num(v):
    if v in (None, ""):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _clave_texto(v) -> str:
    return re.sub(r"\s+", " ", _sin_acentos(str(v or "")).lower()).strip()


def _grupo(attrs: dict, titulo: str) -> str | None:
    gid = _entero(attrs.get("idGrupTitulacio"))
    grupo = GRUPOS.get(gid) if gid is not None else None
    if grupo is None:
        m = re.search(r"\b(A1|A2|C1|C2)\b", titulo or "")
        if m:
            grupo = m.group(1)
    return grupo


def _vinculo(attrs: dict) -> str | None:
    vid = _entero(attrs.get("idTipusPersonal"))
    if vid in VINCULOS:
        return VINCULOS[vid]
    return VINCULOS_TEXTO.get(_clave_texto(attrs.get("tipusPersonal")))


def _acceso(attrs: dict) -> str | None:
    aid = _entero(attrs.get("idSistemaSeleccio"))
    if aid in ACCESOS:
        return ACCESOS[aid]
    t = _clave_texto(attrs.get("sistemaSeleccio"))
    if t.startswith("concurs oposicio") or t.startswith("concurs-oposicio"):
        return "concurso_oposicion"
    if t.startswith("lliure designacio"):
        return "libre_designacion"
    if t.startswith("oposicio"):
        return "oposicion"
    if t == "concurs" or t.startswith("concurs de merits"):
        return "concurso"
    return None


def _estado(attrs: dict) -> str | None:
    eid = _entero(attrs.get("idEstat"))
    if eid in ESTADOS:
        return ESTADOS[eid]
    return ESTADOS_TEXTO.get(_clave_texto(attrs.get("estat")))


_RE_TOPONIMO = re.compile(r"\((Barcelona|Girona|Lleida|Tarragona|Catalunya|Cataluña)\)")


def _documentos(item: dict, incluidos: dict) -> list[dict]:
    rel = ((item.get("relationships") or {}).get("documents") or {}).get("data") or []
    docs = []
    for ref in rel:
        d = incluidos.get(("oposicions-documents", str(ref.get("id"))))
        if d is not None:
            docs.append((str(ref.get("id")), d.get("attributes") or {}))
    return docs


_RE_HTTP = re.compile(r"^https?://\S+$", re.I)
MAX_DOCS_BASES = 3


def documentos_bases(docs: list) -> list[dict]:
    """Candidatos a documento de bases (para la base de sueldos), del mejor al peor.

    Prioridad: «Bases específiques» > «Bases» > «Convocatòria» o «Anunci de referència»;
    nunca resoluciones ni listas. Dentro de cada prioridad, el más reciente. Solo enlaces http(s).
    """
    cands = []
    for id_doc, d in docs:
        fase = _texto(d.get("fase")) or ""
        k = _clave_texto(fase)
        if "resolucio" in k or "llista" in k:
            continue
        if "bases especifiques" in k or "bases especificas" in k:
            prio = 0
        elif "bases" in k:
            prio = 1
        elif "convocat" in k or "anunci de referencia" in k:
            prio = 2
        else:
            continue
        c = {"id_doc": str(id_doc), "fase": fase, "fecha": _texto(d.get("dataPublicacio"))}
        for clave, campo in (("pdf", "urlPdf"), ("html", "urlHtml")):
            u = _texto(d.get(campo))
            if u and _RE_HTTP.match(u):
                c[clave] = u
        if "pdf" not in c and "html" not in c:
            continue
        cands.append((prio, c["fecha"] or "", _clave_id(c["id_doc"]), c))
    cands.sort(key=lambda x: (x[0], _invertir(x[1]), _invertir_id(x[2])))
    return [{k: v for k, v in c.items() if v is not None} for *_, c in cands[:MAX_DOCS_BASES]]


def _invertir(s: str) -> tuple:
    return tuple(-ord(ch) for ch in s) + (1,)


def _invertir_id(k: tuple) -> tuple:
    return (k[0], -k[1], _invertir(k[2]))


def normalizar_registro(item: dict, incluidos: dict, indice: dict) -> dict | None:
    """Convierte un recurso ``oposicions`` del CIDO al registro normalizado (campos largos)."""
    attrs = item.get("attributes") or {}
    estado = _estado(attrs)
    if estado is None:
        return None
    titulo = _texto(attrs.get("titol"))
    ente = _texto(attrs.get("institucioDesenvolupat"))
    tipo = tipo_ente(attrs.get("ambit"), ente)

    rel_inst = ((item.get("relationships") or {}).get("institucio") or {}).get("data")
    inst = {}
    if rel_inst:
        d = incluidos.get(("institucions", str(rel_inst.get("id"))))
        inst = (d or {}).get("attributes") or {}
    provincia_sede = _texto(inst.get("provincia"))
    en_cat = provincia_sede in PROVINCIAS_CAT
    muni = casar_municipio(indice, inst.get("soc"), inst.get("municipi")) if en_cat else None

    lat, lon = _num(attrs.get("latitud")), _num(attrs.get("longitud"))
    if en_cat and en_rectangulo_cataluna(lat, lon):
        geo = "sede_ente"
    elif en_cat and muni:
        lat, lon, geo = muni["lat"], muni["lon"], "centroide_municipio"
    else:
        lat = lon = None
        topo = _RE_TOPONIMO.search(titulo or "")
        if topo and topo.group(1) in ("Catalunya", "Cataluña"):
            geo = "cataluna_sin_municipio"
        elif topo:
            muni = casar_municipio(indice, None, topo.group(1))
            geo = "toponimo_titulo" if muni else "sin_ubicacion"
        elif tipo == "estado":
            geo = "estatal_sin_ubicacion"
        else:
            muni = municipio_en_texto(indice, ente)
            if muni:
                geo = "nombre_ente"
            else:
                geo = "cataluna_sin_municipio" if en_cat else "sin_ubicacion"
        if muni and geo in ("toponimo_titulo", "nombre_ente"):
            lat, lon = muni["lat"], muni["lon"]
        else:
            muni = None

    docs = _documentos(item, incluidos)
    conv = [(i, d) for i, d in docs if "convocat" in _clave_texto(d.get("fase"))]
    fechas_conv = sorted(d["dataPublicacio"] for _, d in conv if d.get("dataPublicacio"))
    ultima = max(conv, key=lambda x: (x[1].get("dataPublicacio") or "", x[0]), default=None)
    enlace_conv = boletin = None
    if ultima:
        enlace_conv = _texto(ultima[1].get("urlHtml")) or _texto(ultima[1].get("urlPdf"))
        boletin = _texto(ultima[1].get("butlleti"))

    num = _entero(attrs.get("numPlaces"))
    return {
        "id": f"cido-{item.get('id')}",
        "titulo": titulo,
        "ente": ente,
        "tipo_ente": tipo,
        "municipio": muni["nombre"] if muni else None,
        "codi_idescat": str(muni["codi_idescat"]).zfill(6) if muni else None,
        "comarca": muni["comarca"] if muni else None,
        "provincia": muni["provincia"] if muni else None,
        "sede_ente_municipio": _texto(inst.get("municipi")),
        "en_cataluna": en_cat,
        "lat": round(lat, 6) if lat is not None else None,
        "lon": round(lon, 6) if lon is not None else None,
        "geo_origen": geo,
        "grupo": _grupo(attrs, titulo),
        "vinculo": _vinculo(attrs),
        "bolsa": bool(attrs.get("borsaTreball")),
        "acceso": _acceso(attrs),
        "num_plazas": num if num and num > 0 else None,
        "estado": estado,
        "fecha_publicacion": fechas_conv[0] if fechas_conv else None,
        "fecha_ultima_publicacion": _texto(attrs.get("maxDataPublicacioDocument")),
        "inicio_plazo": _texto(attrs.get("dataInici")),
        "fin_plazo": _texto(attrs.get("dataFinalitzacio")),
        "hora_fin_plazo": _texto(attrs.get("horaFinalitzacio")),
        "observaciones_plazo": _texto(attrs.get("observacionsTermini")),
        "titulacion": _texto(attrs.get("titulacioRequerida")),
        "requisitos": _texto(attrs.get("altresRequisits") or attrs.get("altresRequisitis")),
        "enlace_cido": _texto(attrs.get("urlCido")),
        "enlace_convocatoria": enlace_conv,
        "boletin_convocatoria": boletin,
        "enlace_tramite": _texto(attrs.get("accesTramit")),
        "web_ente": _texto(attrs.get("urlWeb")),
        "expediente": _texto(attrs.get("expedient")),
    }


_RE_ID = re.compile(r"[0-9]+", re.ASCII)


def id_valido(item_id) -> bool:
    """Solo dígitos ASCII: el id acaba en atributos HTML y en URL de la web."""
    return item_id is not None and bool(_RE_ID.fullmatch(str(item_id)))


def _clave_id(item_id) -> tuple:
    s = str(item_id)
    return (0, int(s), s) if s.isdigit() else (1, 0, s)


def normalizar_respuestas(respuestas: list[dict], municipios: list[dict],
                          hoy: dt.date, docs_bases: dict | None = None) -> list[dict]:
    """Une las páginas, normaliza, descarta caducadas (fin_plazo < hoy) y ordena por id.

    Si se pasa ``docs_bases`` (dict), se rellena con los candidatos a documento de bases de cada
    convocatoria conservada (``documentos_bases``)."""
    datos, incluidos = {}, {}
    for r in respuestas:
        for item in r.get("data") or []:
            datos[str(item.get("id"))] = item
        for inc in r.get("included") or []:
            incluidos[(inc.get("type"), str(inc.get("id")))] = inc
    indice = indexar_municipios(municipios)
    hoy_iso = hoy.isoformat()
    salida = []
    for clave in sorted(datos, key=_clave_id):
        if not id_valido(clave):
            print(f"AVISO: se descarta un registro con id no numérico: {clave[:40]!r}",
                  file=sys.stderr)
            continue
        reg = normalizar_registro(datos[clave], incluidos, indice)
        if reg is None:
            continue
        if reg["fin_plazo"] and reg["fin_plazo"] < hoy_iso:
            continue
        salida.append(reg)
        if docs_bases is not None:
            cands = documentos_bases(_documentos(datos[clave], incluidos))
            if cands:
                docs_bases[reg["id"]] = cands
    return salida


def compactar(reg: dict) -> dict:
    """Claves cortas; se omiten los valores nulos y los booleanos falsos."""
    return {CAMPOS_CORTOS[k]: v for k, v in reg.items()
            if v is not None and v is not False}


def _dumps(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def serializar_plazas(registros: list[dict]) -> str:
    """Una convocatoria por línea (diffs legibles), claves ordenadas, sin marcas de tiempo."""
    lineas = [_dumps(compactar(r)) for r in registros]
    return '{"esquema":%d,"plazas":[\n' % ESQUEMA + ",\n".join(lineas) + "\n]}\n"


def serializar_documentos(docs: dict) -> str:
    """Documentos de bases por convocatoria: una por línea, orden por id, sin marcas de tiempo."""
    ids = sorted(docs, key=lambda i: _clave_id(i.removeprefix("cido-")))
    lineas = [_dumps(i) + ":" + _dumps(docs[i]) for i in ids]
    return '{"esquema":1,"docs":{\n' + ",\n".join(lineas) + "\n}}\n"


def serializar_municipios(fuente: dict) -> str:
    campos = ["codi_idescat", "nombre", "comarca", "provincia", "lat", "lon"]
    filas = sorted(([str(m["codi_idescat"]).zfill(6), m["nombre"], m["comarca"], m["provincia"],
                     m["lat"], m["lon"]] for m in fuente["municipios"]),
                   key=lambda f: (normalizar_nombre(f[1]), f[0]))
    cab = {
        "campos": campos,
        "fuente": "Caps de municipi de Catalunya georeferenciats (ICGC). Dades obertes de "
                  "Catalunya, dataset wpyq-we8x. Llicència oberta d'ús d'informació – Catalunya. "
                  "Fuente actualizada el 2024-11-27.",
    }
    cuerpo = ",\n".join(_dumps(f) for f in filas)
    return (_dumps(cab)[:-1] + ',"municipios":[\n' + cuerpo + "\n]}\n")


# --- Guardarraíl, escritura y meta --------------------------------------------------------

def comprobar_guardarrail(n_nuevo: int, n_previo: int | None) -> None:
    if n_nuevo <= 0:
        raise GuardarrailError("La fuente ha devuelto 0 convocatorias vigentes.")
    if n_previo and n_nuevo < n_previo * 0.5:
        raise GuardarrailError(
            f"Caída de más del 50 %: {n_nuevo} frente a {n_previo} en el JSON anterior.")


def contar_previos(ruta: Path) -> int | None:
    try:
        with open(ruta, encoding="utf-8") as f:
            return len(json.load(f).get("plazas") or [])
    except (OSError, ValueError, AttributeError):
        return None


def escribir_atomico(ruta: Path, texto: str) -> None:
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{ruta.name}.", suffix=".tmp", dir=ruta.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(texto)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, ruta)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _leer(ruta: Path) -> str | None:
    try:
        return Path(ruta).read_text(encoding="utf-8")
    except OSError:
        return None


def escribir_si_cambia(ruta: Path, texto: str) -> bool:
    if _leer(ruta) == texto:
        return False
    escribir_atomico(ruta, texto)
    return True


def construir_meta(registros: list[dict], generado: str, comprobado: str | None = None) -> dict:
    origenes = {}
    for r in registros:
        origenes[r["geo_origen"]] = origenes.get(r["geo_origen"], 0) + 1
    ubicados = sum(1 for r in registros if r["lat"] is not None)
    return {
        "esquema": ESQUEMA,
        "generado": generado,
        "comprobado": comprobado or generado,
        "actualizacion": "diaria",
        "n_registros": len(registros),
        "n_ubicados": ubicados,
        "n_sin_ubicacion": len(registros) - ubicados,
        "n_abiertas": sum(1 for r in registros if r["estado"] == "abierta"),
        "n_pendientes": sum(1 for r in registros if r["estado"] == "pendiente"),
        "geo_origen": dict(sorted(origenes.items())),
        "fuentes": FUENTES,
    }


def texto_meta(meta: dict) -> str:
    return json.dumps(meta, sort_keys=True, ensure_ascii=False, indent=1) + "\n"


# Con datos idénticos, «comprobado» se refresca como mucho cada ~2 días (47 h, por si el cron se
# adelanta unos minutos): la web avisa a partir de 4 días y así un día sin novedades no genera commit.
REFRESCO_COMPROBADO = dt.timedelta(hours=47)
_FECHAS_META = ("generado", "comprobado")


def _comprobado_caducado(previo: dict, ahora: dt.datetime) -> bool:
    valor = previo.get("comprobado")
    if not valor:  # meta.json anterior a este campo: se añade ya
        return True
    try:
        t = dt.datetime.fromisoformat(str(valor))
    except ValueError:
        return True
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return ahora - t >= REFRESCO_COMPROBADO


def actualizar_meta(ruta: Path, registros: list[dict], ahora: dt.datetime,
                    plazas_cambiadas: bool) -> bool:
    """Reescribe meta.json si cambió algo más que las fechas, o para refrescar ``comprobado``.

    - ``generado``: última vez que cambiaron los datos. Si ``plazas.json`` y el resto de meta no
      cambian, se conserva el anterior.
    - ``comprobado``: última ejecución correcta (la web mide con ella la antigüedad). Sin cambios
      en los datos se refresca solo si tiene 47 h o más, para no hacer un commit cada día.
    """
    previo_txt = _leer(ruta)
    previo = None
    if previo_txt:
        try:
            previo = json.loads(previo_txt)
        except ValueError:
            previo = None
    iso = ahora.isoformat(timespec="seconds")
    nuevo = construir_meta(registros, iso, iso)
    if isinstance(previo, dict) and not plazas_cambiadas:
        sin_fechas = lambda m: {k: v for k, v in m.items() if k not in _FECHAS_META}  # noqa: E731
        if sin_fechas(nuevo) == sin_fechas(previo):
            if not _comprobado_caducado(previo, ahora):
                return False
            nuevo["generado"] = previo.get("generado") or iso
    escribir_atomico(ruta, texto_meta(nuevo))
    return True


# --- Descarga -----------------------------------------------------------------------------

def _get_json(url: str, intentos: int = 3) -> dict:
    ultimo = None
    for n in range(intentos):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/vnd.api+json, application/json",
            })
            with urllib.request.urlopen(req, timeout=90) as resp:
                if resp.status != 200:
                    raise FuenteError(f"HTTP {resp.status}")
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError, FuenteError) as exc:
            ultimo = exc
            if n < intentos - 1:
                time.sleep(2 ** (n + 1))
    raise FuenteError(f"No se pudo descargar {url}: {ultimo}")


def descargar_cido(max_paginas: int = 10) -> list[dict]:
    """Una petición (limit 2000) y, si algún día hay más, sigue ``links.next`` hasta que falte."""
    paginas, url = [], URL_CIDO
    while url and len(paginas) < max_paginas:
        pagina = _get_json(url)
        paginas.append(pagina)
        url = ((pagina.get("links") or {}).get("next") or None)
        if isinstance(url, dict):
            url = url.get("href")
    if url:
        raise FuenteError("Demasiadas páginas: posible bucle en links.next")
    return paginas


def validar_respuestas(respuestas: list[dict]) -> None:
    if not respuestas:
        raise FuenteError("Respuesta vacía")
    total = ((respuestas[0].get("meta") or {}).get("totalResourceCount"))
    datos = [i for r in respuestas for i in (r.get("data") or [])]
    if total is not None and int(total) != len(datos):
        raise FuenteError(f"Recibidos {len(datos)} registros, la fuente anuncia {total}")
    for item in datos:
        a = item.get("attributes") or {}
        if not a.get("titol") or not a.get("urlCido") or a.get("idEstat") is None:
            raise FuenteError(f"Registro {item.get('id')} sin titol/urlCido/idEstat: "
                              "¿ha cambiado la API?")


# --- Orquestación -------------------------------------------------------------------------

def hoy_cataluna() -> dt.date:
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("Europe/Madrid")).date()
    except Exception:  # sin base de zonas horarias: UTC
        return dt.datetime.now(dt.timezone.utc).date()


def ejecutar(salida: Path, origen_municipios: Path, descargar, hoy: dt.date,
             ahora: dt.datetime, salida_docs: Path | None = None) -> int:
    salida = Path(salida)
    with open(origen_municipios, encoding="utf-8") as f:
        fuente_muni = json.load(f)
    escribir_si_cambia(salida / "municipios.json", serializar_municipios(fuente_muni))

    try:
        respuestas = descargar()
        validar_respuestas(respuestas)
    except Exception as exc:  # red, HTTP, JSON o validación
        print(f"ERROR fuente: {exc}", file=sys.stderr)
        return 2

    docs_bases = {}
    registros = normalizar_respuestas(respuestas, fuente_muni["municipios"], hoy, docs_bases)
    ruta_plazas = salida / "plazas.json"
    try:
        comprobar_guardarrail(len(registros), contar_previos(ruta_plazas))
    except GuardarrailError as exc:
        print(f"ERROR guardarraíl: {exc} No se sobrescribe {ruta_plazas.name}.", file=sys.stderr)
        return 3

    cambiadas = escribir_si_cambia(ruta_plazas, serializar_plazas(registros))
    meta_cambiada = actualizar_meta(salida / "meta.json", registros, ahora, cambiadas)
    if salida_docs is not None:
        Path(salida_docs).parent.mkdir(parents=True, exist_ok=True)
        escribir_si_cambia(Path(salida_docs), serializar_documentos(docs_bases))
    ubicados = sum(1 for r in registros if r["lat"] is not None)
    pct = 100.0 * ubicados / len(registros)
    print(f"OK: {len(registros)} convocatorias, {ubicados} ubicadas ({pct:.1f} %). "
          f"plazas.json {'actualizado' if cambiadas else 'sin cambios'}; "
          f"meta.json {'actualizado' if meta_cambiada else 'sin cambios'}.")
    return 0


def main() -> int:
    return ejecutar(
        salida=RAIZ / "site" / "data",
        origen_municipios=RAIZ / "docs-entrada" / "municipios-cat.json",
        descargar=descargar_cido,
        hoy=hoy_cataluna(),
        ahora=dt.datetime.now(dt.timezone.utc).replace(microsecond=0),
        salida_docs=RAIZ / "data-src" / "cido-documentos.json",
    )


if __name__ == "__main__":
    sys.exit(main())
