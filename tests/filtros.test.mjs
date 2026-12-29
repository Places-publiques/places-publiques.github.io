import { test, describe } from 'node:test';
import assert from 'node:assert/strict';

import { PLAZAS, HOY } from './datos-prueba.mjs';
import {
  ETIQUETAS, filtrosPorDefecto, prepararRegistros, filtrar, ordenar, chipsActivos,
  quitarChip, limpiarFiltros, contarOpciones, opcionesDisponibles, sugerencias, hayFiltros,
} from '../site/js/filtros.js';
import { ocultarCaducadas } from '../site/js/fechas.js';
import { claveDePunto, calcularDistancias } from '../site/js/geo.js';

const REGS = prepararRegistros(PLAZAS);
const VIGENTES = ocultarCaducadas(REGS, HOY);
const SABADELL = { name: 'Sabadell', lat: 41.54622, lon: 2.108276 };

const ids = (lista) => lista.map((r) => r.id.replace('cido-', '')).sort();
const f = (extra = {}) => ({ ...filtrosPorDefecto(), ...extra });
const ctx = (extra = {}) => ({ hoy: HOY, hogar: null, distancias: null, ...extra });
const conHogar = (hogar = SABADELL) => ctx({ hogar, distancias: calcularDistancias(VIGENTES, hogar) });

describe('preparación y caducadas', () => {
  test('oculta las de fin_plazo anterior a hoy y conserva las sin fecha', () => {
    assert.deepEqual(ids(VIGENTES), ['1', '2', '3', '4', '5', '6', '7']);
  });
  test('texto de búsqueda normalizado y clave de punto', () => {
    const r = REGS.find((x) => x.id === 'cido-1');
    assert.match(r.txt, /guardia urbana/);
    assert.match(r.txt, /sabadell/);
    assert.equal(r.pk, claveDePunto(41.54622, 2.108276));
    assert.equal(REGS.find((x) => x.id === 'cido-7').pk, null);
  });
});

