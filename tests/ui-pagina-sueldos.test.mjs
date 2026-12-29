// Comprobaciones estáticas de la página «Sueldos» (site/sueldos.html + site/sueldos-app.js) y de los
// enlaces a ella desde la portada.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const RAIZ = join(dirname(fileURLToPath(import.meta.url)), '..');
const leer = (p) => readFileSync(join(RAIZ, p), 'utf8');
const PAG = leer('site/sueldos.html');
const JS = leer('site/sueldos-app.js');
const INDEX = leer('site/index.html');
const CSS = leer('site/styles.css');
const TARJETA = leer('site/js/tarjeta.js');

test('la portada enlaza la página de sueldos desde la cabecera y en móvil', () => {
  assert.match(INDEX, /<header class="top">[\s\S]*<a [^>]*href="\.\/sueldos\.html"[^>]*>Sueldos<\/a>[\s\S]*<\/header>/);
  assert.match(INDEX, /<div class="row only-mobile vbar">[\s\S]*href="\.\/sueldos\.html"[\s\S]*?<\/div>/);
  assert.match(INDEX.split('id="dlgAcerca"')[1], /href="\.\/sueldos\.html#metodo"/);
  assert.match(TARJETA, /href="\.\/sueldos\.html#metodo"/);
});

test('página propia con título, idioma, vuelta a las convocatorias y página actual marcada', () => {
  assert.match(PAG, /<html lang="es">/);
  assert.match(PAG, /<title>Sueldos · Plazas públicas · Cataluña<\/title>/);
  assert.match(PAG, /<meta name="viewport" content="width=device-width, initial-scale=1/);
  assert.match(PAG, /href="\.\/index\.html"/);
  assert.match(PAG, /aria-current="page"/);
  assert.match(PAG, /<script type="module" src="\.\/sueldos-app\.js"><\/script>/);
});

test('controles: tabla (por categoría y por destino), buscador, subgrupo y tipo de ente con etiqueta', () => {
  for (const id of ['sTabla', 'sQ', 'sG', 'sTe']) {
    assert.match(PAG, new RegExp(`<label[^>]*for="${id}"`), id);
    assert.match(PAG, new RegExp(`id="${id}"`), id);
  }
  assert.match(JS, /opcionesTablaHTML\(/);
  const LOGICA = leer('site/js/sueldos-tablas.js');
  assert.match(LOGICA, /Por categoría profesional/);
  assert.match(LOGICA, /Por destino/);
});

test('tabla con scroll horizontal controlado, región con nombre y contador en vivo', () => {
  assert.match(PAG, /<div class="tabla-scroll" id="tabla" role="region" aria-labelledby="sCount" tabindex="0">/);
  assert.match(PAG, /id="sCount"[^>]*aria-live="polite"/);
  assert.match(CSS, /\.tabla-scroll\{[^}]*overflow-x:auto/);
  assert.match(CSS, /\.stabla th\[scope="row"\]\{[^}]*position:sticky/);
});

test('cada #id que usa sueldos-app.js existe en sueldos.html', () => {
  const ids = new Set([...JS.matchAll(/\$\('#([A-Za-z][\w-]*)/g)].map((m) => m[1]));
  assert.ok(ids.size >= 8);
  for (const id of ids) assert.ok(PAG.includes(`id="${id}"`), `falta id="${id}"`);
});

test('los imports de sueldos-app.js existen en su módulo', async () => {
  const m = JS.match(/import\s*\{([^}]+)\}\s*from\s*'(\.\/js\/[\w-]+\.js)'/);
  const mod = await import(join(RAIZ, 'site', m[2]));
  const nombres = m[1].split(',').map((s) => s.trim()).filter(Boolean);
  assert.ok(nombres.length >= 10);
  for (const n of nombres) assert.ok(n in mod, `${n} no se exporta en ${m[2]}`);
});

test('carga perezosa: solo esta página pide sueldos-tablas.json, con ruta relativa', () => {
  assert.match(JS, /fetch\('\.\/data\/sueldos-tablas\.json'/);
  assert.ok(!/fetch\([^)]*https?:/.test(JS));
});

test('descargas de la base: SQLite, cada CSV y la licencia', () => {
  assert.match(PAG, /href="\.\/data\/sueldos\.sqlite" download/);
  for (const t of ['fuentes', 'tablas_generales', 'niveles_cd', 'entes', 'puestos_rpt', 'convocatorias_sueldo', 'bases_cache']) {
    assert.ok(PAG.includes(`href="./data/sueldos/${t}.csv"`), t);
  }
  assert.match(PAG, /href="\.\/data\/sueldos\/LICENCIA\.md"/);
  assert.match(PAG, /CC BY 4\.0/);
});

test('rutas relativas que existen (la SQLite se genera al desplegar)', () => {
  for (const m of PAG.matchAll(/(?:src|href)="([^"#]+)"/g)) {
    const u = m[1];
    if (/^https:\/\//.test(u)) continue;
    assert.ok(u.startsWith('./'), `ruta no relativa: ${u}`);
    if (u === './data/sueldos.sqlite') continue;
    assert.ok(statSync(join(RAIZ, 'site', u)).isFile(), `no existe ${u}`);
  }
});

test('bloque de método: qué incluye, qué no, tablas 2026 y qué significa cada etiqueta', () => {
  const m = PAG.split('id="metodo"')[1] ?? '';
  for (const s of ['sueldo base', 'pagas extra', 'complemento de destino', 'complemento específico', 'trienios',
    'productividad', 'pluses', 'tablas 2026', 'Según bases', 'Registro de puestos', 'Tabla oficial',
    'Estimación (referencia Generalitat)', 'Sueldo no publicado', 'Desde X € + complemento específico no publicado',
    'cifra parcial', 'en puntos', 'personal laboral de ayuntamientos, consells y diputaciones',
    'extraído automáticamente, compruébalo en las bases', 'jornada parcial', 'Sin sueldo calculable']) {
    assert.ok(m.includes(s), s);
  }
  assert.match(m, /id="mFecha"/);
});

test('enlaces externos con rel="noopener noreferrer"; sin analítica ni recursos externos', () => {
  const todo = PAG + JS + leer('site/js/sueldos-tablas.js');
  for (const a of todo.matchAll(/<a\b[^>]*target="_blank"[^>]*>/g)) assert.match(a[0], /rel="noopener noreferrer"/, a[0]);
  assert.ok(!/<script[^>]+src="https?:/i.test(PAG));
  assert.ok(!/google-analytics|gtag\(|plausible|matomo|document\.cookie/i.test(todo));
});

test('el HTML de los datos solo entra por las funciones que escapan', () => {
  const asignaciones = [...JS.matchAll(/\.innerHTML\s*=\s*([^;]+);/g)].map((m) => m[1].trim());
  assert.ok(asignaciones.length >= 3);
  for (const a of asignaciones) {
    assert.match(a, /^(tablaHTML|fuentesHTML|opcionesTablaHTML|opcionesSubgrupoHTML|opcionesEnteHTML|coberturaHTML)\(|^'[^'$`]*'$/, a);
  }
  assert.ok(!/insertAdjacentHTML|outerHTML|document\.write/.test(JS));
});
