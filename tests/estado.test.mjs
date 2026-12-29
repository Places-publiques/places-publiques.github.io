import { test, describe } from 'node:test';
import assert from 'node:assert/strict';

import { PLAZAS, HOY } from './datos-prueba.mjs';
import { prepararRegistros, filtrosPorDefecto, opcionesDisponibles } from '../site/js/filtros.js';
import { ocultarCaducadas } from '../site/js/fechas.js';
import {
  VERSION_FILTROS, filtrosAURL, filtrosDesdeURL, serializarGuardado, cargarGuardado,
  validarFiltros, serializarHogar, cargarHogar,
} from '../site/js/estado.js';

const OPC = opcionesDisponibles(ocultarCaducadas(prepararRegistros(PLAZAS), HOY));
const f = (extra = {}) => ({ ...filtrosPorDefecto(), ...extra });

describe('URL compartible', () => {
  test('sin filtros no hay parámetros', () => {
    assert.equal(filtrosAURL(f()), '');
  });

  test('claves cortas y legibles', () => {
    const qs = filtrosAURL(f({ q: 'agent', estado: ['abierta'], grupo: ['A1', 'A2'], ente: ['ayuntamiento'], prov: ['Girona'], km: 25, orden: 'dist', bolsa: true, minPlazas: 5, plazo: 7, antes: '2027-01-15', vinculo: ['laboral'], acceso: ['sin'], lugar: ['c:Osona'] }));
    const p = new URLSearchParams(qs);
    assert.equal(p.get('q'), 'agent');
    assert.equal(p.get('est'), 'abierta');
    assert.equal(p.get('g'), 'A1,A2');
    assert.equal(p.get('ente'), 'ayuntamiento');
    assert.equal(p.get('prov'), 'Girona');
    assert.equal(p.get('km'), '25');
    assert.equal(p.get('orden'), 'dist');
    assert.equal(p.get('bolsa'), '1');
    assert.equal(p.get('np'), '5');
    assert.equal(p.get('plazo'), '7');
    assert.equal(p.get('antes'), '2027-01-15');
    assert.equal(p.get('vin'), 'laboral');
    assert.equal(p.get('acc'), 'sin');
    assert.equal(p.get('lugar'), 'c:Osona');
  });

  test('el punto va en la URL de forma opcional; el hogar nunca', () => {
    const qs = filtrosAURL({ ...f({ punto: '41.983191,2.824666' }), hogar: { lat: 41.5, lon: 2.1, name: 'Casa' } });
    const p = new URLSearchParams(qs);
    assert.equal(p.get('punto'), '41.983191,2.824666');
    assert.ok(!qs.includes('hogar'));
    assert.ok(!qs.includes('41.5'));
    assert.ok(!qs.includes('Casa'));
  });

  test('ida y vuelta', () => {
    const orig = f({ q: "l'Hospitalet", grupo: ['A'], vinculo: ['laboral', 'sin'], km: 50, punto: '41.983191,2.824666', orden: 'pub' });
    const { filtros } = filtrosDesdeURL('?' + filtrosAURL(orig), OPC);
    assert.deepEqual(filtros, orig);
  });

  test('descarta valores que no existen en los datos y parámetros desconocidos', () => {
    const { filtros, descartados, hayParametros } = filtrosDesdeURL('?g=A1,ZZ&km=abc&orden=raro&hogar=41.5,2.1&est=abierta&punto=x', OPC);
    assert.deepEqual(filtros.grupo, ['A1']);
    assert.equal(filtros.km, 0);
    assert.equal(filtros.orden, 'plazo');
    assert.equal(filtros.punto, null);
    assert.deepEqual(filtros.estado, ['abierta']);
    assert.equal('hogar' in filtros, false);
    assert.ok(descartados >= 3);
    assert.equal(hayParametros, true);
  });

  test('URL vacía', () => {
    const r = filtrosDesdeURL('', OPC);
    assert.equal(r.hayParametros, false);
    assert.deepEqual(r.filtros, f());
  });
});

describe('localStorage versionado', () => {
  test('guarda con versión y recupera', () => {
    const orig = f({ grupo: ['C2'], estado: ['abierta'], q: 'auxiliar', orden: 'pub' });
    const txt = serializarGuardado(orig);
    assert.equal(JSON.parse(txt).v, VERSION_FILTROS);
    assert.deepEqual(cargarGuardado(txt, OPC), orig);
  });

  test('el punto no se guarda', () => {
    const txt = serializarGuardado(f({ punto: '41.983191,2.824666' }));
    assert.equal(cargarGuardado(txt, OPC).punto, null);
  });

  test('otra versión, JSON roto o vacío → nada', () => {
    assert.equal(cargarGuardado(JSON.stringify({ v: VERSION_FILTROS + 1, f: { grupo: ['C2'] } }), OPC), null);
    assert.equal(cargarGuardado('{roto', OPC), null);
    assert.equal(cargarGuardado(null, OPC), null);
  });

  test('valores que ya no existen se descartan en silencio', () => {
    const txt = JSON.stringify({ v: VERSION_FILTROS, f: { grupo: ['C2', 'B'], ente: ['inventado'], vinculo: ['laboral'] } });
    const r = cargarGuardado(txt, OPC);
    assert.deepEqual(r.grupo, ['C2']);
    assert.deepEqual(r.ente, []);
    assert.deepEqual(r.vinculo, ['laboral']);
  });

  test('validarFiltros normaliza tipos', () => {
    const r = validarFiltros({ km: '25', minPlazas: '5', bolsa: 'si', plazo: 99, antes: '15/01/2027', estado: 'abierta' }, OPC);
    assert.equal(r.filtros.km, 25);
    assert.equal(r.filtros.minPlazas, 5);
    assert.equal(r.filtros.bolsa, true);
    assert.equal(r.filtros.plazo, null);
    assert.equal(r.filtros.antes, null);
    assert.deepEqual(r.filtros.estado, []);
  });

  test('hogar: solo nombre, lat, lon y origen; geolocalización redondeada', () => {
    const txt = serializarHogar({ name: 'Mi ubicación (aprox.)', lat: 41.123456, lon: 2.987654, src: 'geo', extra: 'x' });
    const h = JSON.parse(txt);
    assert.deepEqual(h, { name: 'Mi ubicación (aprox.)', lat: 41.123, lon: 2.988, src: 'geo' });
    assert.deepEqual(cargarHogar(txt), h);
    assert.equal(cargarHogar('{"name":"x","lat":"a","lon":2}'), null);
    assert.equal(cargarHogar(null), null);
  });
});
