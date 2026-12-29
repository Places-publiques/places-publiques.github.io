// Lógica pura de sueldos (site/js/sueldos.js): normalización defensiva de sueldos.json, textos,
// filtro por sueldo mínimo y orden por sueldo.
import { test } from 'node:test';
import assert from 'node:assert/strict';

import {
  TIPOS_SUELDO, ETIQUETA_TIPO, SIN_SUELDO, infoSueldo, adjuntarSueldos, conCifra, cifraFiltro, cumpleMinimo,
  fmtEuros, textoCifra, etiquetaTablas, normalizarMinimo, ATAJOS_SUELDO, compararPorSueldo, etiquetaSueldo,
} from '../site/js/sueldos.js';

const HOSTIL = '"><img src=x onerror="alert(1)">';

test('etiquetas de fiabilidad: las cinco de la interfaz y la de «sin entrada»', () => {
  assert.deepEqual(TIPOS_SUELDO, ['bases', 'rpt', 'tabla', 'estimacion', 'sin_dato']);
  assert.equal(ETIQUETA_TIPO.bases, 'Según bases');
  assert.equal(ETIQUETA_TIPO.tabla, 'Tabla oficial');
  assert.equal(ETIQUETA_TIPO.rpt, 'Registro de puestos');
  assert.equal(ETIQUETA_TIPO.estimacion, 'Estimación (referencia Generalitat)');
  assert.equal(ETIQUETA_TIPO.sin_dato, 'Sueldo no publicado');
  assert.equal(SIN_SUELDO, 'Sin sueldo calculable');
});

test('infoSueldo: cifra cerrada de las bases con desglose, jornada y extracción dudosa', () => {
  const su = infoSueldo({
    tipo: 'bases', min: 15817.56, max: 15817.56, extraccion_dudosa: true, fuente_url: 'https://bop.cat/1.pdf',
    desglose: { sueldo: 8232.84, extras: 1372.14, cd: 5341.98, ce: 870.6, jornada: '20 h/setmana' },
    avisos: ['jornada parcial (20 h/setmana)'],
  });
  assert.equal(su.tipo, 'bases');
  assert.equal(su.min, 15817.56);
  assert.equal(su.max, 15817.56);
  assert.equal(su.dudosa, true);
  assert.equal(su.incompleto, false);
  assert.equal(su.jornada, '20 h/setmana');
  assert.equal(su.fuente, 'https://bop.cat/1.pdf');
  assert.deepEqual(su.desglose, { sueldo: 8232.84, extras: 1372.14, cd: 5341.98, ce: 870.6 });
  assert.deepEqual(su.avisos, ['jornada parcial (20 h/setmana)']);
});

test('infoSueldo: incompleto (solo CD) no tiene máximo y conserva el CE de referencia', () => {
  const su = infoSueldo({
    tipo: 'tabla', min: 27287.2, max: 31000, incompleto: true, fuente_url: 'https://x.cat/a.pdf',
    desglose: { sueldo: 16646.88, extras: 1712.1, cd: 8928.22, ce: null, ce_referencia_p90: 14492.38 },
  });
  assert.equal(su.incompleto, true);
  assert.equal(su.max, null);
  assert.equal(su.min, 27287.2);
  assert.equal(su.desglose.ce, null);
  assert.equal(su.desglose.ce_referencia_p90, 14492.38);
});

test('infoSueldo: sin_dato nunca lleva cifra; la extracción dudosa solo vale en bases', () => {
  const s = infoSueldo({ tipo: 'sin_dato', min: 30000, max: 30000, fuente_url: 'https://cido.diba.cat/oposicions/1' });
  assert.equal(s.min, null);
  assert.equal(s.max, null);
  assert.equal(conCifra(s), false);
  assert.equal(infoSueldo({ tipo: 'rpt', min: 1000, max: 1000, extraccion_dudosa: true, fuente_url: 'https://a.cat' }).dudosa, false);
});

