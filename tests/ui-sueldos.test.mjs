// Comprobaciones estáticas del sueldo en la interfaz principal: panel de filtro, nota junto al
// contador, orden, carga de datos y estilos de las etiquetas de fiabilidad.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const RAIZ = join(dirname(fileURLToPath(import.meta.url)), '..');
const leer = (p) => readFileSync(join(RAIZ, p), 'utf8');
const HTML = leer('site/index.html');
const APP = leer('site/app.js');
const CSS = leer('site/styles.css');
const cuerpo = (nombre) => APP.split(`function ${nombre}(`)[1]?.split('\n}\n')[0] ?? '';

test('panel: «Sueldo bruto anual mínimo» con campo en €, atajos 25–50 k e «Incluir estimaciones»', () => {
  assert.match(HTML, /<legend>Sueldo bruto anual mínimo<\/legend>/);
  assert.match(HTML, /<input id="fSueldo"[^>]*type="number"[^>]*inputmode="numeric"/);
  assert.match(HTML, /<label[^>]*for="fSueldo"/);
  assert.match(HTML, /class="chips" data-f="sueldo"/);
  for (const v of [25000, 30000, 35000, 40000, 50000]) assert.ok(HTML.includes(`data-v="${v}"`), String(v));
  assert.match(HTML, /<input id="fEstim" type="checkbox" checked>/);
  assert.match(HTML, /Incluir estimaciones/);
  assert.match(HTML, /se compara el máximo/);
  assert.match(HTML, /tablas 2026/);
});

test('orden por sueldo en el selector', () => {
  assert.match(HTML, /<option value="sueldo">Sueldo: mayor primero<\/option>/);
  assert.match(HTML, /<option value="sueldo_asc">Sueldo: menor primero<\/option>/);
});

test('nota junto al contador: «N sin sueldo calculable fuera del filtro» con botón «Incluirlas»', () => {
  assert.match(HTML, /id="salNota"/);
  const c = cuerpo('pintarNotaSueldo');
  assert.match(c, /sin sueldo calculable fuera del filtro/);
  assert.match(c, /data-act="incl-sin"[^`]*>Incluirlas</);
  assert.match(c, /data-act="excl-sin"/);
  // mJ1: sin la sigla «CE» junto al contador
  assert.ok(c.includes("${plural(rs.incompletos, 'cifra', 'cifras')} sin complemento específico publicado: se compara el «desde»"), 'mJ1');
  assert.ok(!c.includes('CE no publicado'));
  assert.match(c, /jornada parcial/);
  assert.match(cuerpo('render'), /resumenSueldo\(/);
  assert.match(APP, /case 'incl-sin'/);
  assert.match(APP, /case 'excl-sin'/);
});

test('sueldos.json se carga en paralelo con plazas.json; sueldos-tablas.json nunca en la portada', () => {
  assert.match(APP, /leerJSON\('\.\/data\/sueldos\.json'\)/);
  assert.match(cuerpo('cargar'), /adjuntarSueldos\(/);
  assert.ok(!APP.includes('sueldos-tablas.json'));
  assert.ok(!HTML.includes('sueldos-tablas.json'));
  assert.match(HTML, /<link rel="preload" href="\.\/data\/sueldos\.json" as="fetch" crossorigin="anonymous">/);
  // Un fallo de sueldos.json no impide pintar las convocatorias.
  assert.match(APP, /leerJSON\('\.\/data\/sueldos\.json'\)\.catch\(\(\) => null\)/);
});

test('la tarjeta recibe si hay sueldos y la etiqueta de tablas saneada', () => {
  assert.match(APP, /const ctxTarjeta = \(\) => \(\{[^}]*sueldos: S\.sueldosOk[^}]*tablas: S\.tablas/);
  assert.match(APP, /S\.tablas = etiquetaTablas\(/);
});

test('el campo de sueldo se normaliza antes de filtrar', () => {
  assert.match(APP, /normalizarMinimo\(/);
  assert.match(cuerpo('alternarChip'), /grupo === 'sueldo'/);
});

test('estilos: etiqueta con borde distinto por tipo, forma SVG y colores por token (claro/oscuro)', () => {
  for (const sel of ['.c-sal{', '.sal-tag{', '.sal-ico{', '.sal-val{', '.sal-jor{', '.sal-dud{', '.c-sal-det', '.salnota{']) {
    assert.ok(CSS.includes(sel), sel);
  }
  assert.match(CSS, /\.sal-estimacion \.sal-tag\{[^}]*border-style:dashed/);
  assert.match(CSS, /\.sal-sin_dato \.sal-tag,\.sal-ninguno \.sal-tag\{[^}]*border-style:dotted/);
  const bloque = CSS.split('/* ───────────── SUELDO')[1]?.split('/* ─────────────')[0] ?? '';
  assert.ok(bloque.length > 200, 'falta el bloque de estilos de sueldo');
  assert.ok(!/#[0-9a-fA-F]{3,6}\b/.test(bloque), 'colores fijos en el bloque de sueldo: usa los tokens');
});

test('Acerca de explica el sueldo: qué incluye, qué no y las etiquetas', () => {
  const ab = HTML.split('id="dlgAcerca"')[1] ?? '';
  assert.match(ab, /<h3>Sueldos<\/h3>/);
  for (const s of ['sin trienios', 'tablas 2026', 'Según bases', 'Registro de puestos', 'Tabla oficial', 'Estimación (referencia Generalitat)', 'Sueldo no publicado']) {
    assert.ok(ab.includes(s), s);
  }
});

test('m2: los textos estáticos citan la cifra parcial sin la sigla «CE»', () => {
  assert.ok(!HTML.includes('+ CE no publicado'));
  const ab = HTML.split('id="dlgAcerca"')[1] ?? '';
  assert.ok(ab.includes('Desde X € + complemento específico no publicado'));
});
