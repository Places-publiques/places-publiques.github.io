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

No hay campo de sueldo: el CIDO no lo publica.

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
