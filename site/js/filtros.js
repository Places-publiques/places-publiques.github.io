// Filtros, chips activos, recuentos y orden (lógica pura, sin DOM).
import { normalizarTexto } from './texto.js';
import { claveDePunto, convocatoriasDePunto, etiquetaPunto } from './geo.js';
import { diasEntre, formatoFecha } from './fechas.js';
import { conCifra, cumpleMinimo, compararPorSueldo, fmtEuros } from './sueldos.js';

export const SIN = 'sin'; // valor de «Sin especificar»

export const ETIQUETAS = {
  estado: { abierta: 'Plazo abierto', pendiente: 'Pendiente de plazo' },
  grupo: {
    A1: 'A1', A2: 'A2', A: 'A (sin precisar A1/A2)', B: 'B', C1: 'C1', C2: 'C2',
    AP: 'AP (agrupaciones profesionales)', [SIN]: 'Sin especificar',
  },
  ente: {
    ayuntamiento: 'Ayuntamiento', consell_comarcal: 'Consell comarcal', diputacion: 'Diputación',
    generalitat: 'Generalitat', estado: 'Estado', universidad: 'Universidad', otros: 'Otros',
  },
  vinculo: {
    funcionario_carrera: 'Funcionario de carrera',
    funcionario_interino: 'Funcionario interino',
    laboral: 'Laboral',
    laboral_temporal: 'Laboral temporal',
    interino_temporal: 'Interino o temporal',
    estatutario_fijo: 'Estatutario fijo',
    estatutario_temporal: 'Estatutario temporal',
    alta_direccion: 'Alta dirección',
    [SIN]: 'Sin especificar',
  },
  acceso: {
    oposicion: 'Oposición', concurso_oposicion: 'Concurso-oposición', concurso: 'Concurso',
    libre_designacion: 'Libre designación', [SIN]: 'Sin especificar',
  },
  prov: { Barcelona: 'Barcelona', Girona: 'Girona', Lleida: 'Lleida', Tarragona: 'Tarragona' },
  orden: {
    plazo: 'Cierra antes', dist: 'Más cerca', pub: 'Más recientes',
    sueldo: 'Sueldo: mayor primero', sueldo_asc: 'Sueldo: menor primero',
  },
};

// Orden canónico de las opciones (las que se muestran se derivan de los datos).
const ORDEN_OPCIONES = {
  estado: ['abierta', 'pendiente'],
  grupo: ['A1', 'A2', 'A', 'B', 'C1', 'C2', 'AP', SIN],
  ente: ['ayuntamiento', 'consell_comarcal', 'diputacion', 'generalitat', 'estado', 'universidad', 'otros'],
  vinculo: ['funcionario_carrera', 'funcionario_interino', 'laboral', 'laboral_temporal', 'interino_temporal',
    'estatutario_fijo', 'estatutario_temporal', 'alta_direccion', SIN],
  acceso: ['oposicion', 'concurso_oposicion', 'concurso', 'libre_designacion', SIN],
  prov: ['Barcelona', 'Girona', 'Lleida', 'Tarragona'],
};

// Campo del registro para cada grupo de chips.
const CAMPO = { estado: 'es', grupo: 'g', ente: 'te', vinculo: 'v', acceso: 'ac', prov: 'pr' };
export const GRUPOS_MULTI = ['estado', 'grupo', 'ente', 'vinculo', 'acceso', 'prov', 'lugar'];
// Filtros de ubicación: no se aplican al bloque «estatales y sin ubicación».
const DE_UBICACION = new Set(['prov', 'lugar', 'km', 'punto']);

export const MIN_PLAZAS = [0, 2, 5, 10];
export const PLAZOS = [7, 30];

export function filtrosPorDefecto() {
  return {
    q: '', estado: [], plazo: null, antes: null, grupo: [], ente: [], vinculo: [], acceso: [],
    bolsa: false, prov: [], lugar: [], minPlazas: 0, km: 0, punto: null, orden: 'plazo',
    // Sueldo: mínimo en € (0 = sin filtro); estimaciones incluidas; las sin sueldo calculable
    // quedan fuera del mínimo salvo que se pulse «Incluirlas» (inclSin).
    sueldoMin: 0, estimaciones: true, inclSin: false,
  };
}

/** Añade a cada registro el texto de búsqueda normalizado (`txt`) y la clave de punto (`pk`). */
export function prepararRegistros(plazas) {
  return plazas.map((p) => ({
    ...p,
    txt: normalizarTexto([p.t, p.e, p.m, p.co, p.pr, p.sm].filter(Boolean).join(' ')),
    pk: claveDePunto(p.la, p.lo),
  }));
}

