# Plazas públicas · Cataluña — Diseño de interfaz (B · R0)

> Entrada para la implementación (tarjeta C). Si algo de aquí contradice `ENCARGO-COMUN.md`, manda el encargo común.
> Maqueta navegable: `mockup.html` (autocontenida, sin red). Capturas: `mockup-1440.png`, `mockup-390.png` y `estado-*.png`.

## 0. Tipo de pantalla y principios

Es una pantalla de **exploración**: buscar, filtrar y comparar en una lista y en un mapa. No lleva portada ni hero: la primera pantalla ya muestra las plazas.

1. **La lista es lo principal y el mapa la acompaña.** Quien no es técnico entiende antes una lista ordenada que un mapa con puntos. La lista también es accesible y funciona sin mapa. El mapa sirve para ubicar las plazas.
2. **Todo lo que esconde resultados se ve.** Cualquier restricción activa aparece como chip quitable encima del contador: texto, distancia, filtros recuperados del `localStorage` o de la URL, y «limitar a la zona del mapa» si se implementa. Esto corrige el fallo de la versión privada, donde un filtro guardado lo vaciaba todo sin que se notara.
3. **Siempre «N de M».** El contador cuenta **convocatorias**. La tarjeta habla de **plazas** (número de vacantes) para no mezclar las dos cosas.
4. **Nada personal por defecto.** No hay hogar inicial. El mapa arranca en Cataluña entera. El hogar vive solo en el navegador.
5. **Datos en catalán, interfaz en castellano.** Los títulos y los entes vienen del CIDO tal cual (en catalán). Etiquetas, filtros y mensajes van en castellano. Para el título se recomienda `lang="ca"` (ver §8).

---

## 1. Disposición

### Escritorio ancho (≥ 1280 px): tres columnas · captura `mockup-1440.png`

```
┌───────────────────────────────────────────────────────────────────────────────┐
│ Plazas públicas · Cataluña        Actualizado el 28 dic 2026 · Fuente · Acerca│ 52 px
├──────────────┬────────────────────┬───────────────────────────────────────────┤
│ FILTROS      │ [🔍 Buscar…      ] │                                           │
│ 300 px       │ [⌂ Tu hogar: X  Cambiar ✕]                                     │
│ (scroll      │ (chips activos ✕) Limpiar todo                                 │
│  propio)     │ 4 de 10 convocatorias      Orden [Más cerca▾]  MAPA (resto)   │
│              │ Distancias en línea recta desde X                              │
│              ├────────────────────┤   clusters · marcadores · hogar · radio   │
│              │ LISTA 440 px       │   popup de la plaza seleccionada          │
│              │ tarjetas (scroll)  │   leyenda (abajo dcha., sobre el mar)     │
│ [Limpiar todo]│                   │   atribución OSM/Leaflet                  │
└──────────────┴────────────────────┴───────────────────────────────────────────┘
```

- Grid CSS: `grid-template-columns: 300px 440px 1fr`, con las áreas `filters tools map / filters list map`. Cada columna tiene su propio scroll y la página no hace scroll.
- **Por qué filtros siempre visibles a esta anchura:** el público no busca filtros escondidos tras un botón. Con 1440 px sobra sitio y el usuario ve a la vez qué filtra y qué obtiene. Los resultados se actualizan al momento, sin botón «Aplicar».
- **Por qué lista a la izquierda y mapa a la derecha:** se lee de izquierda a derecha (busco, filtro, leo) y el mapa queda como contexto. Es el patrón de los portales inmobiliarios y de empleo, así que resulta familiar.

### Escritorio estrecho (1024–1279 px): dos columnas · captura `estado-1100-filtros.png`

- `420px 1fr` (lista | mapa). Los filtros pasan a un **panel que se abre encima de la lista**, de 420 px con sombra, mediante el botón «Filtros (n)» junto al contador. El panel tiene ✕ y un pie con «Limpiar todo» y «Ver N convocatorias», donde N se actualiza en vivo.
- El mapa sigue visible y se actualiza mientras se filtra.

### Móvil (< 1024 px; diseñado a 390 px): conmutador Lista/Mapa · capturas `mockup-390.png`, `estado-390-*.png`

