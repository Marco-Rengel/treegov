# TreeGov Roadmap

**Legend:** ✅ Completed · 🟡 In progress · ⏳ Planned

## Completed

- ✅ **Phase 0** (algorithmic core): 4 engines + statistics + types +
  import_guard + log_config.
- ✅ **Phase 1** (transactional flow): splitting + profiling + tree_builder +
  session_state.
- ✅ **Phase 1.2** (OOS evaluation + pruning): validation + pruning.
  - Test suite: 107/107.
- ✅ **Phase 1.3** (OOT + stability): stability.py + extensions to
  session_state.py.
  - Test suite: 119/119.
- ✅ **Phase 2.0** (GUI skeleton): PySide6 QMainWindow (menus, 3-panel
  splitter, status bar), QSS light/dark themes, bilingual EN/ES i18n via
  plain-Python dictionary with live retranslate.
  - Test suite: 128/128.
- ✅ **Phase 2.1** (transactional wizard): 4-step QWizard (engine,
  predictors/target, validation scheme, MRM governance) feeding Session.
  Governance Mode (Regulatory/Research) added: Regulatory is the default;
  Research disables Jeffreys + PD Floor for non-banking domains (health,
  social sciences). Backend gained Session.describe_dataset() /
  fix_spec(predictors=...) / train(engine by name) /
  reset_to_data_loaded().
  - Test suite: 148/148.
- ✅ **Phase 2.2** (interactive tree viewer): QGraphicsView render with
  deterministic Reingold-Tilford layout, idempotent zoom (Ctrl + +/-),
  exclusive node selection, live retranslation, theme recolor.
  - Test suite: 158/158.
- ✅ **Phase 3.2** (sample weighting): weights transversal al backend
  (statistics, motores, tree_builder, session, validation, reporting,
  stability, wizard). 346/346 PASSED.

### ✅ Phase 2.3 — OOS/OOT metrics panel
**Priority: HIGH** · **Cerrada el 29/09/2026**

**Métricas requeridas:**
- Gini, KS, HL, Brier, ROC + AUC, PR-AUC (`backend_v3/validation.py`)
- PSI, CSI, Gini Drop con semáforos Basel/EBA (`backend_v3/stability.py`)
- Mnemonics de teclado ("&") para menús

**Metodología de trabajo (actualizada 03/10/2026):**

La Fase 2.3 se dividió en sub-pasos cortos. Todas las sub-fases se
ejecutaron con **Aider 0.86.2 + Kimi K3 con tool calls** (migrado desde
OpenCode el 27/09/2026 y a Moonshot AI directo el 03/10/2026; ver
`docs/audit_log.md`).

| Sub-paso | Estado | Alcance |
|---|---|---|
| 2.3.a Diseño estructural | Completada | Dónde encaja el panel; archivos a crear/modificar |
| 2.3.b Claves i18n | Completada | 23 claves EN/ES con paridad estricta |
| 2.3.c Esqueleto del panel | Completada | Clase widget + 3 tests de construcción |
| 2.3.d Backend de reporting | Completada | `backend_v3/reporting.py` + `Session.get_oos_oot_report()` + 6 tests |
| 2.3.e.1 Normalización de semáforos | Completada | Alfabeto backend en inglés (`STABLE`/`MODERATE`/`UNSTABLE`/`UNDETERMINED`/`CRITICAL`/`WARNING`/`NONE`) |
| 2.3.e.2 Claves i18n por estado | Completada | Renombrado `status_green/yellow/red` → `status_stable/moderate/unstable` + 4 claves nuevas |
| 2.3.e.3 Tokens QSS semánticos | Completada | 4 tokens (`STATUS_OK/WARN/CRIT/UNKNOWN`) en ambas paletas + 4 selectores QSS |
| 2.3.e.4 MetricsPanel funcional | Completada | Consume el DTO + badges con QSS + 6 tests nuevos |
| 2.3.e.5 Cableado MainWindow ↔ MetricsPanel | Completada | Handlers de menú + refresco automático del panel |
| 2.3.f Tests E2E + cierre | Completada | 5 tests E2E nuevos (178/178); Fase 2.3 completa |
| 2.3 | OOS/OOT metrics panel — **cerrada** | La Fase 2.3 completa (a-f) está operativa end-to-end |

**Regla de proveedor:**
- **Aider 0.86.2 + Kimi K3 vía Moonshot AI directo**: implementación,
  edición de archivos, tests, refactor, documentación.
- **Instalación:** global vía `pipx` con Python 3.11.9 (fuera del `.venv/`).
- **Histórico:** hasta el 03/10/2026 se usó NVIDIA NIM (free tier); se
  migró a Moonshot AI directo por inestabilidad de NIM (504 recurrentes).
  Ver `docs/audit_log.md` entradas del 03/10/2026.

Cada sub-paso se audita antes de pasar al siguiente. Verificación manual
obligatoria (`python -m pytest tests -q`, `git status`, `git diff` del
archivo tocado) tras cada tarea de Aider.

### ✅ Phase 2.4 — Reports + integration
**Priority: MEDIUM** · **Cerrada el 03/10/2026**

**Objetivo:** panel de reportes analíticos con gains table, matriz de
clasificación y exportación HTML autocontenido.

**Sub-pasos:**

| Sub-paso | Estado | Alcance |
|---|---|---|
| 2.4.a Diseño estructural | Completada | Pestaña Reports + `reports_panel.py` (placeholder) + 2 claves i18n + tests ajustados |
| 2.4.b Backend de reportes | Completada | `GainsTable` + `ClassificationMatrix` en `backend_v3/reporting.py`; 5 tests con valores verificados a mano |
| 2.4.c.1 Backend de Session | Completada | `get_gains_table` + `get_classification_matrix` en `Session`; 5 tests |
| 2.4.c.2.a Panel funcional | Completada | `reports_panel.py` + 65 claves i18n; sin Export HTML ni cableado |
| 2.4.c.2.b Cableado MainWindow | Completada | 4 señales conectadas + refresh tras entrenar/evaluar/cargar OOT |
| 2.4.c.2.c.1 Export HTML | Completada | QDialog + QTextBrowser + save-as |
| 2.4.c.2.c.2 Limpieza i18n | Completada | 14 claves huérfanas eliminadas |
| 2.4.c.2.c.3 Tests del panel | Completada | 7 tests unitarios en `tests/test_reports_panel.py` |
| 2.4.d Tests E2E + cierre | Completada | 4 tests E2E en `test_e2e_reports.py`; screenshot diferido a 2.4.e |

**Diseño acordado (30/09/2026):**

**`GainsTable`** — salida resumen del modelo:
- `by="leaf"` (default): una fila por hoja, ordenadas por PD ascendente
  (mejor primero).
- `by="bucket", n_buckets=10`: agrupa filas en N buckets ordenados por PD.
  Parametrizable (deciles, veintiles, o N mayor para bases grandes).
- `tie="preserve"` (default, determinista): empates de PD van juntos al
  mismo bucket. `tie="random"` con `seed` disponible como opción explícita
  — nunca default, porque viola el principio de determinismo.
- Orden default: PD ascendente (mejor primero, coherente con convención
  de burós).
- Columnas: score/leaf, total (Int/Cum/Decum), good (Int/Cum/Decum),
  bad (Int/Cum/Decum), bad_rate (Int/Cum/Decum), lift acumulado.
- Totales calculados: KS, ROC (AUC), Gini = 2·AUC−1.
- Nota al pie: `n_excluded` (filas sin PD asignado por `unseen_policy`).

**`ClassificationMatrix`** — matriz 2×2:
- `threshold=0.5` por defecto.
- Parametrizable en la UI (input numérico).
- Extensible a umbral óptimo por costo (IFRS 9, §8.6 de methodology).
- Métricas: TP, TN, FP, FN, precisión, recall, F1, tasa de malos
  capturada.

**UI (`reports_panel.py`):**
- Pestaña nueva después de "OOS/OOT".
- Toggle: partición (OOS / train / OOT).
- Toggle: vista (por hoja / por bucket con N configurable).
- Tabla Qt con `setSortingEnabled(True)`: headers clicables permiten
  reordenar visualmente sin afectar los cálculos Cum/Decum (que se
  computan en backend con el orden natural).
- Botón "Export HTML": QTextBrowser renderiza HTML autocontenido (sin
  assets externos). Portable por email y archivable.
- Sala limpia: cero numpy/pandas/scipy.

**Deudas documentadas para fases futuras:**

- **Fase 3.x — Soporte multiclase en el flujo del árbol.** Los motores
  (CHAID, CRT) ya lo soportan; `TreeBuilder`, `TreeNode.pd_final` y
  `Session.fix_spec` están restringidos a binario. Requeriría cambiar
  el tipo de `pd_final` a vector de K clases. Aplicable a salud,
  ciencias sociales (referente: herramientas estadísticas clásicas de árboles de decisión, hoy descontinuadas).
- **Fase 3.x — Ponderación por muestra.** Para replicar flujo de buró
  (Equifax, Experian) donde la muestra está sesgada y se reajusta por
  pesos. No aplica a TreeGov hoy (*datasets* completos).
- **Fase 3.x — Categorías adicionales.** `Indet`, `Insufficient`,
  `No Perf` como metadatos de población (no entran al modelo). Relevante
  cuando se integre con sistemas de buró.

### ✅ Phase 3.1 — Multiclase (target + TreeNode + TreeBuilder + wizard + MetricsPanel)
**Priority: HIGH** · **Cerrada el 09/10/2026**

**Motivación.** Extiende la *pipeline* de construcción de árboles a targets
con K ≥ 2 clases (antes solo binario). Cubre la capa profunda
(TreeNode/TreeModel/TreeBuilder), la sesión (fix_spec/SessionState), los
consumidores downstream (validation/reporting/stability con bloqueo
explícito hasta Fase 3.5), el wizard multiclase y las alertas
post-entrenamiento en MetricsPanel (badge de Gini negativo + botón de
reversión).

**Sub-pasos:**

| Sub-paso | Estado | Alcance |
|---|---|---|
| 3.1.a | Completada | TreeNode/TreeModel con tuple fields (pd_final/pd_jeffreys/n_events) + class_labels + TreeBuilder.target_class |
| 3.1.b | Completada | Jeffreys multivariante (k_c + 0.5) / (n + K*0.5) + pd_floor renormalizado + reordenamiento canónico (target_class en índice 0) |
| 3.1.c | Completada | Session.fix_spec + SessionState con target_class/class_labels obligatorios + bloqueo C&RT/QUEST con K>2 |
| 3.1.d | Completada | predict_pd devuelve 2D (n_rows, K) + bloqueos K>2 en evaluate_oos/evaluate_oot/get_gains_table/get_classification_matrix |
| 3.1.e | Completada | Wizard multiclase: tabla de clases (label/valor/count/radio de interés) + warning amber si se elige la clase mayoritaria |
| 3.1.f | Completada | MetricsPanel: badge rojo si gini<0 + botón de reversión de clase + handler de reentrenamiento en MainWindow |

**Invariante no negociable.** Para K=2 con target_class=1 y labels
estándar, el modelo producido es numéricamente idéntico al pre-3.1.
Verificado por `test_multiclass_binary_parity`.

**Alcance.** CHAID y CHAID_EXHAUSTIVE son los únicos motores que admiten
K>2 en 3.1; C&RT y QUEST se abren en Fase 3.4. Las métricas y reportes
siguen binarios hasta Fase 3.5.

**Suite: 243/243 PASSED.**

**Referencias:** `docs/3.1_design_multiclass.md`,
`docs/design_decisions.md` §5.2, §5.3, §5.7, §12.1,
`docs/audit_log.md` entradas del 09/10/2026.

### ✅ Phase 3.3 — Population categories (Indet / Insufficient / No Perf)

**Desglose de la Fase 3.3:**

| Sub-fase | Alcance | Estado |
|---|---|---|
| 3.3.a | SessionState + Session: campos, caches, fix_spec, partition, load_oot, reset, describe_population_column | Completada |
| 3.3.b | TreeBuilder: population_col y population_ok_values en fingerprint | Completada |
| 3.3.c | reporting.build_oos_oot_report: rename n_excluded → n_excluded_routing + nuevos contadores de población | Completada |
| 3.3.d | Wizard: combo de población, regla espejo, tabla de valores OK, i18n | Completada |
| 3.3.e | Tests E2E del flujo de población + cierre documental | Completada |

**Cierre de la Fase 3.3.** Las 5 sub-fases (a-e) quedan cerradas el 11/10/2026. La categoría de población es un filtro opt-in declarado en `fix_spec`: filas cuyo valor de columna de población no está en la whitelist declarada se excluyen antes del split, antes del train y antes de la evaluación OOS/OOT; se reportan en `n_excluded_population` y `population_breakdown`. Invariante C1: sin `population_col`, comportamiento idéntico al pre-3.3. Suite: 377/377 PASSED.

### ✅ Phase 3.4 — Multiclass C&RT and QUEST

**Desglose de la Fase 3.4:**

| Sub-fase | Alcance | Estado |
|---|---|---|
| 3.4.a | C&RT multiclase: levantar el bloqueo en Session.train | Completada |
| 3.4.b | QUEST multiclase: Etapa 1 F de K grupos + tie-breaker BF K grupos; Etapa 2 QDA K=2 / barrido Gini K>2; retirar bloqueo; §3.8 en methodology | Completada |

**Cierre de la Fase 3.4.** Las dos sub-fases (a: C&RT; b: QUEST) quedan cerradas el 12/10/2026. Ningún motor bloquea ya targets con K > 2 en Session.train. Los bloqueos downstream (validation, reporting, stability) siguen activos hasta Fase 3.5. Invariante K=2: los motores producen modelos numéricamente idénticos al pre-3.4. *Fingerprint* sin cambios: la conducta multiclase se captura por `class_labels` / `n_classes` desde 3.1. Suite: 384/384 PASSED.

### ✅ Phase 3.5 — Multiclass and weighted reports

**Desglose de la Fase 3.5:**

| Sub-fase | Alcance | Estado |
|---|---|---|
| 3.5.a | validation.py multiclase + desbloqueo K>2 | Completada |
| 3.5.b | reporting.py multiclase + desbloqueo K>2 | Completada |
| 3.5.c | stability + Session: evaluate_oot multiclase | Completada |
| 3.5.d | auditoría de frontend + methodology + cierre documental | Completada |

**Cierre de la Fase 3.5.** Las cuatro sub-fases (a-d) cierran el *pipeline*
completo de validación, reporte y monitoreo a targets multiclase
(K ≥ 2) con composición ponderada. 3.5.a abrió compute_oos_metrics con
D15-D17. 3.5.b abrió build_gains_table y build_classification_matrix
con D18-D20 y cerró el diferido §13.7 para el path multiclase (D13).
3.5.c desbloqueó evaluate_oos, evaluate_oot y get_classification_matrix
a nivel Session (traducción de etiquetas al orden interno en Session,
Z2). 3.5.d auditó el frontend (cero cambios obligatorios; tres mejoras
cosméticas diferidas a H4), publicó las subsecciones §8.11-§8.14 de
methodology y cerró la documentación.

**Invariante no negociable**: para K=2 con weights None o uniformes,
todo el *pipeline* es idéntico bit a bit al pre-3.5, salvo por los campos
aditivos de los DTOs que quedan vacíos (excepto accuracy, poblado en
ambos modos). Suite: 411/411 PASSED.