const valorDe = (r, grupo) => r[CAMPO[grupo]] ?? SIN;

function coincideGrupo(r, seleccion) {
  const g = r.g ?? SIN;
  if (seleccion.includes(g)) return true;
  // «A» (A1 o A2 sin precisar) también aparece al filtrar por A1 o por A2.
  return g === 'A' && (seleccion.includes('A1') || seleccion.includes('A2'));
}

function coincideLugar(r, lugares) {
  return lugares.some((l) => (l.startsWith('c:') ? r.co === l.slice(2) : l.startsWith('m:') ? r.m === l.slice(2) : false));
}

function tokens(q) {
  return normalizarTexto(q).split(' ').filter((t) => t.length > 1 || /\d/.test(t));
}

function puntosDe(punto) {
  if (!punto) return null;
  return new Set(String(punto).split(';'));
}

/**
 * Filtro de sueldo. Con mínimo: pasa si la cifra comparable (máximo del rango; mínimo si es
 * incompleto) llega al mínimo; las sin sueldo calculable (sin_dato o sin entrada) solo si inclSin.
 * Sin «Incluir estimaciones», las estimaciones no pasan (haya mínimo o no).
 */
function pasaSueldo(r, f) {
  if (f.estimaciones === false && r.su?.tipo === 'estimacion') return false;
  if (f.sueldoMin > 0 && !cumpleMinimo(r.su, f.sueldoMin)) return f.inclSin === true && !conCifra(r.su);
  return true;
}

/**
 * ¿Pasa el registro los filtros? `omitir` = grupos que no se aplican (para recuentos y
 * sugerencias). Los filtros de ubicación no se aplican a registros sin punto.
 */
export function pasa(r, f, ctx, omitir = null, toks = tokens(f.q), puntos = puntosDe(f.punto)) {
  const om = (k) => omitir && omitir.has(k);
  const conPunto = r.pk != null;
  if (!om('q') && toks.length && !toks.every((t) => r.txt.includes(t))) return false;
  for (const k of ['estado', 'ente', 'vinculo', 'acceso']) {
    if (!om(k) && f[k].length && !f[k].includes(valorDe(r, k))) return false;
  }
  if (!om('grupo') && f.grupo.length && !coincideGrupo(r, f.grupo)) return false;
  if (!om('bolsa') && f.bolsa && !r.b) return false;
  if (!om('minPlazas') && f.minPlazas > 0 && !((r.n ?? 0) >= f.minPlazas)) return false;
  if (!om('plazo') && f.plazo) {
    if (!r.fin || r.es === 'pendiente') return false;
    const d = diasEntre(ctx.hoy, r.fin);
    if (d < 0 || d > f.plazo) return false;
  }
  if (!om('antes') && f.antes) {
    if (!r.fin || r.es === 'pendiente' || r.fin > f.antes) return false;
  }
  if (!om('sueldo') && !pasaSueldo(r, f)) return false;
  if (!conPunto) return true;
  if (!om('prov') && f.prov.length && !f.prov.includes(r.pr)) return false;
  if (!om('lugar') && f.lugar.length && !coincideLugar(r, f.lugar)) return false;
  if (!om('km') && f.km > 0 && ctx.hogar && ctx.distancias) {
    const d = ctx.distancias.get(r.id);
    if (d == null || d > f.km) return false;
  }
  if (!om('punto') && puntos && !puntos.has(r.pk)) return false;
  return true;
}

/** Separa la lista principal (con punto) del bloque «estatales y sin ubicación». */
export function filtrar(registros, f, ctx, omitir = null) {
  const toks = tokens(f.q);
  const puntos = puntosDe(f.punto);
  const principal = [];
  const sinPunto = [];
  let totalPrincipal = 0;
  let totalSinPunto = 0;
  for (const r of registros) {
    const conPunto = r.pk != null;
    if (conPunto) totalPrincipal++; else totalSinPunto++;
    if (!pasa(r, f, ctx, omitir, toks, puntos)) continue;
    (conPunto ? principal : sinPunto).push(r);
  }
  return { principal, sinPunto, totalPrincipal, totalSinPunto };
}

export function hayFiltros(f) {
  return chipsActivos(f, { hogar: null }).length > 0;
}

