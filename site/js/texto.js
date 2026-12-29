// Normalización de texto y autocompletado local de municipios (lógica pura, sin DOM).

const ARTICULOS = new Set(["l'", "s'", 'el', 'la', 'els', 'les', 'lo', 'los', 'sa', 'ses', 'es', 'eth', 'era', 'eths', 'eras']);
const RE_ART_INICIAL = /^(?:els|les|los|eths|eras|el|la|lo|sa|ses|es|eth|era)\s+/;

export function sinAcentos(s) {
  return String(s ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '');
}

function apostrofos(s) {
  return s.replace(/[’‘´`ʼ]/g, "'");
}

/** Texto libre: minúsculas, sin acentos, l·l → ll, puntuación colapsada. */
export function normalizarTexto(s) {
  return apostrofos(sinAcentos(s)).toLowerCase()
    .replace(/l[·.]l/g, 'll').replace(/ŀl/g, 'll')
    .replace(/[^a-z0-9]+/g, ' ').trim();
}

const esArticulo = (s) => ARTICULOS.has(apostrofos(s.trim().toLowerCase()));

/** Clave de topónimo, idéntica a normalizar_nombre() del script de Python. */
export function normalizarNombre(texto) {
  if (!texto) return '';
  let s = apostrofos(String(texto).trim());
  let m = s.match(/^(.*?)\s*\(([^()]*)\)\s*$/);
  if (m && esArticulo(m[2])) s = `${m[2]} ${m[1]}`;
  m = s.match(/^(.*?),\s*([^,]+)$/);
  if (m && esArticulo(m[2])) s = `${m[2]} ${m[1]}`;
  s = sinAcentos(s).toLowerCase().replace(/l·l/g, 'll').replace(/l\.l/g, 'll').replace(/ŀl/g, 'll');
  s = s.replace(/^(?:l|s)'\s*/, '').replace(RE_ART_INICIAL, '');
  s = s.replace(/\bsta\.?\s+/g, 'santa ').replace(/\bst\.?\s+/g, 'sant ');
  return s.replace(/[^a-z0-9]+/g, ' ').trim();
}

/** municipios.json → [{ci, nombre, comarca, provincia, lat, lon, clave}] */
export function prepararMunicipios(json) {
  const campos = json?.campos ?? [];
  const i = (k) => campos.indexOf(k);
  return (json?.municipios ?? []).map((fila) => {
    const nombre = fila[i('nombre')];
    return {
      ci: fila[i('codi_idescat')],
      nombre,
      comarca: fila[i('comarca')],
      provincia: fila[i('provincia')],
      lat: fila[i('lat')],
      lon: fila[i('lon')],
      clave: normalizarNombre(nombre),
    };
  });
}

/**
 * Autocompletado: exacto > prefijo > inicio de palabra > contenido. Máximo `max`.
 * Ignora acentos, apóstrofos, artículos y «St./Sta.».
 */
export function buscarMunicipios(municipios, consulta, max = 6) {
  const q = normalizarNombre(consulta) || normalizarTexto(consulta);
  if (!q) return [];
  const puntuados = [];
  for (const m of municipios) {
    const k = m.clave;
    let p = -1;
    if (k === q) p = 0;
    else if (k.startsWith(q)) p = 1;
    else if (k.includes(' ' + q)) p = 2;
    else if (k.includes(q)) p = 3;
    if (p >= 0) puntuados.push([p, k, m]);
  }
  puntuados.sort((a, b) => a[0] - b[0] || (a[1] < b[1] ? -1 : a[1] > b[1] ? 1 : 0));
  return puntuados.slice(0, max).map((x) => x[2]);
}
