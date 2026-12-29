// Comprobaciones estáticas de la interfaz: lo que app.js espera existe en index.html, los
// imports resuelven, las rutas son relativas y no hay datos personales ni rastreadores.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const RAIZ = join(dirname(fileURLToPath(import.meta.url)), '..');
const leer = (p) => readFileSync(join(RAIZ, p), 'utf8');
const HTML = leer('site/index.html');
const APP = leer('site/app.js');
const CSS = leer('site/styles.css');

// Ids que app.js crea en tiempo de ejecución.
const DINAMICOS = new Set(['km', 'kmOut']);

test('cada #id que usa app.js existe en index.html', () => {
  const ids = new Set([...APP.matchAll(/\$\('#([A-Za-z][\w-]*)/g)].map((m) => m[1]));
  for (const m of APP.matchAll(/getElementById\('([A-Za-z][\w-]*)'\)/g)) ids.add(m[1]);
  assert.ok(ids.size > 15);
  for (const id of ids) {
    if (DINAMICOS.has(id)) continue;
    assert.ok(HTML.includes(`id="${id}"`), `falta id="${id}" en index.html`);
  }
});

test('grupos de chips del panel presentes', () => {
  for (const g of ['estado', 'plazo', 'grupo', 'ente', 'vinculo', 'bolsa', 'acceso', 'prov']) {
    assert.ok(HTML.includes(`class="chips" data-f="${g}"`), g);
  }
});

test('cada data-act del HTML lo atiende onAct', () => {
  const acts = new Set([...HTML.matchAll(/data-act="([\w-]+)"/g)].map((m) => m[1]));
  for (const m of APP.matchAll(/data-act="([\w-]+)"/g)) acts.add(m[1]);
  for (const a of acts) assert.ok(APP.includes(`case '${a}'`), `data-act="${a}" sin manejador`);
});

test('los imports de app.js existen en sus módulos', async () => {
  for (const m of APP.matchAll(/import\s*\{([^}]+)\}\s*from\s*'(\.\/js\/[\w-]+\.js)'/g)) {
    const nombres = m[1].split(',').map((s) => s.trim()).filter(Boolean);
    const mod = await import(join(RAIZ, 'site', m[2]));
    for (const n of nombres) assert.ok(n in mod, `${n} no se exporta en ${m[2]}`);
  }
});

test('rutas relativas: datos, vendor, estilos y módulos', () => {
  for (const ref of ['./data/plazas.json', './data/meta.json', './data/municipios.json']) {
    assert.ok(APP.includes(ref) || HTML.includes(ref), ref);
  }
  for (const m of HTML.matchAll(/(?:src|href)="([^"#]+)"/g)) {
    const u = m[1];
    if (/^https:\/\//.test(u)) continue; // enlaces externos de atribución
    assert.ok(u.startsWith('./'), `ruta no relativa: ${u}`);
    assert.ok(statSync(join(RAIZ, 'site', u)).isFile(), `no existe ${u}`);
  }
  assert.ok(!/(src|href)="\//.test(HTML), 'rutas absolutas en index.html');
});

test('sin recursos externos salvo teselas OSM; sin analítica ni fuentes web', () => {
  const todo = HTML + APP + CSS;
  assert.ok(!/<script[^>]+src="https?:/i.test(HTML), 'script externo');
  assert.ok(!/<link[^>]+href="https?:[^"]*\.css/i.test(HTML), 'CSS externo');
  assert.ok(!/@import|@font-face|fonts\.googleapis|gstatic/i.test(CSS));
  assert.ok(!/google-analytics|gtag\(|googletagmanager|plausible|matomo|clarity|hotjar|document\.cookie/i.test(todo));
  const hosts = [...APP.matchAll(/fetch\(([^)]*)\)/g)].map((m) => m[1]);
  assert.ok(hosts.every((h) => !/https?:/.test(h)), 'fetch a un dominio externo');
});

test('agrupación sin disableClusteringAtZoom ni araña en el zoom máximo', () => {
  assert.ok(!APP.includes('disableClusteringAtZoom'));
  assert.match(APP, /spiderfyOnMaxZoom:\s*false/);
  assert.match(APP, /clusterclick/);
});

test('todo target="_blank" lleva rel="noopener noreferrer"', () => {
  const todo = HTML + APP + leer('site/js/tarjeta.js');
  const enlaces = [...todo.matchAll(/<a\b[^>]*target="_blank"[^>]*>/g)].map((m) => m[0]);
  assert.ok(enlaces.length > 5);
  for (const a of enlaces) assert.match(a, /rel="noopener noreferrer"/, a);
  assert.ok(!/target="_blank" rel="noopener">/.test(todo));
});

test('ids del DOM derivados con idDom, nunca con el id crudo', () => {
  assert.ok(!/getElementById\(`c-\$\{id\}`\)/.test(APP));
  assert.ok(!/id="c-\$\{esc\(r\.id\)\}"/.test(APP + leer('site/js/tarjeta.js')));
  assert.match(APP, /getElementById\(`c-\$\{idDom\(id\)\}`\)/);
});

test('teclado en el mapa: marcadores y grupos atienden Enter/Espacio (M1)', () => {
  assert.match(APP, /m\.on\('keypress',/);
  assert.match(APP, /clusters\.on\('clusterkeypress',/);
  assert.match(APP, /esTeclaActivar\(/);
});

test('«Tocar el mapa»: tocar un marcador o un grupo también fija el hogar (M2)', () => {
  const cuerpo = (nombre) => APP.split(`function ${nombre}(`)[1]?.split('\n}\n')[0] ?? '';
  assert.match(cuerpo('onClusterClick'), /if \(S\.picking\) \{ elegirHogarEn\(/);
  assert.match(cuerpo('onMarcador'), /if \(S\.picking\) \{ elegirHogarEn\(/);
  assert.match(cuerpo('onClickMapa'), /elegirHogarEn\(e\.latlng\)/);
  assert.match(cuerpo('elegirHogarEn'), /terminarPick\(\)/);
});

test('«Ver en el mapa» con teclado: foco al popup y vuelta al botón al cerrar (M8)', () => {
  const cuerpo = (nombre) => APP.split(`function ${nombre}(`)[1]?.split('\n}\n')[0] ?? '';
  assert.match(APP, /case 'locate': verEnMapa\(id, b\)/);
  assert.match(cuerpo('verEnMapa'), /enfocar: true, opener/);
  assert.match(cuerpo('abrirPopup'), /\.focus\(\{ preventScroll: true \}\)/);
  assert.match(APP, /map\.on\('popupclose', \(e\) => \{[^}]{0,250}devolverFoco\(e\.popup\.opener\)/);
  assert.match(cuerpo('cerrarPeek'), /devolverFoco/);
});

test('el toast se coloca por encima de la atribución del mapa (M3)', () => {
  const cuerpo = APP.split('function toast(')[1]?.split('\n}\n')[0] ?? '';
  assert.match(cuerpo, /\.leaflet-control-attribution/);
  assert.match(cuerpo, /style\.bottom/);
});

test('móvil: pie de filtros con 16 px a ambos lados y enlace «+ N» de 24 px (M4)', () => {
  const movil = CSS.split('@media (max-width:1023px){').slice(1).join('');
  assert.match(movil, /\.f-foot\{[^}]*padding-inline:16px/);
  assert.match(movil, /\.f-foot \.btn\{[^}]*min-width:0/);
  assert.match(CSS, /\.sp-link\{[^}]*min-height:24px/);
});

test('el pin del hogar queda por debajo de los grupos y no tapa su número (M10)', () => {
  const cuerpo = APP.split('function dibujarHogar(')[1]?.split('\n}\n')[0] ?? '';
  assert.match(cuerpo, /zIndexOffset: -\d+/);
  assert.ok(!/zIndexOffset: 1000/.test(cuerpo));
});

test('el hogar no se escribe en la URL', () => {
  assert.ok(!/searchParams\.set\('hogar'|[?&]hogar=/.test(APP));
});

test('atribuciones visibles: OSM, CIDO con licencia y municipios', () => {
  assert.match(APP, /openstreetmap\.org\/copyright/);
  assert.match(HTML, /CC BY 4\.0/);
  assert.match(HTML, /Dades obertes de Catalunya/);
  assert.match(HTML, /Llicència oberta d'ús d'informació/);
});

test('textos obligatorios: «Laboral» nunca «laboral fijo»; aviso de sede; actualización diaria', () => {
  const todo = (HTML + APP).toLowerCase();
  assert.ok(!todo.includes('laboral fijo'));
  assert.match(HTML + APP, /hasta la sede del ente/);
  assert.match(HTML, /a diario/);
  assert.match(HTML, /más de 4 días/);
  assert.match(HTML, /Convocatorias estatales y sin ubicación/);
  assert.ok(!/semanal/i.test(HTML + APP));
});

test('docs-entrada solo conserva municipios-cat.json (M6)', () => {
  assert.deepEqual(readdirSync(join(RAIZ, 'docs-entrada')), ['municipios-cat.json']);
});

test('sin referencias a documentos ni procesos internos (M6)', () => {
  const lista = [...ficheros('site'), ...ficheros('scripts'), ...ficheros('tests'), ...ficheros('docs'), ...ficheros('.github'), 'README.md'];
  const interno = new RegExp(['tarjeta ' + 'C\\b', 'encar' + 'go', 'versi[oó]n ' + 'privada', 'DATA-' + 'SPEC', 'DIS' + 'ENO\\.md', 'mock' + 'up\\.html', 'SUELDOS-' + 'SPEC', '_g-' + 'entrada'].join('|'), 'i');
  for (const p of lista) {
    if (p.endsWith('.png')) continue;
    assert.ok(!interno.test(leer(p)), `referencia interna en ${p}: ${leer(p).match(interno)?.[0]}`);
  }
});

function ficheros(dir) {
  const out = [];
  for (const n of readdirSync(join(RAIZ, dir))) {
    const p = join(dir, n);
    if (n === 'vendor' || n === 'data' || n === 'fixtures' || n === '__pycache__') continue;
    if (statSync(join(RAIZ, p)).isDirectory()) out.push(...ficheros(p));
    else out.push(p);
  }
  return out;
}

test('privacidad: sin nombres personales, rutas del sistema ni correos', () => {
  const lista = [...ficheros('site'), ...ficheros('scripts'), ...ficheros('tests'), ...ficheros('docs'), ...ficheros('.github')];
  for (const extra of ['README.md', 'LICENSE', '.gitignore']) {
    try { statSync(join(RAIZ, extra)); lista.push(extra); } catch { /* aún no existe */ }
  }
  const prohibido = new RegExp(['Jos' + 'ep', 'Oliv' + 'é', 'Alf' + 'red', 'Man' + 'do\\b', 'Her' + 'mes', '/ho' + 'me/', '/ro' + 'ot/'].join('|'));
  const correo = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}/g;
  for (const p of lista) {
    if (p.endsWith('.png')) continue;
    const txt = leer(p);
    assert.ok(!prohibido.test(txt), `dato personal o ruta en ${p}`);
    for (const m of txt.matchAll(correo)) {
      assert.equal(m[0], 'plazas-publicas@example.invalid', `correo en ${p}: ${m[0]}`);
    }
    // Los tests de Python contienen la cadena solo dentro de assertNotIn(...).
    if (!/^tests[\\/]test_\w+\.py$/.test(p)) {
      assert.ok(!/github\.io|github\.com\//.test(txt), `URL de GitHub en ${p}`);
    }
  }
});