/** Una entrada por valor activo: {clave, valor, etiqueta}. */
export function chipsActivos(f, ctx = {}) {
  const out = [];
  const q = (f.q ?? '').trim();
  if (q) out.push({ clave: 'q', valor: null, etiqueta: `Texto: «${q}»` });
  if (f.km > 0) {
    out.push({ clave: 'km', valor: null, etiqueta: ctx.hogar ? `Hasta ${f.km} km` : `Hasta ${f.km} km (elige tu hogar)` });
  }
  if (f.punto) {
    const regs = ctx.registros ? convocatoriasDePunto(ctx.registros, String(f.punto).split(';')) : [];
    const nombre = etiquetaPunto(regs) || 'seleccionado';
    out.push({ clave: 'punto', valor: null, etiqueta: `Punto: ${nombre} (${regs.length})` });
  }
  for (const v of f.estado) out.push({ clave: 'estado', valor: v, etiqueta: ETIQUETAS.estado[v] ?? v });
  if (f.plazo) out.push({ clave: 'plazo', valor: null, etiqueta: `Cierra en ${f.plazo} días` });
  if (f.antes) out.push({ clave: 'antes', valor: null, etiqueta: `Cierra antes del ${formatoFecha(f.antes)}` });
  for (const v of f.grupo) out.push({ clave: 'grupo', valor: v, etiqueta: v === SIN ? 'Grupo sin especificar' : `Grupo ${ETIQUETAS.grupo[v] ?? v}` });
  for (const v of f.ente) out.push({ clave: 'ente', valor: v, etiqueta: ETIQUETAS.ente[v] ?? v });
  for (const v of f.vinculo) out.push({ clave: 'vinculo', valor: v, etiqueta: v === SIN ? 'Vínculo sin especificar' : ETIQUETAS.vinculo[v] ?? v });
  if (f.bolsa) out.push({ clave: 'bolsa', valor: null, etiqueta: 'Bolsa de trabajo' });
  for (const v of f.acceso) out.push({ clave: 'acceso', valor: v, etiqueta: v === SIN ? 'Acceso sin especificar' : ETIQUETAS.acceso[v] ?? v });
  for (const v of f.prov) out.push({ clave: 'prov', valor: v, etiqueta: `Prov. ${v}` });
  for (const v of f.lugar) {
    out.push({ clave: 'lugar', valor: v, etiqueta: v.startsWith('c:') ? `Comarca: ${v.slice(2)}` : `Municipio: ${v.slice(2)}` });
  }
  if (f.minPlazas > 0) out.push({ clave: 'minPlazas', valor: null, etiqueta: `${f.minPlazas} o más plazas` });
  if (f.sueldoMin > 0) out.push({ clave: 'sueldoMin', valor: null, etiqueta: `Sueldo desde ${fmtEuros(f.sueldoMin)}` });
  if (f.estimaciones === false) out.push({ clave: 'estimaciones', valor: null, etiqueta: 'Sin estimaciones' });
  return out;
}

const VACIOS = { q: '', km: 0, punto: null, plazo: null, antes: null, bolsa: false, minPlazas: 0, estimaciones: true };

export function quitarChip(f, chip) {
  const n = { ...f };
  if (GRUPOS_MULTI.includes(chip.clave)) n[chip.clave] = f[chip.clave].filter((v) => v !== chip.valor);
  else if (chip.clave === 'sueldoMin') { n.sueldoMin = 0; n.inclSin = false; }
  else if (chip.clave in VACIOS) n[chip.clave] = VACIOS[chip.clave];
  return n;
}

/**
 * Lo que la interfaz cuenta junto al contador. Entre las que cumplen el resto de filtros:
 * `sinCifra` (sin sueldo calculable), `fuera` (de esas, las que el mínimo deja fuera ahora),
 * `incompletos` y `parciales` (con cifra «desde» o de jornada parcial).
 */
export function resumenSueldo(registros, f, ctx) {
  const activo = f.sueldoMin > 0;
  const fi = { ...f, inclSin: true };
  const toks = tokens(f.q);
  const puntos = puntosDe(f.punto);
  let sinCifra = 0;
  let incompletos = 0;
  let parciales = 0;
  for (const r of registros) {
    if (!pasa(r, fi, ctx, null, toks, puntos)) continue;
    if (!conCifra(r.su)) sinCifra++;
    else {
      if (r.su.incompleto) incompletos++;
      if (r.su.jornada) parciales++;
    }
  }
  const inclSin = activo && f.inclSin === true;
  return { activo, inclSin, sinCifra, fuera: activo && !inclSin ? sinCifra : 0, incompletos, parciales };
}