```
┌──────────────────────────────┐
│ Plazas públicas · Cataluña  Act. 28 dic ⓘ │ 48 px
│ [🔍 Buscar puesto, ente…   ] │
│ [⌂ Tu hogar · Igualada  Cambiar ✕]        │
│ [ Lista | Mapa ]   [≡ Filtros 1]          │
│ (Hasta 60 km ✕) Limpiar todo  ← fila con scroll horizontal
│ 4 de 10 convocatorias   [Más cerca▾]      │
│ Distancias en línea recta desde Igualada  │
├──────────────────────────────┤
│ tarjetas… / o mapa a pantalla restante    │
└──────────────────────────────┘
```

- **Vista por defecto: Lista.** Carga antes, es accesible y es lo que el usuario quiere leer. «Mapa» ocupa el mismo hueco: las herramientas de arriba se quedan y el área de resultados cambia.
- **Filtros en hoja inferior** (88 dvh, asa arriba, fondo oscurecido, foco atrapado, Esc o ✕ para cerrar). El pie va fijo con «Limpiar todo» y «Ver N convocatorias». Los cambios se aplican al momento por debajo. El botón solo cierra la hoja y dice cuántas hay.
- **En el mapa móvil no hay popup.** Al tocar un marcador aparece una **tarjeta flotante** abajo (`estado-390-mapa.png`) con la tarjeta completa, «Ficha oficial» y «Cerrar». El mapa se desplaza para que el marcador quede **por encima** de la tarjeta. La leyenda queda arriba a la derecha (plegada) y el zoom arriba a la izquierda.
- En la cabecera móvil, «Acerca de» se reduce a un icono ⓘ con `aria-label` y la fecha se acorta a «Act. 28 dic».
- Recomendado en la web final: al hacer scroll hacia abajo en la lista, la barra de búsqueda y hogar se pliega y reaparece al subir. Así se gana alto sin perder el conmutador.

---

## 2. Flujo «Elegir mi hogar»

Captura del diálogo: `estado-390-hogar.png`. En escritorio es un popover anclado bajo el botón y en móvil una hoja inferior.

**Puntos de entrada** (todos abren el mismo diálogo):
1. El botón de la barra: «⌂ Elegir mi hogar · para ver distancias». Sin hogar elegido, es la única llamada a la acción secundaria visible.
2. El bloque «Distancia a tu hogar» del panel de filtros, que está **bloqueado** y explica por qué: «Elige tu hogar para filtrar por distancia y ordenar por cercanía» y un botón.
3. El botón ⌂ del control del mapa («Centrar en mi hogar»). Si no hay hogar, abre el diálogo.
4. «Más cerca» del selector de orden, que está deshabilitado hasta que haya hogar.

