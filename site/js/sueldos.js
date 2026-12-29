// Sueldos de las convocatorias (lógica pura, sin DOM ni imports): normalización defensiva de
// sueldos.json, textos de la cifra, filtro por sueldo mínimo y orden por sueldo.
// sueldos.json sale de PDF y webs ajenas: aquí solo se aceptan tipos, números y cadenas acotadas;
// el escape HTML se hace al pintar (tarjeta.js).

export const TIPOS_SUELDO = ['bases', 'rpt', 'tabla', 'estimacion', 'sin_dato'];

export const ETIQUETA_TIPO = {
  bases: 'Según bases',
  rpt: 'Registro de puestos',
  tabla: 'Tabla oficial',
  estimacion: 'Estimación (referencia Generalitat)',
  sin_dato: 'Sueldo no publicado',
};

/** Convocatoria sin entrada en sueldos.json (p. ej. funcionario sin grupo). */
export const SIN_SUELDO = 'Sin sueldo calculable';

/** Etiqueta de una cifra «desde» (solo CD): que no se lea como cifra completa. */
export const ETIQUETA_INCOMPLETO = 'Tabla oficial · cifra parcial';

/** Etiqueta de fiabilidad visible de una convocatoria (`su` = infoSueldo o null). */
export function etiquetaSueldo(su) {
  if (!su) return SIN_SUELDO;
  return su.incompleto ? ETIQUETA_INCOMPLETO : ETIQUETA_TIPO[su.tipo];
}

export const ATAJOS_SUELDO = [25000, 30000, 35000, 40000, 50000];
export const MAX_SUELDO_FILTRO = 200000;

/** Aviso visible cuando el CE es mensual y las bases no dicen en cuántas pagas (rango 12–14). */
export const AVISO_CE_PAGAS = 'Las bases no dicen si el complemento se cobra en 12 o 14 pagas';

const CAMPOS_DESGLOSE = ['sueldo', 'extras', 'cd', 'ce', 'ce_min', 'ce_max', 'ce_puntos', 'ce_referencia_p90', 'complemento_grupo'];
const MAX_AVISOS = 10;

const tiene = (o, k) => o != null && typeof o === 'object' && Object.prototype.hasOwnProperty.call(o, k);
const esNum = (x) => typeof x === 'number' && Number.isFinite(x);
const importe = (x) => (esNum(x) && x > 0 && x < 1e6 ? x : null);
const texto = (x, max) => (typeof x === 'string' && x.trim() ? x.trim().slice(0, max) : null);
const url = (u) => (typeof u === 'string' && /^https?:\/\/[^\s]/i.test(u.trim()) ? u.trim() : null);

/**
 * Dos importes de las bases, cada uno con su jornada ([{bruto, jornada}], de mayor a menor), o null.
 * Solo si son exactamente el máximo y el mínimo de la entrada: nunca se empareja a medias.
 */
function jornadasDe(d, min, max) {
  if (!tiene(d, 'jornadas') || !Array.isArray(d.jornadas) || d.jornadas.length !== 2 || min == null || max === min) return null;
  const js = d.jornadas.map((x) => (x && typeof x === 'object' ? { bruto: importe(x.bruto), jornada: texto(x.jornada, 60) } : null));
  if (js.some((x) => !x || x.bruto == null || !x.jornada)) return null;
  js.sort((a, b) => b.bruto - a.bruto);
  return js[0].bruto === max && js[1].bruto === min ? js : null;
}

/**
 * Entrada de sueldos.json → {tipo, min, max, incompleto, dudosa, jornada, jornadas, cePagas, desglose, avisos, fuente}
 * o null si no es utilizable (tipo desconocido, cifras no numéricas o incoherentes).
 */
export function infoSueldo(e) {
  if (!e || typeof e !== 'object' || Array.isArray(e)) return null;
  const tipo = tiene(e, 'tipo') && TIPOS_SUELDO.includes(e.tipo) ? e.tipo : null;
  if (!tipo) return null;
  const incompleto = tipo !== 'sin_dato' && e.incompleto === true;
  let min = null;
  let max = null;
  if (tipo !== 'sin_dato') {
    min = importe(e.min);
    if (min == null) return null;
    if (incompleto) max = null;
    else if (e.max == null) max = min;
    else {
      max = importe(e.max);
      if (max == null || max < min) return null;
    }
  }
  const desglose = {};
  const d = tiene(e, 'desglose') && typeof e.desglose === 'object' ? e.desglose : null;
  for (const k of CAMPOS_DESGLOSE) {
    if (!tiene(d, k)) continue;
    if (esNum(d[k]) && d[k] >= 0 && d[k] < 1e6) desglose[k] = d[k];
    else if (k === 'ce' && d[k] === null) desglose.ce = null; // CE no publicado
  }
  const avisos = (Array.isArray(e.avisos) ? e.avisos : [])
    .map((a) => texto(a, 300)).filter(Boolean).slice(0, MAX_AVISOS);
  return {
    tipo,
    min,
    max,
    incompleto,
    dudosa: tipo === 'bases' && e.extraccion_dudosa === true,
    jornada: tiene(d, 'jornada') ? texto(d.jornada, 60) : null,
    jornadas: tipo === 'sin_dato' ? null : jornadasDe(d, min, max),
    // CE mensual sin número de pagas en las bases: rango CE × 12 – CE × 14, nunca una cifra cerrada
    cePagas: !('ce' in desglose) && 'ce_min' in desglose && 'ce_max' in desglose && desglose.ce_min < desglose.ce_max,
    desglose,
    avisos,
    fuente: url(e.fuente_url),
  };
}

