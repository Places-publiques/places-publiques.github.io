# DATA-SPEC · Plazas públicas de Cataluña (fuente CIDO)

**Medido el 29/12/2026, ~08:10 CET**, con llamadas reales (curl + Python stdlib). Cada cifra lleva marca:
**[M]** = medido · **[D]** = dicho por la documentación oficial · **[I]** = inferencia/heurística mía.

---

## 0. Resumen

| Concepto | Valor |
|---|---|
| Convocatorias vigentes hoy (plazo abierto + pendiente de plazo) | **1.649** [M] = 1.441 abiertas + 208 pendientes |
| Peticiones HTTP necesarias | **1** (limit 2000, con `include=institucio,documents`), 10,6 MB, 1,1–2,7 s [M] |
| Ubicables en el mapa | **1.528 / 1.649 = 92,7 %** [M]; el 92,0 % con coordenada oficial del CIDO y el 0,7 % con heurística |
| Sin ubicar | 121 (7,3 %) [M]: 119 convocatorias **estatales** con sede en Madrid o sin sede, 1 «Catalunya» genérica y 1 fundación privada |
| Cruce con el dataset de municipios | 1.518 / 1.518 registros con sede en Cataluña (100 %) [M] |
| Sueldo | **No lo publica el CIDO** (0 % de registros; 0 menciones a €/retribució en título u observaciones) [M]. No hay que poner filtro de sueldo |
| CORS | **El CIDO no envía `Access-Control-Allow-Origin` y responde 405 a OPTIONS** [M]. Solo se puede llamar desde el GitHub Action, no desde el navegador |
| Fuente complementaria | ATRI (ofertas temporales de la Generalitat): 308 vigentes, **99 no están todavía en el CIDO** (6 % sobre el total) [M]. Recomendable como fase 2, no imprescindible (§6) |

---

## 1. Endpoints del CIDO

- **Base:** `https://api.diba.cat/dadesobertes/cido/v1/` [D][M]
- **Estándar:** JSON:API v1.0. `Content-Type: application/vnd.api+json;charset=utf-8` [D][M]
- **Autenticación:** ninguna [M]
- **Documentación:** https://dadesobertes.diba.cat/dades-obertes/documentacio-tecnica/api-cido · PDF: https://dadesobertes.diba.cat/sites/default/files/public/documentacio_api_cido.pdf

### 1.1 Parámetros (probados)

| Parámetro | Uso | Estado |
|---|---|---|
| `filter[campo]=v1,v2` | Igualdad. Si hay comas, es un OR | [D][M] |
| `filter[campo][OP]=v` | OP ∈ `EQ, NEQ, LIKE (%25 comodín), LT, LE, GT, GE`. Varios `filter` se combinan con AND | [D][M] (`dataFinalitzacio][GE]` funciona) |
| `filter={"OR":[...]}` | JSON avanzado | [D] |
| `page[limit]` | Por defecto 500, **máximo 2000**. Con 3000 → `400 "limit value 3000 is larger than the maximum allowed of 2000"` | [D][M] |
| `page[offset]` | Desplazamiento | [D][M] |
| `sort=campo` / `-campo` | Orden | [D][M] |
| `include=institucio,documents` | Documentos compuestos JSON:API: **trae ente y anuncios en la misma respuesta** (`included[]`). No sale en el PDF | [M] |
| `fields[oposicions]=a,b&fields[institucions]=c` | Sparse fieldsets: con `titol`+`municipi` el JSON baja de 10,6 MB a 0,86 MB. No sale en el PDF | [M] |
| `meta.totalResourceCount` | Total de registros del filtro | [M] |
| `links.next` | Falta en la última página: sirve como condición de parada | [M] |

### 1.2 Estados (`idEstat`) y volumen de hoy [M]

