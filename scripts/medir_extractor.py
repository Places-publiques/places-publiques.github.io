#!/usr/bin/env python3
"""Precisión y recall del extractor de cifras FUERA DE MUESTRA (solo biblioteca estándar).

Compara las etiquetas manuales del holdout (tests/fixtures/sueldos/etiquetas-holdout.csv: un
documento de bases leído a mano por convocatoria) con lo que el extractor guardó en la caché
(data-src/cache/bases-extraido.json) para ese mismo documento.

Criterio por campo (cd, ce, bruto), igual que lo que se publicaría:
- el extractor «publica» si da un único valor (o dos brutos marcados como dos jornadas);
- vp: publica y sus valores están en la etiqueta; fp: publica algo que no está en la etiqueta;
- fn: la etiqueta tiene valor y no hay vp (incluye los ambiguos, que no se publican);
- precisión = vp / (vp + fp); recall = vp / (vp + fn). Sin predicciones: precisión null.

Si la precisión de CE o de bruto no llega al 90 % (o no se puede medir), las cifras «bases» se
marcan ``extraccion_dudosa`` («extraído automáticamente, compruébalo en las bases»).

La medición se guarda en data-src/medicion-extractor.json y solo se rehace cuando todas las
convocatorias evaluables del holdout siguen en la caché con la versión actual del extractor (las
convocatorias caducan: entonces se conserva la última medición).

Uso: python3 scripts/medir_extractor.py   (también lo llama build_sueldos.py en cada ejecución)
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sueldos_lib as sl  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
ETIQUETAS = RAIZ / "tests" / "fixtures" / "sueldos" / "etiquetas-holdout.csv"
SALIDA = RAIZ / "data-src" / "medicion-extractor.json"
CACHE = RAIZ / "data-src" / "cache" / "bases-extraido.json"
UMBRAL = 0.9
CAMPOS = ("cd", "ce", "bruto")


def _numeros(s: str) -> list[float]:
    return [round(float(x), 2) for x in (s or "").split(";") if x.strip()]


def leer_etiquetas(ruta: Path) -> dict:
    with open(ruta, encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f))
    return {r["id_cido"].strip(): {
        "cd": [int(x) for x in _numeros(r["cd"])], "ce": _numeros(r["ce"]),
        "bruto": _numeros(r["bruto_anual"]),
        "evaluable": not (r.get("nota") or "").startswith("no_evaluable")} for r in filas}


def _extraidos(e: dict) -> dict:
    v = e.get("valores") or {}
    return {"cd": {int(x) for x in v.get("cd") or []},
            "ce": {round(float(x[0]), 2) for x in v.get("ce") or []},
            "bruto": {round(float(x), 2) for x in v.get("bruto") or []},
            "jornadas": bool(v.get("jornadas"))}


def _disponible(e, version) -> bool:
    return bool(e) and e.get("estado") == "ok" and (version is None or e.get("extractor") == version)


def medir(etiquetas: dict, cache: dict, version=None) -> dict:
    campos = {c: {"vp": 0, "fp": 0, "fn": 0, "ambiguos": 0} for c in CAMPOS}
    n_no_eval = n_sin_doc = n_eval = 0
    for i in sorted(etiquetas, key=lambda x: int(x) if x.isdigit() else -1):
        et = etiquetas[i]
        if not et["evaluable"]:
            n_no_eval += 1
            continue
        e = cache.get(f"cido-{i}")
        if not _disponible(e, version):
            n_sin_doc += 1
            continue
        n_eval += 1
        ex = _extraidos(e)
        for c in CAMPOS:
            pred, real = ex[c], set(et[c])
            publica = len(pred) == 1 or (c == "bruto" and len(pred) == 2 and ex["jornadas"])
            acierto = publica and bool(real) and pred <= real
            m = campos[c]
            m["ambiguos"] += len(pred) > 1 and not publica
            if acierto:
                m["vp"] += 1
            elif publica:
                m["fp"] += 1
            if real and not acierto:
                m["fn"] += 1
    for m in campos.values():
        m["precision"] = round(m["vp"] / (m["vp"] + m["fp"]), 4) if m["vp"] + m["fp"] else None
        m["recall"] = round(m["vp"] / (m["vp"] + m["fn"]), 4) if m["vp"] + m["fn"] else None
    return {"muestra": "holdout", "n_etiquetadas": len(etiquetas), "n_no_evaluables": n_no_eval,
            "n_sin_documento": n_sin_doc, "n_evaluadas": n_eval, "extractor": version, "umbral": UMBRAL,
            "campos": campos}


def dudosa(medicion: dict | None) -> bool:
    """True si la precisión de CE o de bruto no llega al umbral o no se pudo medir."""
    if not medicion:
        return True
    for c in ("ce", "bruto"):
        p = ((medicion.get("campos") or {}).get(c) or {}).get("precision")
        if p is None or p < UMBRAL:
            return True
    return False


def _leer_json(ruta: Path):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def actualizar(ruta_etiquetas: Path, cache: dict, ruta_salida: Path, version=None) -> dict | None:
    """Rehace la medición si el holdout está completo con la versión actual; si no, devuelve la
    guardada (o None)."""
    version = sl.EXTRACTOR_VERSION if version is None else version
    if not Path(ruta_etiquetas).is_file():
        return _leer_json(ruta_salida)
    etiquetas = leer_etiquetas(ruta_etiquetas)
    completo = all(_disponible(cache.get(f"cido-{i}"), version) for i, e in etiquetas.items() if e["evaluable"])
    if not completo:
        return _leer_json(ruta_salida)
    m = medir(etiquetas, cache, version)
    texto = json.dumps(m, ensure_ascii=False, sort_keys=True, indent=1) + "\n"
    ruta_salida = Path(ruta_salida)
    if not ruta_salida.is_file() or ruta_salida.read_text(encoding="utf-8") != texto:
        ruta_salida.parent.mkdir(parents=True, exist_ok=True)
        ruta_salida.write_text(texto, encoding="utf-8")
    return m


def main() -> int:
    cache = (_leer_json(CACHE) or {}).get("entradas") or {}
    m = actualizar(ETIQUETAS, cache, SALIDA)
    if m is None:
        print("Sin medición: el holdout no está completo en la caché.", file=sys.stderr)
        return 1
    for c in CAMPOS:
        x = m["campos"][c]
        print(f"{c}: precisión {x['precision']} · recall {x['recall']} (vp {x['vp']}, fp {x['fp']}, fn {x['fn']}, "
              f"ambiguos {x['ambiguos']})")
    print(f"evaluadas {m['n_evaluadas']} de {m['n_etiquetadas']}; dudosa: {dudosa(m)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
