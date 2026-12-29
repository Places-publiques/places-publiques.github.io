// Plazas públicas · Cataluña — interfaz (DOM + Leaflet). La lógica pura vive en ./js/*.js.
import {
  ETIQUETAS, filtrosPorDefecto, prepararRegistros, filtrar, ordenar, chipsActivos, quitarChip,
  limpiarFiltros, contarOpciones, opcionesDisponibles, sugerencias, hayFiltros,
} from './js/filtros.js';
import {
  hoyISO, formatoFecha, infoPlazo, ocultarCaducadas, avisoDatosAntiguos,
} from './js/fechas.js';
import {
  formatoKm, calcularDistancias, municipioMasCercano, enCataluna, redondear3, etiquetaPunto,
  convocatoriasDePunto, agruparPorPunto, LIMITES_CATALUNA,
} from './js/geo.js';
import { prepararMunicipios, buscarMunicipios, normalizarNombre } from './js/texto.js';
import {
  CLAVE_FILTROS, CLAVE_HOGAR, CLAVE_LEYENDA, filtrosAURL, filtrosDesdeURL, serializarGuardado,
  cargarGuardado, serializarHogar, cargarHogar,
} from './js/estado.js';

const BLOQUE = 50;
const BLOQUE_SP = 20;
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esMovil = () => matchMedia('(max-width: 1023px)').matches;
const sinMovimiento = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const urlSegura = (u) => (typeof u === 'string' && /^(https?:|mailto:)/i.test(u.trim()) ? u.trim() : null);
const fmtN = (n) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const plural = (n, uno, varios) => `${fmtN(n)} ${n === 1 ? uno : varios}`;

const almacen = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* modo privado */ } },
  del(k) { try { localStorage.removeItem(k); } catch { /* modo privado */ } },
};

const I = {
  x: '<svg class="i i-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>',
  ext: '<svg class="i i-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>',
  pin: '<svg class="i i-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.5C5 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>',
  casa: '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 11 12 4l8 7M6 10v10h12V10"/></svg>',
  lista: '<svg class="i i-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/></svg>',
  encuadre: '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>',
};

// ───────────────────────── Estado ─────────────────────────
const S = {
  plazas: [], vigentes: [], municipios: [], lugares: [], meta: null, opciones: null,
  f: filtrosPorDefecto(), hogar: null, distancias: new Map(), hoy: hoyISO(),
  sel: null, vista: 'lista', limite: BLOQUE, limiteSp: BLOQUE_SP,
  recuperados: false, picking: false, ultimo: null, kmClave: null, opener: null,
};
const ctx = () => ({ hoy: S.hoy, hogar: S.hogar, distancias: S.distancias, registros: S.vigentes });
const ordenEfectivo = () => (S.f.orden === 'dist' && !S.hogar ? 'plazo' : S.f.orden);

// ───────────────────────── Carga ─────────────────────────
async function leerJSON(url) {
  const r = await fetch(url, { credentials: 'same-origin' });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}

async function cargar() {
  const lista = $('#lista');
  lista.setAttribute('aria-busy', 'true');
  let plazas;
  try {
    plazas = await leerJSON('./data/plazas.json');
  } catch (err) {
    lista.setAttribute('aria-busy', 'false');
    lista.innerHTML = `<li><div class="empty" role="alert"><h3>No hemos podido cargar las convocatorias</h3>
      <p>Comprueba la conexión e inténtalo de nuevo. También puedes consultarlas directamente en el
      <a href="https://cido.diba.cat/" target="_blank" rel="noopener">CIDO</a>.</p>
      <button type="button" class="btn btn-primary" data-act="retry">Reintentar</button></div></li>`;
    $('#count').textContent = '';
    return;
  }
  const [meta, munis] = await Promise.all([
    leerJSON('./data/meta.json').catch(() => null),
    leerJSON('./data/municipios.json').catch(() => null),
  ]);
  S.meta = meta;
  S.plazas = prepararRegistros(plazas.plazas ?? []);
  S.municipios = munis ? prepararMunicipios(munis) : [];
  prepararVigentes();
  S.hogar = cargarHogar(almacen.get(CLAVE_HOGAR));
  S.distancias = calcularDistancias(S.vigentes, S.hogar);
  recuperarFiltros();
  construirPanel();
  pintarActualizado();
  lista.setAttribute('aria-busy', 'false');
  render();
  requestAnimationFrame(() => setTimeout(iniciarMapa, 0));
}

function prepararVigentes() {
  S.vigentes = ocultarCaducadas(S.plazas, S.hoy);
  S.opciones = opcionesDisponibles(S.vigentes);
  const comarcas = new Map();
  const munis = new Map();
  for (const r of S.vigentes) {
    if (r.co && !comarcas.has(r.co)) comarcas.set(r.co, { v: 'c:' + r.co, nombre: r.co, tipo: 'comarca', clave: normalizarNombre(r.co) });
    if (r.m && !munis.has(r.m)) munis.set(r.m, { v: 'm:' + r.m, nombre: r.m, tipo: 'municipio', comarca: r.co, clave: normalizarNombre(r.m) });
  }
  S.lugares = [...comarcas.values(), ...munis.values()];
  S.nombrePunto = new Map([...agruparPorPunto(S.vigentes)].map(([k, regs]) => [k, etiquetaPunto(regs)]));
  if (mapa.listo) crearMarcadores();
}

function recuperarFiltros() {
  const url = filtrosDesdeURL(location.search, S.opciones);
  if (url.hayParametros) {
    S.f = url.filtros;
    S.recuperados = hayFiltros(S.f) ? 'url' : false;
    return;
  }
  const guardados = cargarGuardado(almacen.get(CLAVE_FILTROS), S.opciones);
  if (guardados) {
    S.f = guardados;
    S.recuperados = hayFiltros(S.f) ? 'local' : false;
  }
}

function persistir() {
  const qs = filtrosAURL(S.f);
  const nueva = location.pathname + (qs ? `?${qs}` : '');
  if (nueva !== location.pathname + location.search) history.replaceState(null, '', nueva);
  almacen.set(CLAVE_FILTROS, serializarGuardado(S.f));
}

// ───────────────────────── Render ─────────────────────────
function render() {
  const c = ctx();
  const res = filtrar(S.vigentes, S.f, c);
  const orden = ordenEfectivo();
  const lista = ordenar(res.principal, orden, c);
  const listaSp = ordenar(res.sinPunto, orden === 'dist' ? 'plazo' : orden, c);
  // El mapa aplica todos los filtros menos el punto, para poder elegir otro punto.
  const enMapa = S.f.punto ? filtrar(S.vigentes, S.f, c, new Set(['punto'])).principal : res.principal;
  S.ultimo = { res, lista, listaSp, enMapa };
  pintarHogar();
  pintarAvisos();
  const chips = chipsActivos(S.f, c);
  pintarChips(chips);
  pintarContador(res, chips.length);
  pintarLista();
  pintarSinPunto();
  pintarPanel();
  sincronizarMapa();
  persistir();
}

function setFiltros(f, { desdePanel = false } = {}) {
  S.f = f;
  S.recuperados = false;
  S.limite = BLOQUE;
  S.limiteSp = BLOQUE_SP;
  if (!desdePanel || !esMovil()) $('#resultados').scrollTop = 0;
  render();
}

