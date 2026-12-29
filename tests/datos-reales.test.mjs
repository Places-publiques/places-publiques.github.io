// Contrato entre site/data/*.json (generados por el script) y la web, y coste del cálculo en memoria.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  ETIQUETAS, prepararRegistros, filtrar, ordenar, contarOpciones, opcionesDisponibles, filtrosPorDefecto,
} from '../site/js/filtros.js';
import { ocultarCaducadas, hoyISO } from '../site/js/fechas.js';
import { prepararMunicipios, buscarMunicipios } from '../site/js/texto.js';
import { agruparPorPunto, calcularDistancias } from '../site/js/geo.js';

const RAIZ = join(dirname(fileURLToPath(import.meta.url)), '..');
const json = (p) => JSON.parse(readFileSync(join(RAIZ, p), 'utf8'));
const PLAZAS = json('site/data/plazas.json');
const META = json('site/data/meta.json');
const MUNIS = json('site/data/municipios.json');

test('plazas.json: esquema y códigos conocidos por la interfaz', () => {
  assert.equal(PLAZAS.esquema, 1);
  assert.ok(PLAZAS.plazas.length > 0);
  const ids = new Set();
  for (const r of PLAZAS.plazas) {
    assert.match(r.id, /^cido-\d+$/);
    assert.ok(!ids.has(r.id), `id repetido ${r.id}`);
    ids.add(r.id);
    assert.ok(r.t && r.e && r.u, r.id);
    assert.ok(['abierta', 'pendiente'].includes(r.es), r.id);
    assert.ok(r.te in ETIQUETAS.ente, `${r.id} te=${r.te}`);
    if (r.g != null) assert.ok(r.g in ETIQUETAS.grupo, `${r.id} g=${r.g}`);
    if (r.v != null) assert.ok(r.v in ETIQUETAS.vinculo, `${r.id} v=${r.v}`);
    if (r.ac != null) assert.ok(r.ac in ETIQUETAS.acceso, `${r.id} ac=${r.ac}`);
    if (r.la != null) {
      assert.ok(r.la > 40.4 && r.la < 43 && r.lo > 0 && r.lo < 3.5, `${r.id} fuera de Cataluña`);
      assert.ok(r.m && r.pr, `${r.id} con punto pero sin municipio`);
    }
    if (r.fin) assert.match(r.fin, /^\d{4}-\d{2}-\d{2}$/);
    assert.ok(!('sueldo' in r));
  }
});

test('meta.json coherente con plazas.json', () => {
  assert.equal(META.n_registros, PLAZAS.plazas.length);
  assert.equal(META.n_ubicados, PLAZAS.plazas.filter((r) => r.la != null).length);
  assert.equal(META.actualizacion, 'diaria');
  assert.ok(!Number.isNaN(Date.parse(META.generado)));
  assert.ok(META.fuentes.every((f) => f.url.startsWith('https://') && f.licencia));
});

test('municipios.json: 947 municipios con coordenadas', () => {
  const m = prepararMunicipios(MUNIS);
  assert.equal(m.length, 947);
  assert.ok(m.every((x) => Number.isFinite(x.lat) && Number.isFinite(x.lon) && x.clave));
  assert.equal(buscarMunicipios(m, 'L’Hospitalet')[0].nombre, "l'Hospitalet de Llobregat");
});

test('cálculo en memoria con los datos reales por debajo de 300 ms', () => {
  const t0 = performance.now();
  const regs = ocultarCaducadas(prepararRegistros(PLAZAS.plazas), hoyISO());
  const opciones = opcionesDisponibles(regs);
  const hogar = { lat: 41.578, lon: 1.6176 };
  const ctx = { hoy: hoyISO(), hogar, distancias: calcularDistancias(regs, hogar), registros: regs };
  const f = { ...filtrosPorDefecto(), q: 'tecnic', km: 50 };
  const res = filtrar(regs, f, ctx);
  ordenar(res.principal, 'dist', ctx);
  for (const g of ['estado', 'grupo', 'ente', 'vinculo', 'acceso', 'prov']) contarOpciones(regs, f, ctx, g);
  const puntos = agruparPorPunto(regs);
  const ms = performance.now() - t0;
  assert.ok(ms < 300, `${ms.toFixed(0)} ms`);
  assert.ok(opciones.vinculo.length >= 3);
  assert.ok(puntos.size > 50, 'hay puntos distintos');
});