/** «Limpiar filtros»: todo a su valor por defecto, incluido el punto; el orden se conserva. */
export function limpiarFiltros(f) {
  return { ...filtrosPorDefecto(), orden: f.orden };
}

/** Opciones de cada grupo derivadas de los datos (con «Sin especificar» si hay nulos). */
export function opcionesDisponibles(registros) {
  const vistos = {};
  for (const k of Object.keys(CAMPO)) vistos[k] = new Set();
  const lugar = new Set();
  const puntos = new Set();
  for (const r of registros) {
    for (const k of Object.keys(CAMPO)) {
      const v = r[CAMPO[k]];
      if (k === 'prov' && v == null) continue; // la provincia no se ofrece como «sin especificar»
      vistos[k].add(v ?? SIN);
    }
    if (r.co) lugar.add('c:' + r.co);
    if (r.m) lugar.add('m:' + r.m);
    if (r.pk) puntos.add(r.pk);
  }
  const out = {};
  for (const k of Object.keys(CAMPO)) out[k] = ORDEN_OPCIONES[k].filter((v) => vistos[k].has(v));
  out.lugar = lugar;
  out.puntos = puntos;
  return out;
}

/** Recuento por opción del grupo `clave`, aplicando el resto de filtros. */
export function contarOpciones(registros, f, ctx, clave) {
  const omitir = new Set([clave]);
  const toks = tokens(f.q);
  const puntos = puntosDe(f.punto);
  const c = {};
  for (const r of registros) {
    if (!pasa(r, f, ctx, omitir, toks, puntos)) continue;
    if (clave === 'grupo') {
      const g = r.g ?? SIN;
      c[g] = (c[g] ?? 0) + 1;
      if (g === 'A') { c.A1 = (c.A1 ?? 0) + 1; c.A2 = (c.A2 ?? 0) + 1; }
    } else if (clave === 'prov') {
      if (r.pk != null && r.pr) c[r.pr] = (c[r.pr] ?? 0) + 1;
    } else {
      const v = valorDe(r, clave);
      c[v] = (c[v] ?? 0) + 1;
    }
  }
  return c;
}

/**
 * Estado vacío: cuántas verías quitando cada filtro (máx. 3, de más a menos).
 * ``texto``: «Sin el texto «x» verías» o «Sin «Grupo A1» verías» (sin comillas anidadas).
 */
export function sugerencias(registros, f, ctx, max = 3) {
  const q = (f.q ?? '').trim();
  const texto = (chip) => (chip.clave === 'q' ? `Sin el texto «${q}» verías` : `Sin «${chip.etiqueta}» verías`);
  return chipsActivos(f, ctx)
    .map((chip) => ({ chip, texto: texto(chip), n: filtrar(registros, quitarChip(f, chip), ctx).principal.length }))
    .filter((s) => s.n > 0)
    .sort((a, b) => b.n - a.n)
    .slice(0, max);
}

function clavePlazo(r) {
  const rango = r.es === 'pendiente' ? 2 : r.fin ? 0 : 1;
  return [rango, r.fin ?? ''];
}

function cmp(a, b) {
  return a < b ? -1 : a > b ? 1 : 0;
}

function porPlazo(a, b) {
  const [ra, fa] = clavePlazo(a);
  const [rb, fb] = clavePlazo(b);
  return ra - rb || cmp(fa, fb) || cmp(a.id, b.id);
}

/**
 * Orden: 'plazo' (cierra antes), 'dist' (más cerca; requiere hogar), 'pub' (más recientes),
 * 'sueldo' / 'sueldo_asc' (jornada completa, luego jornada parcial, luego sin cifra).
 */
export function ordenar(registros, orden, ctx) {
  const lista = registros.slice();
  if (orden === 'dist' && ctx.hogar && ctx.distancias) {
    const d = (r) => ctx.distancias.get(r.id) ?? Infinity;
    return lista.sort((a, b) => d(a) - d(b) || porPlazo(a, b));
  }
  if (orden === 'pub') {
    return lista.sort((a, b) => cmp(b.fu ?? '', a.fu ?? '') || porPlazo(a, b));
  }
  if (orden === 'sueldo' || orden === 'sueldo_asc') {
    const dir = orden === 'sueldo' ? 'desc' : 'asc';
    return lista.sort((a, b) => compararPorSueldo(a, b, dir) || porPlazo(a, b));
  }
  return lista.sort(porPlazo);
}
