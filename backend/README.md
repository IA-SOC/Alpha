# SOC AI Analyst — integrated Sprint 2

Runnable FastAPI, SQLite and LangGraph/MCP increment for US1, US2 and US3.
It accepts the unchanged Incident Case Input Specification v1.0, stores original
cases, correlates alerts, associates supplied IoC intelligence and runs the
existing investigation agent through report validation and human review.

The historical Sprint 2 record verified 18 of 19 tasks. For Sprint 4, Aligo has
supplied SIEM samples and confirmed that their format is the reference for
enrichment. The explicit [US3 Wazuh VT/MISP adapter](docs/sprint4/US3-SIEM-enrichment.md)
maps selected records to input v1.0; it does not establish n8n provenance or live
Elastic/Wazuh connectivity. See its separate verification record for current results.

## Install and run

Use Python 3.12. From this directory:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Windows PowerShell activation: `.venv\Scripts\Activate.ps1`.
Application-only dependencies are in `requirements.txt`. No API key, external
database, SIEM access, intelligence subscription or LLM download is needed.
MCP servers start as local stdio subprocesses with the same Python interpreter.
Open `http://127.0.0.1:8000/docs` for the API.

## Segunda opinión opcional del modelo

Por defecto `LLM_PROVIDER=none`: el reporte permanece solo determinista.
Copie `.env.example` a `.env`, defina `LLM_PROVIDER=gemini` y configure
`GEMINI_API_KEY` únicamente en el entorno; nunca la guarde en el repositorio.
`GEMINI_MODEL` usa `gemini-3.6-flash`; `GEMINI_FALLBACK_MODELS` acepta una lista
separada por comas para 408/429/500/502/503/504, respuesta vacía o inválida,
timeout o conexión. Cada modelo recibe
dos reintentos por defecto (`GEMINI_RETRY_ATTEMPTS=2`), sin reintentos internos
del SDK. `GEMINI_THINKING_LEVEL` acepta `minimal`, `low`, `medium` o `high`
(por defecto); `LLM_TIMEOUT_SECONDS` usa 90 por defecto para toda la revisión.

Intentos acotados: `LLM_TIMEOUT_SECONDS` se reparte en partes iguales entre los
modelos, y cada modelo fija su parte cuando empieza. Los reintentos de un fallo
rápido (503, 429, 5xx, conexión) reutilizan lo que queda de esa parte; un 504 (el
modelo no respondió a tiempo) y una respuesta inválida pasan directamente al
siguiente modelo, y un intento colgado solo gasta su propia parte. El último
modelo recibe todo el tiempo restante. Si el plazo total se agota, la revisión
termina en `error` con todos los intentos registrados; nunca se presenta como una
opinión de Gemini. Con modelos completos que tardan 75 a 80 s bajo carga, un
plazo de 90 s deja solo 45 s al primero de dos modelos: use 240 s (como la demo).
Gemini rechaza con un 400 cualquier petición con menos de 10 s de plazo, así que
ningún intento sale con menos: cada parte es de al menos 10 s, y si a un reintento
le quedan menos se salta y la revisión termina en `error` con un `TimeoutError`
que dice que se acabó el tiempo. Con el valor por defecto, 90 s y dos modelos, cada
uno tiene 45 s; por debajo de 10 s en total no se envía nada.
En las pruebas históricas, los modelos `*-flash-lite` respondieron en menos de
un segundo con opiniones menos detalladas; si se añaden como último respaldo, `attempts` y
`fallback_reason` dejan constancia de que respondió un modelo distinto al principal.

### Perfil de demo de Sprint 7 (#184)

El perfil preparado con el responsable de #184 conserva `gemini-3.6-flash`
como principal, `gemini-3.5-flash` como respaldo, dos reintentos y pensamiento
`high`. Lite queda como último respaldo **opcional**. El plazo del código y
de `.env.example` sigue en 90 s; `.env.demo.example` declara 240 s para una
demo sintética con los dos modelos completos. La diferencia es intencional y
no cambia el contrato de entrada ni la autoridad del analista.

Para usar ese perfil, copie `.env.demo.example` a un archivo local ignorado,
configure la clave localmente y cargue sus variables como indica el
[README del frontend](../frontend/README.md). La aplicación no carga archivos
`.env` automáticamente. No sobrescriba un `.env` existente sin conservarlo.
El arranque de la demo requiere un solo worker.

