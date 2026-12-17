<p align="center"><img src="docs/assets/treegov_logo.png" alt="TreeGov — Risk Segmentation Workbench" width="460"></p>

<p align="center">
  <img src="https://img.shields.io/badge/Versi%C3%B3n-v1.0.0rc9-0D47A1?style=flat-square" alt="Versión v1.0.0rc9">
  <a href="LICENSE"><img src="https://img.shields.io/badge/Licencia-Apache--2.0-2E7D32?style=flat-square" alt="Licencia Apache-2.0"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-37474F?style=flat-square" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Pruebas-823%2F823%20aprobadas-2E7D32?style=flat-square" alt="Pruebas 823/823 aprobadas">
  <img src="https://img.shields.io/badge/MCP-38%20herramientas-1565C0?style=flat-square" alt="MCP 38 herramientas">
  <img src="https://img.shields.io/badge/Arquitectura-Clean--Room%20White--Box-37474F?style=flat-square" alt="Arquitectura Clean-Room White-Box">
</p>

<p align="center">
  <a href="README.md">English</a> | <strong>Español</strong><br/>
  <a href="#resumen-ejecutivo">Resumen</a> ·
  <a href="#capacidades-analíticas-y-de-la-estación-de-trabajo">Capacidades</a> ·
  <a href="#fronteras-metodológicas-conocidas">Fronteras Metodológicas</a> ·
  <a href="#capa-mcp-local-38-herramientas">Arquitectura y MCP</a> ·
  <a href="#inicio-rápido">Inicio Rápido</a> ·
  <a href="#hitos-arquitectónicos">Hitos</a> ·
  <a href="#referencias-académicas">Referencias</a>
</p>

> **Aviso Regulatorio, Privacidad 100% Local y Frontera Prudencial vs. IFRS 9 PIT.** TreeGov se encuentra en fase de validación técnica de Gestión del Riesgo de Modelos (MRM). **Uso restringido: validación técnica MRM — no certificado para producción bancaria regulada sin validación independiente institucional, aprobación formal e integración en el marco de gobierno de modelos de la entidad.**
>
> - **Privacidad de Datos 100% Local:** TreeGov se desarrolla exclusivamente con conjuntos de datos públicos (German Credit, UCI) y datos sintéticos; jamás se envían datos reales a API de IA externas. En uso final, los conjuntos de datos, entrenamientos y exportaciones permanecen estrictamente en el equipo del analista sin telemetría ni llamadas remotas. Trate los registros `DEBUG`, reportes HTML/Resumen y archivos CSV puntuados con carteras reales (que contienen estimaciones de PD por nodo, conteos por segmento, nombres reales de columnas y rutas de archivo) como material institucional confidencial.
> - **Frontera PD Prudencial vs. PD Contable PIT (IFRS 9):** En modo `BANKING` (por defecto), TreeGov aplica suavizado de Jeffreys y el piso prudencial de PD de **BCBS CRE 32.4** (≥ 0.05% / 5 pbs para exposiciones no soberanas) para ordenamiento IRB y segmentación de riesgo. Esta PD prudencial es **explícitamente distinta de la PD contable Point-in-Time (PIT)** sin piso requerida por **IFRS 9 §5.5 / Apéndice A**. El motor ECL de TreeGov (`PD × LGD × EAD`) es simplificado (un periodo, escenario único) y no certifica cumplimiento contable pleno.

---

## Resumen ejecutivo

TreeGov es una estación de trabajo analítica *open source* de desarrollo **Clean Room** para construir, validar y auditar modelos basados en árboles de decisión en entornos regulados e investigación científica transparente. Cubre el vacío dejado por las estaciones visuales clásicas discontinuadas y resuelve el déficit de gobernanza de las librerías de *scripting* de propósito general (scikit-learn, statsmodels o paquetes de R): a diferencia de las suites corporativas cerradas o los marcos de *machine learning* de caja negra, TreeGov integra la trazabilidad regulatoria (**SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, **EBA/GL/2017/16**, **IFRS 9**) directamente en sus estructuras de datos, rutinas numéricas, interfaz de escritorio PySide6 y adaptador MCP local.

La plataforma implementa cuatro motores de árboles de caja blanca — **CHAID** (clásico y **Exhaustive CHAID**), **C&RT** y **QUEST** — sobre un registro declarativo extensible **`EngineRegistry`** (`backend_v3/engine_registry.py`), donde cada fórmula estadística está escrita explícitamente en Python auditable y trazada a su publicación científica original (`26` referencias académicas y `4` estándares regulatorios). La gobernanza es explícita y nunca silenciosa mediante tres estados definidos (**`BANKING`**, **`RESEARCH`** y **`CUSTOM`**): el modo `BANKING` *(banca regulada)* exige estimación de Jeffreys y pisos prudenciales de PD, el modo `RESEARCH` *(investigación)* genera probabilidades empíricas crudas con terminología neutra para salud, biología, marketing o ciencias sociales, y cualquier desviación paramétrica se clasifica como `CUSTOM` y queda sellada criptográficamente en la huella del modelo. TreeGov integra además crecimiento activo sensible a costes y probabilidades a priori, poda coste-complejidad automatizada `1-SE` y un **Estudio de Cribado Univariado Masivo** autónomo escalable a **1,000+ predictores candidatos** para *credit scoring* e ingeniería de variables en regresión logística.

---

## Filosofía

> *«Python le da el motor. TreeGov le da el motor, el freno, el tablero, el cinturón de seguridad y el registro de mantenimiento. ¿Cuál prefiere para un modelo que va a ser auditado por el regulador?»*

TreeGov parte de una premisa central: la gobernanza de modelos no es una capa de reporte añadida al final, sino un invariante arquitectónico tejido en cada componente. Mientras que las librerías estadísticas y los entornos de *scripting* ofrecen únicamente el motor analítico, TreeGov proporciona además el freno (controles MRM), el tablero (estación de trabajo gráfica), el cinturón de seguridad (auditabilidad matemática) y el registro de mantenimiento (bitácora inmutable). Para un modelo que será examinado por un validador interno o un supervisor bancario, la elección no es meramente técnica — es una decisión de gobernanza.

