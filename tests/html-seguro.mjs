// Comprobación de HTML generado como texto (sin DOM): solo las etiquetas y atributos que las
// plantillas generan; cualquier otro sería inyectado. Los href solo http(s) o enlaces internos fijos.
import assert from 'node:assert/strict';

export const HOSTIL = '"><img src=x onerror="alert(1)">';

const ETIQUETAS_OK = new Set(['article', 'div', 'span', 'h3', 'p', 'ul', 'li', 'a', 'button', 'time', 'small',
  'details', 'summary', 'dl', 'dt', 'dd', 'svg', 'path', 'circle', 'b', 'br',
  'table', 'caption', 'thead', 'tbody', 'tr', 'th', 'td']);
const ATRIBUTOS_OK = new Set(['class', 'id', 'tabindex', 'data-id', 'data-act', 'aria-labelledby', 'aria-label',
  'aria-hidden', 'lang', 'title', 'datetime', 'href', 'target', 'rel', 'type', 'viewBox', 'd', 'cx', 'cy', 'r',
  'scope', 'aria-sort', 'data-orden', 'role']);
const HREF_OK = /^(https?:\/\/|\.\/sueldos\.html#metodo$)/;

/** Tokeniza el HTML: falla si hay una etiqueta o un atributo que la plantilla no genera. */
export function comprobarHTML(html) {
  const resto = html.replace(/<\/?([a-zA-Z0-9]+)((?:\s+[a-zA-Z-]+(?:="[^"<>]*")?)*)\s*\/?>/g, (_, tag, attrs) => {
    assert.ok(ETIQUETAS_OK.has(tag), `etiqueta inesperada <${tag}>`);
    for (const m of attrs.matchAll(/([a-zA-Z-]+)(?:="([^"]*)")?/g)) {
      assert.ok(ATRIBUTOS_OK.has(m[1]), `atributo inesperado ${m[1]} en <${tag}>`);
      if (m[1] === 'href') assert.match(m[2], HREF_OK, `href no permitido: ${m[2]}`);
    }
    return '';
  });
  assert.ok(!/[<>]/.test(resto), `quedan < o > sin escapar: ${resto.match(/.{0,30}[<>].{0,30}/)?.[0]}`);
}