describe('filtrado', () => {
  test('sin filtros: lista principal con punto y bloque aparte sin punto', () => {
    const res = filtrar(VIGENTES, f(), ctx());
    assert.deepEqual(ids(res.principal), ['1', '2', '3', '4', '5', '6']);
    assert.deepEqual(ids(res.sinPunto), ['7']);
    assert.equal(res.totalPrincipal, 6);
    assert.equal(res.totalSinPunto, 1);
  });

  test('grupo A (sin precisar) coincide al filtrar por A1 o por A2', () => {
    assert.deepEqual(ids(filtrar(VIGENTES, f({ grupo: ['A1'] }), ctx()).principal), ['2', '3']);
    assert.deepEqual(ids(filtrar(VIGENTES, f({ grupo: ['A2'] }), ctx()).principal), ['3', '5']);
    assert.deepEqual(ids(filtrar(VIGENTES, f({ grupo: ['A'] }), ctx()).principal), ['3']);
    assert.deepEqual(ids(filtrar(VIGENTES, f({ grupo: ['A1', 'C2'] }), ctx()).principal), ['1', '2', '3', '4']);
  });

  test('nulos como «Sin especificar» filtrables', () => {
    assert.deepEqual(ids(filtrar(VIGENTES, f({ grupo: ['sin'] }), ctx()).principal), ['6']);
    assert.deepEqual(ids(filtrar(VIGENTES, f({ vinculo: ['sin'] }), ctx()).principal), ['6']);
    assert.deepEqual(ids(filtrar(VIGENTES, f({ acceso: ['sin'] }), ctx()).principal), ['6']);
  });

  test('vínculo Laboral no incluye Laboral temporal; bolsa es indicador aparte', () => {
    assert.deepEqual(ids(filtrar(VIGENTES, f({ vinculo: ['laboral'] }), ctx()).principal), ['3']);
    assert.deepEqual(ids(filtrar(VIGENTES, f({ bolsa: true }), ctx()).principal), ['3']);
  });

  test('acceso incluye libre designación', () => {
    assert.deepEqual(ids(filtrar(VIGENTES, f({ acceso: ['libre_designacion'] }), ctx()).principal), ['4']);
  });

  test('estado y bloque sin punto', () => {
    const res = filtrar(VIGENTES, f({ estado: ['pendiente'] }), ctx());
    assert.deepEqual(ids(res.principal), ['5']);
    assert.deepEqual(ids(res.sinPunto), []);
  });

  test('texto sin acentos ni apóstrofos, también en el bloque sin punto', () => {
    assert.deepEqual(ids(filtrar(VIGENTES, f({ q: 'guardia' }), ctx()).principal), ['1']);
    assert.deepEqual(ids(filtrar(VIGENTES, f({ q: "l’Anoia" }), ctx()).principal), ['3']);
    assert.deepEqual(ids(filtrar(VIGENTES, f({ q: 'GIRONÈS' }), ctx()).principal), ['2', '6']);
    const res = filtrar(VIGENTES, f({ q: 'defensa' }), ctx());
    assert.deepEqual(ids(res.principal), []);
    assert.deepEqual(ids(res.sinPunto), ['7']);
  });

  test('provincia, lugar, distancia y punto no afectan al bloque sin punto', () => {
    let res = filtrar(VIGENTES, f({ prov: ['Girona'] }), ctx());
    assert.deepEqual(ids(res.principal), ['2', '6']);
    assert.deepEqual(ids(res.sinPunto), ['7']);
    res = filtrar(VIGENTES, f({ lugar: ['c:Gironès'] }), ctx());
    assert.deepEqual(ids(res.principal), ['2', '6']);
    res = filtrar(VIGENTES, f({ lugar: ['m:Sabadell', 'c:Anoia'] }), ctx());
    assert.deepEqual(ids(res.principal), ['1', '3']);
    assert.deepEqual(ids(res.sinPunto), ['7']);
  });

  test('distancia solo con hogar', () => {
    assert.deepEqual(ids(filtrar(VIGENTES, f({ km: 30 }), conHogar()).principal), ['1']);
    assert.deepEqual(ids(filtrar(VIGENTES, f({ km: 50 }), conHogar()).principal), ['1', '3']);
    assert.deepEqual(ids(filtrar(VIGENTES, f({ km: 50 }), conHogar()).sinPunto), ['7']);
    assert.equal(filtrar(VIGENTES, f({ km: 30 }), ctx()).principal.length, 6);
  });

  test('plazo: en N días y antes de una fecha; excluye las que no tienen fecha', () => {
    assert.deepEqual(ids(filtrar(VIGENTES, f({ plazo: 7 }), ctx()).principal), ['1', '4']);
    assert.deepEqual(ids(filtrar(VIGENTES, f({ antes: '2027-01-10' }), ctx()).principal), ['1', '3', '4']);
    assert.deepEqual(ids(filtrar(VIGENTES, f({ plazo: 30 }), ctx()).sinPunto), ['7']);
  });

  test('número mínimo de plazas (las bolsas sin número no pasan)', () => {
    assert.deepEqual(ids(filtrar(VIGENTES, f({ minPlazas: 5 }), ctx()).principal), ['1']);
    assert.deepEqual(ids(filtrar(VIGENTES, f({ minPlazas: 5 }), ctx()).sinPunto), ['7']);
  });

  test('tipo de ente', () => {
    assert.deepEqual(ids(filtrar(VIGENTES, f({ ente: ['generalitat'] }), ctx()).principal), ['5']);
  });

  test('punto: solo las convocatorias de ese punto', () => {
    const k = claveDePunto(41.983191, 2.824666);
    const res = filtrar(VIGENTES, f({ punto: k }), ctx());
    assert.deepEqual(ids(res.principal), ['2', '6']);
    assert.deepEqual(ids(res.sinPunto), ['7']);
  });

  test('O dentro del grupo, Y entre grupos', () => {
    const res = filtrar(VIGENTES, f({ grupo: ['C2', 'A1'], prov: ['Barcelona'] }), ctx());
    assert.deepEqual(ids(res.principal), ['1', '3']);
  });
});

describe('chips activos', () => {
  test('etiquetas claras, una por valor', () => {
    const chips = chipsActivos(f({ q: 'agent', grupo: ['A'], vinculo: ['laboral'], bolsa: true, estado: ['abierta'], prov: ['Girona'], minPlazas: 5 }), ctx());
    const et = chips.map((c) => c.etiqueta);
    assert.ok(et.includes('Texto: «agent»'));
    assert.ok(et.includes('Grupo A (sin precisar A1/A2)'));
    assert.ok(et.includes('Laboral'));
    assert.ok(et.includes('Bolsa de trabajo'));
    assert.ok(et.includes('Plazo abierto'));
    assert.ok(et.includes('Prov. Girona'));
    assert.ok(et.includes('5 o más plazas'));
  });

  test('distancia sin hogar avisa y con hogar no', () => {
    assert.equal(chipsActivos(f({ km: 25 }), ctx())[0].etiqueta, 'Hasta 25 km (elige tu hogar)');
    assert.equal(chipsActivos(f({ km: 25 }), conHogar())[0].etiqueta, 'Hasta 25 km');
  });

  test('chip de punto con nombre y número', () => {
    const k = claveDePunto(41.983191, 2.824666);
    const chips = chipsActivos(f({ punto: k }), ctx({ registros: VIGENTES }));
    assert.equal(chips[0].etiqueta, 'Punto: Girona (2)');
    assert.equal(chips[0].clave, 'punto');
  });

  test('chips de plazo y lugar', () => {
    const et = chipsActivos(f({ plazo: 7, antes: '2027-01-15', lugar: ['c:Osona', 'm:Sabadell'] }), ctx()).map((c) => c.etiqueta);
    assert.deepEqual(et, ['Cierra en 7 días', 'Cierra antes del 15 ene', 'Comarca: Osona', 'Municipio: Sabadell']);
  });

  test('quitar un chip y limpiar todo (incluido el punto)', () => {
    const base = f({ grupo: ['A1', 'A2'], punto: '41.983191,2.824666', orden: 'pub', q: 'x' });
    const sin = quitarChip(base, { clave: 'grupo', valor: 'A1' });
    assert.deepEqual(sin.grupo, ['A2']);
    assert.deepEqual(base.grupo, ['A1', 'A2'], 'no muta');
    assert.equal(quitarChip(base, { clave: 'punto' }).punto, null);
    const limpio = limpiarFiltros(base);
    assert.equal(limpio.punto, null);
    assert.deepEqual(limpio.grupo, []);
    assert.equal(limpio.q, '');
    assert.equal(limpio.orden, 'pub', 'el orden no es un filtro');
    assert.equal(hayFiltros(limpio), false);
    assert.equal(hayFiltros(base), true);
  });

  test('ninguna etiqueta dice «laboral fijo»', () => {
    const todas = JSON.stringify(ETIQUETAS).toLowerCase();
    assert.ok(!todas.includes('laboral fijo'));
    assert.equal(ETIQUETAS.vinculo.laboral, 'Laboral');
  });
});