Más allá de incorporar controles MRM dentro de la herramienta, **el propio software se construye bajo disciplina MRM**: auditorías formales de diseño antes de escribir código, supervisión humana en el circuito, verificación adversarial frente a oráculos matemáticos calculados a mano y trazabilidad inmutable en cada versión. TreeGov es una reimplementación estricta en **Clean Room** derivada exclusivamente de literatura académica arbitrada (Kass, Biggs et al., Breiman et al., Loh & Shih) y de la metodología clásica documentada de estaciones de árboles (circa 2001), garantizando independencia algorítmica y auditabilidad extremo a extremo (`docs/design_decisions.md` §0.5).

*Lea la filosofía completa del proyecto → [docs/philosophy.es.md](docs/philosophy.es.md) · [English](docs/philosophy.md)*

```mermaid
flowchart TB
    TG["<b>🌳 TreeGov</b><br/>Risk Segmentation Workbench<br/><i>por Marco Rengel</i>"]

    TG --> P["<b>🎯 Propósito</b><br/>Segmentación de riesgo y<br/>Cribado Univariado<br/>Gobernanza MRM/IFRS 9"]
    TG --> M["<b>🧮 Motores</b><br/>CHAID · Exhaustive CHAID<br/>C&RT · QUEST<br/>Caja blanca + citas"]
    TG --> G["<b>🔒 Gobernanza</b><br/>SplitConfig frozen<br/>Fingerprint sha256<br/>Audit log"]
    TG --> S["<b>🛠️ Stack</b><br/>Python 3.11+ · PySide6<br/>numpy · pandas · scipy<br/>Apache 2.0"]

    P --> ARQ["<b>🏗️ Arquitectura</b><br/>Sala limpia estricta"]
    M --> ARQ
    G --> ARQ
    S --> ARQ

    ARQ --> BE["<b>backend_v3</b><br/>Capa analítica<br/>cero imports Qt"]
    ARQ --> FE["<b>frontend_v3</b><br/>Capa de presentación<br/>cero imports numpy"]
    ARQ --> MC["<b>mcp_v3</b><br/>Capa MCP<br/>headless, cero imports Qt"]

    BE -.->|Session| FE
    BE -.->|Session| MC

    ARQ --> ST["<b>📊 Estado actual</b><br/>✅ Fases 0 → 9.3 Completadas<br/>📦 v1.0.0rc9 (release candidate)<br/>🧪 823/823 aprobadas · 47 iconos SVG + marca · 38 herramientas MCP · EN=1,328 == ES=1,328<br/>📅 16 dic 2026"]

    style TG fill:#0D47A1,color:#fff,stroke:#002171,stroke-width:2px
    style P fill:#2E7D32,color:#fff
    style M fill:#2E7D32,color:#fff
    style G fill:#2E7D32,color:#fff
    style S fill:#2E7D32,color:#fff
    style ARQ fill:#E65100,color:#fff
    style BE fill:#37474F,color:#fff
    style FE fill:#37474F,color:#fff
    style MC fill:#37474F,color:#fff
    style ST fill:#1565C0,color:#fff
```

---

## ¿Qué es TreeGov?

TreeGov es una estación de trabajo gráfica y programática diseñada para la **auditabilidad radical**. A diferencia de las librerías generales de *machine learning* donde el analista opera dentro de abstracciones opacas, cada etapa del ciclo de vida del modelo en TreeGov genera evidencia determinista y verificable para validadores internos de MRM y supervisores externos:

- **El código:** cada criterio de partición, estimador de varianza, ajuste de p-valor y métrica de calibración está escrito explícitamente en Python con su cita bibliográfica primaria.
- **Las decisiones:** los invariantes arquitectónicos, valores por defecto numéricos y compromisos metodológicos constan en [docs/design_decisions.md](docs/design_decisions.md) (§0–§40, `DEC-01..72`).
- **El modelo:** cada árbol entrenado o intervenido manualmente porta una huella SHA-256 inmutable (`params_fingerprint`, con progresión `-iN` en intervenciones manuales) y un sello inmutable `GovernanceStamp`.
- **La evidencia:** el registro transaccional `DEBUG` documenta cada paso del modelado, respaldado por **`823` pruebas automatizadas de verificación** (`47` suites) ancladas a oráculos matemáticos verificados a mano y `6` conjuntos de datos públicos de UCI.

### ¿Por qué TreeGov?

| Si su equipo necesita... | Utilice... |
|---|---|
| Decenas o cientos de algoritmos de ML exploratorio | scikit-learn |
| Redes neuronales profundas (*deep learning*) | PyTorch o TensorFlow |
| *Gradient boosting* de caja negra | XGBoost o LightGBM |
| **Árboles auditables con gobernanza MRM nativa** | **TreeGov** |

---

## Principios de diseño

