# Esquema de los datos publicados

Los ficheros de `site/data/` los genera `scripts/fetch_plazas.py` a diario. La web solo lee estos
ficheros estáticos: nunca llama al CIDO desde el navegador (el CIDO no admite CORS).

## `plazas.json`

```json
{"esquema":1,"plazas":[
{"b":true,"ci":"081672","co":"Vallès Occidental",...},
...
]}
```

- Una convocatoria por línea, ordenadas por id numérico del CIDO, claves ordenadas. Mismo input,
  mismo output: no hay marcas de tiempo por registro.
- Se usan **claves cortas** para que el fichero pese menos (con nombres largos superaba los 2 MB).
- **Los valores nulos y los booleanos falsos se omiten**: una clave ausente significa `null` (o
  `false` en `b` y `cat`).
- Solo se publican convocatorias vigentes (estado «Termini obert» o «Pendent de termini») con
  `fin` igual o posterior a la fecha de generación. La web, además, oculta las que caducan después.

| Clave | Campo | Tipo | Origen en el CIDO / notas |
|---|---|---|---|
| `id` | id | texto | `"cido-" + data.id` |
| `t` | titulo | texto | `titol` (en catalán, tal cual) |
| `e` | ente | texto | `institucioDesenvolupat` |
| `te` | tipo_ente | código | Heurística por `ambit` y nombre del ente (`tipo_ente()` del script): `ayuntamiento`, `consell_comarcal`, `diputacion`, `generalitat`, `estado`, `universidad`, `otros` |
| `m` | municipio | texto | Nombre oficial del Nomenclàtor del municipio de la sede (solo si está en Cataluña o se ubicó por heurística) |
| `ci` | codi_idescat | texto | Código IDESCAT de 6 dígitos |
| `co` | comarca | texto | Del dataset de municipios |
| `pr` | provincia | texto | Barcelona, Girona, Lleida o Tarragona |
| `sm` | sede_ente_municipio | texto | `institucions.municipi` crudo (puede ser «Madrid») |
| `cat` | en_cataluna | bool | La provincia de la sede es catalana |
| `la` | lat | número | Latitud del punto (6 decimales) |
| `lo` | lon | número | Longitud del punto |
| `go` | geo_origen | código | `sede_ente`, `centroide_municipio`, `toponimo_titulo`, `nombre_ente`, `estatal_sin_ubicacion`, `cataluna_sin_municipio`, `sin_ubicacion` |
| `g` | grupo | código | `A1`, `A2`, `B`, `C1`, `C2`, `AP`, `A` (A1 o A2 sin precisar); ausente = sin especificar |
| `v` | vinculo | código | `funcionario_carrera`, `funcionario_interino`, `laboral` (el CIDO dice «Laboral»), `laboral_temporal`, `interino_temporal`, `estatutario_fijo`, `estatutario_temporal`, `alta_direccion` |
| `b` | bolsa | bool | `borsaTreball`: indicador independiente del vínculo |
| `ac` | acceso | código | `concurso`, `concurso_oposicion`, `oposicion`, `libre_designacion` |
| `n` | num_plazas | entero | `numPlaces`; el 0 del CIDO («bolsa / sin número») se publica como ausente |
| `es` | estado | código | `abierta` (idEstat 3) o `pendiente` (idEstat 2) |
| `fp` | fecha_publicacion | fecha | Primera publicación de una fase «Convocatòria» |
| `fu` | fecha_ultima_publicacion | fecha | `maxDataPublicacioDocument` (orden «Más recientes») |
| `ip` | inicio_plazo | fecha | `dataInici` |
| `fin` | fin_plazo | fecha | `dataFinalitzacio` |
| `hf` | hora_fin_plazo | texto | `horaFinalitzacio` |
| `op` | observaciones_plazo | texto | `observacionsTermini` (p. ej. «20 dies hàbils des de…») |
| `ti` | titulacion | texto | `titulacioRequerida` |
| `rq` | requisitos | texto | `altresRequisits` |
| `u` | enlace_cido | URL | `urlCido`: enlace oficial principal |
| `uc` | enlace_convocatoria | URL | `urlHtml`/`urlPdf` del último anuncio de fase «Convocatòria» |
| `bc` | boletin_convocatoria | texto | Boletín de ese anuncio (BOE, DOGC, BOPB, TA…) |
| `ut` | enlace_tramite | URL | `accesTramit` |
| `w` | web_ente | URL | `urlWeb` |
| `ex` | expediente | texto | `expedient` |

No hay campo de sueldo: el CIDO no lo publica. Los sueldos van aparte, en `sueldos.json`, con la
misma clave `cido-<id>`.

## `municipios.json`

