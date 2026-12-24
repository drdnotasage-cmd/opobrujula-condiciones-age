# OpoBrújula · Directorio de condiciones AGE
## Fase 1 — Concursos del BOE (2020 en adelante)

Recopilador independiente. No realiza solicitudes ni accesos al Portal de Transparencia. Utiliza la API pública del BOE y los anexos XML de las convocatorias. Python 3.11+ sin dependencias.

### Qué incluye

- Detección de convocatorias de concursos en la sección II.B del BOE, sin recopilar resoluciones de adjudicación.
- Extracción de anexos compatibles: códigos RPT, denominación, unidad según anexos, grupos admitidos, nivel, complemento específico publicado, ubicación, funciones, méritos, requisitos y observaciones.
- Conservación del texto publicado, fuente y fecha; atención al público marcada únicamente si aparece explícitamente en las funciones. “No consta” nunca significa “no”.
- Una fila histórica por puesto publicado; no confundir con una vacante actual. No se asigna C1/C2 a personas ni se afirma que cualquier puesto C1/C2 pertenezca a los Cuerpos Generales. Los grupos indican admisión; la confirmación del cuerpo concreto y organismo corresponde a una fase posterior.
- Control de días ya consultados, cache por identificador, guardado incremental, reintentos y lista de revisión manual. Los anexos PDF sin tablas XML compatibles quedan señalados; no se ha implementado OCR. Las convocatorias con títulos atípicos pueden requerir búsqueda adicional.
- No se calculan todavía sueldo, productividad, horario, movilidad o teletrabajo. El complemento específico es el publicado en el concurso y no necesariamente el vigente.

### Instalación en GitHub

1. Crea un repositorio nuevo, preferiblemente privado, llamado `opobrujula-condiciones-age`. No es necesario añadir README al crearlo.
2. Descomprime este ZIP en tu equipo. Sube toda la estructura, incluyendo la carpeta oculta `.github/workflows`, `data`, `tests`, `recopilar.py`, README y .gitignore. La carpeta `salida` es un ejemplo local y no es necesario subirla.
3. En Settings > Actions > General > Workflow permissions habilita **Read and write permissions** si la configuración lo exige. Confirma que tu rama principal permite que Actions guarde los cambios. No necesitas secretos.
4. En Actions > Recopilar condiciones AGE - BOE > Run workflow, deja la fecha 2020-01-01. Empieza por 60 días; una ejecución puede tardar varios minutos. Aumenta el lote a 120 o 180 si las pruebas salen bien.
5. Cada ejecución busca primero los últimos 7 días pendientes (hasta ayer, hora peninsular) y después los primeros días históricos aún pendientes. El histórico avanza de forma incremental, sin volver a descargar documentos ya guardados. La ejecución diaria está prevista a las 05:35 UTC (06:35 CET / 07:35 CEST). GitHub puede retrasar la ejecución programada.
6. Los resultados se guardan en la rama del repositorio bajo `data/`. Descarga el archivo de resultados en Artifacts > datos-boe-age cuando termine la ejecución. El histórico de 2020-2026 puede requerir muchas ejecuciones; no lances varias simultáneamente.

### Uso local

```bash
python -m unittest discover -s tests -v
python recopilar.py --desde 2020-01-01 --lote 60
python recopilar.py --documento BOE-A-2026-6433
python recopilar.py --solo-exportar
python recopilar.py --revisar-dia 2026-03-19 --lote 0 --recientes 0
```

### Resultados

- `data/documentos/BOE-A-*.json`: documentación estructurada y avisos.
- `data/estado.json`: estado de cada día; los errores continúan pendientes. Los domingos sin sumario (404) se marcan por separado. Se pueden volver a revisar con --revisar-dia.
- `salida/puestos_historico.csv`: registros históricos. Usar Datos > Desde texto/CSV de Excel si no se abren correctamente. UTF-8 con BOM, separador punto y coma.
- `salida/documentos.csv`: inventario de convocatorias.
- `salida/revision_manual.csv`: documentos con avisos.
- `salida/resumen.json`: recuentos de procesamiento.

### Fuente

API pública: https://www.boe.es/datosabiertos/api/api.php
Manual del sumario: https://www.boe.es/datosabiertos/documentos/APIsumarioBOE.pdf

### Próximas fases

Cruce con RPT aportadas o fuentes distintas del Portal de Transparencia; DIR3; salarios; acuerdos de teletrabajo, horario y productividad; histórico de movilidad. Cada campo tendrá fuente, fecha y alcance independiente (puesto, unidad, organismo o cuerpo).
