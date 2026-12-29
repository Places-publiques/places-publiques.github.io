import { test, describe } from 'node:test';
import assert from 'node:assert/strict';

import { PLAZAS, HOY, MUNICIPIOS_JSON } from './datos-prueba.mjs';
import {
  haversineKm, redondear3, formatoKm, claveDePunto, convocatoriasDePunto, agruparPorPunto,
  municipioMasCercano, calcularDistancias, etiquetaPunto, enCataluna, esTeclaActivar,
} from '../site/js/geo.js';
import {
  hoyISO, diasEntre, formatoFecha, infoPlazo, ocultarCaducadas, avisoDatosAntiguos, fechaComprobacion,
} from '../site/js/fechas.js';
import { normalizarNombre, normalizarTexto, prepararMunicipios, buscarMunicipios } from '../site/js/texto.js';
import { prepararRegistros } from '../site/js/filtros.js';

const REGS = prepararRegistros(PLAZAS);

describe('geo', () => {
  test('teclas que activan marcadores y grupos: Enter y Espacio', () => {
    for (const k of ['Enter', ' ', 'Spacebar']) assert.ok(esTeclaActivar({ key: k }), k);
    for (const k of ['a', 'Tab', 'Escape', 'ArrowDown']) assert.ok(!esTeclaActivar({ key: k }), k);
    assert.ok(esTeclaActivar({ keyCode: 13 }));
    assert.ok(esTeclaActivar({ keyCode: 32 }));
    assert.ok(!esTeclaActivar(null));
  });

  test('haversine con valores conocidos', () => {
    assert.ok(Math.abs(haversineKm(0, 0, 1, 0) - 111.195) < 0.01);
    assert.equal(haversineKm(41.38, 2.17, 41.38, 2.17), 0);
    assert.ok(Math.abs(haversineKm(48.8566, 2.3522, 51.5074, -0.1278) - 343.5) < 1);
    assert.ok(Math.abs(haversineKm(41.382721, 2.177033, 41.983191, 2.824666) - 85.5) < 1);
  });

  test('geolocalización redondeada a 3 decimales', () => {
    assert.equal(redondear3(41.123456), 41.123);
    assert.equal(redondear3(2.1239), 2.124);
    assert.equal(redondear3(-0.0004), -0);
  });

  test('formato de distancia', () => {
    assert.equal(formatoKm(0.4), '< 1 km');
    assert.equal(formatoKm(4.26), '4,3 km');
    assert.equal(formatoKm(41.4), '41 km');
    assert.equal(formatoKm(null), '');
  });

  test('convocatorias de un punto (función pura)', () => {
    const k = claveDePunto(41.983191, 2.824666);
    assert.equal(k, '41.983191,2.824666');
    assert.deepEqual(convocatoriasDePunto(REGS, k).map((r) => r.id), ['cido-2', 'cido-6']);
    assert.deepEqual(convocatoriasDePunto(REGS, claveDePunto(41.54622, 2.108276)).map((r) => r.id), ['cido-1']);
    assert.deepEqual(convocatoriasDePunto(REGS, '0,0'), []);
    assert.deepEqual(convocatoriasDePunto(REGS, null), []);
    // Varios puntos a la vez (clúster en el zoom máximo)
    const dos = convocatoriasDePunto(REGS, [k, claveDePunto(41.54622, 2.108276)]);
    assert.deepEqual(dos.map((r) => r.id), ['cido-1', 'cido-2', 'cido-6']);
  });

  test('agrupar por punto y etiqueta del punto', () => {
    const g = agruparPorPunto(REGS);
    assert.equal(g.get('41.983191,2.824666').length, 2);
    assert.equal(g.has(null), false);
    assert.equal(etiquetaPunto(g.get('41.983191,2.824666')), 'Girona');
    assert.equal(etiquetaPunto([{ e: 'Consorci X' }]), 'Consorci X');
    assert.equal(etiquetaPunto([]), '');
  });

  test('distancias al hogar', () => {
    const d = calcularDistancias(REGS, { lat: 41.54622, lon: 2.108276 });
    assert.equal(d.get('cido-1'), 0);
    assert.ok(d.get('cido-3') > 35 && d.get('cido-3') < 45);
    assert.equal(d.has('cido-7'), false);
  });

  test('municipio más cercano y rectángulo de Cataluña', () => {
    const munis = prepararMunicipios(MUNICIPIOS_JSON);
    const m = municipioMasCercano(munis, 41.55, 2.11);
    assert.equal(m.municipio.nombre, 'Sabadell');
    assert.ok(m.km < 1);
    assert.equal(enCataluna(41.5, 2.1), true);
    assert.equal(enCataluna(40.41, -3.70), false);
  });
});