**Diálogo «¿Dónde vives?»**
- Subtítulo: «Lo usamos para centrar el mapa y calcular a qué distancia está cada plaza».
- **Escribe tu municipio**: un combobox ARIA con autocompletado **local** sobre `municipios.json`. Sin API, la búsqueda ignora acentos, apóstrofos y artículos («l'Hospitalet» = «hospitalet» = «L’Hospitalet»). Muestra hasta 6 sugerencias con la comarca en gris. Con ↑/↓ se mueve la opción activa (resaltada) y con Enter se elige.
- Bajo un separador «o bien», dos botones:
  - **Usar mi ubicación** (`navigator.geolocation`, `enableHighAccuracy:false`). Las coordenadas se **redondean a 3 decimales (≈100 m)** antes de guardarlas. La etiqueta es «Mi ubicación (aprox.)». Si el permiso se deniega o falla, se muestra un mensaje en línea en el diálogo: «No hemos podido obtener tu ubicación. Escribe tu municipio o toca el mapa». No se insiste.
  - **Tocar en el mapa**: el diálogo se cierra (y en móvil se pasa a la vista Mapa). El cursor cambia a cruz y aparece una píldora arriba: «Toca el mapa donde está tu hogar · [Cancelar]» (Esc también cancela). La etiqueta resultante es el **municipio más cercano** de la lista local, por ejemplo «Cerca de Manresa». Si el punto cae fuera de Cataluña se acepta igual, con la etiqueta «Punto elegido en el mapa».
- **Aviso de privacidad** fijo en el diálogo, con candado: «Se guarda **solo en este navegador** y no se envía a ningún sitio. Puedes quitarlo cuando quieras. Con "Usar mi ubicación" guardamos un punto aproximado (unos 100 m).»
- Elegir una sugerencia confirma al instante, sin botón «Guardar». Hay «Cancelar» y ✕.

**Al elegir el hogar**
1. Se guarda `localStorage["plazas.hogar"] = {name, lat, lon, src: "municipio"|"geo"|"mapa"}`. **Nunca** va en la URL compartible (ver §3.4).
2. El mapa **centra** con `flyTo`/`fitBounds` sobre el hogar. Si hay distancia máxima, ajusta el zoom al círculo. Si no, usa unos 60 km de radio. Con `prefers-reduced-motion` se usa `setView` sin animación.
3. Se pinta el **pin de hogar** (gota negra con casa, más etiqueta con el nombre) y, si hay distancia máxima, el **círculo de radio** discontinuo con su etiqueta «60 km».
4. Cada tarjeta y cada popup muestran la **distancia** a la derecha («41 km»; «< 1 km» si es el mismo municipio). Bajo el contador aparece una vez «Distancias en línea recta desde Igualada», en lugar de repetir «en línea recta» en cada tarjeta. El popup sí lo dice entero.
5. El orden cambia **automáticamente a «Más cerca»**, con un aviso: «Hogar: Igualada. Ordenado por cercanía. [Deshacer]» (5 s, `role=status`). Las plazas sin ubicación concreta («Varias comarcas») van al final con «Sin ubicación concreta» en lugar de km.
6. El bloque de distancia del panel se desbloquea: un deslizador de 5 a 155 km con paso de 5, cuyo último valor es «Sin límite» (por defecto), y atajos 10 · 25 · 50 · 100 km.

**Cambiar o borrar**
- La barra pasa a «⌂ Tu hogar · solo en este navegador / **Igualada** [Cambiar] [✕]». «Cambiar» reabre el diálogo. ✕ («Quitar hogar») borra la clave de `localStorage`, quita el pin, el círculo y las distancias, y devuelve el orden a «Cierra antes» si estaba en «Más cerca». Además quita el filtro de distancia (su chip desaparece) y muestra el aviso «Hogar quitado de este navegador. [Deshacer]».
- En móvil se oculta el texto «· solo en este navegador» de la barra por falta de sitio, pero el aviso sigue en el diálogo y en «Acerca de».

---

## 3. Panel de filtros

### 3.1 Orden y controles (de más a menos usado)

| # | Grupo | Control | Notas |
|---|---|---|---|
| 0 | **Texto libre** | Campo de búsqueda **fuera del panel**, arriba de la lista (`type=search`, ⌕) | Busca en título, ente, municipio y comarca, sin acentos. Retardo de 150 ms. |
| 1 | **Distancia a tu hogar** | Deslizador 5–155 km (155 = «Sin límite») + `<output>` «≤ 60 km» + atajos `10 · 25 · 50 · 100 km` | Bloqueado sin hogar (§2). `aria-valuetext="Hasta 60 kilómetros"`. |
| 2 | **Estado** | Chips conmutables: «Plazo abierto», «Pendiente de plazo» (y «Prevista (OEP)» si la fuente lo distingue) | Nota de ayuda: «Pendiente: anunciada, pero aún no se pueden presentar solicitudes». Ninguno marcado equivale a todos. |
| 3 | **Plazo termina** | Chips «En 7 días», «En 30 días» + `input type=date` «o antes del…» | Excluyen las pendientes (sin fecha). El chip activo dice «Cierra antes del 15 ene». |
| 4 | **Grupo** | Chips A1 · A2 · B · C1 · C2 · AP/E | Ayuda breve y enlace «¿Qué es cada grupo?» (titulación exigida en un `<details>` o en «Acerca de»). |
| 5 | **Tipo de ente** | Chips: Ayuntamiento · Consell comarcal · Diputación · Generalitat · Estado · Universidad · Otros | Selección múltiple, O dentro del grupo. |
| 6 | **Tipo de vínculo** | Chips: Funcionario/a de carrera · Interino/a · Laboral fijo · Laboral temporal · Bolsa | |
| 7 | **Sistema de acceso** | Chips: Oposición · Concurso-oposición · Concurso | «Bolsa» va como vínculo, no se duplica. |
| 8 | **Dónde** | Chips de provincia (Barcelona · Girona · Lleida · Tarragona) + combobox «Comarca o municipio» (autocompletado local, multiselección, cada elección es un chip) | |
| 9 | **Número de plazas** | `select`: Cualquiera · 2 o más · 5 o más · 10 o más | Las bolsas sin número no pasan un mínimo > 1. |
| 10 | **Sueldo mínimo** | Deslizador o `select` en €/año | **Solo se pinta si alguna plaza del JSON trae sueldo.** No se inventa ni se estima. |

- **Lógica:** O dentro de un grupo, Y entre grupos.
- **Chip seleccionado:** relleno de acento, texto blanco y ✓ (el estado no depende solo del color). `aria-pressed`.
- **Opciones con 0 resultados:** se recomienda mostrar el recuento entre paréntesis y atenuar la opción si daría 0 con el resto de filtros, por ejemplo «C1 (0)», pero **sin deshabilitarla**, para que siempre se pueda desmarcar.

### 3.2 Filtros activos visibles (la regla que evita el fallo conocido)
- Encima del contador hay una **fila de chips activos**, uno por valor: «Hasta 60 km ✕», «Plazo abierto ✕», «Grupo A1 ✕», «Texto: "agent" ✕», «Prov. Girona ✕», «5+ plazas ✕». Siempre hay un ✕ por chip (`aria-label="Quitar filtro Grupo A1"`) y un enlace **«Limpiar todo»** al final.
- En móvil la fila tiene scroll horizontal y el botón «Filtros» lleva una **insignia con el número** de filtros activos.
- **Filtros recuperados.** Si al cargar se aplican filtros del `localStorage` o de la URL, aparece un aviso ámbar sobre los chips: «Hemos recuperado los filtros de tu última visita. [Quitar]». Desaparece al tocar cualquier filtro (`estado-1440-vacio.png`).
- **Versión del esquema.** Los filtros guardados llevan `v` (versión). Si un valor ya no existe en los datos (un ente que desapareció, por ejemplo), se descarta en silencio y **no** se aplica. Nunca puede quedar un filtro invisible.

### 3.3 Contador y orden
- «**214** de 1.214 convocatorias» si hay filtros, o «**1.214** convocatorias» sin ellos. Va en `aria-live="polite"` para que los lectores de pantalla oigan el nuevo número.
- Orden (`select`): **Cierra antes** (por defecto; las pendientes al final) · **Más cerca** (necesita hogar) · **Más recientes** (fecha de publicación). En móvil se oculta la etiqueta «Orden» y queda el select.

### 3.4 URL y memoria
- Los filtros se reflejan en la URL con `history.replaceState`, con claves cortas y legibles: `?q=agent&est=abierta&g=A1,A2&ente=ayuntamiento&prov=Girona&km=25&orden=dist`.
- **El hogar nunca va en la URL.** `km` solo se aplica si quien abre el enlace tiene hogar. Si no lo tiene, el chip dice «Hasta 25 km (elige tu hogar)» y el botón abre el diálogo. Así compartir una búsqueda no revela dónde vive nadie.
- Si al abrir la página hay parámetros en la URL, mandan sobre el `localStorage` y se aplica el aviso de «recuperados».

### 3.5 Estado vacío (`estado-1440-vacio.png`)
En lugar de la lista aparece una caja con borde discontinuo:
- **«Ninguna plaza con estos filtros»**
- «Hay 1.214 convocatorias en total, pero ninguna cumple todos los filtros a la vez.»
- **Sugerencias calculadas** (baratas: se recalcula el filtrado quitando cada filtro activo, como mucho unas 12 veces): hasta 3 filas del tipo «Sin "Hasta 10 km" verías **12** [Quitar]», ordenadas por cuántas devolverían.
- Botón principal: **«Quitar todos los filtros»**.
- En el mapa no se dibujan marcadores. El hogar y el círculo se mantienen para que se entienda por qué.

Otros estados que la implementación debe cubrir:
- **Cargando:** 3 tarjetas esqueleto y el mapa con el contorno de Cataluña.
- **Error al cargar el JSON:** «No hemos podido cargar las plazas. [Reintentar]» y el enlace al CIDO.
- **Datos antiguos:** si `meta.json` tiene más de 14 días, la fecha de la cabecera se pinta en ámbar: «Actualizado hace 16 días».

---

## 4. Tarjeta de plaza y popup

### 4.1 Tarjeta (lista)

```
┌──────────────────────────────────────────────────────┐
│ [ÚLTIMOS DÍAS] Quedan 6 días · 4 ene          41 km  │ ← fila 1: plazo (izq.) · distancia (dcha.)
│ Agent/a de la Guàrdia Urbana                          │ ← título 16/700, hasta 2 líneas
│ Ajuntament de Sabadell · Sabadell (Vallès Occidental) │ ← ente · municipio (comarca), 14 px ink-2
│ [C2] [Funcionario/a de carrera] [Oposición] [12 plazas]│ ← datos en píldoras grises
│ [Ficha oficial ↗]  [📍 Ver en el mapa]               │
└──────────────────────────────────────────────────────┘
```

**Jerarquía:** primero el plazo (¿llego a tiempo?), luego el título (¿qué es?), luego quién y dónde, y al final los requisitos de un vistazo. La distancia, si hay hogar, va arriba a la derecha en negrita.

**Fila de plazo (tres variantes; el texto basta sin color):**
- **Abierta:** etiqueta verde «ABIERTA» + «Hasta el 19 ene · 21 días».
- **Urgente (≤ 7 días):** etiqueta roja rellena «ÚLTIMOS DÍAS» + texto rojo en negrita «Quedan 6 días · 4 ene», o «Cierra mañana» / «Cierra hoy». **No** se usa barra lateral de color: la urgencia la marcan la etiqueta y el texto.
- **Pendiente:** etiqueta ámbar «PENDIENTE» + «Plazo aún sin abrir».
- La fecha va en `<time datetime="2027-01-04" title="4 ene 2027">`. El año solo se ve en el `title` y en el popup, porque la tarjeta siempre trata semanas cercanas.

**Campos:** título · ente · municipio (comarca), o «Varias comarcas» si no hay sede · grupo (en negrita) · vínculo · sistema de acceso · nº de plazas, o «Nº de plazas sin fijar» en bolsas · distancia · plazo · enlace. El sueldo solo aparece si la fuente lo trae, como píldora «27.400 €/año».

**Acciones:**
- «**Ficha oficial ↗**»: botón con contorno de acento, `target=_blank rel="noopener"`, `aria-label="Ficha oficial de <título> (abre el CIDO en otra pestaña)"`. Enlaza la URL del CIDO, BOP o DOGC que traiga el registro.
- «**Ver en el mapa**»: selecciona la plaza, centra el mapa y abre el popup. En móvil cambia a la vista Mapa con la tarjeta flotante. No aparece si la plaza no tiene coordenadas.
- Pasar el ratón por una tarjeta resalta su marcador (anillo). La tarjeta seleccionada lleva borde de acento de 2 px.

### 4.2 Popup del mapa (escritorio)
- 310 px, fondo de superficie y sombra. La cola apunta al marcador aunque el popup se desplace para no salirse del mapa.
- Contenido: fila de plazo · título · ente · municipio (comarca) · **«41 km en línea recta desde tu hogar»** · píldoras grupo/vínculo/acceso/plazas · botones «Ficha oficial ↗» y «Ver en la lista». Este último hace scroll a la tarjeta y le pasa el foco.
- Cierre con ✕ (40×40), Esc o clic en otro sitio.
- En móvil no hay popup: se usa la tarjeta flotante (§1).

---

## 5. Marcadores, agrupación y leyenda

| Elemento | Aspecto | Por qué |
|---|---|---|
| Plazo abierto | Círculo relleno de acento (18 px) con borde blanco de 2 px | El más frecuente, con el color de marca. |
| Cierra en ≤ 7 días | Círculo **rojo** de 20 px con «!» | La urgencia es lo que más importa, y con el «!» no depende solo del color. |
| Pendiente de plazo | **Aro** ámbar de 3 px con centro blanco (hueco) | Distinto en **forma** (hueco frente a relleno), legible para daltónicos. |
| Seleccionado | Anillo exterior de tinta de 3 px | |
| Grupo (cluster) | Círculo de tinta con el número (34 px; 44 px si es ≥ 100) y **anillo exterior** `conic-gradient` con la proporción abierta (acento) / pendiente (ámbar). Un **punto rojo** arriba a la derecha si contiene alguna urgente | Con miles de puntos solo se ven grupos. El anillo y el punto rojo resumen el contenido sin tener que abrirlo. |
| Hogar | Gota negra con casa blanca + etiqueta negra con el nombre | Distinto de todo lo anterior. No es clicable. |
| Radio | Círculo discontinuo de acento, relleno al 8 % y etiqueta «60 km» arriba | |

- El **tipo de ente no se codifica en el marcador** (serían 7 colores ilegibles). Está en la tarjeta y en el filtro.
- **Implementación con Leaflet.markercluster:** `iconCreateFunction` devuelve un `L.divIcon` con el HTML del cluster. Opciones: `chunkedLoading: true`, `maxClusterRadius: 50`, `showCoverageOnHover: false`, `spiderfyOnMaxZoom: true` (varias plazas en el mismo municipio comparten coordenadas: se abren en araña) y `disableClusteringAtZoom: 13`. Los marcadores sueltos también son `divIcon` con clases CSS, para que respeten el tema claro/oscuro.
- **Leyenda:** caja plegable (`<details>`) abajo a la derecha en escritorio, sobre el mar, sin tapar Cataluña. En móvil va arriba a la derecha. **Abierta la primera vez** y plegada a partir de entonces; el estado se recuerda en `localStorage`. Entradas: Plazo abierto · Cierra en 7 días o menos · Pendiente de plazo · «Varias juntas: toca para acercar» · Tu hogar.
- **Controles del mapa:** zoom +/−, «Ver toda Cataluña» y «Centrar en mi hogar», arriba a la izquierda, con botones de 40×40.
- **Atribución** siempre visible abajo a la derecha: «Leaflet | © colaboradores de OpenStreetMap». En «Acerca de» se repiten las fuentes y licencias.
- **Teselas:** OSM estándar en claro. En oscuro, la misma tesela con `filter: invert(1) hue-rotate(180deg) brightness(.9) contrast(.9)` en `.leaflet-tile-pane`. Es lo más barato y no añade proveedores. Si se ve mal, se deja la tesela clara también en oscuro.

---

## 6. Tokens

### 6.1 Paleta (claro / oscuro con `prefers-color-scheme`; también `data-theme` para forzar)

| Token | Claro | Oscuro | Uso |
|---|---|---|---|
| `--bg` | `#F5F4F0` | `#111315` | Fondo de la lista |
| `--surface` | `#FFFFFF` | `#191C1F` | Tarjetas, paneles, cabecera |
| `--surface-2` | `#EEECE6` | `#22262A` | Píldoras de datos, barra de hogar |
| `--line` | `#D9D6CE` | `#2E3338` | Separadores decorativos |
| `--line-strong` | `#8E897F` | `#6B727B` | Bordes de controles (≥ 3:1) |
| `--ink` | `#1A1C1E` | `#ECEDEE` | Texto principal |
| `--ink-2` | `#464B51` | `#B9BEC4` | Texto secundario |
| `--ink-3` | `#5F656B` | `#9AA0A7` | Ayudas, etiquetas pequeñas |
| `--accent` | `#0A6B5D` | `#4CC2A8` | Marca: abierta, chips activos, enlaces, foco |
| `--accent-ink` | `#FFFFFF` | `#04221C` | Texto sobre acento |
| `--accent-soft` | `#DCEEE9` | `#163A33` | Chips activos quitables, etiqueta «Abierta» |
| `--urgent` | `#B3261E` | `#FF8A7F` | ≤ 7 días |
| `--urgent-ink` | `#FFFFFF` | `#2A0906` | Texto sobre urgente (incluido el «!») |
| `--pending` / `--pending-mark` | `#8A5800` / `#C7880A` | `#E9B14E` | Texto ámbar / aro del marcador |
| `--pending-soft` | `#F7EBD2` | `#36290F` | Etiqueta «Pendiente», aviso de recuperados |
| `--land` / `--land-out` / `--sea` | `#ECE9E1` / `#DEDBD3` / `#D3E1E6` | `#2A2E33` / `#1E2125` / `#15202A` | Solo para la maqueta (el mapa real son teselas) |

El acento es un verde azulado institucional: sereno, no es el índigo de siempre y se distingue bien del rojo de urgencia y del ámbar de pendiente.

**Contraste comprobado** (WCAG 2.x, calculado con script):

| Par | Claro | Oscuro |
|---|---|---|
| ink / surface | 17.1 | 14.6 |
| ink-2 / surface | 8.8 | 9.2 |
| ink-3 / surface (texto pequeño) | 5.9 | 6.5 |
| ink-3 / surface-2 | 5.0 | 5.8 |
| accent / surface (enlaces) · texto sobre acento | 6.4 · 6.4 | 7.8 · 7.7 |
| accent / accent-soft (etiqueta Abierta) | 5.3 | 5.7 |
| urgent / surface · texto sobre urgent | 6.5 · 6.5 | 7.5 · 8.1 |
| pending / pending-soft | 5.1 | 7.3 |
| line-strong / surface (borde de control, ≥ 3) | 3.5 | 3.5 |
| aro pendiente / surface (≥ 3) | 3.0 | — |

Todo el texto cumple AA (≥ 4,5) y los bordes de controles cumplen 1.4.11 (≥ 3).

### 6.2 Tipografía (solo fuentes del sistema; ninguna externa)
- `font-family: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Noto Sans", sans-serif`. El encargo prohíbe fuentes externas. La fuente del sistema carga al instante y se lee bien en cada plataforma. El carácter lo dan la jerarquía y el color, no la fuente.
- `font-variant-numeric: tabular-nums` en toda la página, para que cifras, km y días queden alineados.
- Escala: 12 (ayudas, etiquetas en mayúsculas 11/700 +0,02 em) · 13 (chips, datos) · 14 (cuerpo) · 16 (título de tarjeta 700, cabecera) · 18 (títulos de diálogo / vacío) · 22 (reserva). Altura de línea 1,45 en el cuerpo y 1,3 en los títulos. `text-wrap: pretty` en los títulos.

### 6.3 Espaciado, radios, sombras
- Base de 4 px: `4 · 8 · 12 · 16 · 24 · 32`. Relleno de tarjeta 12×16, separación entre tarjetas 8, padding lateral de columna 16 (12 en móvil).
- Radios: 6 (botones, campos) · 10 (tarjetas, barra de hogar, leyenda) · 16 (hojas y diálogos) · píldora (chips).
- Sombras: `--shadow-1` (marcadores, controles) y `--shadow-2` (popup, hojas, aviso). No hay más niveles ni efectos de cristal.
- Objetivos táctiles: botones ≥ 40 px en escritorio y chips de 40 px en móvil. El ✕ de los chips activos mide 32 px en móvil.
- Movimiento: transiciones de 120 ms en color y escala. `flyTo` del mapa solo si `prefers-reduced-motion: no-preference`.

---

## 7. Cabecera, pie y atribuciones

- **Cabecera (52 px; 48 px en móvil):** a la izquierda «**Plazas públicas** · Cataluña». A la derecha «Actualizado el 28 dic 2026» (de `meta.json`, en `<time>`) · «Fuente: CIDO · Diputació de Barcelona» (enlace a do.diba.cat) · «Acerca de». Sin logotipos ni nombres de personas.
- **«Acerca de»** (página o `<dialog>`): qué es; de dónde salen los datos (CIDO, con licencia y enlace); cada cuánto se actualiza (semanal); «las distancias son en línea recta»; «tu hogar se guarda solo en tu navegador; no usamos cookies, analítica ni rastreadores»; qué es cada grupo; atribuciones de Leaflet (BSD-2) y OpenStreetMap (ODbL); enlace al repositorio.
- **Pie de la lista:** «Información orientativa recopilada del CIDO. Las bases y la ficha oficial son las que valen. Distancias en línea recta.»

---

## 8. Accesibilidad

- **Estructura:** `header` con `h1`, `main` con `aside` (filtros, `aria-labelledby`), una sección de herramientas y `section#resultados` con `ol` de `article` (cada uno `aria-labelledby` a su `h3`). Hay un enlace de salto «Saltar a la lista de plazas» como primer foco.
- **La lista basta sin mapa:** toda la información del mapa (ubicación, distancia, estado) está en la tarjeta. El mapa es un `region` con `aria-label="Mapa de plazas (la lista contiene la misma información)"`. Los marcadores son botones con nombre («Agent/a de la Guàrdia Urbana, Sabadell», con `keyboard:true` en Leaflet), pero no son la vía principal.
- **Teclado:**
  - Tab recorre búsqueda → hogar → filtros (vía botón en móvil) → chips activos → orden → tarjetas → mapa.
  - Los chips son `button[aria-pressed]`, el deslizador es `input range` con `<output>` y `aria-valuetext`, y el combobox de municipio sigue el patrón ARIA 1.2 (↑/↓/Enter/Esc).
  - En hojas y diálogos el foco queda atrapado, Esc cierra y el foco vuelve al botón que los abrió.
  - «Ver en la lista» lleva el foco a la tarjeta (`tabindex=-1`).
- **Foco visible:** `outline: 3px solid var(--focus); outline-offset: 2px` en todo `:focus-visible`, nunca eliminado.
- **Etiquetas:** cada control tiene `label` o `aria-label`, y los ✕ dicen qué quitan («Quitar filtro Grupo A1», «Quitar hogar»). Los cambios de recuento se anuncian con `aria-live="polite"` y los avisos con `role="status"`.
- **Idioma:** `<html lang="es">`. Los títulos y entes del CIDO van en `<span lang="ca">`, para que los lectores de pantalla los pronuncien bien.
- **Color:** ningún estado depende solo del color (urgente: etiqueta, texto y «!»; pendiente: aro hueco y etiqueta; chip activo: ✓).
- **Zoom y reflujo:** funciona a 320 px de ancho y con zoom del 200 %. Sin `user-scalable=no`.

---

## 9. Rendimiento (lo que el diseño exige)

- **Lista por bloques:** 50 tarjetas y un botón «Mostrar 50 más», o un `IntersectionObserver` al final. Nunca se pintan 3.000 tarjetas de golpe. El contador siempre indica el total.
- **Filtrado en memoria:** índices normalizados precalculados por registro (texto sin acentos, grupo, ente…). Recalcular con cada tecla, con un retardo de 150 ms, no debería pasar de unos 10 ms con 5.000 registros.
- **Mapa:** `markerClusterGroup` con `chunkedLoading`. Al filtrar se hace `clearLayers()` + `addLayers(lote)`, sin añadir uno a uno.
- **Primera pintura:** la cabecera, la búsqueda y los esqueletos aparecen antes de que llegue el JSON. El mapa se inicializa después de pintar la lista.

---

## 10. Sobre la maqueta (`mockup.html`)

- Es un solo HTML sin red: SVG simplificado de Cataluña, 10 convocatorias inventadas pero verosímiles (Sabadell, Girona, Igualada, Tarragona, Lleida, Vic, Reus, Tremp, Barcelona y una sin sede) y «hoy» fijado al 29/12/2026. Los filtros, el hogar, el orden, el vacío y la agrupación funcionan de verdad sobre esos 10 registros, como referencia de comportamiento. **No es el código final** (no hay Leaflet ni `localStorage`).
- Estados por URL: `?hogar=igualada` (municipio de ejemplo, **no** es un valor por defecto) · `&km=60` · `&estado=abierta` · `&grupo=A1` · `&sel=p1` · `&vista=mapa` · `&filtros=1` · `&dialogo=hogar` · `&recuperados=1` · `&tema=oscuro|claro`.
- El campo de fecha sale como `mm/dd/yyyy` en las capturas porque el Chromium headless usa la configuración regional en-US. En un navegador en castellano se ve `dd/mm/aaaa`.

### Capturas (Chromium headless, `shots.sh`)

| Fichero | Estado |
|---|---|
| `mockup-1440.png` | Escritorio, hogar Igualada, ≤ 60 km, «Plazo abierto», plaza urgente seleccionada con popup |
| `mockup-390.png` | Móvil, vista Lista con hogar y distancias |
| `estado-1440-inicial.png` | Primera visita: sin hogar, Cataluña entera, clusters, leyenda abierta |
| `estado-1440-vacio.png` | Estado vacío con sugerencias, chips activos y aviso de filtros recuperados |
| `estado-1440-oscuro.png` | Tema oscuro |
| `estado-1100-filtros.png` | Dos columnas con el panel de filtros abierto sobre la lista |
| `estado-390-inicial.png` | Móvil, primera visita |
| `estado-390-mapa.png` | Móvil, vista Mapa con tarjeta flotante de la plaza seleccionada |
| `estado-390-filtros.png` | Móvil, hoja inferior de filtros |
| `estado-390-hogar.png` | Móvil, hoja «¿Dónde vives?» con autocompletado y aviso de privacidad |
