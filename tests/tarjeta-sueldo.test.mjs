// Sueldo en tarjeta y popup: etiqueta de fiabilidad (texto + forma), cifra, jornada, «tablas 2026»,
// desglose desplegable y escape de todo lo que viene de sueldos.json.
import { test } from 'node:test';
import assert from 'node:assert/strict';

import { cardHTML, popupHTML, sueldoHTML } from '../site/js/tarjeta.js';
import { infoSueldo } from '../site/js/sueldos.js';
import { PLAZAS, HOY } from './datos-prueba.mjs';
import { comprobarHTML, HOSTIL } from './html-seguro.mjs';

const F = 'https://www.dipta.cat/bopt/x.pdf';
const ctx = (extra = {}) => ({ hoy: HOY, hogar: null, distancias: new Map(), sel: null, sueldos: true, tablas: 'tablas 2026', ...extra });
const conSu = (e) => ({ ...PLAZAS[0], pk: '41.546,2.108', su: e === null ? null : infoSueldo(e) });
const texto = (html) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');

const BASES = {
  tipo: 'bases', min: 15817.56, max: 15817.56, extraccion_dudosa: true, fuente_url: F,
  desglose: { sueldo: 8232.84, extras: 1372.14, cd: 5341.98, ce: 870.6, jornada: '20 h/setmana' },
  avisos: ['jornada parcial (20 h/setmana)'],
};
const INCOMPLETO = {
  tipo: 'tabla', min: 27287.2, max: null, incompleto: true, fuente_url: F,
  desglose: { sueldo: 16646.88, extras: 1712.1, cd: 8928.22, ce: null, ce_referencia_p90: 14492.38 },
  avisos: ['CE no publicado'],
};

test('según bases: etiqueta, cifra, «tablas 2026», jornada y aviso de extracción automática', () => {
  const t = texto(cardHTML(conSu(BASES), ctx()));
  assert.match(t, /Según bases/);
  assert.match(t, /15\.818 €/);
  assert.match(t, /tablas 2026/);
  assert.match(t, /Jornada parcial: 20 h\/setmana/);
  assert.match(t, /Extraído automáticamente, compruébalo en las bases/);
});

test('desglose desplegable: componentes, fuente, sin trienios y enlace al método', () => {
  const html = cardHTML(conSu(BASES), ctx());
  assert.match(html, /<details class="c-sal-det"><summary>Desglose del sueldo<\/summary>/);
  const t = texto(html);
  for (const s of ['Sueldo base', '8.233 €', 'Pagas extra', '1.372 €', 'Complemento de destino', '5.342 €',
    'Complemento específico', '871 €', 'sin trienios', 'tablas 2026', 'www.dipta.cat']) {
    assert.ok(t.includes(s), s);
  }
  assert.match(html, /<a href="https:\/\/www\.dipta\.cat\/bopt\/x\.pdf" target="_blank" rel="noopener noreferrer"/);
  assert.match(html, /href="\.\/sueldos\.html#metodo"/);
});

test('incompleto: «Desde X € + complemento específico no publicado», etiqueta de cifra parcial y referencia no oficial', () => {
  const t = texto(cardHTML(conSu(INCOMPLETO), ctx()));
  assert.match(t, /Tabla oficial · cifra parcial/);
  assert.match(t, /Desde 27\.287 € \+ complemento específico no publicado/);
  assert.ok(!/\+ CE\b/.test(t));
  assert.match(t, /Complemento específico \(CE\) No publicado/);
  assert.match(t, /no oficial/);
  assert.ok(!/Extraído automáticamente/.test(t));
});

test('m1: CE en puntos, no convertido, en la cifra y en el desglose', () => {
  const e = { ...INCOMPLETO, desglose: { ...INCOMPLETO.desglose, ce_puntos: 483 }, avisos: ['CE en puntos, no convertido'] };
  const t = texto(cardHTML(conSu(e), ctx()));
  assert.match(t, /Desde 27\.287 € \+ complemento específico en puntos, no convertido/);
  assert.match(t, /Complemento específico \(CE\) 483 puntos \(no convertido a euros\)/);
});

test('m7: estimación de una sola cifra con «≈»', () => {
  const t = texto(cardHTML(conSu({ tipo: 'estimacion', min: 35007.96, max: 35007.96, fuente_url: F }), ctx()));
  assert.match(t, /≈35\.008 €/);
});