1. **Arquitectura Clean Room AST bidireccional:** aislamiento estricto entre las tres capas — `backend_v3/` tiene cero dependencias de Qt/GUI, `frontend_v3/` (Capas L0–L4) tiene cero lógica analítica (`numpy`, `pandas` y `scipy` estrictamente prohibidos) y `mcp_v3/` es totalmente *headless* (cero imports de Qt) — verificado continuamente por guardrails AST bidireccionales (`test_backend_clean_room` y `test_frontend_clean_room`).
2. **Bloqueo en intérprete de caja blanca y estabilidad numérica explícita:** `backend_v3/import_guard.py` instala un bloqueador `sys.meta_path` en todos los paquetes y puntos de entrada (`backend_v3`, `frontend_v3`, `mcp_v3`, `treegov.py`, `treegov_gui.py`, `treegov_mcp.py`, `scripts/validate_uci.py`), rechazando en tiempo de importación las `12` raíces de librerías ML de caja negra. Las rutinas numéricas centrales priorizan estabilidad documentada: estimación de varianza centrada (Chan, Golub & LeVeque 1983), raíces cuadráticas estables de Citardauq para QDA en QUEST (Press et al. 2007), varianza ponderada de confiabilidad invariante a escala (Kish 1965), ajuste Bonferroni en espacio logarítmico libre de desbordamiento, partición estratificada exacta de Hamilton-Hare (`Q_j = N_j * train_frac`) y prueba Hosmer-Lemeshow OOS que preserva empates (*tie-preserving*) e invariante al orden de filas (`df = G_eff`, `_HL_EPS = 1e-6`).
3. **Gobernanza MRM nativa y disciplina anti-fugas:** `SplitConfig` es un contrato inmutable `@dataclass(frozen=True)`; `params_fingerprint` SHA-256 sella configuración, filtros poblacionales, modo de gobernanza y estado de intervenciones manuales; `TrainOnlyImputer` ajusta estadísticos únicamente sobre Training con rechazo *fail-fast* de `±inf`; `classify_governance_mode` impone separación tri-estado explícita `BANKING` / `RESEARCH` / `CUSTOM`; el esquema exploratorio completo `scheme="none"` emite alertas obligatorias no descartables `UNVALIDATED — 100% Training`; y las podas manuales quedan registradas en una bitácora inmutable `Manual Override Audit Trail` (`manual_overrides` con sellos temporales ISO-8601 UTC, categoría/justificación obligatoria, `strict_audit` y `revert_override`).

---

## Capacidades analíticas y de la estación de trabajo

