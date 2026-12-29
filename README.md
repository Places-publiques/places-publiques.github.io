# Plazas públicas · Cataluña

Web estática para buscar las convocatorias de empleo público vigentes en Cataluña (plazo abierto o
pendiente de abrir): ayuntamientos, consells comarcals, diputaciones, Generalitat, universidades,
Estado y otros entes. Tiene filtros, lista, mapa interactivo con agrupación de puntos y, si eliges tu
hogar, distancias en línea recta y orden por cercanía.

Es una herramienta informativa sin relación con ninguna administración. Las bases y la ficha oficial
de cada convocatoria son las que valen.

## Cómo funciona

- `scripts/fetch_plazas.py` (Python 3, solo biblioteca estándar) descarga del CIDO, en una sola
  petición, las convocatorias en estado «Termini obert» y «Pendent de termini», las normaliza, las
  ubica y genera `site/data/plazas.json`, `site/data/municipios.json` y `site/data/meta.json`.
- La web (`site/`) solo lee esos ficheros estáticos. Nunca llama al CIDO desde el navegador (el CIDO
  no admite CORS).
- Ubicación: se usa la coordenada de la **sede del ente convocante** que publica el propio CIDO; como
  reserva, el municipio por código IDESCAT o por nombre normalizado, el topónimo del título y el nombre
  del ente. **La distancia es en línea recta hasta esa sede, no hasta el puesto.** Las convocatorias
  estatales y las que no tienen sede en Cataluña no salen en el mapa: van en un bloque aparte.
- Esquema de los datos publicados: [`docs/ESQUEMA-DATOS.md`](docs/ESQUEMA-DATOS.md).

## Fuentes, licencias y atribución

