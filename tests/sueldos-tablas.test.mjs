// Página «Sueldos»: tablas por categoría profesional y por destino (lógica pura de
// site/js/sueldos-tablas.js): definiciones, filtros, orden, URL compartible y HTML escapado.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  TABLAS, tablaPorId, estadoDesdeURL, estadoAURL, filasDe, filtrarFilas, ordenarFilas, tablaHTML,
  subgruposDe, coberturaDesdeEntes, textoMeta, fuentesHTML, opcionesTablaHTML, opcionesSubgrupoHTML, opcionesEnteHTML,
  coberturaHTML,
} from '../site/js/sueldos-tablas.js';
import { comprobarHTML, HOSTIL } from './html-seguro.mjs';

const RAIZ = join(dirname(fileURLToPath(import.meta.url)), '..');
const REAL = JSON.parse(readFileSync(join(RAIZ, 'site/data/sueldos-tablas.json'), 'utf8'));
const texto = (html) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const U = 'https://analisi.transparenciacatalunya.cat/resource/cywt-i78c.csv';

const DATOS = {
  meta: { anio_tablas: 2026, fecha_datos: '2026-12-29', fecha_tablas: '2026-12-29' },
  subgrupos: [
    { subgrupo: 'C2', sueldo: 10000, extras: 1000, trienio_anual: 300, rango_adm_general: [20000, 21000, 22000], fuente_url: U },
    { subgrupo: 'A1', sueldo: 16646.88, extras: 1712.1, trienio_anual: 706.6, rango_adm_general: [35007.96, 35007.96, 59448.58], fuente_url: U },
    { subgrupo: 'AP', sueldo: 9000, extras: 900, trienio_anual: 236.6, fuente_url: U },
  ],
  entes: [
    { ente: "Ajuntament d'Abrera", tipo_ente: 'ayuntamiento', n: 2, n_con_sueldo: 1, n_sin_dato: 1, rango: [35007.96, 35007.96], tipos: { estimacion: 1, sin_dato: 1 }, fuente_url: U },
    { ente: 'Universitat de Girona', tipo_ente: 'universidad', n: 3, n_con_sueldo: 0, n_sin_dato: 3, tipos: { sin_dato: 3 } },
    { ente: 'Departament de Salut', tipo_ente: 'generalitat', n: 4, n_con_sueldo: 4, n_sin_dato: 0, rango: [25000, 61000], tipos: { bases: 1, rpt: 3 }, fuente_url: U },
  ],
};

test('tablas por categoría profesional y por destino, con fuente en cada fila', () => {
  const ids = TABLAS.map((t) => t.id);
  assert.deepEqual(ids, ['subgrupos', 'cuerpos', 'taula', 'vi_conveni', 'mossos', 'entes', 'departamentos', 'niveles']);
  assert.deepEqual([...new Set(TABLAS.map((t) => t.grupo))], ['categoria', 'destino']);
  for (const t of TABLAS) {
    assert.ok(t.titulo && t.columnas.length >= 2, t.id);
    assert.ok(t.columnas.some((c) => c.id === t.orden.col), `${t.id}: orden por defecto`);
    assert.ok(Array.isArray(REAL[t.origen]) && REAL[t.origen].length > 0, `${t.id}: sin datos en ${t.origen}`);
  }
  assert.equal(tablaPorId('nada').id, 'subgrupos');
  assert.equal(tablaPorId('__proto__').id, 'subgrupos');
});

test('URL compartible: tabla, búsqueda, subgrupo, tipo de ente y orden; lo inválido cae al defecto', () => {
  const e = { t: 'entes', q: 'girona', g: '', te: 'ayuntamiento', o: 'n', d: 'desc' };
  const qs = estadoAURL(e);
  assert.equal(qs, 't=entes&q=girona&te=ayuntamiento&o=n&d=desc');
  assert.deepEqual(estadoDesdeURL(`?${qs}`), e);
  const def = estadoDesdeURL('');
  assert.equal(def.t, 'subgrupos');
  assert.equal(estadoAURL(def), '');
  const malo = estadoDesdeURL(`?t=${encodeURIComponent(HOSTIL)}&g=Z9&te=constructor&o=${encodeURIComponent(HOSTIL)}&d=up&q=${'x'.repeat(500)}`);
  assert.equal(malo.t, 'subgrupos');
  assert.equal(malo.g, '');
  assert.equal(malo.te, '');
  assert.equal(malo.o, tablaPorId('subgrupos').orden.col);
  assert.equal(malo.d, tablaPorId('subgrupos').orden.dir);
  assert.ok(malo.q.length <= 100);
  // El tipo de ente solo vale en la tabla de entes; el subgrupo, en las que lo tienen.
  assert.equal(estadoDesdeURL('?t=niveles&g=A1&te=ayuntamiento').g, '');
  assert.equal(estadoDesdeURL('?t=niveles&g=A1&te=ayuntamiento').te, '');
});