| Capacidad | Referencia | Anclaje regulatorio | Características clave |
|---|---|---|---|
| **`EngineRegistry` extensible** | — | SR 11-7 | Contrato declarativo de descriptores y extensiones de motores de caja blanca (`backend_v3/engine_registry.py`) con capacidades y parámetros tipados para `CHAID`, `Exhaustive CHAID`, `C&RT`, `QUEST` y futuros motores propios con descubrimiento automático en `Session`, `mcp_v3` (`list_engines`) y `AdvancedOptionsDialog` (`GenericEngineTab`) |
| **CHAID (Clásico y Exhaustive)** | Kass (1980 §3.4); Biggs, de Ville & Suen (1991); Cochran (1954); Agresti (2013); Chan, Golub & LeVeque (1983) | — | Prueba $\chi^2$ de Pearson frente a razón de verosimilitud $G^2$, fusión iterativa con re-partición opcional de categorías fusionadas (`allow_split_merged`), ajuste Bonferroni configurable en espacio logarítmico (con advertencia MRM al desactivarlo), fusión exhaustiva elegible por Cochran, `min_parent_size`, multiclase (`K ≥ 2`), discretización continua por 10 cuantiles (`(a, b]`) e intervalos personalizados (`MAX_INTERVALS=100`) |
| **C&RT** | Breiman et al. (1984 §4.3.2–§4.3.3, §4.4, §5.3); Chan, Golub & LeVeque (1983) | — | Criterios **Gini**, **Twoing** y **Ordered Twoing** (respetando el orden natural ascendente de dominio) a prueba de desbordamiento/cancelación, crecimiento con Gini generalizado o probabilidades a priori, *surrogate splits* persistentes con **concordancia ponderada invariante a escala $\lambda_w$**, `min_parent_size` y multiclase (`K ≥ 2`) |
| **QUEST** | Loh & Shih (1997); Breiman et al. (1984 §4.4); Kish (1965); Press et al. (2007) | — | Selección insesgada de predictores en Etapa 1 (ANOVA, Brown-Forsythe, Levene, Chi-cuadrado), varianza ponderada de confiabilidad de Kish invariante a escala, raíces cuadráticas estables de Citardauq con desplazamiento log-odds QDA sensible a costes/priors (`K = 2`) y barrido híbrido de Gini consciente de costes/priors para multiclase `K > 2` |
| **Costes Activos, Probabilidades a Priori y Priors Alterados** | Breiman et al. (1984 §4.4) | SR 11-7 | Matriz `cost_matrix` $K \times K$ activa, probabilidades a priori (`"training"` / `"equal"` / vector personalizado) y priors alterados (`adjust_priors_by_costs`) en crecimiento, poda y asignación terminal de mínimo coste esperado, **preservando estrictamente `pd_final` calibrada** y el piso de Basilea; inclusión obligatoria en `params_fingerprint` SHA-256 (paridad bit a bit por defecto) |
| **Soporte Multiclase (`K ≥ 2`)** | Hand & Till (2001) | — | Soporte extremo a extremo `K ≥ 2` (incluidos objetivos de texto/no enteros), tabla de ganancias traducida canónicamente, Gini multiclase y KS por pares, matriz de clasificación dinámica `K × K` en GUI y HTML |
| **Ponderación Muestral y Estratificación Ponderada** | Heeringa et al. (2010); Graham (1969) | SR 11-7 | Ajuste de sesgo muestral en motores, construcción del árbol, **concordancia ponderada de subrogados $\lambda_w$ invariante a escala**, **partición estratificada por masa ponderada (`stratify_by="weight"`, LPT)** opcional en Holdout y K-Fold CV con diagnóstico de deriva `weight_balance`, métricas OOS/OOT, tabla de ganancias binaria ponderada (`§13.7`) y monitoreo de estabilidad |
| **Categorías de Población** | — | SR 11-7 | Filtro *opt-in* para excluir observaciones `Indet`, `Insufficient` o `No Perf` antes del entrenamiento, trazado criptográficamente en `params_fingerprint` |
| **Estimador de Jeffreys + PD Floor (Gobernanza Tri-Estado)** | Jeffreys (1946) | BCBS CRE 32.4 | Mitigación de probabilidades nulas en carteras de bajo impago; el modo estricto `BANKING` exige `apply_jeffreys=True` y `pd_floor >= 0.0005` (no soberano); `RESEARCH` entrega empírico puro `k/n` con terminología neutra (`tr_term`); desviaciones (`0.0` o `0.0003` heredado) se clasifican explícitamente como `CUSTOM` |
| **Partición Hamilton-Hare, K-Fold CV y `scheme="none"`** | Kohavi (1995); Graham (1969) | SR 11-7 | Holdout estratificado exacto (`stratify_by="count"` Hamilton-Hare o `"weight"` LPT, rechazo *fail-fast* de `NaN`), Validación Cruzada K-Fold estratificada y esquema exploratorio completo `scheme="none"` (`100%` Training, `evaluate_oos()` *fail-fast*, `Load OOT` externo activo, alertas obligatorias no descartables `UNVALIDATED — 100% Training`) |
| **Imputación Anti-Fugas (`TrainOnlyImputer`)** | — | SR 11-7 / OCC 2011-12 | Estadísticos de mediana/moda ajustados estrictamente en Training con rechazo *fail-fast* de `±inf`, propagados automáticamente como valores por defecto `COALESCE` a los exportadores productivos |
| **Poda Automatizada `1-SE`, CCP Interactiva e Intervenciones Manuales** | Breiman et al. (1984 §3.4.3, §11.5) | SR 11-7 / EBA | **Poda coste-complejidad automatizada `1-SE` (`m-SE`)** (`auto_prune`, `grow_and_prune`, Holdout/K-Fold CV libre de fugas, bloqueada en `scheme="none"`), secuencia `α` ponderada por costes/priors con recorte de `-0.0`, reindexado BFS determinista, reversión explícita **`unprune()`** (fila base $T_0$ + `QUndoStack` en `PruneDialog`), más intervenciones manuales auditadas (`intervene_node`, progresión `-iN` en huella, bitácora ISO-8601 UTC `manual_overrides`) |
| **Validación OOS / OOT** | Hanley & McNeil (1982); Hosmer & Lemeshow (1980); Hosmer, Lemeshow & Sturdivant (2013); Brier (1950); Massey (1951); Davis & Goadrich (2006) | Basilea; SR 11-7 | Gini, KS, Hosmer-Lemeshow que preserva empates (*tie-preserving*) e invariante al orden de filas con grados de libertad externos `df = G_eff` (§5.2.2) y `_HL_EPS = 1e-6`, Brier, ROC/AUC, PR-AUC, `w_accuracy` en binario y `evaluate_oot` compatible con CV |
| **Monitoreo de Estabilidad (PSI / CSI / Gini Drop)** | Siddiqi (2006) | Basilea / EBA | `PSI` a nivel de hojas y `CSI` a nivel de covariables con `eps` validado, intervalos `(a, b]` (`right=True`), bin explícito `<MISSING>` para `NaN`, detección de deriva en continuas constantes y guarda `UNDETERMINED` para `Gini Drop` cuando `Gini_train <= 0` |
| **Validación con Conjuntos de Datos UCI** | UCI ML Repository | SR 11-7 | Suite reproducible anclada a `6` conjuntos de datos públicos UCI (`German Credit`, `Car Evaluation`, `Balance Scale`, `Breast Cancer WDBC`, `Iris`, `Blood Transfusion`) y oráculos estadísticos verificados a mano |
| **Estudio de Cribado Univariado Masivo** | — | SR 11-7 | Ventana `QMainWindow` no modal Maestro-Detalle escalable a **1,000+ predictores candidatos** (`Holdout`, `K-Fold CV` libre de fugas con imputación por pliegue, `In-Sample` advertido), guardas MRM binarias/multiclase OvR, ejecución asíncrona `QThread` con cancelación, promoción en un clic a pestañas de la estación de trabajo (procedencia `UNIVARIATE`) y exportaciones ajustadas en Training para regresión logística (`pd_<var>`, `node_<var>`, `bin_<var>`, `logit_pd_<var>`, cero `WOE`/`IV`) a CSV anti-fórmulas, Parquet, CSV consolidado de Bins, Reglas masivas y ANSI SQL unificado |
| **Exportaciones Productivas Gobernadas** | — | SR 11-7 / EBA | **6 formatos de reglas** (`SQL CASE WHEN`, `SQL Selecting Cases`, `SQL Assigning Values`, `Python`, `Decision IF...THEN`, `Markdown`) con cascadas opcionales de subrogados persistentes (`include_surrogates`), etiquetas legibles (`use_labels`), `COALESCE` de Training, `unseen_policy` (`"exclude"`, `"majority"`, `"error"`), paridad exacta `SQL (SQLite) == Python == predict_pd`, exportación JSON/XML con `governance_context` y reportes HTML5 sin `<script>` |
| **Estación de trabajo de escritorio (PySide6)** | — | SR 11-7 | `46` módulos vivos en Capas L0–L4: persistencia multi-árbol `.tgproj`, asistente `ModelWizard` de 5 pasos, `AdvancedOptionsDialog` dinámico por descriptores (`GenericEngineTab`, editores de un clic para Costes/Priors), lienzo interactivo `TD`/`LR`/`RL` con sombreado de clase predicha e identidad algorítmica sincronizada, hidratación viva de validación en Resumen, selector global persistente de muestra, gráficos sincronizados de Ganancias / Tasa de Respuesta / Lift, `DefineVariableDialog` multi-variable, `Hold training order`, temas Claro/Oscuro y paridad bilingüe exacta EN/ES (`1,328 == 1,328`) |
| **Batch Scoring, Champion-Challenger y ECL IFRS 9 Simplificado** | — | SR 11-7; IFRS 9 §5.5 | `score_batch` atómico por bloques (protección anti-sobrescritura y bloqueo `output_path == csv_path`); comparación aislada Champion-Challenger sobre población común enrutada con alerta `mixed_governance_warning`; motor ECL exclusivo de `BANKING` de un periodo (`PD × LGD × EAD`, Staging determinista 1/2/3, `% -> decimal` `eir >= 0`, `PD = 1.0` obligatorio en Etapa 3, provisión combinada por etapa) |

---

## Fronteras metodológicas conocidas