function pintarActualizado() {
  const el = $('#actualizado');
  const g = S.meta?.generado;
  const d = g ? new Date(g) : null;
  const valida = d && !Number.isNaN(d.getTime());
  const aviso = avisoDatosAntiguos(g, new Date());
  el.classList.toggle('stale', aviso.antiguo);
  if (!valida) {
    el.innerHTML = 'Fecha de actualización desconocida';
  } else {
    const iso = hoyISO(d);
    if (aviso.antiguo) {
      el.innerHTML = `<time datetime="${esc(g)}" title="${esc(formatoFecha(iso, true))}"><span class="hide-m">Actualizado </span>hace ${aviso.dias} días</time>`;
    } else {
      el.innerHTML = `<span class="hide-m">Actualizado el </span><span class="only-m-inline">Act. </span><time datetime="${esc(g)}" title="${esc(formatoFecha(iso, true))}">${esc(formatoFecha(iso))}<span class="hide-m"> ${d.getFullYear()}</span></time>`;
    }
    $('#abFecha').textContent = formatoFecha(iso, true);
    $('#pieFecha').textContent = `, actualizado el ${formatoFecha(iso, true)}`;
  }
}

function pintarAvisos() {
  const partes = [];
  const aviso = avisoDatosAntiguos(S.meta?.generado, new Date());
  if (aviso.antiguo) {
    partes.push(`<div class="banner banner-warn" role="status"><span><b>Datos posiblemente desactualizados${aviso.dias != null ? ` (de hace ${aviso.dias} días)` : ''}.</b> La actualización es diaria y puede estar fallando: comprueba el plazo en la ficha oficial.</span></div>`);
  }
  if (S.recuperados && hayFiltros(S.f)) {
    const txt = S.recuperados === 'url' ? 'Se han aplicado los filtros del enlace.' : 'Hemos recuperado los filtros de tu última visita.';
    partes.push(`<div class="banner" role="status"><span>${txt}</span><button type="button" class="btn-link" data-act="clear">Quitar</button></div>`);
  }
  const html = partes.join('');
  if (S.avisosHTML !== html) { S.avisosHTML = html; $('#avisos').innerHTML = html; }
}

function pintarHogar() {
  // La barra y el bloque de distancia se reconstruyen solo si cambia el hogar (para no perder el foco).
  const clave = S.hogar ? `h:${S.hogar.name}:${S.hogar.lat}:${S.hogar.lon}` : 'sin';
  if (S.kmClave !== clave) {
    S.kmClave = clave;
    const box = $('#homeBox');
    if (!S.hogar) {
      box.innerHTML = `<button type="button" class="btn home-cta" data-act="open-home">${I.casa}<span>Elegir mi hogar <span class="muted">· para ver distancias</span></span></button>`;
    } else {
      box.innerHTML = `<div class="home-set">${I.casa}<div class="grow"><span class="lbl">Tu hogar<span class="hide-m"> · solo en este navegador</span></span><strong>${esc(S.hogar.name)}</strong><span class="lbl lbl-sede">Distancias en línea recta hasta la sede del ente, no hasta el puesto</span></div>
        <button type="button" class="btn btn-sm btn-ghost" data-act="open-home">Cambiar</button>
        <button type="button" class="icon-btn" data-act="clear-home" aria-label="Quitar hogar" title="Quitar hogar">${I.x}</button></div>`;
    }
    const kb = $('#kmBox');
    if (!S.hogar) {
      kb.innerHTML = `<div class="f-locked">Elige tu hogar para filtrar por distancia y ordenar por cercanía.<br><button type="button" class="btn btn-sm" data-act="open-home">${I.casa}Elegir mi hogar</button></div>`;
    } else {
      kb.innerHTML = `<div class="range-row"><label class="sr" for="km">Distancia máxima</label>
        <input id="km" type="range" min="5" max="155" step="5" value="155">
        <output for="km" id="kmOut"></output></div>
        <div class="range-ends" aria-hidden="true"><span>5 km</span><span>Sin límite</span></div>
        <div class="km-chips">${[10, 25, 50, 100].map((k) => `<button type="button" class="chip" data-act="setkm" data-v="${k}" aria-pressed="false">${k} km</button>`).join('')}</div>
        <p class="f-hint">Desde ${esc(S.hogar.name)}, en línea recta hasta la sede del ente.</p>`;
    }
  }
  if (S.hogar) actualizarKm();
  const sort = $('#sort');
  sort.querySelector('[value=dist]').disabled = !S.hogar;
  sort.value = ordenEfectivo();
  const dn = $('#distnote');
  dn.hidden = !S.hogar;
  dn.textContent = S.hogar ? `Distancias en línea recta desde ${S.hogar.name} hasta la sede del ente convocante (no hasta el puesto).` : '';
}

function actualizarKm() {
  const r = $('#km');
  if (!r) return;
  const km = S.f.km;
  if (document.activeElement !== r) r.value = String(km || 155);
  r.setAttribute('aria-valuetext', km ? `Hasta ${km} kilómetros` : 'Sin límite');
  $('#kmOut').textContent = km ? `≤ ${km} km` : 'Sin límite';
  $$('.km-chips .chip').forEach((b) => b.setAttribute('aria-pressed', String(Number(b.dataset.v) === km)));
}

function pintarChips(chips) {
  const box = $('#active');
  box.hidden = !chips.length;
  box.innerHTML = chips.length
    ? chips.map((c) => {
      const abreHogar = c.clave === 'km' && !S.hogar;
      const txt = abreHogar ? `<button type="button" class="achip-txt" data-act="open-home">${esc(c.etiqueta)}</button>` : `<span>${esc(c.etiqueta)}</span>`;
      return `<span class="achip">${txt}<button type="button" data-act="rm" data-k="${esc(c.clave)}" data-v="${esc(c.valor ?? '')}" aria-label="Quitar filtro ${esc(c.etiqueta)}">${I.x}</button></span>`;
    }).join('') + '<button type="button" class="btn-link limpiar" data-act="clear">Limpiar filtros</button>'
    : '';
  $$('[data-nf]').forEach((b) => { b.textContent = String(chips.length); b.hidden = !chips.length; });
}

function pintarContador(res, nFiltros) {
  const n = res.principal.length;
  const base = nFiltros
    ? `<strong>${fmtN(n)}</strong> de ${plural(res.totalPrincipal, 'convocatoria', 'convocatorias')}`
    : `<strong>${fmtN(res.totalPrincipal)}</strong> ${res.totalPrincipal === 1 ? 'convocatoria' : 'convocatorias'}`;
  const sp = res.totalSinPunto ? ` <a href="#sinpunto" class="sp-link" data-act="go-sp">+ ${fmtN(res.sinPunto.length)} estatales o sin ubicación</a>` : '';
  $('#count').innerHTML = base + sp;
  const total = n;
  $('#applyBtn').textContent = total ? `Ver ${plural(total, 'convocatoria', 'convocatorias')}` : 'Ninguna convocatoria';
}

