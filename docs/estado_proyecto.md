# TreeGov — Estado del Proyecto y Contexto para Auditoría

**Fecha de última actualización:** 27/12/2026 (cierre formal de **Fase 9.4 (`DEC-73..81`)** y enmienda post-auditoría **`DEC-82`** en rama `fix/mcp-audit-hardening-dec82`, manteniendo release candidate **`v1.0.0rc10`**: exportación real de modelos XML/JSON en GUI [`SessionCoordinator.export_model_json`/`export_model_xml` + `_shell_wiring.py`], `Session.reset_session()`, **`45` herramientas MCP** sincronizadas `45 == 45` [`reset_session`, `export_model_json`, `export_model_xml`, `pydantic.StrictInt`, guardas limpias de modelo entrenado y `mcp_v3/` 100% en inglés], junto con toda la entrega de Fase 9.4: costura `TreeBuilder` `prepare`/`grow_from`, delegado `backend_v3/_session_structure.py` [`30` módulos en `backend_v3/`, `0` Qt], `score_split` en los motores, crecimiento y edición interactiva por nodo, deshacer/rehacer reversible por instantáneas `Ctrl+Z`/`Ctrl+Y` con huella canónica `<base_fp>-iN`, imputación por moda de entrenamiento para todos los predictores `ORDINAL` [`DEC-78`], modo interactivo solo raíz `max_depth=0`, persistencia completa `.tgproj` v2 con rehidratación viva no destructiva [`DEC-78..80`], desglose real por nodo en `Testing`/`OOT`, GUI de escritorio alineada a 2 modos oficiales [`BANKING` / `RESEARCH`] con salvaguarda automática *fail-closed* `CUSTOM` en backend/MCP, 5 gráficos diagnósticos ejecutivos MRM, Catálogo Maestro-Detalle de Algoritmos en 2 columnas, suite institucional de Ayuda [`help_dialogs.py`: `26+4` referencias clicables], Estudio Univariado de 2 pestañas, marca oficial transparente Claro/Oscuro y banners GitHub, **`947/947 PASSED`** en `49` archivos de prueba [`test_packaging.py` `8/8`], **`53` módulos vivos en `frontend_v3/`**, `workbench_shell.py = 540 L`, `_shell_workspace.py = 447 L`, `_shell_menus.py = 543 L`, `_shell_interactive_wiring.py = 439 L`, **`47` iconos SVG exactos**, **`EN=1,610 == ES=1,610`** y `§41`–`§42` en `docs/design_decisions.md`).
**Autor:** Marco Rengel
**Propósito:** Resumen ejecutivo del estado técnico, decisiones arquitectónicas
y trazabilidad del proyecto, apto para:
1. Reconstruir contexto en una nueva sesión de trabajo asistido por IA.
2. Servir como dossier introductorio para un auditor/validador MRM.

---

## 1. Identificación del proyecto

| Campo | Valor |
|---|---|
| Nombre | TreeGov — Risk Segmentation Workbench |
| Versión | 1.0.0rc10 (release candidate de cierre Fase 9.4 + enmienda post-auditoría `DEC-82`; el corte estable `v1.0.0` y publicación en PyPI siguen a la integración de `DEC-82` con las `45` herramientas MCP) |
| Licencia | Apache 2.0 |
| GitHub | github.com/Marco-Rengel/treegov (privado) |
| PyPI | https://pypi.org/project/treegov/ *(publicación estable `1.0.0` pendiente tras auditoría MCP en vivo y verificación de wheel)* |
| Autor | Marco Rengel (marcrengel@gmail.com) |
| Motor gráfico | PySide6 |
| Motor analítico | Python (NumPy, pandas, scipy.stats) |
| Entorno de desarrollo | Entorno virtual limpio externo `%LOCALAPPDATA%\venvs\treegov-311` (Python 3.11.9, fuera del repositorio desde Fase 1 Higiene) |
| Flujo asistido por IA | Antigravity IDE / OpenCode v2.2.5 (multi-proveedor: `deepseek-v4-flash-free`, rotación `qwen3.6-plus-free` / `nemotron-3-ultra-free`, comodín `moonshotai/kimi-k3`). Aider 0.86.2 como respaldo documentado (`pipx`, Python 3.11.9). Histórico: NVIDIA NIM → Moonshot AI directo (03/10/2026) → OpenCode Zen (01/11/2026) → Antigravity IDE + OpenCode (20/11/2026) |

---

## 2. Resumen ejecutivo

TreeGov es una herramienta de segmentación analítica para riesgo de crédito
con gobernanza MRM/IFRS 9 nativa. Implementa los algoritmos clásicos de
árboles de decisión (CHAID, C&RT, QUEST) con matemática de caja blanca
auditable, sin dependencia de librerías de caja negra (sklearn/statsmodels).

**Diferenciador principal:** la gobernanza no es una capa añadida al final,
sino un principio integrado en cada componente. Esto se traduce en:
- Configuración inmutable (SplitConfig frozen) como evidencia auditable.
- Logging DEBUG transaccional por corrida.
- Fórmulas estadísticas explícitas en el código con cita bibliográfica.
- Bloqueo de librerías de caja negra a nivel de import guard.

---

## 3. Estado técnico por fase

### Fase 0 — Núcleo algorítmico ✅ Completada

Módulos:
- `backend_v3/import_guard.py` — bloqueo de sklearn/statsmodels/xgboost/lightgbm/catboost
- `backend_v3/log_config.py` — logger `treegov` con doble handler (archivo + consola)
- `backend_v3/types.py` — SplitConfig frozen + enums (TargetType, PredictorType, CutKind)
- `backend_v3/statistics.py` — χ² Pearson, F ANOVA, Brown-Forsythe, Stirling, multiplicadores de Kass
- `backend_v3/chaid_engine.py` — CHAID clásico + Exhaustive CHAID (multiclase)
- `backend_v3/crt_engine.py` — C&RT binario + surrogate splits
- `backend_v3/quest_engine.py` — QUEST binario con QDA univariante
- `backend_v3/imputation.py` — TrainOnlyImputer (anti-leakage)
- `treegov.py` — orquestador headless

Rendimiento verificado: N=1M filas, peor caso 0.29 s/evaluación (objetivo <1.5s).

### Fase 1 — Flujo transaccional ✅ Completada

Módulos:
- `backend_v3/splitting.py` — Hamilton-Hare estratificado exacto
- `backend_v3/profiling.py` — inferencia de tipos de predictores
- `backend_v3/tree_builder.py` — TreeBuilder (BFS determinista) + TreeModel + TreeNode
- `backend_v3/session_state.py` — FlowState + SessionState + Session (máquina de estados)

### Fase 1.2 — Evaluación OOS + poda ✅ Completada

Módulos:
- `backend_v3/validation.py` — métricas OOS (Gini, KS, HL, Brier, ROC, PR-AUC)
- `backend_v3/pruning.py` — poda coste-complejidad de Breiman

### Fase 1.3 — OOT + monitoreo de estabilidad ✅ Completada

Módulos:
- `backend_v3/stability.py` — PSI (hojas), CSI (covariables), Gini Drop
- Extensiones de `session_state.py`: load_oot, evaluate_oot, estados OOT_LOADED/OOT_EVALUATED

### Fase 2.0 — Esqueleto GUI ✅ Completada

Módulos:
- `frontend_v3/app.py` — QApplication + excepthook a `treegov.gui` + auto-quit CI
- `frontend_v3/main_window.py` — QMainWindow (menús, splitter 3 paneles, status bar)
- `frontend_v3/theme.py` — temas light/dark vía QSS + string.Template
- `frontend_v3/i18n.py` — diccionario bilingüe EN/ES + LanguageBus
- `frontend_v3/resources/styles.qss` — plantilla de estilos
- `treegov_gui.py` — entry point

### Fase 2.1 — Wizard transaccional + Governance Mode ✅ Completada

Módulos:
- `frontend_v3/wizard.py` — ModelWizard (4 pasos) con retraducción en caliente
- `backend_v3/types.py` — GovernanceMode (BANKING / RESEARCH)
- `backend_v3/tree_builder.py` — apply_jeffreys, pd_floor anulable, fingerprint con governance_mode
- `backend_v3/session_state.py` — describe_dataset, reset_to_data_loaded,
  fix_spec(predictors=...), train(engine por nombre, apply_jeffreys, pd_floor)
- `backend_v3/profiling.py` — helper interno _infer_column (reuso sin duplicar)

### Fase 2.2 — Visor interactivo de árbol ✅ Completada

Módulos:
- `frontend_v3/tree_view.py` — NodeItem, TreeScene, TreeView, TreePanel
  (zoom idempotente, layout determinista Reingold-Tilford, retraducción en
  caliente, recoloreo por tema).
- Extensión de `main_window.py`: pestaña Tree con HUD de propiedades del nodo.

### Fase 2.3 — Panel de métricas OOS/OOT ✅ Completada

Sub-fases completas:
- 2.3.a Diseño estructural ✅
- 2.3.b 23 claves i18n ✅
- 2.3.c Esqueleto del panel + 3 tests ✅
- 2.3.d Backend de reporting (`reporting.py` + `Session.get_oos_oot_report()`) + 6 tests ✅
- 2.3.e.1 Normalización de semáforos (alfabeto backend en inglés) ✅
- 2.3.e.2 Claves i18n por estado ✅
- 2.3.e.3 Tokens QSS semánticos ✅
- 2.3.e.4 MetricsPanel funcional ✅
- 2.3.e.5 Cableado MainWindow ↔ MetricsPanel ✅
- 2.3.f Tests E2E + cierre ✅

El panel OOS/OOT está operativo end-to-end: carga datos, entrena,
evalúa OOS, carga OOT, evalúa, y renderiza badges con colores semánticos
del tema activo.

### Fase 2.4 — Reportes + integración ✅ Completada

Sub-pasos:
- 2.4.a Diseño estructural ✅ — Pestaña Reports +
  `reports_panel.py` (placeholder) + 2 claves i18n + tests ajustados.
- 2.4.b Backend de reportes (`GainsTable` + `ClassificationMatrix`) ✅
- 2.4.c.1 Backend de Session (`get_gains_table` + `get_classification_matrix`) ✅
- 2.4.c.2.a Panel funcional (`reports_panel.py` + i18n) ✅
- 2.4.c.2.b Cableado MainWindow ✅
- 2.4.c.2.c.1 Export HTML ✅
- 2.4.c.2.c.2 Limpieza i18n ✅
- 2.4.c.2.c.3 Tests del panel ✅
- **2.4.c.2 completa** ✅
- 2.4.d Tests E2E + cierre ✅
- **Fase 2.4 completa** ✅

Diseño completo en `docs/roadmap.md` (sección Fase 2.4).

### Fase 3.0 — Cierre de zona gris documental ✅ Completada

Módulos y documentos:
- `docs/design_decisions.md` (nuevo) — 44 subsecciones documentando las
  decisiones de implementación de Fases 0-2 que no estaban en
  `methodology.md` ni en `audit_log.md`.
- `docs/methodology.md` — 16 subsecciones nuevas (§1.7-§8.10) con las
  fórmulas y convenciones numéricas que faltaban.
- 4 parámetros configurables expuestos (canónico vs TreeGov):
  - `QuestEngine.bonferroni_family` (default 2).
  - `QuestEngine.nominal_high_card` (default "rate").
  - `QuestEngine.qda_root_restriction` (default True).
  - `StabilityMonitor.renormalize` / `psi_index.renormalize` (default False).
- `docs/roadmap.md` — redefinición de las fases 3-7 (la Fase 3 original
  mezclaba tres familias de trabajo).

### Fase 3.1 — Multiclase ✅ Completada

**Diseño estructural completado** (04/10/2026):
- `docs/3.1_design_multiclass.md` (nuevo, ~40 KB, 13 secciones).

**Alcance de 3.1**: abrir `TreeNode`, `TreeModel`, `TreeBuilder` y
`Session.fix_spec` a targets con K ≥ 2 clases. Solo CHAID (C&RT y QUEST
bloquean K > 2 hasta Fase 3.4). Métricas y reportes siguen siendo
binarios hasta Fase 3.5.

**Decisiones clave**:
- `pd_final`, `pd_jeffreys`, `n_events` pasan a `tuple[...]`.
- Nuevo campo `TreeNode.class_labels`.
- `target_class` y `class_labels` son **obligatorios** en `Session.fix_spec`.
- Jeffreys multivariante: `(k_c + 0.5) / (n + K * 0.5)`.
- Reordenamiento canónico interno: la clase de interés siempre en índice 0.
- Wizard con validación pre-entrenamiento (3 checks) y alertas
  post-entrenamiento (badge de Gini negativo + botón de reversión).

**Sub-fases** (6, todas cerradas):
- 3.1.a — `TreeNode`/`TreeModel` tuple fields + `TreeBuilder.target_class` ✅
- 3.1.b — Jeffreys multivariante + floor renormalizado + reordenamiento ✅ (integrado en 3.1.a)
- 3.1.c — `Session.fix_spec` + `SessionState` + bloqueo C&RT/QUEST ✅
- 3.1.d — `predict_pd` 2D + bloqueos en validation/reporting/stability ✅
- 3.1.e — Wizard multiclase: tabla de clases + counts + warning minoritaria ✅
- 3.1.f — MetricsPanel: badge Gini negativo + botón de reversión ✅

CHAID y CHAID_EXHAUSTIVE son los únicos motores que admiten K>2 en 3.1;
C&RT y QUEST se abren en Fase 3.4. Las métricas y reportes siguen
binarios hasta Fase 3.5. Invariante no negociable: para K=2 con
target_class=1 y labels estándar, el modelo es numéricamente idéntico
al pre-3.1.

### Fase 3.2 — Ponderación por muestra ✅ Completada

**Alcance**: ponderación por muestra transversal al backend (motores,
árbol, sesión, métricas, reportes, monitoreo y wizard). Invariante C1:
sin pesos, comportamiento idéntico al pre-3.2.

**Sub-fases** (8, todas cerradas el 10/10/2026):
- 3.2.a — statistics.py ponderado (f_oneway, brown_forsythe) ✅
- 3.2.b — CHAID con conteos ponderados (χ²/F + merging + Cochran) ✅
- 3.2.c — C&RT con Gini/varianza ponderada + surrogates ✅
- 3.2.d — QUEST con Stage 1 + QDA ponderados ✅
- 3.2.e — TreeBuilder (weights + min_child_weight + fingerprint) ✅
- 3.2.f — Session (fix_spec + partition + train + reset) ✅
- 3.2.g — validation y reporting ponderados ✅
- 3.2.h — stability ponderado + wizard + E2E + cierre ✅

Tres parámetros nuevos en el *fingerprint*: `weighted`, `weight_col`,
`min_child_weight`. Tres decisiones diferidas en `design_decisions.md`
(§13.7, §13.8, §13.9). Suite: 346/346.

### Fase 3.3 — Categorías de población ✅ Completada

**Alcance**: filtro *opt-in* de población, declarado en fix_spec como
columna auxiliar del CSV. Filas cuyo valor no está en la whitelist de
valores OK se excluyen antes del *split*, antes del train y antes de la
evaluación OOS/OOT, y se reportan en `n_excluded_population` +
`population_breakdown` (desglose por motivo). Invariante C1: sin
`population_col`, comportamiento idéntico al pre-3.3.

**Sub-fases** (5, todas cerradas el 11/10/2026):

- 3.3.a — `SessionState` y `Session`: campos, caches, `fix_spec`, `partition`, `load_oot`, `reset_to_data_loaded`, `describe_population_column` ✅
- 3.3.b — `TreeBuilder`: `population_col` y `population_ok_values` en fingerprint ✅
- 3.3.c — `reporting.build_oos_oot_report`: rename `n_excluded` → `n_excluded_routing` + nuevos contadores ✅
- 3.3.d — Wizard: combo de población, regla espejo, tabla de valores OK, i18n ✅
- 3.3.e — Tests E2E del flujo de población + cierre documental ✅

Dos parámetros nuevos en el *fingerprint*: `population_col`,
`population_ok_values`. Suite: 384/384.

### Fase 3.5 — Reportes multiclase y ponderados ✅ Completada

**Alcance**: abrir los tres puntos de bloqueo remanentes de la Fase
3.1.d (validation, reporting y Session.evaluate_oot) a targets con
K > 2 y componer con el modo ponderado de la Fase 3.2. Cuatro
sub-fases (a-d). Invariante no negociable: para K=2 con weights None
o uniformes, el resultado es idéntico bit a bit al pre-3.5.