En cumplimiento de la solidez conceptual exigida por SR 11-7 y la transparencia de auditoría MRM, TreeGov documenta explícitamente cuatro fronteras metodológicas vigentes posteriores a v1.0 (la activación de `cost_matrix`/`priors` en crecimiento y huella SHA-256, la concordancia ponderada de subrogados $\lambda_w$ y la estratificación por masa ponderada quedaron cerradas y verificadas en la Fase 9.3):

1. **Separación PD Prudencial vs. PD Contable PIT (IFRS 9) y Alcance ECL a Un Periodo:** El modo `BANKING` produce estimaciones de PD prudenciales con suavizado de Jeffreys y piso **BCBS CRE 32.4** (≥ 0.05% no soberano) destinadas al ordenamiento IRB y segmentación, estrictamente separadas de las estimaciones de PD contables Point-in-Time (PIT) sin piso requeridas por **IFRS 9 §5.5 / Apéndice A**. Asimismo, el módulo `backend_v3/ecl.py` (`PD × LGD × EAD`, Staging 1/2/3, descuento opcional `1 / (1 + EIR)`) está deliberadamente acotado a un periodo y un escenario único; las curvas de PD multi-periodo a vida entera y la ponderación de escenarios macroeconómicos quedan fuera de alcance (`docs/7.0_design_ifrs9.md` §5–§6; `docs/design_decisions.md` §29).
2. **Variables Objetivo de Regresión Continua (`TargetType.CONTINUOUS`):** Si bien los núcleos `ChaidEngine` (ANOVA $F$) y `CrtEngine` (varianza centrada) admiten objetivos continuos, el flujo integral de `Session`, la estación de trabajo gráfica y el módulo de validación MRM están actualmente acotados a objetivos de clasificación (`BINARY` y multiclase `CATEGORICAL`, $K \ge 2$).
3. **Escalamiento Directo por Masa de Pesos (Sin Correcciones de Encuesta Compleja Rao-Scott/DEFF):** La ponderación muestral aplica momentos directos por masa de pesos sin correcciones de efecto de diseño (Rao-Scott / DEFF, Heeringa et al. 2010 §5.3). En consecuencia, $\chi^2$ de Pearson, razón de verosimilitud $G^2$ y Hosmer-Lemeshow ponderado $\chi^2_{\text{HL}}$ escalan linealmente con el peso medio $\bar{w}$: cuando se suministran pesos monetarios crudos con media grande ($\bar{w} \gg 1$, por ejemplo EAD), el analista debe interpretar $p_{\text{HL}}$ en consonancia o proporcionar pesos normalizados a media unitaria ($\sum w_i = n$) si desea inferencia de calibración por peso de caso (`docs/methodology.md` §1.9bis, §8.9bis).
4. **Exclusión Deliberada de `WOE` e `IV`:** TreeGov omite deliberadamente *Weight of Evidence* (`WOE`) e *Information Value* (`IV`) en favor de la discretización calibrada `pd_<var>` y `logit_pd_<var>` con acotación segura (`logit(p)` es matemáticamente equivalente a `WOE` salvo el desplazamiento constante de la cartera), evitando fugas de tasa objetivo y preservando la calibración probabilística (`docs/design_decisions.md` §39, `DEC-58`).

---

## Capa MCP local (38 herramientas)

TreeGov expone su backend analítico a agentes LLM mediante el estándar **Model Context Protocol (MCP)** sobre transporte local `stdio` — completamente *headless* (cero imports de Qt/GUI), sin telemetría y sin transmisión externa de datos.

- **Contrato Sincronizado de Herramientas (`38 == 38`):** Las **`38` herramientas** (verificadas continuamente mediante `validate_registry_sync`) operan sobre el mismo contrato `Session` utilizado por la estación de trabajo de escritorio, cubriendo descubrimiento del registro de motores (**`list_engines`**), perfilado de variables (`describe_all_variables`), particionado (`holdout`/`cv`/`none` y `stratify_by="weight"`), los 4 motores de árboles (`min_parent_size`, `engine_params`, `cost_matrix`/`priors`/`adjust_priors_by_costs` activos), flujo atómico **`grow_and_prune`** (poda `1-SE`) y poda coste-complejidad interactiva, validación OOS/OOT y estabilidad PSI/CSI, los 6 formatos gobernados de reglas (`include_surrogates`, `use_labels`), orden de ganancias bloqueado a Training (`hold_training_order`), Cribado Univariado Masivo (`run_univariate_study`, `export_univariate_features`, `get_univariate_bins_table`, `get_univariate_rules_bundle`), Batch Scoring, Champion-Challenger y ECL IFRS 9 exclusivo de `BANKING`.
- **Seguridad y Endurecimiento en Tiempo de Ejecución:** Confinamiento estricto de rutas bajo `TREEGOV_MCP_ROOT` (por defecto `CWD`) para artefactos `.csv`, `.parquet`, `.sql`, `.json` y `.xml`; bloqueo anti-sobrescritura y de `output_path == csv_path` en `score_batch`; serialización `threading.RLock` en las `38` herramientas; serialización JSON estricta (`allow_nan=False`); validación *fail-fast* de parámetros y gobernanza; y activación de `import_guard` a nivel de intérprete en `treegov_mcp.py`.
- **Instalación e Invocación:** `pip install ".[mcp]"` y ejecución mediante `treegov-mcp`.

### Stack tecnológico

| Capa | Dependencias | Propósito |
|---|---|---|
| **Entorno de ejecución** | Python `>= 3.11` (verificado en 3.11 / 3.12) | Intérprete principal del lenguaje |
| **Núcleo analítico** | `numpy >= 1.24`, `pandas >= 2.0`, `scipy >= 1.10` (`scipy.stats`) | Cálculo numérico y estadístico explícito de caja blanca |
| **Ingesta y exportación** | `pyarrow >= 12.0`, `openpyxl >= 3.1` | Soporte Parquet (con metadatos de gobernanza) y Excel (`.xlsx`) |
| **Interfaz de escritorio** | `PySide6 >= 6.5` | Estación de trabajo de escritorio multiplataforma (`frontend_v3/`) |
| **Integraciones opcionales** | `mcp >= 1.0.0, < 2.0.0`, `pytest >= 7.0` | Servidor MCP local `stdio` y ejecutor de pruebas |