// ───────────────────────── Tarjetas ─────────────────────────
function plazoHTML(r) {
  const p = infoPlazo(r, S.hoy);
  const t = (iso) => `<time datetime="${esc(iso)}" title="${esc(formatoFecha(iso, true))}${r.hf ? ' a las ' + esc(r.hf) : ''}">${esc(formatoFecha(iso))}</time>`;
  if (p.tipo === 'pendiente') {
    return `<span class="c-when"><span class="tag pend">Pendiente</span><span>${esc(p.texto)}</span></span>`;
  }
  if (p.tipo === 'urgente') {
    return `<span class="c-when urgent"><span class="tag">Últimos días</span><span class="nw">${esc(p.texto)}</span> <span class="nw">· ${t(p.fecha)}</span></span>`;
  }
  if (p.tipo === 'abierta') {
    return `<span class="c-when"><span class="tag">Abierta</span><span class="nw">Hasta el ${t(p.fecha)}</span> <span class="nw">· ${p.dias} días</span></span>`;
  }
  return `<span class="c-when"><span class="tag">Abierta</span><span class="c-op"${r.op ? ' lang="ca"' : ''}>${esc(p.texto)}</span></span>`;
}

function distHTML(r) {
  if (!S.hogar) return '';
  if (r.pk == null) return '<span class="c-dist"><small>Sin ubicación concreta</small></span>';
  const d = S.distancias.get(r.id);
  return `<span class="c-dist" title="Distancia en línea recta desde tu hogar hasta la sede del ente convocante">${esc(formatoKm(d))}<small>hasta la sede del ente</small></span>`;
}

function lugarHTML(r) {
  if (r.m) {
    const aprox = ['toponimo_titulo', 'nombre_ente', 'centroide_municipio'].includes(r.go) ? ' <span class="muted">(ubicación aproximada)</span>' : '';
    return `${esc(r.m)}${r.co ? ` <span class="muted">(${esc(r.co)})</span>` : ''}${aprox}`;
  }
  if (r.go === 'estatal_sin_ubicacion') return `Ámbito estatal${r.sm ? ` · sede en ${esc(r.sm)}` : ''}`;
  return 'Sin ubicación concreta';
}

function hechosHTML(r) {
  const g = r.g ? (r.g === 'A' ? 'A (A1/A2 sin precisar)' : r.g) : 'Grupo sin especificar';
  const v = r.v ? ETIQUETAS.vinculo[r.v] ?? r.v : 'Vínculo sin especificar';
  const a = r.ac ? ETIQUETAS.acceso[r.ac] ?? r.ac : 'Acceso sin especificar';
  const n = r.n ? plural(r.n, 'plaza', 'plazas') : 'Nº de plazas sin fijar';
  return `<ul class="c-facts" aria-label="Datos de la convocatoria">
    <li class="grp" title="Grupo profesional">${esc(g)}</li><li>${esc(v)}</li><li>${esc(a)}</li>${r.b ? '<li>Bolsa de trabajo</li>' : ''}<li>${esc(n)}</li></ul>`;
}

function masDatosHTML(r) {
  const filas = [];
  const fila = (k, v, ca = true) => { if (v) filas.push(`<dt>${k}</dt><dd${ca ? ' lang="ca"' : ''}>${v}</dd>`); };
  const enlace = (u, txt) => { const s = urlSegura(u); return s ? `<a href="${esc(s)}" target="_blank" rel="noopener">${esc(txt)}</a>` : ''; };
  fila('Titulación', esc(r.ti));
  fila('Requisitos', esc(r.rq));
  if (r.es !== 'pendiente' || r.op) fila('Plazo', esc([r.ip ? `Desde el ${formatoFecha(r.ip, true)}` : '', r.fin ? `hasta el ${formatoFecha(r.fin, true)}${r.hf ? ' a las ' + r.hf : ''}` : '', r.fin ? '' : r.op].filter(Boolean).join(' ')), false);
  fila('Convocatoria', enlace(r.uc, r.bc ? `Anuncio en ${r.bc}` : 'Anuncio de la convocatoria'), false);
  fila('Trámite', enlace(r.ut, r.ut && r.ut.startsWith('mailto:') ? r.ut.slice(7) : 'Presentar la solicitud'), false);
  fila('Web del ente', enlace(r.w, 'Abrir la web'), false);
  fila('Expediente', esc(r.ex));
  fila('Publicada', esc(r.fp ? formatoFecha(r.fp, true) : ''), false);
  fila('Último anuncio', esc(r.fu ? formatoFecha(r.fu, true) : ''), false);
  if (!filas.length) return '';
  return `<details class="c-more"><summary>Más datos</summary><dl>${filas.join('')}</dl></details>`;
}

function fichaHTML(r, clase = 'btn btn-out') {
  const u = urlSegura(r.u) || urlSegura(r.uc);
  if (!u) return '';
  return `<a class="${clase}" href="${esc(u)}" target="_blank" rel="noopener" aria-label="Ficha oficial de ${esc(r.t)} (se abre en otra pestaña)">Ficha oficial ${I.ext}</a>`;
}

function cardHTML(r, { peek = false } = {}) {
  const idt = `t-${r.id}${peek ? '-pk' : ''}`;
  const acciones = [fichaHTML(r)];
  if (peek) acciones.push('<button type="button" class="btn btn-ghost push" data-act="unsel">Cerrar</button>');
  else if (r.pk) acciones.push(`<button type="button" class="btn btn-ghost" data-act="locate" data-id="${esc(r.id)}">${I.pin} Ver en el mapa</button>`);
  return `<article class="card${S.sel === r.id && !peek ? ' is-sel' : ''}" ${peek ? '' : `id="c-${esc(r.id)}" tabindex="-1"`} data-id="${esc(r.id)}" aria-labelledby="${idt}">
    <div class="c-top">${plazoHTML(r)}${distHTML(r)}</div>
    <h3 lang="ca" id="${idt}">${esc(r.t)}</h3>
    <p class="c-org"><span lang="ca">${esc(r.e)}</span> · ${lugarHTML(r)}</p>
    ${hechosHTML(r)}
    <div class="c-actions">${acciones.join('')}</div>
    ${peek ? '' : masDatosHTML(r)}
  </article>`;
}

function pintarLista() {
  const { lista, res } = S.ultimo;
  const ol = $('#lista');
  const mas = $('#mas');
  if (!lista.length) {
    ol.innerHTML = '';
    const sug = sugerencias(S.vigentes, S.f, ctx());
    mas.innerHTML = `<div class="empty" role="status"><h3>Ninguna convocatoria con estos filtros</h3>
      <p>Hay ${plural(res.totalPrincipal, 'convocatoria', 'convocatorias')} con ubicación, pero ninguna cumple todos los filtros a la vez.</p>
      ${sug.length ? `<ul>${sug.map((s) => `<li><span>Sin «${esc(s.chip.etiqueta)}» verías <b>${fmtN(s.n)}</b></span><button type="button" class="btn btn-sm" data-act="rm" data-k="${esc(s.chip.clave)}" data-v="${esc(s.chip.valor ?? '')}" aria-label="Quitar filtro ${esc(s.chip.etiqueta)}">Quitar</button></li>`).join('')}</ul>` : ''}
      <button type="button" class="btn btn-primary" data-act="clear">Quitar todos los filtros</button></div>`;
    return;
  }
  const visibles = lista.slice(0, S.limite);
  ol.innerHTML = visibles.map((r) => `<li>${cardHTML(r)}</li>`).join('');
  mas.innerHTML = lista.length > visibles.length
    ? `<div class="more"><span>Se muestran ${fmtN(visibles.length)} de ${fmtN(lista.length)}</span><button type="button" class="btn" data-act="more">Mostrar ${Math.min(BLOQUE, lista.length - visibles.length)} más</button></div>`
    : '';
}