**Deuda diferida**:
- Tres mejoras cosméticas del ReportsPanel (fila accuracy, fila "n por
  clase", título "clase de interés vs resto" en K>2) se agrupan en el
  rediseño H4.
- Las subsecciones §8.11-§8.14 de methodology.md no cubren todavía el
  ROC one-vs-rest por clase (D8/D17); el DTO expone las K curvas pero
  el documento matemático no las formaliza. Se difiere a la Fase 3.6
  si el caso de uso lo exige.
- ✅ Cerrado el 16/10/2026: los tres cosméticos del ReportsPanel (fila accuracy, fila "n por clase", título multiclase K>2) fueron implementados, testeados (5 tests nuevos, suite 411 → 416) y documentados en docs/audit_log.md entrada del 16/10/2026. Ya no se difieren a H4.

**Traducción de etiquetas al orden interno (Z2).** La traducción
{viejo → índice interno} vive dentro de Session, en el helper privado
_translate_y_to_internal. No toca la firma pública de
compute_oos_metrics ni de stability.py. En K=2 el helper no se
invoca: el camino binario queda intacto bit a bit.

**Asimetría diferida registrada (D13 literal).** [Resuelta el 20/10/2026: D13 cerrada, ver audit_log y design_decisions §13.7] El path binario de
build_gains_table conserva _discrimination_metrics sin ponderar incluso
con pesos; el path multiclase llama a compute_oos_metrics que sí
pondera. La asimetría respeta el invariante no negociable y está
documentada en el diseño §1.2 y en audit_log (entrada 15/10/2026).

### ✅ Phase 3.6 — Public-dataset validation

**Desglose de la Fase 3.6:**

| Sub-fase | Alcance | Estado |
|---|---|---|
| 3.6.a | Diseño del plan de validación (6 datasets UCI, contrato CSV TreeGov-ready, script de descarga con SHA256, fixtures versionadas, informe de validación) | Completada |
| 3.6.b | Script de descarga (scripts/fetch_datasets.py) + fixtures versionadas (tests/fixtures/uci/) | Completada |
| 3.6.c | Tests de integración (tests/test_uci_integration.py) + script de validación (scripts/validate_uci.py) + informe de resultados (docs/validation_results_3.6.md) | Completada |
| 3.6.d | Cierre documental de la fase | Completada |
| 3.6.e | Modo no-bancario (terminología neutral dinámica vía `tr_term`; validación multi-dominio extensiva —marketing, ecología— diferida) | Completada |

**Cierre de 3.6.a (16/10/2026).** El diseño completo vive en `docs/3.6_design_public_datasets.md` (811 líneas). Nueve decisiones D1-D9: tres *datasets* (German Credit, Car Evaluation, Balance Scale) para cubrir tres ejes (binario/multiclase × categórico/ordinal/numérico × balanceado/desbalanceado); script de descarga con verificación SHA256; contrato de CSV "TreeGov-ready"; fixtures completas versionadas en lugar de subset+skip; matriz de costes de German Credit ignorada explícitamente; entregable triple (scripts + informe + tests); Balance Scale permanece ORDINAL; baseline propio + comentario cualitativo de literatura; códigos originales de UCI preservados. Sin cambios de código: `backend_v3/` no se toca.

**Ampliación de alcance (16/10/2026, tarde).** En la sesión del mismo día se decidió ampliar el conjunto de *datasets* de 3 *datasets* (todos bancarios o neutros) a 6 (cuatro dominios: banca, salud, biología, ciencias sociales). Motivo: el README declara seis dominios objetivo (banca, salud, ciencias sociales, marketing, biología, ecología) y 3.6 con 3 *datasets* cubría solo uno. Nuevas decisiones D10 (añadir Breast Cancer WDBC, Iris, Blood Transfusion) y D11 (diferir marketing y ecología a 3.6.e). Detalle en `docs/3.6_design_public_datasets.md` §2.4–§2.7 y `docs/audit_log.md` entrada del 16/10/2026.

**Cierre de la Fase 3.6.** Completada el 16/10/2026. Validación cruzada con 6 *datasets* en 4 dominios. Suite: 422/422 (416 previos + 6 tests de integración UCI).

### ✅ Phase 3.7 — Phase 3 closure + v1.0.0rc1
**Priority: HIGH** · **Cerrada el 18/10/2026**

**Desglose de la sub-fase:**
- 3.7.a: Auditoría de seguridad y privacidad (`docs/security_audit.md` + aviso GUI).
- 3.7.b: Simetrización del KS por pares en multiclase (`validation.py`).
- 3.7.c: Exposición pública de `min_child_weight` en `Session.train` y wizard.
- 3.7.d: Ampliación de tests UCI con CHAID y QUEST (8 tests nuevos).
- 3.7.e: Correcciones pre-release tras auditoría externa (H1, H2, pd_floor K=2).

**Suite:** 431/431 PASSED.

**Referencias:** `docs/audit_log.md` entradas del 18/10/2026.

### ✅ Phase 3.8 — Regulatory attribution correction (v1.0.0rc2)
**Priority: HIGH** · **Cerrada el 19/10/2026**

Corrige la atribución del piso de PD del modo Banking: la referencia
correcta es **BCBS CRE 32.4** (0.05% / 5 bps para corporativos, bancos
y retail), no CRE 20.39 (que regula covered bonds) con 0.03% (Basel II).
Los umbrales de PSI/CSI en `stability.py` se reatribuyen a Siddiqi (2006)
como convención de la industria, no como prescripción de Basilea ni EBA.

| Sub-fase | Estado | Alcance |
|---|---|---|
| 3.8.a | Completada | Backend: default 0.0005 + docstrings + PSI en `stability.py` |
| 3.8.b | Completada | Frontend: i18n + wizard + bug `step2_target_placeholder` |
| 3.8.c | Completada | `scripts/validate_uci.py`: 14 pares + generación del md |
| 3.8.d | Completada | Tests: 16 asertos + 14 fingerprints UCI recapturados |
| 3.8.e | Completada | 3 tests nuevos (hard bound default, fingerprint, spin box) |
| 3.8.f | Completada | Documentación: 15 archivos + bump a `1.0.0rc2` |

**Suite: 434/434 PASSED.**

**Referencias:** `docs/audit_log.md` entrada del 19/10/2026 (tarde);
`docs/validation_results_3.6.md` §Revision notes.

### Phase 6 — Batch scoring and Champion-Challenger

**Status**: Completed (02/11/2026, suite 553/553).
**Priority: MEDIUM**

| Sub-fase | Estado | Alcance |
|---|---|---|
| 6.0.a | Completada | Backend batch: `backend_v3/scoring.py`, `Session.score_batch`, scoring por chunks, imputación congelada, reglas, publicación atómica y protección anti-overwrite. |
| 6.0.b | Completada | Backend Champion-Challenger: DTOs, `Session.compare_champion_challenger`, retador aislado, métricas sobre población común e inmutabilidad del campeón. |
| 6.0.c | Completada | GUI: `frontend_v3/scoring_dialogs.py`, workers, dos diálogos, acciones Analysis, i18n y tabla Ctrl+C → TSV. |
| 6.0.d | Completada | MCP y hardening: `score_batch` y `compare_champion_challenger` en `mcp_v3/tools.py`/`server.py`, 26 tools (27 desde la Fase 7.0 con `calculate_ecl`), JSON estricto, seguridad y cierre documental. |

**Cierre as-built.** Batch scoring conserva una fila por entrada, publica de
forma atómica sin sobrescribir destinos existentes y devuelve un resumen acotado.
Champion-Challenger calcula AUC, Gini, KS, PR-AUC, Brier y Brier Skill sobre la
intersección enrutable por ambos modelos, sin promoción automática. La GUI y MCP
son adaptadores de `Session`; no contienen lógica analítica.

**Diseño:** `docs/6.0_design_batch_scoring.md` §6. **Decisión:**
`docs/design_decisions.md` §21. **Cierre:** `docs/audit_log.md`, entrada de
cierre de la Fase 6.0 del 02/11/2026.

### Phase 7 — IFRS 9 / ECL

**Status**: Completed (02/11/2026, suite 561/561).
**Priority: LOW (depends on integration with banking systems)**

| Fase | Estado | Alcance as-built |
|---|---|---|
| 7 | Completada | Cálculo ECL y staging en backend, diálogo GUI y tool MCP `calculate_ecl`. |
| 7.0.a | Completada | `backend_v3/ecl.py` y `Session.calculate_ecl`: contrato por exposición, Etapas 1/2/3, ECL a 12 meses y de vida, descuento opcional y validación fail-fast. |
| 7.0.b | Completada | `frontend_v3/ecl_dialog.py`, worker, acción en `MainWindow`, i18n EN/ES y resumen con Ctrl+C → TSV. |
| 7.0.c | Completada | Tool MCP `calculate_ecl`, JSON estricto, pruebas E2E y cierre con suite 561/561. |

**Cierre as-built.** La implementación calcula ECL mediante PD × LGD × EAD y
asigna etapas con reglas deterministas y trazables. Backend concentra toda la
analítica; GUI y MCP son adaptadores de `Session`. La PD contable se recibe por
una columna explícita y no hereda silenciosamente el piso regulatorio de
Basilea. El alcance sigue siendo simplificado y no certifica cumplimiento IFRS 9.

**Diseño:** `docs/7.0_design_ifrs9.md` §6. **Cierre:** `docs/audit_log.md`,
entrada de cierre de la Fase 7.0 del 02/11/2026.

### ✅ Phase 3.9 — Interactive and Weighted Pruning
**Status**: ✅ Completed (20/10/2026).

Implementación de la poda coste-complejidad interactiva y ponderada.
- **Diseño aprobado** (20/10/2026): ver `docs/design_decisions.md` §8.5 a §8.7 y `docs/methodology.md` §7.1.
- **Implementado** (20/10/2026): Backend (`pruning.py` ponderado con `w_events`), Session (`get_prune_sequence()`) y GUI (`PruneDialog` cableado en el menú Model). Auditoría forense superada; test E2E del flujo de poda incluido.

### ✅ Phase 3.11 — Rediseño Interactivo y Topología Visual
**Status**: ✅ Completed (25/10/2026). Diseño: `docs/3.11_design_interactive_tree.md`. Recogió lo diferido desde 3.10.b (interactividad visual).

- **3.11.a** Rediseño Base (Tema Colab, Layout Excel, Wizard, Nodos HTML). ✅ Completada (24/10/2026). As-built: `docs/3.11.a_design_colab_theme.md`.
- **3.11.a.1** Hotfix Visual (Toolbar compacta, Wizard Dark/Light, Paso 3 moderno, Nodos sin espacio vacío). ✅ Completada (24/10/2026). Implementados el layout clásico (barra de 8 menús, toolbar `IconOnly` 16×16 con tooltips, panel izquierdo de 3 bloques apilados, pestañas inferiores `TabPosition.South` estilo Excel), los nodos del árbol reescritos de HTML a **QPainter puro** ("hoja de auditoría" 220×126 sin espacio muerto), el tema oscuro forzado en ventanas nativas vía `QPalette` (`apply_palette` + wizard anclado a Fusion/ClassicStyle), las aristas ortogonales con cortes numéricos (NUNCA `bin_0`) y la copia TSV al portapapeles (Ctrl+C) en la tabla de ganancias. Sistema de diseño normativo: `docs/3.11_gui_design_system.md`. Decisiones: `docs/design_decisions.md` §18. Cierre: `docs/audit_log.md` 24/10/2026.
- **3.11.b** Tree Map y Data Viewer. ✅ Completada (25/10/2026). Diseño auditado (correcciones O1–O6): `docs/3.11.b_design_treemap_dataviewer.md`. **3.11.b.1** (Backend Data Viewer: `Session.get_data_preview`, contrato D3 de tipos nativos, dict vacío sin dataset —`design_decisions.md` §18.7) ✅ Completada (25/10/2026, suite 456/456). **3.11.b.2** (Frontend Data Viewer: widget `DataViewer` en `gbDataViewer`, claves i18n `data_viewer_empty`/`data_viewer_truncated`, Ctrl+C → TSV —REGLA 4.1.1— vía `ReportsPanel._copy_selection_to_clipboard`) ✅ Completada (25/10/2026, suite 460/460). **3.11.b.3** (Tree Map: minimapa pasivo en `gbTreeMap` — escena independiente, rectángulos planos por nodo, clic → `centerOn` en la vista principal sin tocar zoom/selección, reconstrucción completa ante cambios del modelo, `fitInView` exclusivo del minimapa, resaltado pasivo del nodo actual — decisión D2) ✅ Completada (25/10/2026, suite 463/463). **3.11.b.4** (Project Explorer: bloque `gbProjectExplorer` del panel izquierdo con el método + fingerprint corto del modelo actual, reseteo a "—" al reconfigurar) ✅ Completada (25/10/2026, suite 464/464). **3.11.b.5** (`pct_global` en la fila Total del `NodeItem`: parámetro obligatorio del constructor, etiqueta `tr("tree_node_total")`, formato `Total (<pct_global>) <n>`) ✅ Completada (25/10/2026, suite 465/465). Siguiente: 3.11.c (Árboles Univariados y Matriz de Costos).
- **3.11.c** Árboles Univariados y Matriz de Costos. ✅ Completada (25/10/2026). Diseño auditado (API como método de `Session`; matriz fuera del fingerprint en esta fase): `docs/3.11.c_design_univariate_cost_matrix.md`. **3.11.c.1** (Backend univariado: `Session.get_univariate_trees(max_depth=3)` — un árbol por predictor con el mismo motor y gobernanza, DTO `predictor`/`gini`/`ks`/`cut_points`, degradación a 0.0 con WARNING) ✅ Completada (25/10/2026, suite 466/466). **3.11.c.2** (Frontend univariado: `UnivariateDialog` con tabla Predictor | Gini | KS | Cortes, Ctrl+C → TSV —REGLA 4.1.1—, Exportar CSV, acción `act_univariate` en el menú Análisis habilitada en TRAINED) ✅ Completada (25/10/2026, suite 468/468). **3.11.c.3** (Matriz de costos N×N: `SessionState.cost_matrix` inmutable, `fix_spec(cost_matrix=...)` con endurecimiento —cuadrada, diagonal 0, valores ≥ 0—, pestaña "Costs" del `AdvancedOptionsDialog` con N=2 fijo —dinámico N×N desde el saneamiento del 25/10/2026—, clave `cost_matrix` en `current_config()`; NO entra en `params_fingerprint` en esta fase — `design_decisions.md` §18.8) ✅ Completada (25/10/2026, suite 470/470). La 3.11.d se cerró el 25/10/2026 (fila siguiente).
- **3.11.d** Menú Contextual e Interactividad. ✅ Completada (25/10/2026). Diseño auditado (Prune Branch sin `Pruner` global; validación del split forzado con `ValueError` sin alterar el estado): `docs/3.11.d_design_context_menu_interactivity.md`. **3.11.d.1** (Backend interactivo: `Session.intervene_node(node_id, action, payload)` con `prune_branch`, `_reindex_tree` BFS —invariante `node_id == index`—, `SessionState.manual_overrides` inmutable, fingerprint sufijado `-iN` —renombrado de `-pN` en el saneamiento del 25/10/2026—) ✅ Completada (25/10/2026, suite 471/471). **3.11.d.2** (Menú contextual del canvas: señal `TreeScene.node_context_menu`, `TreeView.contextMenuEvent`, slot `_on_tree_context_menu` con QMenu Grow/Prune y confirmación `QMessageBox` en BANKING) ✅ Completada (25/10/2026, suite 472/472). **3.11.d.3** (`ManualOverrideDialog` —tabla Time | Node | Action | FP Before | FP After, Ctrl+C → TSV—, botón "Ver Auditoría" del HUD habilitado tras entrenar, 11 claves i18n `menu_tree_*`/`override_*`) ✅ Completada (25/10/2026, suite 474/474). Con esto, la **Fase 3.11 queda completa**. Siguiente: recogida de feedback para la `1.0.0` estable o inicio de la Fase 4.0.

**Nota:** la especificación visual para todas las sub-fases 3.11.a.1 a 3.11.d vive en `docs/3.11_classic_tree_ui_reference.md`.

**Nota (25/10/2026):** se ha aplicado un **Hotfix Visual** post-cierre (tras la Fase 3.6.e) que pule el Tree Map (conectores padre-hijo, etiquetas de `node_id`, selección bidireccional con el canvas principal y hit-test corregido) y el Menú Ver (submenú granular por bloque del panel izquierdo en lugar del toggle global), además del texto de Validación Cruzada del wizard (sin referencias a fases internas). Suite 477/477. Decisión: `docs/design_decisions.md` §18.11; mini-cierre: `docs/audit_log.md` entrada del 25/10/2026. Ampliación (25/10/2026, mini-cierre #3): conectores del minimapa reescritos como `QGraphicsPathItem` ortogonal idéntico al canvas principal (3 segmentos con codo, pluma token `BORDER`) y etiquetas `node_id` con `ItemIgnoresTransformations` (tamaño constante de pantalla visible a cualquier zoom). Suite 478/478. **Nota (25/10/2026, iteración #4-#8):** Tree Map reescrito con layout abstracto desacoplado (cajas 48×30, orientación vertical, colores del prototipo previo) y navegación por `node_id` (`TreePanel.center_on_node`). Sustituye el diseño de coordenadas compartidas que dejaba los números ilegibles en árboles anchos. Suite 478/478. Decisión: `design_decisions.md` §18.11 (actualización). Deuda diferida: paleta propia del minimapa.

### ✅ Phase 3.12 — Model inspection tabs (Rules / Summary / Node cases / Gains)
**Status**: ✅ Completed (14/11/2026, suite 660/660). Diseño:
`docs/3.12_design_analysis_workspace.md`.

| Sub-fase | Estado | Alcance as-built |
|---|---|---|
| 3.12.a | ✅ (617/617) | `Session.get_rules(format, node_id, unseen_policy)` y filtro `node_id` keyword-only en los tres exportadores; `None` preserva la salida previa. |
| 3.12.b | ✅ (621/621) | `Session.get_summary()`: acta DTO nativa con modelo, dataset, partición, gobernanza, validación, intervenciones y bitácora. |
| 3.12.c | ✅ (631/631) | `Session.get_node_cases(node_id, *, partition="train", n_rows=50)`: filas crudas por subárbol y partición, enrutado con matrices imputadas y caché `_df_oot`. |
| 3.12.d | ✅ (643/643) | Pestaña Rules: `RulesPanel`, formatos Markdown/SQL/Python, selección de nodo, copiar/exportar, i18n y refresco desde MainWindow. |
| 3.12.e | ✅ (654/654) | Pestaña Summary: `SummaryPanel` HTML con siete secciones, validación anidada, modo BANKING/RESEARCH, copiar/exportar y refresco transaccional. |
| 3.12.f | ✅ (658/658) | Data Viewer por nodo: selector train/oos/oot/all, `set_session`, `refresh_cases`, restauración del preview al deseleccionar y Ctrl+C → TSV intacto. |
| 3.12.g | ✅ (660/660) | `GainsCharts`: tres curvas QPainter/QGraphicsView (ganancias acumuladas, respuesta y lift) bajo la tabla, con referencias y estado vacío. |
| 3.12.h | ✅ (660/660) | Cierre documental de los 8 artefactos canónicos y verificación final. |

**Cierre as-built.** Las cuatro zonas de consulta son adaptadores de `Session`:
ninguna contiene lógica analítica. Los métodos nuevos devuelven tipos nativos;
el filtro de exportadores es aditivo y no altera fingerprints ni resultados del
modelo. Las curvas de beneficio acumulado y ROI quedan diferidas por requerir la
pantalla de ingresos/gastos por clase (ver `## Deferred`).

### ✅ Phase 4.0 — Export to production (SQL / Python / Markdown)

**Priority: MEDIUM** · **Cerrada el 01/11/2026.**

- **4.0.a** Exportadores SQL y Python (`backend_v3/exporters.py`). ✅ Completada (31/10/2026, suite 532/532).
- **4.0.b** Exportador Markdown (`export_to_markdown`). ✅ Completada (01/11/2026, suite 532/532).
- **4.0.c** Integración en la GUI: 3 acciones en el menú Archivo (`act_export_sql`/`act_export_python`/`act_export_markdown`), wrappers `Session.export_to_{sql,python,markdown}`, `_export_payload` testeable headless, `_save_export` con QFileDialog. ✅ Completada (01/11/2026, suite 532/532).

**Diseño:** `docs/4.0_design_exports.md`. **Decisión:** `docs/design_decisions.md` §19.1. **Cierre:** `docs/audit_log.md` entrada del 01/11/2026.

### ✅ Phase 4.0.1 — Categorical Exporters Unseen Policy
**Priority: HIGH** · **Status: ✅ Completed (02/11/2026, suite 537/537)**
- **4.0.1.a** Paridad SQL/Python en categorías no vistas (modo `"exclude"`). ✅ Cerrada (01/11/2026).
- **4.0.1.b** Implementación de modos `"error"` y `"majority"`. ✅ Completada (02/11/2026, suite 537/537).

**Cierre as-built (02/11/2026).** Los tres exportadores aceptan e implementan
`"error"`, `"exclude"` (default) y `"majority"`. SQL declara la portabilidad
de `ELSE 1/0`; Python aborta con `ValueError` o congela la PD mayoritaria;
Markdown documenta el fallback activo. `_majority_leaf_pd` replica el criterio
de `validation.predict_leaf_assignment` con `n` físico. Diseño y resoluciones
A1–A6: `docs/4.0.1_design_categorical_exporters.md` §5. Decisión:
`docs/design_decisions.md` §19.4. Cierre: `docs/audit_log.md`, 02/11/2026.

### ✅ Phase 5 — MCP layer
**Status**: ✅ Completed (01/11/2026, suite 532/532).
**Priority: MEDIUM**

- MCP (Model Context Protocol) layer for consumption from LLM agents.
  Headless backend as the base; MCP as an adapter (does not replace
  the GUI).
- **5.0.a** Esqueleto headless MCP: paquete `mcp_v3/` — `dto.py`
  (conversor JSON-nativo `_jsonable`; Invariante I-3) y `tools.py`
  (24 `ToolDescriptor` frozen; Invariante I-4). ✅ Completada
  (01/11/2026, suite 532/532).
- **5.0.b** Servidor MCP stdio + entry point: `mcp_v3/server.py` (24
  tools FastMCP; SDK fijado `mcp>=1.0.0,<2.0.0` — la v2 renombra
  FastMCP a MCPServer), `treegov_mcp.py` (consola `treegov-mcp`) y 3
  tests E2E (`pytest.importorskip`). Correcciones empíricas: enums →
  `.name` en `_jsonable`, `n_groups` adaptativo en `evaluate_oos`
  (D20) y 5 DTOs envueltos en `_jsonable` (I-3). ✅ Completada
  (01/11/2026, suite 532/532).
- **5.0.c** Paridad E2E headless: `tests/test_mcp_parity.py` cubre el
  flujo completo vía servidor con CRT, QUEST, CHAID y CHAID_EXHAUSTIVE,
  fingerprints y JSON estricto (I-3). Detectó y cerró H-5.0.c-1: los
  exportadores ahora enrutan splits CHAID continuos por rama consolidada
  (`_merged_bin_branches`; `docs/design_decisions.md` §16.4), con 3
  tests de regresión y paridad de scoring exacta. ✅ Completada
  (01/11/2026, suite 532/532).
- **5.0.d** Auditoría de seguridad MCP (`docs/security_audit.md` §5),
  diseño marcado como implementado (as-built) y quickstart en READMEs.
  ✅ Completada (01/11/2026, suite 532/532). Fase 5.0 cerrada.

**Diseño:** `docs/5.0_design_mcp.md`. **Cierre:** `docs/audit_log.md`
entrada del 01/11/2026.

### ✅ Repo Hygiene (Phase 1) — Limpieza e Higiene del Repositorio
**Status**: ✅ Completed (20/11/2026, commit `3516939` en `main`, suite 660/660 en entorno limpio externo).

Saneamiento estructural derivado de la auditoría integral `F1` (`C1`/`C3`):
- Reducción del espacio en disco de **3.49 GB → 6.12 MB** (99.83% menos) tras migrar la ejecución a un entorno virtual limpio externo (`%LOCALAPPDATA%\venvs\treegov-311`, Python 3.11.9) y eliminar entornos duplicados/contaminados, cachés `__pycache__`, 85 logs históricos, residuos de Aider/Node y el árbol UI legado abandonado (`archive/legacy_ui_sprint3/`).
- Compactación local de objetos Git (`git gc --prune=now`: 1,225 objetos sueltos → 1 packfile de 1.69 MiB).
- Endurecimiento de `.gitignore` y `.aiderignore` (`logs/`, `.env*`, `*.pem`, `*.key`, `.venv*/`, `audit_reports/`, `diff_*.txt`, cachés de linters), normalización LF, des-rastreo de `archive/legacy_docs/` del índice Git y anonimización de rutas locales personales en `AGENTS.md`.

### ✅ MRM Audit Remediation (Phase 2 — Blocks `2A`–`2I`, `v1.0.0rc9`)
**Status**: ✅ Completed (20/11/2026, suite **752/752 PASSED**, release **`v1.0.0rc9`** preparada en rama `release/phase2-biblio-1.0.0rc9`; tag previo `v1.0.0rc8` en GitHub conservado como registro histórico sin subida a PyPI).

Remediación integral y verificación empírica de **16/16 hallazgos críticos (`CRIT-01`–`CRIT-16`)** más cierre completo de **`MEN-05`** (saneamiento bibliográfico total) y sub-hallazgos de **`MAY-10`** del informe `audit_reports/F1_Informe_Ejecutivo_Final.md`:

| Bloque | Hallazgos cerrados | Alcance verificado | Suite |
|---|---|---|---|
| **2A** | `CRIT-01`, `CRIT-04`, `CRIT-12` (parcial) | Fuente única `select_majority_leaf`, paridad exacta `SQL (SQLite) == Python == predict_pd`, identificadores ANSI SQL `"..."`, `None`/`NaN` sin imports, guardas de ciclos/finitud, transparencia multiclase en exportadores y propagación de `unseen_policy` en Champion-Challenger (§27). | 673/673 |
| **2B** | `CRIT-03`, `CRIT-05`, `CRIT-06`, `CRIT-07` | Clasificación estricta Basilea III CRE 32.4 (`BASEL_PD_FLOOR_MIN = 0.0005`, `classify_governance_mode`), cota `pd_floor < 0.5`, `Session.active_tree` conectando `pruned_tree` a todos los consumidores con invalidación de métricas, remapeo de `parent_id` en `_reindex_tree`, atomicidad de `fix_spec`/`train`/`load_oot` (`NaT` y fugas bloqueadas) y propagación de `population_col` al fingerprint (§28). | 683/683 |
| **2C** | `CRIT-02`, `CRIT-15` | Conversión UI `% -> decimal` en `ECLDialog`, `eir >= 0`, `PD = 1.0` obligatorio en Etapa 3 y provisión combinada por etapa (`total_ecl_staged` / `ecl_applicable`); confinamiento MCP `TREEGOV_MCP_ROOT` solo `.csv`, bloqueo de sobrescritura en `score_batch`, validación fail-fast, `RLock`, `_jsonable` completo y Caja Blanca en `treegov_mcp.py` (§29). | 706/706 |
| **2D** | `CRIT-08`, `CRIT-16` | Soporte multiclase $K \ge 3$ extremo a extremo (targets de texto, traducción canónica en `get_gains_table`, `ClassificationMatrix.class_labels`, resolución automática de `target_type` en `Session.train`, matriz dinámica $K \times K$ en GUI/HTML) y endurecimiento SR 11-7 de `ModelWizard` (bloqueo `"No validar"`, resumen CV escapado, validación estricta de matriz de costos sin matriz fantasma) (§30). | 717/717 |
| **2E** | `CRIT-09`, `CRIT-10` | Varianza ponderada de confiabilidad de Kish y raíces Citardauq en QUEST (con guardas de dominio y no secuestro por $F = \infty$), `bonferroni_adjust` sin overflow en escala logarítmica, `_weighted_median` tolerante, rechazo `±inf` en `TrainOnlyImputer`/C&RT/CHAID, Gini normalizado / sumas inversas / varianza centrada (Chan, Golub & LeVeque 1983) y selección Cochran-elegible en Exhaustive CHAID (§31). | 735/735 |
| **2F** | `CRIT-11`, `CRIT-12` | Guardas fail-fast anti-`NaN`/no-finitos en `TreeBuilder`, `splitting`, `validation` y `reporting`; `w_accuracy` binario; Hosmer-Lemeshow OOS *tie-preserving* invariante al orden con `df = G_eff` (Hosmer, Lemeshow & Sturdivant 2013 §5.2.2) y `_HL_EPS = 1e-6`; `StabilityMonitor` (`eps` conectado/validado, `leaf_psi` invariante a escala, `covariate_csi` `(a, b]` + `<MISSING>` + continuas constantes); `evaluate_oot` compatible con CV y `Gini_train <= 0` → `UNDETERMINED` (§32). | 748/748 |
| **2G** | `CRIT-13`, `CRIT-14` | Coherencia metodológica integral SR 11-7 (`methodology.md` incl. §5.4 Atípicos y §8.9bis, `3.10.b_design_chaid_binning.md`, `design_decisions.md`, `api.md`); `TreeNode.gini_impurity` con etiqueta `Impurity (I_G)`; precalculo backend en `GainsRow` y `oot["csi_worst_flag"]`; `import_guard` ampliado a 12 raíces auto-instalado; guardrail AST bidireccional de Sala Limpia; oráculo manual puro en `test_statistics.py` (§33). | 752/752 |
| **2H** | Cierre documental + tag histórico `v1.0.0rc8` | Bump coordinado `1.0.0rc7` → `1.0.0rc8` (`pyproject.toml`, `frontend_v3/__init__.py`) y sincronización integral de los 12 documentos del proyecto + registro de deuda diferida `MAY-01`–`MAY-10` y `MEN-01`–`MEN-08` para Fase 3 (tag `v1.0.0rc8` en GitHub sin subida a PyPI). | 752/752 |
| **2I** | `MEN-05`, parcial `MAY-10` + release `1.0.0rc9` | Saneamiento bibliográfico total (invariante AST de cero cambios de lógica): paridad exacta de 24 referencias académicas + 4 normas regulatorias en `README.md`, `README.es.md` y `docs/methodology.md`; citas faltantes y aclaración MRM sin Rao-Scott/DEFF; eliminación de 5 enlaces muertos a `docs/model_risk_assessment.md` y frase residual `IFRS 9` en `design_decisions.md §9.3`; docstrings/comentarios completos en 14 módulos `backend_v3/` y 6 módulos `tests/`; bump coordinado `1.0.0rc8` → `1.0.0rc9`. | 752/752 |

**Referencias:** `audit_reports/F1_Informe_Ejecutivo_Final.md`; `docs/design_decisions.md` §27–§33; `docs/security_audit.md` §7; `docs/audit_log.md` entradas del 20/11/2026.

## Upcoming phases

Phases 0 through 7.0, 3.12, Repo Hygiene (Phase 1), Full MRM Audit Remediation (Phase 2, 16/16 `CRIT` closed), **Phase 8.0 (Waves 1–4, GUI v2 Architecture & Bimodal MRM Governance)**, **Phase 9.1 (`DEC-52..55`)**, **Phase 9.2 (`DEC-56..65`)**, **Phase 9.3 (`DEC-66..72`)**, **Phase 9.4 (`DEC-73..81`, Interactive Tree Growth, `.tgproj` Persistence & Institutional Polish)**, **Amendments `DEC-82`..`DEC-84`** (MCP hardening, large-scale 30k–595k portfolio hardening, canonical `treegov/` package namespace & PyPI console entry points), and **Pre-v1.0 Final Audit, Bilingual User Manual & Legal Sign-Off (`DEC-85..DEC-93`)** are all **COMPLETED** (**`v1.0.0rc15`**, **`1,073/1,073` passed** across `56` test suites, **`45` MCP tools** synced `45 == 45`, **`EN=1,668 == ES=1,668`**, **`58` manual figures** across bilingual `docs/user_manual.md` / `docs/user_manual.es.md`, **`NOTICE.md` + `license-files` sign-off**, and full 30-topic + manual audit closed under `DEC-93`).

**Immediate Next Milestone Before `v1.0.0` Stable:**
1. **`v1.0.0` Stable Promotion & PyPI Cutover:** After final review of `v1.0.0rc15` (`1,073/1,073` passing across `56` suites, full 30-topic + manual audit closed under `DEC-93`), promote `pyproject.toml` to `1.0.0` (`Development Status :: 5 - Production/Stable`) and publish **`v1.0.0` Stable** on GitHub and PyPI, followed by the **Post-v1.0 Stable — Future Backlog** below.

Remaining non-critical technical debt (`MAY-05`–`MAY-10`, `MEN-02`/`MEN-03`/`MEN-06`/`MEN-08`), deferred items, and release/distribution decisions live in `## Deferred (no blocking current work)` and `## Pending decisions`.

### ✅ Phase 8.0 — GUI v2 Architecture & Bimodal MRM Governance (`COMPLETED — Waves 1–4`)

**Status**: ✅ **`COMPLETED`** (`07/12/2026`, `feat/phase8-ola4`, `treegov 1.0.0rc9` preserved) — design specification closed on `28/11/2026` (`main @ 326e73f`), **Wave 1 (`1A + 1B + 1C`) ✅ COMPLETED (`29/11/2026`, `feat/phase8-ola1`, `781/781`)**, **Wave 2 (`2A + 2B + 2C + 2D`) ✅ COMPLETED (`03/12/2026`, `feat/phase8-ola2`, `834/834`, Human Visual Gate passed)**, **Wave 3 (Ola 3) ✅ COMPLETED (`06/12/2026`, `feat/phase8-ola3`, `869 passed, 0 failed`, `47` duotone SVGs, Amendments `8.0-A1..A3` / `DEC-44..51`)**, and **Wave 4 (Ola 4) ✅ COMPLETED (`07/12/2026`, `feat/phase8-ola4`, `714 passed, 0 failed`, `44` live `frontend_v3/` modules, `47` exact SVGs, `EN=986 == ES=986`, `workbench_shell.py = 550 L`, `0` Clean Room hits)**.

Self-contained normative specification (Clean Room `DEC-29`) anchored at **`docs/8.0_gui_design_system_v2.md`** — now promoted to **`AS-BUILT VIGENTE — PHASE 8.0 COMPLETED (WAVES 1–4)`** — and its six flat modules (`docs/8.0.a`–`docs/8.0.f`) + `docs/8.0_design_session_ledger.md` (`9/9 BR`, `20/20 CB-*`, `16/16 REM`, `51/51 DEC`, `0` open grey zones). The legacy v1 contract `docs/3.11_gui_design_system.md` has been archived to **`archive/legacy_docs/3.11_gui_design_system.md`** with an explicit historical banner.

| Wave | Primary Scope | Tier / Associated Backlog | Status / Exit Gate |
|---|---|---|---|
| **Wave 1** | Backward-compatible `backend_v3/session_state.py` Facade (`442 L`) + `6` `_session_*.py` (`BR-06`), `frontend_v3/view_models.py` (`18` DTOs incl. `ProjectManifestDTO`), `_coordinator_dto_mappers.py`, `session_coordinator.py` (`_sessions: dict[str, Session]` + `12` signals + `CoordinatorTaskWorker` with `RLock`), and `§34` in `docs/design_decisions.md`. | **Tier A (`EXT-01..11`)**: opt-in extensions + MCP parity `P-1..P-5` + 4 read-only tools (`31` total tools) + `validate_registry_sync` in `mcp_v3/tools.py` + `.tgproj` persistence (`backend_v3/project_io.py`, `EXT-11`). | **✅ COMPLETED (29/11/2026, `781/781`, `feat/phase8-ola1`)** — `+29` new tests across 5 files, `0` `TODO(zona_gris)`, `0` `assert`, `0` Qt in backend/MCP/DTOs. |
| **Wave 2** | Visual System v2 (`35` WCAG AA tokens in `theme.py`, `styles.qss` LF, HiDPI SVGs in `icons.py`), tri-state `tr_term` (`DEC-33`), `clipboard_utils.py` (`DEC-08`, formula-safe TSV), parallel multi-tree `WorkbenchShell` (`--v2` / `TREEGOV_UI_V2=1`), `ActionRegistry`/`ActionPolicy`, `ProjectExplorerWidget`, `PropertiesHudWidget`, and `§35` in `docs/design_decisions.md`. | v2.0 baseline (`REM-01/02/03/05/06/11/13/15`, `CB-S2-04..08`, `MEN-02/04/06/07`, `DEC-43`). | **✅ COMPLETED (03/12/2026, `834/834`, `feat/phase8-ola2`, Human Visual Gate passed)** — `+53` new tests, `0` inline hex, `0` `backend_v3` in L3, clean HUD/pill empty state and `&` handling. |
| **Wave 3** | 5-step `ModelWizard` in `9` flat L2 modules (`BR-05`, `DEC-47`, strict visual disabling of inactive branches), interactive `TreeCanvas` (`TD`/`LR`/`RL`), `NodeItem` (`220×110`, `both`/`table`/`chart`, `[-]`/`[+]`), `SelectionController`, `NodeContextMenu`, clean `TreeMapV2Widget` (`QGraphicsView`, no blocking overlay), 4 executive analytical panels (`DataViewerV2`, `SummaryPanelV2` with `QTextBrowser` + `Copy Report`, `GainsRisksPanelV2` with 9 executive columns + 7 sort modes + contextual `Format...` on sub-views `0`/`1` + interactive synchronized `GainsCharts` + `Copy Charts (PNG)` + K-Fold CV stability table, `RulesPanelV2` with executive header band + syntax highlighting + `RulesExportPackager` `BR-03`), `7` safe export flows (`export_utils_v2.py`), `TerminalRuleSelectionDialog`, `_shell_wiring.py`, duotone iconography (`47` exact SVGs, `DEC-48`, `test_svg_icons_inventory_47`), `EN=933 == ES=933`, and `§36` in `docs/design_decisions.md`. | v2.0 baseline (`REM-04/07/10/12/14/16`, `DEC-44..51`, `7` export destinations). | **✅ COMPLETED (06/12/2026, `869 passed, 0 failed`, `feat/phase8-ola3`)** — `+35` new tests, `47` exact SVGs, `EN=933 == ES=933`, `workbench_shell.py = 550 L`, `tests/test_exporters.py` 100% untouched, Clean Room `0` hits. |
| **Wave 4** | Seven pure L2 MRM dialogs & workflows (`prune_dialog_v2.py` with reversible `QUndoStack` CCP pruning, `univariate_dialog_v2.py`, `batch_scoring_dialog.py`, `champion_challenger_dialog.py` with amber `mixed_governance_warning` `DEC-34`, `ecl_dialog_v2.py` strictly `BANKING`-only with Prudential vs. IFRS 9 PIT notice `DEC-34`, `manual_override_dialog_v2.py` with 6 regulatory columns `DEC-31`, `Load OOT` with auto-navigation to `OOS / OOT Stability`, `_shell_mrm_wiring.py`), default v2 GUI (`WorkbenchShell`) promotion in `treegov_gui.py`/`app.py`, retirement of `14` orphan legacy v1 modules (`44` live `frontend_v3/` modules), audited sanitization of `17` legacy v1 test files (`166` cases retired, `22` tests in `test_gui_smoke.py` migrated to v2, `+3` new v2/packaging tests), archival of `docs/3.11_gui_design_system.md` to `archive/legacy_docs/`, promotion of `docs/8.0_gui_design_system_v2.md` to `AS-BUILT VIGENTE`, and `§37` in `docs/design_decisions.md`. | Phase 8.0 closure (`20/20 CB-*`, `test_packaging.py` `7/7`, strict L0–L4 AST isolation, `EN=986 == ES=986`). | **✅ COMPLETED (07/12/2026, `714 passed, 0 failed`, `feat/phase8-ola4`)** — `877 - 166 + 3 = 714 passed, 0 failed` (`41` test files), `44` live `frontend_v3/` modules, `47` exact SVGs, `EN=986 == ES=986`, `workbench_shell.py = 550 L`, Clean Room `0` hits, version `1.0.0rc9` preserved. |
| **Wave 5+** | Independent post-Phase 8.0 algorithmic phases under strict Zero Simulation policy (`DEC-40`). | **Tier B (`ALG-01..07`)**: `BR-07` (`WOE`/`IV`), `BR-08` (`cost_matrix`), `BR-09` (interactive editing *Dormant Spec* `8.0.c` §5.3), `Profit`/`ROI`, surrogates in export, deferred parameters, and `scheme="none"` `RESEARCH`-only. | `4` `DEC-40` gates + `docs/methodology.md` (`P2`) + MCP parity + full suite green. |

### ✅ Phase 9.0 — MRM Modeling & Interactive Tree Workbench (`9.1 ✅ COMPLETED` · `9.2 ✅ COMPLETED` · `9.3 ✅ COMPLETED` · `9.4 + DEC-82..93 ✅ COMPLETED — v1.0.0rc15`)

**Status**: **Phase 9.0 (9.1–9.4 + `DEC-82..DEC-93`) ✅ `COMPLETED (AS-BUILT)`** (release candidate **`treegov 1.0.0rc15`**): **`1,073/1,073` passed** across `56` test suites, **`45` MCP tools** synced `45 == 45`, canonical **`treegov/`** package (`treegov.core`, `treegov.gui`, `treegov.mcp`, `treegov.cli`; console scripts `treegov` / `treegov-gui` / `treegov-mcp`), **`EN=1,668 == ES=1,668`**, **`58` manual figures** across bilingual `docs/user_manual.md` / `docs/user_manual.es.md`, **`NOTICE.md` + `license-files` sign-off**, and full 30-topic + manual audit closed under `DEC-93`. **Next immediate step:** final review of `v1.0.0rc15` → **`v1.0.0` Stable** promotion & PyPI cutover.

Normative Clean Room (`DEC-29`) specification anchored at **`docs/9.0_design_phase9_mrm_and_interactive_workbench.md`** (`AS-BUILT — PHASE 9.1 COMPLETED (DEC-52..55) · PHASE 9.2 COMPLETED (DEC-56..65) · PHASE 9.3 COMPLETED (DEC-66..72) · PHASE 9.4 COMPLETED (DEC-73..81, v1.0.0rc10)`). Ordered progressively from lowest to highest algorithmic and structural complexity under Zero Simulation (`DEC-40`):

| Sub-Phase | Status | Primary Scope | Decisions / Backlog |
|---|---|---|---|
| **Phase 9.1** | **✅ COMPLETED** *(07/12/2026 · `731 passed`)* | **Dialogs, Rules Export & Validation Ergonomics:** `Session.describe_all_variables` + MCP tool #32 (`32 == 32`) + `VariableProfileDTO` + multi-variable master-detail `DefineVariableDialog` (target promoted to Row 1 from menu, `Valid`/`Missing` panels, integrated CHAID `Intervals...`, `REM-06` impact confirmation); persistent `SurrogateRule` on `TreeNode.surrogates` (zero `params_fingerprint` drift) + 6 governed `Rules Format` options (`SQL CASE WHEN`, `SQL Selecting Cases`, `SQL Assigning Values`, `Python`, `Decision IF...THEN` with `use_labels`, `Markdown`) + `Include Surrogates` + aligned `unseen_policy` `("exclude", "majority", "error")` + `COALESCE` + `GovernanceStamp` (`BR-03`); `Gains Format` `Hold sort order constant based on Training Data` (`fixed_label_order`/`hold_training_order`, `#lblGainsOrderLocked` chip); validation scheme `scheme="none"` (`100%` Training, `n_test = 0`, `get_validation_status()`, fail-fast `evaluate_oos()`, active `Load OOT`) with mandatory `UNVALIDATED — 100% Training` MRM warnings (`ValidationStep`, `SummaryPanelV2`, `PropertiesHudWidget`, `OOS / OOT Stability`). | `DEC-52..55`, `§38` (closes `ALG-04`, `ALG-05`, `ALG-07`) |
| **Phase 9.2** | **✅ COMPLETED** *(13/12/2026 · `778 passed`, `36` MCP tools, `45` live `frontend_v3/` modules, `EN=1231 == ES=1231`)* | **Standalone Univariate Screening Studio, Bulk Credit-Scoring Export, Tonal Visual Hierarchy, RESEARCH Parity & Official Brand Identity:** Dedicated `backend_v3/_session_univariate.py` (`UnivariateCancelledError`, `get_univariate_trees`, `run_univariate_study`, `create_univariate_child_session`, `get_univariate_bins_table`, `export_univariate_bins_csv`, `get_univariate_rules_bundle`, `export_univariate_features`, `export_univariate_sql`) + `36` MCP tools (`36 == 36`); multi-scheme screening (`holdout`, leak-free K-Fold `cv` closing `MAY-02`, and warned `none`) with binary/multiclass OvR metrics, readable `split_summary` (zero `bin_N`), and `monotonicity_flag`; standalone non-modal `UnivariateDialog(QMainWindow)` scalable to 1,000+ predictors with safe `QThread` progress/cancellation, explicit target/event majority & modal guards, live theme sync, `RESEARCH` terminology parity, and Workbench tab promotion (`model_scope="UNIVARIATE"` provenance); `UnivariateExportDialog` leakage-free CSV/Parquet/ANSI SQL export (strictly zero `WOE`/`IV`); tonal panel hierarchy, centered `_add_split_block`, `NodeItem` `[-]`/`[+]` clearance, relative-to-root risk coloring, and official brand identity (`frontend_v3/resources/brand/`, `docs/assets/treegov_logo.png`, `load_brand_icon`/`load_brand_pixmap`, `47` SVGs intact). | `DEC-56..65`, `§39` (closes `MAY-02`; upholds `DEC-02`/`DEC-40`/`BR-07`/`BR-08`) |
| **Phase 9.3** | **✅ COMPLETED (AS-BUILT)** *(16/12/2026 · `823 passed`, `38` MCP tools, `46` live `frontend_v3/` modules, `EN=1328 == ES=1328`)* | **Algorithmic Completeness, Extensible Engine Descriptor Architecture & Live MRM Hardening:** Declarative extensible engine descriptor registry (`backend_v3/engine_registry.py`, foundation for post-v1.0 white-box algorithms); native `min_parent_size`; CHAID `Pearson` vs. `Likelihood Ratio` ($G^2$, Agresti 2013), `allow_split_merged` (Kass 1980 §3.4), and `bonferroni_adjust` toggle; C&RT `Twoing` / `Ordered Twoing` (Breiman et al. 1984 §4.3.2–§4.3.3); automated `1-SE` cost-complexity pruning (`auto_prune`, `grow_and_prune`) + explicit `Session.unprune()` undo; active `cost_matrix` & class `priors` (`"training"`, `"equal"`, custom vector, `adjust_priors_by_costs` altered priors) with **mandatory SHA-256 `params_fingerprint` inclusion** (bit-identical defaults); weighted C&RT surrogate agreement $\lambda_w$ and opt-in weighted mass stratification (`stratify_by="weight"`, Graham 1969 LPT) with mass-balance diagnostics; dynamic descriptor-driven `AdvancedOptionsDialog` (`_advanced_tabs.py` with `GenericEngineTab`), `mcp_v3` parity (`38` tools: `list_engines`, `grow_and_prune`), live Summary Section 4 hydration, synchronized algorithm identity, predicted-class node shading, persistent toolbar sample selector, executive `AboutTreeGovDialog`, and `docs/methodology.md` citations (`26` academic + `4` regulatory). | `DEC-66..72`, `§40` (closes `ALG-02` / `BR-08`, `ALG-06`, §13.3/§13.6.2/§18.8) |
| **Phase 9.4 + `DEC-82`..`DEC-84`** | **✅ COMPLETED (AS-BUILT)** *(26–28/12/2026 · **`v1.0.0rc11`** · `952/952` passed, `45` MCP tools, canonical `treegov/` package, `EN=1,610 == ES=1,610`, `47` SVGs)* | **Interactive Tree Growth, Large-Scale Hardening (`DEC-83`), Canonical `treegov/` Package (`DEC-84`) & Institutional Polish:** `TreeBuilder` `prepare`/`grow_from` seam, `treegov/core/_session_structure.py`, interactive node growth/editing (`Grow One Level`, `Grow Branch`, `Remove Branch/Level`, `Move Node Left/Right`, `Select Predictor`, `Select Surrogate`, `Define Split`, `max_depth=0`, reversible snapshot undo/redo, canonical `<base_fp>-iN`), `ORDINAL` mode imputation, `.tgproj` persistence & live rehydration, 2-mode GUI (`BANKING`/`RESEARCH`) + programmatic `CUSTOM` guard, real desktop XML/JSON model export, `Session.reset_session()`, **`45` MCP tools** (`StrictInt`, trained-model guards, compact `SessionState` payloads without raw index arrays, 100% English), large-scale 30k–595k hardening (arbitrary 2-class binary targets, configurable `unseen_policy` on OOS/CV/OOT, `low_memory=False` + categorical normalization, `session_supported_target_types`), canonical `treegov/` namespace (`treegov`, `treegov-gui`, `treegov-mcp`), descriptive Validation & MRM menu labels, 5 MRM diagnostic charts, Master-Detail Algorithm Catalog, institutional Help suite (`26+4` clickable references), 2-tab Univariate Studio, and official transparent Light/Dark brand identity & GitHub banners. | `DEC-73..84`, `§41`–`§44` (closes `ALG-03` / `BR-09`, *Dormant Spec* `8.0.c` §5.3) |
| **Pre-v1.0 Audit & Manual (`DEC-85`..`DEC-93`)** | **✅ COMPLETED (AS-BUILT)** *(**`v1.0.0rc15`** · `1,073/1,073` passed across `56` suites, `45` MCP tools, `EN=1,668 == ES=1,668`, `58` manual figures)* | **Bilingual User Manual, Legal Sign-Off & 30-Topic Pre-v1.0 Audit Closure:** Complete bilingual User Manual (`docs/user_manual.md` / `docs/user_manual.es.md`) with `58` verified figures, `NOTICE.md` + `license-files` packaging sign-off, i18n parity expansion to `EN=1,668 == ES=1,668`, and full 30-topic + manual audit closed under `DEC-93` across `56` test suites (`1,073/1,073` passing). | `DEC-85..93` (ready for `v1.0.0` Stable promotion) |

### ⏳ Post-v1.0 Stable — Future Backlog

Items explicitly scoped beyond `v1.0.0` stable once final review of `v1.0.0rc15` and the formal `v1.0.0` Stable release conclude:

1. **Variable & Value Labels Dictionary Import/Export:** Portable external metadata dictionary (JSON/CSV) to import, validate, version, and export human-readable variable descriptions and coded value labels across `DefineVariableDialog`, `Summary`, `Decision (IF...THEN)` rules, and `.tgproj` manifests without mutating raw dataset values.
2. **Future Extensible Algorithm Families via `EngineRegistry`:** Declarative plug-in support for future white-box algorithm families over `treegov/core/engine_registry.py`, subject to full `docs/methodology.md` provenance, `import_guard` white-box compliance, hand-verified mathematical oracles, and 1:1 `treegov/mcp` parity.

## Deferred (no blocking current work)

### Gains benefit and ROI curves (deferred from Phase 3.12, 14/11/2026)

Las curvas de beneficio acumulado y retorno sobre la inversión requieren una
pantalla para declarar ingresos y gastos por clase, que no existe en TreeGov.
La Fase 3.12 implementó únicamente las tres curvas sustentadas por el DTO
actual (ganancias acumuladas, tasa de respuesta y elevación). Referencia:
`docs/3.12_design_analysis_workspace.md` §5.1–§5.3. No se implementará una
aproximación con supuestos económicos implícitos.

### ✅ PyPI synchronization (Resolved: 1.0.0rc5, 02/11/2026)

La publicación de `1.0.0rc4` (20/10/2026, cambio material de la Fase 3.9) actualizó la página de PyPI con el README ya sincronizado (Fases 0 → 3.9, 438/438 tests). El aplazamiento de los cambios cosméticos posteriores a `1.0.0rc2` quedó cerrado con esa release.

**Desincronización registrada (01/11/2026):** tras el cierre de la Fase 4.0 y las sub-fases 5.0.a–5.0.c, los READMEs del repo reflejaban "Phases 0 → 4.0 complete" (foco Fase 5, capa MCP) y 532/532 tests con fecha 01 nov 2026; la página de PyPI quedó congelada con el README de la subida de `1.0.0rc4`. Los cambios cosméticos (diagrama Mermaid, fecha, conteo de tests) quedaron diferidos a la siguiente release material conforme a la regla del 20/10/2026.

**Resolución (02/11/2026): READMEs y PyPI.** La desincronización quedó resuelta con la publicación de `1.0.0rc5`, que incluye los cambios materiales de la Fase 4.0.1 y sincroniza los READMEs publicados con el estado del repositorio.

**Desincronización posterior a la Fase 7 (02/11/2026):** los READMEs del repositorio reflejan ahora las Fases 0–7 y 561/561 tests; la página de PyPI permanece congelada en el README de `1.0.0rc5` (537/537). Este cierre documental no publica una nueva versión: la sincronización se difiere a la próxima decisión de release conforme al protocolo PyPI.

**Desincronización registrada (10/11/2026, post-`1.0.0rc6`):** el bloque de sincronización documental de los READMEs es cosmético (árbol de directorios con `exporters.py`/`scoring.py`/`ecl.py`, `mcp_v3/` y `treegov_mcp.py`, documentos de diseño 3.6.e a 7.0, nodo `mcp_v3` en el diagrama Mermaid, filas 3.11.e y 2.1.b de la tabla de fases, "over 600 tests", y traducción al inglés de tres bloques que seguían en español). No se publica una nueva versión: la página de PyPI queda congelada en el README de `1.0.0rc6` hasta la próxima release material, conforme a la regla del 20/10/2026. **Pendiente para la próxima release:** verificar el wheel con el comando de `.treegovrules` §"Wheel verification before release" antes del `twine upload`.

**Desincronización registrada (14/11/2026, Fase 3.12 — RESUELTA en `v1.0.0rc9`, 20/11/2026):** la desincronización de READMEs registrada al cerrar la Fase 3.12 queda resuelta con la preparación de la release material **`v1.0.0rc9`** (remediación MRM Fase 2 `2A`–`2I`, 16/16 `CRIT` + `MEN-05` cerrados, 24 referencias simétricas, suite 752/752; nota histórica: `v1.0.0rc8` quedó solo como tag en GitHub sin subida a PyPI). Antes del `twine upload` de `v1.0.0rc9` (ejecutado por el humano tras el merge a `main`), verificar el wheel con el comando de `.treegovrules` / `AGENTS.md` §"Verificación del wheel antes de release".

**PyPI Protocol — `DEC-85`..`DEC-93` & `v1.0.0rc15`:** completion of **`DEC-85..DEC-93`** (`1,073/1,073` passed across `56` suites, `45` MCP tools, `EN=1,668 == ES=1,668`, `58` manual figures across bilingual `docs/user_manual.md` / `docs/user_manual.es.md`, `NOTICE.md` + `license-files` sign-off, and full 30-topic + manual audit closed under `DEC-93`) establishes release candidate **`v1.0.0rc15`**. Next step: final review of `v1.0.0rc15` and promotion to **`v1.0.0` Stable** (`Development Status :: 5 - Production/Stable`) on GitHub and PyPI.

### ⏳ Inventario pendiente de Auditoría Integral F1 — Deuda técnica no crítica diferida a Fase 3 (pre-`1.0.0` estable, registrado 20/11/2026)

Cumplimiento de Regla #7 (`AGENTS.md` / `.treegovrules`). Fuente de verdad: `audit_reports/F1_Informe_Ejecutivo_Final.md` (§3 y §4). Tras cerrar **16/16 hallazgos críticos (`CRIT-01`–`CRIT-16`)** y **`MEN-05`** en la Fase 2 (`2A`–`2I`), los hallazgos mayores y menores remanentes quedan formalmente registrados como backlog de la **Fase 3** previa a `1.0.0` estable:

| ID | Severidad | Resumen de deuda diferida (fuente: `F1_Informe_Ejecutivo_Final.md`) | Estado |
|---|---|---|---|
| `MAY-01` | Mayor | Arquitectura "God Object" y mezcla de responsabilidades (I/O a disco directo en 5 widgets UI; `session_state.py` 2,400+ L, `main_window.py` 1,700+ L, `wizard.py` 1,400+ L; CSV sin protección contra inyección de fórmulas; `QObject` global en `i18n.py`). *Wave 1–4 resolution (07/12/2026):* `session_state.py` Facade (`442 L` + `6` `_session_*.py`), modular v2 GUI (`workbench_shell.py` `550 L`, `44` live `frontend_v3/` modules, `14` legacy v1 monoliths retired), strict L0–L4 AST isolation (`test_packaging.py`), atomic `export_utils_v2.py`, and formula-safe `clipboard_utils.py`. | ✅ Resolved in Phase 8.0 (Waves 1–4) |
| `MAY-02` | Major | Complementary backend robustness (`get_cv_report` mutability, non-deterministic `manual_overrides` timestamps, post-OOT locks, and `get_univariate_trees` K-Fold CV limitations). *Wave 1 + Phase 9.2 resolution (13/12/2026):* `get_cv_report()` hardened with `copy.deepcopy`, ISO-8601 UTC (`timezone.utc`) timestamps in `manual_overrides`, *validate-then-commit* atomicity across `_session_*.py`, and full leak-free K-Fold CV univariate screening delivered in `backend_v3/_session_univariate.py` (`DEC-56`, `DEC-59`). | ✅ Resolved in Phase 8.0 / Phase 9.2 |
| `MAY-03` | Mayor | Concurrencia `QThread` sin locks/`wait()`/`deleteLater()` (`BatchWorker`, `CCWorker`, `ECLWorker`), flujos de recarga/cancelación en `MainWindow`, `time_col` en diálogo OOT, controles/validaciones menores en diálogos y guardas `offscreen` en `QMessageBox`. *Wave 4 resolution (07/12/2026):* legacy `main_window.py`, `scoring_dialogs.py`, and `ecl_dialog.py` retired; all 7 MRM flows migrated to Layer L2 over `SessionCoordinator` / `CoordinatorTaskWorker` with `RLock` and cooperative cancellation. | ✅ Resolved in Phase 8.0 (Wave 4) |
| `MAY-04` | Mayor | Renderizado/escalado en paneles visuales: DFS sin guarda `visited` en `tree_view`/`tree_map`, solapamiento con $K \ge 4$, ordenamiento alfabético de números en `reports_panel`, escala `y_max` en `gains_charts`, fugas de suscripción en `language_bus` (5 widgets) y `tr_term` ante `"CUSTOM"`. *Wave 2–4 resolution (07/12/2026):* strict tri-state `tr_term`, idempotent `_detach_bus()` / `disconnect_language_bus` across all v2 panels and MRM dialogs, proportional Y auto-scaling and interactive crosshair in `gains_charts.py`, numeric sorting in `gains_risks_panel_v2.py` and `univariate_dialog_v2.py`, clean `TreeCanvas`/`TreeMapV2Widget`, and full retirement of legacy v1 widgets. | ✅ Resolved in Phase 8.0 (Waves 2–4) |
| `MAY-05` | Mayor | Desconexión entre `mcp_v3/tools.py` y `mcp_v3/server.py` (metadatos/esquemas), manejo estructurado de errores en herramientas MCP, guarda de ciclos/`DataFrame` en `_jsonable`, paridad de `partition(cv)` y consultas `get_rules`/`get_summary`/`get_node_cases`/`get_cv_report` vía MCP. *Avance Ola 1 (29/11/2026):* paridad `31 == 31` verificada vía `validate_registry_sync`, `partition(scheme, k)` y los 4 tools de lectura (`get_rules`, `get_summary`, `get_node_cases`, `get_cv_report`) cerrados (`EXT-10`); remanente (`_jsonable` ciclos/`DataFrame` y manejo estructurado de errores) diferido. | 🟡 Parcial en Ola 1 / ⏳ Fase 3 |
| `MAY-06` | Mayor | Refactorización de tests tautológicos, oráculos circulares y fixtures residuales heredados en `tests/` (`T1`–`T7`). | ⏳ Fase 3 |
| `MAY-07` | Mayor | Ampliación de cobertura (E2E real con `QTest`, `ECLWorker`/`CCWorker`, ciclo de vida de widgets Qt sin fugas, corrección de fugas de evaluación sobre CSV de train en tests legados y rediseño de `tests/benchmark_1m.py`). | ⏳ Fase 3 |
| `MAY-08` | Mayor | Retiro/archivo definitivo de artefactos legacy locales (`archive/legacy_ui_sprint3/` ya eliminado en Fase 1 y `archive/legacy_docs/` ya des-rastreado del índice Git en Fase 1; pendiente definir política de archivo externo definitiva). | 🟡 Parcialmente resuelto en Fase 1 / ⏳ Cierre Fase 3 |
| `MAY-09` | Mayor | Dependencias declaradas sin uso (`pyarrow`, `openpyxl`), separación de `PySide6` como extra opcional para despliegues headless/MCP, `MANIFEST.in` para `sdist`, entrypoints `treegov`/`treegov-gui` en `[project.scripts]` y endurecimiento de `scripts/*.py`. | ⏳ Fase 3 |
| `MAY-10` | Mayor | Consolidación de contradicciones internas entre `.treegovrules`, `AGENTS.md` y `CONVENTIONS.md` (las 5 referencias muertas a `docs/model_risk_assessment.md` y la frase residual `IFRS 9` en `design_decisions.md §9.3` ya fueron resueltas en Bloque 2I `v1.0.0rc9`; pendiente en Fase 3 solo la consolidación de `.treegovrules`/`AGENTS.md`/`CONVENTIONS.md`). | 🟡 Parcialmente resuelto en 2I / ⏳ Fase 3 |
| `MEN-01` | Menor | Peso en disco (3.49 GB → 6.12 MB) y compactación `.git/` — **resuelto operativamente en Fase 1** (commit `3516939`); mantener vigilancia sobre entornos externos y cachés. | ✅ Resuelto en Fase 1 |
| `MEN-02` | Menor | Brechas de `.gitignore`/`.aiderignore` y LF — parcialmente resuelto en Fase 1 (`3516939`), Bloque 2H (`pyproject.toml` a LF) y **Ola 2 (03/12/2026: `styles.qss` normalizado a LF sin BOM)**; pendiente `[tool.pytest.ini_options]`, reubicar `benchmark_1m.py`, limpiar `.aider.conf.yml` y CI `.github/`. | 🟡 Parcial en Fase 1 / 2H / Ola 2 / ⏳ Fase 3 |
| `MEN-03` | Menor | Rutas absolutas en `AGENTS.md` (anonimizadas en Fase 1) y logs históricos (limpiados en Fase 1); pendiente ruta portable en `test_summary_panel.py` y redacción/rotación de logs `DEBUG` en `imputation.py`. | 🟡 Parcialmente resuelto / ⏳ Fase 3 |
| `MEN-04` | Menor | Limpieza de `styles.qss` (selector duplicado y `TODO`), caché/HiDPI/saneamiento en `theme.py`/`icons.py` y eliminación de colores hexadecimales/fuentes hardcodeadas en módulos UI. *Wave 2–4 resolution (07/12/2026):* `styles.qss` cleaned, `35` WCAG AA tokens in `theme.py`, `47` duotone semantic SVGs cached in `icons.py`, `0` inline hex colors across all `44` live `frontend_v3/` modules, and legacy v1 widgets retired. | ✅ Resolved in Phase 8.0 (Waves 2–4) |
| `MEN-05` | Menor | Saneamiento bibliográfico integral (paridad de 24 referencias académicas + 4 regulatorias en READMEs/`methodology.md`, citas granulares y aclaración sin Rao-Scott/DEFF en los 14 módulos de `backend_v3/` y 6 módulos de `tests/`, cero cambios de lógica AST). | ✅ Resuelto en Bloque 2I (v1.0.0rc9) |
| `MEN-06` | Menor | Deduplicación transversal de helpers en `backend_v3/`, `frontend_v3/` (control común de copia TSV, `QThread`, logging vía `log_config`) y fixtures compartidos en `tests/`. *Avance Ola 2 (03/12/2026):* `clipboard_utils.py` centraliza copia TSV anti-fórmulas (`DEC-08`); remanente en Olas 3–4 y Fase 3. | 🟡 Parcial en Ola 2 / ⏳ Olas 3–4 y Fase 3 |
| `MEN-07` | Menor | Limpieza de 43 claves duplicadas/huérfanas y textos residuales en `frontend_v3/i18n.py` y literales hardcodeados en UI. *Wave 2–4 resolution (07/12/2026):* `0` AST duplicate keys and exact `EN=986 == ES=986` parity in `frontend_v3/i18n.py`; legacy v1 widgets retired. | ✅ Resolved in Phase 8.0 (Waves 2–4) |
| `MEN-08` | Menor | Unificación de idioma inglés en docstrings/excepciones de `backend_v3/`, retiro de código muerto/`assert` en producción y resolución de comentarios `# TODO(zona_gris)` abiertos. | ⏳ Fase 3 |

### ✅ Deudas de higiene documental detectadas en S0 (Fase `8.0` — 4/4 resueltas al cierre de Ola 4, 07/12/2026)

Trazabilidad: `docs/8.0_design_session_ledger.md` §7 y `docs/8.0_gui_design_system_v2.md` §7.1:

1. ✅ **`RESUELTA (29/11/2026)` — `AGENTS.md`:** actualizado conteo residual `660/660` → `752/752`, alineado el checklist de `8` docs de sub-fase / `12` en release completo, incorporadas las 12 raíces bloqueadas, la transición a Antigravity IDE + entorno externo `treegov-311` y la referencia a `docs/8.0_gui_design_system_v2.md` (conservando íntegro el registro histórico de OpenCode/Aider).
2. ✅ **`RESUELTA (29/11/2026)` — `README.md` / `README.es.md`:** corregida la mención residual `"750 tests/pruebas"` → **`752`** (sin otros cambios). **Nota PyPI (Regla #6b `.treegovrules`):** al tratarse de un ajuste puramente cosmético/documental, **no dispara publicación inmediata en PyPI**; la sincronización del README en PyPI se difiere deliberadamente a la próxima release material con cambios de código.
3. ✅ **`RESUELTA (29/11/2026)` — `docs/contexto_para_nueva_sesion.md` / `docs/prompt_para_asistente.md`:** actualizada la referencia a `main @ 326e73f` (`treegov 1.0.0rc9`, rama histórica `release/phase2-biblio-1.0.0rc9` ya integrada en `main`), anonimizadas las rutas personales locales y sincronizado el estado de Fase `8.0` sin reescribir entradas históricas de `docs/audit_log.md`.
4. ✅ **`RESOLVED (07/12/2026 — Wave 4C)` — `archive/legacy_docs/3.11_gui_design_system.md`:** moved to `archive/legacy_docs/3.11_gui_design_system.md` with an explicit historical banner; `docs/8.0_gui_design_system_v2.md` promoted to **`AS-BUILT VIGENTE — PHASE 8.0 COMPLETED (WAVES 1–4)`** and `§34`–`§37` recorded in `docs/design_decisions.md`.

### ✅ Phase 2.1.b — Hardening extras — RESUELTO 03/11/2026 (B2a + B2b)
**Priority: LOW (deferred; resuelto en el bloque del backlog post-Fase 7)**

- Cross-validation scheme (Step 3 combo placeholder already in place).
- Runtime backend-import guardrail in the GUI process (deferred from
  Phase 2.0; the AST smoke check only covers numpy/pandas/scipy).

**Motivo del aplazamiento:** ninguna de estas dos mejoras es bloqueante
para las fases 2.4, 3, 4 o 5. Se retomarán si aparece una necesidad
concreta (por ejemplo, auditoría externa que requiera CV formal, o
incidente que exponga la ausencia del guardrail runtime).

### ✅ Cost-complexity pruning (poda) integration (Resolved: Phase 3.9, 20/10/2026)

Ambas limitaciones quedaron resueltas con la Fase 3.9 (Poda Interactiva y Ponderada): la poda se cableó en la GUI (`PruneDialog`, menú Model) y el error de poda es ponderado (`r_w(t)`) cuando el árbol lleva `w_events`. Ver `docs/3.9_design_interactive_weighted_pruning.md`.

### ✅ E2E test fixture: target con señal real — RESUELTO 02/11/2026 (T12)
**Priority: LOW (deferred; resuelto en el bloque del backlog post-Fase 7)**

El helper `_make_csv` de `tests/test_e2e_mainwindow.py` y
`tests/test_e2e_reports.py` genera un target con relación aleatoria a los
predictores, por lo que el Gini OOS es ruido de pequeña magnitud. Esto
hace que los tests E2E verifiquen el plumbing (flujo, refresco, señales,
transiciones) pero no la analítica real. Mejora pendiente: reemplazar el
fixture por uno con señal real (por ejemplo, `y = 1_{edad >= 40}` con
`edad` como predictor real), conservando la misma forma del CSV
(columnas edad/seg/ratio/default) para no romper los tests existentes.
Se difiere porque ningún test depende hoy de que el Gini sea
significativo.

### ✅ PyPI refresh: publish 1.0.0a2 (Resolved: superseded by 1.0.0rc2)
**Priority: MEDIUM (deferred, target: after Phase 3.3 closes)**

The PyPI page for treegov 1.0.0a1 still shows the README frozen at the
03/10/2026 publication: 199/199 tests and the pre-reframing regulatory
notice. The repo README already reflects 346/346 and the opt-in
governance framing. To update PyPI, publish 1.0.0a2: bump version in
pyproject.toml and frontend_v3/__init__.py, rebuild, twine check, twine
upload, verify with a clean install in an isolated venv. Target: after
Phase 3.3 closes, before Phase 3.4 starts. Not a blocker for 3.3.a.

### ✅ OpenCode token consumption — learning from Fase 3.2 block (10/10/2026)
**Priority: LOW (resolved, no longer blocking).**

Refinamiento del 11/10/2026. El análisis del bloque de la Fase 3.2 (10/10/2026) se completa con las métricas del Caching Overview y el Product Bill de la consola de Moonshot, capturadas el 11/10/2026. Dos lecturas correctas que miden cosas distintas: (a) 93.8 por ciento de los tokens de input vienen de caché (métrica operativamente relevante: mide eficiencia del prefijo cacheado); (b) el peso del Context Caching sobre el coste total del bloque fue 53 por ciento (métrica de coste: mide cuánto del gasto se fue en la capa de caché). La primera es la que importa para decidir política operativa: el caché está prácticamente al techo, y reducir el tamaño del prefijo ya no aporta ahorro significativo. El desglose por producto del rango 04/10 a 10/10 (Beijing) muestra la estructura real del coste: completion (output) 55 por ciento del total, Cache Write 5m 24 por ciento, auto-caching (read) 19 por ciento, Cache Write 1h 1 por ciento, prompt (input fresco) 0.4 por ciento. Los tres levers reales, en orden de impacto: (1) respuestas cortas del modelo, porque el output cuesta cinco veces el input; (2) prompts quirúrgicos que eviten lecturas de archivos enteros, porque el input fresco, aunque barato, se acumula; (3) no romper el TTL de 5 minutos dentro de una sub-fase, porque cada expiración paga write premium. El tier de caché de 1 hora ya está operando sin plugin custom (0.48 USD facturados en el rango). Pendiente diferido: analizar los logs de OpenCode del 10/10 para desglose por tarea con la pestaña Export Records, y evaluar Kimi K2.6 o K2.7-code para tareas simples.

**Causa raíz.** El archivo `opencode.json` tenía el modelo escrito como
`moonshot/kimi-k3` en lugar de `moonshotai/kimi-k3`. OpenCode no
reconocía el nombre del proveedor y caía a un modelo de fallback más
caro en cada llamada al modelo. La evidencia está en los logs de
OpenCode, que mostraban el error literal `Model not found:
moonshot/kimi-k3. Did you mean: moonshotai, moonshotai-cn?`.

**Causas contribuyentes.**

1. La carpeta `.opencode/` del proyecto contenía un `opencode.json` que
   declaraba dos plugins fantasma (`opencode-supermemory` roto y
   `opencode-auto-resume`) que se cargaban en cada arranque, ensuciando
   el log y añadiendo overhead.
2. El plugin `@jimmyyen/opencode-context-cache`, que estabiliza la
   cache key de Moonshot, no estaba instalado. Sin él, la caché de
   prompt no se activaba y cada llamada pagaba la tarifa completa de
   input.
3. La actualización de OpenCode 1.18.32 a 1.18.35 (06/10/2026)
   probablemente introdujo el bug conocido de la opción `setCacheKey`
   en V2 (documentado en el PR #51956 de OpenCode).

**Evidencia empírica (Billing Details de la plataforma Moonshot AI).**

- 2026-10-03: $3.07 (configuración inicial + migración NVIDIA NIM →
  Moonshot directo)
- 2026-10-04: $4.05 (Fase 3.0 + 3.1.a)
- 2026-10-05: $5.14 (endurecimiento Fase 3.1.c, 7 commits)
- 2026-10-06: $13.75 (49% del gasto histórico total; incluye la
  actualización de OpenCode)
- 2026-10-07: $2.16
- Total histórico: $28.12 en Model Inference

Comparación antes/después de la corrección: el 10/10/2026, con la
configuración correcta (`moonshotai` + plugin de caché + plugins
fantasma eliminados), el coste fue $0.68 por 5 tareas más varios
arranques; con la configuración mala (días 05-06/10), el coste era de
~$1.50-2.00 por tarea similar.

**Verificación de gasto fantasma.** Se monitorizó el saldo durante 34
minutos sin actividad (13:15 a 13:49 del 10/10/2026). El saldo
permaneció idéntico ($30.76662) y el Today's Consumption también
($0.68236). No hay gasto fantasma por pings, sesiones latentes ni
procesos huérfanos. Los cargos que aparecían "retrasados" eran
liquidación diferida estándar de Moonshot (10 minutos de retraso del
panel).

**Solución aplicada.**

1. `opencode.json`: cambiado `moonshot/kimi-k3` a `moonshotai/kimi-k3`
   en los campos `model` y `small_model`.
2. Eliminada la carpeta `.opencode/` del proyecto (contenía los plugins
   fantasma).
3. Añadido el plugin `@jimmyyen/opencode-context-cache` al array
   `plugin` del `opencode.json` de la raíz.
4. Eliminada la opción `provider.moonshot.options.setCacheKey` (no
   funcionaba en V2).

**Reglas operativas derivadas (versión refinada 10/10/2026, tarde).**

- Antes de arrancar cualquier cliente CLI, verificar que el nombre del modelo en la configuración coincide exactamente con el nombre que espera el cliente. Un typo produce fallback silencioso a modelos más caros.
- Dentro de cada sub-fase: mantener el cliente abierto, ráfaga sin cerrar entre prompts de código, tests y documentación.
- Al cerrar una sub-fase (commit pusheado): cerrar el cliente. El prefijo vuelve a ser pequeño al reabrir y no arrastra contexto de sub-fases anteriores.
- El cierre documental de una fase se trata como una unidad: los prompts de documentación de cierre van seguidos sin cerrar entre ellos.
- Prompts quirúrgicos: nombrar líneas exactas cuando se edita código. Evitar que el agente lea archivos enteros.
- Instrucciones de respuesta corta: el output del modelo cuesta cinco veces más que el input nuevo.
- Documentar el coste por sub-fase. Referencia de Fase 3.2: dos dólares veintinueve centavos por sub-fase. Si una sub-fase futura excede tres dólares, diagnosticar.
- **Nivel de razonamiento del agente (Fase 3.3).** Default `high`. `max` obligatorio para: (a) cambios de firma de funciones públicas, (b) sub-fases con múltiples archivos, (c) refactors estructurales, (d) depuración de bugs. `low` NUNCA es válido para trabajo técnico. Durante la Fase 3.3.d el nivel quedó en `low` tras una actualización de OpenCode, y produjo 15 fallos evitables (firmas desalineadas, cfgs de test sin actualizar). Verificado el 11/10/2026: `max` detecta estos errores antes de escribir el código.
- **Auditoría de consumidores antes de cambiar firmas públicas.** Cuando una función gana parámetros obligatorios, TODOS sus consumidores deben buscarse y adaptarse en el mismo bloque, no dejarlo para la sub-fase siguiente. Los 15 fallos de 3.3.d provienen de no haber auditado los helpers `_cfg()` de los tests E2E antes de tocar `_train_pipeline`.
- **Un prompt = un archivo, verificación al final del bloque.** La regla de ráfaga se refuerza: una sub-fase completa se manda en ráfaga (todos los prompts seguidos) y se verifica UNA sola vez al final. Enviar prompts de uno en uno con verificación intermedia rompe la caché y multiplica el coste.
- Evaluar modelos más baratos para tareas de bajo razonamiento (documentación, formateo).

**Pendientes abiertos.** Investigar el hueco de dos dólares noventa y siete centavos del bloque 3.2 con la pestaña Export Records del panel de Moonshot. Analizar los logs de OpenCode del 10/10 para desglose por tarea. Evaluar el TTL de una hora de caché (requiere plugin custom). Evaluar Kimi K2.6 o K2.7-code para tareas simples.

### UX findings from first GUI session (13/10/2026) — Deferred
Priority: Low (deferred, not blocking).

La primera sesión de visualización end-to-end de la GUI (13/10/2026) identificó 8 hallazgos de usabilidad y estética. Ninguno es bug funcional. Se documentan aquí como deuda diferida. La fuente de verdad es la entrada del 13/10/2026 en `docs/audit_log.md`.

- H1 — Radio buttons del asistente invisibles (motor en Paso 1, clase de interés en Paso 2). Prioridad Alta. ✅ RESUELTO 18/10/2026 (Fase 3.7.e; ver docs/audit_log.md).
- H2 — Target por defecto del asistente es la primera columna del CSV. Prioridad Alta. ✅ RESUELTO 18/10/2026 (Fase 3.7.e; ver docs/audit_log.md).
- H3 — Botones de mover predictores se ven como texto plano. Prioridad Media. ✅ RESUELTO 22/10/2026 (Fase 3.10.a).
- H4 — Paleta y layout del visor del árbol y del panel de reportes frente al prototipo previo. Prioridad Media. ✅ RESUELTO 22/10/2026 (Fase 3.10.a).
- H5 — Opción Cross-validation del Paso 3 deshabilitada sin explicación al usuario. Prioridad Baja. ✅ RESUELTO 22/10/2026 (Fase 3.10.a).
- H6 — Datos sensibles en logs DEBUG y reports HTML exportados. Seguridad transversal y política de datos para v1.0.0. Prioridad Alta. ✅ RESUELTO 18/10/2026 (Fase 3.7.a).
- H7 — Matriz de clasificación con umbral 0.5 degenerada en targets con baja tasa de eventos. Prioridad Media. ✅ RESUELTO 22/10/2026 (Fase 3.10.a).
- H8 — Tema oscuro demasiado oscuro, sin jerarquía visual entre fondo y paneles. Prioridad Media. ✅ RESUELTO 22/10/2026 (Fase 3.10.a).
- H9 — Fondo blanco nativo del wizard (QDialog/QWizard sin token de tema). ✅ RESUELTO 23/10/2026 (Fase 3.10.a.1).
- H11 — Barra superior negra (ítems de menú y botones de toolbar con fondo nativo del sistema). ✅ RESUELTO 23/10/2026 (Fase 3.10.a.1).
- H12 — Zoom "fit" cae al 3% (`zoom_fit` no respetaba `ZOOM_MIN`). ✅ RESUELTO 23/10/2026 (Fase 3.10.a.1).
- H13 — Nodos ilegibles (etiqueta HTML sin fondo transparente). ✅ RESUELTO 23/10/2026 (Fase 3.10.a.1).
- H14 — CHAID / CHAID_EXHAUSTIVE rechazaban predictores continuos por contrato. ✅ RESUELTO 23/10/2026 (Fase 3.10.b: binning automático por deciles, `bin_edges` en SplitConfig, routing por `np.digitize`).

**Motivo del aplazamiento.** Ninguna de las fases pendientes (3.5, 3.6, 3.7) requiere cerrar estos hallazgos para avanzar. Se planifican en una sub-fase específica de rediseño UX posterior a la Fase 3.5, o como bloque pre-release dentro de la Fase 3.7 en el caso de H6 (seguridad y datos sensibles).

### ✅ Pendiente Aider/build/twine en el .venv del proyecto
**Priority: LOW (resolved 16/10/2026).**

Detectado el 12/10/2026 que aider-chat 0.86.2 (más build 1.6.1 y twine 7.0.0) estaban instalados dentro del .venv del proyecto, violando la regla del 27/09/2026 ("CLI tools via pipx, nunca en el .venv del proyecto"). El pendiente quedó anotado en la conversación pero NO se registró en este roadmap.

Resuelto el 16/10/2026: los tres paquetes desinstalados del .venv. pip check limpio. Suite 416/416. aider --version sigue respondiendo 0.86.2 desde pipx. Los tres binarios de pipx (aider.exe, pyproject-build.exe, twine.exe) siguen operativos en `<HOME>\.local\bin`.

Hallazgo importante: Aider YA estaba correctamente instalado en pipx desde el 28/09/2026. La causa raíz del conflicto fue la instalación de build/twine dentro del .venv el 12/10/2026, que subió packaging 26.0→26.3 y rich 14.3.2→15.0.0, rompiendo los pins de Aider. Aider era víctima, no causa.

Deuda residual: ~100 paquetes huérfanos en .venv (dependencias únicas de Aider/build/twine). No afectan runtime. Reconstrucción limpia del .venv diferida a sesión propia, con pip freeze previo.

Detalle completo en docs/audit_log.md entrada del 16/10/2026.

### ✅ Phase 3.10.b — Alineación CHAID Continuas
**Priority: MEDIUM (closed 23/10/2026).**

Cerrada el 23/10/2026 como alineación del motor CHAID con predictores continuos: binning automático por cuantiles (10 cortes, hasta 11 bins, `np.quantile` + `np.digitize`), nuevo campo `bin_edges` en `SplitConfig`, y routing por rangos numéricos en `TreeBuilder._partition` y `validation.predict_leaf_assignment`. Diseño (con estado as-built §4) en `docs/3.10.b_design_chaid_binning.md` (renombrado el 24/10/2026 desde `docs/3.10.b_design_chaid_continuous.md`); cierre en `docs/audit_log.md` entrada del 23/10/2026.

**Diferido a la Fase 3.11:** la interactividad visual (Tree Map, menú contextual) y el panel inferior de cortes candidatos (WOE/IV/Odds) descrito originalmente para esta sub-fase en `docs/3.10.a_design_ux_ui_redesign.md` §0.2 (renombrado el 24/10/2026 desde `docs/3.10_design_ux_redesign.md`).

### ✅ Barra superior con iconos detallados (estilo clásico 2001) — PARCIALMENTE ABSORBIDO 03/11/2026 (B1)
**Priority: LOW (registered 24/10/2026).**

Barra superior con iconos detallados (estilo clásico 2001) diferido a la Fase 4.0 o posterior.

> Absorbido parcialmente por B1: la toolbar ya usa iconos SVG temáticos (16×16, IconOnly, tooltips). La barra "detallada" de 2001 como pieza diferenciada queda definitivamente cancelada; si se necesita más densidad visual, se evalúa en una iteración visual, no como tarea separada.

### ✅ Iconos SVG personalizados (toolbar y wizard) — RESUELTO 03/11/2026 (B1)
**Priority: LOW (registered 24/10/2026, post-mortem 3.11.a.1).**

La toolbar y el wizard usan iconos estándar de Qt (`QStyle.StandardPixmap`, `main_window.py:382-406`, `wizard.py:116`). El autor definirá un set de iconos SVG propios (coloreables vía tokens de tema) para la toolbar y el wizard en una fase futura. Referencia visual: `docs/3.11_classic_tree_ui_reference.md` §1. Divergencia as-built ya registrada en `docs/3.11.a_design_colab_theme.md` §7 (ítem 1).

> Cerrado en el bloque B1: 22 SVG de Bootstrap Icons v1.11.3 (MIT) en `frontend_v3/resources/icons/`, helper `frontend_v3.icons.load_icon(name, theme)` con sustitución de `currentColor`, script reproducible `scripts/fetch_icons.py`. Toolbar y wizard ya no usan `QStyle.StandardPixmap`. Ver `docs/audit_log.md` 03/11/2026.

### ✅ Copiado TSV en PruneDialog — RESUELTO (25/10/2026)
**Priority: LOW (registered 24/10/2026, post-mortem 3.11.a.1; resolved 25/10/2026).**

La tabla del diálogo de poda (`frontend_v3/prune_dialog.py`, `PruneDialog._table`) soporta Ctrl+C → TSV desde el 25/10/2026: `ReportsPanel._copy_selection_to_clipboard` se refactorizó a `@staticmethod` (firma `(table: QTableWidget) -> None`) y el diálogo cablea un `QShortcut(QKeySequence.StandardKey.Copy, ...)` con contexto `WidgetWithChildrenShortcut`. Hallazgo de implementación: el fallback "sin selección → toda la tabla" dejó de usar `selectAll()` (no-op en `SelectionMode.SingleSelection`, el modo del diálogo) y ahora itera las celdas directamente — comportamiento idéntico en la tabla de ganancias. Cobertura: `tests/test_prune_dialog.py::test_prune_dialog_copy_tsv_to_clipboard`.

### ✅ Validación cruzada (Wizard, Paso 3) — RESUELTO 03/11/2026 (B2a)
**Priority: MEDIUM (registered 24/10/2026, post-mortem 3.11.a.1; backend diferido a la Fase 2.1.b).**

El radio "Cross-validation" del Paso 3 del wizard (`wizard.py:764`, `rbSchemeCV`) es seleccionable pero presentacional: al marcarlo se muestra el aviso `step3_cv_notice` ("La validación cruzada estará disponible en la Fase 2.1.b.") y `current_config()` sigue emitiendo la fracción de holdout, porque el backend (Session.partition → train) SIEMPRE aplica el holdout estratificado y no existe flujo de CV (`TODO(zona_gris)` en `wizard.py:746-750`). La deuda real es de backend (Fase 2.1.b, ya registrada arriba como "Hardening extras"); este asiento la vincula al control de UI que la expone.

> Cerrado en el bloque B2a: `stratified_kfold` + `Session.partition(scheme="cv", k=...)` + wizard con selector k + `Session.get_cv_report`. Ver `docs/audit_log.md` 03/11/2026.

### ✅ Bloque de Saneamiento Post-Auditoría Externa (ZG-1, ZG-2, ZG-3, ZG-5 + fugas frontend) — RESUELTO (25/10/2026)
**Priority: MEDIUM (detectado y resuelto el 25/10/2026, mismo bloque).**

Los ítems provenían de una auditoría externa posterior al cierre de la Fase 3.11 y se resolvieron en el mismo bloque (nunca llegaron a vivir como deuda abierta en esta sección; se registran aquí como resueltos siguiendo la convención ✅ de la sección Deferred):

- **ZG-1** — Colisión de fingerprint: el sufijo de intervención manual `-pN` de `Session.intervene_node` colisionaba con el sufijo de poda `-p{alpha}` de `pruning.py`. Renombrado a `-iN` (`backend_v3/session_state.py`; test `test_intervene_prune` actualizado).
- **ZG-2** — Matriz de costos del wizard fija a N=2 → dinámica N×N: `PredictorsPage.n_classes()`, kwarg `n_classes` en `AdvancedOptionsDialog`, wiring en `GovernancePage._open_advanced_options` (`frontend_v3/wizard.py`).
- **ZG-3** — Parámetros del `train()` principal no propagados a los árboles univariados → `Session._last_train_params` consumido por `get_univariate_trees` (`backend_v3/session_state.py`).
- **ZG-5** — `np.digitize` sin `right` en binning/routing CHAID → `right=True` (intervalos `(a, b]`) en `chaid_engine.py`, `tree_builder.py` y `validation.py`, alineado con la convención ya documentada en `docs/methodology.md` y `tree_view.py`.
- **Fugas frontend** — `esc()` del reporte HTML migrado a `html.escape(quote=True)` (`reports_panel.py`); `closeEvent` con disconnect del `language_bus` en `DataViewer` (`data_viewer.py`).

Suite 474 → 475 (nuevo `tests/test_wizard.py::test_wizard_cost_matrix_multiclass`). Cierre: `docs/audit_log.md` entrada del 25/10/2026 (mini-cierre).

### ✅ Bloque A1 + A3 (gobernanza HUD + i18n HUD) — RESUELTO (31/10/2026)
**Priority: MEDIUM (detectado y resuelto el 31/10/2026, mismo bloque; commit `4f7196b`).**

Los ítems provenían de la auditoría del 31/10/2026 y se resolvieron en el mismo bloque (convención ✅ de la sección Deferred):

- **A1** — HUD de gobernanza stale tras poda / intervención / inversión del fingerprint: `_on_prune`, `_on_tree_context_menu` (rama `act_prune`, extraída al helper testeable `_execute_prune_branch`) y `_on_inversion_requested` actualizan `_hud_lbl_gov_fp` (y `_hud_lbl_gov_mode` en inversión) (`frontend_v3/main_window.py`).
- **A3** — i18n del HUD incompleto: las 12 etiquetas de los formularios del HUD pasan a `QLabel` con `tr()` en `retranslate_ui`; `"N groups"` pasa por `tr("tree_groups")`; corrección ES `hud_lbl_bad_rate` → "Tasa de malos:" (`frontend_v3/main_window.py`, `frontend_v3/i18n.py`).

Suite 478 → 480 (tests nuevos: `test_e2e_context_menu_prune_updates_hud`, `test_hud_labels_translated`). Cierre: `docs/audit_log.md` entrada del 31/10/2026.

### ⏳ Dataset real no-bancario (Wholesale Customers, UCI)
**Priority: LOW (diferido por ZG-3 del diseño 3.6.e, registrado 25/10/2026).**

La Fase 3.6.e se validó con un fixture sintético no-bancario (`edad`, `presion`, target `enfermo`; `tests/test_e2e_non_banking.py`). La integración del dataset real Wholesale Customers (UCI) para la validación multi-dominio extensiva (marketing/ecología, decisión D11 del diseño 3.6) queda diferida a la 1.1.0 o posterior. Ver `docs/3.6.e_design_non_banking.md` §3 (ZG-3).

### ✅ Término neutro para `reports_matrix_bad_capture_rate` en RESEARCH — RESUELTO 03/11/2026 (A1)
**Priority: LOW (registrado 25/10/2026; resuelto en el bloque del backlog post-Fase 7).**

El export HTML en modo RESEARCH mantiene la etiqueta bancaria "Bad capture rate" (`reports_matrix_bad_capture_rate`): requiere una clave i18n neutra propia (p. ej. `term_research_capture_rate`). `TODO(zona_gris)` en `frontend_v3/reports_panel.py::_term_report_label`. No afecta a los asertos del E2E (`"Bad rate" ∉ html` pasa: "Bad capture rate" no contiene la subcadena).

### ✅ Paleta propia del Tree Map — RESUELTO (31/10/2026)
**Priority: LOW (registrada el 25/10/2026; resuelta el 31/10/2026).**

El minimapa ahora usa los tokens de `PALETTES` (Design System §2.1) en
lugar de colores hardcodeados del prototipo. Además, la reescritura
desde cero (A2, `docs/3.11.e_design_treemap_rewrite.md`) cierra la deuda
de Clean Room: cero código del prototipo.

**Nota PyPI (regla del 20/10/2026):** los cambios en `README.md` / `README.es.md` de este bloque son cosméticos (conteo 477→478); no disparan una nueva release. PyPI sigue en `1.0.0rc4` hasta la próxima release material.

### ✅ ZG-C — Tests del exportador Markdown — RESUELTO (01/11/2026)
**Priority: LOW (registrado y resuelto el 01/11/2026, mismo bloque).**

La Fase 4.0.b se cerró el 01/11/2026 con suite 532/532 sin añadir tests para `export_to_markdown` (deuda silenciosa: el exportador existía pero no estaba verificado empíricamente). Los 4 tests nuevos de `tests/test_exporters.py` (P5 de la Fase 4.0.c) cierran la deuda: header/fingerprint/method, rama de threshold, probabilidades por hoja, firma sin imputer. Cierre: `docs/audit_log.md` entrada del 01/11/2026 (Fase 4.0.c, hallazgo #4).

### ✅ Backlog post-Fase 7 — Zonas grises detectadas el 02/11/2026 — CERRADO 03/11/2026

Detectado en auditoría forense del 02/11/2026. Cubre las 52 deudas no capturadas por la suite 561/561. Registrado como backlog oficial post-Fase 7. Plan de resolución en 8 bloques documentado en docs/scripts_design.md y docs/gui_i18n_governance_design.md; los bloques de código puro se documentan al ejecutarse en docs/audit_log.md.

| ID | Categoría | Descripción corta | Estado |
|----|-----------|-------------------|--------|
| T1 | Docs | prompt_para_asistente.md stale (553/553, próximo paso Fase 7) | ✅ Resuelto (02/11/2026) |
| T2 | Docs | contexto_para_nueva_sesion.md "cerró Fase 6 con 553/553" en Estado de release | ✅ Resuelto (02/11/2026) |
| T3 | Docs | AGENTS.md con bloques duplicados (opencode.json + plugin caché ×2) | ✅ Resuelto (02/11/2026) |
| T4 | Docs | ❌ Falso positivo (opencode.json real no tiene doble -free) | ✅ Resuelto |
| T5 | GUI | ECLDialog sin i18n ni retranslate_ui; test congela literales ES | ✅ Resuelto |
| T6 | GUI | BatchScoringDialog y ChampionChallengerDialog sin retranslate_ui ni language_bus | ✅ Resuelto |
| T7 | GUI | BatchWorker.progress señal muerta (declarada y nunca emitida) | ✅ Resuelto |
| T8 | GUI | ChampionChallengerDialog omite CHAID_EXHAUSTIVE en combo; no expone n_groups ni challenger_params | ✅ Resuelto |
| T9 | GUI | HUD sin set_governance_mode; RESEARCH sin cobertura en ReportsPanel/MetricsPanel | ✅ Resuelto |
| T10 | GUI | _on_tree_context_menu con confirmación BANKING en español hardcodeado | ✅ Resuelto |
| T11 | Backend | _last_train_params sin max_depth; D9 no se cumple en compare_champion_challenger | ✅ Resuelto (02/11/2026) |
| T12 | Docs | _make_csv E2E genera target ruido, no 1_{edad>=40} | ✅ Resuelto |
| T13 | Docs | docstring stale en test_e2e_mainwindow.py ("5 tests") | ✅ Resuelto |
| T14 | Docs | cost_matrix inconsistente entre fixtures de test; cfg canónico no unificado | ✅ Resuelto |
| T15 | GUI | step2_subtitle dice "binary target" con target K>=3 | ✅ Resuelto |
| F1 | Scripts | fetch_datasets.py idempotencia prometida no implementada | ✅ Resuelto |
| F2 | Scripts | fetch_datasets.py escribe en tests/fixtures/uci/ en lugar de data/uci/ | ✅ Resuelto |
| F3 | Scripts | fetch_datasets.py line.split(sep) sin csv.reader | ✅ Resuelto |
| F4 | Scripts | fetch_datasets.py target_map={} silencioso en blood_transfusion | ✅ Resuelto |
| F5 | Scripts | fetch_datasets.py sin logging estructurado | ✅ Resuelto |
| F6 | Scripts | fetch_datasets.py sin reintentos en urlopen | ✅ Resuelto |
| F7 | Scripts | workflow de actualización de hashes hardcoded no documentado | ✅ Resuelto |
| F8 | Scripts | fetch_datasets.py rutas relativas al cwd (sin __file__) | ✅ Resuelto |
| U1 | Scripts | update_readme_date.py fallo silencioso si el regex no matchea | ✅ Resuelto |
| U2 | Scripts | update_readme_date.py no atómico entre README.md y README.es.md | ✅ Resuelto |
| U3 | Scripts | update_readme_date.py solo actualiza fechas marcadas con 📅 | ✅ Resuelto |
| U4 | Scripts | update_readme_date.py sin --check / dry-run | ✅ Resuelto |
| U5 | Scripts | update_readme_date.py sin guarda de retroceso temporal | ✅ Resuelto |
| U6 | Scripts | update_readme_date.py path anclado a scripts/ | ✅ Resuelto |
| V1 | Scripts | validate_uci.py n_groups=10 sin adaptación (falla con test<50 binario) | ✅ Resuelto |
| V2 | Scripts | validate_uci.py target_type implícito BINARY en car/balance/iris (K>2) | ✅ Resuelto |
| V3 | Scripts | validate_uci.py narrativa _QUALITY/_REVISION hardcoded | ✅ Resuelto |
| V4 | Scripts | validate_uci.py revision notes congeladas en rc2 | ✅ Resuelto |
| V5 | Scripts | validate_uci.py sin --check ni guarda de git status | ✅ Resuelto |
| V6 | Scripts | validate_uci.py degradación silenciosa a None (exit 0) | ✅ Resuelto |
| V7 | Scripts | validate_uci.py CHAID solo 2/6 datasets (cobertura desbalanceada) | ✅ Documentado como TODO / Diferido |
| V8 | Scripts | validate_uci.py accuracy mezcla semántica binaria y multiclase | ✅ Documentado como TODO / Diferido |
| V9 | Scripts | validate_uci.py target_class multiclase sin justificar (car usa la mayoritaria) | ✅ Resuelto |
| V10 | Scripts | validate_uci.py pd_floor implícito en CONFIGS | ✅ Resuelto |
| V11 | Scripts | validate_uci.py FIXTURES relativas al cwd | ✅ Resuelto |
| V12 | Scripts | validate_uci.py sys.path anclado a scripts/ | ✅ Resuelto |
| P1 | Proceso | los tres scripts sin tests en pytest (tests en tests/test_scripts.py) | ✅ Resuelto |
| P2 | Proceso | scripts/ ausente en árboles de README.md/README.es.md (ver READMEs) | ✅ Resuelto |
| P3 | Proceso | scripts/ no empaquetado en pyproject.toml (consistente, no bug) | ✅ Resuelto |
| P4 | Proceso | scripts/ sin guarda de escritura en data/ o archive/ | ✅ Resuelto |
| N1 | Backend | target_type no entra en _fingerprint y no se valida contra K | ✅ Resuelto (02/11/2026) |
| N2 | Backend | crt_engine._rates_cls para K=2 usa clase 1 sorted, no target_class | ✅ Resuelto (02/11/2026) |
| N3 | Docs | test_mainwindow_wizard_config_trains usa cfg que el wizard nunca produce | ✅ Resuelto |
| N4 | Docs | test_uci_integration._check_dataset solo verifica gini>0.3 | ✅ Resuelto |
| N5 | Docs | test_wizard_finish_emits_config sin provider emite target_class=None | ✅ Resuelto |
| N6 | GUI | ECLDialog/scoring_dialogs sin tests de error (_on_error, _on_worker_failed) | ✅ Resuelto |
| N7 | GUI | scoring_dialogs test mockea BatchWorker/CCWorker (sin E2E real) | ✅ Resuelto |
| N8 | Docs | _FakeDialog de test_advanced_options no distingue wiring de comportamiento real | ✅ Resuelto |
| A1 | Docs | Término neutro capture_rate en RESEARCH | ✅ Resuelto (cdf6de4) |
| B2b | GUI | Guardrail de imports en frontend_v3 | ✅ Resuelto (f9e1c73) |
| B2a | Backend | Cross-validation k-fold estratificado | ✅ Resuelto (este commit) |
| B1 | GUI | Iconos SVG propios (Bootstrap Icons v1.11.3) en toolbar y wizard | ✅ Resuelto (commit 5681386) |

### ⏳ Acciones interactivas Grow Tree / Select Predictor / Define Split

El menú contextual del nodo (`frontend_v3/main_window.py`,
`_on_tree_context_menu`) muestra las tres acciones con sus reglas de
habilitación, pero **solo `prune_branch` tiene backend**. Las otras tres
quedan como `TODO(zona_gris)` en el código: requieren el crecimiento
interactivo nodo a nodo del `TreeBuilder` (crecer/seleccionar/definir un
split sobre un nodo concreto, no solo el entrenamiento batch completo).
Diseño: `docs/3.11_design_interactive_tree.md` §5 y §6; decisión:
`docs/design_decisions.md` §18.9 (consecuencia).

### ⏳ Multi-modelo en Project Explorer y selector de `n_rows`

Deuda registrada en `docs/3.11.b_design_treemap_dataviewer.md` §7 que
sigue abierta:

- **Multi-modelo en el Project Explorer** (D1 de ese diseño): el bloque
  `gbProjectExplorer` muestra un único modelo activo (método +
  `params_fingerprint[:8]`). Comparar varios modelos exige soporte
  multi-árbol en `Session`, que no existe.
- **Selector de `n_rows` en la UI** (D3): `Session.get_data_preview(n_rows=50)`
  ya acepta el parámetro, pero el `DataViewer` usa el default fijo; el
  selector en pantalla no está implementado.

### ⏳ Tooltip de `PredictorType` en el wizard

`ModelWizard._make_item` (`frontend_v3/wizard.py`, `TODO(zona_gris)` en la
línea 393) mantiene pendiente el tooltip que explique al analista qué
implica declarar un predictor como CONT / ORD / NOM. El tratamiento de
tipos está implementado y testeado; falta solo la ayuda contextual.

### ⏳ Guardrail AST para `mcp_v3/`

`mcp_v3/` (`dto.py`, `server.py`, `tools.py`) no importa hoy ni Qt ni
`frontend_v3/`: sus únicos imports externos son `backend_v3`, el SDK de MCP
(`mcp.server.fastmcp`), numpy/pandas y stdlib. Esa separación **no** está
protegida por un test: el guardrail AST actual
(`tests/test_gui_smoke.py::test_frontend_clean_room`) solo recorre
`frontend_v3/`. Deuda detectada el 10/11/2026 al sincronizar
`CONVENTIONS.md`; cerrarla exige un test equivalente que recorra `mcp_v3/` y
falle ante imports de PySide6/Qt. Impacto: bajo (la capa es headless por
diseño y el paquete no arrastra Qt), pero una regresión futura solo la
detectaría la revisión manual.

### ⏳ Screenshot automatizado de la GUI

Deuda detectada en el cierre de la Fase 2.4 (03/10/2026) y nunca
registrada en este roadmap. La captura del panel de reportes en pantalla
real se difirió a una sub-fase 2.4.e que no llegó a planificarse.
Impacto: bajo (los tests E2E cubren el flujo; falta solo evidencia visual
automatizada para el informe de release). Cierre propuesto: script
*headless* con `QT_QPA_PLATFORM=offscreen` que capture el panel principal
a PNG; se puede ejecutar en el bloque de release de la 1.0.0 estable.

### ✅ Panel de cortes candidatos (superado por DEC-58 y DEC-74/DEC-77)

La propuesta histórica basada en `WOE`/`IV` (`docs/3.10.a_design_ux_ui_redesign.md`
§0.2) quedó **superada por diseño**: `WOE`/`IV` fueron excluidos de forma
permanente (`DEC-58`, reemplazados por `pd_<var>` y `logit_pd_<var>` calibrados
y seguros en frontera), y la inspección ordenada de cortes candidatos por nodo se
implementó sin `WOE`/`IV` en la Fase 9.4 mediante el diálogo interactivo
`Select Predictor` (`frontend_v3/select_predictor_dialog.py`) respaldado por
`Session.list_node_candidates` y la herramienta MCP `list_node_candidates`
(`DEC-74`, `DEC-77`).

### ⏳ Líneas surrogate punteadas en el canvas

`docs/3.11.a_design_colab_theme.md` §7 punto 3 registra que las líneas de
surrogate se difirieron a 3.11.b/d y nunca se implementaron (3.11.b y
3.11.d se cerraron el 25/10/2026; 3.11.e reescribió el TreeMap sin
abordarlas). Los surrogates existen en backend
(`backend_v3/crt_engine.py`), pero el canvas dibuja todas las aristas con
pen sólido `BORDER`. Impacto: bajo (visual; los surrogates siguen siendo
consultables vía `Session`). Sin fase asignada.

## Recorded architectural decisions

- **GUI**: PySide6 (not Streamlit). Reason: banking data confidentiality
  policy; data must not leave the analyst's desktop.
- **MCP**: added as an adapter in Phase 5; it does not replace the GUI.
- **White box**: sklearn/statsmodels/xgboost/lightgbm/catboost are forbidden.
- **Gini**: convention 2·AUC − 1 (credit scoring).
- **License**: Apache 2.0.
- **AI provider (dev-time only)**: Moonshot AI directo (Kimi K3) desde
  el 03/10/2026. No afecta al producto ni al runtime; es exclusivamente
  la herramienta de asistencia durante el desarrollo. Ver `AGENTS.md`.
- **Phase closure documentation: never deferred** (registrada el
  09/10/2026):
  - **Regla**: cuando una sub-fase cierra (commit pusheado, suite
    verde), la actualización de `docs/audit_log.md`, `docs/roadmap.md`
    y `docs/estado_proyecto.md` se hace EN EL MISMO BLOQUE de trabajo,
    no en una "sesión documental" aparte.
  - **Motivo**: aplazar la documentación desincroniza los documentos de
    contexto (`docs/contexto_para_nueva_sesion.md`,
    `docs/prompt_para_asistente.md`) respecto al estado real. Esto ya
    ocurrió en las sub-fases 3.1.d y 3.1.e: los commits `ef486d6` y
    `e44de70` se pushearon el 09/10, pero los documentos de contexto
    seguían hablando de "3.1.d/e pendientes" y de suite 206/221 cuando
    la suite real era 238. El coste se materializó al abrir un chat
    nuevo: hubo que reconstruir el estado cruzando git log + audit_log
    + salidas de PowerShell, consumiendo tiempo de trabajo técnico.
  - **Excepciones documentadas (solo dos)**: (a) indisponibilidad del
    servidor del proveedor de IA (504/timeout/quota); en ese caso, la
    entrada de audit_log y el sync de documentos se hace en cuanto el
    servicio vuelva, con nota explícita de la excepción; (b) cambios
    triviales de una línea que se commitean con el bloque mayor y se
    documentan en la misma entrada consolidada.
  - **Verificación obligatoria**: al cerrar cada sub-fase, además de
    pytest, `git status` y `git diff --stat`, se ejecuta un checklist de
    sincronización: `roadmap.md` refleja el estado,
    `estado_proyecto.md` refleja la suite real,
    `contexto_para_nueva_sesion.md` refleja el próximo paso,
    `prompt_para_asistente.md` refleja la herramienta activa. Si alguno
    no refleja el estado real, la sub-fase NO se considera cerrada.
  - **Contexto histórico**: la migración a OpenCode + Kimi K3 con key
    propia (sin la capa intermedia de NVIDIA NIM) elimina la causa
    técnica que históricamente forzaba aplazamientos (los 504
    recurrentes de NIM). A partir de ahora no hay excusa técnica para
    aplazar la documentación de cierre.
  - **Referencias cruzadas**: `docs/audit_log.md` entradas del
    09/10/2026 (migración OpenCode, hallazgo de caché), `.treegovrules`
    (política "no dejar cabos sueltos").
- **Toda deuda detectada se registra en el roadmap (16/10/2026).** Cuando se detecta una deuda técnica o un pendiente, se registra en este documento (sección Deferred o Pending decisions) EN LA MISMA SESIÓN en que se detecta. No basta con mencionarlo en audit_log.md o en la conversación. Motivo: el pendiente Aider/build/twine del 12/10/2026 estuvo abierto 4 días sin trazabilidad en el roadmap; al retomarlo el 16/10 hubo que reconstruir el contexto desde cero. El roadmap es la fuente de verdad de deuda técnica del proyecto; el audit_log es la bitácora cronológica.
- **Cierre de pendientes cosméticos (18/10/2026).** Los tres pendientes cosméticos detectados en el móvil el 17/10/2026 quedan cerrados en el commit 7334f65 (bloque de documentación pura, suite 422/422 intacta): (a) mención de CHAID Exhaustive restaurada en README.md y README.es.md; (b) tabla "¿Por qué TreeGov?" solo en español en README.es.md; (c) comillas tipográficas y título corregido en README.md y docs/philosophy.md. Ver docs/audit_log.md entrada del 18/10/2026.
- **Fase 3.6.e fuera del alcance de 1.0.0 (18/10/2026).** El modo no-bancario extensivo (terminología neutral + validación en marketing y ecología) se aplaza a 1.1.0 o posterior. El "Research mode" de la Fase 2.1 cubre el uso no-bancario básico. Motivo: no bloquea la publicación de rc1; su inclusión retrasaría meses sin ganancia funcional.

## Releases

- **v1.0.0rc15** (pre-v1.0 final release candidate closing **`DEC-85..DEC-93`**) — Full 30-topic + manual audit closure under `DEC-93`, complete bilingual User Manual (`docs/user_manual.md` / `docs/user_manual.es.md`) with `58` verified figures, `NOTICE.md` + `license-files` packaging sign-off, `EN=1,668 == ES=1,668` i18n parity, and `45` synchronized MCP tools. Suite: **`1,073/1,073` PASSED** across `56` suites. Next: final review of `v1.0.0rc15` → **`v1.0.0` Stable** promotion on GitHub and PyPI.
- **v1.0.0rc11** (28/12/2026 — release candidate cut over on `release/v1.0.0rc11` closing **Amendments `DEC-82`, `DEC-83`, and `DEC-84`**, public repository hygiene cleanup, descriptive Validation & MRM menu labels, and institutional documentation polish) — Canonical `treegov/` package namespace (`treegov.core`, `treegov.gui`, `treegov.mcp`, `treegov.cli`; console scripts `treegov`, `treegov-gui`, `treegov-mcp`; removal of `_v3`/`_v2` suffixes), large-scale 30k–595k portfolio hardening (`OP-1..OP-5`: compact MCP `SessionState`, `low_memory=False` + categorical normalization, configurable `unseen_policy` on OOS/CV/OOT, arbitrary non-null 2-class binary targets, `session_supported_target_types`), live 30k–595k empirical validation across 4 public portfolios, descriptive EN/ES Validation & MRM menu labels, explicit `challenger - champion` delta documentation, 100% English `docs/security_audit.md` with MCP/LLM data boundary, and full institutional flagship documentation polish. Suite: **952/952 PASSED** (`49` test files, `test_packaging.py` `8/8`, `45 == 45` MCP tools, `EN=1,610 == ES=1,610`, `47` exact icon SVGs). Next: User Manual EN/ES + PyPI `v1.0.0rc11` → `v1.0.0` Stable.
- **v1.0.0rc10** (26/12/2026 — release candidate cut over on `feat/phase9-4-interactive-tree` closing **Phase 9.4 (`DEC-73..81`)**; superseded by `v1.0.0rc11` after `DEC-82..84`) — Interactive Tree Growth & Node-Level Editing (`_session_structure.py`, `TreeBuilder` seam, `max_depth=0`, `Select Predictor`/`Select Surrogate`/`Define Split`, `Reorder Children`, reversible snapshot undo/redo, canonical `<base_fp>-iN`), `ORDINAL` mode imputation, `.tgproj` persistence & live training-cache rehydration, 2-mode desktop GUI (`BANKING`/`RESEARCH`), `42 → 45` synchronized MCP tools (`DEC-82`), 5 MRM diagnostic charts (`Gains`, `KS`, `ROC/AUC`, `Response`, `Lift`), Master-Detail Algorithm Catalog, institutional Help suite (`26+4` clickable references), 2-tab Univariate Studio, and official transparent Light/Dark brand identity & GitHub banners. Suite: **943/943 → 947/947 PASSED** (`49` test files, `test_packaging.py` `8/8`, `EN=1,610 == ES=1,610`, `47` icon SVGs).
- **v1.0.0rc9** (20/11/2026 — preparada en rama `release/phase2-biblio-1.0.0rc9`, integrada en `main` y preservada a lo largo de Fases 8.0–9.3) — Release candidate de cierre de Fase 1 (Higiene del Repositorio, 3.49 GB → 6.12 MB) + Fase 2 (Bloques `2A`–`2I`, **16/16 hallazgos críticos `CRIT-01`–`CRIT-16` + `MEN-05` cerrados**, paridad exacta de 24 referencias académicas + 4 normas regulatorias). Suite al corte inicial: **752/752 PASSED** (expandida a **823/823 PASSED** al cierre de Fase 9.3). URL objetivo: https://pypi.org/project/treegov/1.0.0rc9/
- **v1.0.0rc8** (20/11/2026 — tag histórico publicado únicamente en GitHub sobre commit `bff317c`, sin subida a PyPI) — Cierre de Bloques `2A`–`2H` (`16/16 CRIT`, suite **752/752 PASSED**); sustituida como objetivo de publicación PyPI por `v1.0.0rc9` tras el saneamiento bibliográfico integral de Bloque `2I`.
- **v1.0.0rc7** (14/11/2026) — Release candidate. Cierra la Fase 3.12 (Espacio de Análisis). Incluye las pestañas Reglas y Resumen, visor de casos por nodo, curvas de ganancias y 53 pruebas nuevas. Suite: 660/660. URL: https://pypi.org/project/treegov/1.0.0rc7/
- **v1.0.0rc6** (08/11/2026) — Release candidate. Cierra el backlog
  post-Fase 7 (52 deudas) e incorpora: Fase 1 (scripts de
  infraestructura), Fase 2 (i18n y gobernanza GUI), B1 (iconos SVG
  temáticos en toolbar y wizard), B2a (validación cruzada k-fold
  estratificada), B2b (guardrail de imports en la capa GUI). Suite
  537/537 → 607/607 (+70 tests). Tag `v1.0.0rc6`.
  URL: https://pypi.org/project/treegov/1.0.0rc6/
- **v1.0.0rc5** (02/11/2026) — Release candidate. Incluye los modos
  `"error"` y `"majority"` en los exportadores SQL, Python y Markdown,
  junto con el modo `"exclude"` y el forwarding de `unseen_policy` en los
  wrappers. Commit `ab8849a`; tag `v1.0.0rc5`. Suite: 537/537.
  URL: https://pypi.org/project/treegov/1.0.0rc5/
- **v1.0.0rc3** (21/10/2026) — Release candidate. Subida con los cambios de
  D13 (ponderación de métricas en la Gains Table binaria); sigue disponible
  en PyPI y no fue yanked, y un intento posterior de sobreescribirla falló
  por inmutabilidad, por lo que el siguiente contenido se publicó como
  `rc4`. (fechas divergentes entre fuentes; ver audit_log)
- **v1.0.0rc4** (20/10/2026) — Release candidate. Publica el cierre de la
  Fase 3.9 (poda interactiva y ponderada): `PruneDialog` con la secuencia
  de poda, cableado en el menú Model, corrección del bug latente de i18n
  `tree_leaf_reason_podado` y test E2E del flujo. Suite: 438/438. El
  contenido salió como `rc4` por el conflicto de inmutabilidad con `rc3`.
  Tag `v1.0.0rc4`.
- **v1.0.0rc2** (19/10/2026) — Release candidate. Corrección de la
  atribución regulatoria del PD floor: referencia y valor. Default
  `pd_floor` pasa de 0.0003 a 0.0005 (BCBS CRE 32.4, no soberano).
  Umbrales PSI/CSI reatribuidos a Siddiqi (2006). Informe de validación
  UCI regenerado con 14 pares (dataset, motor). Bug `step2_target_placeholder`
  corregido. Suite: 434/434.
- **v1.0.0rc1** (fecha de publicación pendiente) — Release candidate. Incluye los tres fixes de la sub-fase 3.7.e (H1 radio buttons, H2 target por defecto, pd_floor K=2) más la documentación sincronizada al estado real (431/431 tests). Los 5 claims del README no respaldados por el código se matizaron: IFRS 9 (Fase 7 planificada), sample weighting (parcial: split y gains table binaria no ponderan), cost-complexity pruning (API-only, no GUI), 3.7 Completed (con 3.6.e fuera de scope), estructura del repositorio actualizada. Clasificador PyPI: 4 - Beta.
- **v1.0.0a1** (03/10/2026) — Primera publicación real en PyPI.
  Incluye `backend_v3` (capa analítica) y `frontend_v3` (GUI PySide6).
  URL: https://pypi.org/project/treegov/1.0.0a1/
  - Publicada con `twine` 7.0.0 + token con scope de proyecto.
  - Verificada con instalación limpia desde PyPI en venv aislado.
  - Suite de tests: 199/199 PASSED.
- **v1.0.0a0** (fecha previa) — Placeholder reservado en PyPI. Solo
  metadatos, sin código funcional.

## Documentation map

The project's documentation is layered by purpose:

| Document | Purpose | Audience |
|---|---|---|
| `README.md` / `README.es.md` | Project overview, installation, quickstart, and architecture summary (EN/ES) | Everyone |
| `docs/philosophy.md` / `docs/philosophy.es.md` | Design philosophy, white-box governance, and MRM rationale (EN/ES) | Modellers / auditors / stakeholders |
| `docs/user_manual.md` / `docs/user_manual.es.md` | End-to-end bilingual desktop & workflow user manual (`58` figures) | Analysts / modellers |
| `docs/methodology.md` | Mathematical formulas with academic and regulatory citations | Auditor / modeller |
| `docs/design_decisions.md` | Implementation decisions (context, alternatives, rationale) | Auditor / maintainer |
| `docs/api.md` | Public Python, CLI, and MCP API surface | Integrator |
| `docs/security_audit.md` | Security, privacy, Clean Room, and MCP/LLM data-boundary audit | Security / MRM auditor |
| `docs/roadmap.md` | Phase plan, release history, deferred items, and current status | Everyone |
| `docs/audit_log.md` | Chronological log of audited changes | Auditor |
| `CHANGELOG.md` | Release-by-release summary of user-visible changes | Users / integrators |
| `NOTICE.md` | Third-party attributions, license notices, and legal sign-off | Legal / compliance |
| `AGENTS.md` | Repository operating rules, verification gates, and agent guidance | Maintainer / AI agent |

**Rule.** A change that alters the numerical result, the API contract,
or the architectural boundaries must update `design_decisions.md` in
the same commit as the code. `methodology.md` gains a subsection only
when a mathematical formula or convention changes.

## Pending decisions

- **`v1.0.0` Stable Promotion & PyPI Cutover**: after final review of `v1.0.0rc15` (`1,073/1,073` passing across `56` suites, full 30-topic + manual audit closed under `DEC-93`), promote `pyproject.toml` to `1.0.0` (`Development Status :: 5 - Production/Stable`) and publish `1.0.0` Stable on GitHub and PyPI.
- **Commercial license format** (if ever considered): the current Apache 2.0 is *open source*; a parallel commercial version would require legal analysis.