test('filtros: búsqueda sin acentos ni mayúsculas, subgrupo y tipo de ente', () => {
  const ent = tablaPorId('entes');
  const filas = filasDe(ent, DATOS);
  assert.deepEqual(filtrarFilas(filas, ent, { q: 'ABRERÁ', g: '', te: '' }).map((f) => f.ente), ["Ajuntament d'Abrera"]);
  assert.deepEqual(filtrarFilas(filas, ent, { q: '', g: '', te: 'universidad' }).map((f) => f.ente), ['Universitat de Girona']);
  const sub = tablaPorId('subgrupos');
  assert.deepEqual(filtrarFilas(filasDe(sub, DATOS), sub, { q: '', g: 'A1', te: '' }).map((f) => f.subgrupo), ['A1']);
  assert.deepEqual(subgruposDe(filasDe(sub, DATOS)), ['A1', 'C2', 'AP']);
  assert.deepEqual(filasDe(sub, { subgrupos: 'x' }), []);
  assert.deepEqual(filasDe(sub, { subgrupos: [null, 3, 'a', { subgrupo: 'A1' }] }), [{ subgrupo: 'A1' }]);
});

test('orden: subgrupos en orden canónico, números con vacíos al final, texto en español', () => {
  const sub = tablaPorId('subgrupos');
  const f = filasDe(sub, DATOS);
  assert.deepEqual(ordenarFilas(f, sub, 'subgrupo', 'asc').map((x) => x.subgrupo), ['A1', 'C2', 'AP']);
  assert.deepEqual(ordenarFilas(f, sub, 'p50', 'desc').map((x) => x.subgrupo), ['A1', 'C2', 'AP']);
  assert.deepEqual(ordenarFilas(f, sub, 'p50', 'asc').map((x) => x.subgrupo), ['C2', 'A1', 'AP']);
  const ent = tablaPorId('entes');
  assert.deepEqual(ordenarFilas(filasDe(ent, DATOS), ent, 'ente', 'asc').map((x) => x.ente),
    ["Ajuntament d'Abrera", 'Departament de Salut', 'Universitat de Girona']);
  assert.deepEqual(ordenarFilas(filasDe(ent, DATOS), ent, 'hasta', 'desc').map((x) => x.ente)[2], 'Universitat de Girona');
});