function pintarSinPunto() {
  const { listaSp, res } = S.ultimo;
  const sec = $('#sinpunto');
  sec.hidden = res.totalSinPunto === 0;
  if (sec.hidden) return;
  $('#spCount').textContent = `· ${fmtN(listaSp.length)} de ${fmtN(res.totalSinPunto)}`;
  const visibles = listaSp.slice(0, S.limiteSp);
  $('#listaSp').innerHTML = visibles.length
    ? visibles.map((r) => `<li>${cardHTML(r)}</li>`).join('')
    : '<li class="sp-empty">Ninguna con estos filtros.</li>';
  $('#masSp').innerHTML = listaSp.length > visibles.length
    ? `<div class="more"><span>Se muestran ${fmtN(visibles.length)} de ${fmtN(listaSp.length)}</span><button type="button" class="btn" data-act="more-sp">Mostrar ${Math.min(BLOQUE_SP, listaSp.length - visibles.length)} más</button></div>`
    : '';
}

// ───────────────────────── Panel de filtros ─────────────────────────
const GRUPOS_PANEL = ['estado', 'grupo', 'ente', 'vinculo', 'acceso', 'prov'];

function construirPanel() {
  for (const g of GRUPOS_PANEL) {
    const box = $(`.chips[data-f="${g}"]`);
    box.innerHTML = S.opciones[g].map((v) => `<button type="button" class="chip" data-v="${esc(v)}" aria-pressed="false"><span>${esc(ETIQUETAS[g][v] ?? v)}</span> <span class="chip-n"></span></button>`).join('');
  }
  const bolsa = $('.chips[data-f="bolsa"] .chip');
  if (!bolsa.querySelector('.chip-n')) bolsa.insertAdjacentHTML('beforeend', ' <span class="chip-n"></span>');
}

function pintarPanel() {
  const c = ctx();
  for (const g of GRUPOS_PANEL) {
    const cuenta = contarOpciones(S.vigentes, S.f, c, g);
    $$(`.chips[data-f="${g}"] .chip`).forEach((b) => {
      const v = b.dataset.v;
      const on = S.f[g].includes(v);
      const n = cuenta[v] ?? 0;
      b.setAttribute('aria-pressed', String(on));
      b.classList.toggle('is-zero', n === 0 && !on);
      b.querySelector('.chip-n').textContent = `(${fmtN(n)})`;
    });
  }
  $$('.chips[data-f="plazo"] .chip').forEach((b) => b.setAttribute('aria-pressed', String(Number(b.dataset.v) === S.f.plazo)));
  const bolsa = $('.chips[data-f="bolsa"] .chip');
  bolsa.setAttribute('aria-pressed', String(S.f.bolsa));
  const conBolsa = filtrar(S.vigentes, { ...S.f, bolsa: true }, c);
  const nb = conBolsa.principal.length + conBolsa.sinPunto.length;
  bolsa.querySelector('.chip-n').textContent = `(${fmtN(nb)})`;
  bolsa.classList.toggle('is-zero', nb === 0 && !S.f.bolsa);
  const antes = $('#fAntes');
  if (document.activeElement !== antes) antes.value = S.f.antes ?? '';
  antes.min = S.hoy;
  $('#fNp').value = String(S.f.minPlazas);
  $('#fLugarSel').innerHTML = S.f.lugar.map((l) => {
    const et = l.startsWith('c:') ? `Comarca: ${l.slice(2)}` : `Municipio: ${l.slice(2)}`;
    return `<span class="achip"><span>${esc(et)}</span><button type="button" data-act="rm" data-k="lugar" data-v="${esc(l)}" aria-label="Quitar filtro ${esc(et)}">${I.x}</button></span>`;
  }).join('');
  const q = $('#q');
  if (document.activeElement !== q && q.value !== S.f.q) q.value = S.f.q;
}

function alternarChip(grupo, v) {
  const f = { ...S.f };
  if (grupo === 'plazo') f.plazo = f.plazo === Number(v) ? null : Number(v);
  else if (grupo === 'bolsa') f.bolsa = !f.bolsa;
  else f[grupo] = f[grupo].includes(v) ? f[grupo].filter((x) => x !== v) : [...f[grupo], v];
  setFiltros(f, { desdePanel: true });
}

// ───────────────────────── Combobox ─────────────────────────
function combobox(input, lista, { buscar, pintar, elegir }) {
  let items = [];
  let activo = -1;
  function abrir(nuevos) {
    items = nuevos;
    activo = items.length ? 0 : -1;
    dibujar();
  }
  function dibujar() {
    lista.innerHTML = items.map((it, i) => `<li role="option" id="${lista.id}-o${i}" data-i="${i}" aria-selected="${i === activo}">${pintar(it)}</li>`).join('');
    lista.hidden = !items.length;
    input.setAttribute('aria-expanded', String(items.length > 0));
    if (activo >= 0) {
      input.setAttribute('aria-activedescendant', `${lista.id}-o${activo}`);
      lista.children[activo]?.scrollIntoView({ block: 'nearest' });
    } else input.removeAttribute('aria-activedescendant');
  }
  input.addEventListener('input', () => abrir(buscar(input.value)));
  input.addEventListener('focus', () => { if (input.value) abrir(buscar(input.value)); });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown' && items.length) { activo = Math.min(activo + 1, items.length - 1); dibujar(); e.preventDefault(); }
    else if (e.key === 'ArrowUp' && items.length) { activo = Math.max(activo - 1, 0); dibujar(); e.preventDefault(); }
    else if (e.key === 'Enter' && activo >= 0) { e.preventDefault(); const it = items[activo]; abrir([]); elegir(it); }
    else if (e.key === 'Escape' && items.length) { e.preventDefault(); e.stopPropagation(); abrir([]); }
  });
  lista.addEventListener('mousedown', (e) => e.preventDefault());
  lista.addEventListener('click', (e) => {
    const li = e.target.closest('li[data-i]');
    if (!li) return;
    const it = items[Number(li.dataset.i)];
    abrir([]);
    elegir(it);
  });
  input.addEventListener('blur', () => setTimeout(() => abrir([]), 120));
  return { cerrar: () => abrir([]) };
}

// ───────────────────────── Hogar ─────────────────────────
const dlgHogar = () => $('#dlgHogar');

function abrirHogar() {
  const d = dlgHogar();
  $('#geoErr').hidden = true;
  $('#hq').value = '';
  if (!d.open) d.showModal();
  setTimeout(() => $('#hq').focus(), 0);
}

