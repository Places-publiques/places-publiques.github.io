// Página «Sueldos» (lógica pura, sin DOM): tablas de sueldos-tablas.json por categoría profesional
// y por destino, con búsqueda, filtros, orden, URL compartible y HTML escapado.
// Todo texto de los datos sale de fuentes externas: pasa por esc() y los enlaces por urlSegura().
import { esc, urlSegura } from './tarjeta.js';
import { normalizarTexto } from './texto.js';
import { fmtEuros, ETIQUETA_TIPO, TIPOS_SUELDO, etiquetaTablas } from './sueldos.js';
import { ETIQUETAS } from './filtros.js';

export const SUBGRUPOS = ['A1', 'A2', 'B', 'C1', 'C2', 'AP'];
const EXTERNO = 'target="_blank" rel="noopener noreferrer"';

const esNum = (x) => typeof x === 'number' && Number.isFinite(x);
const num = (x) => (esNum(x) ? x : null);
const idx = (a, i) => (Array.isArray(a) ? num(a[i]) : null);
const txt = (x) => (typeof x === 'string' || esNum(x) ? String(x) : '');
const rangoSubgrupo = (f) => {
  const i = SUBGRUPOS.indexOf(f.subgrupo);
  return i < 0 ? SUBGRUPOS.length : i;
};
const rangoCD = (f) => {
  const a = idx(f.cd, 0);
  const b = idx(f.cd, 1);
  if (a == null) return '';
  return b != null && b !== a ? `${a}–${b}` : String(a);
};
const cuerpo = (f) => (f.cuerpo === '--' ? 'Sin cuerpo asignado' : txt(f.cuerpo));
const tiposTexto = (f) => {
  const t = f.tipos && typeof f.tipos === 'object' && !Array.isArray(f.tipos) ? f.tipos : {};
  const claves = Object.keys(t).filter((k) => esNum(t[k]));
  claves.sort((a, b) => (TIPOS_SUELDO.indexOf(a) + 99) % 99 - (TIPOS_SUELDO.indexOf(b) + 99) % 99);
  return claves.map((k) => `${Object.hasOwn(ETIQUETA_TIPO, k) ? ETIQUETA_TIPO[k] : k} ${t[k]}`).join(' · ');
};

// Columna: {id, titulo, tipo: 'texto'|'eur'|'num', v: fila → valor mostrado, orden?: fila → clave}
const col = (id, titulo, tipo, v, orden) => ({ id, titulo, tipo, v, orden });
const SUB = col('subgrupo', 'Subgrupo', 'texto', (f) => txt(f.subgrupo), rangoSubgrupo);
const P = (campo) => [
  col('p10', 'Bruto p10', 'eur', (f) => idx(f[campo], 0)),
  col('p50', 'Bruto p50', 'eur', (f) => idx(f[campo], 1)),
  col('p90', 'Bruto p90', 'eur', (f) => idx(f[campo], 2)),
];