test('infoSueldo: datos hostiles o incoherentes → null o campos saneados', () => {
  for (const e of [null, undefined, 42, 'bases', [], { tipo: HOSTIL, min: 1, max: 1 }, { tipo: '__proto__' },
    { tipo: 'bases', min: '30000', max: 30000 }, { tipo: 'bases', min: NaN }, { tipo: 'bases', min: -5, max: 10 },
    { tipo: 'bases', min: 40000, max: 30000 }, { tipo: 'estimacion', min: Infinity, max: Infinity }]) {
    assert.equal(infoSueldo(e), null, JSON.stringify(e));
  }
  const su = infoSueldo({
    tipo: 'bases', min: 20000, max: 20000, fuente_url: `javascript:alert(1)//${HOSTIL}`,
    desglose: { sueldo: HOSTIL, cd: 100, ce: '5', jornada: { x: 1 }, malo: 7, __proto__: { sueldo: 1 } },
    avisos: [HOSTIL, 5, null, { a: 1 }],
  });
  assert.equal(su.fuente, null);
  assert.deepEqual(su.desglose, { cd: 100 });
  assert.equal(su.jornada, null);
  assert.deepEqual(su.avisos, [HOSTIL]); // texto: se escapa al pintarlo
  const largo = infoSueldo({ tipo: 'bases', min: 1, max: 1, avisos: Array(50).fill('x'.repeat(900)), desglose: { jornada: 'y'.repeat(500) } });
  assert.ok(largo.avisos.length <= 10);
  assert.ok(largo.avisos.every((a) => a.length <= 300));
  assert.ok(largo.jornada.length <= 60);
});

test('adjuntarSueldos: une por id sin mutar los registros; ids ausentes o heredados → null', () => {
  const regs = [{ id: 'cido-1' }, { id: 'cido-2' }, { id: 'constructor' }, { id: 'cido-3' }];
  const datos = { meta: {}, p: { 'cido-1': { tipo: 'rpt', min: 30000, max: 30000, fuente_url: 'https://a.cat' }, 'cido-9': { tipo: 'bases', min: 1, max: 1 }, 'cido-3': { tipo: HOSTIL } } };
  const out = adjuntarSueldos(regs, datos);
  assert.equal(out[0].su.tipo, 'rpt');
  assert.equal(out[1].su, null);
  assert.equal(out[2].su, null);
  assert.equal(out[3].su, null);
  assert.equal(regs[0].su, undefined);
  assert.deepEqual(adjuntarSueldos(regs, null).map((r) => r.su), [null, null, null, null]);
  assert.deepEqual(adjuntarSueldos(regs, { p: 'x' }).map((r) => r.su), [null, null, null, null]);
});

test('cifraFiltro: con rango el máximo; incompleto el mínimo; sin cifra null', () => {
  assert.equal(cifraFiltro(infoSueldo({ tipo: 'estimacion', min: 21000, max: 23000, fuente_url: 'https://a.cat' })), 23000);
  assert.equal(cifraFiltro(infoSueldo({ tipo: 'tabla', min: 27000, max: null, incompleto: true, fuente_url: 'https://a.cat' })), 27000);
  assert.equal(cifraFiltro(infoSueldo({ tipo: 'sin_dato', min: null, max: null })), null);
  assert.equal(cifraFiltro(null), null);
});

test('cumpleMinimo: max ≥ mínimo; incompleto compara el mínimo; sin cifra no cumple', () => {
  const rango = infoSueldo({ tipo: 'estimacion', min: 21000, max: 30500, fuente_url: 'https://a.cat' });
  const inc = infoSueldo({ tipo: 'tabla', min: 27000, max: null, incompleto: true, fuente_url: 'https://a.cat' });
  assert.equal(cumpleMinimo(rango, 30000), true);
  assert.equal(cumpleMinimo(rango, 31000), false);
  assert.equal(cumpleMinimo(inc, 27000), true);
  assert.equal(cumpleMinimo(inc, 28000), false);
  assert.equal(cumpleMinimo(null, 1), false);
  assert.equal(cumpleMinimo(infoSueldo({ tipo: 'sin_dato' }), 1), false);
});

test('fmtEuros y textoCifra: formato español, «Desde X € + CE no publicado», sin cifra', () => {
  assert.equal(fmtEuros(31617.96), '31.618 €');
  assert.equal(fmtEuros(999.4), '999 €');
  assert.equal(fmtEuros(105278.82), '105.279 €');
  assert.equal(fmtEuros('x'), '');
  assert.equal(textoCifra(infoSueldo({ tipo: 'bases', min: 31617.96, max: 31617.96 })), '31.618 €');
  assert.equal(textoCifra(infoSueldo({ tipo: 'estimacion', min: 21345.08, max: 22893.68 })), '21.345 – 22.894 €');
  assert.equal(textoCifra(infoSueldo({ tipo: 'tabla', min: 27287.2, max: null, incompleto: true })), 'Desde 27.287 € + complemento específico no publicado');
  assert.equal(textoCifra(infoSueldo({ tipo: 'sin_dato' })), 'Sueldo no publicado');
  assert.equal(textoCifra(null), 'Sin sueldo calculable');
});