function aplicarHogar(h, { ordenar: reordenar = true, km = null, orden = null, mover = true } = {}) {
  const prevOrden = S.f.orden;
  S.hogar = cargarHogar(serializarHogar(h));
  almacen.set(CLAVE_HOGAR, serializarHogar(h));
  S.distancias = calcularDistancias(S.vigentes, S.hogar);
  const f = { ...S.f };
  if (km != null) f.km = km;
  if (orden) f.orden = orden; else if (reordenar) f.orden = 'dist';
  S.f = f;
  if (dlgHogar().open) dlgHogar().close();
  render();
  dibujarHogar();
  if (mover) centrarEnHogar();
  return prevOrden;
}

function fijarHogar(h) {
  const prev = aplicarHogar(h);
  toast(`Hogar: ${S.hogar.name}. Ordenado por cercanía.`, prev !== 'dist' ? () => { S.f = { ...S.f, orden: prev }; render(); } : null);
}

function quitarHogar() {
  const antes = { hogar: S.hogar, km: S.f.km, orden: S.f.orden };
  S.hogar = null;
  almacen.del(CLAVE_HOGAR);
  S.distancias = new Map();
  S.f = { ...S.f, km: 0, orden: S.f.orden === 'dist' ? 'plazo' : S.f.orden };
  render();
  dibujarHogar();
  toast('Hogar quitado de este navegador.', () => aplicarHogar(antes.hogar, { km: antes.km, orden: antes.orden }));
}

function usarUbicacion() {
  const err = $('#geoErr');
  const fallo = () => { err.textContent = 'No hemos podido obtener tu ubicación. Escribe tu municipio o toca el mapa.'; err.hidden = false; };
  if (!('geolocation' in navigator)) { fallo(); return; }
  err.hidden = true;
  navigator.geolocation.getCurrentPosition(
    (pos) => fijarHogar({ name: 'Mi ubicación (aprox.)', lat: redondear3(pos.coords.latitude), lon: redondear3(pos.coords.longitude), src: 'geo' }),
    fallo,
    { enableHighAccuracy: false, timeout: 10000, maximumAge: 600000 },
  );
}

function empezarPick() {
  if (dlgHogar().open) dlgHogar().close();
  if (!mapa.listo) { toast('El mapa no está disponible. Escribe tu municipio.'); return; }
  if (esMovil()) setVista('mapa');
  S.picking = true;
  const host = $('#mapa');
  host.classList.add('picking');
  $('.pickbar')?.remove();
  host.insertAdjacentHTML('beforeend', '<div class="pickbar" role="status">Toca el mapa donde está tu hogar <button type="button" data-act="cancelpick">Cancelar</button></div>');
  $('.pickbar button').focus();
}

function terminarPick() {
  S.picking = false;
  $('#mapa').classList.remove('picking');
  $('.pickbar')?.remove();
}

// ───────────────────────── Mapa ─────────────────────────
const mapa = { listo: false, map: null, clusters: null, marcadores: new Map(), hogar: null, firma: null, ajustePendiente: false, resaltado: null };

function iniciarMapa() {
  const host = $('#leaflet');
  const L = window.L;
  if (!L || typeof L.markerClusterGroup !== 'function') {
    host.innerHTML = '<p class="map-off">No se ha podido cargar el mapa. La lista contiene la misma información.</p>';
    return;
  }
  const map = L.map(host, { zoomControl: false, minZoom: 6, maxZoom: 18, keyboard: true });
  // Vista provisional antes de añadir capas (markercluster la necesita); luego se ajusta a Cataluña.
  map.setView([41.7, 1.75], 8);
  mapa.map = map;
  map.attributionControl.setPrefix('<a href="https://leafletjs.com/" target="_blank" rel="noopener">Leaflet</a>');
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">colaboradores de OpenStreetMap</a>',
  }).addTo(map);
  const fecha = S.meta?.generado ? formatoFecha(hoyISO(new Date(S.meta.generado)), true) : 's. f.';
  map.attributionControl.addAttribution(`Convocatorias: <a href="https://cido.diba.cat/" target="_blank" rel="noopener">CIDO</a> (CC BY 4.0, act. ${esc(fecha)}) · Municipios: ICGC / Dades obertes de Catalunya`);
  L.control.zoom({ position: 'topleft', zoomInTitle: 'Acercar', zoomOutTitle: 'Alejar' }).addTo(map);

  const Controles = L.Control.extend({
    options: { position: 'topleft' },
    onAdd() {
      const d = L.DomUtil.create('div', 'leaflet-bar mapctl');
      d.innerHTML = `<button type="button" data-act="fit" title="Ver toda Cataluña" aria-label="Ver toda Cataluña">${I.encuadre}</button><button type="button" data-act="gohome" title="Centrar en mi hogar" aria-label="Centrar en mi hogar">${I.casa}</button>`;
      L.DomEvent.disableClickPropagation(d);
      d.addEventListener('click', onAct);
      return d;
    },
  });
  new Controles().addTo(map);

  const Leyenda = L.Control.extend({
    options: { position: esMovil() ? 'topright' : 'bottomright' },
    onAdd() {
      const d = L.DomUtil.create('details', 'legend');
      const guardado = almacen.get(CLAVE_LEYENDA);
      d.open = guardado === 'abierta' || (guardado == null && !esMovil());
      if (guardado == null) almacen.set(CLAVE_LEYENDA, 'vista');
      d.innerHTML = `<summary>Leyenda</summary><ul>
        <li><span class="lg a" aria-hidden="true"></span>Plazo abierto</li>
        <li><span class="lg u" aria-hidden="true">!</span>Cierra en 7 días o menos</li>
        <li><span class="lg p" aria-hidden="true"></span>Pendiente de plazo</li>
        <li><span class="lg c" aria-hidden="true">12</span>Varias juntas: toca para acercar; si están en el mismo punto, se filtra la lista</li>
        <li><span class="lg h" aria-hidden="true"><svg viewBox="0 0 24 24" width="16" height="16"><path d="M12 2 2 11h3v10h14V11h3z" fill="currentColor"/></svg></span>Tu hogar</li>
      </ul><p class="note">Cada punto es la sede del ente convocante, no el lugar del puesto.</p>`;
      d.addEventListener('toggle', () => almacen.set(CLAVE_LEYENDA, d.open ? 'abierta' : 'plegada'));
      L.DomEvent.disableClickPropagation(d);
      L.DomEvent.disableScrollPropagation(d);
      return d;
    },
  });
  new Leyenda().addTo(map);

  mapa.clusters = L.markerClusterGroup({
    chunkedLoading: true,
    showCoverageOnHover: false,
    spiderfyOnMaxZoom: false,
    zoomToBoundsOnClick: false,
    // Con zoom alto el radio es mínimo: solo se agrupan coordenadas (casi) idénticas.
    maxClusterRadius: (z) => (z >= 14 ? 6 : 50),
    iconCreateFunction: iconoCluster,
  });
  mapa.clusters.on('clusterclick', onClusterClick);
  map.addLayer(mapa.clusters);
  map.on('click', onClickMapa);
  map.on('popupopen', (e) => {
    const x = e.popup.getElement()?.querySelector('.leaflet-popup-close-button');
    if (x) { x.setAttribute('aria-label', 'Cerrar'); x.title = 'Cerrar'; }
  });
  map.on('popupclose', (e) => { if (!esMovil() && e.popup.rid === S.sel) marcarSeleccion(null); });
  map.on('zoomend moveend', () => aplicarClasesMarcadores());
  mapa.listo = true;
  crearMarcadores();
  ajustarVistaInicial();
  dibujarHogar();
  sincronizarMapa(true);
}

