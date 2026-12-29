// URL compartible y memoria local (lógica pura: recibe y devuelve texto, no toca el DOM).
// El hogar NUNCA va en la URL: solo en localStorage.
import { filtrosPorDefecto, MIN_PLAZAS, PLAZOS, ETIQUETAS } from './filtros.js';
import { redondear3 } from './geo.js';
import { MAX_SUELDO_FILTRO } from './sueldos.js';

export const VERSION_FILTROS = 1;
export const CLAVE_FILTROS = 'plazas.filtros';
export const CLAVE_HOGAR = 'plazas.hogar';
export const CLAVE_LEYENDA = 'plazas.leyenda';

// Clave en la URL ↔ campo de los filtros.
const URL_MULTI = { est: 'estado', g: 'grupo', ente: 'ente', vin: 'vinculo', acc: 'acceso', prov: 'prov', lugar: 'lugar' };
const RE_FECHA = /^\d{4}-\d{2}-\d{2}$/;
const RE_PUNTO = /^-?\d{1,3}\.\d{1,8},-?\d{1,3}\.\d{1,8}$/;

/** Filtros → query string (sin «?»). Solo valores distintos del defecto. */
export function filtrosAURL(f) {
  const p = new URLSearchParams();
  if (f.q && f.q.trim()) p.set('q', f.q.trim());
  for (const [k, campo] of Object.entries(URL_MULTI)) {
    if (f[campo] && f[campo].length) p.set(k, f[campo].join(','));
  }
  if (f.bolsa) p.set('bolsa', '1');
  if (f.plazo) p.set('plazo', String(f.plazo));
  if (f.antes) p.set('antes', f.antes);
  if (f.minPlazas) p.set('np', String(f.minPlazas));
  if (f.km) p.set('km', String(f.km));
  if (f.punto) p.set('punto', f.punto);
  if (f.sueldoMin) p.set('sueldo', String(f.sueldoMin));
  if (f.estimaciones === false) p.set('estim', '0');
  if (f.sueldoMin && f.inclSin) p.set('ss', '1');
  if (f.orden && f.orden !== 'plazo') p.set('orden', f.orden);
  return p.toString();
}

/**
 * Normaliza y valida un objeto de filtros contra las opciones existentes en los datos.
 * Devuelve {filtros, descartados}. Lo que no existe se descarta y nunca queda oculto.
 */
export function validarFiltros(entrada, opciones) {
  const f = filtrosPorDefecto();
  let descartados = 0;
  const e = entrada ?? {};
  const lista = (v) => (Array.isArray(v) ? v : typeof v === 'string' && v ? v.split(',') : []);

  f.q = typeof e.q === 'string' ? e.q.slice(0, 200) : '';
  for (const campo of Object.values(URL_MULTI)) {
    const validos = campo === 'lugar' ? opciones?.lugar : opciones?.[campo];
    const pedidos = Array.isArray(e[campo]) ? e[campo] : [];
    for (const v of pedidos) {
      const ok = typeof v === 'string' && (validos instanceof Set ? validos.has(v) : Array.isArray(validos) && validos.includes(v));
      if (ok && !f[campo].includes(v)) f[campo].push(v);
      else if (!ok) descartados++;
    }
  }
  f.bolsa = e.bolsa === true || e.bolsa === 'si' || e.bolsa === '1' || e.bolsa === 1;
  const plazo = Number(e.plazo);
  if (PLAZOS.includes(plazo)) f.plazo = plazo; else if (e.plazo != null) descartados++;
  if (typeof e.antes === 'string' && RE_FECHA.test(e.antes)) f.antes = e.antes; else if (e.antes) descartados++;
  const np = Number(e.minPlazas);
  if (MIN_PLAZAS.includes(np)) f.minPlazas = np; else if (e.minPlazas) descartados++;
  const km = Number(e.km);
  if (Number.isInteger(km) && km > 0 && km <= 150) f.km = km; else if (e.km) descartados++;
  if (typeof e.punto === 'string' && e.punto) {
    const claves = e.punto.split(';');
    const ok = claves.every((c) => RE_PUNTO.test(c) && (!opciones?.puntos || opciones.puntos.has(c)));
    if (ok) f.punto = e.punto; else descartados++;
  }
  const sm = Number(e.sueldoMin);
  if (Number.isInteger(sm) && sm > 0 && sm <= MAX_SUELDO_FILTRO) f.sueldoMin = sm; else if (e.sueldoMin) descartados++;
  f.estimaciones = !(e.estimaciones === false || e.estimaciones === '0' || e.estimaciones === 0);
  f.inclSin = f.sueldoMin > 0 && (e.inclSin === true || e.inclSin === '1' || e.inclSin === 1);
  if (typeof e.orden === 'string' && Object.hasOwn(ETIQUETAS.orden, e.orden)) f.orden = e.orden; else if (e.orden) descartados++;
  return { filtros: f, descartados };
}

