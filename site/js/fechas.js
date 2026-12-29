// Fechas, plazos y caducidad (lógica pura; «hoy» siempre se inyecta).

export const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const DIA_MS = 864e5;
export const DIAS_URGENTE = 7;
export const DIAS_DATOS_ANTIGUOS = 4;

const dos = (n) => String(n).padStart(2, '0');

/** Fecha local (no UTC) en formato AAAA-MM-DD. */
export function hoyISO(d = new Date()) {
  return `${d.getFullYear()}-${dos(d.getMonth() + 1)}-${dos(d.getDate())}`;
}

function utc(iso) {
  const [y, m, d] = iso.split('-').map(Number);
  return Date.UTC(y, m - 1, d);
}

export function diasEntre(desde, hasta) {
  return Math.round((utc(hasta) - utc(desde)) / DIA_MS);
}

export function formatoFecha(iso, conAnio = false) {
  if (!iso) return '';
  const [y, m, d] = iso.split('-').map(Number);
  return `${d} ${MESES[m - 1]}${conAnio ? ' ' + y : ''}`;
}

/**
 * Descripción del plazo para tarjeta, popup y marcador.
 * tipo: 'urgente' | 'abierta' | 'sin_fecha' | 'pendiente'.
 * «Plazo aún sin abrir» solo para estado pendiente; una abierta sin fecha muestra las
 * observaciones del plazo.
 */
export function infoPlazo(r, hoy) {
  if (r.es === 'pendiente') {
    return { tipo: 'pendiente', etiqueta: 'Pendiente', texto: 'Plazo aún sin abrir', dias: null, fecha: r.fin ?? null };
  }
  if (!r.fin) {
    return { tipo: 'sin_fecha', etiqueta: 'Abierta', texto: r.op || 'Consulta el plazo en la ficha oficial', dias: null, fecha: null };
  }
  const dias = diasEntre(hoy, r.fin);
  if (dias <= DIAS_URGENTE) {
    const texto = dias <= 0 ? 'Cierra hoy' : dias === 1 ? 'Cierra mañana' : `Quedan ${dias} días`;
    return { tipo: 'urgente', etiqueta: 'Últimos días', texto, dias, fecha: r.fin };
  }
  return { tipo: 'abierta', etiqueta: 'Abierta', texto: `Hasta el ${formatoFecha(r.fin)}`, dias, fecha: r.fin };
}

export const esUrgente = (r, hoy) => infoPlazo(r, hoy).tipo === 'urgente';

/** Oculta en el navegador las convocatorias con fin de plazo anterior a hoy (fecha local). */
export function ocultarCaducadas(registros, hoy) {
  return registros.filter((r) => !r.fin || r.fin >= hoy);
}

/**
 * Fecha con la que se mide la antigüedad: ``comprobado`` (última ejecución correcta del job
 * diario) y, en un meta.json antiguo sin ese campo, ``generado`` (último cambio de los datos).
 */
export function fechaComprobacion(meta) {
  return meta?.comprobado || meta?.generado || null;
}

/** Aviso si los datos tienen más de 4 días (o la fecha no es válida). */
export function avisoDatosAntiguos(generado, ahora = new Date()) {
  const t = generado ? Date.parse(generado) : NaN;
  if (!Number.isFinite(t)) return { antiguo: true, dias: null };
  const diff = ahora.getTime() - t;
  return { antiguo: diff > DIAS_DATOS_ANTIGUOS * DIA_MS, dias: Math.max(0, Math.floor(diff / DIA_MS)) };
}
