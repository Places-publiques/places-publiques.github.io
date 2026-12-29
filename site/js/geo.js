// Geometría y puntos del mapa (lógica pura, sin Leaflet ni DOM).

const R_TIERRA_KM = 6371;
const rad = (g) => (g * Math.PI) / 180;

export function haversineKm(lat1, lon1, lat2, lon2) {
  const dp = rad(lat2 - lat1);
  const dl = rad(lon2 - lon1);
  const a = Math.sin(dp / 2) ** 2 + Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(dl / 2) ** 2;
  return 2 * R_TIERRA_KM * Math.asin(Math.min(1, Math.sqrt(a)));
}

/** Redondeo a 3 decimales (~100 m) para no guardar una ubicación precisa. */
export function redondear3(x) {
  return Math.round(x * 1000) / 1000;
}

export function formatoKm(km) {
  if (km == null || !Number.isFinite(km)) return '';
  if (km < 1) return '< 1 km';
  if (km < 10) return `${km.toFixed(1).replace('.', ',')} km`;
  return `${Math.round(km)} km`;
}

/** Clave estable de un punto: varias convocatorias comparten coordenadas idénticas. */
export function claveDePunto(lat, lon) {
  if (lat == null || lon == null) return null;
  return `${Number(lat).toFixed(6)},${Number(lon).toFixed(6)}`;
}

/** Convocatorias de un punto (o de varios, si se pasa una lista de claves). */
export function convocatoriasDePunto(registros, claves) {
  if (claves == null) return [];
  const set = new Set(Array.isArray(claves) ? claves : [claves]);
  return registros.filter((r) => r.pk != null && set.has(r.pk));
}

export function agruparPorPunto(registros) {
  const grupos = new Map();
  for (const r of registros) {
    if (r.pk == null) continue;
    if (!grupos.has(r.pk)) grupos.set(r.pk, []);
    grupos.get(r.pk).push(r);
  }
  return grupos;
}

/** Nombre corto de un punto para el chip: municipio si lo hay; si no, el ente. */
export function etiquetaPunto(registros) {
  if (!registros || !registros.length) return '';
  const conMuni = registros.find((r) => r.m);
  return conMuni ? conMuni.m : registros[0].e ?? '';
}

/** Map id → km en línea recta desde el hogar (solo registros con punto). */
export function calcularDistancias(registros, hogar) {
  const d = new Map();
  if (!hogar) return d;
  for (const r of registros) {
    if (r.la == null || r.lo == null) continue;
    d.set(r.id, haversineKm(hogar.lat, hogar.lon, r.la, r.lo));
  }
  return d;
}

export function municipioMasCercano(municipios, lat, lon) {
  let mejor = null;
  for (const m of municipios) {
    const km = haversineKm(lat, lon, m.lat, m.lon);
    if (!mejor || km < mejor.km) mejor = { municipio: m, km };
  }
  return mejor;
}

/** Enter o Espacio sobre un marcador o grupo enfocado: misma acción que el clic. */
export function esTeclaActivar(ev) {
  if (!ev) return false;
  if (ev.key != null) return ev.key === 'Enter' || ev.key === ' ' || ev.key === 'Spacebar';
  return ev.keyCode === 13 || ev.keyCode === 32;
}

export const LIMITES_CATALUNA =[[40.45, 0.10], [42.95, 3.40]];

export function enCataluna(lat, lon) {
  const [[s, o], [n, e]] = LIMITES_CATALUNA;
  return lat >= s && lat <= n && lon >= o && lon <= e;
}