function ajustarVistaInicial() {
  const host = $('#leaflet');
  if (!host.offsetWidth || !host.offsetHeight) { mapa.ajustePendiente = true; return; }
  mapa.ajustePendiente = false;
  mapa.map.invalidateSize();
  if (S.hogar) centrarEnHogar(false);
  else mapa.map.fitBounds(LIMITES_CATALUNA, { animate: false });
}

function iconoCluster(cluster) {
  const ms = cluster.getAllChildMarkers();
  let abiertas = 0;
  let urgente = false;
  const puntos = new Set();
  for (const m of ms) {
    if (m.tipo !== 'pend') abiertas++;
    if (m.tipo === 'urg') urgente = true;
    puntos.add(m.pk);
  }
  const n = ms.length;
  const grande = n >= 100;
  const mismo = puntos.size === 1;
  const pct = Math.round((abiertas / n) * 100);
  const nombre = mismo ? S.nombrePunto.get([...puntos][0]) ?? '' : '';
  const sr = mismo
    ? `${n} convocatorias en ${nombre || 'el mismo punto'}: ver en la lista`
    : `${n} convocatorias en varios puntos: acercar`;
  return window.L.divIcon({
    className: 'cl-wrap',
    html: `<div class="cl${grande ? ' big' : ''}${mismo ? ' same' : ''}" style="--a:${pct}%" title="${esc(sr)}"><span aria-hidden="true">${fmtN(n)}</span>${urgente ? '<i aria-hidden="true"></i>' : ''}<b class="sr">${esc(sr)}</b></div>`,
    iconSize: grande ? [54, 54] : [44, 44],
  });
}

function crearMarcadores() {
  const L = window.L;
  mapa.marcadores = new Map();
  for (const r of S.vigentes) {
    if (r.pk == null) continue;
    const p = infoPlazo(r, S.hoy);
    const tipo = p.tipo === 'pendiente' ? 'pend' : p.tipo === 'urgente' ? 'urg' : 'open';
    const m = L.marker([r.la, r.lo], {
      icon: L.divIcon({ className: `mk mk-${tipo}`, html: '<span class="dot"></span>', iconSize: [26, 26] }),
      keyboard: true,
      title: `${r.t} · ${r.m ?? r.e}`,
      riseOnHover: true,
    });
    m.rid = r.id;
    m.pk = r.pk;
    m.tipo = tipo;
    m.on('click', () => seleccionar(r.id, 'mapa'));
    mapa.marcadores.set(r.id, m);
  }
  mapa.firma = null;
}

function sincronizarMapa(forzar = false) {
  if (!mapa.listo || !S.ultimo) return;
  const principal = S.ultimo.enMapa;
  const firma = principal.length + ':' + principal.map((r) => r.id).join(',');
  if (forzar || firma !== mapa.firma) {
    mapa.firma = firma;
    mapa.clusters.clearLayers();
    mapa.clusters.addLayers(principal.map((r) => mapa.marcadores.get(r.id)).filter(Boolean));
    if (S.sel && !principal.some((r) => r.id === S.sel)) { mapa.map.closePopup(); cerrarPeek(); }
  }
  dibujarHogar();
  aplicarClasesMarcadores();
}

function aplicarClasesMarcadores() {
  if (!mapa.listo) return;
  $$('.leaflet-marker-icon.is-on').forEach((el) => el.classList.remove('is-on'));
  if (!S.sel) return;
  const m = mapa.marcadores.get(S.sel);
  if (!m || !mapa.clusters.hasLayer(m)) return;
  mapa.clusters.getVisibleParent(m)?.getElement?.()?.classList.add('is-on');
}

function resaltar(id) {
  if (mapa.resaltado) mapa.resaltado.classList.remove('is-hover');
  mapa.resaltado = null;
  if (!id || !mapa.listo) return;
  const m = mapa.marcadores.get(id);
  if (!m || !mapa.clusters.hasLayer(m)) return;
  const el = mapa.clusters.getVisibleParent(m)?.getElement?.();
  if (el) { el.classList.add('is-hover'); mapa.resaltado = el; }
}

function onClusterClick(e) {
  const cluster = e.layer;
  const puntos = [...new Set(cluster.getAllChildMarkers().map((m) => m.pk))].sort();
  if (puntos.length === 1) fijarPunto(puntos[0]);
  else if (mapa.map.getZoom() >= mapa.map.getMaxZoom()) fijarPunto(puntos.join(';'));
  else cluster.zoomToBounds({ padding: [48, 48] });
}

function fijarPunto(clave) {
  mapa.map?.closePopup();
  cerrarPeek();
  setFiltros({ ...S.f, punto: clave });
  const regs = convocatoriasDePunto(S.vigentes, clave.split(';'));
  const nombre = etiquetaPunto(regs);
  if (esMovil() && S.vista === 'mapa') {
    toast(`Lista filtrada: ${plural(regs.length, 'convocatoria', 'convocatorias')} en ${nombre}.`, () => setVista('lista'), 'Ver lista');
  }
}

function onClickMapa(e) {
  if (!S.picking) return;
  terminarPick();
  const lat = redondear3(e.latlng.lat);
  const lon = redondear3(e.latlng.lng);
  const cerca = S.municipios.length ? municipioMasCercano(S.municipios, lat, lon) : null;
  const name = enCataluna(lat, lon) && cerca && cerca.km <= 15 ? `Cerca de ${cerca.municipio.nombre}` : 'Punto elegido en el mapa';
  fijarHogar({ name, lat, lon, src: 'mapa' });
}

function dibujarHogar() {
  if (!mapa.listo) return;
  const L = window.L;
  const clave = S.hogar ? `${S.hogar.name}|${S.hogar.lat}|${S.hogar.lon}|${S.f.km}` : '';
  if (mapa.hogar && mapa.hogarClave === clave) return;
  mapa.hogarClave = clave;
  if (mapa.hogar) mapa.hogar.remove();
  mapa.hogar = L.layerGroup().addTo(mapa.map);
  if (!S.hogar) return;
  const ll = [S.hogar.lat, S.hogar.lon];
  L.marker(ll, {
    icon: L.divIcon({
      className: 'homepin',
      html: `<svg viewBox="0 0 34 40" aria-hidden="true"><path d="M17 39C17 39 3 25 3 15a14 14 0 0 1 28 0c0 10-14 24-14 24Z" fill="currentColor"/><path d="M10 17 17 11l7 6v7H10z" class="homepin-casa"/></svg><span class="homelabel">${esc(S.hogar.name)}</span>`,
      iconSize: [34, 40], iconAnchor: [17, 40],
    }),
    interactive: false, keyboard: false, zIndexOffset: 1000,
  }).addTo(mapa.hogar);
  if (S.f.km > 0) {
    L.circle(ll, { radius: S.f.km * 1000, className: 'radio', interactive: false }).addTo(mapa.hogar);
    L.marker([S.hogar.lat + S.f.km / 111.32, S.hogar.lon], {
      icon: L.divIcon({ className: 'radio-label', html: `<span>${S.f.km} km</span>`, iconSize: [0, 0] }),
      interactive: false, keyboard: false,
    }).addTo(mapa.hogar);
  }
}