/** Añade `su` (infoSueldo o null) a cada registro, sin mutarlos. */
export function adjuntarSueldos(registros, datos) {
  const p = datos && typeof datos === 'object' && datos.p && typeof datos.p === 'object' ? datos.p : null;
  return registros.map((r) => ({ ...r, su: p && tiene(p, r.id) ? infoSueldo(p[r.id]) : null }));
}

/** ¿Tiene una cifra (aunque sea «desde»)? `sin_dato` y las convocatorias sin entrada, no. */
export const conCifra = (su) => !!su && su.tipo !== 'sin_dato' && su.min != null;

/** Cifra que se compara con el mínimo: el máximo del rango; si es incompleto, el mínimo. */
export const cifraFiltro = (su) => (conCifra(su) ? su.max ?? su.min : null);

export const cumpleMinimo = (su, minimo) => {
  const c = cifraFiltro(su);
  return c != null && c >= minimo;
};

/** 31617.96 → «31.618 €» (euros redondeados, punto de miles). */
export function fmtEuros(n) {
  if (!esNum(n)) return '';
  return `${String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.')} €`;
}

export function textoCifra(su) {
  if (!su) return SIN_SUELDO;
  if (!conCifra(su)) return ETIQUETA_TIPO.sin_dato;
  if (su.incompleto) {
    const ce = 'ce_puntos' in su.desglose ? 'en puntos, no convertido' : 'no publicado';
    return `Desde ${fmtEuros(su.min)} + complemento específico ${ce}`;
  }
  if (su.jornadas) return su.jornadas.map((j) => `${fmtEuros(j.bruto)} (${j.jornada})`).join(' · ');
  if (su.max != null && Math.round(su.max) !== Math.round(su.min)) {
    return `${fmtEuros(su.min).slice(0, -2)} – ${fmtEuros(su.max)}`;
  }
  // Una estimación de una sola cifra (p10 = p50) sigue siendo aproximada.
  return `${su.tipo === 'estimacion' ? '≈' : ''}${fmtEuros(su.min)}`;
}

/** «tablas 2026» (o el año de las tablas que diga meta), nunca un texto arbitrario. */
export function etiquetaTablas(meta) {
  const e = meta && typeof meta.etiqueta_tablas === 'string' ? meta.etiqueta_tablas : '';
  if (/^tablas \d{4}$/.test(e)) return e;
  const a = meta && Number.isInteger(meta.anio_tablas) && meta.anio_tablas > 2000 && meta.anio_tablas < 2100 ? meta.anio_tablas : 2026;
  return `tablas ${a}`;
}

/** Valor del campo «sueldo mínimo» → entero 0…200.000 (admite «30.000»). */
export function normalizarMinimo(v) {
  const n = typeof v === 'number' ? v : Number(String(v ?? '').replace(/[.\s€]/g, '').replace(',', '.'));
  if (!Number.isFinite(n) || n <= 0) return 0;
  return Math.min(MAX_SUELDO_FILTRO, Math.round(n));
}

/** Grupo de orden: 0 jornada completa con cifra, 1 jornada parcial con cifra, 2 sin cifra. */
export function grupoOrdenSueldo(su) {
  if (!conCifra(su)) return 2;
  return su.jornada ? 1 : 0;
}

/**
 * Cifra de «menor primero»: el mínimo. Con dos importes de dos jornadas, el de la jornada más larga
 * (el máximo), que es la jornada con la que se agrupa: el de la jornada corta no se compara.
 */
const cifraAsc = (su) => (su.jornadas ? su.max : su.min);

/**
 * Orden por sueldo ('desc': mayor primero por el máximo; 'asc': menor primero por el mínimo).
 * Las de jornada parcial van detrás de las de jornada completa (no se mezclan) y las sin cifra al
 * final. Devuelve 0 en empate para que quien ordena desempate (plazo, id).
 */
export function compararPorSueldo(a, b, dir = 'desc') {
  const ga = grupoOrdenSueldo(a.su);
  const gb = grupoOrdenSueldo(b.su);
  if (ga !== gb) return ga - gb;
  if (ga === 2) return 0;
  return dir === 'asc' ? cifraAsc(a.su) - cifraAsc(b.su) : cifraFiltro(b.su) - cifraFiltro(a.su);
}