**Sub-fases**:

- 3.5.a — validation.py multiclase + desbloqueo K>2. ✅ Completada.
- 3.5.b — reporting.py multiclase + desbloqueo K>2. ✅ Completada.
- 3.5.c — stability + Session: evaluate_oot multiclase. ✅ Completada.
- 3.5.d — auditoría de frontend + methodology + cierre documental. ✅ Completada.

**Cierre de la Fase 3.5 (a-d)**. El *pipeline* completo de validación,
reporte y monitoreo admite targets multiclase (K ≥ 2) combinados con
ponderación por muestra. 3.5.a abrió compute_oos_metrics (D15-D17).
3.5.b abrió las dos funciones de reporte y cerró el diferido §13.7
para el path multiclase (D13, D18-D20). 3.5.c desbloqueó
evaluate_oos/evaluate_oot/get_classification_matrix a nivel Session
(traducción de etiquetas al orden interno en Session, Z2). 3.5.d
auditó el frontend (cero cambios obligatorios; tres cosméticos
diferidos a H4), publicó §8.11-§8.14 en methodology y cerró la
documentación. Invariante K=2 bit a bit preservado. Suite 416/416
PASSED.

### Fase 3.8 — Corrección de atribución regulatoria (BCBS CRE 32.4) ✅ Completada

**Motivación.** Una auditoría externa detectó que el proyecto atribuía
el piso de PD (PD Floor) a "BCBS CRE 20.39" con un valor de 0.03%.
Ambas dimensiones eran incorrectas: CRE 20.39 regula *covered bonds*,
no el piso de PD; y 0.03% era el piso de Basel II, no el vigente. La
reforma de Basel III (2017) estableció el piso en 0.05% para
corporativos, bancos y retail en el apartado CRE 32.4 (con excepción
soberana de 0.03%).

**Cambios aplicados.**
- Default de `pd_floor` en `Session.train` y `TreeBuilder` actualizado
  de `0.0003` a `0.0005`.
- Atribución normativa corregida a BCBS CRE 32.4 en todo el código y
  documentación.
- PSI/CSI (`stability.py`) reatribuido de "Basel/EBA" a Siddiqi (2006)
  como convención de la industria.
- Wizard e i18n alineados con el nuevo default y cita.
- 14 fingerprints de UCI recapturados; métricas numéricas intactas
  (el floor no se activa bajo el `min_child_size` actual).
- 3 tests nuevos para anclar el comportamiento del nuevo default.

**Nota sobre la excepción soberana.** La excepción (0.03%) no está
modelada por defecto; analistas con exposición soberana deben pasar
`pd_floor=0.0003` explícitamente. El disclaimer está documentado en
el código y en `docs/methodology.md` §6.3.

**Suite:** 460/460 PASSED.

### Fase 3.11 — Rediseño Interactivo y Topología Visual ✅ Completada

**3.11.a — Rediseño Base** ✅ Completada (24/10/2026). Implementados el
Tema Colab (paleta light/dark con tokens QSS), las pestañas tipo Excel
(un único `QTabWidget` principal —Árbol, Ganancias, Riesgos, Reglas,
Resumen— que ocupa todo el área central, sin splitter vertical; HUD de
propiedades acotado a 200-400 px y colapsable desde el menú Ver) y el
redimensionamiento del Wizard (mínimo 800×600, apertura 950×700, con
banner de título visible sobre fondo oscuro). Los nodos del árbol pasan
a tarjetas HTML estilo estación clásica (rejilla de tabla visible, cuerpo
sólido blanco/negro según tema, cabecera en bloque de color con texto
blanco). Diseño: `docs/3.11_design_interactive_tree.md`.
As-built de la 3.11.a: `docs/3.11.a_design_colab_theme.md`. Diseños de
las fases previas con estado as-built: `docs/3.10.a_design_ux_ui_redesign.md`
(antes `3.10_design_ux_redesign.md`) y `docs/3.10.b_design_chaid_binning.md`
(antes `3.10.b_design_chaid_continuous.md`), renombrados el 24/10/2026.

**3.11.a.1 — Hotfix Visual** ✅ Completada (24/10/2026). Implementados el
layout clásico de estación de árboles (barra de 8 menús
File/Edit/View/Format/Analysis/Tree/Window/Help, toolbar compacta
`IconOnly` 16×16 con tooltips, panel izquierdo con 3 bloques apilados
—Project Explorer, Tree Map, Data Viewer—, pestañas inferiores
`TabPosition.South` estilo Excel), los nodos del árbol reescritos de HTML
a **QPainter puro** ("hoja de auditoría" de geometría fija 220×126: cuerpo
blanco en ambos temas, cabecera de 26 px con semáforo, fila Total (N),
barra apilada, footer de 20 px, sin espacio muerto), el tema oscuro
forzado en ventanas nativas vía `QPalette` (`apply_palette` + wizard
anclado a Fusion/ClassicStyle), las aristas ortogonales con etiquetas de
corte numéricas (NUNCA `bin_0`) y la copia TSV al portapapeles (Ctrl+C)
en la tabla de ganancias. Sistema de diseño normativo as-built:
`docs/3.11_gui_design_system.md`. Decisiones: `docs/design_decisions.md`
§18. Suite 452/452 (mini-cierres del 25/10/2026: zonas grises C1 con
tests de routing por `bin_edges`, blindaje Clean Room + terminología
"Nodo terminal", y copiado TSV en el `PruneDialog` —REGLA 4.1.1 del
Design System—).

**3.11.b.1 — Backend Data Viewer** ✅ Completada (25/10/2026).
`Session.get_data_preview(n_rows=50)` en `backend_v3/session_state.py`
(decisión D3 del diseño auditado `docs/3.11.b_design_treemap_dataviewer.md`,
correcciones O1–O6): *preview* crudo del CSV original (sin imputación,
sin codificación, sin *split*) como dict de tipos puros
`{"columns", "rows", "n_total", "truncated"}`, con toda celda
serializada a tipo nativo Python y los ausentes (`pd.isna`) como `None`
(JSON-serializable, listo para la futura capa MCP). Divergencia
consciente registrada en `docs/design_decisions.md` §18.7: sin dataset
devuelve el dict vacío en lugar de `RuntimeError` (la familia
`describe_*` mantiene su semántica *fail-fast*). Alcance acotado: sin
frontend (b.2), sin tocar el dataclass frozen `TreeNode` (paridad K=2
intacta), sin `pct_global` (inyección en el `NodeItem`, b.5). 4 tests
nuevos del contrato (vacío, truncado, tipos nativos, sin truncamiento).
Suite 456/456.

**3.11.b.2 — Frontend Data Viewer** ✅ Completada (25/10/2026). Nuevo
widget `DataViewer` (`frontend_v3/data_viewer.py`) en el bloque
`gbDataViewer` del panel izquierdo: etiqueta de aviso + tabla de solo
lectura que pinta el DTO de `Session.get_data_preview()` (presentación
pura, sala limpia). Estado vacío (sin dataset) con la clave nueva
`data_viewer_empty`; aviso de truncamiento `data_viewer_truncated`
("Mostrando N de M filas") solo cuando `truncated=True`; ausentes
(`None` del contrato D3) como celdas vacías. Copia Ctrl+C → TSV
(REGLA CRÍTICA 4.1.1 del Design System) reutilizando el helper
estático de `ReportsPanel` (tercer consumidor, sin acoplamiento).
Retraducción en caliente vía `language_bus`. Cableado en
`main_window.py`: poblado tras cargar el CSV (`_load_dataset_path`) y
limpieza en la rama de reseteo (`_on_new_wizard`). 4 tests nuevos
headless (construcción/retraducción, poblado + aviso, TSV, estado
vacío). Suite 460/460.

**3.11.b.3 — Tree Map** ✅ Completada (25/10/2026). Nuevo widget `TreeMap` (`frontend_v3/tree_map.py`) en el bloque `gbTreeMap` del panel izquierdo. Reescrito desde cero el 31/10/2026 (Fase 3.11.e, Clean Room): layout tidy top-down estilo Reingold-Tilford (cajas 48×30, gaps 16/36), conectores ortogonales en 3 tramos (`QGraphicsPathItem` con pluma `BORDER`), etiquetas `node_id` con `ItemIgnoresTransformations` (8 pt, tamaño de pantalla constante), colores 100% desde `PALETTES` del Design System (cero hex hardcodeados, cero código del prototipo previo del autor). `fitInView` con `MIN_SCALE = 0.02` + scrollbars si el fit real es menor; navegación por `node_id` (`node_clicked` → `_tree_panel.select_node` + `center_on_node`, hotfix post-3.6.e que hizo el mapa bidireccional); resaltado pasivo del nodo actual desde el canvas (`set_selected_node`). 7 tests en `tests/test_tree_map.py` (determinismo, colores desde `PALETTES`, `ItemIgnoresTransformations`, conectores ortogonales, clic emite `node_id`, empty state sin branding, `set_theme`). Suite 483/483 al cierre (480 + 7 nuevos − 4 antiguos). Diseño: `docs/3.11.e_design_treemap_rewrite.md`; nota histórica en `docs/design_decisions.md` §18.11.

**3.11.b.4 — Project Explorer** ✅ Completada (25/10/2026). El
bloque `gbProjectExplorer` del panel izquierdo muestra la
identidad del modelo activo: `QLabel` (`_lbl_explorer_model`,
word-wrap) que arranca en "—", se puebla en
`_on_wizard_finished` con `{method} · {params_fingerprint[:8]}`
y vuelve a "—" en la rama de reseteo de `_on_new_wizard`. 1
test nuevo headless (`test_project_explorer_updates`, ciclo
completo con sesión/árbol MagicMock; la configuración del mock
requirió una decisión de zona gris documentada en el propio
test: cfg completo + stub de `_dataset_info` + paneles
mockeados + `patch` de `ModelWizard`). Suite 464/464.

**3.11.b.5 — pct_global en la fila Total del NodeItem** ✅
Completada (25/10/2026). `NodeItem.__init__` acepta
`pct_global: float` obligatorio (cuota del nodo sobre la
población raíz); la fila Total pinta
`Total (<pct_global>)` a 2 decimales vía la clave i18n nueva
`tree_node_total` (paridad EN/ES) con el `n` en su columna
derecha (formato final `Total (<pct_global>) <n>`).
`TreeScene.build_from_model` calcula `total_n` de la raíz con
guarda `total_n == 0` → 0.0. La firma obligatoria rompió 11
call sites preexistentes del propio test; se corrigieron
añadiendo solo el tercer argumento (regla de refactor: sin
tocar su lógica). 1 test nuevo (`test_node_total_pct_global`:
raíz = 1.0, hoja = 0.5 sobre `_crt_model`). Suite 465/465.

**3.11.c.1 — Backend univariado** ✅ Completada (25/10/2026).
Nuevo método de solo lectura `Session.get_univariate_trees(max_depth=3)`
en `backend_v3/session_state.py`: entrena un árbol por predictor del
spec con el mismo motor del modelo principal (vía `_ENGINE_FACTORIES`)
y gobernanza BANKING, lo evalúa sobre test (mismo camino que
`evaluate_oos`) y devuelve el DTO plano `{"predictor", "gini", "ks",
"cut_points"}`; un predictor que falla degrada a 0.0 con WARNING.
Zona gris documentada (`# TODO(zona_gris)`): propagación de
`weights=self._w_train` para paridad con `train()`. 1 test nuevo.
Suite 466/466.

**3.11.c.2 — Frontend univariado** ✅ Completada (25/10/2026).
`frontend_v3/univariate_dialog.py` (nuevo): `UnivariateDialog` con
tabla Predictor | Gini | KS | Cortes, Ctrl+C → TSV y botón "Copiar
TSV" (REGLA 4.1.1 vía `ReportsPanel._copy_selection_to_clipboard`) y
"Exportar CSV". Menú Análisis > "Generar Árboles Univariados"
(`act_univariate`, habilitada solo en TRAINED, patrón `act_prune`).
9 claves i18n nuevas con paridad EN/ES. 2 tests nuevos headless en
`tests/test_univariate_dialog.py`. Suite 468/468.

**3.11.c.3 — Matriz de costos N×N** ✅ Completada (25/10/2026).
`SessionState.cost_matrix` (tupla de tuplas, inmutable; `()` = sin
costos) y `fix_spec(cost_matrix=...)` con endurecimiento previo a la
transición (cuadrada N = nº de clases, diagonal fija a 0, valores
finitos ≥ 0). Pestaña "Costs" del `AdvancedOptionsDialog` (tabla
`tblCosts` N×N, N=2 fijo con TODO(zona_gris), diagonal read-only),
wiring `GovernancePage._cost_matrix` → `current_config()["cost_matrix"]`
→ `_train_pipeline` → `fix_spec`. NO entra en `params_fingerprint`
(el motor de crecimiento no la usa; `design_decisions.md` §18.8).
Hallazgo: la validación inicial rechazaba `()` (guard `is not None`)
y rompió 5 tests e2e; fix a `if cost_matrix:` (`() ≡ sin costos`).
2 tests nuevos (backend + wizard). Suite 470/470.
**Fase 3.11.c completa (25/10/2026).**

**3.11.d.1 — Backend interactivo** ✅ Completada (25/10/2026).
`Session.intervene_node(node_id, action, payload)` en
`backend_v3/session_state.py`: punto de entrada único de la
intervención manual; implementa `prune_branch` (el nodo pasa a hoja
con `leaf_reason="podado"` y sus descendientes se descartan). Campo
inmutable `SessionState.manual_overrides` (timestamp, node_id, action,
params_str, fp_before, fp_after) y fingerprint sufijado `-pN`.
Zona gris resuelta (`# TODO(zona_gris)`): el `TreeModel` temporal
intermedio del diseño no es construible (`__post_init__` rechaza nodos
inalcanzables), así que `_reindex_tree` hace el BFS sobre la lista de
nodos modificada directamente — invariante `node_id == index`
preservada, modelo original intacto (frozen). 1 test nuevo
(`test_intervene_prune`). Suite 471/471.

**3.11.d.2 — Menú contextual** ✅ Completada (25/10/2026).
Señal `TreeScene.node_context_menu = Signal(int)` y
`TreeView.contextMenuEvent` (emite solo sobre un `NodeItem`) en
`frontend_v3/tree_view.py`; slot `_on_tree_context_menu` en
`main_window.py` con QMenu "Grow Tree" (solo hojas) / "Prune Branch"
(solo internos), confirmación `QMessageBox.question` en modo BANKING y
aplicación directa en RESEARCH, con refresco del canvas y del minimapa.
1 test nuevo (`test_tree_context_menu_signal`). Suite 472/472.

**3.11.d.3 — Manual Override Log** ✅ Completada (25/10/2026).
`frontend_v3/manual_override_dialog.py` (nuevo): `ManualOverrideDialog`
modal con tabla Time | Node | Action | FP Before | FP After, estado
vacío con `override_empty`, Ctrl+C → TSV (REGLA 4.1.1 vía
`ReportsPanel._copy_selection_to_clipboard`). 11 claves i18n nuevas
(`menu_tree_*`, `override_*`) con paridad EN/ES. Botón "Ver Auditoría"
del HUD (`_hud_btn_view_audit`) habilitado tras entrenar y conectado a
`_on_view_audit`. 2 tests nuevos en `tests/test_manual_override.py`.
Suite 474/474.

**Bloque de Saneamiento Post-Auditoría Externa** ✅ Cerrado (25/10/2026).
Correcciones sobre el cierre de la Fase 3.11: ZG-1 (fingerprint de
`intervene_node` renombrado `-pN` → `-iN` para evitar la colisión con
el sufijo de poda de `pruning.py`), ZG-2 (matriz de costos del wizard
N×N dinámica vía `PredictorsPage.n_classes()` y kwarg `n_classes` en
`AdvancedOptionsDialog`), ZG-3 (propagación de los parámetros de
`train()` a `get_univariate_trees` vía `Session._last_train_params`),
ZG-5 (`np.digitize` con `right=True` en `chaid_engine.py`,
`tree_builder.py` y `validation.py`, alineado con la convención
documentada `(a, b]`). Fugas frontend: `html.escape(quote=True)` en el
reporte HTML (`reports_panel.py`) y `closeEvent` con disconnect del bus
i18n en `DataViewer`. 1 test nuevo (`test_wizard_cost_matrix_multiclass`).
Suite 475/475.