export const TABLAS = [
  {
    id: 'subgrupos', grupo: 'categoria', origen: 'subgrupos', titulo: 'Grupos y subgrupos',
    descripcion: 'Sueldo base (12 mensualidades), pagas extra y trienio de cada subgrupo (iguales en el Estado y la Generalitat en 2026), y rango p10–p50–p90 del bruto de los puestos de administración general de la Generalitat (RLT), que es la referencia de las estimaciones.',
    filtros: ['g'], orden: { col: 'subgrupo', dir: 'asc' },
    columnas: [SUB, col('sueldo', 'Sueldo base', 'eur', (f) => num(f.sueldo)), col('extras', 'Pagas extra', 'eur', (f) => num(f.extras)),
      col('trienio', 'Trienio anual', 'eur', (f) => num(f.trienio_anual)), ...P('rango_adm_general')],
  },
  {
    id: 'cuerpos', grupo: 'categoria', origen: 'cuerpos_rlt', titulo: 'Cuerpos y escalas de la Generalitat (RLT)',
    descripcion: 'Puestos de la relación de llocs de treball del personal funcionari de la Generalitat agrupados por subgrupo y código de cuerpo o escala (grupos de 5 puestos o más): número de puestos, niveles de CD y bruto p10–p50–p90.',
    filtros: ['g'], orden: { col: 'subgrupo', dir: 'asc' },
    columnas: [SUB, col('cuerpo', 'Cuerpo o escala', 'texto', cuerpo), col('n', 'Puestos', 'num', (f) => num(f.n)),
      col('cd', 'Nivel CD', 'texto', rangoCD, (f) => idx(f.cd, 0)), ...P('bruto')],
  },
  {
    id: 'taula', grupo: 'categoria', origen: 'taula_general', titulo: 'Taula general de la Generalitat (subgrupo, nivel y CE)',
    descripcion: 'Combinaciones oficiales de subgrupo, nivel de complemento de destino y complemento específico del personal funcionari de la Generalitat, con el bruto anual resultante.',
    filtros: ['g'], orden: { col: 'subgrupo', dir: 'asc' },
    columnas: [SUB, col('nivel', 'Nivel CD', 'num', (f) => num(f.nivel)), col('fila', 'Fila', 'num', (f) => num(f.fila)),
      col('ce', 'CE anual', 'eur', (f) => num(f.ce_anual)), col('bruto', 'Bruto anual', 'eur', (f) => num(f.bruto))],
  },
  {
    id: 'vi_conveni', grupo: 'categoria', origen: 'laborales_vi_conveni', titulo: 'Personal laboral de la Generalitat (VI Conveni)',
    descripcion: 'Sou base y complement de grup anuales del VI Conveni únic del personal laboral de la Generalitat. Solo se aplica a las convocatorias de los entes de su ámbito.',
    filtros: ['g'], orden: { col: 'subgrupo', dir: 'asc' },
    columnas: [col('subgrupo', 'Grupo', 'texto', (f) => txt(f.subgrupo), rangoSubgrupo), col('sou', 'Sou base', 'eur', (f) => num(f.sou_base)),
      col('complement', 'Complement de grup', 'eur', (f) => num(f.complement_grup)), col('bruto', 'Bruto anual', 'eur', (f) => num(f.bruto))],
  },
  {
    id: 'mossos', grupo: 'categoria', origen: 'mossos', titulo: "Mossos d'Esquadra",
    descripcion: "Retribuciones 2026 del cuerpo de Mossos d'Esquadra por categoría: nivel de CD, complemento específico y bruto anual.",
    filtros: ['g'], orden: { col: 'bruto', dir: 'desc' },
    columnas: [col('categoria', 'Categoría', 'texto', (f) => txt(f.denominacion)), SUB, col('nivel', 'Nivel CD', 'num', (f) => num(f.nivel_cd)),
      col('ce', 'CE anual', 'eur', (f) => num(f.ce_anual)), col('bruto', 'Bruto anual', 'eur', (f) => num(f.bruto))],
  },
  {
    id: 'entes', grupo: 'destino', origen: 'entes', titulo: 'Por administración o ente (convocatorias vigentes)',
    descripcion: 'Convocatorias vigentes de cada ente: cuántas tienen cifra, cuántas «Sueldo no publicado», el rango de las cifras y de dónde salen (etiqueta de fiabilidad).',
    filtros: ['te'], orden: { col: 'ente', dir: 'asc' },
    columnas: [col('ente', 'Ente', 'texto', (f) => txt(f.ente)),
      col('tipo', 'Tipo de ente', 'texto', (f) => (Object.hasOwn(ETIQUETAS.ente, f.tipo_ente) ? ETIQUETAS.ente[f.tipo_ente] : txt(f.tipo_ente))),
      col('n', 'Convocatorias', 'num', (f) => num(f.n)), col('con', 'Con cifra', 'num', (f) => num(f.n_con_sueldo)),
      col('sin', 'Sueldo no publicado', 'num', (f) => num(f.n_sin_dato)),
      col('desde', 'Desde', 'eur', (f) => idx(f.rango, 0)), col('hasta', 'Hasta', 'eur', (f) => idx(f.rango, 1)),
      col('tipos', 'Etiquetas', 'texto', tiposTexto)],
  },
  {
    id: 'departamentos', grupo: 'destino', origen: 'departamentos_rlt', titulo: 'Departamentos y organismos de la Generalitat (RLT)',
    descripcion: 'Puestos de la RLT de la Generalitat por departamento u organismo y subgrupo (grupos de 5 puestos o más): niveles de CD y bruto p10–p50–p90.',
    filtros: ['g'], orden: { col: 'departamento', dir: 'asc' },
    columnas: [col('departamento', 'Departamento', 'texto', (f) => txt(f.departamento)), SUB, col('n', 'Puestos', 'num', (f) => num(f.n)),
      col('cd', 'Nivel CD', 'texto', rangoCD, (f) => idx(f.cd, 0)), ...P('bruto')],
  },
  {
    id: 'niveles', grupo: 'destino', origen: 'niveles_cd', titulo: 'Niveles de complemento de destino',
    descripcion: 'Complemento de destino de cada nivel (1–30): importe de 12 mensualidades y con las pagas extra (× 14/12), que es lo que se suma al bruto.',
    filtros: [], orden: { col: 'nivel', dir: 'desc' },
    columnas: [col('nivel', 'Nivel', 'num', (f) => num(f.nivel)), col('cd', 'CD (12 mensualidades)', 'eur', (f) => num(f.cd_anual)),
      col('cd14', 'CD con pagas extra', 'eur', (f) => num(f.cd_con_extras))],
  },
];

