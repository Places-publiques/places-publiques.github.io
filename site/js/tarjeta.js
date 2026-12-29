// HTML de tarjetas y popups como texto (lógica pura, sin DOM): todo campo externo pasa por esc()
// y todo enlace por urlSegura(). El contexto (hoy, hogar, distancias, selección) se inyecta.
import { ETIQUETAS } from './filtros.js';
import { infoPlazo, formatoFecha } from './fechas.js';
import { formatoKm } from './geo.js';
import { etiquetaSueldo, textoCifra, fmtEuros, conCifra, AVISO_CE_PAGAS } from './sueldos.js';

export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/** Solo enlaces http(s); cualquier otro esquema (javascript:, data:…) se descarta. */
export const urlSegura = (u) => (typeof u === 'string' && /^https?:\/\/[^\s]/i.test(u.trim()) ? u.trim() : null);

/** mailto: con una dirección sin espacios, comillas ni ángulos. */
const mailtoSeguro = (u) => (typeof u === 'string' && /^mailto:[^\s"'<>@]+@[^\s"'<>@]+$/i.test(u.trim()) ? u.trim() : null);

/**
 * Id apto para atributos id/aria-*: letras, dígitos, «-»; el resto se codifica como _hex_
 * (inyectivo: «_» también se codifica).
 */
export const idDom = (id) => String(id ?? '').replace(/[^A-Za-z0-9-]/g, (c) => `_${c.codePointAt(0).toString(16)}_`);

export const fmtN = (n) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
export const plural = (n, uno, varios) => `${fmtN(n)} ${n === 1 ? uno : varios}`;
const EXTERNO = 'target="_blank" rel="noopener noreferrer"';

export const I = {
  x: '<svg class="i i-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>',
  ext: '<svg class="i i-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>',
  pin: '<svg class="i i-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.5C5 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>',
  casa: '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 11 12 4l8 7M6 10v10h12V10"/></svg>',
  lista: '<svg class="i i-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/></svg>',
  encuadre: '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>',
};

export function plazoHTML(r, hoy) {
  const p = infoPlazo(r, hoy);
  const t = (iso) => `<time datetime="${esc(iso)}" title="${esc(formatoFecha(iso, true))}${r.hf ? ' a las ' + esc(r.hf) : ''}">${esc(formatoFecha(iso))}</time>`;
  if (p.tipo === 'pendiente') {
    return `<span class="c-when"><span class="tag pend">Pendiente</span><span>${esc(p.texto)}</span></span>`;
  }
  if (p.tipo === 'urgente') {
    return `<span class="c-when urgent"><span class="tag">Últimos días</span><span class="nw">${esc(p.texto)}</span> <span class="nw">· ${t(p.fecha)}</span></span>`;
  }
  if (p.tipo === 'abierta') {
    return `<span class="c-when"><span class="tag">Abierta</span><span class="nw">Hasta el ${t(p.fecha)}</span> <span class="nw">· ${esc(p.dias)} días</span></span>`;
  }
  return `<span class="c-when"><span class="tag">Abierta</span><span class="c-op"${r.op ? ' lang="ca"' : ''}>${esc(p.texto)}</span></span>`;
}

function distHTML(r, c) {
  if (!c.hogar) return '';
  if (r.pk == null) return '<span class="c-dist"><small>Sin ubicación concreta</small></span>';
  const d = c.distancias.get(r.id);
  return `<span class="c-dist" title="Distancia en línea recta desde tu hogar hasta la sede del ente convocante">${esc(formatoKm(d))}<small>hasta la sede del ente</small></span>`;
}

export function lugarHTML(r) {
  if (r.m) {
    const aprox = ['toponimo_titulo', 'nombre_ente', 'centroide_municipio'].includes(r.go) ? ' <span class="muted">(ubicación aproximada)</span>' : '';
    return `${esc(r.m)}${r.co ? ` <span class="muted">(${esc(r.co)})</span>` : ''}${aprox}`;
  }
  if (r.go === 'estatal_sin_ubicacion') return `Ámbito estatal${r.sm ? ` · sede en ${esc(r.sm)}` : ''}`;
  return 'Sin ubicación concreta';
}

export function hechosHTML(r) {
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
  const enlace = (u, txt) => { const s = urlSegura(u); return s ? `<a href="${esc(s)}" ${EXTERNO}>${esc(txt)}</a>` : ''; };
  fila('Titulación', esc(r.ti));
  fila('Requisitos', esc(r.rq));
  if (r.es !== 'pendiente' || r.op) fila('Plazo', esc([r.ip ? `Desde el ${formatoFecha(r.ip, true)}` : '', r.fin ? `hasta el ${formatoFecha(r.fin, true)}${r.hf ? ' a las ' + r.hf : ''}` : '', r.fin ? '' : r.op].filter(Boolean).join(' ')), false);
  fila('Convocatoria', enlace(r.uc, r.bc ? `Anuncio en ${r.bc}` : 'Anuncio de la convocatoria'), false);
  const correo = mailtoSeguro(r.ut);
  fila('Trámite', correo ? esc(correo.slice(7)) : enlace(r.ut, 'Presentar la solicitud'), false);
  fila('Web del ente', enlace(r.w, 'Abrir la web'), false);
  fila('Expediente', esc(r.ex));
  fila('Publicada', esc(r.fp ? formatoFecha(r.fp, true) : ''), false);
  fila('Último anuncio', esc(r.fu ? formatoFecha(r.fu, true) : ''), false);
  if (!filas.length) return '';
  return `<details class="c-more"><summary>Más datos</summary><dl>${filas.join('')}</dl></details>`;
}

// ───────── Sueldo ─────────
// Forma por tipo (además del texto y el color): círculo lleno, cuadrado, rombo, círculo hueco,
// raya y raya discontinua. Así la fiabilidad se distingue también sin color.
const FORMA = {
  bases: '<circle cx="6" cy="6" r="5"/>',
  rpt: '<path d="M1.5 1.5h9v9h-9z"/>',
  tabla: '<path d="M6 .5 11.5 6 6 11.5.5 6z"/>',
  estimacion: '<circle class="hueco" cx="6" cy="6" r="4.2"/>',
  sin_dato: '<path class="raya" d="M1.5 6h9"/>',
  ninguno: '<path class="raya" d="M1 6h3M8 6h3"/>',
};
const forma = (tipo) => `<svg class="sal-ico" viewBox="0 0 12 12" aria-hidden="true">${FORMA[tipo]}</svg>`;

const hostDe = (u) => { try { return new URL(u).hostname; } catch { return ''; } };

function desgloseHTML(su, tablas) {
  const d = su.desglose;
  const filas = [];
  const fila = (k, v) => filas.push(`<dt>${k}</dt><dd>${v}</dd>`);
  if (conCifra(su)) {
    if ('sueldo' in d) fila('Sueldo base (12 mensualidades)', esc(fmtEuros(d.sueldo)));
    if ('complemento_grupo' in d) fila('Complemento de grupo', esc(fmtEuros(d.complemento_grupo)));
    if ('extras' in d) fila('Pagas extra (2)', esc(fmtEuros(d.extras)));
    if ('cd' in d) fila('Complemento de destino (CD)', esc(fmtEuros(d.cd)));
    if ('ce_puntos' in d) fila('Complemento específico (CE)', `${esc(String(d.ce_puntos).replace('.', ','))} puntos (no convertido a euros)`);
    else if (su.cePagas) fila('Complemento específico (CE)', `${esc(fmtEuros(d.ce_min).slice(0, -2))} – ${esc(fmtEuros(d.ce_max))} (12 o 14 pagas)`);
    else if (d.ce === null || su.incompleto) fila('Complemento específico (CE)', 'No publicado');
    else if ('ce' in d) fila('Complemento específico (CE)', esc(fmtEuros(d.ce)));
    if ('ce_referencia_p90' in d) {
      fila('CE de referencia', `${esc(fmtEuros(d.ce_referencia_p90))} <small>(p90 de la taula general de la Generalitat; no oficial, no se suma)</small>`);
    }
    if (su.jornada) fila('Jornada', esc(su.jornada));
    fila('Bruto anual', `<b>${esc(textoCifra(su))}</b>`);
  }
  const avisos = su.avisos.length ? `<ul class="sal-avisos">${su.avisos.map((a) => `<li>${esc(a)}</li>`).join('')}</ul>` : '';
  const host = su.fuente ? hostDe(su.fuente) : '';
  const fuente = su.fuente
    ? `<p class="sal-fuente"><a href="${esc(su.fuente)}" ${EXTERNO}>${su.tipo === 'sin_dato' ? 'Consulta las bases' : 'Ver la fuente'}${host ? ` (${esc(host)})` : ''} ${I.ext}</a></p>`
    : '';
  return `<details class="c-sal-det"><summary>${conCifra(su) ? 'Desglose del sueldo' : 'Por qué no hay cifra'}</summary>
    ${filas.length ? `<dl>${filas.join('')}</dl>` : ''}${avisos}${fuente}
    <p class="sal-nota">Bruto anual sin trienios, productividad ni pluses; ${esc(tablas)}. <a href="./sueldos.html#metodo">Cómo se calcula</a></p></details>`;
}

/**
 * Bloque de sueldo de una convocatoria: etiqueta de fiabilidad (texto + forma), cifra, jornada,
 * «tablas 2026», aviso de extracción automática y desglose desplegable. `su` = infoSueldo o null.
 */
export function sueldoHTML(su, { tablas = 'tablas 2026' } = {}) {
  const tipo = su ? su.tipo : 'ninguno';
  const tag = `<span class="sal-tag">${forma(tipo)}<span>${esc(etiquetaSueldo(su))}</span></span>`;
  if (!su) return `<div class="c-sal sal-ninguno">${tag}</div>`;
  let cuerpo = '';
  if (conCifra(su)) {
    cuerpo = `<span class="sal-val">${esc(textoCifra(su))}</span><span class="sal-per">bruto anual · ${esc(tablas)}</span>`
      + (su.jornada ? `<span class="sal-jor">Jornada parcial: ${esc(su.jornada)}</span>` : '')
      + (su.cePagas ? `<span class="sal-avi">${esc(AVISO_CE_PAGAS)}</span>` : '')
      + (su.dudosa ? '<span class="sal-dud">Extraído automáticamente, compruébalo en las bases</span>' : '');
  } else if (su.fuente) {
    cuerpo = `<a class="sal-link" href="${esc(su.fuente)}" ${EXTERNO}>Consulta las bases ${I.ext}</a>`;
  }
  return `<div class="c-sal sal-${tipo}">${tag}${cuerpo}</div>${desgloseHTML(su, tablas)}`;
}

const sueldoDe = (r, c) => (c.sueldos ? sueldoHTML(r.su ?? null, { tablas: c.tablas }) : '');

export function fichaHTML(r, clase = 'btn btn-out') {
  const u = urlSegura(r.u) || urlSegura(r.uc);
  if (!u) return '';
  return `<a class="${clase}" href="${esc(u)}" ${EXTERNO} aria-label="Ficha oficial de ${esc(r.t)} (se abre en otra pestaña)">Ficha oficial ${I.ext}</a>`;
}

/** c: { hoy, hogar, distancias, sel, sueldos (¿se cargó sueldos.json?), tablas («tablas 2026») }. */
export function cardHTML(r, c, { peek = false } = {}) {
  const idt = `t-${idDom(r.id)}${peek ? '-pk' : ''}`;
  const acciones = [fichaHTML(r)];
  if (peek) acciones.push('<button type="button" class="btn btn-ghost push" data-act="unsel">Cerrar</button>');
  else if (r.pk) acciones.push(`<button type="button" class="btn btn-ghost" data-act="locate" data-id="${esc(r.id)}">${I.pin} Ver en el mapa</button>`);
  return `<article class="card${c.sel === r.id && !peek ? ' is-sel' : ''}" ${peek ? '' : `id="c-${idDom(r.id)}" tabindex="-1"`} data-id="${esc(r.id)}" aria-labelledby="${idt}">
    <div class="c-top">${plazoHTML(r, c.hoy)}${distHTML(r, c)}</div>
    <h3 lang="ca" id="${idt}">${esc(r.t)}</h3>
    <p class="c-org"><span lang="ca">${esc(r.e)}</span> · ${lugarHTML(r)}</p>
    ${hechosHTML(r)}
    ${sueldoDe(r, c)}
    <div class="c-actions">${acciones.join('')}</div>
    ${peek ? '' : masDatosHTML(r)}
  </article>`;
}

export function popupHTML(r, c) {
  const d = c.hogar && r.pk ? c.distancias.get(r.id) : null;
  const dist = d != null ? `<p class="pop-dist"><b>${esc(formatoKm(d))}</b> en línea recta desde tu hogar hasta la sede del ente (no hasta el puesto)</p>` : '<p class="pop-dist muted">Ubicación: sede del ente convocante, no el lugar del puesto.</p>';
  return `${plazoHTML(r, c.hoy)}
    <h3 lang="ca">${esc(r.t)}</h3>
    <p class="c-org"><span lang="ca">${esc(r.e)}</span><br>${lugarHTML(r)}</p>
    ${dist}
    ${hechosHTML(r)}
    ${sueldoDe(r, c)}
    <div class="c-actions">${fichaHTML(r, 'btn btn-primary')}<button type="button" class="btn" data-act="tolist" data-id="${esc(r.id)}">${I.lista} Ver en la lista</button></div>`;
}