function centrarEnHogar(animar = true) {
  if (!mapa.listo || !S.hogar) return;
  const host = $('#leaflet');
  if (!host.offsetWidth || !host.offsetHeight) { mapa.ajustePendiente = true; return; }
  const radio = (S.f.km || 60) * 1000;
  const b = window.L.latLng(S.hogar.lat, S.hogar.lon).toBounds(radio * 2);
  if (animar && !sinMovimiento()) mapa.map.flyToBounds(b, { duration: 0.8, padding: [16, 16] });
  else mapa.map.fitBounds(b, { animate: false, padding: [16, 16] });
}

function ajustarCataluna() {
  if (!mapa.listo) return;
  mapa.map.fitBounds(LIMITES_CATALUNA, { animate: !sinMovimiento() });
}

// ───────────────────────── Selección, popup y tarjeta flotante ─────────────────────────
const buscar = (id) => S.vigentes.find((r) => r.id === id);

function marcarSeleccion(id) {
  S.sel = id;
  $$('.card.is-sel').forEach((c) => c.classList.remove('is-sel'));
  if (id) document.getElementById(`c-${id}`)?.classList.add('is-sel');
  aplicarClasesMarcadores();
}

function popupHTML(r) {
  const d = S.hogar && r.pk ? S.distancias.get(r.id) : null;
  const dist = d != null ? `<p class="pop-dist"><b>${esc(formatoKm(d))}</b> en línea recta desde tu hogar hasta la sede del ente (no hasta el puesto)</p>` : '<p class="pop-dist muted">Ubicación: sede del ente convocante, no el lugar del puesto.</p>';
  return `${plazoHTML(r)}
    <h3 lang="ca">${esc(r.t)}</h3>
    <p class="c-org"><span lang="ca">${esc(r.e)}</span><br>${lugarHTML(r)}</p>
    ${dist}
    ${hechosHTML(r)}
    <div class="c-actions">${fichaHTML(r, 'btn btn-primary')}<button type="button" class="btn" data-act="tolist" data-id="${esc(r.id)}">${I.lista} Ver en la lista</button></div>`;
}

function abrirPopup(r) {
  if (!mapa.listo) return;
  const el = document.createElement('div');
  el.className = 'pop-body';
  el.innerHTML = popupHTML(r);
  el.addEventListener('click', (e) => { onAct(e); e.stopPropagation(); });
  const popup = window.L.popup({ maxWidth: 310, minWidth: 260, autoPanPadding: [24, 24], className: 'pop', offset: [0, -6] });
  popup.rid = r.id;
  popup.setLatLng([r.la, r.lo]).setContent(el).openOn(mapa.map);
}

function mostrarPeek(r) {
  const peek = $('#peek');
  peek.innerHTML = cardHTML(r, { peek: true });
  peek.hidden = false;
  if (!mapa.listo) return;
  requestAnimationFrame(() => {
    const tam = mapa.map.getSize();
    const alto = peek.offsetHeight + 24;
    const pt = mapa.map.latLngToContainerPoint([r.la, r.lo]);
    const objetivoY = Math.max(40, (tam.y - alto) / 2);
    mapa.map.panBy([pt.x - tam.x / 2, pt.y - objetivoY], { animate: !sinMovimiento() });
  });
}

function cerrarPeek() {
  const peek = $('#peek');
  if (!peek.hidden) { peek.hidden = true; peek.innerHTML = ''; }
}

function seleccionar(id, origen) {
  const r = buscar(id);
  if (!r) return;
  marcarSeleccion(id);
  if (origen === 'mapa') {
    if (esMovil()) mostrarPeek(r); else abrirPopup(r);
  }
}

function verEnMapa(id) {
  const r = buscar(id);
  if (!r || r.pk == null || !mapa.listo) return;
  marcarSeleccion(id);
  const ir = () => {
    const z = Math.max(mapa.map.getZoom(), 13);
    mapa.map.setView([r.la, r.lo], z, { animate: !sinMovimiento() });
    if (esMovil()) mostrarPeek(r); else abrirPopup(r);
  };
  if (esMovil()) { setVista('mapa'); requestAnimationFrame(ir); } else ir();
}

function verEnLista(id) {
  let idx = S.ultimo.lista.findIndex((r) => r.id === id);
  if (idx < 0 && S.f.punto) {
    // Se abrió desde otro punto del mapa: se quita el filtro de punto para que aparezca.
    setFiltros({ ...S.f, punto: null });
    idx = S.ultimo.lista.findIndex((r) => r.id === id);
  }
  if (idx < 0) return;
  if (idx >= S.limite) { S.limite = Math.ceil((idx + 1) / BLOQUE) * BLOQUE; pintarLista(); }
  if (esMovil()) setVista('lista');
  marcarSeleccion(id);
  const card = document.getElementById(`c-${id}`);
  if (card) {
    card.scrollIntoView({ block: 'center', behavior: sinMovimiento() ? 'auto' : 'smooth' });
    card.focus({ preventScroll: true });
  }
}