export const tablaPorId = (id) => TABLAS.find((t) => t.id === id) ?? TABLAS[0];

/** Estado de la página: {t, q, g, te, o, d}. */
export function estadoDesdeURL(search) {
  const p = new URLSearchParams(search || '');
  const t = tablaPorId(p.get('t'));
  const o = p.get('o');
  const d = p.get('d');
  const te = p.get('te');
  return {
    t: t.id,
    q: (p.get('q') ?? '').slice(0, 100),
    g: t.filtros.includes('g') && SUBGRUPOS.includes(p.get('g')) ? p.get('g') : '',
    te: t.filtros.includes('te') && te && Object.hasOwn(ETIQUETAS.ente, te) ? te : '',
    o: t.columnas.some((c) => c.id === o) ? o : t.orden.col,
    d: d === 'asc' || d === 'desc' ? d : t.orden.dir,
  };
}

export function estadoAURL(e) {
  const t = tablaPorId(e.t);
  const p = new URLSearchParams();
  if (t.id !== TABLAS[0].id) p.set('t', t.id);
  if (e.q && e.q.trim()) p.set('q', e.q.trim());
  if (e.g) p.set('g', e.g);
  if (e.te) p.set('te', e.te);
  if (e.o && e.o !== t.orden.col) p.set('o', e.o);
  if (e.d && e.d !== t.orden.dir) p.set('d', e.d);
  return p.toString();
}

export function filasDe(def, datos) {
  const a = datos && Array.isArray(datos[def.origen]) ? datos[def.origen] : [];
  return a.filter((f) => f && typeof f === 'object' && !Array.isArray(f));
}

/** Subgrupos presentes en las filas, en orden canónico. */
export const subgruposDe = (filas) => SUBGRUPOS.filter((s) => filas.some((f) => f.subgrupo === s));

export function filtrarFilas(filas, def, e) {
  const toks = normalizarTexto(e.q ?? '').split(' ').filter(Boolean);
  const textos = def.columnas.filter((c) => c.tipo === 'texto');
  return filas.filter((f) => {
    if (e.g && f.subgrupo !== e.g) return false;
    if (e.te && f.tipo_ente !== e.te) return false;
    if (!toks.length) return true;
    const t = normalizarTexto(textos.map((c) => c.v(f)).join(' '));
    return toks.every((k) => t.includes(k));
  });
}

const comparador = new Intl.Collator('es', { sensitivity: 'base', numeric: true });

/** Orden por columna; los vacíos siempre al final. */
export function ordenarFilas(filas, def, colId, dir) {
  const c = def.columnas.find((x) => x.id === colId) ?? def.columnas[0];
  const clave = c.orden ?? c.v;
  const signo = dir === 'desc' ? -1 : 1;
  const vacio = (v) => v == null || v === '';
  return filas.slice().sort((a, b) => {
    const va = clave(a);
    const vb = clave(b);
    if (vacio(va) || vacio(vb)) return vacio(va) - vacio(vb);
    const r = typeof va === 'number' && typeof vb === 'number' ? va - vb : comparador.compare(String(va), String(vb));
    return signo * r;
  });
}

function celda(c, f) {
  const v = c.v(f);
  if (c.tipo === 'eur') return v == null ? '—' : esc(fmtEuros(v));
  if (c.tipo === 'num') return v == null ? '—' : esc(String(v).replace(/\B(?=(\d{3})+(?!\d))/g, '.'));
  return v === '' ? '—' : esc(v);
}