test('HTML de la tabla: cabeceras ordenables con aria-sort, importes en €, enlace a la fuente', () => {
  const ent = tablaPorId('entes');
  const html = tablaHTML(ent, filasDe(ent, DATOS), { o: 'n', d: 'desc' });
  comprobarHTML(html);
  assert.match(html, /<th scope="col" aria-sort="descending"><button type="button" data-orden="n">/);
  assert.match(html, /<th scope="row">Ajuntament d&#39;Abrera<\/th>/);
  assert.match(texto(html), /35\.008 €/);
  assert.match(texto(html), /Estimación \(referencia Generalitat\) 1/);
  assert.match(texto(html), /Sueldo no publicado 3/);
  assert.match(html, /<a href="https:\/\/analisi[^"]*" target="_blank" rel="noopener noreferrer" aria-label="Fuente: Ajuntament d&#39;Abrera">Fuente<\/a>/);
  // Sin fuente: no hay enlace (los entes sin cifra no llevan fuente_url).
  assert.equal((html.match(/>Fuente<\/a>/g) ?? []).length, 2);
  assert.equal(tablaHTML(ent, [], { o: 'n', d: 'desc' }), '<p class="vacio">Ninguna fila con estos filtros.</p>');
});

test('escape: textos, claves de tipos, fuente y números hostiles en cualquier tabla', () => {
  const malo = {
    subgrupos: [{ subgrupo: HOSTIL, sueldo: HOSTIL, extras: 1, rango_adm_general: [HOSTIL, 2, 3], fuente_url: `javascript:alert(1)//${HOSTIL}` }],
    cuerpos_rlt: [{ subgrupo: 'A1', cuerpo: HOSTIL, n: HOSTIL, cd: [HOSTIL, 30], bruto: [1, 2, 3], fuente_url: `https://x.cat/${HOSTIL}` }],
    taula_general: [{ subgrupo: HOSTIL, nivel: HOSTIL, fila: 1, ce_anual: 1, bruto: 2, fuente_url: 'data:text/html,x' }],
    laborales_vi_conveni: [{ subgrupo: HOSTIL, sou_base: 1, complement_grup: 2, bruto: 3, fuente_url: U }],
    mossos: [{ denominacion: HOSTIL, subgrupo: 'A1', nivel_cd: 30, ce_anual: 1, bruto: 2, fuente_url: U }],
    entes: [{ ente: HOSTIL, tipo_ente: HOSTIL, n: 1, tipos: { [HOSTIL]: HOSTIL, bases: 2 }, rango: HOSTIL, fuente_url: U }],
    departamentos_rlt: [{ departamento: HOSTIL, subgrupo: HOSTIL, n: 1, cd: HOSTIL, bruto: HOSTIL, fuente_url: U }],
    niveles_cd: [{ nivel: HOSTIL, cd_anual: HOSTIL, cd_con_extras: 1, fuente_url: U }],
  };
  for (const t of TABLAS) {
    const filas = filasDe(t, malo);
    assert.equal(filas.length, 1, t.id);
    for (const col of t.columnas) {
      const html = tablaHTML(t, ordenarFilas(filas, t, col.id, 'asc'), { o: col.id, d: 'asc' });
      comprobarHTML(html);
      assert.ok(!html.includes('javascript:') && !html.includes('data:text'), t.id);
    }
  }
  comprobarHTML(fuentesHTML({ fuentes: [{ titulo: HOSTIL, url: `javascript:${HOSTIL}`, licencia: HOSTIL }, { titulo: 'SEPG', url: 'https://sepg.es/x', licencia: 'Ley 37/2007' }, 'x', null] }));
  assert.equal(textoMeta({ anio_tablas: HOSTIL, fecha_datos: HOSTIL }), 'tablas 2026');
});

test('cobertura de las convocatorias vigentes a partir de la tabla de entes', () => {
  assert.deepEqual(coberturaDesdeEntes(DATOS.entes), { total: 9, porTipo: { bases: 1, rpt: 3, estimacion: 1, sin_dato: 4 } });
  const real = coberturaDesdeEntes(REAL.entes);
  assert.ok(real.total > 1000);
  assert.ok(real.porTipo.sin_dato > 0 && real.porTipo.bases > 0);
});

test('opciones de los selectores y cobertura: HTML escapado y seleccionado el valor del estado', () => {
  const t = opcionesTablaHTML('entes');
  comprobarOpciones(t);
  assert.match(t, /<optgroup label="Por categoría profesional">/);
  assert.match(t, /<optgroup label="Por destino">/);
  assert.match(t, /<option value="entes" selected>/);
  const s = opcionesSubgrupoHTML(['A1', 'C2'], 'C2');
  assert.match(s, /<option value="">Todos<\/option><option value="A1">A1<\/option><option value="C2" selected>C2<\/option>/);
  assert.match(opcionesEnteHTML('universidad'), /<option value="universidad" selected>Universidad<\/option>/);
  const c = coberturaHTML({ total: 9, porTipo: { bases: 1, [HOSTIL]: 2, sin_dato: 4 } });
  comprobarHTML(c);
  assert.match(texto(c), /9 convocatorias vigentes/);
  assert.match(texto(c), /Según bases 1/);
  assert.ok(!c.includes('<img'));
});

function comprobarOpciones(html) {
  comprobarHTML(html.replace(/<\/?(?:option|optgroup)\b[^>]*>/g, ''));
  for (const m of html.matchAll(/<(option|optgroup)\b([^>]*)>/g)) assert.match(m[2], /^(?: (?:value|label)="[^"<>]*"| selected)*$/, m[0]);
}

test('textoMeta: «tablas 2026 · datos del 29/12/2026»', () => {
  assert.equal(textoMeta(DATOS.meta), 'tablas 2026 · datos del 29/12/2026');
  assert.equal(textoMeta(REAL.meta).startsWith('tablas 2026'), true);
});

test('todas las tablas reales se pintan con HTML seguro y caben en una página razonable', () => {
  for (const t of TABLAS) {
    const filas = filasDe(t, REAL);
    const html = tablaHTML(t, ordenarFilas(filas, t, t.orden.col, t.orden.dir), { o: t.orden.col, d: t.orden.dir });
    comprobarHTML(html);
    assert.ok(filas.length > 0 && filas.length < 1000, t.id);
  }
});
