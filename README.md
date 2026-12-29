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

La web muestra la atribución del CIDO con la fecha de la última actualización, la de los municipios y
la de OpenStreetMap, en el mapa, al pie de la lista y en «Acerca de».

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
python3 -m unittest discover -s tests   # script, normalización, guardarraíl y workflows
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
