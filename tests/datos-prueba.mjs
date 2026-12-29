// Registros de prueba con el esquema compacto de plazas.json (inventados para los tests).
export const HOY = '2026-12-29';

export const PLAZAS = [
  { id: 'cido-1', t: 'Agent/a de la Guàrdia Urbana', e: 'Ajuntament de Sabadell', te: 'ayuntamiento', m: 'Sabadell', co: 'Vallès Occidental', pr: 'Barcelona', cat: true, la: 41.54622, lo: 2.108276, g: 'C2', v: 'funcionario_carrera', ac: 'oposicion', n: 12, es: 'abierta', fin: '2027-01-04', fu: '2026-12-14' },
  { id: 'cido-2', t: "Tècnic/a d'administració general", e: 'Ajuntament de Girona', te: 'ayuntamiento', m: 'Girona', co: 'Gironès', pr: 'Girona', cat: true, la: 41.983191, lo: 2.824666, g: 'A1', v: 'funcionario_carrera', ac: 'concurso_oposicion', n: 2, es: 'abierta', fin: '2027-01-19', fu: '2026-12-18' },
  { id: 'cido-3', t: 'Educador/a social', e: "Consell Comarcal de l'Anoia", te: 'consell_comarcal', m: 'Igualada', co: 'Anoia', pr: 'Barcelona', cat: true, la: 41.578, lo: 1.6176, g: 'A', v: 'laboral', b: true, ac: 'concurso', es: 'abierta', fin: '2027-01-08', fu: '2026-12-21' },
  { id: 'cido-4', t: 'Auxiliar administratiu/iva', e: 'Diputació de Tarragona', te: 'diputacion', m: 'Tarragona', co: 'Tarragonès', pr: 'Tarragona', cat: true, la: 41.116928, lo: 1.25533, g: 'C2', v: 'funcionario_interino', ac: 'libre_designacion', n: 4, es: 'abierta', fin: '2026-12-31', fu: '2026-12-10' },
  { id: 'cido-5', t: 'Enginyer/a de camins', e: 'Departament de Territori', te: 'generalitat', m: 'Lleida', co: 'Segrià', pr: 'Lleida', cat: true, la: 41.614814, lo: 0.626649, g: 'A2', v: 'estatutario_temporal', ac: 'oposicion', n: 3, es: 'pendiente', fu: '2026-12-22' },
  { id: 'cido-6', t: 'Arquitecte/a', e: 'Ajuntament de Girona', te: 'ayuntamiento', m: 'Girona', co: 'Gironès', pr: 'Girona', cat: true, la: 41.983191, lo: 2.824666, es: 'abierta', op: '20 dies hàbils des de la publicació', fu: '2026-12-23' },
  { id: 'cido-7', t: 'Cos General Administratiu', e: 'Ministerio de Defensa', te: 'estado', sm: 'Madrid', go: 'estatal_sin_ubicacion', g: 'C1', v: 'funcionario_carrera', ac: 'oposicion', n: 82, es: 'abierta', fin: '2027-01-20', fu: '2026-12-20' },
  { id: 'cido-8', t: 'Convocatòria caducada', e: 'Ajuntament de Vic', te: 'ayuntamiento', m: 'Vic', co: 'Osona', pr: 'Barcelona', cat: true, la: 41.93049, lo: 2.25434, g: 'C1', v: 'laboral_temporal', ac: 'concurso', n: 1, es: 'abierta', fin: '2026-12-28', fu: '2026-12-01' },
];

export const MUNICIPIOS_JSON = {
  campos: ['codi_idescat', 'nombre', 'comarca', 'provincia', 'lat', 'lon'],
  municipios: [
    ['430136', "l'Ametlla de Mar", 'Baix Ebre', 'Tarragona', 40.883958, 0.803166],
    ['080193', 'Barcelona', 'Barcelonès', 'Barcelona', 41.382721, 2.177033],
    ['170792', 'Girona', 'Gironès', 'Girona', 41.983191, 2.824666],
    ['081017', "l'Hospitalet de Llobregat", 'Barcelonès', 'Barcelona', 41.359698, 2.099725],
    ['081022', 'Igualada', 'Anoia', 'Barcelona', 41.578, 1.6176],
    ['251207', 'Lleida', 'Segrià', 'Lleida', 41.614814, 0.626649],
    ['081189', 'el Masnou', 'Maresme', 'Barcelona', 41.479227, 2.316344],
    ['081878', 'Sabadell', 'Vallès Occidental', 'Barcelona', 41.54622, 2.108276],
    ['082055', 'Sant Cugat del Vallès', 'Vallès Occidental', 'Barcelona', 41.470805, 2.08493],
    ['082457', 'Santa Coloma de Gramenet', 'Barcelonès', 'Barcelona', 41.451786, 2.208136],
    ['431482', 'Tarragona', 'Tarragonès', 'Tarragona', 41.116928, 1.25533],
    ['082981', 'Vic', 'Osona', 'Barcelona', 41.93049, 2.25434],
  ],
};