| idEstat | Estado | Registros hoy | ¿Mostrar? |
|---|---|---|---|
| 1 | Pendent de convocatòria (OEP / previstas) | 6.690 (2.558 con algún anuncio en los últimos 12 meses; 942 en los últimos 6) | Opcional, como filtro aparte («previstas»). Hay muchas OEP antiguas que nunca se cierran, así que conviene recortar por `maxDataPublicacioDocument >= hoy-12 meses` [I] |
| **2** | **Pendent de termini** | **208** | Sí |
| **3** | **Termini obert** | **1.441** | Sí |
| 4 | Termini tancat | 37.058 | No |
| 5 | Procés no vigent | 131.663 | No |
| 6 | Resolt | 95.378 | No |
| — | Total en la base | 272.438 | — |

Comprobación: con `idEstat=2,3`, **0** registros tienen `dataFinalitzacio < hoy` [M]. El CIDO mantiene el estado al día y no hace falta filtrar más por fecha.

### 1.3 Llamada recomendada (probada)

```bash
curl -s -g -o cido.json \
  "https://api.diba.cat/dadesobertes/cido/v1/oposicions?filter[idEstat]=2,3&page[limit]=2000&include=institucio,documents&sort=-maxDataPublicacioDocument"
# → HTTP 200 · 10,6 MB · 1,1–2,7 s
jq '.meta.totalResourceCount, (.data|length), ([.included[].type]|group_by(.)|map({(.[0]):length}))' cido.json
# → 1649 · 1649 · [{"institucions":368},{"oposicions-documents":3695}]
```

Respuesta resumida (registro real, recortado):

```json
{"data":[{"id":"16716582","type":"oposicions",
  "attributes":{"institucioDesenvolupat":"Ajuntament de Polinyà","latitud":41.55746,"longitud":2.156196,
   "idAmbit":5,"ambit":"Municipis província de Barcelona i ens adscrits",
   "titol":"1 plaça de Tècnic auxiliar d'informàtica","borsaTreball":true,"expedient":"5447/2026",
   "dataInici":null,"dataFinalitzacio":"2027-01-26","idSistemaSeleccio":4,
   "sistemaSeleccio":"Concurs oposició o valoració de mèrits i prova","idTipusPersonal":5,"tipusPersonal":"Funcionari",
   "idGrupTitulacio":3,"grupTitulacio":"C1 - Batxillerat, FP 2n grau, cicles formatius grau superior",
   "numPlaces":1,"idEstat":3,"estat":"Termini obert","urlCido":"https://cido.diba.cat/oposicions/16716582",
   "maxDataPublicacioDocument":"2026-12-28"},
  "relationships":{"institucio":{"data":{"id":"8167","type":"institucions"}},
                   "documents":{"data":[{"id":"74238","type":"oposicions-documents"}, "..."]}}}],
 "included":[{"id":"8167","type":"institucions","attributes":{"municipi":"Polinyà","comarca":"Vallès Occidental",
   "provincia":"Barcelona","soc":81672,"codiIne":816720002,"latitud":41.55746,"longitud":2.156196}},
  {"id":"...","type":"oposicions-documents","attributes":{"dataPublicacio":"2026-12-24","butlleti":"BOE",
   "fase":"Convocatòria","urlHtml":"https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-27075"}}],
 "meta":{"totalResourceCount":1649}}
```

### 1.4 Paginación a prueba de crecimiento

Hoy cabe en una página (1.649 < 2.000). Aun así, el script debe **recorrer con `links.next` hasta que falte** y ordenar por `sort=id` (orden estable). Comprobado: `limit=1000&offset=1000&sort=id` devuelve 649 registros con `next:null` [M]. Si `data.length != meta.totalResourceCount` al terminar, que el job **falle sin hacer commit** [I].

### 1.5 Otros endpoints útiles

- `/oposicions/{id}` · `/oposicions/{id}/institucio` · `/oposicions/{id}/documents` · `/oposicions/{id}/institucions-vinculades` (cadena jerárquica, p. ej. Diputació → Organismo) [D][M]
- `/institucions?filter[codiComarca]=…` (7.794 entes, 6.417 activos) [M]
- Enlace a la ficha pública: `https://cido.diba.cat/oposicions/{id}` (301 a la URL canónica) [M]