**Librerías ML de caja negra bloqueadas (`12` raíces vetadas a nivel de intérprete por `backend_v3/import_guard.py`):**
`sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`.

### Estructura del repositorio

```text
TreeGov/
├── backend_v3/                  # Capa analítica white-box pura (29 módulos, 0 Qt, 0 ML caja negra)
│   ├── import_guard.py          # Bloqueador en intérprete de 12 raíces ML de caja negra
│   ├── log_config.py            # Logger transaccional DEBUG de auditoría
│   ├── types.py                 # SplitConfig inmutable (frozen) + enums GovernanceMode
│   ├── engine_registry.py       # Registro declarativo extensible EngineDescriptor y plugins
│   ├── statistics.py            # chi2, G², F, Brown-Forsythe, Stirling, Bonferroni-log, Kish
│   ├── imputation.py            # TrainOnlyImputer (anti-fugas, rechazo fail-fast ±inf)
│   ├── chaid_engine.py          # CHAID clásico (G², Kass resplit, Bonferroni) + Exhaustive CHAID
│   ├── crt_engine.py            # C&RT (Gini/Twoing/Ordered Twoing, costes/priors, subrogados ponderados)
│   ├── quest_engine.py          # QUEST multiclase + QDA Citardauq sensible a costes/priors / barrido Gini
│   ├── splitting.py             # Holdout y K-Fold CV estratificados (Hamilton-Hare conteo + LPT peso)
│   ├── profiling.py             # Perfilado de predictores y diagnóstico de cardinalidad
│   ├── tree_builder.py          # Constructor BFS, min_parent_size, TreeModel, params_fingerprint SHA-256
│   ├── session_state.py         # Fachada Session retrocompatible + 7 delegados _session_*.py
│   ├── _session_univariate.py   # Backend de Cribado Univariado Masivo y exportaciones logísticas
│   ├── project_io.py            # Persistencia atómica de proyectos multi-árbol .tgproj
│   ├── validation.py            # Métricas OOS/OOT (Gini, KS, HL que preserva empates, Brier, ROC/PR)
│   ├── pruning.py               # Poda CCP ponderada por costes/priors y poda automatizada 1-SE
│   ├── reporting.py             # Tabla de ganancias, orden bloqueado a Training y DTO de matriz
│   ├── stability.py             # Monitoreo de deriva PSI / CSI / Gini Drop
│   ├── exporters.py             # 6 formatos gobernados de reglas + exportadores JSON/XML
│   ├── scoring.py               # Batch Scoring atómico por bloques y Champion-Challenger
│   └── ecl.py                   # ECL IFRS 9 simplificado de un periodo (solo BANKING)
├── frontend_v3/                 # GUI PySide6 en Capas L0–L4 (46 módulos vivos, 0 numpy/pandas/scipy)
│   └── resources/
│       ├── icons/               # 47 iconos SVG duotono semánticos tokenizados
│       └── brand/               # Isotipo vectorial y logotipo horizontal oficiales de TreeGov
├── mcp_v3/                      # Adaptador MCP local stdio headless (38 herramientas sincronizadas, allow_nan=False, RLock)
├── docs/                        # Documentación técnica y activos de marca (véase Mapa de documentación)
├── tests/                       # 47 suites de pruebas (823/823 aprobadas, oráculos verificados a mano, benchmark_1m.py)
├── scripts/                     # Utilidades de descarga UCI y validación reproducible
├── CHANGELOG.md                 # Historial cronológico completo de releases y fases (Fases 0–9.3)
├── treegov.py                   # Punto de entrada CLI headless
├── treegov_gui.py               # Punto de entrada gráfico WorkbenchShell
├── treegov_mcp.py               # Punto de entrada servidor MCP stdio (comando: treegov-mcp)
├── pyproject.toml               # Metadatos de empaquetado y dependencias opcionales [mcp]/[dev]
├── requirements.txt             # Versiones mínimas de trabajo (pyproject.toml es la fuente oficial)
├── LICENSE                      # Apache License 2.0
└── NOTICE.md                    # Aviso legal y atribución
```

---

## Inicio rápido

### 1. Instalación

```bash
pip install -r requirements.txt
# Adaptador MCP local opcional para clientes LLM:
pip install ".[mcp]"
```

### 2. Estación de trabajo de escritorio (PySide6)

```bash
python treegov_gui.py
```

### 3. Demo CLI *headless*

```bash
python treegov.py
```

### 4. API Python *headless*

```python
from backend_v3.session_state import Session

s = Session()
s.load_dataset("data/credit_risk_dataset.csv")
s.fix_spec(target="default", target_class=1, class_labels={1: "Default", 0: "No Default"})
s.partition(train_frac=0.7, seed=42, scheme="holdout")
s.train("CRT", max_depth=4, min_child_size=50, pd_floor=0.0005, apply_jeffreys=True)
s.evaluate_oos()

print(s.active_tree.params_fingerprint)
print(s.get_rules(format="sql", unseen_policy="majority", include_surrogates=True))
```

### 5. Servidor MCP Local (`stdio`, 38 Herramientas)

```bash
# Linux / macOS:
export TREEGOV_MCP_ROOT="/ruta/al/espacio_de_trabajo"
treegov-mcp
```

```powershell
# Windows PowerShell:
$env:TREEGOV_MCP_ROOT = "<RUTA_DE_TRABAJO>"
treegov-mcp
```

### 6. Benchmark de Rendimiento a Gran Escala (`N = 1,000,000`)

```bash
python tests/benchmark_1m.py --n 1000000 --seed 42
```

### 7. Suite de Verificación

```bash
python -m pytest tests -q
# Resultado esperado: 823 passed, 0 failed
```

---

