// Página «Sueldos» — DOM. La lógica (tablas, filtros, orden, URL y HTML escapado) vive en
// ./js/sueldos-tablas.js. Los datos (sueldos-tablas.json) solo se piden en esta página.
import {
  tablaPorId, estadoDesdeURL, estadoAURL, filasDe, filtrarFilas, ordenarFilas, tablaHTML, subgruposDe,
  coberturaDesdeEntes, textoMeta, fuentesHTML, opcionesTablaHTML, opcionesSubgrupoHTML, opcionesEnteHTML,
  coberturaHTML,
} from './js/sueldos-tablas.js';

const $ = (s, el = document) => el.querySelector(s);
const fmtN = (n) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.');

let datos = null;
let E = estadoDesdeURL(location.search);

async function cargar() {
  try {
    const r = await fetch('./data/sueldos-tablas.json', { credentials: 'same-origin' });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    datos = await r.json();
  } catch {
    $('#sCount').textContent = 'No hemos podido cargar las tablas de sueldos. Comprueba la conexión y recarga la página.';
    return;
  }
  const meta = datos.meta ?? {};
  $('#sMeta').textContent = textoMeta(meta);
  const f = typeof meta.fecha_datos === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(meta.fecha_datos) ? meta.fecha_datos.split('-').reverse().join('/') : '—';
  $('#mFecha').textContent = f;
  $('#sFuentes').innerHTML = fuentesHTML(meta);
  $('#mCobertura').innerHTML = coberturaHTML(coberturaDesdeEntes(datos.entes));
  pintar();
  // La tabla se pinta tras la carga y desplaza el contenido: se vuelve al ancla pedida (#metodo…).
  if (location.hash.length > 1) document.getElementById(location.hash.slice(1))?.scrollIntoView();
}

function pintar({ foco = null } = {}) {
  const def = tablaPorId(E.t);
  $('#sTabla').innerHTML = opcionesTablaHTML(def.id);
  const todas = filasDe(def, datos);
  const conG = def.filtros.includes('g');
  const conTe = def.filtros.includes('te');
  $('#sGBox').hidden = !conG;
  $('#sTeBox').hidden = !conTe;
  if (conG) $('#sG').innerHTML = opcionesSubgrupoHTML(subgruposDe(todas), E.g);
  if (conTe) $('#sTe').innerHTML = opcionesEnteHTML(E.te);
  const q = $('#sQ');
  if (document.activeElement !== q && q.value !== E.q) q.value = E.q;
  $('#sDesc').textContent = def.descripcion;
  const filas = ordenarFilas(filtrarFilas(todas, def, E), def, E.o, E.d);
  $('#sCount').textContent = filas.length === todas.length
    ? `${def.titulo}: ${fmtN(filas.length)} ${filas.length === 1 ? 'fila' : 'filas'}`
    : `${def.titulo}: ${fmtN(filas.length)} de ${fmtN(todas.length)} filas`;
  $('#tabla').innerHTML = tablaHTML(def, filas, E);
  if (foco) $(`#tabla button[data-orden="${CSS.escape(foco)}"]`)?.focus();
  const qs = estadoAURL(E);
  const nueva = location.pathname + (qs ? `?${qs}` : '') + location.hash;
  if (nueva !== location.pathname + location.search + location.hash) history.replaceState(null, '', nueva);
}

function cambiar(cambios, opciones) {
  E = { ...E, ...cambios };
  if (datos) pintar(opciones);
}

function enlazar() {
  $('#sTabla').addEventListener('change', (e) => {
    const def = tablaPorId(e.target.value);
    // Al cambiar de tabla: su orden por defecto; se conserva la búsqueda y el subgrupo si aplica.
    cambiar({ t: def.id, o: def.orden.col, d: def.orden.dir, g: def.filtros.includes('g') ? E.g : '', te: def.filtros.includes('te') ? E.te : '' });
  });
  let t = null;
  $('#sQ').addEventListener('input', (e) => {
    clearTimeout(t);
    const v = e.target.value.slice(0, 100);
    t = setTimeout(() => cambiar({ q: v }), 150);
  });
  $('#sG').addEventListener('change', (e) => cambiar({ g: e.target.value }));
  $('#sTe').addEventListener('change', (e) => cambiar({ te: e.target.value }));
  $('#tabla').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-orden]');
    if (!b) return;
    const o = b.dataset.orden;
    const def = tablaPorId(E.t);
    const d = E.o === o ? (E.d === 'asc' ? 'desc' : 'asc') : (def.columnas.find((c) => c.id === o)?.tipo === 'texto' ? 'asc' : 'desc');
    cambiar({ o, d }, { foco: o });
  });
}

enlazar();
cargar();
