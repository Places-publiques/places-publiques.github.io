// Filtro «Sueldo bruto anual mínimo», casilla «Incluir estimaciones», convocatorias sin sueldo
// calculable (nunca ocultas en silencio), orden por sueldo y su reflejo en URL y localStorage.
import { test } from 'node:test';
import assert from 'node:assert/strict';

import {
  ETIQUETAS, filtrosPorDefecto, prepararRegistros, filtrar, ordenar, chipsActivos, quitarChip, limpiarFiltros,
  hayFiltros, sugerencias, resumenSueldo, contarOpciones,
} from '../site/js/filtros.js';
import { filtrosAURL, filtrosDesdeURL, serializarGuardado, cargarGuardado } from '../site/js/estado.js';
import { adjuntarSueldos } from '../site/js/sueldos.js';
import { PLAZAS, HOY } from './datos-prueba.mjs';

const F = 'https://bop.example.cat/x.pdf';
// cido-1 bases 31.618 · cido-2 estimación 21.000–36.000 · cido-3 sin_dato · cido-4 incompleto desde 27.000
// cido-5 rpt 45.000 jornada parcial · cido-6 sin entrada · cido-7 (sin punto) tabla 33.000
const SUELDOS = {
  meta: { etiqueta_tablas: 'tablas 2026' },
  p: {
    'cido-1': { tipo: 'bases', min: 31617.96, max: 31617.96, fuente_url: F },
    'cido-2': { tipo: 'estimacion', min: 21000, max: 36000, fuente_url: F },
    'cido-3': { tipo: 'sin_dato', min: null, max: null, fuente_url: F },
    'cido-4': { tipo: 'tabla', min: 27000, max: null, incompleto: true, fuente_url: F, desglose: { ce: null } },
    'cido-5': { tipo: 'rpt', min: 45000, max: 45000, fuente_url: F, desglose: { jornada: '50 %' } },
    'cido-7': { tipo: 'tabla', min: 33000, max: 33000, fuente_url: F },
  },
};
const REGS = adjuntarSueldos(prepararRegistros(PLAZAS.filter((p) => p.id !== 'cido-8')), SUELDOS);
const ctx = { hoy: HOY, hogar: null, distancias: new Map(), registros: REGS };
const ids = (lista) => lista.map((r) => r.id).sort();
const todos = (res) => ids([...res.principal, ...res.sinPunto]);

test('valores por defecto: sin mínimo, estimaciones incluidas, sin sueldo fuera solo si se filtra', () => {
  const f = filtrosPorDefecto();
  assert.equal(f.sueldoMin, 0);
  assert.equal(f.estimaciones, true);
  assert.equal(f.inclSin, false);
  assert.equal(hayFiltros(f), false);
  assert.equal(todos(filtrar(REGS, f, ctx)).length, 7);
});

test('mínimo 30.000: con rango compara el máximo; incompleto compara el mínimo; sin cifra fuera', () => {
  const f = { ...filtrosPorDefecto(), sueldoMin: 30000 };
  assert.deepEqual(todos(filtrar(REGS, f, ctx)), ['cido-1', 'cido-2', 'cido-5', 'cido-7']);
  const f27 = { ...f, sueldoMin: 27000 };
  assert.ok(todos(filtrar(REGS, f27, ctx)).includes('cido-4'));
  assert.ok(!todos(filtrar(REGS, { ...f, sueldoMin: 27001 }, ctx)).includes('cido-4'));
});

test('el filtro de sueldo también se aplica a las estatales y sin ubicación', () => {
  const res = filtrar(REGS, { ...filtrosPorDefecto(), sueldoMin: 34000 }, ctx);
  assert.deepEqual(ids(res.sinPunto), []);
  assert.deepEqual(ids(filtrar(REGS, { ...filtrosPorDefecto(), sueldoMin: 33000 }, ctx).sinPunto), ['cido-7']);
});

test('«Incluirlas»: las sin sueldo calculable (sin_dato y sin entrada) vuelven con el mínimo puesto', () => {
  const f = { ...filtrosPorDefecto(), sueldoMin: 30000, inclSin: true };
  assert.deepEqual(todos(filtrar(REGS, f, ctx)), ['cido-1', 'cido-2', 'cido-3', 'cido-5', 'cido-6', 'cido-7']);
});

test('resumenSueldo: cuántas quedan fuera por no tener cifra, incompletas y de jornada parcial', () => {
  const f = { ...filtrosPorDefecto(), sueldoMin: 25000 };
  assert.deepEqual(resumenSueldo(REGS, f, ctx), { activo: true, inclSin: false, sinCifra: 2, fuera: 2, incompletos: 1, parciales: 1 });
  assert.deepEqual(resumenSueldo(REGS, { ...f, inclSin: true }, ctx), { activo: true, inclSin: true, sinCifra: 2, fuera: 0, incompletos: 1, parciales: 1 });
  const sin = resumenSueldo(REGS, filtrosPorDefecto(), ctx);
  assert.equal(sin.activo, false);
  assert.equal(sin.fuera, 0);
  assert.equal(sin.sinCifra, 2);
  // Con otro filtro activo, solo cuentan las que lo cumplen.
  assert.equal(resumenSueldo(REGS, { ...f, grupo: ['C2'] }, ctx).fuera, 0);
});