**Fase 3.6.e — Modo No-Bancario y Terminología Neutral** ✅ Completada
(25/10/2026). Terminología dinámica atada al `GovernanceMode` congelado
en el `params_fingerprint` del modelo (sin toggle en caliente):
resolvedor `tr_term(concepto, mode)` en `frontend_v3/i18n.py` con 24
claves nuevas (`term_banking_*` / `term_research_*`, paridad EN/ES);
`ReportsPanel`, `MetricsPanel` y `TreePanel` ganan `_mode` +
`set_governance_mode`, cableado en `MainWindow._on_wizard_finished`;
el modo BANKING queda bit a bit idéntico (paridad visual del diseño
§5). E2E con fixture sintético no-bancario
(`tests/test_e2e_non_banking.py`). Deuda diferida: dataset real
Wholesale Customers y término neutro de `reports_matrix_bad_capture_rate`
(`docs/roadmap.md`, Deferred). Diseño aprobado:
`docs/3.6.e_design_non_banking.md`; decisión: `design_decisions.md`
§18.10. 2 tests nuevos. Suite 477/477.

**Hotfix Visual post-3.6.e** ✅ Aplicado (25/10/2026). Tree Map con
conectores padre-hijo y etiquetas de `node_id` centradas, selección
bidireccional (clic en el mapa → `centerOn` + `select_node` en el
canvas, con el HUD actualizado) y hit-test corregido (la etiqueta del
ID ya no intercepta el clic del rectángulo); Menú Ver granular
(submenú con toggles individuales para Project Explorer, Tree Map y
Data Viewer en lugar del toggle global del panel); texto del wizard de
Validación Cruzada sin referencias a fases internas. Decisión:
`docs/design_decisions.md` §18.11; mini-cierre: `docs/audit_log.md`
entrada del 25/10/2026. Suite 477/477. Ampliación (25/10/2026, mini-cierre #3): conectores ortogonales con codo (`QGraphicsPathItem`, token `BORDER`) y etiquetas `node_id` con `ItemIgnoresTransformations` (visibles a cualquier zoom). Suite 478/478. Ampliación (25/10/2026, bloque de iteración #4-#8): Tree Map reescrito con layout abstracto desacoplado (cajas 48×30), navegación por `node_id` (`TreePanel.center_on_node`) y colores del prototipo previo (fondo oscuro fijo). Sustituye el diseño de coordenadas compartidas. Suite 478/478. Deuda diferida: paleta propia del minimapa para el tema claro (`roadmap.md` Deferred).

### Fase 3.12 — Pestañas de consulta del modelo ✅ Completada (14/11/2026)

Implementadas las cuatro zonas funcionales del diseño
`docs/3.12_design_analysis_workspace.md`, conservando la sala limpia:
`Session` produce DTOs de tipos nativos y el frontend solo presenta.

- **3.12.a — Reglas en backend.** `Session.get_rules(format="markdown",
  node_id=None, unseen_policy="exclude")` fachada de los exportadores;
  `node_id` keyword-only opcional también en SQL/Python/Markdown. Sin nodo,
  salida previa idéntica; con nodo, el subárbol se exporta como nueva raíz.
  Suite 617/617.
- **3.12.b — Acta en backend.** `Session.get_summary()` compone modelo,
  dataset, partición, gobernanza, validación OOS/OOT/CV, intervenciones y
  bitácora. El modo efectivo distingue BANKING/RESEARCH/CUSTOM; en CV,
  `n_train` = filas OK y `n_test` = 0. Suite 621/621.
- **3.12.c — Casos por nodo.** `Session.get_node_cases(node_id, *,
  partition="train", n_rows=50)` devuelve el DTO de preview con filas crudas
  del CSV. El enrutado usa matrices imputadas (NaN no pierde casos), incluye
  el subárbol completo y admite train/oos/oot/all; `_df_oot` conserva las
  filas OOT crudas post-población. Particiones no materializadas → DTO vacío.
  Suite 631/631.
- **3.12.d — RulesPanel.** Nueva pestaña con selector Markdown/SQL/Python,
  filtro por nodo seleccionado, copiar/exportar y refresco tras las
  transiciones del modelo. 12 tests. Suite 643/643.
- **3.12.e — SummaryPanel.** Acta HTML con siete secciones, validación
  anidada, terminología BANKING/RESEARCH, copia en texto plano y exportación
  HTML/TXT. 11 tests. Suite 654/654.
- **3.12.f — DataViewer por nodo.** Selector train/oos/oot/all y refresco
  desde la selección del árbol; al deseleccionar vuelve el CSV completo.
  Ctrl+C → TSV intacto. 4 tests nuevos. Suite 658/658.
- **3.12.g — GainsCharts.** Tres mini-gráficos QPainter/QGraphicsView bajo
  la tabla: ganancias acumuladas (`n_bad_cum/n_bad_total`), respuesta
  (`bad_rate`) y elevación (`lift_cum`), contra percentil `n_cum/n_total`.
  Sin dependencias nuevas; beneficio y ROI quedan diferidos por requerir la
  pantalla de ingresos/gastos. 2 tests nuevos. Suite 660/660.
- **3.12.h — Cierre documental.** Checklist de 8 documentos, API pública y
  decisión §26 sincronizados. Suite final 660/660.

### Cierre intermedio 16/10/2026

Cerrados los tres cosméticos del ReportsPanel diferidos a H4 en el cierre 3.5.d (fila accuracy, fila "n por clase", título multiclase K>2). Añadidos 5 tests. Suite 416/416. Resuelto también el pendiente de herramientas CLI duplicadas en el .venv del proyecto (aider-chat, build, twine; ver docs/audit_log.md entrada del 16/10/2026). Sin cambios de código analítico.

**Adicional 16/10/2026, tarde.** Cerrada la sub-fase 3.6.a (diseño del plan de validación con datasets públicos). El documento `docs/3.6_design_public_datasets.md` (811 líneas) define nueve decisiones D1-D9 aprobadas por el autor: tres *datasets* de UCI (German Credit binario, Car Evaluation multiclase categórico K=4, Balance Scale multiclase ordinal K=3); script de descarga con verificación SHA256; contrato de CSV TreeGov-ready; fixtures completas versionadas en `tests/fixtures/uci/` (~150 KB) en lugar de subset + skip; matriz de costes de German Credit ignorada; entregable triple (scripts + informe + tests); baseline propio cuantitativo + comentario cualitativo de literatura. Sin cambios de código: `backend_v3/` no se toca, suite 416/416 intacta.

### Fases pendientes y cierres recientes

- **Fase 2.1.b** — Extras de endurecimiento (validación cruzada, guardrail runtime de imports backend)
- **Fase 3.3** — Categorías de población. Completada.
- **Fase 3.4** — CRT y QUEST multiclase. Completada (3.4.a C&RT + 3.4.b QUEST).
- **Fase 3.5** — Reportes adaptados (multiclase + ponderación). Completada (4 sub-fases a-d).
- **Fase 3.6.a** — Diseño del plan de validación con *datasets* públicos. Completada (`docs/3.6_design_public_datasets.md`, commit `1df08b0`).
- **Fase 3.6** — Validación con *datasets* públicos (German Credit, Car Evaluation, Balance Scale, Breast Cancer WDBC, Iris, Blood Transfusion). Completada (3.6.a diseño, 3.6.b fetch + fixtures, 3.6.c tests de integración + informe, 3.6.d cierre documental). Suite 422/422.
- **Fase 3.6.e** — Modo no-bancario (terminología neutral + ejemplos + validación multi-dominio extensiva: marketing, ecología). Completada (25/10/2026).
- **Fase 3.7** — Cierre Fase 3 + v1.0.0rc1. Completada (18/10/2026).
- **Fase 3.7.a** — Auditoría de seguridad. Completada.
- **Fase 3.7.b** — Simetrización KS por pares. Completada.
- **Fase 3.7.c** — min_child_weight expuesto. Completada.
- **Fase 3.7.d** — Tests UCI ampliados. Completada.
- **Fase 3.7.e** — Correcciones pre-release H1/H2/pd_floor. Completada.
- **Fase 3.8** — Corrección de atribución regulatoria (BCBS CRE 32.4) + v1.0.0rc2. Completada (19/10/2026).
- **Fase 3.9** — Poda Interactiva y Ponderada (backend, Session y GUI `PruneDialog`). Completada (20/10/2026).
- **Fase 3.10.a** — Rediseño Visual UI (H3-H8). Toolbar, nodos enriquecidos con HTML, panel de propiedades estructurado y jerarquía de tema oscuro (VS Code Dark+). Completada (22/10/2026).
- **Fase 3.10.b** — Alineación CHAID con predictores continuos: binning automático por deciles, campo `bin_edges` en `SplitConfig` y routing por `np.digitize` en train y OOS/OOT. Incluye el hotfix visual 3.10.a.1 (H9, H11, H12, H13). Completada (23/10/2026).
- **Fase 3.11.a** — Rediseño Base: Tema Colab, Layout Excel (pestañas a página completa), Wizard redimensionado, Nodos HTML estación clásica. Completada (24/10/2026). As-built: `docs/3.11.a_design_colab_theme.md`.
- **Fase 3.11.a.1** — Hotfix Visual: layout clásico (8 menús, toolbar compacta IconOnly, panel izquierdo de 3 bloques, pestañas inferiores estilo Excel), nodos reescritos a QPainter puro ("hoja de auditoría" 220×126), tema oscuro forzado en ventanas nativas vía QPalette, aristas con cortes numéricos, copia TSV (Ctrl+C) en tablas, Design System (`docs/3.11_gui_design_system.md`). Completada (24/10/2026).
- **Fase 3.12** — Pestañas Rules y Summary funcionales, Data Viewer por nodo/partición y tres curvas de ganancias; métodos `get_rules`, `get_summary` y `get_node_cases`. Completada (14/11/2026), suite 660/660.
- **Fase 4** — Reportes avanzados + export (SQL anidado, Python puro, reglas MD/JSON, doc automática). Completada (01/11/2026, fases 4.0 y 4.0.1).
- **Fase 5** — Capa MCP. Completada (01/11/2026).
- **Fase 6** — Scoring batch y champion-challenger. Completada (02/11/2026).
- **Fase 7** — IFRS 9 / ECL (staging + ECL = PD × LGD × EAD). Completada (02/11/2026).
- **Fase 1 (Limpieza de Repositorio)** — Reducción en disco de 3.49 GB → 6.12 MB (entorno limpio externo `%LOCALAPPDATA%\venvs\treegov-311`), compactación `.git/`, `.gitignore`/`.aiderignore` endurecidos, des-rastreo de `archive/legacy_docs/` y anonimización de rutas en `AGENTS.md`. Completada (20/11/2026, commit `3516939`).
- **Fase 2 (Remediación Integral MRM `2A`–`2I`, `v1.0.0rc9`)** — Cierre **16/16** hallazgos críticos (`CRIT-01`–`CRIT-16`) + **`MEN-05`** (saneamiento bibliográfico total con 24 referencias académicas simétricas y cero zonas grises) de `audit_reports/F1_Informe_Ejecutivo_Final.md`. Completada (20/11/2026), suite histórica 752/752 PASSED.
- **Fase 8.0 — Ola 1 (`1A + 1B + 1C`, `feat/phase8-ola1`)** — Facade `Session` (`442 L` + `6` `_session_*.py`), extensiones opt-in Tier A `EXT-01..11` (incl. `backend_v3/project_io.py` `.tgproj`), **`31` tools MCP** verificados `31 == 31` (`validate_registry_sync`) y frontera UI pura `frontend_v3/view_models.py` (`18` DTOs) + `_coordinator_dto_mappers.py` + `session_coordinator.py` (`842 L`). Completada (29/11/2026), suite histórica `781/781 PASSED`.
- **Fase 8.0 — Ola 2 (`2A + 2B + 2C + 2D`, `feat/phase8-ola2`)** — Sistema Visual v2 (`35` tokens WCAG AA en `theme.py`, `styles.qss` LF, `40` SVGs HiDPI en `icons.py`), `i18n.tr_term` tri-estado (`655/655` EN=ES, `disconnect_language_bus`), `clipboard_utils.py` (TSV anti-fórmulas) y `WorkbenchShell` multi-árbol paralelo (`--v2` / `TREEGOV_UI_V2=1`, Compuerta Visual Humana superada). Completada (03/12/2026), suite histórica `834/834 PASSED`.
- **Fase 8.0 — Ola 3 (`feat/phase8-ola3`)** — `ModelWizard` de 5 pasos (`9` módulos L2 con deshabilitación visual estricta de ramas inactivas), lienzo interactivo `TreeCanvas` (`TD`/`LR`/`RL`) + `NodeItem` (`220×110`, `both`/`table`/`chart`, `[-]`/`[+]`) + `SelectionController` + `NodeContextMenu` + `TreeMapV2Widget` limpio sobre `QGraphicsView`, 4 paneles analíticos ejecutivos (`DataViewerV2`, `SummaryPanelV2` con `QTextBrowser` + `Copy Report`, `GainsRisksPanelV2` con 9 columnas + 7 ordenamientos + `Formato...` contextual `0`/`1` + `GainsCharts` interactivo sincronizado + `Copiar Gráficos (PNG)` + K-Fold CV, `RulesPanelV2` con banda ejecutiva + resaltado de sintaxis + `RulesExportPackager`), `7` flujos de exportación segura (`export_utils_v2.py`), `TerminalRuleSelectionDialog`, `_shell_wiring.py`, iconografía duotono (**`47` SVGs exactos**, `DEC-48`), **`EN=933 == ES=933`** y Enmiendas `8.0-A1..A3` (`DEC-44..51`). Completada (06/12/2026), suite histórica `869/869 PASSED`.
- **Fase 8.0 — Ola 4 y Cierre Completo de Fase 8.0 (`feat/phase8-ola4`)** — 7 flujos/diálogos MRM en capa L2 (`prune_dialog_v2.py` con poda CCP reversible en `QUndoStack`, `univariate_dialog_v2.py`, `batch_scoring_dialog.py`, `champion_challenger_dialog.py` con alerta ámbar `mixed_governance_warning` `DEC-34`, `ecl_dialog_v2.py` exclusivo `BANKING` con aviso prudencial vs. IFRS 9 PIT `DEC-34`, `manual_override_dialog_v2.py` de 6 columnas `DEC-31`, `Load OOT` con auto-navegación a `OOS / OOT Stability`, `_shell_mrm_wiring.py`), promoción de `WorkbenchShell` (GUI v2) como interfaz por defecto en `treegov_gui.py`/`app.py`, retiro de `14` módulos v1 huérfanos (**`44` módulos vivos en `frontend_v3/`**), saneamiento auditado de `17` archivos de test legacy v1 (`166` casos retirados, `22` tests en `test_gui_smoke.py` migrados a v2, `+3` tests nuevos), **`47` SVGs exactos**, **`EN=986 == ES=986`**, `docs/3.11_gui_design_system.md` archivado en `archive/legacy_docs/`, `docs/8.0_gui_design_system_v2.md` promovido a **`AS-BUILT VIGENTE`** y `§37` en `docs/design_decisions.md`. Completada (07/12/2026), suite histórica `714/714 PASSED`.
- **Fase 9.1 (`feat/phase9-1-ux-rules-validation`, `DEC-52..55`)** — `Session.describe_all_variables` + tool MCP #32 (`32` tools sincronizadas `32 == 32`) + `VariableProfileDTO` + `DefineVariableDialog` maestro-detalle con `Intervals...` CHAID integrado (`DEC-52`); `SurrogateRule` persistido en `TreeNode.surrogates` sin alterar `params_fingerprint` + 6 formatos de reglas (`sql`, `sql_select`, `sql_assign`, `python`, `decision`, `markdown`) + `use_labels`/`include_surrogates` + vocabulario estricto `unseen_policy` `("exclude", "majority", "error")` (`DEC-53`); `fixed_label_order`/`hold_training_order` en tabla de ganancias y gráficos con chip `#lblGainsOrderLocked` (`DEC-54`); esquema `scheme="none"` (100% Training, `n_test = 0`, `get_validation_status()`, fail-fast en `evaluate_oos()`, alertas MRM `UNVALIDATED — 100% Training` en Paso 4/Summary/HUD/Stability y `Load OOT` activo, `DEC-55`); reemplazo de 2 `assert` heredados en `crt_engine.py`/`validation.py`; `§38` en `docs/design_decisions.md`. Completada (07/12/2026), suite histórica `731/731 PASSED`.
- **Fase 9.2 (`feat/phase9-2-univariate-suite`, `DEC-56..65`)** — Delegado dedicado `backend_v3/_session_univariate.py` + cierre de **`MAY-02`** + procedencia inmutable `SessionState.model_scope`/`univariate_predictor` (`35` campos) + **`36` herramientas MCP** (`36 == 36`); ventana autónoma no modal `UnivariateDialog(QMainWindow)` escalable a 1,000+ predictores con worker `QThread` seguro, diálogo `frontend_v3/univariate_export_dialog.py` (`45` módulos vivos, cero `WOE`/`IV`), jerarquía tonal, paridad `RESEARCH`, identidad de marca oficial (`frontend_v3/resources/brand/`, `docs/assets/treegov_logo.png`), `CHANGELOG.md` y `§39` en `docs/design_decisions.md`. Completada (13/12/2026), suite histórica `778/778 PASSED`.
- **Fase 9.3 (`feat/phase9-3-algorithmic-completeness`, `DEC-66..72`)** — Registro declarativo extensible `backend_v3/engine_registry.py` (`29` módulos en `backend_v3/`); `min_parent_size`, CHAID $G^2$ (Agresti 2013) / `allow_split_merged` (Kass 1980 §3.4) / `bonferroni_adjust` configurable; C&RT `Twoing` y `Ordered Twoing` (Breiman et al. 1984 §4.3.2–§4.3.3); `cost_matrix`, `priors` y `adjust_priors_by_costs` activos (§4.4) con inclusión obligatoria en `params_fingerprint` SHA-256 (preservando `pd_final` calibrada); poda automatizada `1-SE` (`auto_prune`, `grow_and_prune`, §3.4.3) y `Session.unprune()` explícito; concordancia ponderada de subrogados $\lambda_w$ (§5.3) y estratificación ponderada `stratify_by="weight"` (Graham 1969 LPT) cerrando `§13.3`, `§13.6.2` y `§18.8`; `SessionState` con `39` campos; `frontend_v3/_advanced_tabs.py` con `GenericEngineTab` (`46` módulos vivos, `24` objetos DTO); **`38` herramientas MCP** (`38 == 38`: `list_engines`, `grow_and_prune`); endurecimiento MRM `DEC-72` (`-0.0` en `Pruner`, hidratación de validación en Resumen, `New Tree...` sin pestañas fantasma, identidad algorítmica sincronizada, sombreado de clase predicha en nodos, selector global de muestra en barra superior, `AboutTreeGovDialog` ejecutivo) y `§40` en `docs/design_decisions.md`. Completada (16/12/2026), suite **`823/823 PASSED`** (`47` archivos de prueba, **`EN=1328 == ES=1328`**, `workbench_shell.py = 549 L`, `_shell_workspace.py = 497 L`, `_shell_menus.py = 542 L`). Siguiente y última etapa previa a `v1.0.0` estable: **Fase 9.4 (Crecimiento Interactivo y Edición por Nodo)**.

### Verificación manual de la GUI (13/10/2026)

La GUI se abrió en pantalla real por primera vez y se recorrió el flujo completo con el *dataset* sintético `data/credit_risk_dataset.csv`: cargar CSV, asistente de 4 pasos, entrenamiento CRT, evaluación OOS, gains table, matriz de clasificación con umbrales variables, export HTML y tema oscuro. Todos los pasos funcionaron correctamente y los valores numéricos mostrados coinciden con la corrida headless (PD raíz 6.65%, Gini OOS 0.4265, KS 0.3614). Se registraron 8 hallazgos de usabilidad y estética (H1 a H8) como deuda diferida. Ver `docs/roadmap.md` sección Deferred y `docs/audit_log.md` entrada del 13/10/2026.

### Fase 4.0.c — Integración GUI de exportadores ✅ Completada (01/11/2026)

Cierra la Fase 4.0. Tres acciones nuevas en el menú Archivo
(`act_export_sql`, `act_export_python`, `act_export_markdown`)
deshabilitadas hasta que exista un modelo entrenado, cableadas a
`Session.export_to_{sql,python,markdown}` (wrappers de
`backend_v3.exporters`). El slot `_export_payload(kind)` construye
`(contenido, filtro, nombre_por_defecto)` sin tocar diálogos
(testable en headless); `_save_export(kind, ...)` abre el
`QFileDialog` y escribe UTF-8. Cierra también la deuda silenciosa de
la Fase 4.0.b: 4 tests nuevos para `export_to_markdown` en
`tests/test_exporters.py`. Suite 532/532. Diseño:
`docs/4.0_design_exports.md`. Decisión: `docs/design_decisions.md`
§19.1. Cierre: `docs/audit_log.md` entrada del 01/11/2026.

### Fase 5.0.a — Esqueleto headless MCP ✅ Completada (01/11/2026)

Se crea la capa `mcp_v3/` (sin SDK de MCP, testeable headless): `dto.py`
con el conversor JSON-nativo `_jsonable` (NaN/Inf → `None`; Invariante
I-3: `json.dumps(payload, allow_nan=False)` nunca lanza) y `tools.py`
con el registro plano de 24 `ToolDescriptor` frozen (nombre,
descripción, `method_name` en `Session`, `min_state` de la máquina
`FlowState`; Invariante I-4). 11 tests nuevos en
`tests/test_mcp_tools.py` y el paquete entra en el wheel
(`pyproject.toml`). Suite 532/532. Diseño: `docs/5.0_design_mcp.md`.
Cierre: `docs/audit_log.md` entrada del 01/11/2026.

### Fase 5.0.b — Servidor MCP stdio ✅ Completada (01/11/2026)

Se implementa el servidor con el SDK oficial FastMCP (pin
`mcp>=1.0.0,<2.0.0`: la v2 renombra FastMCP → MCPServer) y el entry
point `treegov_mcp.py` (consola `treegov-mcp`). La ejecución empírica
con el SDK real reveló 3 bugs, resueltos: (1) `_jsonable` sin rama
`enum.Enum` — los estados se serializaban crudos ("FlowState.X"; hoy
riden as `"DATA_LOADED"` vía `.name`); (2) el default
`evaluate_oos(n_groups=10)` violaba el guard de Hosmer-Lemeshow en
datasets pequeños — adaptativo `max(3, min(10, n_test//5))` (D20);
(3) 5 herramientas DTO devolvían NaN/Inf crudos, ahora envueltas con
`_jsonable` (I-3). 3 tests E2E en `tests/test_mcp_server.py`
(SDK 1.30.0 en el .venv, `pip check` limpio). Suite 532/532. Diseño:
`docs/5.0_design_mcp.md`. Cierre: `docs/audit_log.md` entrada del
01/11/2026.

### Fase 5.0.c — Paridad E2E y fix de exportadores ✅ Completada (01/11/2026)

Se añade `tests/test_mcp_parity.py`: un cliente LLM simulado ejecuta
cargar → `fix_spec` → `partition` → `train` → `evaluate_oos` → exportación
triple con CRT, QUEST, CHAID y CHAID_EXHAUSTIVE, verificando fingerprints
y JSON estricto (`allow_nan=False`, I-3). El test detectó H-5.0.c-1: los
exportadores no representaban splits CHAID continuos con bins fusionados.
El fix deriva las condiciones desde `split.branches` mediante
`_merged_bin_branches`, con validación de partición contigua y exhaustiva,
y envía la rama superior al `ELSE` residual. Tres tests de regresión en
`tests/test_exporters.py` fijan la paridad de scoring; la verificación
sobre los árboles reales fue exacta en OOS y en el barrido de bins.
Suite 532/532. Decisión: `docs/design_decisions.md` §16.4. Cierre:
`docs/audit_log.md` entrada del 01/11/2026.

### Fase 5.0.d — Cierre de la Capa MCP ✅ Completada (01/11/2026)

Auditoría de seguridad de la capa MCP documentada en
`docs/security_audit.md` §5: acceso a rutas locales como riesgo aceptado,
transporte exclusivamente stdio, invariante I-7 de no escritura salvo logs
y ausencia de herramientas de exploración de directorios (D11). El diseño
`docs/5.0_design_mcp.md` queda marcado como implementado (as-built) y los
READMEs incorporan el quickstart de instalación y arranque. Suite 532/532.
Cierre: `docs/audit_log.md` entrada del 01/11/2026.

### Fase 4.0.1 — Categorical Exporters Unseen Policy ✅ Completada (02/11/2026)

**4.0.1.a y 4.0.1.b cerradas.** En 4.0.1.a se añadió `unseen_policy` a los tres exportadores y a sus wrappers, y se corrigió el silent mis-scoring categórico de Python.

**Fase 4.0.1.b (02/11/2026).** Los modos `"error"` y `"majority"` quedan implementados en SQL, Python y Markdown, con cabeceras y fallbacks específicos.
SQL emite `ELSE 1/0` con warnings de portabilidad; Python lanza `ValueError` o devuelve la PD mayoritaria y ajusta su firma por modo.
`_majority_leaf_pd` replica el criterio del backend con `n` físico; el default `"exclude"` conserva sus artefactos byte a byte.
Suite: 537/537. Diseño as-built y A1–A6: `docs/4.0.1_design_categorical_exporters.md`; decisión: `docs/design_decisions.md` §19.4.

### Fase 6.0 — Batch Scoring y Champion-Challenger Completada (02/11/2026)

**6.0.a y 6.0.b — Backend.** `backend_v3/scoring.py` implementa los DTOs
`ScoringBundle`, `BatchScoreSummary`, `ChampionChallengerRequest` y
`ChampionChallengerResult`, scoring por chunks, imputación congelada, rutas de
decisión y comparación por métricas. `Session.score_batch` publica un CSV con
las ocho columnas `treegov_*`, escritura atómica y rechazo de destinos
preexistentes (`FileExistsError` antes del temporal).
`Session.compare_champion_challenger` entrena un retador aislado con motor nuevo,
evalúa ambos modelos sobre la intersección enrutable y no muta el campeón ni
promueve automáticamente. La tabla incluye AUC, Gini, KS, PR-AUC, Brier y Brier
Skill con deltas y coberturas separadas.

**6.0.c — GUI.** `frontend_v3/scoring_dialogs.py` incorpora
`BatchScoringDialog`, `ChampionChallengerDialog` y sus workers `QThread`.
`frontend_v3/main_window.py` añade las acciones `_act_batch` y `_act_cc`,
habilitadas con `has_tree`; `frontend_v3/i18n.py` contiene las claves bilingües.
La tabla comparativa cumple Ctrl+C → TSV y la UI no contiene lógica analítica.

**6.0.d — MCP y hardening.** `mcp_v3/tools.py` y `mcp_v3/server.py` exponen
`score_batch` y `compare_champion_challenger`, para un total de 26 tools
(27 desde la Fase 7.0, con `calculate_ecl`). El
batch exige `output_path`, escribe localmente y devuelve solo resumen JSON; la
comparación no escribe archivos. `docs/security_audit.md` §6 y el hotfix de
`docs/audit_log.md` dejan trazada la excepción I-7 y la protección
anti-overwrite. Diseño as-built: `docs/6.0_design_batch_scoring.md` §6;
decisión: `docs/design_decisions.md` §21. Suite: **553/553 PASSED**.

### Fase 7.0 — IFRS 9 / ECL Completada (02/11/2026)

**7.0.a — Backend.** `backend_v3/ecl.py` y `Session.calculate_ecl` implementan staging determinista, validación por exposición y ECL simplificada PD × LGD × EAD, con horizontes a 12 meses/vida y descuento EIR opcional.
**7.0.b — GUI.** `frontend_v3/ecl_dialog.py` incorpora `ECLDialog` y worker, integrados en `MainWindow` con i18n EN/ES, gating por modelo entrenado y tabla de resumen con Ctrl+C → TSV.
**7.0.c — MCP.** La tool `calculate_ecl` expone el mismo resumen mediante JSON estricto; los tests unitarios, GUI headless y E2E MCP cierran la fase con suite verde.

### Backlog post-Fase 7 — cierre parcial ✅ (03/11/2026)

Las 52 deudas del backlog forense están resueltas (commits cdf6de4,
f9e1c73, y los de CV e iconos). Dos hitos notables:

- **Fase 2.1.b (CV + guardrail).** Validación cruzada k-fold
  estratificada como modo alternativo (`Session.partition(scheme="cv",
  k=...)`), con media ± desviación estándar sobre k folds y modelo
  final entrenado con el 100% de los datos. Guardrail de imports
  instalado también en la capa GUI (`frontend_v3.__init__`).
- **B1 (iconos SVG).** 22 iconos de Bootstrap Icons v1.11.3 (MIT)
  sustituyen a los `QStyle.StandardPixmap` en toolbar y wizard, con
  recolocación automática al cambiar de tema.

Pendiente formal antes de 1.0.0: decisión de distribución (PyPI solo
/ + PyInstaller / + Inno Setup / + MSI / firma digital).

### Fase 1 — Limpieza e Higiene del Repositorio ✅ Completada (20/11/2026)

Saneamiento estructural ejecutado en `chore/phase1-repo-cleanup` (integrado en `main`, commit `3516939`) a partir de los informes `C1`, `C3` y `F1`:
- **Reducción de tamaño en disco:** de **3,569.37 MB (3.49 GB)** a **6.12 MB** (99.83% menos) tras migrar la ejecución al entorno virtual limpio externo `%LOCALAPPDATA%\venvs\treegov-311` (Python 3.11.9) y eliminar `.venv/`, `.venv_linux/`, `.venv_3.14_backup/`, cachés `__pycache__/`, 85 logs históricos, residuos de Aider/Node y `archive/legacy_ui_sprint3/`.
- **Compactación Git y trazabilidad:** `git gc --prune=now` (1,225 objetos sueltos → 1 packfile de 1.69 MiB); des-rastreo de `archive/legacy_docs/` del índice Git; endurecimiento de `.gitignore`/`.aiderignore` (`logs/`, `.env*`, `*.pem`, `*.key`, `.venv*/`, `audit_reports/`, `diff_*.txt`) y anonimización de rutas personales en `AGENTS.md`. Suite verificada: **660/660 PASSED**.

### Fase 2 — Remediación Integral MRM (`2A`–`2I`, 16/16 hallazgos críticos + `MEN-05` cerrados) ✅ Completada (20/11/2026)

Ejecutada sobre las ramas `release/phase2-mrm-fixes` (integrada en `main` como tag histórico `v1.0.0rc8` en GitHub sin subida a PyPI) y `release/phase2-biblio-1.0.0rc9` cerrando **16/16 hallazgos críticos (`CRIT-01`–`CRIT-16`)** más **`MEN-05`** del informe `audit_reports/F1_Informe_Ejecutivo_Final.md` y preparando la release objetivo de PyPI **`v1.0.0rc9`** (**752/752 PASSED**, `+92` tests de regresión respecto a `1.0.0rc7`):
- **Bloque 2A (`CRIT-01`, `CRIT-04`, `CRIT-12` parcial — §27):** fuente única `validation.select_majority_leaf(model)`; paridad exacta `SQL (SQLite) == Python == predict_pd` con identificadores ANSI `"..."`, `None`/`NaN` sin imports en Python, `WHEN >` + `ELSE` en CHAID fusionado, guardas de finitud/ciclos, transparencia multiclase en exportadores y `unseen_policy` en Champion-Challenger. (673/673)
- **Bloque 2B (`CRIT-03`, `CRIT-05`, `CRIT-06`, `CRIT-07` — §28):** clasificación estricta Basilea III CRE 32.4 (`BASEL_PD_FLOOR_MIN = 0.0005`, `classify_governance_mode` → `BANKING`/`RESEARCH`/`CUSTOM`, `pd_floor < 0.5`); `Session.active_tree` conectando `pruned_tree` a todos los consumidores y GUI con invalidación de métricas obsoletas; remapeo de `parent_id` en `_reindex_tree`; atomicidad de `fix_spec`/`train`/`load_oot` (exclusión de `weight_col`/`population_col`, rechazo de `NaT`) y propagación de población al `params_fingerprint`. (683/683)
- **Bloque 2C (`CRIT-02`, `CRIT-15` — §29):** conversión UI `% -> decimal` de EIR en `ECLDialog`, `eir >= 0`, `PD = 1.0` obligatorio en Etapa 3 y provisión combinada por etapa (`total_ecl_staged` / `ecl_applicable`); confinamiento MCP `TREEGOV_MCP_ROOT` solo `.csv`, bloqueo anti-sobrescritura en `score_batch`, validación fail-fast, `RLock`, `_jsonable` completo con normalización de claves y Caja Blanca en `treegov_mcp.py`. (706/706)
- **Bloque 2D (`CRIT-08`, `CRIT-16` — §30):** soporte multiclase $K \ge 3$ extremo a extremo (targets de texto, traducción canónica en `get_gains_table`, `ClassificationMatrix.class_labels`, resolución segura de `target_type` en `Session.train`, matriz dinámica $K \times K$ en GUI/HTML) y endurecimiento SR 11-7 de `ModelWizard` (bloqueo de `"No validar"`, resumen CV escapado y validación estricta de matriz de costos sin matriz fantasma). (717/717)
- **Bloque 2E (`CRIT-09`, `CRIT-10` — §31):** varianza ponderada de confiabilidad de Kish y raíces Citardauq en QUEST (con dominio $[\min(x), \max(x))$ y no secuestro por $F = \infty$), `bonferroni_adjust` logarítmico sin overflow, `_weighted_median` tolerante, rechazo `±inf` en `TrainOnlyImputer`/C&RT/CHAID, Gini normalizado / sumas inversas / varianza centrada (Chan, Golub & LeVeque 1983) y selección Cochran-elegible en Exhaustive CHAID. (735/735)
- **Bloque 2F (`CRIT-11`, `CRIT-12` — §32):** guardas anti-`NaN`/no-finitos en `TreeBuilder`, `splitting`, `validation` y `reporting`; `w_accuracy` binario; Hosmer-Lemeshow OOS *tie-preserving* invariante al orden con `df = G_eff` (Hosmer, Lemeshow & Sturdivant 2013 §5.2.2) y `_HL_EPS = 1e-6`; `StabilityMonitor` (`eps` conectado/validado, `leaf_psi` invariante a escala, `covariate_csi` `(a, b]` + `<MISSING>` + continuas constantes); `evaluate_oot` compatible con CV y `Gini_train <= 0` → `UNDETERMINED`. (748/748)
- **Bloque 2G (`CRIT-13`, `CRIT-14` — §33):** sincronización integral SR 11-7 (`docs/methodology.md` con §5.4 Atípicos y §8.9bis, `3.10.b_design_chaid_binning.md`, `design_decisions.md`, `api.md`); `TreeNode.gini_impurity` con etiqueta `Impurity (I_G)`; precalculo backend en `GainsRow` y `oot["csi_worst_flag"]`; guardia Caja Blanca ampliada a 12 raíces auto-instalada; guardrail AST bidireccional de Sala Limpia (`test_frontend_clean_room` + `test_backend_clean_room`); y oráculo matemático manual puro en `test_statistics.py`. (752/752)
- **Bloque 2H (cierre documental y tag histórico `v1.0.0rc8`):** bump coordinado de versión (`1.0.0rc7` → `1.0.0rc8`), sincronización de los 12 documentos del proyecto y registro del inventario diferido `MAY-01`–`MAY-10` / `MEN-01`–`MEN-08` para Fase 3 en `docs/roadmap.md` (tag `v1.0.0rc8` publicado solo en GitHub). (752/752)
- **Bloque 2I (`MEN-05` cerrado, parcial `MAY-10` y release `1.0.0rc9`):** saneamiento bibliográfico total bajo invariante AST estricto de cero cambios de lógica: paridad exacta de 24 referencias académicas + 4 normas regulatorias en `README.md`, `README.es.md` y `docs/methodology.md`; aclaración MRM sin Rao-Scott/DEFF; eliminación de 5 enlaces muertos a `docs/model_risk_assessment.md` y de la frase residual `IFRS 9` en `design_decisions.md §9.3`; citas completas en docstrings/comentarios de 14 módulos de `backend_v3/` y 6 módulos de `tests/`; bump coordinado `1.0.0rc8` → `1.0.0rc9` (`pyproject.toml`, `frontend_v3/__init__.py`) y sincronización documental. (752/752)

### Fase 8.0 — Ola 1 (`1A + 1B + 1C`): Facade `Session`, Tier A `EXT-01..11`, 31 Tools MCP y `SessionCoordinator` ✅ Completada (29/11/2026)

Ejecutada en la rama **`feat/phase8-ola1`** bajo la especificación Clean Room `docs/8.0_gui_design_system_v2.md` + `docs/8.0.f_design_contracts_decomposition_and_backlog.md`, preservando `docs/3.11_gui_design_system.md` (contrato *as-built* v1 hasta Ola 4) y `tests/test_exporters.py` intactos (**`781/781 PASSED`**, `+29` tests nuevos en 5 archivos):
- **Sub-ola 1A — Facade `Session` (`BR-06`, `DEC-39`, parcial `MAY-01`/`MAY-02`):** descomposición de `backend_v3/session_state.py` (`2,601 L → 442 L`) en 6 módulos cohesivos internos (`_session_data.py`, `_session_modeling.py`, `_session_validation.py`, `_session_reporting.py`, `_session_interventions.py`, `_session_scoring.py`) con paridad AST `46/46` métodos previos (`+3` aditivos = `49`), `33` campos exactos en `SessionState`, atomicidad *validate-then-commit*, `copy.deepcopy` en `get_cv_report()`, `0` `assert` y `0` imports de Qt.
- **Sub-ola 1B — Extensiones Tier A `EXT-01..11` y `31` tools MCP (`P-1..P-5` + `MAY-05`):** `get_tree_sample_stats` (`EXT-01`), `engine_params` (`EXT-02`), `intervals` CHAID con `MAX_INTERVALS=100` y `validate_custom_intervals` (`EXT-03`), `get_node_cases` paginado/multi-nodo (`EXT-04`), `export_model_json`/`export_model_xml` + `governance_context=None` (`EXT-05`), `train` MCP (`EXT-06`), guarda `ECL_REQUIRES_BANKING` (`EXT-07`), timestamps ISO-8601 UTC + `strict_audit` + `revert_override` (`EXT-08`), modos de gobernanza en `ChampionChallengerResult` (`EXT-09`), `partition(scheme, k)` + `4` tools MCP de lectura (`get_rules`, `get_summary`, `get_node_cases`, `get_cv_report`) elevando el registro a **`31` tools** verificados vía `validate_registry_sync` (`EXT-10`), y persistencia atómica `.tgproj` (`backend_v3/project_io.py`, `allow_nan=False`, UTF-8 sin BOM, re-exportado vía `session_state.py`, `EXT-11`).
- **Sub-ola 1C — Frontera UI desacoplada (§34):** `frontend_v3/view_models.py` (`481 L`, `18` DTOs frozen/slotted, `0` Qt / `0` `backend_v3`), `frontend_v3/_coordinator_dto_mappers.py` (`464 L`, `0` Qt / `0` `backend_v3`) y `frontend_v3/session_coordinator.py` (`842 L`, `_sessions: dict[str, Session]`, `12` señales Qt y `CoordinatorTaskWorker` con `RLock`). Ver `docs/design_decisions.md` §34.

### Fase 8.0 — Ola 2 (`2A + 2B + 2C + 2D`): Sistema Visual v2, 40 SVGs, i18n Tri-Estado y `WorkbenchShell` Multi-Árbol ✅ Completada (03/12/2026)

Ejecutada en la rama **`feat/phase8-ola2`** bajo `docs/8.0_gui_design_system_v2.md` y superando la **Compuerta Visual Humana obligatoria en pantalla real**, preservando intactos `main_window.py`, `wizard.py`, `tree_view.py`, `backend_v3/`, `mcp_v3/`, `docs/3.11_gui_design_system.md` y `pyproject.toml` (`1.0.0rc9`) (**`834/834 PASSED`**, `+53` tests nuevos):
- **Sub-ola 2A — Capa L0 (`theme.py`, `styles.qss`, `icons.py`, `i18n.py`, `clipboard_utils.py`):** `35` tokens semánticos WCAG 2.1 AA (`SEMANTIC_TOKENS_V2`, con `3` ajustes matemáticos `>= 4.5:1`: `light.STATUS_OK_BG=#EAF6ED`, `light.STATUS_CRIT_BG=#FFF7F6`, `dark.STATUS_CRIT_BG=#2D1414`), `styles.qss` normalizado a LF sin BOM (`MEN-02`/`MEN-04`), **`40` SVGs** HiDPI `currentColor` verificados en `test_svg_icons_inventory_40`, `tr_term` tri-estado estricto (`655/655` EN=ES, `disconnect_language_bus`, `DEC-33`, `MAY-04`) y `clipboard_utils.py` TSV anti-fórmulas (`DEC-08`, `REM-02`, `MAY-01`).
- **Sub-olas 2B + 2C + 2D — Shell Multi-Árbol paralelo y Compuerta Visual Humana (§35):** `workbench_shell.py` (`549 L <= 550 L`), `_shell_menus.py` (`499 L <= 500 L`), `_shell_workspace.py` (`500 L <= 500 L`), `action_registry.py` (`654 L`), `project_explorer.py` (`590 L`), `properties_hud.py` (`661 L`) y selector opt-in `--v2` / `TREEGOV_UI_V2=1` en `app.py`; `0` `backend_v3` en L3, `0` hex inline, `0` `assert` prod, `0` `TODO(zona_gris)`; empty states `Page 0` sin tablas fantasma, `zoomCombo` bidireccional, 100% ES, ocultación declarativa de HUD/pills y deshabilitación de `act_toggle_dock_hud` (`F8`) en `EMPTY` (`CB-S2-07`), y escape limpio de `&` en menús vs. `&` único en `QDockWidget` y tooltips de `QAction`. Ver `docs/design_decisions.md` §35.

### Fase 8.0 — Ola 3: `ModelWizard` de 5 Pasos, `TreeCanvas`/`TreeMap` Interactivos, Paneles Ejecutivos, 7 Exportaciones y 47 SVGs Duotono ✅ Completada (06/12/2026)

Ejecutada en la rama **`feat/phase8-ola3`** bajo `docs/8.0_gui_design_system_v2.md` y las Enmiendas `8.0-A1..A3` (`DEC-44..51`), preservando intactos `backend_v3/`, `mcp_v3/`, los módulos v1 legados (`main_window.py`, `wizard.py`, `tree_view.py`), `docs/3.11_gui_design_system.md`, `tests/test_exporters.py` y `pyproject.toml` (`1.0.0rc9`) (**`869/869 PASSED`**, `+35` tests nuevos):
- **Wizard modular de 5 pasos (`9` módulos planos L2, `DEC-47`):** `model_wizard.py`, `algorithm_step.py`, `data_variables_step.py`, `predictors_step.py`, `validation_step.py`, `governance_step.py`, `define_variable_dialog.py`, `intervals_dialog.py` y `advanced_options_dialog.py`, con deshabilitación visual estricta (`setEnabled(False)`) de las ramas inactivas en todos los selectores mutuamente excluyentes.
- **Lienzo interactivo y minimapa limpio (`5` módulos L2, `DEC-46`, `DEC-49`, `DEC-51`):** `node_item.py` (`220×110`, modos `both`/`table`/`chart`, colapso `[-]`/`[+]`), `tree_canvas.py` (orientaciones `TD`/`LR`/`RL`, `#treeCanvasToolbar` de 5 grupos), `selection_controller.py`, `node_context_menu.py` y `tree_map_v2.py` sobre `QGraphicsView` sin overlay bloqueante e IDs centrados.
- **4 paneles analíticos ejecutivos, 7 exportaciones y cableado (`DEC-50`, `DEC-51`):** `data_viewer_v2.py`, `summary_panel_v2.py` (`QTextBrowser` + `Copy Report`), `gains_risks_panel_v2.py` (`9` columnas ejecutivas + `7` ordenamientos + `Copy Table (TSV)` + visibilidad contextual de `Formato...` en `0`/`1` + `Risks & Classification` + `OOS / OOT / K-Fold CV Stability`), `gains_charts.py` (grilla 4×4, auto-escala de respuesta, etiquetas de referencia, crosshair + hover/click sincronizado en los 3 gráficos + `Copiar Gráficos (PNG)`), `rules_panel_v2.py` (banda ejecutiva + resaltado de sintaxis + `RulesExportPackager`), `export_utils_v2.py` (`7` flujos atómicos UTF-8 sin BOM), `terminal_rule_dialog.py` y `_shell_wiring.py` (manteniendo `workbench_shell.py = 550 L`).
- **Iconografía duotono y paridad i18n (`DEC-48`):** `icons.py` (`265 L`) con **`47` SVGs exactos** (`test_svg_icons_inventory_47`) y `i18n.py` con **`EN=933 == ES=933`**. Ver `docs/design_decisions.md` §36.

### Fase 8.0 — Ola 4 y Cierre Completo de Fase 8.0: Diálogos MRM en L2, Promoción GUI v2 por Defecto, Retiro v1 y Saneamiento Auditado ✅ Completada (07/12/2026)

Ejecutada en la rama **`feat/phase8-ola4`** cerrando integralmente las **Olas 1–4 de Fase 8.0** (versión **`1.0.0rc9`** preservada conforme al protocolo PyPI, **`714/714 PASSED`** en `41` archivos de test, `44` módulos vivos en `frontend_v3/`, `47` SVGs exactos, `EN=986 == ES=986`):
- **Ola 4A — 7 flujos/diálogos MRM puros en capa L2 (`DEC-31`, `DEC-34`):** `prune_dialog_v2.py` (poda CCP reversible vía `_PruneTreeCommand` en `QUndoStack`), `univariate_dialog_v2.py` (ordenamiento numérico, enteros limpios, 4 decimales `.`), `batch_scoring_dialog.py` (guarda `input != output`), `champion_challenger_dialog.py` (comparación de 2 árboles del proyecto con alerta ámbar `mixed_governance_warning` `DEC-34`), `ecl_dialog_v2.py` (exclusivo `BANKING` con `GovernanceStamp` y aviso prudencial vs. IFRS 9 PIT `DEC-34`), `manual_override_dialog_v2.py` (6 columnas reglamentarias incluyendo `Justification / Details` `DEC-31`) y flujo `Load OOT` con auto-navegación a `Gains & Risks > OOS / OOT Stability`, todos cableados vía `_shell_mrm_wiring.py` (`282 L`) sobre `SessionCoordinator` (`936 L`, manteniendo `workbench_shell.py = 550 L`).
- **Ola 4B — Promoción GUI v2 por defecto, retiro v1 y saneamiento auditado de tests:** `treegov_gui.py` y `frontend_v3/app.py` lanzan `WorkbenchShell` (GUI v2) por defecto; retirados `14` módulos legacy v1 verificados por AST como 100% huérfanos (**`44` módulos vivos en `frontend_v3/`**); saneados `17` archivos de test legacy v1 (`166` casos retirados con cobertura v2 verificada en `docs/audit_log.md`), migrados `22` tests de `test_gui_smoke.py` a v2 y endurecido `test_packaging.py` (`7` tests con `test_treegov_gui_launches_workbench_shell_by_default` y `test_frontend_v3_strict_l0_l4_isolation`). Balance exacto: `877 - 166 + 3 = 714 passed, 0 failed`.
- **Ola 4C — Cierre documental final:** `docs/3.11_gui_design_system.md` archivado con cabecera histórica en `archive/legacy_docs/3.11_gui_design_system.md`; `docs/8.0_gui_design_system_v2.md` y `docs/8.0_design_session_ledger.md` promovidos a **`AS-BUILT VIGENTE — PHASE 8.0 COMPLETED (WAVES 1–4)`**; `§37` añadido en `docs/design_decisions.md`.

### Fase 9.1 (`DEC-52..55`): Define Variable Multi-Variable, Reglas Extendidas y Surrogates, Orden de Ganancias Bloqueado a Training y Esquema `scheme="none"` ✅ Completada (07/12/2026)

Ejecutada en la rama **`feat/phase9-1-ux-rules-validation`** bajo la especificación Clean Room `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` (ahora promovida a `AS-BUILT — PHASE 9.1 COMPLETED · PHASES 9.2–9.4 PLANNED`), preservando intactos `tests/test_exporters.py`, el nombre oficial **TreeGov** y la versión **`1.0.0rc9`** (**`731/731 PASSED`** en `43` archivos de test, **`32` tools MCP** sincronizadas `32 == 32`, **`44` módulos vivos en `frontend_v3/`**, `workbench_shell.py = 550 L`, **`47` SVGs exactos**, **`EN=1034 == ES=1034`**):
- **`DEC-52` (Define Variable multi-variable + tool MCP #32):** `Session.describe_all_variables(*, max_categories=200, promote_target=False)` en `backend_v3/_session_data.py` + Facade, registrada como tool MCP #32 en `mcp_v3/tools.py`/`server.py` (`32 == 32`), DTO inmutable `VariableProfileDTO` (`19` DTOs en `view_models.py`), `SessionCoordinator.get_variable_profiles` y `DefineVariableDialog` maestro-detalle (`782 L`) con `Valid`/`Missing`, alerta `REM-16`, `Intervals...` CHAID integrado (habilitado solo para `CHAID`/`CHAID_EXHAUSTIVE` + predictor `CONTINUOUS`) y confirmación `ConfirmDestructiveDialog` (`REM-06`) en árboles entrenados.
- **`DEC-53` (6 formatos de reglas + `SurrogateRule` + `unseen_policy` alineado):** `SurrogateRule` en `backend_v3/types.py` y `TreeNode.surrogates: tuple[SurrogateRule, ...] = ()` (`TreeModel.has_surrogates`) capturados en `TreeBuilder.build(...)` sin alterar `params_fingerprint`; 6 formatos gobernados (`sql`, `sql_select`, `sql_assign`, `python`, `decision`, `markdown`) en `backend_v3/exporters.py` (`export_to_sql_select`, `export_to_sql_assign`, `export_to_decision`) con `include_surrogates` (guarda fail-loud `ValueError` si `has_surrogates=False`), `use_labels`, `table_name`, `node_ids`, imputación `COALESCE` de Training y defaults byte-idénticos; alineación estricta de `unseen_policy` a `("exclude", "majority", "error")` en L1/L2/L4/MCP; controles contextuales en `RulesPanelV2` y sello `GovernanceStamp` (`BR-03`).
- **`DEC-54` (Orden de tabla de ganancias bloqueado a Training):** `fixed_label_order` en `backend_v3/reporting.py::build_gains_table` y `hold_training_order=False` en `Session.get_gains_table`/`mcp_v3/server.py`/`SessionCoordinator.get_gains_risks` (manejo seguro de hojas con `n=0` en OOS/OOT y acumulados monótonos, manteniendo Gini/AUC/KS invariantes); checkbox `#chkGainsHoldTrainingOrder` en `GainsFormatDialog` y chip `#lblGainsOrderLocked` en `Testing`/`OOT` bloqueando tabla y curvas `GainsCharts`.
- **`DEC-55` (Esquema `scheme="none"` sin validación interna + alertas MRM obligatorias):** `Session.partition(..., scheme="none")` (`_partition_none`: 100% población elegible a Training, `n_test = 0`, `train_frac = 1.0`, `params_fingerprint` distinto, persistido en `.tgproj`), `Session.get_validation_status()`, fail-fast `ValueError` en `evaluate_oos()`, preservación completa de `load_oot()`/`evaluate_oot()`, deshabilitación de `act_evaluate_oos`/`act_sample_test` con `act_load_oot` activo en `ActionPolicy`, y alertas no descartables `UNVALIDATED — 100% Training` en Paso 4 (`ValidationStep`), `SummaryPanelV2`, `PropertiesHudWidget` y `OOS / OOT Stability`. Además se reemplazaron `2` sentencias `assert` heredadas en `backend_v3/crt_engine.py` y `backend_v3/validation.py` por guardas explícitas `RuntimeError`. Ver `docs/design_decisions.md` §38.

### Fase 9.2 (`DEC-56..65`): Estudio Autónomo de Cribado Univariado, Exportación Masiva para Credit Scoring, Jerarquía Tonal, Paridad `RESEARCH` e Identidad Oficial de Marca ✅ Completada (13/12/2026)

Ejecutada en la rama **`feat/phase9-2-univariate-suite`** bajo la especificación Clean Room `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` (promovida a `AS-BUILT — PHASE 9.1 COMPLETED · PHASE 9.2 COMPLETED · PHASES 9.3–9.4 PLANNED`), preservando intactos `tests/test_exporters.py`, el nombre oficial **TreeGov** y la versión **`1.0.0rc9`** (**`778/778 PASSED`** en `45` archivos de test, **`36` tools MCP** sincronizadas `36 == 36`, **`45` módulos vivos en `frontend_v3/`**, `workbench_shell.py = 548 L`, `_shell_workspace.py = 496 L`, `_shell_menus.py = 544 L`, **`47` SVGs exactos** + `frontend_v3/resources/brand/`, **`EN=1231 == ES=1231`**):
- **`DEC-56` y `DEC-59` (Backend univariado + cierre `MAY-02` + `36` tools MCP):** Nuevo delegado `backend_v3/_session_univariate.py` (`UnivariateCancelledError`, `get_univariate_trees`, `run_univariate_study`, `get_univariate_model`, `create_univariate_child_session`, `get_univariate_bins_table`, `export_univariate_bins_csv`, `get_univariate_rules_bundle`, `export_univariate_features`, `export_univariate_sql`); soporte completo para `holdout`, K-Fold `cv` libre de fugas por fold (cerrando **`MAY-02`**) y `none` (`UNVALIDATED — In-Sample`), evaluación binaria y multiclase ($K \ge 3$) One-vs-Rest, `split_summary` legible sin `bin_N` y `monotonicity_flag` determinista; 4 nuevas herramientas MCP (`export_univariate_features`, `run_univariate_study`, `get_univariate_bins_table`, `get_univariate_rules_bundle`) confinadas bajo `TREEGOV_MCP_ROOT`.
- **`DEC-57`, `DEC-58` y `DEC-60` (Promoción al Workbench, Exportación Masiva cero `WOE`/`IV` y procedencia `UNIVARIATE`):** Promoción de árboles univariados seleccionados a pestañas reales del `WorkbenchShell` con `params_fingerprint` bit-idéntico y foco automático en `Tree`; nuevo diálogo puro L2 `frontend_v3/univariate_export_dialog.py` exportando `pd_<var>`, `node_<var>`, `bin_<var>` y `logit_pd_<var>` seguro (cero `WOE`/`IV`) en CSV anti-fórmulas, Parquet con metadatos de gobernanza y script ANSI SQL unificado con paridad SQLite; nuevos campos inmutables `SessionState.model_scope` y `SessionState.univariate_predictor` (`35` campos) visibles en `Summary`, `Gains & Risks`, `Rules`, `HUD` y cabeceras de exportación.
- **`DEC-61`–`DEC-64` (Ventana Autónoma `QMainWindow`, Worker `QThread`, Jerarquía Tonal y Paridad `RESEARCH`):** `UnivariateDialog(QMainWindow)` con dock `#dockUniConfig`, selección explícita de objetivo con alertas de clase mayoritaria/modal, `More parameters` colapsable, worker `QThread` no bloqueante con progreso/cancelación cooperativa, sincronización viva de tema desde `WorkbenchShell`, etiquetas de clase neutras por defecto, jerarquía tonal (`$SURFACE_SUBTLE` vs. `$SURFACE_ELEVATED`, separadores `2px`, conectores `1.4px`), centrado `_add_split_block`, holgura `18px` para `[-]`/`[+]` en `NodeItem`, coloreado relativo a la raíz ($0.7 r_0 / 1.3 r_0$) y paridad estricta `RESEARCH` vía `tr_term`.
- **`DEC-65` (Identidad Oficial de Marca y Documentación Ejecutiva):** Activos oficiales en `frontend_v3/resources/brand/` (`treegov_mark.svg`, `treegov_logo.png`) y `docs/assets/treegov_logo.png` con `load_brand_icon`/`load_brand_pixmap` en `frontend_v3/icons.py` integrados en 4 puntos controlados (iconos de aplicación/ventanas, `#emptyStateMark`, `#wizardBrandRail` en Paso 1 y `AboutTreeGovDialog`), creación de `CHANGELOG.md`, reestructuración ejecutiva de `README.md`/`README.es.md` y sincronización de `docs/philosophy.md`/`philosophy.es.md`. Ver `docs/design_decisions.md` §39.

### Fase 9.3 (`DEC-66..72`): Registro Extensible de Motores, Completitud Algorítmica, Sensibilidad Activa a Costes/Priors, Poda Automatizada `1-SE` y Endurecimiento MRM ✅ Completada (16/12/2026)

Ejecutada en la rama **`feat/phase9-3-algorithmic-completeness`** bajo la especificación Clean Room `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` (promovida a `AS-BUILT — PHASE 9.1 COMPLETED · PHASE 9.2 COMPLETED · PHASE 9.3 COMPLETED · PHASE 9.4 PLANNED`), preservando intactos `tests/test_exporters.py`, el nombre oficial **TreeGov** y la versión **`1.0.0rc9`** (**`823/823 PASSED`** en `47` archivos de prueba, **`38` herramientas MCP** sincronizadas `38 == 38`, **`46` módulos vivos en `frontend_v3/`**, **`29` módulos en `backend_v3/`**, `workbench_shell.py = 549 L`, `_shell_workspace.py = 497 L`, `_shell_menus.py = 542 L`, **`47` iconos SVG exactos** + `frontend_v3/resources/brand/`, **`EN=1328 == ES=1328`**):
- **`DEC-66` (Registro declarativo extensible `backend_v3/engine_registry.py`):** `EngineParameterSpec`, `EngineDescriptor`, `EngineRegistry`, `list_engine_descriptors`, `get_engine_descriptor`, `register_engine`, `unregister_engine`, `validate_engine_params`, `instantiate_engine` y `descriptor_to_dict`, eliminando ramificaciones fijas y habilitando la integración de futuros motores de caja blanca sin editar `Session`, `mcp_v3` ni `AdvancedOptionsDialog` (`GenericEngineTab`).
- **`DEC-67` (`min_parent_size`, CHAID $G^2$/re-partición/Bonferroni y C&RT Twoing/Ordered Twoing):** Piso de nodo padre `min_parent_size` (`leaf_reason="min_parent"`); `statistics.likelihood_ratio_g2` (Agresti 2013 §3.2.1), `allow_split_merged` (Kass 1980 §3.4) y `bonferroni_adjust` configurable con advertencia MRM en `ChaidEngine`; criterios `twoing` y `ordered_twoing` (Breiman et al. 1984 §4.3.2–§4.3.3) respetando el orden natural de dominio en `CrtEngine`.
- **`DEC-68` (Costes activos, probabilidades a priori, priors alterados e inclusión SHA-256):** Activación de `cost_matrix`, `priors` (`"training"`, `"equal"`, vector personalizado) y `adjust_priors_by_costs` (Breiman et al. 1984 §4.4) en asignación terminal de mínimo coste esperado (sin alterar `pd_final` calibrada ni el piso BCBS CRE 32.4), crecimiento de `CrtEngine`/`QuestEngine` y riesgo de `Pruner`, con inclusión obligatoria en `params_fingerprint` SHA-256 (superando `§18.8`) y paridad bit a bit en valores por defecto.
- **`DEC-69` y `DEC-70` (Poda automatizada `1-SE` y auditoría de ponderación muestral):** `Pruner.select_by_se_rule`, `Pruner.evaluate_holdout_sequence`, `Session.auto_prune` y `Session.grow_and_prune` (Breiman et al. 1984 §3.4.3 / §11.5) sobre Holdout y K-Fold CV libre de fugas (bloqueada en `scheme="none"` y motores no podables); concordancia ponderada de subrogados $\lambda_w$ en `CrtEngine` (superando `§13.3`) y estratificación opt-in `stratify_by="weight"` (Graham 1969 LPT) con diagnóstico `weight_balance` (cerrando `§13.6.2`).
- **`DEC-71` y `DEC-72` (`AdvancedOptionsDialog` dinámico, `38` herramientas MCP y endurecimiento MRM en vivo):** `frontend_v3/_advanced_tabs.py` (`46` módulos vivos, `24` objetos DTO en `view_models.py`, `39` campos en `SessionState`), herramientas MCP #37 `list_engines` y #38 `grow_and_prune`, recorte `-0.0 → +0.0` en `Pruner`, contrato explícito `Session.unprune()` con deshacer exacto `Ctrl+Z` y fila $T_0$ + diagnóstico de carteras desbalanceadas en `PruneDialog`, hidratación viva de Sección 4 en `SummaryPanelV2`, `New Tree...` libre de pestañas fantasma, identidad algorítmica sincronizada en `ProjectExplorer`/`PropertiesHUD`/`TreeCanvas`, sombreado de clase predicha en `NodeItem`, selector global de muestra en `#projectToolBar`, editores de un clic en `CostsTab`/`PriorsTab` y tarjeta ejecutiva en `AboutTreeGovDialog` (`marcrengel@gmail.com`). Ver `docs/design_decisions.md` §40.

### Fase 9.4 (`DEC-73..81`): Crecimiento Interactivo, `.tgproj` v2 y Pulido Institucional (`v1.0.0rc10`) ✅ Completada (26/12/2026)

Ejecutada en la rama **`feat/phase9-4-interactive-tree`** bajo `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` (§6, promovida a `AS-BUILT — PHASE 9.1–9.4 COMPLETED, v1.0.0rc10`), con corte de versión **`1.0.0rc10`** en `pyproject.toml` y `frontend_v3/__init__.py` (**`943/943 PASSED`** en `49` archivos de prueba, `test_packaging.py` `8/8`, `tests/test_exporters.py` 100% intacto, **`42` herramientas MCP** sincronizadas `42 == 42`, **`30` módulos en `backend_v3/`**, **`53` módulos vivos en `frontend_v3/`**, **`4` módulos en `mcp_v3/`**, `workbench_shell.py = 540 L`, `_shell_workspace.py = 447 L`, `_shell_menus.py = 543 L`, `_shell_interactive_wiring.py = 439 L`, **`47` iconos SVG exactos** + activos oficiales transparentes Claro/Oscuro y banners GitHub, **`EN=1,610 == ES=1,610`**):
- **`DEC-73`–`DEC-76` (Motor interactivo, `score_split` y `42` herramientas MCP):** costura `TreeBuilder` (`prepare`, `grow_from`, `GrowSeed`, `BuildContext`, `route_rows`), delegado `backend_v3/_session_structure.py` (`30` módulos `backend_v3/`), operaciones `grow_one_level`, `grow_branch`, `remove_branch`, `remove_one_level`, `move_node_sibling`, `list_node_candidates`, `select_predictor`, `select_surrogate`, `preview_split`, `define_split` (continuo, ordinal `REM-08` y nominal `REM-09`), deshacer/rehacer reversible por instantáneas sincronizado con `QUndoStack` (`Ctrl+Z`/`Ctrl+Y`) y 4 nuevas herramientas MCP (`list_node_candidates`, `grow_node`, `edit_node_split`, `reorder_node_children`).
- **`DEC-77`–`DEC-80` (Edición L1–L4, gobernanza en 2 modos, moda `ORDINAL`, `max_depth=0` y `.tgproj` v2):** `29` objetos DTO en `view_models.py`; bloqueo de muestra `Testing`/`OOT` en tres niveles; GUI y Model Wizard Paso 5 alineados estrictamente a 2 modos oficiales (`BANKING` y `RESEARCH`) manteniendo `CUSTOM` como salvaguarda *fail-closed* en backend/MCP; imputación por moda de entrenamiento para todos los predictores `ORDINAL`; huella canónica `<base_fp>-iN`; modo solo raíz `max_depth=0`; persistencia completa `.tgproj` v2 (`serialize_tree_model`/`deserialize_tree_model`, `dataset_n_rows`) con rehidratación viva no destructiva (`Session.rehydrate_live_training_cache`); desglose real por nodo en `Testing`/`OOT` (`Session.get_node_sample_breakdown`); aislamiento de `engine_params` entre motores en estudios univariados; y etiquetas atómicas `_CanvasLabelItem`.
- **`DEC-81` (Acabado institucional y limpieza pre-cierre):** 5 gráficos diagnósticos MRM (`Ganancias`, `KS`, `ROC/AUC`, `Tasa de respuesta`, `Lift`) con contraste en modo Oscuro, copia individual en PNG y sincronización bidireccional `Ganancias ↔ Mapa del Árbol`; Catálogo Maestro-Detalle de Algoritmos en 2 columnas; suite institucional de Ayuda (`frontend_v3/help_dialogs.py` con Atajos `F1`, Guía de gobernanza y Referencias Académicas/Regulatorias buscables con `26+4` enlaces clicables); Estudio Univariado de 2 pestañas (`Variables | Parámetros` y `Tramos / Hojas | Vista previa de regla`); marca oficial transparente Claro/Oscuro, isotipo tokenizado `treegov_mark.svg` y banners GitHub (`docs/assets/treegov_banner_light.jpg`, `docs/assets/treegov_banner_dark.jpg`); y retiro del panel auxiliar escaso `Split Side-by-Side`. Ver `docs/design_decisions.md` §41.

---

## 4. Arquitectura

### Principio de sala limpia

- `backend_v3/` — capa analítica pura (`30` módulos, 0 imports Qt, verificado por AST en `test_backend_clean_room`)
- `frontend_v3/` — capa de presentación PySide6 (`53` módulos vivos L0–L4, sin lógica analítica ni imports de `numpy`/`pandas`/`scipy` fuera de coordinador/mapeadores, aislamiento L0–L4 verificado por AST en `test_frontend_clean_room` y `test_frontend_v3_strict_l0_l4_isolation`)
- `mcp_v3/` — capa MCP *headless* sobre stdio (`4` módulos, `42` herramientas confinadas en `TREEGOV_MCP_ROOT`, 0 imports Qt)

### Estructura de directorios

```
TreeGov/
├── backend_v3/ # Capa analítica pura (30 módulos: Facade session_state.py + 8 _session_*.py incl. _session_structure.py + engine_registry.py + project_io.py v2)
├── frontend_v3/ # Capa de presentación PySide6 — interfaz v2 por defecto (53 módulos vivos, 47 iconos SVG duotono + resources/brand/, EN=1,610 == ES=1,610)
│ # L0 (6): __init__ (1.0.0rc10), app, theme, icons (47 iconos SVG + brand loaders), i18n, clipboard_utils
│ # L1 (2): view_models (29 objetos DTO), _coordinator_dto_mappers
│ # L2 Wizard y Opciones Avanzadas (10): model_wizard, algorithm_step (Catálogo Maestro-Detalle), data_variables_step,
│ #   predictors_step, validation_step, governance_step (2 modos BANKING/RESEARCH), define_variable_dialog,
│ #   intervals_dialog, advanced_options_dialog, _advanced_tabs (GenericEngineTab)
│ # L2 Canvas, Edición Interactiva y Mapa (11): node_item, tree_canvas, selection_controller, node_context_menu,
│ #   tree_map_v2, terminal_rule_dialog, mrm_justification_strip, select_predictor_dialog,
│ #   select_surrogate_dialog, define_split_dialog, _define_split_editors
│ # L2 Paneles/Export (6): data_viewer_v2, summary_panel_v2, gains_risks_panel_v2,
│ #   gains_charts (5 gráficos MRM), rules_panel_v2, export_utils_v2
│ # L2 Diálogos MRM, Estudio Univariado y Ayuda (8): prune_dialog_v2, univariate_dialog_v2 (2 pestañas),
│ #   univariate_export_dialog, batch_scoring_dialog, champion_challenger_dialog,
│ #   ecl_dialog_v2, manual_override_dialog_v2, help_dialogs
│ # L3 Shell (9): action_registry, project_explorer, properties_hud, workbench_shell (540 L),
│ #   _shell_menus (543 L), _shell_workspace (447 L), _shell_wiring, _shell_mrm_wiring, _shell_interactive_wiring (439 L)
│ # L4 Frontera (1): session_coordinator
├── mcp_v3/ # Capa MCP headless (4 módulos, 42 herramientas, Fase 5 + Bloque 2C + Fase 8.0 Ola 1 + Fases 9.1–9.4)
├── scripts/ # Herramientas operativas del repo (NO van en el wheel)
│ ├── fetch_datasets.py # Descarga UCI + verificación SHA256 → data/uci
│ ├── fetch_icons.py # Bootstrap Icons (MIT) → frontend_v3/resources/icons
│ ├── update_readme_date.py # Sincroniza la fecha de los README (--check)
│ └── validate_uci.py # Benchmark de 14 pares (dataset, motor) → informe
├── tests/ # Suite de pruebas (943 pruebas en 49 archivos)
├── docs/ # Documentación bilingüe + docs/assets/ (banners y logotipos Claro/Oscuro)
│ ├── methodology.md
│ ├── design_decisions.md
│ ├── api.md
│ ├── roadmap.md
│ ├── playbook.md
│ ├── security_audit.md
│ ├── scripts_design.md
│ ├── gui_i18n_governance_design.md
│ ├── philosophy.md
│ ├── philosophy.es.md
│ ├── estado_proyecto.md
│ ├── contexto_para_nueva_sesion.md
│ ├── prompt_para_asistente.md
│ ├── 3.1_design_multiclass.md
│ ├── 3.2_decisions_consolidated.md
│ ├── 3.3_design_population_categories.md
│ ├── 3.4_design_multiclass_crt_quest.md
│ ├── 3.5_design_multiclass_weighted_reports.md
│ ├── 3.6_design_public_datasets.md
│ ├── 3.6.e_design_non_banking.md
│ ├── 3.7_design_pre_release_fixes.md
│ ├── 3.8_design_regulatory_attribution.md
│ ├── 3.9_design_interactive_weighted_pruning.md
│ ├── 3.10.a_design_ux_ui_redesign.md
│ ├── 3.10.b_design_chaid_binning.md
│ ├── 3.11_design_interactive_tree.md
│ ├── 3.11_classic_tree_ui_reference.md
│ ├── 3.11.a_design_colab_theme.md
│ ├── 3.11.b_design_treemap_dataviewer.md
│ ├── 3.11.c_design_univariate_cost_matrix.md
│ ├── 3.11.d_design_context_menu_interactivity.md
│ ├── 3.11.e_design_treemap_rewrite.md
│ ├── 3.12_design_analysis_workspace.md
│ ├── 4.0_design_exports.md
│ ├── 4.0.1_design_categorical_exporters.md
│ ├── 5.0_design_mcp.md
│ ├── 6.0_design_batch_scoring.md
│ ├── 7.0_design_ifrs9.md
│ ├── 8.0_gui_design_system_v2.md # Contrato normativo AS-BUILT VIGENTE (Fase 8.0, + 8.0.a..8.0.f y Ledger)
│ ├── 9.0_design_phase9_mrm_and_interactive_workbench.md # Hoja de ruta Fase 9.0 y contrato AS-BUILT Fases 9.1–9.4 (DEC-52..81, v1.0.0rc10)
│ ├── assets/ # Banners GitHub (Light/Dark) y logotipos transparentes Claro/Oscuro de TreeGov
│ ├── validation_results_3.6.md
│ └── audit_log.md
├── archive/ # Documentos históricos (incl. archive/legacy_docs/3.11_gui_design_system.md)
├── data/ # Conjuntos de datos (solo lectura, excluido de Git)
├── logs/ # Registros por corrida (excluido de Git)
├── treegov.py # Orquestador headless
├── treegov_gui.py # Punto de entrada de la GUI (lanza WorkbenchShell GUI v2 por defecto)
├── treegov_mcp.py # Punto de entrada del servidor MCP (comando treegov-mcp)
├── pyproject.toml # Empaquetado (fuente oficial de dependencias, v1.0.0rc10, contacto marcrengel@gmail.com)
├── requirements.txt # Mínimos de trabajo (transitorio)
├── opencode.json # Configuración del proyecto OpenCode
├── CONVENTIONS.md # Convenciones operativas para Aider
├── AGENTS.md # Instrucciones para agentes IA (100% inglés)
├── CHANGELOG.md # Historial cronológico Keep-a-Changelog (Fases 0–9.4, v1.0.0rc10, inglés)
├── README.md # README institucional insignia (inglés)
├── README.es.md # README institucional insignia en español (RAE)
├── NOTICE.md # Aviso legal y atribución
├── LICENSE # Apache 2.0
├── .gitignore # Exclusiones de Git
├── .gitattributes # Normalización de line endings
├── .aiderignore # Exclusiones del repo-map de Aider
├── .aider.conf.example.yml # Plantilla de configuración de Aider
└── .treegovrules # Reglas de gobernanza para agentes IA
```

---

## 5. Decisiones arquitectónicas clave

| Decisión | Justificación |
|---|---|
| **GUI: PySide6** (no Streamlit) | Confidencialidad de datos bancarios: los datos no deben salir del escritorio del analista |
| **Caja blanca** (solo numpy/pandas/scipy) | Auditabilidad MRM: cada fórmula explícita con cita bibliográfica |
| **Gini = 2·AUC − 1** | Convención estándar en credit scoring (no confundir con Gini económico ni Gini = AUC − 0.5) |
| **Licencia Apache 2.0** | Permisiva, con cláusula de patentes, apta para uso bancario comercial |
| **Idioma de documentación** | Inglés por defecto (estándar *open source*); bilingüe README y philosophy; audit_log en español (histórico interno) |
| **Anti-leakage** | TrainOnlyImputer exclusivo sobre fold de entrenamiento |
| **OOT como archivo externo** | Nunca como partición aleatoria: validación temporal independiente |
| **GovernanceMode opcional (Fase 2.1)** | REGULATORY por defecto (Jeffreys + PD Floor, BCBS CRE 32.4); RESEARCH (PD cruda k/n sin floor) abre la herramienta a dominios no bancarios. Trazabilidad: el *fingerprint* del modelo etiqueta el modo efectivo (REGULATORY/RESEARCH/CUSTOM) |
| **Herramienta CLI fuera del .venv** | Aider instalado vía pipx con Python 3.11.9 independiente. Lección del 27/09: instalar herramientas CLI dentro del .venv del proyecto degradó numpy/scipy |
| **Proveedor de IA: Moonshot AI directo** | Migrado de NVIDIA NIM el 03/10/2026 por 504 recurrentes. Endpoint `https://api.moonshot.ai/v1`, costes $3/$15 por millón de tokens. Requiere `~/.aider.model.settings.yml` con `use_temperature: false` (Kimi K3 exige temperature=1). Cliente sigue siendo Aider (no OpenCode, no Kimi Code Desktop) |
| **`.gitattributes` con `-text`** | Previene mezcla de line endings (CRLF/LF) que genera diffs ruidosos (1218/1151 en lugar de 68 líneas reales). `-text` le dice a git "no normalices este archivo". Ver commit `7040046` |
| **Sala limpia de i18n** | Claves nombradas por estado (no por color). Tokens QSS semánticos en `theme.py` |
| **Documentación de fase cerrada: no se aplaza** | Regla de gobernanza (09/10/2026): al cerrar una sub-fase, audit_log + roadmap + estado_proyecto + documentos de contexto se actualizan en el mismo bloque de trabajo. Detalle en `docs/roadmap.md`, sección "Recorded architectural decisions" |

---

## 6. Auditorías y bugs resueltos

### Fase 0
- **Bug detectado:** `_group_sizes` con shape ambiguo cuando K=3 (target multiclase). Corregido con flag explícito.

### Fase 1.2
- **Bug crítico detectado en auditoría post-implementación:** confusión de cuadrantes `q_lr`/`q_rl` en el cálculo del agreement de surrogates (3 sitios). Corregido con reescritura usando cuadrantes explícitos.
- **Cobertura de tests ampliada:** 2 tests asimétricos + fixture exhaustivo limpio.

### Fase 1.3
- **FIX obligatorio:** `predict_leaf_assignment` con política `unseen_policy` (error/majority/exclude) para categorías nuevas en OOT.
- **FIX Media:** `gini_drop_alert(NaN) → "INDETERMINADO"` (evita reportar degradación indefinida como "sin alerta").
- **5 observaciones menores** aplicadas (tipado, numpy puro, RuntimeError, spec_order, oot_source).

### Fase 2.2
- **Bug detectado:** selección múltiple accidental en `TreeScene.select_node`. El nodo anterior permanecía seleccionado y `selected_node_id()` devolvía información errónea. Corregido con `self.clearSelection()` al inicio del método.

### Fase 2.3.d — bugs OpenCode documentados (histórico)
- GUI no genera mensaje final tras tool calls exitosas.
- Múltiples tool calls agotan cuota NVIDIA → 429.
- Notificación "Respuesta lista" sin haber ejecutado la tarea.
- **Diagnóstico completo en `docs/audit_log.md` (entrada 27/09/2026).**
- **Mitigación:** migración de OpenCode a Aider 0.86.2 el 27/09/2026.

### Fase 2.3.e.1 a 2.3.f
- **Incidente:** API key de NVIDIA pegada como placeholder literal en Aider → 403.
- **Incidente:** prompt de ~170 líneas a Aider → 504 timeout (2 intentos).
- **Lección:** prompts con bloques >100 líneas se trocean; excepción documentada para edición manual de docs.
- **Commit con mensaje engañoso** (`71978c5`): decía "add .aiderignore" pero solo commiteó `.gitignore`. Lección: los mensajes de commit deben reflejar contenido real.

### 03/10/2026 — Migración a Moonshot AI y normalización de line endings
- **Migración de proveedor de IA**: NVIDIA NIM → Moonshot AI directo por
  504 recurrentes. 3 iteraciones de configuración (401 de endpoint, 400 de
  temperature, éxito con `use_temperature: false`). Ver `audit_log.md`
  03/10/2026.
- **Line endings**: primer commit de la entrada de migración generó un diff
  de 1218/1151 líneas cuando solo había 68 reales. Causa: mezcla CRLF/LF al
  pegar en VS Code. Solución: `.gitattributes` con `* text=auto eol=lf` y
  excepción `docs/audit_log.md -text`. Ver `audit_log.md` 03/10/2026.
- **Configuración git global**: `core.autocrlf false` y `core.pager ""`
  (evita que la terminal se bloquee mostrando diffs largos).
- **Fase 2.4.c.2 — panel de reportes**: 3 sub-pasos (a: panel + i18n,
  b: cableado MainWindow, c: Export HTML + limpieza i18n + 7 tests).
  Documentada en `audit_log.md` con detalle de las 4 iteraciones de
  fix en `i18n.py` y las 2 excepciones de edición manual en VS Code.
- **Fase 2.4.b — backend de reportes**: `GainsTable` +
  `ClassificationMatrix` en `reporting.py`, 5 tests con valores
  verificados a mano (KS=220/589, AUC=10612.5/14725).  

Todos los bugs están registrados en `docs/audit_log.md` con trazabilidad numérica.

---

## 7. Suite de tests

| Módulo (`tests/`) | Tests |
|---|---|
| `test_statistics.py` | 30 |
| `test_chaid_engine.py` | 30 |
| `test_crt_engine.py` | 31 |
| `test_quest_engine.py` | 41 |
| `test_imputation.py` | 7 |
| `test_splitting.py` | 15 |
| `test_profiling.py` | 3 |
| `test_tree_builder.py` | 42 |
| `test_session_state.py` | 135 |
| `test_validation.py` | 35 |
| `test_pruning.py` | 7 |
| `test_stability.py` | 22 |
| `test_reporting.py` | 32 |
| `test_uci_integration.py` | 14 |
| `test_exporters.py` | 38 |
| `test_session_exporters.py` | 8 |
| `test_scoring.py` | 5 |
| `test_champion_challenger.py` | 6 |
| `test_ecl.py` | 19 |
| `test_tier_a_extensions.py` (backend — Ola 1) | 13 |
| `test_project_io.py` (backend — Ola 1 + Fase 9.4 `.tgproj` v2) | 5 |
| `test_mcp_tools.py` | 12 |
| `test_mcp_server.py` | 8 |
| `test_mcp_parity.py` | 5 |
| `test_mcp_scoring.py` | 3 |
| `test_mcp_ecl.py` | 1 |
| `test_mcp_tier_a.py` (MCP — Ola 1) | 5 |
| `test_scripts.py` (infraestructura) | 6 |
| `test_packaging.py` (`47` iconos SVG + `resources/brand/`, GUI v2 default, aislamiento L0–L4) | 8 |
| `test_gui_smoke.py` (GUI v2 + guardrails AST) | 22 |
| `test_icons.py` (frontend L0) | 5 |
| `test_view_models.py` (frontend L1 — Ola 1) | 3 |
| `test_session_coordinator.py` (frontend L4 — Ola 1) | 4 |
| `test_visual_system_v2.py` (frontend L0 — Ola 2 + `DEC-65`/`DEC-81` marca) | 11 |
| `test_i18n_tristate.py` (frontend L0 — Ola 2) | 20 |
| `test_clipboard_utils.py` (frontend L0 — Ola 2) | 7 |
| `test_workbench_shell_v2.py` (frontend L3 — Olas 2–4 + Fases 9.3–9.4) | 23 |
| `test_model_wizard_v2.py` (frontend L2 — Ola 3 + `DEC-81` catálogo) | 14 |
| `test_tree_canvas_v2.py` (frontend L2 — Ola 3 + `DEC-62`/`DEC-72`) | 10 |
| `test_panels_and_workbench_v2.py` (frontend L2/L3 — Ola 3 + Fase 9.4) | 13 |
| `test_mrm_dialogs_v2.py` (frontend L2 MRM + E2E — Ola 4) | 9 |
| `test_phase9_1_backend_mcp.py` (backend + MCP — Fase 9.1 `DEC-52..55`) | 11 |
| `test_phase9_1_frontend.py` (frontend L1–L4 — Fase 9.1 `DEC-52..55`) | 6 |
| `test_phase9_2_backend_mcp.py` (backend + MCP — Fase 9.2 `DEC-56..64`) | 22 |
| `test_phase9_2_frontend.py` (frontend L1–L4 — Fase 9.2 `DEC-56..64` + Fase 9.4) | 20 |
| `test_phase9_3_backend_mcp.py` (backend + MCP — Fase 9.3 `DEC-66..72`) | 30 |
| `test_phase9_3_frontend.py` (frontend L1–L4 — Fase 9.3 `DEC-66..72`) | 14 |
| `test_phase9_4_backend_mcp.py` (backend + MCP — Fase 9.4 `DEC-73..80`) | 54 |
| `test_phase9_4_frontend.py` (frontend L1–L4 — Fase 9.4 `DEC-77..81`) | 59 |
| **Total (`49` archivos)** | **943** |

**Ejecución (entorno limpio externo Python 3.11.9):** `& "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\python.exe" -m pytest tests -q` → **943/943 PASSED** *(823 línea base Fase 9.3 `+ 54` backend/MCP Fase 9.4 `+ 59` frontend Fase 9.4 `+ 7` refuerzos en suites v2/project_io/visual = `943`; `tests/test_packaging.py` `8/8`; `tests/test_exporters.py` 100% intacto)*

**Filosofía de tests:** valores de referencia verificados a mano, con cita bibliográfica. No se aceptan tests de autoreferencia.

---

## 8. Estándares regulatorios cubiertos

- **Basilea (BCBS CRE 32.4)** — PD Floors regulatorios (0.05% / 5 bps
  para corporativos, bancos y retail; 0.03% / 3 bps o exención para
  soberanos).
- **EBA/GL/2017/16** — Validación de parámetros PD/LGD en modelos IRB
- **IFRS 9 / NIIF 9** — Staging determinista, `PD = 1.0` en Etapa 3 y provisión combinada por etapa (`total_ecl_staged` / `ecl_applicable`; motor simplificado de un periodo y escenario único)
- **SR 11-7 / OCC 2011-12** — Model Risk Management (MRM)

---

## 9. Repositorios y recursos

| Recurso | Ubicación |
|---|---|
| GitHub | https://github.com/Marco-Rengel/treegov |
| PyPI | https://pypi.org/project/treegov/ |
| PyPI (release candidate vigente) | `1.0.0rc10` (corte estable `1.0.0` pendiente tras auditoría MCP en vivo) |
| Instalación | `pip install treegov` |
| Suite de tests | `& "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\python.exe" -m pytest tests -q` |
| Demo headless | `& "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\python.exe" treegov.py` |
| Benchmark N=1M | `& "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\python.exe" tests\benchmark_1m.py --n 1000000 --seed 42` |

---

## 10. Pendientes y decisiones abiertas

**Fase 1 (Higiene), Fase 2 (Remediación Integral MRM `2A`–`2I`, 16/16 `CRIT` + `MEN-05`), Fase 8.0 completa (Olas 1–4, `§34`–`§37`, `DEC-01..51`), Fase 9.1 (`§38`, `DEC-52..55`), Fase 9.2 (`§39`, `DEC-56..65`), Fase 9.3 (`§40`, `DEC-66..72`) y Fase 9.4 (`feat/phase9-4-interactive-tree`, `§41`, `DEC-73..81`, release candidate `v1.0.0rc10`) cerradas (26/12/2026).**
Suite **`943/943 PASSED`** (`49` archivos de prueba, `test_packaging.py` `8/8`, `42` herramientas MCP activas `42 == 42`, `30` módulos en `backend_v3/`, `53` módulos vivos en `frontend_v3/`, `4` módulos en `mcp_v3/`, `47` iconos SVG duotono + activos oficiales transparentes Claro/Oscuro y banners GitHub, `EN=1,610 == ES=1,610`, `workbench_shell.py = 540 L`, `_shell_workspace.py = 447 L`, `_shell_menus.py = 543 L`, `_shell_interactive_wiring.py = 439 L`, `CHANGELOG.md` y README institucionales actualizados con `26` referencias académicas + `4` regulatorias, `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` promovido a `AS-BUILT — PHASE 9.1–9.4 COMPLETED (DEC-52..81, v1.0.0rc10)`; verificado en `$env:LOCALAPPDATA\venvs\treegov-311`).
**Próximo paso:** (1) revisión humana e integración de `feat/phase9-4-interactive-tree` en `main`; (2) auditoría guiada en vivo de las **`42` herramientas MCP** sobre `treegov-mcp`; (3) corte final a **`v1.0.0` estable**, verificación de wheel (`47` iconos SVG + `resources/brand/*` + 3 módulos raíz) y publicación en PyPI, seguido del backlog post-v1.0 y la decisión de distribución (C1).

### Sesión documental — ✅ Bloque completo (24/09/2026)

- [x] Sincronizar entradas faltantes de Fase 1 y Fase 1.2 en `docs/audit_log.md` — Resuelto el 24/09/2026.
- [x] Enlace Filosofía → `docs/philosophy.md` en ambos READMEs — Resuelto el 24/09/2026.
- [x] Columna "Regulatory anchor" en la tabla de capacidades analíticas — Resuelto el 24/09/2026.
- [x] Aviso regulatorio reforzado con bloque visual (⚠️) — Resuelto el 24/09/2026.
- [x] Estado del proyecto visual con emojis/checklist en `roadmap.md` — Resuelto el 24/09/2026.
- [x] Bloque "Cómo se refleja esto en el diseño" en `philosophy.md` — Resuelto el 24/09/2026.

### Pendientes técnicos

- [x] **Decisión de proveedor de IA** — vigente OpenCode v2.2.5 + OpenCode Zen (DeepSeek V4 Flash Free / GLM-5.3-Flash-Free / Gemini / Kimi K3.1 Pro). Histórico: NVIDIA NIM → Moonshot AI directo (03/10/2026) → OpenCode Zen (01/11/2026). Ver `audit_log.md`.
- [x] **Herramienta activa de desarrollo** — OpenCode v2.2.5 + OpenCode Zen (multi-proveedor) desde el 01/11/2026 (Aider 0.86.2 como respaldo en pipx). Ver `audit_log.md`.
- [x] **Fase 2.4** — Reportes + integración. Completada el 03/10/2026.
- [x] **Fase 3.0** — Cierre de zona gris documental + 4 parámetros canónicos. Completada el 04/10/2026.
- [x] **Fase 3.1** — Multiclase (6 sub-fases a-f). Completada el 09/10/2026.
- [x] **Fase 3.2** — Ponderación por muestra: Cerrada 10/10/2026 (8 sub-fases a-h, suite 346/346).
- [x] **Fase 3.3** — Categorías de población. Completada 11/10/2026. 5 sub-fases (a-e). Suite 384/384.
- [x] **Fase 2.1.b** — CV scheme + guardrail runtime de imports backend. **Completada el 03/11/2026**: `stratified_kfold` (`backend_v3/splitting.py`), `Session.partition(scheme="cv", k=...)`, `Session.get_cv_report`, wizard con selector k, y guardrail de imports instalado en `frontend_v3/__init__.py` (B2a + B2b).
- [x] **Publicar `treegov 1.0.0a1` en PyPI** — completado el 03/10/2026. URL: https://pypi.org/project/treegov/1.0.0a1/
- [x] *Datasets* públicos para validación multi-dominio (Fase 3) — **Completado en Fase 3.6** con 6 datasets UCI: German Credit, Car Evaluation, Balance Scale, Breast Cancer WDBC, Iris, Blood Transfusion.
- [x] `requirements.txt` vs `pyproject.toml` — **Resuelto**: `pyproject.toml` es la fuente oficial de dependencias y `requirements.txt` queda como mínimos de trabajo. Los README lo declaran explícitamente ("pyproject.toml is source of truth").

### Pendientes diferidos / estructurales

- [ ] `CONTRIBUTING.md` en el repo (bloqueado por revisión legal).
- [ ] `docs/i18n/` para centralizar traducciones (cuando haya 5+ docs bilingües).
- [x] Mnemonics `&` en menús GUI (Fase 2.3). **Cerrado como diferido explícito**: `frontend_v3/main_window.py` documenta "Keyboard mnemonics ("&") deferred". La navegación por teclado queda fuera del alcance de 1.0.0.
- [x] QSettings persistencia de parámetros de gobernanza (Fase 2.1.b). **Cerrado como diferido explícito**: `QSettings` solo persiste el idioma (`language`); la gobernanza vive congelada en el `params_fingerprint` del modelo y no se restaura entre sesiones.
- [x] QThread para entrenamiento largo (Fase 2.3+). **Resuelto parcialmente por diseño**: los workers `QThread` existen para las operaciones largas de scoring (`BatchWorker`, `CCWorker` en `frontend_v3/scoring_dialogs.py`) y ECL (`ECLWorker` en `frontend_v3/ecl_dialog.py`); el entrenamiento del árbol sigue en el hilo principal.
- [x] Firma digital + instalador PyInstaller/Inno Setup (Fase 4). **Absorbido por la decisión C1** (método de distribución), todavía abierta: ver el bloque inicial de §10.
- [ ] Licencia comercial paralela (análisis legal si se considera).
- [x] Sub-fase de rediseño UX del asistente, visor del árbol y panel de reportes. 8 hallazgos H1 a H8 — **Resueltos entre Fases 3.7.e y 3.10.a**: H1-H2 en 3.7.e, H3-H8 en 3.10.a, H9-H13 en 3.10.a.1.
- [x] **Cierre de pendientes cosméticos de READMEs y philosophy** — commit 7334f65 (18/10/2026). Los tres ajustes cosméticos detectados el 17/10/2026 (mención CHAID Exhaustive, tabla solo en español, comillas tipográficas y título corregido) están cerrados. Sin cambios en backend_v3/ ni frontend_v3/; suite 422/422. Ver docs/audit_log.md entrada del 18/10/2026.
- [x] Deuda post-rc1, target: 1.0.0 estable: D13 (KS/AUC/Gini del gains table binaria no ponderados con pesos no triviales; contradicción visible entre panel OOS/OOT y Reports/HTML para la misma partición). **Resuelto el 20/10/2026** (ver audit_log y design_decisions §13.7).
- [x] Deuda post-rc1, target: 1.0.0 estable: `pruning.py` integrado en Session (vía `Session.prune()`), pero no en la GUI. **Diseño 3.9 (Poda Interactiva y Ponderada) aprobado el 20/10/2026**. Implementación completa (backend, Session y GUI) el 20/10/2026.
- [x] Deuda de trazabilidad: etiquetas de git `a1`–`a6` no creadas en el momento de la publicación. **RESUELTO 21/10/2026**: verificado con `git show-ref --tags`. Los tags `v1.0.0a1` a `v1.0.0a6` existen y apuntan a commits válidos; `v1.0.0rc1` y `v1.0.0rc2` también. El tag `v1.0.0rc3` no existe (consistente con el audit_log: rc3 quedó quemada por conflicto de inmutabilidad en PyPI, se sustituyó por rc4).

### Decisiones de largo plazo

- [ ] **Distribución:** método de empaquetado, firma digital, canal.
- [ ] **Publicación del repo en GitHub:** pendiente de revisión legal antes de hacerlo público.

---
## 11. Cómo reconstruir el contexto en una nueva sesión

Si se inicia una conversación nueva (con un agente de IA o con un colaborador):

1. Leer en orden:
   - `README.md` (inglés) o `README.es.md` (español)
   - `.treegovrules` (reglas de gobernanza)
   - `CONVENTIONS.md` (convenciones para Aider)
   - `docs/methodology.md` (metodología matemática)
   - `docs/design_decisions.md` (decisiones de implementación)
   - `docs/3.1_design_multiclass.md` (diseño de Fase 3.1, en curso)
   - `docs/api.md` (API pública)
   - `docs/roadmap.md` (plan de fases)
   - `docs/audit_log.md` (histórico de decisiones)
   - `docs/contexto_para_nueva_sesion.md` (bootstrap)

2. Comando para retomar el desarrollo (entorno externo `treegov-311` + Antigravity IDE):

```powershell
cd "<RUTA_LOCAL_DEL_REPO>"
& "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\Activate.ps1"
git status
python -m pytest tests -q
```

(Para el flujo operativo con Antigravity IDE y los respaldos históricos OpenCode/Aider, ver `docs/contexto_para_nueva_sesion.md` y `AGENTS.md`.)

3. Primer mensaje sugerido al agente:

> "Retomamos TreeGov. Fases 0 a 7, Fase 3.12, Fase 1 (Higiene, 3.49 GB → 6.12 MB), Fase 2 (Remediación Integral MRM `2A`–`2I`, 16/16 hallazgos críticos + `MEN-05` cerrados), **Fase 8.0 completa (Olas 1–4, `§34`–`§37`, `DEC-01..51`)**, **Fase 9.1 (`§38`, `DEC-52..55`)**, **Fase 9.2 (`§39`, `DEC-56..65`)**, **Fase 9.3 (`§40`, `DEC-66..72`)**, **Fase 9.4 (`§41`, `DEC-73..81`, `v1.0.0rc10`)** y **Enmienda `DEC-82` (`§42`, 27/12/2026)** cerradas en `fix/mcp-audit-hardening-dec82`: `30` módulos en `backend_v3/` (incl. `_session_structure.py`, `Session.reset_session()` y `.tgproj` v2), `53` módulos vivos en `frontend_v3/` (`workbench_shell.py = 540 L`, `_shell_workspace.py = 447 L`, `_shell_menus.py = 543 L`, `_shell_interactive_wiring.py = 439 L`, `help_dialogs.py`, exportación real XML/JSON en `File > Export > Model`), `4` módulos en `mcp_v3/` con **`45` herramientas MCP** (`45 == 45`, `reset_session`, `export_model_json`, `export_model_xml`, `StrictInt`, guardas limpias y 100% inglés), **`47` iconos SVG duotono** + marca oficial transparente Claro/Oscuro y banners GitHub, **`EN=1,610 == ES=1,610`**, `26` referencias académicas + `4` regulatorias y `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` actualizado con `§6.12` (`DEC-82`). Suite **`947/947 PASSED`** (`49` archivos de prueba en `$env:LOCALAPPDATA\venvs\treegov-311`, `test_packaging.py` `8/8`, versión **`1.0.0rc10`**). Próximo paso: integración en `main` → corte **`v1.0.0` estable y publicación en PyPI**."

---

## 12. Contacto y autoría

**Marco Rengel**
- Matemático con 16 años de experiencia en modelos de riesgo de crédito.
- Ex-analista en buró de crédito transnacional (2009-2016).
- Actualmente científico de datos en riesgos integrales en banca (desde 2023).
- GitHub: github.com/Marco-Rengel
- Email: marcrengel@gmail.com

---

*Documento mantenido tras cada fase cerrada. Fuente de verdad: el
repositorio en GitHub.*