## Hitos arquitectónicos

| Hito | Alcance | Estado |
|---|---|---|
| **Motores Core y Matemática de Caja Blanca** | CHAID (clásico y Exhaustive), C&RT, QUEST, estadística explícita, `TrainOnlyImputer`, `SplitConfig` inmutable, `import_guard`, multiclase (`K ≥ 2`), ponderación muestral, filtros poblacionales, validación UCI, alineación BCBS CRE 32.4 | Completado |
| **Validación, Poda y Estabilidad** | Holdout Hamilton-Hare, K-Fold CV estratificado, métricas OOS/OOT (Hosmer-Lemeshow que preserva empates (*tie-preserving*), Gini, KS, Brier, ROC/PR), poda coste-complejidad ponderada (`active_tree`), monitoreo PSI/CSI/Gini Drop, inspección de Ganancias/Resumen/Reglas | Completado |
| **Exportadores Productivos y Batch Scoring** | Exportadores gobernados SQL/Python/Markdown (`COALESCE`, `unseen_policy`, paridad SQLite), exportación JSON/XML, `score_batch` atómico por bloques y comparación aislada Champion-Challenger | Completado |
| **IFRS 9 / ECL y Remediación Auditoría MRM** | ECL IFRS 9 simplificado de un periodo exclusivo `BANKING` (`PD × LGD × EAD`, Staging 1/2/3, EIR), higiene de repositorio, cierre de `16/16` hallazgos críticos MRM (`CRIT-01..16`) + paridad bibliográfica `MEN-05` (`24` académicas + `4` regulatorias) | Completado |
| **Servidor MCP Local (`mcp_v3`)** | Adaptador local `stdio` *headless* ampliado desde su versión inicial hasta **`38/38` herramientas sincronizadas**, confinamiento `TREEGOV_MCP_ROOT`, `allow_nan=False`, guardas anti-sobrescritura y `threading.RLock` | Completado |
| **Estación de trabajo de escritorio v2 (Fase 8.0)** | Fachada retrocompatible `Session`, persistencia multi-árbol `.tgproj`, Sistema Visual v2 (`35` tokens WCAG 2.1 AA, `47` iconos SVG duotono), `ModelWizard` de 5 pasos, lienzo interactivo `TD`/`LR`/`RL`, 7 diálogos MRM en Capa L2 y retiro de v1 | Completado |
| **Fase 9.1 — Diálogos UX, Reglas Extendidas y Surrogates** | `DefineVariableDialog` multi-variable (`DEC-52`), `SurrogateRule` persistente + `6` formatos gobernados de reglas (`DEC-53`), orden de ganancias bloqueado a Training (`DEC-54`), esquema exploratorio `scheme="none"` con alertas MRM obligatorias (`DEC-55`) | Completado |
| **Fase 9.2 — Estudio de Cribado Univariado Masivo e Identidad de Marca** | Estudio autónomo Maestro-Detalle para 1,000+ predictores, K-Fold CV libre de fugas por pliegue (`MAY-02`), exportaciones logísticas (CSV/Parquet/ANSI SQL, cero `WOE`/`IV`), jerarquía tonal UI, paridad `RESEARCH`, identidad oficial de marca (`DEC-56..65`) | Completado |
| **Fase 9.3 — Registro Extensible de Motores, Completitud Algorítmica y Endurecimiento MRM** | `EngineRegistry` declarativo, CHAID $G^2$/re-partición Kass/Bonferroni, C&RT Twoing/Ordered Twoing, `min_parent_size`, `cost_matrix`/`priors`/priors alterados activos en huella SHA-256, poda automatizada `1-SE` + `unprune()`, subrogados ponderados $\lambda_w$ y `stratify_by="weight"` LPT, `AdvancedOptionsDialog` dinámico, `38` herramientas MCP, hidratación viva en Resumen y pulido ejecutivo (`DEC-66..72`), **`823/823` aprobadas** | Completado |
| **Fase 9.4 — Crecimiento Interactivo y Edición por Nodo** | Crecimiento interactivo por nodo, eliminación de ramas, reordenamiento de nodos hermanos, sustitución de predictor/subrogado y `Define Split` con bitácora obligatoria `Manual Override Audit Trail` (`DEC-31`) — último hito previo a `v1.0.0` estable | Planificado |

Para el historial cronológico completo por fases, olas y versiones, consulte [CHANGELOG.md](CHANGELOG.md). Para el plan activo y la deuda técnica diferida, consulte [docs/roadmap.md](docs/roadmap.md).

---

## Referencias académicas