---

## 2. Campos: fuente → normalizado

Cobertura **medida sobre los 1.649 registros vigentes** (no solo sobre la muestra). «Dato» = valor del CIDO sin interpretar o con un mapeo 1:1 de códigos. «Heurística» = inferencia.

| Campo normalizado | Origen CIDO | % con valor | Tipo | Cómo se obtiene |
|---|---|---|---|---|
| `id` | `"cido-"+data.id` | 100 | dato | |
| `titulo` | `titol` | 100 | dato | |
| `ente` | `institucioDesenvolupat` | 100 | dato | |
| `tipo_ente` | `ambit` + nombre del ente | 100 | **heurística** | Reglas, por orden: `ambit` empieza por «Cossos…», el nombre empieza por «Ministerio», contiene «, SME» o «Banco de España» → `estado`; empieza por «Universitat» → `universidad`; «Diputació…» / ámbito Diputacions → `diputacion`; «Consell Comarcal», «Conselh Generau» / ámbito Consells → `consell_comarcal`; «Ajuntament…» / ámbito «Municipis…» → `ayuntamiento`; ámbito «Administració autonòmica», «Generalitat…» o «CatSalut» → `generalitat`; el resto → `otros`. Resultado: ayuntamiento 578, generalitat 377, otros 326 (hospitales, consorcios sanitarios, institutos de investigación, AMB…), estado 141, universidad 129, consell 75, diputación 23 [M]. **No se debe usar `idAmbit` numérico:** los ids reales (4, 5, 6, 7, 8, 10, 71, 72, 93, 112) no coinciden con el PDF; el texto `ambit` sí [M] |
| `municipio`, `codi_idescat`, `comarca`, `provincia` | `included.institucions` (`soc`, `municipi`) cruzado con el dataset de municipios (§3) | 92,7 | dato (cruce) | Se rellenan solo si la sede está en Cataluña; si no, `null`. Con el nombre oficial del Nomenclàtor, no la grafía del CIDO |
| `sede_ente_municipio` | `institucions.municipi` | 99,2 | dato | Valor crudo (incluye «Madrid») |
| `en_cataluna` | `institucions.provincia ∈ {Barcelona, Girona, Lleida, Tarragona}` | 100 | dato | |
| `lat`, `lon` | `oposicions.latitud/longitud` (= sede del ente) → reserva: centroide municipal | 92,7 | dato (92,0) + heurística (0,7) | Ver `geo_origen` |
| `geo_origen` | — | 100 | — | `sede_ente` 1.517 · `toponimo_titulo` 9 · `centroide_municipio` 1 · `nombre_ente` 1 · `estatal_sin_ubicacion` 119 · `cataluna_sin_municipio` 1 · `sin_ubicacion` 1 [M] |
| `grupo` | `idGrupTitulacio` | 97,9 | dato (mapeo) | 1→A1, 2→A2, 3→C1, 4→C2, 5→AP, 7→**«A» (A1 o A2, sin precisar)**, 8→B, 6→null (sin especificar). Reserva: regex `\b(A1\|A2\|C1\|C2)\b` sobre el título (hoy no recupera ninguno de los 34 nulos) [M]. Reparto: A1 687, A2 293, C1 232, C2 213, A 96, AP 89, B 5, null 34 |
| `vinculo` | `idTipusPersonal` | 99,0 | dato (mapeo) + 1 heurística | 5 Funcionari→`funcionario_carrera` · 12→`funcionario_interino` · **10 «Laboral»→`laboral_fijo` [I: el CIDO no dice «fijo», pero lo distingue de 8 «Laboral temporal»]** · 8→`laboral_temporal` · 13 «Interí o temporal»→`interino_temporal` · 2→`estatutario_fijo` · 3→`estatutario_temporal` · 6229878→`alta_direccion` |
| `bolsa` | `borsaTreball` | 100 | dato | true en 720 (44 %). Es un **flag independiente** del vínculo: una bolsa puede ser de interinos o de laborales |
| `acceso` | `idSistemaSeleccio` | 98,7 | dato (mapeo) | 2→`concurso` (922) · 4→`concurso_oposicion` (541) · 6→`oposicion` (153) · 15541162→`libre_designacion` (12) · null 21. «Bolsa» no es un sistema de acceso en el CIDO: el filtro «bolsa» debe usar `bolsa` |
| `num_plazas` | `numPlaces` (no figura en el PDF) | 74,8 (>0) | dato | `0` significa «bolsa / sin número» y se convierte en `null`. **Ojo:** 6.781 plazas en total, de las que 4.771 (70 %) son de convocatorias estatales (p. ej. 1.012 del Cuerpo administrativo de la Seguridad Social). Los totales deben mostrarse separados [M] |
| `estado` | `idEstat` | 100 | dato | 3→`abierta`, 2→`pendiente` (1→`prevista` si se activa) |
| `fecha_publicacion` | `min(documents.dataPublicacio)` de las fases que contienen «Convocatòria» | 99,9 | heurística ligera | Fecha de la primera publicación de la convocatoria |
| `fecha_ultima_publicacion` | `maxDataPublicacioDocument` | 100 | dato | Fecha del último anuncio de cualquier fase. Es el criterio de orden «más reciente» |
| `inicio_plazo` | `dataInici` | 34,1 | dato | |
| `fin_plazo` | `dataFinalitzacio` | 74,3 | dato | Abiertas sin fecha: 227/1.441 (15,8 %); pendientes sin fecha: 197/208 (lógico). Si falta, mostrar `observaciones_plazo` («20 dies hàbils des de…») y excluir el registro del filtro «termina antes de» [I] |
| `hora_fin_plazo` | `horaFinalitzacio` | 5,6 | dato | |
| `observaciones_plazo` | `observacionsTermini` | 39,6 | dato | |
| `titulacion` / `requisitos` | `titulacioRequerida` / `altresRequisits` | 98,4 / 80,1 | dato | Los requisitos incluyen el nivel de catalán, el carné, etc. |
| `enlace_cido` | `urlCido` | 100 | dato | **Enlace oficial principal** |
| `enlace_convocatoria` / `boletin_convocatoria` | `urlHtml` o `urlPdf` del último documento con fase «Convocatòria» | 99,9 | dato | Boletín: TA (tablón de anuncios) 885, DOGC 278, BOPB 184, BOE 160, BOPT 71, BOPL 40, BOPG 30 [M]. Los enlaces a tablones pueden caducar (el CIDO tiene los códigos «enllaç eliminat»). Por eso el enlace principal debe ser `enlace_cido` |
| `enlace_tramite` | `accesTramit` | 78,5 | dato | |
| `web_ente` | `urlWeb` | 93,3 | dato | |
| `expediente` | `expedient` | 70,3 | dato | Coincide con el `codi` de ATRI (§6) |
| `sueldo` | — | **0** | — | Siempre `null`. **No se debe inventar ni mostrar filtro** |