| Fuente | Licencia | Uso |
|---|---|---|
| [CIDO – Diputació de Barcelona](https://cido.diba.cat/) (API de datos abiertos) | CC BY 4.0 | Convocatorias |
| [Caps de municipi de Catalunya georeferenciats](https://analisi.transparenciacatalunya.cat/Sector-P-blic/Caps-de-municipi-de-Catalunya-georeferenciats/wpyq-we8x) (ICGC), Dades obertes de Catalunya | Llicència oberta d'ús d'informació – Catalunya (fuente actualizada el 27/11/2024) | Municipios y buscador del hogar |
| Teselas de [OpenStreetMap](https://www.openstreetmap.org/copyright) | ODbL | Fondo del mapa |
| Leaflet 1.9.4 y Leaflet.markercluster 1.5.3 (en `site/vendor/`, sin modificar) | BSD-2-Clause y MIT | Mapa |
| Cuantías retributivas 2026 de la SEPG (Ministerio de Hacienda, RDL 14/2025) | Ley 37/2007: reutilización citando la fuente | Sueldos: sueldo, pagas extra y CD |
| Taules retributives 2026 y [RLT del personal funcionari](https://analisi.transparenciacatalunya.cat/resource/cywt-i78c.csv) de la Generalitat | Llicència oberta d'ús d'informació – Catalunya | Sueldos: CE de referencia, VI Conveni, cruce por código de puesto y rangos de estimación |
| Bases de cada convocatoria (BOP, DOGC, BOE, tablones) | Documentos oficiales (art. 13 LPI) | Sueldos: solo cifras y un fragmento breve, con enlace |

La base de datos de sueldos derivada se publica con CC BY 4.0, citando esas fuentes
([`site/data/sueldos/LICENCIA.md`](site/data/sueldos/LICENCIA.md)).

La web muestra la atribución del CIDO con la fecha de la última actualización, la de los municipios y
la de OpenStreetMap, en el mapa, al pie de la lista y en «Acerca de».

## Base de datos de sueldos

`scripts/build_sueldos.py` (solo biblioteca estándar y `pdftotext`) estima el **bruto anual a jornada
completa, sin trienios** de cada convocatoria y lo publica en `site/data/sueldos.json` (lo que leerá
la web), `site/data/sueldos-tablas.json` (referencias por subgrupo, nivel, cuerpo, departamento y
ente) y un CSV por tabla en `site/data/sueldos/`. La lógica pura (tablas, cálculo, extractor) está
en `scripts/sueldos_lib.py`.

```sh
python3 scripts/fetch_plazas.py                      # convocatorias y documentos de bases
python3 scripts/build_sueldos.py --limite 30         # descarga como mucho 30 bases nuevas
python3 scripts/build_sueldos.py --sin-red           # solo caché y copias locales
python3 scripts/build_sueldos.py --presupuesto-min 20
python3 scripts/build_sueldos.py --solo-sqlite       # site/data/sueldos.sqlite desde los CSV
```

- **Cálculo:** sueldo (12 mensualidades) + 2 pagas extra + CD × 14/12 + CE anual (en 14 pagas).
  No incluye trienios (se publica el importe anual de cada trienio por subgrupo en `meta`),
  productividad, pluses ni complementos personales.
- **`tipo` de cada cifra**, de más a menos fiable (siempre con `fuente_url`):
  `bases` (las bases dan el bruto anual, o el CD y el CE), `rpt` (el código de puesto de la ficha
  coincide con un único puesto de la RLT de la Generalitat, con el mismo subgrupo y CD), `tabla`
  (las bases solo dan el CD: rango de CE 0 al p90 de la taula general, con el aviso «CE no
  publicado»; o laborales del VI Conveni identificados sin ambigüedad) y `estimacion` (solo se conoce
  el subgrupo: p10–p50 de los puestos de administración general de la RLT; grupo «A» sin precisar:
  A2 p10 – A1 p50 con aviso). Sin grupo, no hay cifra.
- **Ámbito de las tablas:** convocatorias del Estado con las tablas de la SEPG; el resto con las de la
  Generalitat. En 2026 sueldo, pagas extra y CD coinciden al céntimo; cada ente local fija su propio
  CE, que solo se usa si viene en las bases.
- **Extractor de bases:** expresiones regulares sobre `pdftotext -layout` con ventana por la
  denominación del puesto o por bloque del subgrupo cuando el anuncio trae varias plazas, descarte de
  tasas y cuotas, brutos entre 8.000 y 150.000 €, CD entre 1 y 30 y periodicidad del CE inferida y
  marcada. Si quedan varios importes, no se publica como `bases` («varios importes en las bases»).
  Se evalúa en los tests con 72 bases etiquetadas a mano.
- **Descarga cortés:** agente `plazas-publicas-cat/1.0 (datos abiertos)`, al menos 1 s entre peticiones
  al mismo servidor, reintentos con espera creciente, respeta 429/503 y corta a 30 MB.
- **Caché:** `data-src/cache/bases-extraido.json` (versionado) guarda por convocatoria el documento
  usado, su sha256, la versión del extractor, los valores extraídos y un fragmento de ≤300 caracteres,
  nunca el PDF. Así cada día solo se descargan las bases nuevas y el resultado es reproducible sin
  red. Los PDF van a `.cache/bases/` (no versionado: pesan cientos de MB y son documentos de
  terceros); si cambia la versión del extractor se reextraen desde ahí o, si faltan, se vuelven a
  descargar.
- **Guardarraíl:** si falta la tabla general del año o una cifra clave, o si las convocatorias con
  `tipo` `bases` o `rpt` caen más de un 50 %, termina con error y no sobrescribe nada publicado.
  Si se agota el presupuesto (`--limite`, `--presupuesto-min`) termina bien y marca `parcial` en
  `meta`; las bases pendientes se procesan en ejecuciones posteriores.
- **Año nuevo sin tablas:** mientras no se publiquen las tablas de 2027 se siguen usando las de 2026,
  con la etiqueta «tablas 2026» y un aviso en `meta` (no se recalcula nada por estimación).
- Por ahora se ejecuta a mano; falta integrarlo en el workflow diario.
- **Fase 2 (fuera de alcance):** RPT municipales y de diputaciones (Diputació de Barcelona, Reus,
  Sabadell, Santa Coloma…), convenio SISCAT, IV Convenio Único de la AGE, tablas de universidades y
  cruce ATRI ↔ RLT por denominación.

## Actualización diaria y despliegue

- `.github/workflows/actualizar.yml` se ejecuta **cada día** (`17 5 * * *` UTC) y también a mano
  (`workflow_dispatch`). Tiene dos jobs:
  1. `actualizar` (único con `contents: write`): pasa los tests, ejecuta el script y hace commit de
     `site/data/` solo si hay cambios, con la identidad `Plazas públicas`.
  2. `desplegar` (único con `pages: write` e `id-token: write`, entorno `github-pages`): publica
     `site/` en GitHub Pages si hubo cambios o si se lanzó a mano.
- **Por qué el despliegue va en el mismo workflow:** un commit hecho con el `GITHUB_TOKEN` del propio
  workflow no dispara otros workflows por `push` (GitHub lo impide para evitar bucles). Si el
  despliegue dependiera solo de `pages.yml`, los datos nuevos se quedarían sin publicar.
- `.github/workflows/pages.yml` despliega `site/` en cada push a `main` hecho por una persona
  (cambios de código o de documentación), después de pasar las dos baterías de tests.
- Permisos de nivel workflow: solo `contents: read`. Cada job declara los mínimos que necesita.
- Las acciones oficiales van fijadas por SHA de commit (con la versión en un comentario) y los
  checkouts de los jobs que no hacen push usan `persist-credentials: false`.
- Guardarraíl: si la fuente devuelve 0 convocatorias, cae más de un 50 % respecto al JSON anterior o
  la respuesta es incoherente, el script termina con error y **no** sobrescribe los datos buenos.
- `meta.json` guarda `generado` (último cambio de los datos) y `comprobado` (última ejecución
  correcta). Sin novedades, `comprobado` solo se refresca cada ~2 días, de modo que un día sin
  cambios no genera commit. La web avisa si la última comprobación correcta tiene más de 4 días y
  oculta en el navegador las convocatorias cuyo plazo ya terminó.

Para publicarlo: en la configuración del repositorio, *Pages → Build and deployment → Source:
GitHub Actions*. Todas las rutas de la web son relativas, así que funciona en cualquier subcarpeta.

## Ejecución local

```sh
python3 scripts/fetch_plazas.py      # opcional: descarga los datos de hoy
python3 -m http.server -d site       # y abre http://localhost:8000
```

## Tests

Sin instalar nada:

```sh
python3 -m unittest discover -s tests   # scripts, normalización, sueldos, guardarraíles y workflows
node --test tests/                      # lógica de la web (filtros, URL, mapa, fechas) y comprobaciones estáticas
```

La lógica de la web está separada en módulos puros (`site/js/*.js`) para poder probarla con
`node:test`; `site/app.js` solo conecta esa lógica con el DOM y Leaflet.

## Privacidad

- El hogar se guarda **solo en el navegador** (`localStorage`) y nunca va en la URL: compartir un
  enlace con filtros no revela dónde vive nadie.
- Con «Usar mi ubicación» se guarda un punto redondeado a 3 decimales (unos 100 m).
- Sin cookies, analítica, rastreadores ni fuentes externas (se usan las fuentes del sistema). Lo único
  que se pide a terceros son las teselas de OpenStreetMap.

## Licencia

Código bajo licencia [MIT](LICENSE). Los datos conservan la licencia de su fuente (ver la tabla).