test('m2: la cifra incompleta no lleva la sigla «CE» y la etiqueta dice que es parcial', () => {
  const inc = infoSueldo({ tipo: 'tabla', min: 27287.2, max: null, incompleto: true });
  assert.ok(!/\bCE\b/.test(textoCifra(inc)));
  assert.equal(etiquetaSueldo(inc), 'Tabla oficial · cifra parcial');
  assert.equal(etiquetaSueldo(infoSueldo({ tipo: 'tabla', min: 25619.12, max: 25619.12 })), 'Tabla oficial');
  for (const t of ['bases', 'rpt', 'estimacion']) {
    assert.equal(etiquetaSueldo(infoSueldo({ tipo: t, min: 30000, max: 30000 })), ETIQUETA_TIPO[t]);
  }
  assert.equal(etiquetaSueldo(infoSueldo({ tipo: 'sin_dato' })), 'Sueldo no publicado');
  assert.equal(etiquetaSueldo(null), 'Sin sueldo calculable');
});

test('m1: CE en puntos, sin convertir a euros', () => {
  const su = infoSueldo({ tipo: 'tabla', min: 25712.62, max: null, incompleto: true,
    desglose: { sueldo: 14394.24, ce: null, ce_puntos: 483 } });
  assert.equal(su.desglose.ce_puntos, 483);
  assert.equal(textoCifra(su), 'Desde 25.713 € + complemento específico en puntos, no convertido');
  assert.equal(infoSueldo({ tipo: 'tabla', min: 1, max: null, incompleto: true, desglose: { ce_puntos: '483' } }).desglose.ce_puntos, undefined);
});

test('m7: «≈» delante de las estimaciones de una sola cifra', () => {
  assert.equal(textoCifra(infoSueldo({ tipo: 'estimacion', min: 35007.96, max: 35007.96 })), '≈35.008 €');
  assert.equal(textoCifra(infoSueldo({ tipo: 'estimacion', min: 35007.96, max: 35008.2 })), '≈35.008 €');
  assert.equal(textoCifra(infoSueldo({ tipo: 'estimacion', min: 21345.08, max: 22893.68 })), '21.345 – 22.894 €');
  assert.equal(textoCifra(infoSueldo({ tipo: 'bases', min: 35007.96, max: 35007.96 })), '35.008 €');
});

test('etiquetaTablas: «tablas AAAA» de meta o «tablas 2026»; nunca texto arbitrario', () => {
  assert.equal(etiquetaTablas({ etiqueta_tablas: 'tablas 2026' }), 'tablas 2026');
  assert.equal(etiquetaTablas({ anio_tablas: 2027 }), 'tablas 2027');
  assert.equal(etiquetaTablas({ etiqueta_tablas: HOSTIL }), 'tablas 2026');
  assert.equal(etiquetaTablas(null), 'tablas 2026');
});

test('normalizarMinimo: entero entre 0 y 200.000; lo inválido es 0', () => {
  assert.equal(normalizarMinimo('30000'), 30000);
  assert.equal(normalizarMinimo(29999.6), 30000);
  assert.equal(normalizarMinimo('30.000'), 30000);
  assert.equal(normalizarMinimo(''), 0);
  assert.equal(normalizarMinimo('abc'), 0);
  assert.equal(normalizarMinimo(-10), 0);
  assert.equal(normalizarMinimo(1e9), 200000);
  assert.deepEqual(ATAJOS_SUELDO, [25000, 30000, 35000, 40000, 50000]);
});

test('compararPorSueldo: jornada completa primero, luego jornada parcial, y sin cifra al final', () => {
  const r = (id, e) => ({ id, su: e ? infoSueldo({ fuente_url: 'https://a.cat', ...e }) : null });
  const regs = [
    r('nulo', null),
    r('sd', { tipo: 'sin_dato' }),
    r('bajo', { tipo: 'bases', min: 20000, max: 20000 }),
    r('parcial', { tipo: 'bases', min: 50000, max: 50000, desglose: { jornada: '50 %' } }),
    r('rango', { tipo: 'estimacion', min: 21000, max: 40000 }),
    r('inc', { tipo: 'tabla', min: 30000, max: null, incompleto: true }),
  ];
  const desc = regs.slice().sort((a, b) => compararPorSueldo(a, b, 'desc')).map((x) => x.id);
  assert.deepEqual(desc.slice(0, 4), ['rango', 'inc', 'bajo', 'parcial']);
  assert.deepEqual(new Set(desc.slice(4)), new Set(['nulo', 'sd']));
  const asc = regs.slice().sort((a, b) => compararPorSueldo(a, b, 'asc')).map((x) => x.id);
  assert.deepEqual(asc.slice(0, 4), ['bajo', 'rango', 'inc', 'parcial']);
  assert.equal(compararPorSueldo(regs[0], regs[1], 'desc'), 0);
});