/** HTML de la tabla. e: {o, d}. La primera columna es la cabecera de fila. */
export function tablaHTML(def, filas, e) {
  if (!filas.length) return '<p class="vacio">Ninguna fila con estos filtros.</p>';
  const th = def.columnas.map((c) => {
    const sort = c.id === e.o ? ` aria-sort="${e.d === 'desc' ? 'descending' : 'ascending'}"` : '';
    return `<th scope="col"${sort}><button type="button" data-orden="${esc(c.id)}">${esc(c.titulo)}</button></th>`;
  }).join('') + '<th scope="col">Fuente</th>';
  const tr = filas.map((f) => {
    const [primera, ...resto] = def.columnas;
    const u = urlSegura(f.fuente_url);
    const etiqueta = [primera.v(f), resto.find((c) => c.id === 'subgrupo')?.v(f)].filter(Boolean).join(' · ');
    const fuente = u ? `<a href="${esc(u)}" ${EXTERNO} aria-label="Fuente: ${esc(etiqueta)}">Fuente</a>` : '—';
    const tds = resto.map((c) => `<td class="${c.tipo === 'texto' ? 't' : 'n'}">${celda(c, f)}</td>`).join('');
    return `<tr><th scope="row">${celda(primera, f)}</th>${tds}<td class="t">${fuente}</td></tr>`;
  }).join('');
  return `<table class="stabla"><caption class="sr">${esc(def.titulo)}</caption><thead><tr>${th}</tr></thead><tbody>${tr}</tbody></table>`;
}

/** Suma de las convocatorias de la tabla de entes, por etiqueta de fiabilidad. */
export function coberturaDesdeEntes(entes) {
  const porTipo = {};
  let total = 0;
  for (const e of Array.isArray(entes) ? entes : []) {
    if (!e || typeof e !== 'object') continue;
    if (esNum(e.n)) total += e.n;
    const t = e.tipos && typeof e.tipos === 'object' ? e.tipos : {};
    for (const k of TIPOS_SUELDO) if (Object.hasOwn(t, k) && esNum(t[k])) porTipo[k] = (porTipo[k] ?? 0) + t[k];
  }
  return { total, porTipo };
}

const fechaES = (iso) => (typeof iso === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(iso) ? iso.split('-').reverse().join('/') : null);

/** «tablas 2026 · datos del 29/12/2026». */
export function textoMeta(meta) {
  const f = fechaES(meta?.fecha_datos);
  return `${etiquetaTablas(meta)}${f ? ` · datos del ${f}` : ''}`;
}

const GRUPOS = { categoria: 'Por categoría profesional', destino: 'Por destino' };
const sel = (a, b) => (a === b ? ' selected' : '');

/** <option> de la tabla, agrupadas en «Por categoría profesional» y «Por destino». */
export function opcionesTablaHTML(actual) {
  return Object.entries(GRUPOS).map(([g, etiqueta]) => `<optgroup label="${esc(etiqueta)}">${TABLAS.filter((t) => t.grupo === g)
    .map((t) => `<option value="${esc(t.id)}"${sel(t.id, actual)}>${esc(t.titulo)}</option>`).join('')}</optgroup>`).join('');
}

export function opcionesSubgrupoHTML(subgrupos, actual) {
  return `<option value="">Todos</option>${subgrupos.filter((s) => SUBGRUPOS.includes(s))
    .map((s) => `<option value="${esc(s)}"${sel(s, actual)}>${esc(s)}</option>`).join('')}`;
}

export function opcionesEnteHTML(actual) {
  return `<option value="">Todos</option>${Object.entries(ETIQUETAS.ente)
    .map(([v, t]) => `<option value="${esc(v)}"${sel(v, actual)}>${esc(t)}</option>`).join('')}`;
}

/** Resumen de cobertura: «N convocatorias vigentes: Según bases n · …». Solo tipos conocidos. */
export function coberturaHTML(cob) {
  const total = esNum(cob?.total) ? cob.total : 0;
  const partes = TIPOS_SUELDO.filter((k) => esNum(cob?.porTipo?.[k]) && Object.hasOwn(cob.porTipo, k))
    .map((k) => `<li><span>${esc(ETIQUETA_TIPO[k])}</span> <b>${esc(String(cob.porTipo[k]))}</b></li>`);
  return `<p><b>${esc(String(total))}</b> convocatorias vigentes en la tabla de entes:</p><ul class="cobertura">${partes.join('')}</ul>`;
}

/** Lista de fuentes de meta (título enlazado si es http(s), y licencia). */
export function fuentesHTML(meta) {
  const lista = Array.isArray(meta?.fuentes) ? meta.fuentes.filter((f) => f && typeof f === 'object') : [];
  return `<ul class="fuentes">${lista.map((f) => {
    const u = urlSegura(f.url);
    const t = esc(txt(f.titulo) || 'Fuente');
    return `<li>${u ? `<a href="${esc(u)}" ${EXTERNO}>${t}</a>` : t}${f.licencia ? ` <small>· ${esc(txt(f.licencia))}</small>` : ''}</li>`;
  }).join('')}</ul>`;
}