Implementación de referencia: `normalizar_prototipo.py` (solo stdlib, 2,7 s, ejecutado de principio a fin hoy). Es un prototipo para documentar el algoritmo, no el código de la web.

---

## 3. Ubicación (lat/lon)

### 3.1 Estrategia recomendada (medida)

1. **Coordenada de la sede del ente que da el propio CIDO** (`oposicions.latitud/longitud`): 99,2 % de registros. Solo se usa si la sede está en una provincia catalana: **1.517 registros (92,0 %)**, 339 puntos distintos, **0 fuera** del rectángulo de Cataluña [M].
2. **Centroide del municipio** (dataset ICGC, §3.2) cuando falta la coordenada pero hay municipio: 1 registro (Ajuntament de Vic – Xarxa de Serveis Urbans).
3. **Heurística de topónimo en el título** para ofertas estatales: «(Barcelona)», «(Girona)», «(Lleida)», «(Tarragona)» → capital de provincia. 9 registros (p. ej. «7 places de Tècnic de manteniment… (Barcelona)», ENAIRE). Con «(Catalunya)» → sin punto (1).
4. **Heurística del nombre del ente**: busca el nombre de municipio más largo (≥5 caracteres) contenido en el nombre del ente. 1 registro («Agrupació de Municipis de Capafonts i Mont-ral» → Capafonts).
5. **Sin ubicación: 121 (7,3 %)**:
   - 119 **estatales**: cuerpos de toda España (Defensa 82, Seguridad Social, carrera diplomática…), con sede en Madrid (112) o sin sede (ICEX 9, AEAT 2). **No deben pintarse en Madrid ni en Barcelona.** Propuesta de UI [I]: bloque/lista «Ámbito estatal (destino en toda España)» fuera del mapa, que el filtro de texto/grupo sí afecte, sin distancia y con contador propio.
   - 1 «Catalunya» genérica (TRAGSA) y 1 de Fundació La Caixa (becas doctorales; el CIDO la clasifica como «Altres entitats públiques»).