// ───────── Ronda K ─────────
const CE_12_14 = {
  tipo: 'bases', min: 28083.9, max: 29215.78, fuente_url: 'https://www.dipta.cat/bopt/web/anunci/descarrega-pdf/367395',
  desglose: { sueldo: 10807.56, extras: 1556.84, cd: 8928.22, ce_min: 6791.28, ce_max: 7923.16 },
  avisos: ['Las bases no dicen si el complemento se cobra en 12 o 14 pagas'],
};
const DOS_JORNADAS = {
  tipo: 'bases', min: 25772.17, max: 38658.26, fuente_url: 'https://www.cpnl.cat/x.pdf',
  desglose: { jornadas: [{ bruto: 38658.26, jornada: '37,5 h/setmana' }, { bruto: 25772.17, jornada: '25 h/setmana' }] },
  avisos: ['dos jornadas: se muestran las dos cifras'],
};

test('J-B1: CE en 12 o 14 pagas: rango, sin CE cerrado y marcado', () => {
  const su = infoSueldo(CE_12_14);
  assert.equal(su.cePagas, true);
  assert.equal(su.desglose.ce, undefined);
  assert.equal(su.desglose.ce_min, 6791.28);
  assert.equal(su.desglose.ce_max, 7923.16);
  assert.equal(textoCifra(su), '28.084 – 29.216 €');
  assert.equal(infoSueldo({ ...CE_12_14, desglose: { ce: 1 } }).cePagas, false);
  // mínimo y máximo del CE incoherentes no se marcan
  assert.equal(infoSueldo({ ...CE_12_14, desglose: { ce_min: 9, ce_max: 5 } }).cePagas, false);
  // el filtro sigue usando el máximo del rango
  assert.equal(cifraFiltro(su), 29215.78);
});

test('J-B2: dos importes, cada uno con su jornada', () => {
  const su = infoSueldo(DOS_JORNADAS);
  assert.deepEqual(su.jornadas, [{ bruto: 38658.26, jornada: '37,5 h/setmana' }, { bruto: 25772.17, jornada: '25 h/setmana' }]);
  assert.equal(su.jornada, null);
  assert.equal(textoCifra(su), '38.658 € (37,5 h/setmana) · 25.772 € (25 h/setmana)');
  // pares que no son exactamente el máximo y el mínimo: no se emparejan (se ignora la lista)
  const malo = infoSueldo({ ...DOS_JORNADAS, desglose: { jornadas: [{ bruto: 38658.26, jornada: '25 h' }, { bruto: 1, jornada: 'x' }] } });
  assert.equal(malo.jornadas, null);
  assert.equal(infoSueldo({ ...DOS_JORNADAS, desglose: { jornadas: [{ bruto: 38658.26, jornada: 'a' }, { bruto: 25772.17, jornada: 7 }] } }).jornadas, null);
  const largo = infoSueldo({ ...DOS_JORNADAS, desglose: { jornadas: [{ bruto: 38658.26, jornada: 'y'.repeat(500) }, { bruto: 25772.17, jornada: '25 h' }] } });
  assert.ok(largo.jornadas[0].jornada.length <= 60);
});

test('J-B2: el orden y el filtro no colocan la cifra de 37,5 h como si fuera de 25 h (ni la de 25 h como completa)', () => {
  const r = (id, e) => ({ id, su: infoSueldo({ fuente_url: 'https://a.cat', ...e }) });
  const regs = [
    r('cpnl', DOS_JORNADAS),
    r('completa30', { tipo: 'bases', min: 30000, max: 30000 }),
    r('parcial50', { tipo: 'bases', min: 50000, max: 50000, desglose: { jornada: '20 h/setmana' } }),
  ];
  // la cifra comparada es la de 37,5 h (jornada completa), en ambos sentidos
  assert.equal(cifraFiltro(regs[0].su), 38658.26);
  assert.ok(cumpleMinimo(regs[0].su, 35000));
  const asc = regs.slice().sort((a, b) => compararPorSueldo(a, b, 'asc')).map((x) => x.id);
  assert.deepEqual(asc, ['completa30', 'cpnl', 'parcial50']);
  const desc = regs.slice().sort((a, b) => compararPorSueldo(a, b, 'desc')).map((x) => x.id);
  assert.deepEqual(desc, ['cpnl', 'completa30', 'parcial50']);
  // si el importe mayor es de jornada parcial, va con las de jornada parcial
  const parcial = r('p', { ...DOS_JORNADAS, desglose: { ...DOS_JORNADAS.desglose, jornada: '30 h/setmana' } });
  assert.equal(parcial.su.jornada, '30 h/setmana');
  assert.ok(compararPorSueldo(parcial, regs[1], 'desc') > 0);
});