```json
{"campos":["codi_idescat","nombre","comarca","provincia","lat","lon"],"fuente":"…","municipios":[
["080018","Abrera","Baix Llobregat","Barcelona",41.516171,1.902602],
…]}
```

947 municipios (punto central del cap de municipi), ordenados por nombre normalizado. Se generan
a partir de `docs-entrada/municipios-cat.json`.

## `meta.json`

`generado` (ISO 8601, UTC: último cambio de los datos), `comprobado` (ISO 8601, UTC: última
ejecución correcta del job), `actualizacion` («diaria»), `n_registros`, `n_ubicados`,
`n_sin_ubicacion`, `n_abiertas`, `n_pendientes`, `geo_origen` (recuento por origen), `fuentes`
(nombre, URL, licencia) y `esquema`.

**Decisión sobre `generado` y `comprobado`:** si la descarga diaria da exactamente lo mismo, se
conserva `generado`. `comprobado` se refresca en cada ejecución con cambios y, sin cambios, solo
cuando tiene 47 horas o más: así un día sin novedades no genera commit ni despliegue y, aun así, la
web (que mide la antigüedad con `comprobado`, o con `generado` en un `meta.json` antiguo) solo
avisa cuando la actualización lleva más de 4 días sin terminar bien.

## `sueldos.json`

```json
{"meta":{"anio_tablas":2026,"etiqueta_tablas":"tablas 2026","fecha_datos":"2026-12-29",…},"p":{
"cido-22728729":{"desglose":{"cd":5341.98,"ce":7071.24,"extras":1485.5,"sueldo":8994.96},"fuente_url":"https://analisi.transparenciacatalunya.cat/resource/cywt-i78c.csv?codi=0006267","max":22893.68,"min":22893.68,"tipo":"rpt"},
…}}
```

- Clave: el mismo id que `plazas.json` (`cido-<id>`). Una convocatoria por línea, ordenadas por id.
  Solo los funcionarios sin grupo preciso se quedan sin entrada («sin grupo»).
- `min`, `max`: € brutos anuales sin trienios, tablas 2026 (`min` = `max` si es una cifra cerrada;
  dos cifras si las bases dan dos jornadas). `null` en `sin_dato`; `max` = `null` si `incompleto`.
- `tipo`: `bases` | `rpt` | `tabla` | `estimacion` | `sin_dato` (ver el README).
  - `estimacion` solo para vínculo funcionario (carrera o interino) de Generalitat, ayuntamientos,
    consells comarcals y diputaciones; la referencia son los funcionarios de administración general
    de la Generalitat (aviso «referencia: Generalitat…»).
  - `sin_dato` («Sueldo no publicado»): laborales, estatutarios, alta dirección, Estado, universidades
    y otros entes sin cifra en las bases, y bases con varios importes sin asignación clara al puesto
    («Varios importes: consulta las bases»). También el personal laboral de ayuntamientos, consells
    y diputaciones sin importe en las bases, aunque den el CD (no se le supone el sueldo de
    funcionario), y las bases de jornada parcial con CE, que no se suma a sueldo y CD de jornada
    completa. Sin cifra: `fuente_url` lleva a las bases o, si no hay, a la ficha del CIDO. No cuenta
    como «con sueldo».
- `incompleto` (opcional, `true`): las bases solo dan el CD (o un CE sin periodicidad). `min` es el
  sueldo sin CE («Desde X € + complemento específico no publicado»); no hay máximo oficial. Filtros
  y orden deben usar `min` y avisar del flag.
- `extraccion_dudosa` (opcional, `true`, solo en `bases`): la precisión medida fuera de muestra del
  extractor no llega al 90 % en CE o bruto («extraído automáticamente, compruébalo en las bases»).
- `desglose` (opcional): `sueldo`, `extras` (2 pagas), `cd` (CD × 14/12), `ce` (anual; `null` si no
  se publica), `ce_puntos` (el CE de las bases viene en puntos: no se convierte a euros; aviso «CE en
  puntos, no convertido»), `ce_referencia_p90` (solo referencia, no es cifra oficial del puesto), `jornada`
  (jornada parcial: «50 %», «20 h/setmana»…), o `sueldo` y `complemento_grupo` para el VI Conveni.
- Jornada parcial: si consta, `desglose.jornada` y un aviso; si la cifra sale de las tablas, el aviso
  dice que es a jornada completa. La web la muestra junto a la cifra y, al ordenar por sueldo, pone
  las de jornada parcial detrás de las de jornada completa y lo dice junto al contador (no se mezclan
  en silencio).