> **Advertencia que debe ir en la UI:** la coordenada es la de la **sede del ente convocante**, no la del puesto. Las de Generalitat, CatSalut o universidades caen sobre todo en Barcelona aunque el puesto esté en otro lugar. El ámbito territorial real puede venir en el título o en las bases [I].

**¿Hace falta «Generalitat central → capital» o «Estado → provincia»?** No como regla general [M]: el CIDO ya da la coordenada de la sede de cada departamento u organismo (p. ej. «CatSalut – Salut Sant Joan de Reus-Baix Camp» cae en Reus). La única regla de reserva necesaria es la del topónimo del punto 3.

### 3.2 Dataset de municipios (lista del «hogar» y reserva)

| | |
|---|---|
| Dataset | **Caps de municipi de Catalunya georeferenciats** (Dades obertes de Catalunya, id `wpyq-we8x`) |
| Autor | Institut Cartogràfic i Geològic de Catalunya (ICGC). Nombres: Nomenclàtor oficial. Códigos: IDESCAT (6 díg.) e INE (5 díg.). Coordenadas: Base municipal 1:5.000 v2.1 |
| URL (JSON, probada) | `https://analisi.transparenciacatalunya.cat/resource/wpyq-we8x.json?$limit=2000` |
| Ficha | https://analisi.transparenciacatalunya.cat/Sector-P-blic/Caps-de-municipi-de-Catalunya-georeferenciats/wpyq-we8x · también en datos.gob.es |
| Volumen | **947 municipios** (Barcelona 311, Lleida 231, Girona 221, Tarragona 184) y **43 comarcas**, Lluçanès incluido [M] |
| Actualización de la fuente | 27/11/2024 [M] |
| Licencia | Condiciones del portal Dades obertes de Catalunya = **Llicència oberta d'ús d'informació – Catalunya**: reutilización libre, incluso comercial, citando la fuente y la fecha de actualización y sin desnaturalizar el dato [D] |
| Punto | Punto central del **núcleo cabecera** (cap de municipi), no centroide del término. Mejor para «mi pueblo» |
| CORS | `Access-Control-Allow-Origin: *` [M] (aun así, conviene servirlo como fichero estático del repo) |

Entregado ya extraído en **`municipios-cat.json`** (947 registros, 187 KB): `codi_idescat, codi_ine, nombre, nombre_indexado, comarca, provincia, lat, lon`.

### 3.3 Cómo casar el CIDO con el dataset