/** Query string → {filtros, descartados, hayParametros}. Ignora cualquier «hogar». */
export function filtrosDesdeURL(search, opciones) {
  const p = new URLSearchParams(search || '');
  const conocidas = new Set(['q', 'bolsa', 'plazo', 'antes', 'np', 'km', 'punto', 'orden', 'sueldo', 'estim', 'ss',
    ...Object.keys(URL_MULTI)]);
  let desconocidas = 0;
  let hayParametros = false;
  for (const k of p.keys()) {
    hayParametros = true;
    if (!conocidas.has(k)) desconocidas++;
  }
  const e = {};
  if (p.has('q')) e.q = p.get('q');
  for (const [k, campo] of Object.entries(URL_MULTI)) if (p.has(k)) e[campo] = p.get(k).split(',').filter(Boolean);
  if (p.has('bolsa')) e.bolsa = p.get('bolsa');
  if (p.has('plazo')) e.plazo = p.get('plazo');
  if (p.has('antes')) e.antes = p.get('antes');
  if (p.has('np')) e.minPlazas = p.get('np');
  if (p.has('km')) e.km = p.get('km');
  if (p.has('punto')) e.punto = p.get('punto');
  if (p.has('orden')) e.orden = p.get('orden');
  if (p.has('sueldo')) e.sueldoMin = p.get('sueldo');
  if (p.has('estim')) e.estimaciones = p.get('estim');
  if (p.has('ss')) e.inclSin = p.get('ss');
  const { filtros, descartados } = validarFiltros(e, opciones);
  return { filtros, descartados: descartados + desconocidas, hayParametros };
}

/** Filtros para localStorage, con versión. El punto elegido en el mapa no se guarda. */
export function serializarGuardado(f) {
  const { punto, ...resto } = f;
  return JSON.stringify({ v: VERSION_FILTROS, f: resto });
}

export function cargarGuardado(texto, opciones) {
  if (!texto) return null;
  let d;
  try { d = JSON.parse(texto); } catch { return null; }
  if (!d || d.v !== VERSION_FILTROS || typeof d.f !== 'object') return null;
  return validarFiltros({ ...d.f, punto: null }, opciones).filtros;
}

/** Hogar para localStorage: solo nombre, coordenadas (geolocalización a 3 decimales) y origen. */
export function serializarHogar(h) {
  const geo = h.src === 'geo' || h.src === 'mapa';
  return JSON.stringify({
    name: String(h.name ?? '').slice(0, 120),
    lat: geo ? redondear3(h.lat) : h.lat,
    lon: geo ? redondear3(h.lon) : h.lon,
    src: ['municipio', 'geo', 'mapa'].includes(h.src) ? h.src : 'municipio',
  });
}

export function cargarHogar(texto) {
  if (!texto) return null;
  try {
    const h = JSON.parse(texto);
    if (!h || typeof h.name !== 'string' || !Number.isFinite(h.lat) || !Number.isFinite(h.lon)) return null;
    if (Math.abs(h.lat) > 90 || Math.abs(h.lon) > 180) return null;
    return { name: h.name, lat: h.lat, lon: h.lon, src: h.src };
  } catch {
    return null;
  }
}