// ───────────────────────── Vista, panel y avisos ─────────────────────────
function setVista(v) {
  S.vista = v;
  $('#app').dataset.view = v;
  $$('[data-act="view"]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.v === v)));
  if (v === 'lista') cerrarPeek();
  if (v === 'mapa' && mapa.listo) {
    requestAnimationFrame(() => {
      mapa.map.invalidateSize();
      if (mapa.ajustePendiente) ajustarVistaInicial();
    });
  }
}

function abrirFiltros(opener) {
  S.opener = opener ?? document.activeElement;
  $('#page').classList.add('show-filters');
  $('#scrim').hidden = false;
  setTimeout(() => $('#filtros .f-close')?.focus(), 0);
}

function cerrarFiltros() {
  const page = $('#page');
  if (!page.classList.contains('show-filters')) return;
  page.classList.remove('show-filters');
  $('#scrim').hidden = true;
  S.opener?.focus?.();
}

let toastT = null;
function toast(msg, accion = null, etiqueta = 'Deshacer') {
  const t = $('#toast');
  t.innerHTML = `<span>${esc(msg)}</span>${accion ? `<button type="button">${esc(etiqueta)}</button>` : ''}`;
  if (accion) t.querySelector('button').addEventListener('click', () => { t.classList.remove('on'); accion(); });
  t.classList.add('on');
  clearTimeout(toastT);
  toastT = setTimeout(() => t.classList.remove('on'), accion ? 7000 : 4000);
}

function limpiar() {
  S.f = limpiarFiltros(S.f);
  S.recuperados = false;
  S.limite = BLOQUE;
  S.limiteSp = BLOQUE_SP;
  $('#q').value = '';
  $('#fAntes').value = '';
  render();
  toast('Filtros quitados.');
}

function quitarFiltro(boton) {
  const fila = boton.closest('#active');
  const indice = fila ? $$('[data-act="rm"]', fila).indexOf(boton) : -1;
  const clave = boton.dataset.k;
  if (clave === 'q') $('#q').value = '';
  setFiltros(quitarChip(S.f, { clave, valor: boton.dataset.v || null }));
  if (fila) {
    const restantes = $$('[data-act="rm"]', fila);
    (restantes[Math.min(indice, restantes.length - 1)] ?? $('#q')).focus();
  }
}

// ───────────────────────── Eventos ─────────────────────────
function onAct(e) {
  const b = e.target.closest('[data-act]');
  const chip = e.target.closest('.chips[data-f] .chip');
  if (chip && !b) { alternarChip(chip.parentElement.dataset.f, chip.dataset.v); return; }
  if (!b) return;
  const id = b.dataset.id;
  switch (b.dataset.act) {
    case 'about': $('#dlgAcerca').showModal(); break;
    case 'close-about': $('#dlgAcerca').close(); break;
    case 'open-filters': abrirFiltros(b); break;
    case 'close-filters': cerrarFiltros(); break;
    case 'clear': limpiar(); break;
    case 'rm': quitarFiltro(b); break;
    case 'view': setVista(b.dataset.v); break;
    case 'open-home': abrirHogar(); break;
    case 'close-home': dlgHogar().close(); break;
    case 'clear-home': quitarHogar(); break;
    case 'geo': usarUbicacion(); break;
    case 'pickmap': empezarPick(); break;
    case 'cancelpick': terminarPick(); break;
    case 'setkm': {
      const v = Number(b.dataset.v);
      S.f = { ...S.f, km: S.f.km === v ? 0 : v };
      S.recuperados = false;
      render();
      centrarEnHogar();
      break;
    }
    case 'locate': verEnMapa(id); break;
    case 'tolist': verEnLista(id); break;
    case 'unsel': cerrarPeek(); marcarSeleccion(null); break;
    case 'more': {
      const desde = S.limite;
      S.limite += BLOQUE;
      pintarLista();
      $$('#lista .card')[desde]?.focus();
      break;
    }
    case 'more-sp': {
      const desde = S.limiteSp;
      S.limiteSp += BLOQUE_SP;
      pintarSinPunto();
      $$('#listaSp .card')[desde]?.focus();
      break;
    }
    case 'fit': ajustarCataluna(); break;
    case 'gohome': if (S.hogar) centrarEnHogar(); else abrirHogar(); break;
    case 'retry': cargar(); break;
    case 'go-sp': {
      e.preventDefault();
      if (esMovil()) setVista('lista');
      const sec = $('#sinpunto');
      sec.scrollIntoView({ behavior: sinMovimiento() ? 'auto' : 'smooth' });
      sec.querySelector('h2').setAttribute('tabindex', '-1');
      sec.querySelector('h2').focus({ preventScroll: true });
      break;
    }
    default: break;
  }
}

function atraparFoco(e) {
  if (e.key !== 'Tab' || !$('#page').classList.contains('show-filters') || !esMovil()) return;
  const panel = $('#filtros');
  const foco = $$('button, input, select, summary, a[href]', panel).filter((el) => !el.disabled && el.offsetParent !== null);
  if (!foco.length) return;
  const [primero, ultimo] = [foco[0], foco[foco.length - 1]];
  if (!panel.contains(document.activeElement)) { e.preventDefault(); primero.focus(); }
  else if (e.shiftKey && document.activeElement === primero) { e.preventDefault(); ultimo.focus(); }
  else if (!e.shiftKey && document.activeElement === ultimo) { e.preventDefault(); primero.focus(); }
}

function enlazarEventos() {
  document.addEventListener('click', onAct);
  let tq = null;
  $('#q').addEventListener('input', (e) => {
    clearTimeout(tq);
    const v = e.target.value;
    tq = setTimeout(() => setFiltros({ ...S.f, q: v }), 150);
  });
  $('#sort').addEventListener('change', (e) => { S.f = { ...S.f, orden: e.target.value }; render(); });
  $('#fNp').addEventListener('change', (e) => setFiltros({ ...S.f, minPlazas: Number(e.target.value) }, { desdePanel: true }));
  $('#fAntes').addEventListener('change', (e) => setFiltros({ ...S.f, antes: e.target.value || null }, { desdePanel: true }));
  let raf = 0;
  document.addEventListener('input', (e) => {
    if (e.target.id !== 'km') return;
    const v = Number(e.target.value);
    S.f = { ...S.f, km: v >= 155 ? 0 : v };
    S.recuperados = false;
    actualizarKm();
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(() => render());
  });
  document.addEventListener('change', (e) => { if (e.target.id === 'km') centrarEnHogar(); });

  combobox($('#hq'), $('#hl'), {
    buscar: (q) => buscarMunicipios(S.municipios, q, 6),
    pintar: (m) => `<span>${esc(m.nombre)}</span> <small>${esc(m.comarca)}</small>`,
    elegir: (m) => fijarHogar({ name: m.nombre, lat: m.lat, lon: m.lon, src: 'municipio' }),
  });
  combobox($('#fLugar'), $('#fLugarList'), {
    buscar: (q) => buscarMunicipios(S.lugares.filter((l) => !S.f.lugar.includes(l.v)), q, 8),
    pintar: (l) => `<span>${esc(l.nombre)}</span> <small>${l.tipo === 'comarca' ? 'comarca' : `municipio · ${esc(l.comarca ?? '')}`}</small>`,
    elegir: (l) => { $('#fLugar').value = ''; setFiltros({ ...S.f, lugar: [...S.f.lugar, l.v] }, { desdePanel: true }); },
  });

  // Clic en el fondo oscurecido de un diálogo: cerrar.
  for (const d of [$('#dlgHogar'), $('#dlgAcerca')]) {
    d.addEventListener('click', (e) => {
      if (e.target !== d) return;
      const r = d.getBoundingClientRect();
      const fuera = e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      if (fuera) d.close();
    });
  }

  const lista = $('#resultados');
  lista.addEventListener('mouseover', (e) => {
    const c = e.target.closest('.card[data-id]');
    resaltar(c ? c.dataset.id : null);
  });
  lista.addEventListener('mouseleave', () => resaltar(null));

  document.addEventListener('keydown', (e) => {
    atraparFoco(e);
    if (e.key !== 'Escape') return;
    if ($('#dlgHogar').open || $('#dlgAcerca').open) return; // el diálogo nativo se cierra solo
    if (S.picking) { terminarPick(); return; }
    if ($('#page').classList.contains('show-filters')) { cerrarFiltros(); return; }
    if (!$('#peek').hidden) { cerrarPeek(); marcarSeleccion(null); return; }
    mapa.map?.closePopup();
  });

  matchMedia('(max-width: 1023px)').addEventListener('change', () => {
    cerrarPeek();
    mapa.map?.closePopup();
    if (!esMovil()) setVista('lista');
    if (mapa.listo) requestAnimationFrame(() => { mapa.map.invalidateSize(); if (mapa.ajustePendiente) ajustarVistaInicial(); });
  });

  // Si la página sigue abierta al cambiar de día, se vuelven a ocultar las caducadas.
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState !== 'visible' || !S.plazas.length) return;
    const hoy = hoyISO();
    if (hoy !== S.hoy) { S.hoy = hoy; prepararVigentes(); S.distancias = calcularDistancias(S.vigentes, S.hogar); pintarActualizado(); render(); }
  });
}

enlazarEventos();
cargar();