Las latencias anteriores son observaciones históricas, no garantías actuales.
Las comprobaciones de este perfil usan dobles del proveedor y reloj controlado;
no acreditan disponibilidad ni calidad de Gemini. La comprobación final del
plazo mínimo depende de integrar #240 / PR #251. Una prueba real requiere
acordar antes el presupuesto de llamadas/tokens. Véase la
[decisión y evidencia de #184](docs/sprint7/issue-184-gemini-policy.md).

Con un presupuesto aprobado y la clave en el entorno, el smoke específico de
ese perfil es `python scripts/smoke_gemini.py --demo-policy`: un caso sintético,
hasta seis intentos, 240 s y 4.096 tokens de salida por intento, sin chat.
El smoke original sin esa opción conserva sus cuatro llamadas y su perfil
principal sin fallbacks; no verifica por sí solo el perfil de demo.

La revisión no altera hipótesis, confianza, técnicas ni acciones; se añade como
`model_review`. El MCP local `guard` reduce, sanea y valida los datos y citas
antes y después de la llamada al proveedor.

## Idioma por petición (#187, #213)

El idioma del texto que genera el agente (resumen, hipótesis, limitaciones,
secciones por audiencia, Markdown, instrucciones al modelo y respuestas del chat)
se elige por petición con el parámetro de consulta opcional `language=en|es` en
`POST /cases`, `POST /cases/{id}/investigate`, `POST /cases/{id}/instructions` y
`POST /cases/{id}/messages`. El cuerpo del caso (entrada v1.0) no cambia. Un valor
distinto de `en` o `es` devuelve 422.

- **Sin parámetro:** un caso nuevo usa `REPORT_LANGUAGE` (por defecto `es`); una
  reinvestigación, una instrucción o un mensaje usan el idioma del resultado
  guardado, para no cambiar de idioma sin que se pida.
- **Se guarda con el resultado:** el campo `language` de la investigación (y de
  cada revisión) es el idioma en que se generó. Los datos anteriores no lo tienen y
  se tratan como el valor por defecto del servidor.
- **Leer, exportar y revisar no reescriben:** `GET .../investigation`, `.../report`,
  `.../export`, `.../export/pdf` y `POST .../review` devuelven o regeneran las
  secciones en el idioma guardado. Para cambiar el idioma de un informe hay que
  reinvestigar con `language`, lo que crea una revisión nueva.
- **Texto original intacto:** las palabras de las alertas, los ID y los valores de
  protocolo (niveles de confianza, estados) no se traducen.
- **Aislamiento:** el idioma vive en un `ContextVar` (`core/i18n.py`) y se pasa a
  los servidores MCP de cada ejecución, de modo que dos peticiones simultáneas en
  idiomas distintos no se mezclan. Los casos aceptados con `language` guardan el
  idioma en su trabajo de análisis (`analysis_jobs.language`), también tras un
  reinicio. El PDF usa etiquetas fijas en inglés.

## Contexto almacenado de solo lectura (US18)

El MCP `context` (`servers/context_server.py`) consulta IoC pre-enriquecidos y
casos anonimizados ya almacenados; nunca escribe ni consulta proveedores de
enriquecimiento. Abre la base SQLite con `mode=ro`, así que tampoco la crea.
Ruta: `CONTEXT_DB_PATH` o `data/context/context.sqlite3`; el backend reenvía
esta variable al MCP local. Defínala en el entorno del backend; si se configura
en `.env`, inicie Uvicorn con `--env-file .env`. El esquema esperado
es `SCHEMA` en `core/context_store.py` (tablas `iocs`, `cases`, `case_iocs`).

| Tool | Argumentos | Devuelve |
|---|---|---|
| `lookup_iocs` | `value`, `observable_type` opcional | `{status, iocs}` |
| `lookup_case` | `case_id` | `{status, case, iocs}` |

`status` es `ok`, `not_found` (caso inexistente) o `unavailable` (base ausente
o con otro esquema, con `error`). Cada IoC conserva `provider`, `raw_verdict`,
`raw_result` y `enriched_at` tal como se almacenaron, más `source` con base,
tabla, `record_id` y `source_ref`. Se devuelven como máximo 100 registros,
ordenados por `record_id`; la búsqueda por observable es por valor exacto.

Durante la fase 4 de la investigación, el agente usa estos mismos tools una
vez por caso y para hasta 20 identificadores observables explícitos, tipados y
respaldados por campos de evidencia o enriquecimientos aceptados. La búsqueda
por caso usa el `submitted_case_id` original (no el UUID interno de la API);
la búsqueda de IoC requiere coincidencia exacta de tipo y valor. Cada llamada
devuelve hasta 100 registros. El informe/API conserva este material en
`report.stored_context`, separado de `report.enrichment`, con IDs y referencias
de origen para volver a consultar el MCP. Casos o IoC ausentes, base no
disponible, respuestas MCP malformadas y búsquedas omitidas por el límite
quedan indicados con estado y nota.

La API aporta `submitted_case_id` e `investigation_context` mediante su
adaptador. Una ejecución directa como
`python agent/graph.py data/synthetic/phishing_ecs.json` no agrega esos campos:
si el JSON tampoco los incluye, no se realizan búsquedas de contexto y el caso
queda con `case_lookup.status: not_requested`.

El contexto almacenado es histórico y no confiable: no se envía al proveedor
LLM, no aporta veredictos a la evidencia actual ni altera hipótesis/confianza;
los veredictos y resultados se preservan sin reinterpretarlos. La respuesta
no pagina más de 100 registros por llamada, y los valores comparados no se
normalizan ni se hacen fuzzy. El almacén y sus datos sintéticos siguen siendo
de solo lectura para el agente; solo el importer escribe.

The prototype database is created by the write-side importer, not by the MCP:

```bash
python scripts/import_context.py \
  --iocs data/context/fixtures/iocs.json \
  --cases data/context/fixtures/cases.json
```

The importer validates all records and relationships before writing, preserves
provider verdicts and raw results (including provider errors), and records
deterministic source references. It uses the exact `SCHEMA` from
`core/context_store.py`; rerunning an import with existing IDs is rejected
instead of merging or overwriting records. The default output is
`data/context/context.sqlite3`, which is ignored as a generated local artifact.

## Representative Wazuh cases

Use `python -m app.services.wazuh_cases` to select reproducible coverage cases
from a local NDJSON/gzip/ZIP export, with a maximum of 50 alerts per case and
recorded source locations and selection criteria. See the
[US22 runbook and verification](docs/sprint5-US22-representative-cases.md).

## Configurable probable noise

Set `BENIGN_PROCESS_RULES` to a JSON array before starting the API or direct
agent. The default is an empty array. For example, in PowerShell:

```powershell
$env:BENIGN_PROCESS_RULES = '[{"id":"backup-agent","match":{"process.executable":"/opt/backup/agent"}}]'
```

Each rule has a unique ID and one or more exact field matches. Supported fields
are `process.executable`, `process.hash.sha256`, and `data.win.eventdata.image`
(Wazuh). All configured fields must match. Paths are case-sensitive and SHA-256
comparison ignores hexadecimal case. Add a process hash when available to
distinguish executables that share a path. Restart to load changes.

Matches appear in `correlation.probable_noise` with the alert ID, rule ID,
and original evidence pointers and values. The alert stays in the investigation
and remains available for analyst review.

## Complete demonstration

```bash
python demo/verify_local.py
```

This starts a temporary local Uvicorn server and SQLite database, submits the
synthetic mixed-source case over real HTTP and asserts the results. Evidence is
saved in `demo/output/`: submitted JSON, acceptance response, investigation JSON,
Markdown report, summary and server log. The temporary server/database are
removed on exit. Included output is a verified run, not a hand-authored example.
Every execution uses a new submitted ID to respect duplicate-submission checks.

For a server already running:

```bash
python demo/run_pipeline.py --base-url http://127.0.0.1:8000
```

Expected: 4 alerts, 6 pairs (1 related, 2 uncertain, 3 unrelated), one noise
candidate (`ecs-noise-003`), 3 IoC items, valid report and `pending_review`.
The report's conclusions remain candidates.

## Reports for technical and non-technical readers

New agent investigations include `report.audience_sections` and a two-part
`report_markdown`. The rule-based formatter uses English headings and narrative,
preserves original-language evidence and refreshes both sections after human
review. Existing report fields and older report rendering remain supported.
The blast-radius output deduplicates observed hosts, users and source/destination
IP entities under `report.blast_radius.observed_entities`; each entity retains
the alert IDs that support it.
See [issue #66's contract and integration](docs/sprint4/US19-issue-66-report-formatter.md).

## Analyst follow-up interface

```json
{"type":"mark_legitimate","alert_ids":["alert-id"],"analyst":"name","note":"optional text"}
```

Use `agent.follow_up.run_follow_up(case, previous_report, instruction, thread_id, app=None)`.
It runs one bounded deterministic follow-up; the original case and report are never modified.

## API


All `{case_id}` paths use the **application UUID returned by intake**, not the
submitted external ID.

| Method and path | Result |
| --- | --- |
| `POST /api/v1/cases` | Unchanged v1.0 validation, SQLite acceptance, UUID; 201 |
| `GET /api/v1/cases` | List stored cases with status, creation date and investigation summary |
| `PATCH /api/v1/cases/{case_id}` | Set case status to `open` or `closed` without removing findings |
| `GET /api/v1/cases/{case_id}` | Original accepted input |
| `GET /api/v1/cases/{case_id}/context` | Correlation and IoC evidence; no agent subprocess |
| `POST /api/v1/cases/{case_id}/investigate` | Run the existing agent and save its result |
| `GET /api/v1/cases/{case_id}/investigation` | Last saved investigation, including its timeline, ATT&CK metadata/evidence, hypotheses and IoC context after restart |
| `GET /api/v1/cases/{case_id}/report` | Saved report, dual-audience sections and rendered Markdown |
| `GET /api/v1/cases/{case_id}/export/pdf` | Download the investigation findings as a PDF |
| `GET /api/v1/cases/{case_id}/revisions` | Saved investigation revisions in ascending order |
| `POST /api/v1/cases/{case_id}/instructions` | Run one audited analyst-guided follow-up using the expected revision |
| `POST /api/v1/cases/{case_id}/review` | Resume the live human-review checkpoint |

```bash
curl -X POST http://127.0.0.1:8000/api/v1/cases \
  -H 'Content-Type: application/json' --data-binary @examples/sprint2_demo.json
```

Copy its returned UUID into these requests:

```bash
curl http://127.0.0.1:8000/api/v1/cases/RETURNED_UUID/context
curl -X POST http://127.0.0.1:8000/api/v1/cases/RETURNED_UUID/investigate
curl -X POST http://127.0.0.1:8000/api/v1/cases/RETURNED_UUID/review \
  -H 'Content-Type: application/json' \
  -d '{"status":"validated","analyst":"demo-analyst","notes":"Evidence reviewed."}'
```

Cases can be managed without resubmitting their input:

```bash
curl http://127.0.0.1:8000/api/v1/cases
curl -X PATCH http://127.0.0.1:8000/api/v1/cases/RETURNED_UUID \
  -H 'Content-Type: application/json' \
  -d '{"status":"closed"}'
```

Reopening uses the same endpoint with `{"status":"open"}`. Status changes
preserve the accepted input and any saved investigation findings.

Analyst-guided follow-ups require the current `revision` and matching
`X-Analyst-Id` header. The response increments the revision and stores the
instruction in `instruction_history`; stale revisions are rejected with 409.

```bash
curl -X POST http://127.0.0.1:8000/api/v1/cases/RETURNED_UUID/instructions \
  -H 'Content-Type: application/json' \
  -H 'X-Analyst-Id: demo-analyst' \
  -d '{"analyst_id":"demo-analyst","instruction":"Focus on the affected host", "revision":1}'
```

Use `curl.exe` on Windows if PowerShell maps `curl` to another command.
Review also accepts `corrected` and `rejected`. As in the supplied agent,
`corrected` records status and notes; it does not rewrite individual findings.
No case closure or response action is executed.

Investigation failures do not remove an accepted case; the submitted input
remains available and the investigation can be retried. Before saving a report,
the backend checks alert references and evidence pointers against the original
accepted case.

## Documentation

- [Test map and category commands](docs/TEST_MAP.md)
- [Technical implementation and limitations](docs/SPRINT2_IMPLEMENTATION.md)
- [Executed tests and demonstration](docs/VERIFICATION.md)
- [Backlog row-by-row evidence](docs/BACKLOG_VERIFICATION.md)
- [Added and modified files](docs/CHANGES.md)
- [Authoritative DOCX](docs/Incident_Case_Input_Specification_v1.0.docx)
- [Unchanged JSON Schema](docs/incident-case-input-v1.0.schema.json)

Original READMEs are retained in `docs/INTAKE_ORIGINAL.md` and
`docs/AGENT_ORIGINAL.md`. This README supersedes their integration-status text.
Existing agent samples, CLI, MITRE rules, MCP servers and report validator remain
available in their original relative paths.

## Prototype limits

SQLite retains accepted inputs and the last successful report. Review checkpoints
remain in memory: after restart, old reports can be read, but review returns 409
until a new investigation runs. Rerunning creates a revision and replaces the current report and checkpoint.
Saved revisions remain available per case after restart.
Use one worker. Unknown custom fields are preserved; interpreting unknown decoders
requires verified mappings. No provider verdict is invented and no external
intelligence query is performed. The supplied agent remains deterministic with
its original catalog limitations. This is a local synthetic prototype without
authentication or production deployment configuration.