1. **Por código (preferente):** `institucions.soc` = código IDESCAT de 6 dígitos sin el cero inicial (Polinyà `81672` → `081672`; Salou `439057`). Resuelve **1.497 / 1.518** [M]. Ojo: `codiIne` del CIDO tiene un formato propio de 9–10 dígitos (`816720002`) y viene en menos registros (76 %), así que no conviene usarlo.
2. **Por nombre normalizado (reserva):** quitar acentos (NFD), pasar a minúsculas, `l·l`→`ll`, `’`→`'`, quitar el artículo inicial (`el, la, els, les, lo, l', s'…`), la forma indexada («Masnou, el») y la forma entre paréntesis del CIDO («Hospitalet de Llobregat (L')») y colapsar la puntuación. Resuelve los 21 restantes. **Probado solo por nombre: 1.517 / 1.518**; el único fallo es «Palamós i Sant Joan», grafía del CIDO que no está en el Nomenclàtor 2024. El código lo resuelve [M]. Las 947 formas indexadas casan con su forma oficial y no hay claves duplicadas [M].
3. Para el buscador de hogar, indexar `nombre` y `nombre_indexado` con la misma normalización.

---

## 4. Licencias y atribución

| Fuente | Licencia | Atribución propuesta (pie del mapa o página «Acerca de») |
|---|---|---|
| CIDO (Diputació de Barcelona) | CC BY 4.0 según las condiciones de reutilización de la Diputació, salvo que se indique otra cosa [D: transparencia.diba.cat, condicions de reutilització 2024]. La ficha del dataset CIDO no se ha podido leer aparte; otros datasets del portal declaran CC BY o CC0 | «Datos de convocatorias: CIDO – Diputació de Barcelona (CC BY 4.0). Actualizado: AAAA-MM-DD». Enlazar a cido.diba.cat |
| Municipios ICGC / Generalitat | Llicència oberta d'ús d'informació – Catalunya | «Municipios: ICGC / Dades obertes de Catalunya (fuente actualizada el 27/11/2024)» |
| Teselas OpenStreetMap | ODbL. La política de teselas de tile.openstreetmap.org exige atribución visible y un uso moderado | «© OpenStreetMap contributors» con enlace a https://www.openstreetmap.org/copyright (Leaflet lo hace con `attribution`) |
| ATRI (si se añade) | Llicència oberta d'ús d'informació – Catalunya | «Ofertas temporales: Generalitat de Catalunya (ATRI), Dades obertes de Catalunya» |

Obligaciones comunes [D]: no alterar el contenido ni desnaturalizar el sentido, citar la fuente y la **fecha de la última actualización**. El JSON publicado debe llevar `generado` y `fuentes`. Los datos no contienen datos personales (son anuncios institucionales) [M].

---

## 5. Volumen y tamaño del JSON

- Bruto CIDO con `include`: 10,6 MB (sin compresión; el servidor responde `chunked`, sin gzip) [M].
- Normalizado completo (todos los campos de la tabla, 1.649 registros): **2,5 MB, 237 KB con gzip** [M]. GitHub Pages sirve con gzip. Si se quiere aligerar, quitar `requisitos`, `titulacion` y `observaciones_plazo` del índice o moverlos a un fichero aparte [I].
- `municipios-cat.json`: 187 KB [M].

---

## 6. ¿Hacen falta fuentes complementarias?

### 6.1 BOE / Estado: **no**
El CIDO ya incluye 141 convocatorias de tipo `estado` (160 con enlace a BOE) [M], con cuerpos estatales generales y organismos como ENAIRE, CSIC, Banco de España o TRAGSA. Añadir el BOE aparte duplicaría y obligaría a filtrar qué afecta a Cataluña. No compensa.

### 6.2 ATRI (ofertas temporales de la Generalitat): **opcional, fase 2**
- Dataset: «Ofertes de treball de caràcter temporal dels departaments de l'Administració de la Generalitat», id `qwjc-9xp7`, actualizado a diario (última vez el 29/12/2026 00:00) [M].
  URL: `https://analisi.transparenciacatalunya.cat/resource/qwjc-9xp7.json?$limit=5000` (CORS `*`).
- Campos: `departament, ambit_territorial, codi, categoria, descripcio_lloc, organisme, data_inici_publicacio, data_fi_publicacio, oferta.url` (PDF). Sin municipio: el ámbito es por veguería, del tipo «Comarques de Barcelona» o «Ponent».
- **Medido:** 308 ofertas, todas con `data_fi_publicacio ≥ hoy`. **209 (68 %) ya están en el CIDO**, con `codi` ATRI = `expedient` del CIDO (p. ej. `DSI182726`). **99 no están todavía**, y 88 de ellas se publicaron a partir del 21/12, es decir, el CIDO llega tarde unos días. Aportan **+6 % de registros**.
- Recomendación [I]: no es imprescindible para el MVP. Si se añade, deduplicar por `codi == expedient`, ubicar por `organisme` (sede) o por la capital de la veguería con `geo_origen="ambito_atri"`, y marcar `fuente="ATRI"`. Duración medida de la publicación: mediana de 13 días (mín. 1, máx. 62) [M], de modo que un cron semanal perdería parte de ellas. Si se integra, conviene un cron diario.

### 6.3 Otras
Universidades, hospitales y consorcios ya vienen en el CIDO (universidad 129; «otros» 326, la mayoría sanitarios o de investigación) [M]. No he medido la Bolsa docente de Educació ni la del ICS: son bolsas permanentes fuera del concepto de «convocatoria» [I].

---

## 7. Riesgos

| Riesgo | Evidencia | Mitigación |
|---|---|---|
| **CORS**: no se puede llamar al CIDO desde el navegador | Sin `Access-Control-Allow-Origin`, OPTIONS → 405, JSONP (`callback`) → 400 [M] | Todo pasa por el GitHub Action, que genera `data/plazas.json` estático. La web nunca llama al CIDO |
| Cambios de API sin aviso | Campos reales que no están en el PDF (`numPlaces`, `ods`, `include`, `fields`), ids de `idAmbit` distintos de los documentados, `altresRequisits` en lugar de `altresRequisitis` [M] | Validar en el script: HTTP 200, `meta.totalResourceCount` entre 300 y 5.000, presencia de `titol/idEstat/urlCido`, y n.º de registros normalizados = total. Si algo falla: **exit≠0 y no hacer commit** (se mantiene el JSON anterior). Mapear por los textos (`ambit`, `estat`) además de por los ids |
| Límite de ritmo | No hay cabeceras de rate limit ni documentación. Unas 25 peticiones durante la sesión (algunas de 10 MB), sin errores ni throttling [M] | 1 petición por semana (o 2 si hay paginación). User-Agent identificable, sin paralelismo y reintento con backoff (3×) |
| Tamaño | 10,6 MB en bruto en 1–3 s [M] | Aceptable. Con `fields[...]` se puede reducir si llega a hacer falta |
| Más de 2.000 vigentes en el futuro | Límite duro de 2000 por página [M] | Bucle con `links.next` y `sort=id` (§1.4) |
| Coordenada = sede, no puesto | §3.1 | Aviso en la UI y `geo_origen` visible en la ficha |
| Convocatorias estatales que inflan el número de plazas | 70 % de las plazas son estatales [M] | Contadores separados y bloque «ámbito estatal» |
| Enlaces a tablones que caducan | 885 convocatorias con enlace TA [M] | Enlace principal `urlCido` |
| Dataset de municipios desactualizado (2024) | «Palamós i Sant Joan» no figura [M] | Cruce por código `soc` primero. Tabla de alias pequeña si aparecen más |
| Retraso de catalogación del CIDO | ATRI: 99 ofertas recientes que aún no están [M] | Asumirlo y decirlo en la UI («fuente: CIDO; puede haber días de retraso») o integrar ATRI |
| Entidades privadas mezcladas | Fundació La Caixa como «Altres entitats públiques» [M] | Se mantiene tal como viene. Opcional: lista de exclusión |

---

## 8. Ficheros de esta carpeta

| Fichero | Contenido |
|---|---|
| `DATA-SPEC.md` | Este documento |
| `muestra-cido.json` | 41 registros reales normalizados, estratificados por tipo de ente, estado y origen de la ubicación (semilla 20261229), con metadatos de fuente |
| `municipios-cat.json` | 947 municipios con nombre oficial, forma indexada, comarca, provincia, lat y lon, más la atribución |
| `normalizar_prototipo.py` | Algoritmo de referencia (descarga, cruce y normalización, con métricas). Solo stdlib |