- Cómo lo lee la web (`site/js/sueldos.js`, `infoSueldo`): solo acepta los cinco `tipo`, importes
  numéricos finitos entre 0 y 1.000.000 con `min ≤ max`, `fuente_url` http(s), avisos de texto
  (máx. 10, 300 caracteres) y los campos conocidos del desglose; una entrada que no cumple se trata
  como «Sin sueldo calculable». Una clave que no esté en `plazas.json` se ignora (por ejemplo, si
  `sueldos.json` va un día por detrás).
- `fuente_url`: siempre `http(s)`, la más específica (bases > fila de la RLT > tabla).
- `avisos` (opcional): «CE no publicado», «CE en puntos, no convertido», «Varios importes: consulta las bases», «periodicidad del CE
  no consta…», «grupo sin precisar», «dos jornadas: se muestran las dos cifras», «jornada parcial…»…
- `meta`: `anio_tablas`, `fecha_tablas`, `etiqueta_tablas`, `aviso_tablas` (si el año de los datos
  no tiene tablas aún), `fecha_datos` (de `meta.json`), `fuentes`, `licencia`, `conteo_por_tipo`
  (incluye `sin_dato` y `sin_sueldo` = sin grupo), `n_convocatorias`, `n_con_sueldo` (con cifra),
  `n_sin_dato`, `parcial` (quedan bases sin procesar o con descarga fallida pendiente de reintento),
  `rlt`, `cruce_rpt` (convocatorias de la Generalitat, con bases, con código de lloc, con cruce único
  en la RLT y aceptadas; solo por código, nunca por nombre), `medicion_extractor` (precisión y recall
  fuera de muestra, ver `data-src/medicion-extractor.json`), `extraccion_dudosa`, `trienio_anual` por
  subgrupo, `extractor` (versión) y `nota`. Sin marcas de tiempo de ejecución: mismas entradas,
  mismos bytes.

## `sueldos-tablas.json`

Lo lee solo la página `sueldos.html` (carga perezosa: la portada no lo pide). Referencias para
consultar sueldos sin convocatoria concreta; cada fila lleva `fuente_url` (salvo los entes sin
ninguna cifra):
`subgrupos` (sueldo, extras, trienio anual, rangos p10–p50–p90 de la RLT), `niveles_cd` (1–30),
`taula_general` (subgrupo, nivel, CE anual y bruto de la Generalitat), `laborales_vi_conveni`,
`mossos`, `cuerpos_rlt` y `departamentos_rlt` (n.º de puestos, CD mínimo y máximo, bruto
p10–p50–p90; grupos con 5 puestos o más) y `entes` (convocatorias, con sueldo, rango y tipos).

## `sueldos/*.csv`

Una tabla por fichero (UTF-8, punto decimal, fin de línea `\n`): `fuentes`, `tablas_generales`,
`niveles_cd`, `entes`, `puestos_rpt` (RLT de la Generalitat, códigos repetidos con valores distintos
descartados), `convocatorias_sueldo` y `bases_cache` (sin texto de los PDF). `ente_id` es el nombre
del ente normalizado (`plazas.json` no lleva el id de institución del CIDO); `bases_cache` usa
`(id_doc, id_cido)` como clave porque un mismo documento puede servir a varias convocatorias.
`convocatorias_sueldo` admite `bruto_min_eur`/`bruto_max_eur` vacíos (solo `sin_dato`, o el máximo
si `incompleto` = 1) y lleva las columnas `incompleto` y `extraccion_dudosa` (0/1).
`python3 scripts/build_sueldos.py --solo-sqlite` crea `site/data/sueldos.sqlite` (no versionada)
con las mismas tablas, claves y restricciones.

## `data-src/medicion-extractor.json` y `data-src/tablas/gencat_laborals_vi_conveni_entes.csv`

- `medicion-extractor.json`: precisión y recall del extractor (CD, CE, bruto) sobre el holdout
  etiquetado a mano (`tests/fixtures/sueldos/etiquetas-holdout.csv`). Lo rehace `build_sueldos.py`
  (o `scripts/medir_extractor.py`) solo cuando todo el holdout evaluable sigue en la caché con la
  versión actual del extractor; si no, se conserva la última medición.
- `gencat_laborals_vi_conveni_entes.csv`: lista explícita (nombre exacto del ente) de los entes en
  cuyo personal laboral se aplica la tabla del VI Conveni. Solo departamentos; organismos, empresas
  públicas y fundaciones no se presuponen. `build_sueldos.py` avisa de departamentos nuevos que no
  estén en la lista.

## `data-src/cido-documentos.json` (interno)

Lo escribe `fetch_plazas.py`: por convocatoria, hasta tres documentos candidatos a bases
(«Bases específiques» > «Bases» > «Convocatòria»/«Anunci de referència», el más reciente primero),
con `id_doc`, `fase`, `fecha` y enlaces `pdf`/`html` solo `http(s)`. No lo usa la web.