describe('orden', () => {
  test('cierra antes: con fecha ascendente, abiertas sin fecha y pendientes al final', () => {
    const r = ordenar(filtrar(VIGENTES, f(), ctx()).principal, 'plazo', ctx());
    assert.deepEqual(r.map((x) => x.id), ['cido-4', 'cido-1', 'cido-3', 'cido-2', 'cido-6', 'cido-5']);
  });
  test('más cerca con hogar', () => {
    const c = conHogar();
    const r = ordenar(filtrar(VIGENTES, f(), c).principal, 'dist', c);
    assert.equal(r[0].id, 'cido-1');
    assert.equal(r[1].id, 'cido-3');
  });
  test('más cerca sin hogar cae a «cierra antes»', () => {
    const r = ordenar(filtrar(VIGENTES, f(), ctx()).principal, 'dist', ctx());
    assert.equal(r[0].id, 'cido-4');
  });
  test('más recientes por última publicación', () => {
    const r = ordenar(filtrar(VIGENTES, f(), ctx()).principal, 'pub', ctx());
    assert.deepEqual(r.map((x) => x.id), ['cido-6', 'cido-5', 'cido-3', 'cido-2', 'cido-1', 'cido-4']);
  });
  test('no muta la entrada', () => {
    const entrada = filtrar(VIGENTES, f(), ctx()).principal;
    const copia = entrada.map((x) => x.id);
    ordenar(entrada, 'pub', ctx());
    assert.deepEqual(entrada.map((x) => x.id), copia);
  });
});

describe('opciones y recuentos', () => {
  test('opciones derivadas de los datos, con «Sin especificar» si hay nulos', () => {
    const op = opcionesDisponibles(VIGENTES);
    assert.deepEqual(op.vinculo, ['funcionario_carrera', 'funcionario_interino', 'laboral', 'estatutario_temporal', 'sin']);
    assert.deepEqual(op.grupo, ['A1', 'A2', 'A', 'C1', 'C2', 'sin']);
    assert.deepEqual(op.acceso, ['oposicion', 'concurso_oposicion', 'concurso', 'libre_designacion', 'sin']);
    assert.deepEqual(op.estado, ['abierta', 'pendiente']);
    assert.ok(op.ente.includes('estado'));
    assert.deepEqual(op.prov, ['Barcelona', 'Girona', 'Lleida', 'Tarragona']);
  });

  test('recuento por opción con el resto de filtros (A cuenta en A1 y A2)', () => {
    const c = contarOpciones(VIGENTES, f({ estado: ['abierta'] }), ctx(), 'grupo');
    assert.equal(c.A1, 2);
    assert.equal(c.A2, 1);
    assert.equal(c.A, 1);
    assert.equal(c.C2, 2);
    assert.equal(c.C1, 1);
    assert.equal(c.sin, 1);
    assert.equal(c.B ?? 0, 0);
  });

  test('sugerencias del estado vacío', () => {
    const filtros = f({ grupo: ['A1'], prov: ['Lleida'] });
    assert.equal(filtrar(VIGENTES, filtros, ctx()).principal.length, 0);
    const s = sugerencias(VIGENTES, filtros, ctx());
    assert.ok(s.length >= 1 && s.length <= 3);
    assert.deepEqual(s.map((x) => [x.chip.etiqueta, x.n]), [['Prov. Lleida', 2], ['Grupo A1', 1]]);
    assert.deepEqual(s.map((x) => x.texto), ['Sin «Prov. Lleida» verías', 'Sin «Grupo A1» verías']);
  });

  test('sugerencia del texto buscado sin comillas anidadas', () => {
    const s = sugerencias(VIGENTES, f({ q: '  zzzqqq ' }), ctx());
    assert.equal(s.length, 1);
    assert.equal(s[0].texto, 'Sin el texto «zzzqqq» verías');
    assert.ok(!/«[^»]*«/.test(s[0].texto));
  });
});