- Agresti, A. (2013). *Categorical Data Analysis* (3rd ed.), §3.2.1. Wiley.
- Biggs, D., de Ville, B. & Suen, E. (1991). *A Method of Choosing Multiway Partitions for Classification and Decision Trees*. Journal of Applied Statistics 18(1), 49–62.
- Breiman, L., Friedman, J.H., Olshen, R.A. & Stone, C.J. (1984). *Classification and Regression Trees*. Wadsworth.
- Brier, G.W. (1950). *Verification of forecasts expressed in terms of probability*. Monthly Weather Review 78(1), 1–3.
- Brown, M.B. & Forsythe, A.B. (1974). *Robust Tests for the Equality of Variances*. Journal of the American Statistical Association 69(346), 364–367.
- Chan, T.F., Golub, G.H. & LeVeque, R.J. (1983). *Algorithms for Computing the Sample Variance: Analysis and Recommendations*. The American Statistician 37(3), 242–247.
- Cochran, W.G. (1954). *Some Methods for Strengthening the Common Chi-2 Tests*. Biometrics 10(4), 417–451.
- Davis, J. & Goadrich, M. (2006). *The relationship between Precision-Recall and ROC curves*. Proceedings of the 23rd International Conference on Machine Learning (ICML), 233–240.
- Fagerland, M.W., Hosmer, D.W. & Bofin, A.M. (2012). *Multinomial goodness-of-fit tests for logistic regression models*. Statistics in Medicine 31(30), 4238–4253.
- Fisher, R.A. (1925). *Statistical Methods for Research Workers*. Oliver & Boyd, Edinburgh.
- Graham, R.L. (1969). *Bounds on Multiprocessing Timing Anomalies*. SIAM Journal on Applied Mathematics 17(2), 416–429.
- Hand, D.J. & Till, R.J. (2001). *A simple generalisation of the area under the ROC curve for multiple class classification problems*. Machine Learning 45(2), 171–186.
- Hanley, J.A. & McNeil, B.J. (1982). *The meaning and use of the area under a receiver operating characteristic (ROC) curve*. Radiology 143(1), 29–36.
- Heeringa, S.G., West, B.T. & Berglund, P.A. (2010). *Applied Survey Data Analysis*. Chapman & Hall/CRC.
- Hosmer, D.W. & Lemeshow, S. (1980). *A goodness-of-fit test for the multiple logistic regression model*. Communications in Statistics A10, 1043–1069.
- Hosmer, D.W., Lemeshow, S. & Sturdivant, R.X. (2013). *Applied Logistic Regression* (3rd ed.). Wiley.
- Jeffreys, H. (1946). *An invariant form for the prior probability in estimation problems*. Proceedings of the Royal Society of London A 186(1007), 453–461.
- Kass, G.V. (1980). *An Exploratory Technique for Investigating Large Quantities of Categorical Data*. Applied Statistics 29(2), 119–127.
- Kish, L. (1965). *Survey Sampling*. Wiley.
- Kohavi, R. (1995). *A study of cross-validation and bootstrap for accuracy estimation and model selection*. Proceedings of the 14th International Joint Conference on Artificial Intelligence (IJCAI), 1137–1143.
- Levene, H. (1960). *Robust tests for equality of variances*. In *Contributions to Probability and Statistics*, Stanford University Press, 278–292.
- Loh, W.-Y. & Shih, Y.-S. (1997). *Split Selection Methods for Classification Trees*. Statistica Sinica 7(4), 815–840.
- Massey, F.J. (1951). *The Kolmogorov-Smirnov Test for Goodness of Fit*. Journal of the American Statistical Association 46(253), 68–78.
- Pearson, K. (1900). *On the criterion that a given system of deviations from the probable in the case of a correlated system of variables is such that it can be reasonably supposed to have arisen from random sampling*. Philosophical Magazine Ser. 5, 50(302), 157–175.
- Press, W.H., Teukolsky, S.A., Vetterling, W.T. & Flannery, B.P. (2007). *Numerical Recipes: The Art of Scientific Computing* (3rd ed.), §5.6. Cambridge University Press.
- Siddiqi, N. (2006). *Credit Risk Scorecards: Developing and Implementing Intelligent Credit Scoring*. Wiley.

---

## Referencias regulatorias

- **SR 11-7 / OCC 2011-12:** Guía supervisora sobre Gestión del Riesgo de Modelos (solidez conceptual, análisis de resultados, monitoreo continuo y documentación inmutable de gobernanza).
- **Basilea (BCBS CRE 32.4):** Pisos prudenciales IRB de PD (0.05% / 5 pbs para exposiciones corporativas, bancarias y minoristas; la excepción soberana de 0.03% o exención debe especificarse explícitamente y se clasifica como `CUSTOM`).
- **EBA/GL/2017/16:** Directrices sobre especificación, estimación y validación de parámetros PD/LGD y tratamiento de exposiciones en incumplimiento bajo enfoque IRB.
- **IFRS 9 §5.5 / Apéndice A:** TreeGov implementa un motor ECL simplificado de un periodo y escenario único (`PD × LGD × EAD`) con Staging determinista 1/2/3, conversión UI `% -> decimal` de EIR, `eir >= 0`, `PD = 1.0` obligatorio en Etapa 3 (*default* / deterioro crediticio) y provisión combinada por etapa (`total_ecl_staged` / `ecl_applicable`) en backend, GUI y MCP (`docs/7.0_design_ifrs9.md` §5–§6; `docs/design_decisions.md` §29). Las estimaciones de PD prudenciales de `BANKING` (Jeffreys + piso BCBS) se mantienen explícitamente separadas de las estimaciones de PD contables PIT sin piso; las curvas multi-periodo, los escenarios macroeconómicos y la optimización asimétrica de umbrales quedan fuera de alcance.

---

## Mapa de documentación

| Documento | Descripción |
|---|---|
| [CHANGELOG.md](CHANGELOG.md) | Historial cronológico completo por fases y releases (Fases 0 a 9.3, en inglés) |
| [docs/philosophy.es.md](docs/philosophy.es.md) · [English](docs/philosophy.md) | Principios de gobernanza nativa, diseño bimodal, privacidad y disciplina MRM |
| [docs/methodology.md](docs/methodology.md) | Fórmulas estadísticas explícitas de caja blanca y bibliografía completa (`26` + `4`) |
| [docs/api.md](docs/api.md) | API pública estable 1.x, `EngineRegistry`, Fachada `Session`, `mcp_v3` (`38` herramientas) y capas `frontend_v3` |
| [docs/design_decisions.md](docs/design_decisions.md) | Registro de decisiones arquitectónicas y numéricas (§0–§40, `DEC-01..72`) |
| [docs/roadmap.md](docs/roadmap.md) | Hoja de ruta activa (Fase 9.4), deuda técnica diferida y backlog post-v1.0 |
| [docs/security_audit.md](docs/security_audit.md) | Modelo de amenazas, política de datos sensibles y controles MCP/exportación |
| [docs/estado_proyecto.md](docs/estado_proyecto.md) | Dossier ejecutivo del proyecto e inventario auditado de pruebas |

---

## Licencia y Contacto

Licenciado bajo **Apache License 2.0** — ver [LICENSE](LICENSE) y [NOTICE.md](NOTICE.md).

**Autor:** Marco Rengel — marcrengel@gmail.com — [github.com/Marco-Rengel](https://github.com/Marco-Rengel)