describe('texto', () => {
  test('normalización de topónimos como en el script', () => {
    for (const v of ["l'Hospitalet de Llobregat", 'L’Hospitalet de Llobregat', "Hospitalet de Llobregat, l'", "Hospitalet de Llobregat (L')"]) {
      assert.equal(normalizarNombre(v), 'hospitalet de llobregat', v);
    }
    assert.equal(normalizarNombre('el Masnou'), 'masnou');
    assert.equal(normalizarNombre('St. Cugat del Vallès'), 'sant cugat del valles');
    assert.equal(normalizarNombre('Pal·lerols'), 'pallerols');
    assert.equal(normalizarTexto('Guàrdia  URBANA!'), 'guardia urbana');
  });

  test('autocompletar local: ignora acentos, apóstrofos y artículos, máx. 6', () => {
    const munis = prepararMunicipios(MUNICIPIOS_JSON);
    for (const q of ["l'Hospitalet", 'hospitalet', 'L’Hospitalet', 'HOSPI']) {
      assert.equal(buscarMunicipios(munis, q)[0].nombre, "l'Hospitalet de Llobregat", q);
    }
    assert.equal(buscarMunicipios(munis, 'masnou')[0].nombre, 'el Masnou');
    assert.equal(buscarMunicipios(munis, 'St. Cugat')[0].nombre, 'Sant Cugat del Vallès');
    assert.equal(buscarMunicipios(munis, 'Ametlla')[0].nombre, "l'Ametlla de Mar");
    assert.equal(buscarMunicipios(munis, 'a').length, 6);
    assert.deepEqual(buscarMunicipios(munis, ''), []);
    // Prefijo antes que coincidencia interior
    assert.equal(buscarMunicipios(munis, 'sant')[0].nombre, 'Sant Cugat del Vallès');
  });
});

describe('fechas y urgencia', () => {
  test('hoy en fecha local', () => {
    assert.equal(hoyISO(new Date(2026, 11, 29, 23, 30)), '2026-12-29');
    assert.equal(hoyISO(new Date(2027, 0, 3, 0, 5)), '2027-01-03');
  });

  test('días entre fechas y formato', () => {
    assert.equal(diasEntre('2026-12-29', '2027-01-04'), 6);
    assert.equal(diasEntre('2026-12-29', '2026-12-28'), -1);
    assert.equal(formatoFecha('2027-01-04'), '4 ene');
    assert.equal(formatoFecha('2027-01-04', true), '4 ene 2027');
  });

  test('plazo urgente (≤ 7 días), normal, pendiente y abierta sin fecha', () => {
    const p = (extra) => infoPlazo({ es: 'abierta', ...extra }, HOY);
    assert.deepEqual([p({ fin: '2026-12-29' }).tipo, p({ fin: '2026-12-29' }).texto], ['urgente', 'Cierra hoy']);
    assert.equal(p({ fin: '2026-12-30' }).texto, 'Cierra mañana');
    assert.equal(p({ fin: '2027-01-04' }).texto, 'Quedan 6 días');
    assert.equal(p({ fin: '2027-01-04' }).tipo, 'urgente');
    assert.equal(p({ fin: '2027-01-05' }).tipo, 'urgente');
    assert.equal(p({ fin: '2027-01-06' }).tipo, 'abierta');
    const n = p({ fin: '2027-01-19' });
    assert.equal(n.tipo, 'abierta');
    assert.equal(n.dias, 21);
    assert.equal(n.etiqueta, 'Abierta');
    const sinFecha = p({ op: '20 dies hàbils des de la publicació' });
    assert.equal(sinFecha.tipo, 'sin_fecha');
    assert.equal(sinFecha.texto, '20 dies hàbils des de la publicació');
    assert.notEqual(p({}).texto, 'Plazo aún sin abrir');
    const pend = infoPlazo({ es: 'pendiente' }, HOY);
    assert.equal(pend.tipo, 'pendiente');
    assert.equal(pend.texto, 'Plazo aún sin abrir');
    assert.equal(pend.etiqueta, 'Pendiente');
  });

  test('ocultar caducadas con fecha inyectable', () => {
    assert.equal(ocultarCaducadas(REGS, '2026-12-29').length, 7);
    assert.equal(ocultarCaducadas(REGS, '2026-12-28').length, 8);
    assert.equal(ocultarCaducadas(REGS, '2027-01-05').some((r) => r.id === 'cido-1'), false);
    assert.equal(ocultarCaducadas(REGS, '2027-06-01').some((r) => r.id === 'cido-6'), true, 'sin fecha no caduca');
  });

  test('la antigüedad se mide con «comprobado» (última ejecución correcta) o, si falta, «generado»', () => {
    assert.equal(fechaComprobacion({ generado: '2026-12-20T05:00:00+00:00', comprobado: '2026-12-28T05:00:00+00:00' }), '2026-12-28T05:00:00+00:00');
    assert.equal(fechaComprobacion({ generado: '2026-12-20T05:00:00+00:00' }), '2026-12-20T05:00:00+00:00');
    assert.equal(fechaComprobacion(null), null);
    const ahora = new Date('2026-12-29T09:00:00Z');
    const meta = { generado: '2026-12-20T05:00:00+00:00', comprobado: '2026-12-28T05:00:00+00:00' };
    assert.equal(avisoDatosAntiguos(fechaComprobacion(meta), ahora).antiguo, false);
  });

  test('aviso de datos antiguos a partir de más de 4 días', () => {
    const ahora = new Date('2026-12-29T09:00:00Z');
    assert.deepEqual(avisoDatosAntiguos('2026-12-29T05:17:00+00:00', ahora), { antiguo: false, dias: 0 });
    assert.equal(avisoDatosAntiguos('2026-12-25T10:00:00+00:00', ahora).antiguo, false);
    const viejo = avisoDatosAntiguos('2026-12-24T05:00:00+00:00', ahora);
    assert.equal(viejo.antiguo, true);
    assert.equal(viejo.dias, 5);
    assert.equal(avisoDatosAntiguos('no es fecha', ahora).antiguo, true);
    assert.equal(avisoDatosAntiguos(null, ahora).antiguo, true);
  });
});
