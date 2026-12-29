"""Lógica pura de la base de datos de sueldos (solo biblioteca estándar, sin red ni disco salvo
la lectura de las tablas oficiales en ``cargar_tablas``).

- Tablas oficiales (``data-src/tablas/*.csv``): carga y validación.
- Cálculo del bruto anual sin trienios: sueldo (12) + 2 pagas extra + CD × 14/12 + CE anual.
- Extractor de CD, CE, bruto y subgrupo desde el texto de las bases (``pdftotext -layout``).
- Reglas de ``tipo`` por convocatoria: ``bases`` > ``rpt`` > ``tabla`` > ``estimacion``.

Importes con ``Decimal`` y redondeo al céntimo (ROUND_HALF_UP) para que las cifras cuadren al
céntimo con las tablas oficiales.
"""

from __future__ import annotations

import csv
import re
import unicodedata
import urllib.parse
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

EXTRACTOR_VERSION = 7  # súbase al cambiar el extractor: la caché se reextrae (o se redescarga)
SUBGRUPOS = ("A1", "A2", "B", "C1", "C2", "AP")
SUBGRUPOS_ESTIMACION = ("A1", "A2", "C1", "C2", "AP")
# Intervalos de nivel de CD por subgrupo de la función pública catalana (A1 20–30, A2 16–26,
# C1 11–22, C2 9–18, AP 7–14); contienen los niveles de la taula general 2026 y los de la AGE.
# B no tiene intervalo propio: se admite de C1 a A2. Un nivel fuera del intervalo no es un CD
# del puesto y no se usa en ningún tipo (bases, rpt, tabla).
RANGO_CD = {"A1": (20, 30), "A2": (16, 26), "B": (11, 26), "C1": (11, 22), "C2": (9, 18), "AP": (7, 14)}
SUBGRUPOS_VI = ("A1", "A2", "A3", "B1", "C1", "C2", "D1", "D2", "E")
TIPOS = ("bases", "rpt", "tabla", "estimacion")
# «sin_dato»: entrada sin cifra (min y max null) con enlace a las bases o a la ficha del CIDO.
TIPO_SIN_DATO = "sin_dato"
# La estimación describe a funcionarios de administración general de la Generalitat: solo se
# aplica a vínculo funcionario (carrera o interino) de estos tipos de ente.
VINCULOS_ESTIMACION = ("funcionario_carrera", "funcionario_interino")
ENTES_ESTIMACION = ("generalitat", "ayuntamiento", "consell_comarcal", "diputacion")
ENTES_LOCALES = ("ayuntamiento", "consell_comarcal", "diputacion")
VINCULOS_LABORALES = ("laboral", "laboral_temporal")
AVISO_ESTIMACION = "referencia: Generalitat (administración general, funcionarios)"
AVISO_SIN_REFERENCIA = "sin referencia oficial aplicable a este vínculo o ente: consulta las bases"
AVISO_CE_REFERENCIA = "el CE de referencia (p90 de la taula general) no es una cifra oficial del puesto"
AVISO_CE_SIN_PERIODICIDAD = "periodicidad del CE no consta: se trata como CE no publicado"
AVISO_VARIOS = "Varios importes: consulta las bases"
AVISO_CE_PUNTOS = "CE en puntos, no convertido"
AVISO_CD_FUERA = "nivel de CD fuera del intervalo del subgrupo: no se usa"
AVISO_JORNADA_MIXTA = ("jornada parcial: el CE de las bases no se suma al sueldo y al CD de las tablas "
                       "(son de otra jornada)")
AVISO_BLOQUE_SUBGRUPO = "importe tomado del bloque del subgrupo"
AVISO_CE_PAGAS = "Las bases no dicen si el complemento se cobra en 12 o 14 pagas"
FICHERO_VI_ENTES = "gencat_laborals_vi_conveni_entes.csv"
CENT = Decimal("0.01")
CERO = Decimal(0)


class TablasError(Exception):
    """Falta la tabla general del año o una cifra clave: no se debe publicar nada."""


def q(x) -> Decimal:
    return Decimal(x).quantize(CENT, rounding=ROUND_HALF_UP)


def dec(s) -> Decimal | None:
    if s is None:
        return None
    try:
        return Decimal(str(s).strip())
    except (InvalidOperation, ValueError):
        return None


def es_url_http(u) -> bool:
    return isinstance(u, str) and re.match(r"^https?://\S+$", u.strip()) is not None


# ─────────────────────────────── Tablas oficiales ───────────────────────────────