test('cada tipo tiene etiqueta propia y una forma distinta (no solo color)', () => {
  const casos = {
    bases: { tipo: 'bases', min: 30000, max: 30000, fuente_url: F },
    rpt: { tipo: 'rpt', min: 30000, max: 30000, fuente_url: F },
    tabla: { tipo: 'tabla', min: 30000, max: 30000, fuente_url: F },
    estimacion: { tipo: 'estimacion', min: 21345.08, max: 22893.68, fuente_url: F },
    sin_dato: { tipo: 'sin_dato', min: null, max: null, fuente_url: F },
  };
  const etiquetas = { bases: 'Según bases', rpt: 'Registro de puestos', tabla: 'Tabla oficial', estimacion: 'Estimación (referencia Generalitat)', sin_dato: 'Sueldo no publicado' };
  const formas = new Set();
  for (const [tipo, e] of Object.entries(casos)) {
    const html = sueldoHTML(infoSueldo(e), { tablas: 'tablas 2026' });
    assert.ok(html.includes(`sal-${tipo}`), tipo);
    assert.ok(texto(html).includes(etiquetas[tipo]), tipo);
    formas.add(html.match(/<svg class="sal-ico[^>]*>.*?<\/svg>/)[0]);
  }
  formas.add(sueldoHTML(null).match(/<svg class="sal-ico[^>]*>.*?<\/svg>/)[0]);
  assert.equal(formas.size, 6);
  assert.match(texto(sueldoHTML(infoSueldo(casos.estimacion))), /21\.345 – 22\.894 €/);
});

test('sueldo no publicado: sin cifra, enlace a las bases; sin entrada: «Sin sueldo calculable»', () => {
  const sd = cardHTML(conSu({ tipo: 'sin_dato', min: null, max: null, fuente_url: F, avisos: ['Varios importes: consulta las bases'] }), ctx());
  assert.match(texto(sd), /Sueldo no publicado/);
  assert.match(texto(sd), /Consulta las bases/);
  assert.match(texto(sd), /Varios importes: consulta las bases/);
  assert.ok(!/\d\.\d{3} €/.test(texto(sd)));
  const nada = cardHTML(conSu(null), ctx());
  assert.match(texto(nada), /Sin sueldo calculable/);
  assert.ok(!nada.includes('c-sal-det'));
});

test('si sueldos.json no cargó, la tarjeta no muestra bloque de sueldo', () => {
  assert.ok(!cardHTML(conSu(BASES), ctx({ sueldos: false })).includes('c-sal'));
  assert.ok(!cardHTML(conSu(BASES), ctx({ sueldos: undefined })).includes('c-sal'));
});

test('popup: misma etiqueta, cifra y desglose', () => {
  const html = popupHTML(conSu(INCOMPLETO), ctx());
  assert.match(texto(html), /Tabla oficial/);
  assert.match(texto(html), /Desde 27\.287 €/);
  assert.match(html, /Desglose del sueldo/);
});

test('escape: avisos, jornada, fuente y etiqueta de tablas hostiles no inyectan nada', () => {
  const e = {
    tipo: 'bases', min: 30000, max: 31000, extraccion_dudosa: true, fuente_url: `javascript:alert(1)//${HOSTIL}`,
    desglose: { sueldo: 1, jornada: HOSTIL, ce: null }, avisos: [HOSTIL, `<script>alert(1)</script>`],
  };
  const r = { ...conSu(e), id: `cido-1${HOSTIL}` };
  for (const html of [cardHTML(r, ctx({ tablas: HOSTIL })), cardHTML(r, ctx(), { peek: true }), popupHTML(r, ctx({ tablas: HOSTIL }))]) {
    comprobarHTML(html);
    assert.ok(!html.includes('javascript:'));
    assert.ok(!html.includes('<script'));
  }
  const sd = { ...conSu({ tipo: 'sin_dato', fuente_url: `https://x.cat/${HOSTIL}`, avisos: [HOSTIL] }), t: HOSTIL };
  comprobarHTML(cardHTML(sd, ctx()));
  comprobarHTML(popupHTML(sd, ctx()));
  // Una fuente con comillas sigue siendo http(s) pero queda escapada dentro del atributo.
  assert.match(cardHTML(sd, ctx()), /href="https:\/\/x\.cat\/&quot;&gt;&lt;img/);
});

// ───────── Ronda K ─────────
const CE_12_14 = {
  tipo: 'bases', min: 28083.9, max: 29215.78, fuente_url: F,
  desglose: { sueldo: 10807.56, extras: 1556.84, cd: 8928.22, ce_min: 6791.28, ce_max: 7923.16 },
  avisos: ['Las bases no dicen si el complemento se cobra en 12 o 14 pagas'],
};
const DOS_JORNADAS = {
  tipo: 'bases', min: 25772.17, max: 38658.26, fuente_url: F,
  desglose: { jornadas: [{ bruto: 38658.26, jornada: '37,5 h/setmana' }, { bruto: 25772.17, jornada: '25 h/setmana' }] },
  avisos: ['dos jornadas: se muestran las dos cifras'],
};
const fuera = (html) => html.split('<details class="c-sal-det">')[0];

test('J-B1: aviso visible en la tarjeta y CE como rango 12–14 pagas en el desglose', () => {
  const html = cardHTML(conSu(CE_12_14), ctx());
  assert.match(texto(fuera(html)), /28\.084 – 29\.216 €/);
  assert.match(texto(fuera(html)), /Las bases no dicen si el complemento se cobra en 12 o 14 pagas/);
  const t = texto(html);
  assert.match(t, /Complemento específico \(CE\) 6\.791 – 7\.923 € \(12 o 14 pagas\)/);
  assert.ok(!/Complemento específico \(CE\) 7\.923 €/.test(t));
  assert.ok(!/Complemento específico \(CE\) No publicado/.test(t));
  comprobarHTML(popupHTML(conSu(CE_12_14), ctx()));
});

test('J-B2: los dos importes en la tarjeta, cada uno con su jornada, sin «Jornada parcial: 25 h»', () => {
  const html = cardHTML(conSu(DOS_JORNADAS), ctx());
  const t = texto(fuera(html));
  assert.match(t, /38\.658 € \(37,5 h\/setmana\) · 25\.772 € \(25 h\/setmana\)/);
  assert.ok(!/Jornada parcial/.test(t));
  assert.ok(!/25\.772 – 38\.658/.test(texto(html)));
  const hostil = { ...DOS_JORNADAS, desglose: { jornadas: [{ bruto: 38658.26, jornada: HOSTIL }, { bruto: 25772.17, jornada: '25 h' }] } };
  comprobarHTML(cardHTML(conSu(hostil), ctx()));
  comprobarHTML(popupHTML(conSu(hostil), ctx()));
  assert.match(texto(cardHTML(conSu(hostil), ctx())), /38\.658 €/);
});