test('«Incluir estimaciones» desactivada: fuera las estimaciones, con chip quitable', () => {
  const f = { ...filtrosPorDefecto(), estimaciones: false };
  assert.ok(!todos(filtrar(REGS, f, ctx)).includes('cido-2'));
  assert.equal(todos(filtrar(REGS, f, ctx)).length, 6);
  const chips = chipsActivos(f, ctx);
  assert.deepEqual(chips.map((c) => c.etiqueta), ['Sin estimaciones']);
  assert.equal(quitarChip(f, chips[0]).estimaciones, true);
  assert.equal(hayFiltros(f), true);
});

test('chip del mínimo: etiqueta en euros; al quitarlo se quita también «Incluirlas»', () => {
  const f = { ...filtrosPorDefecto(), sueldoMin: 30000, inclSin: true };
  const chips = chipsActivos(f, ctx);
  assert.deepEqual(chips.map((c) => c.etiqueta), ['Sueldo desde 30.000 €']);
  const n = quitarChip(f, chips[0]);
  assert.equal(n.sueldoMin, 0);
  assert.equal(n.inclSin, false);
  const l = limpiarFiltros({ ...f, estimaciones: false, orden: 'sueldo' });
  assert.deepEqual([l.sueldoMin, l.estimaciones, l.inclSin, l.orden], [0, true, false, 'sueldo']);
});

test('sugerencias del estado vacío ofrecen quitar el mínimo de sueldo', () => {
  const f = { ...filtrosPorDefecto(), sueldoMin: 200000 };
  const s = sugerencias(REGS, f, ctx);
  assert.equal(s[0].chip.clave, 'sueldoMin');
  assert.equal(s[0].texto, 'Sin «Sueldo desde 200.000 €» verías');
});

test('los recuentos del panel respetan el filtro de sueldo', () => {
  const c = contarOpciones(REGS, { ...filtrosPorDefecto(), sueldoMin: 30000 }, ctx, 'grupo');
  assert.equal(c.C2, 1); // cido-1 (cido-4 es incompleto desde 27.000)
});

test('orden por sueldo: mayor o menor primero; jornada parcial detrás; sin cifra al final', () => {
  assert.equal(ETIQUETAS.orden.sueldo, 'Sueldo: mayor primero');
  assert.equal(ETIQUETAS.orden.sueldo_asc, 'Sueldo: menor primero');
  const principal = filtrar(REGS, filtrosPorDefecto(), ctx).principal;
  assert.deepEqual(ordenar(principal, 'sueldo', ctx).map((r) => r.id), ['cido-2', 'cido-1', 'cido-4', 'cido-5', 'cido-3', 'cido-6']);
  assert.deepEqual(ordenar(principal, 'sueldo_asc', ctx).map((r) => r.id), ['cido-2', 'cido-4', 'cido-1', 'cido-5', 'cido-3', 'cido-6']);
});

test('URL: sueldo, estimaciones y «Incluirlas» van y vuelven; lo inválido se descarta', () => {
  const f = { ...filtrosPorDefecto(), sueldoMin: 35000, estimaciones: false, inclSin: true, orden: 'sueldo' };
  const qs = filtrosAURL(f);
  assert.equal(qs, 'sueldo=35000&estim=0&ss=1&orden=sueldo');
  const back = filtrosDesdeURL(`?${qs}`, null);
  assert.equal(back.descartados, 0);
  assert.deepEqual([back.filtros.sueldoMin, back.filtros.estimaciones, back.filtros.inclSin, back.filtros.orden], [35000, false, true, 'sueldo']);
  // «ss» sin mínimo no tiene efecto ni se escribe.
  assert.equal(filtrosAURL({ ...filtrosPorDefecto(), inclSin: true }), '');
  assert.equal(filtrosDesdeURL('?ss=1', null).filtros.inclSin, false);
  for (const malo of ['abc', '-5', '999999999', '30000.5', '"><img>']) {
    const r = filtrosDesdeURL(`?sueldo=${encodeURIComponent(malo)}`, null);
    assert.equal(r.filtros.sueldoMin, 0, malo);
    assert.equal(r.descartados, 1, malo);
  }
});

test('orden de la URL: solo claves propias (nada de «constructor» o «__proto__»)', () => {
  for (const malo of ['constructor', '__proto__', 'toString', 'hasOwnProperty']) {
    const r = filtrosDesdeURL(`?orden=${malo}`, null);
    assert.equal(r.filtros.orden, 'plazo', malo);
    assert.equal(r.descartados, 1, malo);
  }
});

test('localStorage conserva el filtro de sueldo', () => {
  const f = { ...filtrosPorDefecto(), sueldoMin: 40000, estimaciones: false };
  const g = cargarGuardado(serializarGuardado(f), null);
  assert.deepEqual([g.sueldoMin, g.estimaciones, g.inclSin], [40000, false, false]);
  const viejo = cargarGuardado(JSON.stringify({ v: 1, f: { q: 'x' } }), null);
  assert.deepEqual([viejo.sueldoMin, viejo.estimaciones, viejo.inclSin], [0, true, false]);
});