def _leer_csv(ruta: Path) -> list[dict]:
    with open(ruta, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class Tablas:
    """Tablas oficiales cargadas y validadas. Atributos de solo lectura tras ``cargar_tablas``."""

    def __init__(self):
        self.anio = None
        self.fecha = None
        self.sueldos = {}        # (ambito, subgrupo) -> dict(sueldo, extra, trienio, trienio_extra)
        self.cd = {}             # nivel -> CD anual (12 mensualidades), Estado = Generalitat en 2026
        self.ce = {}             # (subgrupo, nivel) -> [CE mensual por fila] (taula general)
        self.taula_completa = []  # filas oficiales sou + CD + CE = total
        self.estimacion = {}     # (subgrupo, ambito_llocs) -> fila
        self.vi = {}             # subgrupo VI Conveni -> importes anuales
        self.vi_entes = frozenset()  # nombres exactos de entes en el ámbito del VI Conveni
        self.mossos = []
        self.urls = {}           # clave de fuente -> URL
        self.filas_generales = []  # para tablas_generales.csv
        self.filas_cd = []         # para niveles_cd.csv
        self.consultas = {}        # clave de fuente -> fecha_consulta

    def sueldo(self, ambito: str, subgrupo: str):
        s = self.sueldos.get((ambito, subgrupo))
        return (s["sueldo"], s["extra"]) if s else None

    def ce_taula(self, subgrupo: str, nivel: int) -> list[Decimal]:
        return list(self.ce.get((subgrupo, int(nivel)), []))

    def trienio_anual(self, subgrupo: str, ambito: str = "estado_age"):
        s = self.sueldos.get((ambito, subgrupo))
        return q(s["trienio"] + 2 * s["trienio_extra"]) if s else None


def _subgrupo(s: str) -> str:
    s = (s or "").strip().upper()
    return {"E_AP": "AP", "E": "AP"}.get(s, s)


def _exigir(cond, msg):
    if not cond:
        raise TablasError(msg)


def cargar_tablas(directorio: Path) -> Tablas:
    """Carga data-src/tablas. TablasError si falta la tabla general del año o una cifra clave."""
    d = Path(directorio)
    generales = sorted(d.glob("estado_*_sueldo_trienios.csv"))
    _exigir(generales, "Falta la tabla general del Estado (estado_<año>_sueldo_trienios.csv).")
    anio = max(int(re.search(r"estado_(\d{4})_", p.name).group(1)) for p in generales)
    nombres = {
        "estado": f"estado_{anio}_sueldo_trienios.csv",
        "estado_cd": f"estado_{anio}_complemento_destino.csv",
        "gencat_sou": f"gencat_funcionaris_{anio}_sou_trienis.csv",
        "gencat_cd": f"gencat_funcionaris_{anio}_cd.csv",
        "gencat_ce": f"gencat_funcionaris_{anio}_ce.csv",
        "gencat_taula": f"gencat_funcionaris_{anio}_taula_general_completa.csv",
        "estimacion": f"estimacion_rangos_grupo_gencat_rlt_{anio}.csv",
        "vi": f"gencat_laborals_vi_conveni_{anio}.csv",
        "mossos": f"rpt_mossos_{anio}.csv",
    }
    filas = {}
    for clave, nombre in nombres.items():
        ruta = d / nombre
        _exigir(ruta.is_file(), f"Falta la tabla oficial {nombre}.")
        filas[clave] = _leer_csv(ruta)
        _exigir(filas[clave], f"Tabla vacía: {nombre}.")
        for f in filas[clave]:
            _exigir(es_url_http(f.get("fuente_url")), f"{nombre}: fila sin fuente_url http(s).")
            _exigir(f.get("fecha_consulta"), f"{nombre}: fila sin fecha_consulta.")

    t = Tablas()
    t.anio = anio
    t.fecha = max(f["fecha_consulta"] for v in filas.values() for f in v)

    # Estado: sueldo, trienio y pagas extra por subgrupo.
    est = {}
    for f in filas["estado"]:
        _exigir(int(f["anio"]) == anio, f"{nombres['estado']}: año distinto de {anio}.")
        est.setdefault(_subgrupo(f["subgrupo"]), {})[f["concepto"]] = dec(f["importe_eur"])
        t.urls["sepg"] = f["fuente_url"]
        t.consultas["sepg"] = f["fecha_consulta"]
        t.filas_generales.append(_fila_general("estado_age", anio, _subgrupo(f["subgrupo"]), "",
                                               f["concepto"], f["importe_eur"], f["periodicidad"],
                                               "sepg", f.get("fuente_pagina")))
    for g in SUBGRUPOS:
        c = est.get(g, {})
        for k in ("sueldo", "sueldo_paga_extra", "trienio", "trienio_paga_extra"):
            _exigir(c.get(k) and c[k] > 0, f"Cifra clave ausente: Estado {g} {k}.")
        t.sueldos[("estado_age", g)] = {"sueldo": c["sueldo"], "extra": c["sueldo_paga_extra"],
                                        "trienio": c["trienio"], "trienio_extra": c["trienio_paga_extra"]}

    for f in filas["estado_cd"]:
        n = int(f["nivel"])
        t.cd[n] = dec(f["importe_anual_eur"])
        t.filas_cd.append({"ambito": "estado_age", "anio": anio, "nivel": n,
                           "importe_anual_eur": f["importe_anual_eur"], "fuente_id": "sepg",
                           "fuente_pagina": f.get("fuente_pagina") or ""})
    for n in range(1, 31):
        _exigir(t.cd.get(n) and t.cd[n] > 0, f"Cifra clave ausente: CD nivel {n}.")

    # Generalitat: ley de presupuestos (art. 26) y taula general.
    gen = {}
    for f in filas["gencat_sou"]:
        fuente = "gencat_llei" if f["ambito"].endswith("llei_art26") else "gencat_taula"
        t.urls[fuente] = f["fuente_url"]
        t.consultas[fuente] = f["fecha_consulta"]
        t.filas_generales.append(_fila_general(f["ambito"], anio, _subgrupo(f["subgrupo"]), "",
                                               f["concepto"], f["importe_eur"], f["periodicidad"],
                                               fuente, f.get("fuente_pagina")))
        if f["ambito"] == "gencat_funcionaris_llei_art26":
            gen.setdefault(_subgrupo(f["subgrupo"]), {})[f["concepto"]] = dec(f["importe_eur"])
    for g in SUBGRUPOS:
        c = gen.get(g, {})
        for k in ("sou_base_anual", "sou_paga_extraordinaria", "trienni_anual", "trienni_paga_extraordinaria"):
            _exigir(c.get(k) and c[k] > 0, f"Cifra clave ausente: Generalitat {g} {k}.")
        t.sueldos[("gencat_funcionaris", g)] = {
            "sueldo": c["sou_base_anual"], "extra": c["sou_paga_extraordinaria"],
            "trienio": c["trienni_anual"], "trienio_extra": c["trienni_paga_extraordinaria"]}

    for f in filas["gencat_cd"]:
        n = int(f["nivel"])
        v = dec(f["importe_anual_eur"])
        if f["ambito"] == "gencat_funcionaris_llei_art26":
            _exigir(v == t.cd.get(n), f"CD nivel {n}: la Generalitat no coincide con el Estado.")
            t.filas_cd.append({"ambito": "gencat_funcionaris", "anio": anio, "nivel": n,
                               "importe_anual_eur": f["importe_anual_eur"], "fuente_id": "gencat_llei",
                               "fuente_pagina": f.get("fuente_pagina") or ""})

    for f in filas["gencat_ce"]:
        nivel_txt = f["nivel"].strip()
        g = _subgrupo(f["subgrupo"])
        cat = f"nivell {nivel_txt} fila {f['orden_fila_mismo_nivel']}"
        t.filas_generales.append(_fila_general("gencat_funcionaris_taula_general", anio, g, cat,
                                               "complement_especific", f["ce_mensual_eur"],
                                               "mensual_14_pagas", "gencat_taula", f.get("fuente_pagina")))
        if nivel_txt.endswith("*"):  # secretaría de alto cargo: no es referencia general
            continue
        t.ce.setdefault((g, int(nivel_txt)), []).append(dec(f["ce_mensual_eur"]))
    _exigir(t.ce, "Taula general sin filas de CE.")

    for f in filas["gencat_taula"]:
        nivel_txt = f["nivel"].strip()
        t.taula_completa.append({
            "subgrupo": _subgrupo(f["subgrupo"]), "nivel": int(nivel_txt.rstrip("*")),
            "secretaria": nivel_txt.endswith("*"), "fila": int(f["orden_fila_mismo_nivel"]),
            "sou_mensual": dec(f["sou_mensual_eur"]), "cd_mensual": dec(f["cd_mensual_eur"]),
            "ce_mensual": dec(f["ce_mensual_eur"]), "total_anual": dec(f["total_anual_eur"]),
            "fuente_url": f["fuente_url"]})
    # Comprobación fuerte: la fórmula reproduce al céntimo el total anual oficial de cada fila.
    for f in t.taula_completa:
        b = bruto_funcionario(t, "gencat_funcionaris", f["subgrupo"], f["nivel"], f["ce_mensual"] * 14)
        _exigir(b["bruto"] == f["total_anual"],
                f"Taula general {f['subgrupo']}-{f['nivel']}: {b['bruto']} ≠ {f['total_anual']}.")

    for f in filas["estimacion"]:
        t.estimacion[(_subgrupo(f["subgrupo"]), f["ambito_llocs"])] = {
            "n": int(f["n_llocs"]), "nivel_p10": int(f["nivel_p10"]), "nivel_p50": int(f["nivel_p50"]),
            "nivel_p90": int(f["nivel_p90"]), "p10": dec(f["bruto_p10_eur"]),
            "p50": dec(f["bruto_p50_eur"]), "p90": dec(f["bruto_p90_eur"]), "fuente_url": f["fuente_url"]}
        t.urls["gencat_rlt"] = f["fuente_url"]
        t.consultas["gencat_rlt"] = f["fecha_consulta"]
    for g in SUBGRUPOS_ESTIMACION:
        e = t.estimacion.get((g, "cos_AG"))
        _exigir(e and e["p10"] > 0 and e["p50"] >= e["p10"], f"Cifra clave ausente: estimación {g}.")

    vi = {}
    for f in filas["vi"]:
        t.urls["gencat_vi"] = f["fuente_url"]
        t.consultas["gencat_vi"] = f["fecha_consulta"]
        per = f["periodicidad"]
        concepto = f["concepto"]
        if per.startswith("anual"):
            concepto += "_anual"
        elif per.startswith("mensual"):
            concepto += "_mensual"
        t.filas_generales.append(_fila_general("gencat_laborals_vi_conveni", anio, f["grupo"],
                                               f["categoria"], concepto, f["importe_eur"], per,
                                               "gencat_vi", f.get("fuente_pagina")))
        if f["categoria"] == "subgrup":
            vi.setdefault(f["grupo"], {})[concepto] = dec(f["importe_eur"])
    for g in SUBGRUPOS_VI:
        c = vi.get(g, {})
        for k in ("sou_base_anual", "complement_de_grup_anual", "total_retribucions_basiques_anual"):
            _exigir(c.get(k) and c[k] > 0, f"Cifra clave ausente: VI Conveni {g} {k}.")
        _exigir(c["sou_base_anual"] + c["complement_de_grup_anual"] == c["total_retribucions_basiques_anual"],
                f"VI Conveni {g}: sou base + complement de grup ≠ total.")
        t.vi[g] = {"sou_base": c["sou_base_anual"], "complement_grup": c["complement_de_grup_anual"],
                   "total": c["total_retribucions_basiques_anual"]}

    for f in filas["mossos"]:
        t.urls["gencat_mossos"] = f["fuente_url"]
        t.consultas["gencat_mossos"] = f["fecha_consulta"]
        t.mossos.append({"denominacion": f["denominacion"].strip(), "subgrupo": _subgrupo(f["subgrupo"]),
                         "nivel_cd": int(f["nivel_cd"]) if f["nivel_cd"].strip() else None,
                         "ce_anual": dec(f["ce_anual_eur"]),
                         "fuente_url": f["fuente_url"]})
    for clave in ("sepg", "gencat_llei", "gencat_taula", "gencat_rlt", "gencat_vi", "gencat_mossos"):
        _exigir(es_url_http(t.urls.get(clave)), f"Sin URL de la fuente {clave}.")
    # Lista explícita de entes en el ámbito del VI Conveni (opcional: sin ella no hay «tabla» VI).
    ruta_vi = d / FICHERO_VI_ENTES
    if ruta_vi.is_file():
        entes = set()
        for f in _leer_csv(ruta_vi):
            _exigir(es_url_http(f.get("fuente_url")), f"{FICHERO_VI_ENTES}: fila sin fuente_url http(s).")
            entes.add(f["ente"].strip())
        t.vi_entes = frozenset(entes)
    return t


def _fila_general(ambito, anio, subgrupo, categoria, concepto, importe, periodicidad, fuente_id, pagina):
    return {"ambito": ambito, "anio": anio, "subgrupo": subgrupo, "categoria": categoria or "",
            "concepto": concepto, "importe_eur": str(dec(importe)), "periodicidad": periodicidad,
            "fuente_id": fuente_id, "fuente_pagina": pagina or ""}


# ─────────────────────────────── Cálculo ───────────────────────────────

def bruto_anual(sueldo_12, extra, cd_anual, ce_anual) -> Decimal:
    """bruto = sueldo (12 mensualidades) + 2 × paga extra + CD × 14/12 + CE anual."""
    return q(Decimal(sueldo_12) + 2 * Decimal(extra) + q(Decimal(cd_anual) * 14 / 12) + Decimal(ce_anual))


def bruto_funcionario(t: Tablas, ambito: str, subgrupo: str, nivel: int, ce_anual) -> dict:
    s = t.sueldos[(ambito, subgrupo)]
    cd = q(t.cd[int(nivel)] * 14 / 12)
    desglose = {"sueldo": q(s["sueldo"]), "extras": q(2 * s["extra"]), "cd": cd}
    if ce_anual is not None:
        desglose["ce"] = q(ce_anual)
    return {"bruto": bruto_anual(s["sueldo"], s["extra"], t.cd[int(nivel)], ce_anual or CERO),
            "desglose": desglose}


def p90_rango(valores) -> Decimal | None:
    """Percentil 90 por rango más cercano (con 9 valores o menos, es el máximo)."""
    v = sorted(valores)
    if not v:
        return None
    k = -(-9 * len(v) // 10)  # ceil(0,9 · n)
    return v[k - 1]


def ambito_tabla(tipo_ente: str | None) -> str:
    """Estado → tablas del Estado; Generalitat y entes locales → tablas de la Generalitat
    (en 2026 coinciden al céntimo con las del Estado; cada ente local puede fijar su CE)."""
    return "estado_age" if tipo_ente == "estado" else "gencat_funcionaris"


def extraccion_vacia(url=None, **extra) -> dict:
    ex = {"url": url, "formato": None, "cd": [], "ce": [], "ce_puntos": [], "ce_pagas": [], "bruto": [],
          "brutos_jornada": [], "grupo": [],
          "vi_conveni": False, "subgrupo_vi": [], "jornadas": False, "jornada": None, "codigos_lloc": [],
          "metodo": "documento", "fragmento": "", "avisos": [], "descartados": 0}
    ex.update(extra)
    return ex


def _f(x) -> float:
    return float(q(x))


def _ce_unicos(ces):
    vistos = {}
    for v, per, inf in ces:
        vistos.setdefault(round(float(v), 2), (round(float(v), 2), per, bool(inf)))
    return list(vistos.values())


def nivel_cd_valido(subgrupo: str | None, nivel: int) -> bool:
    lo, hi = RANGO_CD.get(subgrupo, (1, 30))
    return lo <= int(nivel) <= hi


def estimacion_aplicable(reg: dict) -> bool:
    """La referencia de la RLT (funcionarios de administración general) solo vale para vínculo
    funcionario de la Generalitat, ayuntamientos, consells comarcals y diputaciones."""
    return reg.get("v") in VINCULOS_ESTIMACION and reg.get("te") in ENTES_ESTIMACION


_JORNADA_DE_LAS_BASES = object()  # salida(): por defecto, la jornada parcial extraída de las bases


def calcular_plaza(reg: dict, ex: dict | None, t: Tablas, rpt: dict) -> dict | None:
    """Entrada de sueldo de una convocatoria o None si no hay grupo preciso.

    Devuelve {min, max, tipo, desglose, fuente_url, avisos, fuentes, subgrupo, nivel_cd,
    ce_anual, bruto_publicado, categoria}. Importes en €/año (float con 2 decimales).
    """
    g = reg.get("g")
    te = reg.get("te")
    amb = ambito_tabla(te)
    avisos = []
    sub = g if g in SUBGRUPOS else None
    ex = ex or None
    if ex and sub is None and g in (None, "A"):
        cands = sorted({_subgrupo(x) for x in ex.get("grupo") or []})
        if len(cands) == 1 and (g is None or cands[0] in ("A1", "A2")) and cands[0] in SUBGRUPOS:
            sub = cands[0]
            avisos.append("subgrupo tomado de las bases")
    url_bases = ex.get("url") if ex and es_url_http(ex.get("url")) else None
    base = {"subgrupo": sub, "nivel_cd": None, "ce_anual": None, "bruto_publicado": None,
            "categoria": None, "fuentes": []}

    def salida(tipo, mn, mx, desglose, fuente_url, fuentes, jornada=_JORNADA_DE_LAS_BASES):
        if jornada is _JORNADA_DE_LAS_BASES:
            jornada = ex.get("jornada") if ex else None
        if jornada and tipo != TIPO_SIN_DATO:  # Regla 5: la jornada va junto a la cifra
            desglose = dict(desglose, jornada=jornada)
            if base["bruto_publicado"] is None:
                avisos.append(f"jornada parcial ({jornada}): cifra calculada a jornada completa")
            else:
                avisos.append(f"jornada parcial ({jornada})")
        av = list(dict.fromkeys(avisos + (ex.get("avisos") if ex else [])))
        r = dict(base)
        r.update({"tipo": tipo, "min": None if mn is None else _f(mn), "max": None if mx is None else _f(mx),
                  "desglose": {k: (_f(v) if isinstance(v, (Decimal, int, float)) else v)
                               for k, v in desglose.items()},
                  "fuente_url": fuente_url, "avisos": av, "fuentes": fuentes})
        return r

    def sin_dato():
        url = url_bases or (reg.get("u") if es_url_http(reg.get("u")) else None)
        if url is None:
            return None
        fuentes = ["bases:" + str(ex.get("id_doc") or reg.get("id"))] if url_bases else []
        return salida(TIPO_SIN_DATO, None, None, {}, url, fuentes)

    if url_bases:
        brutos = sorted({round(float(b), 2) for b in ex.get("bruto") or []})
        cds_extraidos = sorted({int(c) for c in ex.get("cd") or []})
        cds = [c for c in cds_extraidos if nivel_cd_valido(sub, c)]
        if len(cds) < len(cds_extraidos):
            avisos.append(AVISO_CD_FUERA)
        ces = _ce_unicos(ex.get("ce") or [])
        fuente_bases = ["bases:" + str(ex.get("id_doc") or reg.get("id"))]
        dos_jornadas = len(brutos) == 2 and bool(ex.get("jornadas"))
        # Regla 4: varios importes sin asignación inequívoca al puesto (por denominación o código).
        # El bloque del subgrupo no ata el importe al puesto: tampoco basta.
        # Los CD se cuentan todos (uno fuera del intervalo del subgrupo suele ser de otra plaza).
        varios = ((len(brutos) > 1 and not dos_jornadas) or len(cds_extraidos) > 1 or len(ces) > 1
                  or AVISO_BLOQUE_SUBGRUPO in (ex.get("avisos") or []))
        # 1) bases: bruto anual publicado (uno, o dos si son dos jornadas)
        if not varios and (len(brutos) == 1 or dos_jornadas):
            if len(brutos) == 2:
                avisos.append("dos jornadas: se muestran las dos cifras")
            base["bruto_publicado"] = brutos[-1]
            pares = ex.get("brutos_jornada") or []
            if len(brutos) == 2 and len(pares) == 2 and sorted(p[0] for p in pares) == brutos:
                # J-B2: cada importe con su jornada. La jornada que acompaña a la cifra (la que
                # usan el filtro y el orden, el máximo) es la del importe mayor, solo si es parcial.
                horas = a_decimal(str(pares[0][1]).split(" ")[0])
                return salida("bases", Decimal(str(brutos[0])), Decimal(str(brutos[-1])),
                              {"jornadas": [{"jornada": j, "bruto": b} for b, j in pares]},
                              url_bases, fuente_bases + _fuentes_tabla(amb),
                              jornada=pares[0][1] if horas < 35 else None)
            if len(cds) == 1:
                base["nivel_cd"] = cds[0]
            desglose = {}
            # El desglose CD + CE solo si la fórmula reproduce el bruto publicado (±1 %): así
            # también se confirma una periodicidad del CE que el texto no dice.
            if len(brutos) == 1 and len(cds) == 1 and len(ces) == 1 and sub and (amb, sub) in t.sueldos \
                    and 1 <= cds[0] <= 30:
                v, per, inferida = ces[0]
                b = bruto_funcionario(t, amb, sub, cds[0], Decimal(str(v)) * (14 if per == "mensual" else 1))
                publicado = Decimal(str(brutos[0]))
                if abs(b["bruto"] - publicado) <= publicado / 100:
                    desglose = b["desglose"]
                    base["ce_anual"] = float(b["desglose"]["ce"])
                    if inferida:
                        avisos.append("periodicidad del CE confirmada por el bruto de las bases")
            return salida("bases", Decimal(str(brutos[0])), Decimal(str(brutos[-1])), desglose,
                          url_bases, fuente_bases + _fuentes_tabla(amb))
        # Regla 3: CE sin «mensual» ni «anual» en el texto → CE no publicado (sin cifra cerrada).
        if not varios and len(ces) == 1 and ces[0][2]:
            avisos.append(AVISO_CE_SIN_PERIODICIDAD)
            ces = []
        # 1b) bases: CD + CE (el sueldo sale de la tabla del ámbito)
        if not varios and len(cds) == 1 and len(ces) == 1 and sub and (amb, sub) in t.sueldos \
                and 1 <= cds[0] <= 30:
            if ex.get("jornada"):
                # El CE de unas bases de jornada parcial no se suma al sueldo y al CD de las tablas,
                # que son de jornada completa: no se puede calcular todo a la misma jornada.
                avisos.append(AVISO_JORNADA_MIXTA)
                avisos.append(AVISO_VARIOS)
                return sin_dato()
            v, per, _ = ces[0]
            pagas = sorted(set(ex.get("ce_pagas") or []))
            if per == "mensual" and pagas not in ([12], [14]):
                # J-B1: CE mensual y las bases no dicen en cuántas pagas (ni hay bruto que lo
                # confirme): rango con CE × 12 y CE × 14; el CE no se presenta como cifra cerrada.
                b12 = bruto_funcionario(t, amb, sub, cds[0], Decimal(str(v)) * 12)
                b14 = bruto_funcionario(t, amb, sub, cds[0], Decimal(str(v)) * 14)
                desglose = {k: b14["desglose"][k] for k in ("sueldo", "extras", "cd")}
                desglose.update(ce_min=b12["desglose"]["ce"], ce_max=b14["desglose"]["ce"])
                base["nivel_cd"] = cds[0]
                avisos.append(AVISO_CE_PAGAS)
                return salida("bases", b12["bruto"], b14["bruto"], desglose, url_bases,
                              fuente_bases + _fuentes_tabla(amb))
            ce_anual = Decimal(str(v)) * (pagas[0] if per == "mensual" else 1)
            b = bruto_funcionario(t, amb, sub, cds[0], ce_anual)
            base.update({"nivel_cd": cds[0], "ce_anual": _f(ce_anual)})
            return salida("bases", b["bruto"], b["bruto"], b["desglose"], url_bases,
                          fuente_bases + _fuentes_tabla(amb))
        # 2) rpt: cruce inequívoco por código de puesto con la RLT de la Generalitat
        if te == "generalitat" and ex.get("codigos_lloc"):
            codigos = [c for c in sorted(set(ex["codigos_lloc"])) if c in rpt]
            if len(codigos) == 1:
                p = rpt[codigos[0]]
                ps = _subgrupo(p.get("subgrupo"))
                # cruce inequívoco: mismo subgrupo y, si las bases dan el CD, mismo nivel
                if (ps in SUBGRUPOS and (sub is None or ps == sub) and p.get("nivel_cd")
                        and nivel_cd_valido(ps, p["nivel_cd"])
                        and p.get("ce_anual_eur") is not None
                        and (not cds or cds == [int(p["nivel_cd"])])):
                    b = bruto_funcionario(t, "gencat_funcionaris", ps, int(p["nivel_cd"]),
                                          Decimal(str(p["ce_anual_eur"])))
                    base.update({"subgrupo": ps, "nivel_cd": int(p["nivel_cd"]),
                                 "ce_anual": float(p["ce_anual_eur"]), "categoria": p.get("cuerpos")})
                    url_fila = t.urls["gencat_rlt"] + "?codi=" + urllib.parse.quote(codigos[0], safe="")
                    return salida("rpt", b["bruto"], b["bruto"], b["desglose"], url_fila,
                                  ["gencat_rlt"] + fuente_bases + _fuentes_tabla("gencat_funcionaris"))
        if varios:  # ni tabla ni estimación por debajo: sin cifra, a las bases
            avisos.append(AVISO_VARIOS)
            return sin_dato()
        # 3a) tabla: las bases dan solo el CD. No es un sueldo cerrado: «desde» el mínimo sin CE,
        #     sin máximo; el p90 del CE de la taula general solo va como referencia en el desglose.
        #     Al personal laboral de entes locales no se le supone el sueldo base de funcionario
        #     (decisión m3): sin importe en las bases, va a «sin_dato» aunque haya CD.
        laboral_local = te in ENTES_LOCALES and reg.get("v") in VINCULOS_LABORALES
        if len(cds) == 1 and not ces and sub and (amb, sub) in t.sueldos and 1 <= cds[0] <= 30 \
                and not laboral_local:
            b = bruto_funcionario(t, amb, sub, cds[0], None)
            p90 = p90_rango(t.ce_taula(sub, cds[0]))
            desglose = dict(b["desglose"], ce=None)
            puntos = sorted(set(ex.get("ce_puntos") or []))
            if len(puntos) == 1:  # m1: el CE viene en puntos; no se convierte a euros
                desglose["ce_puntos"] = puntos[0]
                avisos.append(AVISO_CE_PUNTOS)
            else:
                avisos.append("CE no publicado")
            if p90 is not None:
                desglose["ce_referencia_p90"] = q(p90 * 14)
                avisos.append(AVISO_CE_REFERENCIA)
            base.update({"nivel_cd": cds[0], "incompleto": True})
            return salida("tabla", b["bruto"], None, desglose, url_bases,
                          fuente_bases + _fuentes_tabla(amb) + ["gencat_taula"])
        # 3b) tabla: laborales del VI Conveni de la Generalitat identificados sin ambigüedad
        subs_vi = sorted(set(ex.get("subgrupo_vi") or []))
        if (ex.get("vi_conveni") and te == "generalitat" and (reg.get("e") or "").strip() in t.vi_entes
                and reg.get("v") in ("laboral", "laboral_temporal")
                and len(subs_vi) == 1 and subs_vi[0] in t.vi):
            c = t.vi[subs_vi[0]]
            base.update({"subgrupo": subs_vi[0], "categoria": f"VI Conveni, subgrup {subs_vi[0]}"})
            return salida("tabla", c["total"], c["total"],
                          {"sueldo": c["sou_base"], "complemento_grupo": c["complement_grup"]},
                          t.urls["gencat_vi"], ["gencat_vi"] + fuente_bases)

    # 4) estimación por subgrupo (administración general de la RLT de la Generalitat): solo
    #    funcionarios de la Generalitat, ayuntamientos, consells y diputaciones.
    if estimacion_aplicable(reg):
        if sub in SUBGRUPOS_ESTIMACION:
            e = t.estimacion[(sub, "cos_AG")]
            avisos.append(AVISO_ESTIMACION)
            return salida("estimacion", e["p10"], e["p50"], {}, e["fuente_url"], ["gencat_rlt"])
        if g == "A" and sub is None:
            a2 = t.estimacion[("A2", "cos_AG")]
            a1 = t.estimacion[("A1", "cos_AG")]
            avisos.append("grupo sin precisar")
            avisos.append(AVISO_ESTIMACION)
            return salida("estimacion", a2["p10"], a1["p50"], {}, a1["fuente_url"], ["gencat_rlt"])
        return None  # funcionario sin grupo preciso: sin entrada («sin grupo»)
    # 5) resto (laborales, estatutarios, alta dirección, Estado o entes sin nivel en las bases):
    #    sin cifra, con enlace a las bases o, si no hay, a la ficha del CIDO.
    avisos.append(AVISO_SIN_REFERENCIA)
    return sin_dato()


def _fuentes_tabla(ambito: str) -> list[str]:
    return ["sepg"] if ambito == "estado_age" else ["gencat_llei", "gencat_taula"]


# ─────────────────────────────── Extractor ───────────────────────────────

NUM = r"(\d{1,3}(?:\.\d{3})+,\d{1,2}|\d+\.\d{2}(?!\d)|\d{1,3}(?:[.\s]\d{3})*(?:,\d{1,2})?|\d+(?:,\d{1,2})?)"
EUR = r"\s*(?:€|euros?|eur\b)"
_DEST = r"(?:destinaci[óo]|destino|dest[íi])"
_COMP = r"(?:complement|complemento)"
P_CD = [
    re.compile(r"nivel+\s+(?:de\s+)?" + _COMP + r"\s+(?:de\s+)?" + _DEST + r"\b\s*(?:\(\s*CD\s*\))?\s*[:\-]?\s*(?:nivel+\s*)?\(?\s*(\d{1,2})\b(?![.,]\d{3})", re.I),
    re.compile(_COMP + r"\s+(?:de\s+)?" + _DEST + r"\b\s*(?:\(\s*CD\s*\))?\s*[:\-]?\s*(?:corresponent\s+al\s+|correspondiente\s+al\s+|de\s+)?nivel+\s*[:\-]?\s*(\d{1,2})\b", re.I),
    re.compile(_COMP + r"\s+(?:de\s+)?" + _DEST + r"\b\s*[:\-]?\s*(\d{1,2})\b(?![.,]\d)", re.I),
    re.compile(r"\bnivel+\s+(?:de\s+)?CD\s*[:\-]?\s*(\d{1,2})\b", re.I),
    re.compile(r"\bnivel+\s*(\d{1,2})\s+(?:de\s+)?" + _COMP + r"\s+(?:de\s+)?(?:destinaci[óo]|destino)", re.I),
    re.compile(r"\bnivel+\s+(?:de\s+)?dest[íi](?:naci[óo])?\b\s*[:\-]?\s*(\d{1,2})\b", re.I),
    re.compile(r"\bnivel\s+(?:de\s+)?destino\s*[:\-]?\s*(\d{1,2})\b", re.I),
    re.compile(r"\bnivel+\s*(?:CD|C\.D\.)\s*[:\-]?\s*(\d{1,2})\b", re.I),
    re.compile(r"\bsubgrup\s+i\s+nivell\s*:\s*(?:A1|A2|B|C1|C2|AP|E)\s*[-–]\s*(\d{1,2})\b", re.I),
    re.compile(r"\bCD\s*/\s*CE\s*[:\-]?\s*(\d{1,2})\b"),
    # Fichas ATRI en una sola línea: «Nivell: 24.3 Complement específic…» (seguido de otro campo)
    re.compile(r"\bNivell\s*:\s*(\d{2})(?:[.,]\d)?\s+(?=(?:Complement|Jornada|Horari|Tipus|R[èe]gim|Retribuci|Localitat|Unitat|Subgrup|Grup|Cos\b|Escala|Dedicaci))"),
]
# La sigla sola («CD: 18», «CD 26») exige separador y contexto retributivo cerca: «limfòcits CD4»
# o «CD 4 inferior a 200 cèl./μl» (exclusiones médicas) no son un complemento de destino.
P_CD_SIGLA = re.compile(r"\bCD(?:\s*[:\-]\s*|\s+)(?:nivel+\s*)?(\d{1,2})\b(?![.,]\d)")
P_CONTEXTO_CD = re.compile(r"nivel|complement|retribu|dest[íi]|destino|\bsou\b|sueldo|salari|subgrup|\bgrup|"
                           r"\bCE\b|espec[íi]fic", re.I)
# Fichas ATRI por líneas: «Nivell: 21» o «Nivell: 24.3» (2 dígitos: «Nivell: 3.1» es nivel laboral)
P_CD_LINEA = re.compile(r"(?mi)^\s*Nivell\s*:\s*(\d{2})(?:[.,]\d+)?\s*$")
P_CE = re.compile(_COMP + r"\s+espec[íi]fic[o]?\b(?:(?!\n\n).){0,120}?" + NUM + EUR, re.I | re.S)
# CE en puntos (Reus: «Complement específic: 608 punts (20,97 euros/punt)»): no se convierte a euros.
P_CE_PUNTOS = re.compile(_COMP + r"\s+espec[íi]fic[o]?\b(?:(?!\n\n).){0,60}?(?<![\d.,])"
                         r"((?:\d{1,3}(?:\.\d{3})+|\d{1,4})(?:,\d{1,2})?)\s*(?:punts|puntos)\b", re.I | re.S)
P_POR_PUNTO = re.compile(r"\s*/\s*punt", re.I)
# Número de pagas del CE dicho por las bases junto al importe: «distribuïts en 14 pagues», «(12 pagues)».
P_CE_PAGAS = re.compile(r"\b(12|14|dotze|catorze|doce|catorce)\s+(?:pagues|pagas|mensualitats|mensualidades)\b", re.I)
NUM_PAGAS = {"12": 12, "14": 14, "dotze": 12, "doce": 12, "catorze": 14, "catorce": 14}
# «CE: 1+ (860,38)»: código del puesto y el importe mensual entre paréntesis
P_CE_PAREN = re.compile(r"\bCE\s*:\s*[\w+.]{1,6}\s*\(\s*" + NUM + r"\s*(?:€|euros?)?\s*\)")
P_BRUTO = [
    re.compile(r"(?:retribuci[óo]n?s?|sou|salari[os]?|remuneraci[óo]n?|salario)\s+(?:\w+\s+){0,4}?(?:brut[ao]?s?\s+)?(?:anual|íntegr[ao]s?\s+anual)\w*(?:(?!\n\n).){0,80}?" + NUM + EUR, re.I | re.S),
    re.compile(NUM + EUR + r"\s*(?:\w+\s+){0,3}?(?:bruts?|brutos?|íntegres?)\s+(?:anuals?|anuales?|a l.any|al año)", re.I),
    re.compile(r"(?:brut|bruto|bruta)\s+anual\w*(?:(?!\n\n).){0,60}?" + NUM + EUR, re.I | re.S),
    re.compile(r"(?:import|importe|retribuci\w+|sou|salari\w*)\s+anual\w*\s+brut\w*\s*[:\-]?\s*(?:de\s+)?" + NUM + EUR, re.I),
    re.compile(r"(?:import|importe)\s+brut\w*\s+anual\w*\s*[:\-]?\s*(?:de\s+)?" + NUM + EUR, re.I),
    re.compile(NUM + r"\s*€?\s*(?:euros?)?\s*brut\w*\s+(?:any|anuals?)\b", re.I),
]
# Segunda cifra por jornada: «… o 46.776,44 € per a una jornada de 35 hores»
P_BRUTO_JORNADA = re.compile(r"\bo\s+" + NUM + EUR + r"\s*(?:euros?\s*)?(?:bruts?\s+)?(?:per\s+a\s+una|para\s+una|en)\s+jornada\s+de\s+\d", re.I)
# Importe con su jornada entre paréntesis: «38.658,26 € ( jornada 37,5 h) 25.772,17 € ( jornada 25 h)»
P_BRUTO_PAR_JORNADA = re.compile(NUM + EUR + r"\s*\(\s*(?:per\s+a\s+una\s+|para\s+una\s+|en\s+)?jornada\s+(?:de\s+)?"
                                 r"(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:hores|horas|h)\b[^()]{0,30}\)", re.I)
P_HORAS = re.compile(r"\b(\d{2})(?:[.,]\d+)?\s*(?:hores|horas|h)\b", re.I)
P_TABLA_BASES = re.compile(r"(?:sou\s+base|sueldo\s+base|salari\s+base)(?:(?!\n\n).){0,200}?\bCD\b(?:(?!\n\n).){0,60}?\bCE\b", re.I | re.S)
P_GRUPO = re.compile(r"\b(?:grup|grupo|subgrup|subgrupo)\s*(?:de\s+classificació\s*|profesional\s*)?[:\-]?\s*(A1|A2|C1|C2|AP|E|B)\b", re.I)
P_SUBGRUPO_VI = re.compile(r"\bsubgrup\s*(?:professional\s*)?[:\-]?\s*(A1|A2|A3|B1|C1|C2|D1|D2|E)\b", re.I)
P_VI_CONVENI = re.compile(r"\bVI\s+Conveni\b", re.I)
P_CODI_LLOC = re.compile(r"\bcodi\s+(?:del\s+)?lloc(?:\s+de\s+treball)?\s*[:\-]?\s*([A-Z0-9][A-Z0-9.\-/]{3,19})\b", re.I)
# Fichas ATRI: «Codi: 0029882 Grup: C Subgrup: C2 …» (7 dígitos seguidos de los campos del puesto)
P_CODI_ATRI = re.compile(r"\bCodi\s*:\s*(\d{7})\s+(?=(?:Grup|Subgrup|Nivell)\b)")
# Jornada parcial: solo con cifra (porcentaje < 100 o menos de 35 horas semanales). La mención
# genérica «en cas de jornada parcial…» no marca la plaza.
# (?<!…): la cifra no puede ser la parte decimal de otra («37,5», «37, 5», «37’5»).
_NO_DECIMAL = r"(?<![\d.,'’´])(?<!\d[.,'’´]\s)"
P_JORNADA_PCT = re.compile(r"\bjornada\b[^.%\n]{0,40}?" + _NO_DECIMAL + r"(\d{1,2}(?:[.,]\d{1,2})?)\s*%", re.I)
# «20 hores setmanals», «20 hores/setmana», «20 h setmanals», «27,87 horas/semana», «20 h semanales»…
P_JORNADA_HORAS = re.compile(_NO_DECIMAL + r"(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:hores|horas|h)"
                             r"(?:\s*/\s*(?:setmana|semana)|\s+(?:setmanals|a\s+la\s+setmana|per\s+setmana|"
                             r"semanales|a\s+la\s+semana|por\s+semana))\b", re.I)
P_CORREO = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
P_REDUCCION = re.compile(r"reducci[óo]n?\s+(?:de\s+)?(?:la\s+)?$", re.I)
P_FP = re.compile(r"tax[ae]s?|drets?\s+d.examen|derechos?\s+de\s+examen|autoliquidaci|tasa|ingr[ée]s|import\s+de\s+la\s+taxa|fiança|sanci|quota", re.I)


def a_decimal(s: str) -> Decimal | None:
    """«1.234,56» · «1234,56» · «834.90» (punto decimal) · «46.762» (miles) → Decimal."""
    s = (s or "").strip()
    if re.fullmatch(r"\d+\.\d{2}", s):
        return dec(s)
    return dec(s.replace(" ", "").replace(".", "").replace(",", "."))


def _base_char(c: str) -> str:
    if c in "’‘´`ʼ":
        return "'"
    b = unicodedata.normalize("NFD", c)[0]
    return b.lower() if len(b) == 1 else c.lower()[:1] or " "


def normalizar_conservando(texto: str) -> str:
    """Minúsculas sin acentos carácter a carácter (misma longitud: las posiciones coinciden)."""
    return "".join(_base_char(c) for c in texto)


def _nucleo_titulo(titulo: str | None) -> str | None:
    if not titulo:
        return None
    t = normalizar_conservando(titulo)
    t = re.sub(r"\([^)]*\)", " ", t)
    t = re.sub(r"/(?:a|as|es|ora|ra)\b", "", t)
    # (texto ya sin acentos: «plaça» → «placa»)
    t = re.sub(r"^\s*(?:(?:borsa|bolsa)\s+de\s+(?:treball|trabajo)\s+(?:de\s+|d')?)?(?:\d+\s+)?"
               r"(?:plac[ae]s?|plazas?|llocs?)\s+(?:de\s+|d')?", "", t)
    t = re.sub(r"\s+", " ", t).strip(" .,-")
    palabras = t.split(" ")
    if len(palabras) < 2 and len(t) < 8:
        return None
    return " ".join(palabras[:6])


def _valores(t: str, t1: str, desde: int = 0, hasta: int | None = None) -> dict:
    """CD, CE y bruto en t1[desde:hasta] (una línea). ``t`` (multilínea) solo para el patrón ATRI."""
    seg = t1[desde:hasta]
    res = {"cd": [], "ce": [], "bruto": [], "pos": [], "descartados": 0, "brutos_ctx": []}
    for pat in P_CD:
        for m in pat.finditer(seg):
            v = int(m.group(1))
            if 1 <= v <= 30:
                res["cd"].append(v)
                res["pos"].append(desde + m.start())
    for m in P_CD_SIGLA.finditer(seg):
        v = int(m.group(1))
        entorno = seg[max(0, m.start() - 150):m.start()] + seg[m.end():m.end() + 80]
        if 1 <= v <= 30 and P_CONTEXTO_CD.search(entorno):
            res["cd"].append(v)
            res["pos"].append(desde + m.start())
    if desde == 0 and hasta is None:
        for m in P_CD_LINEA.finditer(t):
            v = int(m.group(1))
            if 1 <= v <= 30:
                res["cd"].append(v)
    for m in P_CE.finditer(seg):
        v = a_decimal(m.group(1))
        if v is None or v < 50:
            continue
        if P_POR_PUNTO.match(seg, m.end()):  # «60,50 euros/punt» es el valor del punto, no el CE
            continue
        frase = seg[max(0, m.start() - 80):m.end()]
        frase = frase[frase.rfind(". ") + 1:] if ". " in frase[:80] else frase
        if P_FP.search(frase):
            res["descartados"] += 1
            continue
        ctx = seg[m.start():m.end() + 40]
        if re.search(r"mensual|al mes|/mes|per mes|cada mes", ctx, re.I):
            per, inferida = "mensual", False
        elif re.search(r"anual|a l.any|al año|anuals", ctx, re.I):
            per, inferida = "anual", False
        else:
            per, inferida = ("mensual" if v < 3000 else "anual"), True
        res["ce"].append([float(v), per, inferida])
        res["pos"].append(desde + m.start())
    for m in P_CE_PAREN.finditer(seg):
        v = a_decimal(m.group(1))
        if v is not None and 50 <= v < 3000:
            res["ce"].append([float(v), "mensual", True])
            res["pos"].append(desde + m.start())
    for pat in P_BRUTO:
        for m in pat.finditer(seg):
            v = a_decimal(m.group(1))
            if v is None or not (8000 <= v <= 150000):
                res["descartados"] += v is not None
                continue
            if P_FP.search(seg[max(0, m.start() - 40):m.end()]):
                res["descartados"] += 1
                continue
            res["bruto"].append(float(v))
            res["pos"].append(desde + m.start())
            res["brutos_ctx"].append(seg[max(0, m.start() - 150):m.end() + 150])
    if res["bruto"]:
        for m in P_BRUTO_JORNADA.finditer(seg):
            v = a_decimal(m.group(1))
            if v is not None and 8000 <= v <= 150000:
                res["bruto"].append(float(v))
                res["brutos_ctx"].append(seg[max(0, m.start() - 150):m.end() + 150])
    return res


def _distintos(vals, ce=False):
    if ce:
        return {round(v[0], 2) for v in vals}
    return set(vals)


def _tabla_en_bases(t1: str, referencias: dict | None):
    """Tabla «SOU BASE · CD · CE» de las bases: se acepta solo si cuadra aritméticamente."""
    if not referencias:
        return None
    m = P_TABLA_BASES.search(t1)
    if not m:
        return None
    seg = t1[m.end():m.end() + 2000]
    imps = [a_decimal(x) for x in re.findall(NUM + r"\s*€", seg)]
    imps = [x for x in imps if x is not None]
    sueldos = referencias.get("sueldos_mensuales", set())
    cds = referencias.get("cd_mensual", {})
    for i in range(len(imps) - 3):
        s, cd, ce, tot = imps[i:i + 4]
        if s in sueldos and cd in cds and s + cd + ce == tot and ce > 0:
            anual = q(tot * 14)
            bruto = float(anual) if anual in imps[i + 4:] else None
            return {"cd": cds[cd], "ce_mensual": float(ce), "bruto": bruto}
    return None


def extraer(texto: str, titulo: str | None = None, grupo: str | None = None,
            referencias: dict | None = None) -> dict:
    """Valores retributivos de unas bases. Mitigaciones de falsos positivos:
    ventana por la denominación del puesto y por bloque del subgrupo cuando hay varios importes,
    descarte de tasas y cuotas, bruto entre 8.000 y 150.000 €, CD entre 1 y 30, decimal con punto,
    periodicidad del CE inferida (marcada) y tabla retributiva verificada aritméticamente."""
    t = (texto or "").replace("\u00ad", "")
    t1 = re.sub(r"\s+", " ", t)
    ex = extraccion_vacia()
    v = _valores(t, t1)
    campos = {"cd": v["cd"], "ce": v["ce"], "bruto": v["bruto"]}
    ambiguos = [k for k in campos if len(_distintos(campos[k], k == "ce")) > 1]
    brutos_ctx = v["brutos_ctx"]
    if ambiguos:
        n1 = normalizar_conservando(t1)
        nucleo = _nucleo_titulo(titulo)
        n1_sin_genero = re.sub(r"/(?:a|as|es|ora|ra)\b", lambda m: " " * len(m.group(0)), n1)
        ventanas = []
        if nucleo:
            ventanas = [(m.start() - 150, m.start() + 1500) for m in re.finditer(re.escape(nucleo), n1_sin_genero)]
        for k in list(ambiguos):
            if not ventanas:
                break
            union = []
            for a, b in ventanas:
                union += _valores(t, t1, max(0, a), b)[k]
            if union and len(_distintos(union, k == "ce")) == 1:
                campos[k] = union
                ambiguos.remove(k)
                ex["avisos"].append("importe tomado del bloque del puesto")
                ex["metodo"] = "titulo"
        if ambiguos and grupo in SUBGRUPOS:
            marcas = [(m.start(), _subgrupo(m.group(1))) for m in P_GRUPO.finditer(t1)]
            bloques = [(p, marcas[i + 1][0] if i + 1 < len(marcas) else min(len(t1), p + 1500))
                       for i, (p, g) in enumerate(marcas) if g == grupo]
            for k in list(ambiguos):
                union = []
                for a, b in bloques:
                    union += _valores(t, t1, a, min(b, a + 1500))[k]
                if union and len(_distintos(union, k == "ce")) == 1:
                    campos[k] = union
                    ambiguos.remove(k)
                    ex["avisos"].append("importe tomado del bloque del subgrupo")
                    ex["metodo"] = "subgrupo"
    tb = _tabla_en_bases(t1, referencias)
    if tb:
        campos["cd"] = campos["cd"] or [tb["cd"]]
        if not campos["ce"]:
            campos["ce"] = [[tb["ce_mensual"], "mensual", False]]
        if tb["bruto"] and not campos["bruto"]:
            campos["bruto"] = [tb["bruto"]]
        ex["avisos"].append("tabla retributiva de las bases")
    ex["cd"] = sorted(set(campos["cd"]))
    ex["ce"] = sorted({(round(c[0], 2), c[1], c[2]) for c in campos["ce"]})
    ex["ce"] = [list(c) for c in ex["ce"]]
    ex["bruto"] = sorted({round(b, 2) for b in campos["bruto"]})
    if len(ex["bruto"]) == 2:
        horas = set()
        for c in brutos_ctx:
            horas |= set(P_HORAS.findall(c))
        ex["jornadas"] = len(horas) >= 2 or bool(re.search(r"jornada.{0,80}jornada", " ".join(brutos_ctx), re.I))
    _brutos_con_jornada(t1, ex)
    ex["ce_pagas"] = _ce_pagas(t1, {c[0] for c in ex["ce"]})
    ex["ce_puntos"] = _ce_puntos(t1, titulo)
    ex["grupo"] = sorted({_subgrupo(g) for g in P_GRUPO.findall(t1)})
    ex["vi_conveni"] = bool(P_VI_CONVENI.search(t1))
    ex["subgrupo_vi"] = sorted({s.upper() for s in P_SUBGRUPO_VI.findall(t1)}) if ex["vi_conveni"] else []
    ex["codigos_lloc"] = sorted({c.upper().rstrip(".-/") for c in P_CODI_LLOC.findall(t1)}
                                | set(P_CODI_ATRI.findall(t1)))
    if v["pos"]:
        p = min(v["pos"])
        ex["fragmento"] = t1[max(0, p - 60):p + 240].strip()[:300]
    elif ex["cd"] and (m := P_CD_LINEA.search(t)):  # ficha ATRI: «Nivell: 21» en su propia línea
        ex["fragmento"] = re.sub(r"\s+", " ", t[max(0, m.start() - 120):m.end() + 240]).strip()[:300]
    ex["fragmento"] = P_CORREO.sub("[correo]", ex["fragmento"])  # sin correos en los datos publicados
    ex["descartados"] = v["descartados"]
    ex["jornada"] = jornada_parcial(t1)
    return ex


def _brutos_con_jornada(t1: str, ex: dict) -> None:
    """Pares «importe € (jornada N h)». Con dos pares de horas e importes distintos, coherentes
    (más horas, más importe) y que sean todos los brutos del documento, cada importe queda atado a
    su jornada en ``brutos_jornada`` (de mayor a menor). Si no, los importes cuentan como varios."""
    pares = {}
    for m in P_BRUTO_PAR_JORNADA.finditer(t1):
        v = a_decimal(m.group(1))
        h = a_decimal(m.group(2).replace(".", ","))
        if v is None or not (8000 <= v <= 150000) or not h or not (0 < h <= 40):
            continue
        if P_FP.search(t1[max(0, m.start() - 40):m.end()]):
            continue
        pares.setdefault(round(float(v), 2), set()).add((h, m.group(2).replace(".", ",")))
    if not pares:
        return
    ex["bruto"] = sorted(set(ex["bruto"]) | set(pares))
    lista = sorted(((v, next(iter(hs))) for v, hs in pares.items() if len(hs) == 1), reverse=True)
    if (len(pares) == 2 and len(lista) == 2 and ex["bruto"] == sorted(pares)
            and lista[0][1][0] > lista[1][1][0]):
        ex["brutos_jornada"] = [[v, f"{txt} h/setmana"] for v, (_, txt) in lista]
        ex["jornadas"] = True
    else:
        ex["jornadas"] = False


def _ce_pagas(t1: str, valores: set) -> list[int]:
    """Pagas del CE (12 o 14) que las bases dicen en los 80 caracteres que siguen al importe."""
    pagas = set()
    for m in P_CE.finditer(t1):
        v = a_decimal(m.group(1))
        if v is not None and round(float(v), 2) in valores:
            pagas.update(NUM_PAGAS[x.lower()] for x in P_CE_PAGAS.findall(t1[m.end():m.end() + 80]))
    return sorted(pagas)


def _ce_puntos(t1: str, titulo: str | None) -> list[float]:
    """Puntos de CE del documento; si hay varias cifras, solo las de la ventana del puesto."""
    def puntos(seg):
        vals = {a_decimal(x) for x in P_CE_PUNTOS.findall(seg)}
        return sorted(float(v) for v in vals if v is not None and 0 < v < 10000)
    todos = puntos(t1)
    if len(todos) <= 1:
        return todos
    nucleo = _nucleo_titulo(titulo)
    if not nucleo:
        return todos
    n1 = re.sub(r"/(?:a|as|es|ora|ra)\b", lambda m: " " * len(m.group(0)), normalizar_conservando(t1))
    union = set()
    for m in re.finditer(re.escape(nucleo), n1):
        union.update(puntos(t1[max(0, m.start() - 150):m.start() + 1500]))
    return sorted(union) if len(union) == 1 else todos


def jornada_parcial(t1: str) -> str | None:
    """«50 %», «20 h/setmana», «parcial (varias jornadas)» o None (completa o sin cifra)."""
    vistas = {}  # (cifra, unidad) -> texto; «20 h/setmana» y «20 h/semana» son la misma jornada
    for m in P_JORNADA_PCT.finditer(t1):
        if P_REDUCCION.search(t1[max(0, m.start() - 25):m.start()]):
            continue
        v = a_decimal(m.group(1).replace(".", ","))
        if v is not None and 0 < v < 100:
            vistas.setdefault((v, "%"), m.group(1).replace(".", ",") + " %")
    for m in P_JORNADA_HORAS.finditer(t1):
        v = a_decimal(m.group(1).replace(".", ","))
        if v is not None and 0 < v < 35:
            unidad = "h/setmana" if "setman" in m.group(0).lower() else "h/semana"
            vistas.setdefault((v, "h"), f"{m.group(1).replace('.', ',')} {unidad}")
    if not vistas:
        return None
    return next(iter(vistas.values())) if len(vistas) == 1 else "parcial (varias jornadas)"


def referencias_tabla(t: Tablas) -> dict:
    """Importes mensuales conocidos para validar tablas retributivas dentro de las bases."""
    sueldos = {q(s["sueldo"] / 12) for s in t.sueldos.values()}
    cd = {q(v / 12): n for n, v in t.cd.items()}
    return {"sueldos_mensuales": sueldos, "cd_mensual": cd}
