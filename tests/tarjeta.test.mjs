// Render de tarjetas y popups (HTML como texto, sin DOM): escape de todo campo externo.
import { test } from 'node:test';
import assert from 'node:assert/strict';

import { esc, urlSegura, idDom, cardHTML, popupHTML } from '../site/js/tarjeta.js';
import { PLAZAS, HOY } from './datos-prueba.mjs';
import { comprobarHTML, HOSTIL } from './html-seguro.mjs';

const ctx = (extra = {}) => ({ hoy: HOY, hogar: null, distancias: new Map(), sel: null, ...extra });

test('esc escapa los cinco caracteres de HTML', () => {
  assert.equal(esc(`<a href="x" title='y'>&</a>`), '&lt;a href=&quot;x&quot; title=&#39;y&#39;&gt;&amp;&lt;/a&gt;');
  assert.equal(esc(null), '');
});

test('urlSegura solo admite http(s)', () => {
  assert.equal(urlSegura(' https://cido.diba.cat/x '), 'https://cido.diba.cat/x');
  assert.equal(urlSegura('http://a.cat'), 'http://a.cat');
  for (const u of ['javascript:alert(1)', 'data:text/html,x', 'JaVaScRiPt:x', '//evil', '', null, 42]) {
    assert.equal(urlSegura(u), null, String(u));
  }
});

test('idDom deriva un id seguro e inyectivo', () => {
  assert.equal(idDom('cido-123'), 'cido-123');
  const h = idDom(`cido-1${HOSTIL}`);
  assert.match(h, /^[A-Za-z0-9_-]+$/);
  assert.notEqual(idDom('a b'), idDom('a_b'));
});

test('tarjeta con id hostil: sin elementos ni atributos inyectados', () => {
  const r = { ...PLAZAS[0], id: `cido-1${HOSTIL}`, pk: '41.546,2.108' };
  for (const opts of [{}, { peek: true }]) {
    const html = cardHTML(r, ctx({ sel: r.id }), opts);
    comprobarHTML(html);
    assert.ok(!html.includes('<img'));
    const ids = [...html.matchAll(/(?<![\w-])(?:id|aria-labelledby)="([^"]*)"/g)].map((m) => m[1]);
    assert.ok(ids.length >= 2);
    for (const v of ids) assert.match(v, /^[A-Za-z0-9_-]+$/, v);
  }
});

test('tarjeta y popup con todos los campos externos hostiles', () => {
  const r = {
    id: `cido-9${HOSTIL}`, t: HOSTIL, e: HOSTIL, te: 'ayuntamiento', m: HOSTIL, co: HOSTIL, sm: HOSTIL,
    la: 41.5, lo: 2.1, pk: '41.5,2.1', g: HOSTIL, v: HOSTIL, ac: HOSTIL, n: 2, es: 'abierta', op: HOSTIL,
    ti: HOSTIL, rq: HOSTIL, ex: HOSTIL, hf: HOSTIL, bc: HOSTIL, fin: '2027-01-30', ip: '2026-12-01',
    u: `javascript:alert(1)//${HOSTIL}`, uc: `https://x.cat/${HOSTIL}`, ut: `mailto:${HOSTIL}`, w: 'data:text/html,x',
  };
  comprobarHTML(cardHTML(r, ctx()));
  comprobarHTML(cardHTML({ ...r, fin: undefined }, ctx()));
  comprobarHTML(popupHTML(r, ctx({ hogar: { lat: 41, lon: 2 }, distancias: new Map([[r.id, 12.3]]) })));
});

test('enlaces externos con target _blank llevan rel="noopener noreferrer"', () => {
  const r = { ...PLAZAS[0], u: 'https://cido.diba.cat/oposicions/1', uc: 'https://boe.es/x', w: 'https://web.cat', pk: 'x' };
  const html = cardHTML(r, ctx()) + popupHTML(r, ctx());
  const blancos = [...html.matchAll(/<a [^>]*target="_blank"[^>]*>/g)].map((m) => m[0]);
  assert.ok(blancos.length >= 3);
  for (const a of blancos) assert.match(a, /rel="noopener noreferrer"/, a);
});
