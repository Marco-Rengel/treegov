<p align="center"><img src="docs/assets/treegov_logo.png" alt="TreeGov — Risk Segmentation Workbench" width="460"></p>

<p align="center">
  <strong>v1.0.0rc9</strong> ·
  <a href="LICENSE">Apache 2.0</a> ·
  <strong>778/778 tests passing</strong> ·
  <strong>36 herramientas MCP</strong> ·
  Python 3.11+ · PySide6<br/>
  <a href="README.md">English</a> · <strong>Español</strong>
</p>

> **Aviso Regulatorio y Frontera Metodológica.** TreeGov se encuentra en fase de validación técnica de Gestión del Riesgo de Modelos (MRM). **Uso restringido: validación técnica MRM — no certificado para producción bancaria regulada sin validación independiente institucional, aprobación formal e integración en el marco de gobierno de modelos de la entidad.**
>
> - **Alcance de Datos 100% Local:** TreeGov se desarrolla exclusivamente con conjuntos de datos públicos (German Credit, UCI) y sintéticos; jamás se envían datos reales a APIs de IA de terceros. En uso final, todos los datasets, entrenamientos y exportaciones permanecen estrictamente en el equipo del analista sin telemetría ni llamadas remotas. Trate los logs `DEBUG`, reportes HTML/Resumen y CSVs calificados con carteras reales como material confidencial.
> - **Frontera PD Prudencial vs. PD PIT (IFRS 9):** En modo `BANKING`, TreeGov aplica suavizado de Jeffreys y el piso prudencial de PD de **BCBS CRE 32.4** (≥ 0.05% exposiciones no soberanas) para ordenamiento y segmentación IRB. Esta PD prudencial es **explícitamente distinta de la PD contable Point-in-Time (PIT)** sin piso requerida por **IFRS 9 §5.5 / Apéndice A**. El motor ECL de TreeGov (`PD × LGD × EAD`) es simplificado (un periodo, escenario único) y no certifica cumplimiento contable pleno.

---

## Resumen ejecutivo

TreeGov es una estación de trabajo analítica *open source* de desarrollo **Clean Room** para construir, validar y auditar modelos basados en árboles de decisión en entornos de riesgo regulados e investigación científica transparente. Cubre el vacío dejado por las estaciones visuales clásicas discontinuadas y resuelve el déficit de gobernanza de las librerías de *scripting* de propósito general: a diferencia de las suites corporativas cerradas o los marcos de *machine learning* de caja negra, TreeGov integra la trazabilidad regulatoria (SR 11-7 / OCC 2011-12, BCBS CRE 32.4, EBA/GL/2017/16, IFRS 9) directamente en sus estructuras de datos, rutinas numéricas, interfaz de escritorio y adaptador MCP local.

La plataforma implementa cuatro motores de árboles de caja blanca — **CHAID** (clásico y **Exhaustive CHAID**), **C&RT** y **QUEST** — donde cada fórmula estadística está escrita explícitamente en Python auditable y trazada a su publicación científica original (`24` referencias académicas + `4` marcos regulatorios). La gobernanza es explícita y nunca silenciosa mediante tres estados (`BANKING`, `RESEARCH` y `CUSTOM`): el modo bancario aplica estimación de Jeffreys y pisos prudenciales de PD, el modo investigación genera probabilidades empíricas crudas con terminología neutra para salud, biología o ciencias sociales, y cualquier desviación paramétrica queda sellada criptográficamente en la huella del modelo.

---

## Filosofía

> *«Python le da el motor. TreeGov le da el motor, el freno, el tablero, el cinturón de seguridad y el registro de mantenimiento. ¿Cuál prefiere para un modelo que va a ser auditado por el regulador?»*

En TreeGov, la gobernanza de modelos no es una capa de reporte añadida al final, sino un invariante arquitectónico tejido en cada componente. Más allá de incorporar controles MRM dentro de la herramienta, **el propio software se construye bajo disciplina MRM**: auditorías formales de diseño antes de escribir código, supervisión humana en el circuito, verificación adversarial frente a oráculos matemáticos calculados a mano y trazabilidad inmutable en cada versión.

TreeGov es una reimplementación estricta en **Clean Room** derivada exclusivamente de literatura académica (Kass, Biggs et al., Breiman et al., Loh & Shih) y de la metodología clásica documentada de estaciones de árboles (circa 2001), garantizando independencia algorítmica y máxima auditabilidad (`docs/design_decisions.md` §0.5).

*Lee la filosofía completa del proyecto → [docs/philosophy.es.md](docs/philosophy.es.md) · [English](docs/philosophy.md)*

---

## ¿Qué es TreeGov?

TreeGov es una estación de trabajo gráfica y programática diseñada para la **auditabilidad radical**. Cada etapa del ciclo de vida del modelo genera evidencia determinista y verificable para validadores internos de MRM y supervisores externos:

- **La matemática:** cada criterio de partición, estimador de varianza, ajuste de p-valor y métrica de calibración está escrito explícitamente en Python con su cita bibliográfica primaria.
- **Las decisiones:** los invariantes arquitectónicos, valores por defecto numéricos y compromisos metodológicos constan en `docs/design_decisions.md` (§0–§39, `DEC-01..65`).
- **El modelo:** cada árbol entrenado o intervenido manualmente porta una huella SHA-256 inmutable (`params_fingerprint`, con progresión `-iN` en intervenciones manuales) y un sello inmutable `GovernanceStamp`.
- **La evidencia:** el registro transaccional `DEBUG` documenta cada paso del modelado, respaldado por `778` pruebas automatizadas (`45` suites) ancladas a oráculos verificados a mano y `6` datasets públicos de UCI.

| Si su equipo necesita... | Utilice... |
|---|---|
| Catálogos amplios de ML exploratorio | *scikit-learn* |
| Redes neuronales profundas | *PyTorch* o *TensorFlow* |
| *Gradient boosting* de caja negra | *XGBoost* o *LightGBM* |
| **Árboles auditables con gobernanza MRM nativa** | **TreeGov** |

---

## Principios de diseño

1. **Arquitectura Clean Room AST bidireccional:** `backend_v3/` tiene cero dependencias de Qt/GUI y `frontend_v3/` (Capas L0–L4) tiene cero lógica analítica (`numpy`/`pandas`/`scipy` prohibidos), verificado de forma continua por guardrails AST bidireccionales (`test_backend_clean_room` y `test_frontend_clean_room`).
2. **Matemática de caja blanca con bloqueo en intérprete:** `backend_v3/import_guard.py` instala un bloqueador `sys.meta_path` en todos los paquetes y puntos de entrada (`treegov.py`, `treegov_gui.py`, `treegov_mcp.py`, `scripts/validate_uci.py`) que rechaza `12` raíces de librerías ML de caja negra en tiempo de importación.
3. **Estabilidad numérica explícita:** estimación de varianza centrada (Chan, Golub & LeVeque 1983), raíces cuadráticas estables de Citardauq para QDA en QUEST (Press et al. 2007), varianza ponderada de confiabilidad de Kish (1965) invariante a escala, ajuste Bonferroni en espacio logarítmico libre de desbordamiento, partición estratificada exacta de Hamilton-Hare (`Q_j = N_j * train_frac`) y prueba Hosmer-Lemeshow OOS *tie-preserving* invariante al orden de filas (`df = G_eff`, `_HL_EPS = 1e-6`).
4. **Gobernanza tri-estado nativa y disciplina anti-fugas:** `classify_governance_mode` separa estrictamente `BANKING`, `RESEARCH` y `CUSTOM`; `TrainOnlyImputer` ajusta estadísticos únicamente sobre Training con rechazo *fail-fast* de `±inf`; `SplitConfig` es un contrato `@dataclass(frozen=True)`; y `params_fingerprint` SHA-256 sella configuración, filtros poblacionales, modo de gobernanza e intervenciones manuales.

---

## Capacidades analíticas

### (a) Cuatro motores de árboles de caja blanca

| Motor / Capacidad central | Referencia | Características clave |
|---|---|---|
| **CHAID** (clásico) | Kass (1980); Chan, Golub & LeVeque (1983) | Fusión iterativa de categorías con corrección de Bonferroni, multiclase (`K ≥ 2`), discretización continua automática por 10 cortes cuantiles (hasta 11 intervalos `(a, b]`, `right=True`), intervalos personalizados (`MAX_INTERVALS=100`), varianza continua centrada |
| **Exhaustive CHAID** | Biggs, de Ville & Suen (1991); Cochran (1954) | Fusión exhaustiva de categorías hasta particiones binarias con selección elegible por Cochran y ajuste Bonferroni en espacio logarítmico libre de *overflow* |
| **C&RT** | Breiman et al. (1984); Chan, Golub & LeVeque (1983) | Impureza de Gini normalizada a prueba de *overflow*/cancelación y reducción de varianza centrada, *surrogate splits* persistentes (`TreeNode.surrogates` sin deriva en el fingerprint), post-poda coste-complejidad (secuencia `α`, reindexado BFS determinista) |
| **QUEST** | Loh & Shih (1997); Kish (1965); Press et al. (2007) | Selección insesgada de predictores (ANOVA/Levene/Chi-cuadrado), varianza de confiabilidad de Kish, raíces cuadráticas estables de Citardauq para QDA en `K = 2`, barrido híbrido de Gini para multiclase `K > 2` |
| **Multiclase, Ponderación y Filtros** | Hand & Till (2001); Heeringa et al. (2010) | Soporte integral `K ≥ 2` (incluidos objetivos de texto), matrices dinámicas `K × K`, motores/métricas/tablas de ganancias ponderados (estratificación por filas físicas y *agreement* no ponderado documentados en `design_decisions.md` §13), filtros poblacionales *opt-in* (`Indet`/`No Perf`) trazados en `params_fingerprint` |

### (b) Gobernanza MRM, particionado y trazabilidad de auditoría

| Capacidad | Referencia / Anclaje | Características clave |
|---|---|---|
| **Gobernanza Bimodal / Tri-Estado** | Jeffreys (1946); BCBS CRE 32.4 | `BANKING` exige estrictamente `apply_jeffreys=True` y `pd_floor >= 0.0005` (no soberano); `RESEARCH` entrega empírico puro `k/n` con terminología neutra (`tr_term`); cualquier desviación (`pd_floor=0.0` o `0.0003` heredado) se clasifica explícitamente como `CUSTOM` |
| **Particionado y `scheme="none"`** | Kohavi (1995); SR 11-7 | Holdout estratificado exacto Hamilton-Hare, Validación Cruzada K-Fold estratificada y esquema exploratorio completo `scheme="none"` (`100%` Training, `evaluate_oos()` en modo *fail-fast*, `Load OOT` externo activo y alertas no descartables `UNVALIDATED — 100% Training`) |
| **Imputación Anti-Fugas** | SR 11-7 / OCC 2011-12 | `TrainOnlyImputer` calcula medianas/modas únicamente sobre Training (rechazo *fail-fast* de `±inf`) y propaga los valores por defecto `COALESCE` a los exportadores productivos |
| **Trazabilidad de Intervenciones (`Manual Override Audit Trail`)** | SR 11-7 / EBA | Poda manual interactiva de ramas (`Session.intervene_node`) con categoría MRM y justificación obligatoria (`>= 10` caracteres en `BANKING`), sellos temporales ISO-8601 UTC, registro inmutable `manual_overrides`, `strict_audit`/`revert_override` y progresión `-iN` en el fingerprint |

### (c) Estudio de Cribado Univariado Masivo (Credit Scoring y Regresión Logística)

| Capacidad | Alcance y contrato | Características clave |
|---|---|---|
| **Ventana Autónoma Maestro-Detalle** | `Tree > Univariate Screening Study...` (`DEC-56..64`) | Ventana `QMainWindow` no modal escalable a **1,000+ predictores candidatos** directamente desde un dataset cargado (`FlowState.DATA_LOADED`), con soporte para `Holdout`, `K-Fold CV` libre de fugas con imputación por pliegue e `In-Sample` advertido (`scheme="none"`) |
| **Guardas MRM de Objetivo y Ejecución Asíncrona** | Binario y Multiclase OvR | Selección explícita de objetivo/evento con alertas MRM de clase mayoritaria (`> 50%`) y modal en multiclase, ejecución en `QThread` con progreso en vivo y cancelación cooperativa, `split_summary` legible continuo/categórico (cero etiquetas `bin_N`) y bandera determinista `monotonicity_flag` |
| **Promoción al Workbench y Exportación Logística** | Cero `WOE`/`IV` · Libre de fugas | Promoción en un clic de árboles seleccionados a pestañas independientes del Workbench con procedencia inmutable `UNIVARIATE`; exportación ajustada exclusivamente en Training (`pd_<var>`, `node_<var>`, `bin_<var>`, `logit_pd_<var>` acotado) hacia CSV anti-fórmulas, Parquet (con metadatos de gobernanza), CSV consolidado de Bins, paquetes masivos de reglas y script ANSI SQL unificado (`CASE WHEN` + `COALESCE` + paridad SQLite) |

### (d) Validación, estabilidad, scoring por lotes y ECL IFRS 9

| Capacidad | Referencia / Anclaje | Características clave |
|---|---|---|
| **Validación OOS / OOT** | Hanley & McNeil (1982); Hosmer, Lemeshow & Sturdivant (2013) | Gini, KS, Hosmer-Lemeshow *tie-preserving* invariante al orden de filas (`df = G_eff`, `_HL_EPS = 1e-6`), Brier, ROC/AUC, PR-AUC, `w_accuracy` binaria, `evaluate_oot` compatible con CV y validación reproducible en `6` datasets públicos UCI |
| **Monitoreo de Estabilidad** | Siddiqi (2006); Basilea / EBA | `PSI` a nivel de hojas y `CSI` a nivel de covariables con `eps` validado, intervalos `(a, b]`, bin explícito `<MISSING>`, detección de deriva en continuas constantes y guarda `UNDETERMINED` para `Gini Drop` cuando `Gini_train <= 0` |
| **Champion-Challenger y Batch Scoring** | SR 11-7 | Comparación aislada Champion-Challenger sobre población común enrutada con alerta `mixed_governance_warning`; `score_batch` atómico por bloques con protección anti-sobrescritura y bloqueo de `output_path == csv_path` |
| **ECL IFRS 9 Simplificado** | IFRS 9 §5.5 (alcance un periodo) | Exclusivo de modo `BANKING` (`ECL_REQUIRES_BANKING`); `PD × LGD × EAD`, Staging determinista 1/2/3, conversión `% -> decimal` de EIR (`eir >= 0`), `PD = 1.0` obligatorio en Etapa 3 y provisión combinada por etapa (`total_ecl_staged` / `ecl_applicable`) |

### (e) Workbench de escritorio PySide6, formatos de reglas y servidor MCP local

| Superficie | Características clave |
|---|---|
| **Workbench de Escritorio PySide6** | Proyectos multi-árbol `.tgproj`, asistente modular `ModelWizard` de 5 pasos, `DefineVariableDialog` multi-variable (con `Intervals...` CHAID integrado), lienzo interactivo `TD`/`LR`/`RL` con nodos hoja de auditoría colapsables (`both`/`table`/`chart`) y coloreado de riesgo relativo a la raíz (`BANKING`/`CUSTOM`) frente a encabezados neutros (`RESEARCH`), `TreeMap` limpio, `Data Viewer` virtualizado, acta `Summary`, `Gains & Risks` (9 columnas ejecutivas, orden OOS/OOT bloqueado a Training, gráficos sincronizados de Ganancias Acumuladas / Tasa de Respuesta / Lift), poda reversible `QUndoStack`, bilingüe EN/ES (`1,231 == 1,231` claves), temas Claro/Oscuro e identidad de marca oficial TreeGov |
| **6 Formatos Gobernados de Reglas** | `SQL CASE WHEN`, `SQL Selecting Cases`, `SQL Assigning Values`, `Python`, `Decision IF...THEN` y `Markdown` con cascadas opcionales de subrogados persistentes (`include_surrogates`), etiquetas legibles (`use_labels`), imputación `COALESCE` de Training, política `unseen_policy` (`"exclude"`, `"majority"`, `"error"`) y paridad exacta `SQL (SQLite) == Python == predict_pd` |
| **Servidor Local `mcp_v3` (`stdio`)** | Adaptador local *headless* del Model Context Protocol que expone **`36` herramientas sincronizadas** (`36 == 36` mediante `validate_registry_sync`) sobre el mismo contrato `Session`, con confinamiento estricto bajo `TREEGOV_MCP_ROOT` (`.csv`, `.parquet`, `.sql`, `.json`, `.xml`), JSON estricto `allow_nan=False`, protección anti-sobrescritura y serialización `threading.RLock` |

---

## Stack tecnológico

| Capa | Dependencias | Propósito |
|---|---|---|
| **Entorno de ejecución** | Python `>= 3.11` (verificado en 3.11 / 3.12) | Intérprete principal |
| **Núcleo analítico** | `numpy >= 1.24`, `pandas >= 2.0`, `scipy >= 1.10` (`scipy.stats`) | Cálculo numérico y estadístico explícito de caja blanca |
| **Ingesta y exportación** | `pyarrow >= 12.0`, `openpyxl >= 3.1` | Soporte Parquet (con metadatos de gobernanza) y Excel |
| **Interfaz de escritorio** | `PySide6 >= 6.5` | Workbench gráfico multiplataforma (`frontend_v3/`) |
| **Integraciones opcionales** | `mcp >= 1.0.0, < 2.0.0`, `pytest >= 7.0` | Servidor MCP local `stdio` y ejecutor de pruebas |

**Librerías ML de caja negra bloqueadas (`12` raíces vetadas a nivel de intérprete por `backend_v3/import_guard.py`):**
`sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`.

---

## Estructura del repositorio

```mermaid
flowchart TB
    TG["<b>🌳 TreeGov</b><br/>Risk Segmentation Workbench<br/><i>por Marco Rengel</i>"]

    TG --> P["<b>🎯 Propósito</b><br/>Segmentación de riesgo y<br/>Univariate Screening<br/>Gobernanza MRM/IFRS 9"]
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

    ARQ --> ST["<b>📊 Estado actual</b><br/>✅ Fases 0 → 7 + 3.12 · 16/16 MRM + Fase 8.0 + Fase 9.1 + Fase 9.2 Completadas<br/>📦 v1.0.0rc9 (release candidate)<br/>🧪 778 / 778 tests PASSED · 47 SVGs + brand · 36 MCP tools · EN=1,231 == ES=1,231<br/>📅 13 dic 2026"]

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

```text
TreeGov/
├── backend_v3/                  # Capa analítica white-box pura (0 imports Qt, 0 ML caja negra)
│   ├── import_guard.py          # Bloqueador en intérprete de 12 raíces ML de caja negra
│   ├── log_config.py            # Logger transaccional DEBUG de auditoría
│   ├── types.py                 # SplitConfig inmutable (frozen) + enums GovernanceMode
│   ├── statistics.py            # chi2, F, Brown-Forsythe, Stirling, Bonferroni-log, Kish
│   ├── imputation.py            # TrainOnlyImputer (anti-fugas, rechazo fail-fast ±inf)
│   ├── chaid_engine.py          # CHAID clásico + Exhaustive CHAID
│   ├── crt_engine.py            # C&RT multiclase + surrogate splits persistentes
│   ├── quest_engine.py          # QUEST multiclase + QDA Citardauq / barrido Gini
│   ├── splitting.py             # Holdout estratificado Hamilton-Hare y K-Fold CV
│   ├── profiling.py             # Perfilado de predictores y diagnóstico de cardinalidad
│   ├── tree_builder.py          # Constructor BFS, TreeModel, params_fingerprint SHA-256
│   ├── session_state.py         # Fachada Session retrocompatible + 7 delegados _session_*.py
│   ├── _session_univariate.py   # Backend de Cribado Univariado Masivo y exportaciones logísticas
│   ├── project_io.py            # Persistencia atómica de proyectos multi-árbol .tgproj
│   ├── validation.py            # Métricas OOS/OOT (Gini, KS, HL tie-preserving, Brier, ROC/PR)
│   ├── pruning.py               # Poda coste-complejidad ponderada de Breiman
│   ├── reporting.py             # Tabla de ganancias, orden bloqueado a Training y DTOs de matriz
│   ├── stability.py             # Monitoreo de deriva PSI / CSI / Gini Drop
│   ├── exporters.py             # 6 formatos gobernados de reglas + exportadores JSON/XML
│   ├── scoring.py               # Batch Scoring atómico por bloques y Champion-Challenger
│   └── ecl.py                   # ECL IFRS 9 simplificado de un periodo (solo BANKING)
├── frontend_v3/                 # GUI PySide6 en Capas L0–L4 (45 módulos vivos, 0 numpy/pandas/scipy)
│   └── resources/
│       ├── icons/               # 47 SVGs duotono semánticos tokenizados
│       └── brand/               # Isotipo vectorial y logotipo horizontal oficiales de TreeGov
├── mcp_v3/                      # Adaptador MCP local stdio headless (36 tools, allow_nan=False, RLock)
├── docs/                        # Metodología, API, decisiones de diseño, filosofía, roadmap, seguridad
│   └── assets/                  # Logotipo oficial de documentación (treegov_logo.png)
├── tests/                       # 45 suites de pruebas (778/778 passing, oráculos verificados a mano)
├── scripts/                     # Utilidades de descarga UCI y validación reproducible
├── CHANGELOG.md                 # Historial cronológico completo de releases y fases (Fases 0–9.2)
├── treegov.py                   # Punto de entrada CLI headless
├── treegov_gui.py               # Punto de entrada gráfico WorkbenchShell
└── treegov_mcp.py               # Punto de entrada servidor MCP stdio (comando: treegov-mcp)
```

---

## Inicio rápido

### 1. Instalación

```bash
pip install -r requirements.txt
# Adaptador MCP local opcional para clientes LLM:
pip install ".[mcp]"
```

### 2. Ejecutar el Workbench de Escritorio

```bash
python treegov_gui.py
```

### 3. API Python Headless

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

### 4. Servidor MCP Local (`stdio`, 36 Herramientas)

```powershell
$env:TREEGOV_MCP_ROOT = "<RUTA_DE_TRABAJO>"
treegov-mcp
```

### 5. Ejecutar la Suite de Verificación

```bash
python -m pytest tests -q
# Resultado esperado: 778 passed, 0 failed
```

---

## Estado del proyecto

TreeGov se encuentra actualmente en **`v1.0.0rc9`** con las **Fases 0 a 9.2 completadas** y verificadas en **`778/778` pruebas aprobadas** a través de `45` suites (`0` violaciones Clean Room, `36` herramientas MCP sincronizadas, `45` módulos vivos en `frontend_v3/`, `47` SVGs duotono y paridad bilingüe exacta `EN=1,231 == ES=1,231`). La Fase 9.2 incorporó el Estudio autónomo de Cribado Univariado Masivo (1,000+ predictores con K-Fold CV libre de fugas y exportaciones para regresión logística), refinamiento tonal de escritorio, paridad estricta `RESEARCH` vs. `BANKING` e identidad oficial de marca TreeGov. Los hitos restantes previos a `v1.0.0` abarcan la Fase 9.3 (completitud algorítmica y arquitectura extensible de descriptores de motores) y la Fase 9.4 (crecimiento interactivo y edición a nivel de nodo con registro en la bitácora de auditoría).

Para el historial cronológico completo por fases, olas y versiones, consulte [CHANGELOG.md](CHANGELOG.md). Para el plan activo y la deuda técnica diferida, consulte [docs/roadmap.md](docs/roadmap.md).

---

## Referencias académicas

- Biggs, D., de Ville, B. & Suen, E. (1991). *A Method of Choosing Multiway Partitions for Classification and Decision Trees*. Journal of Applied Statistics 18(1), 49–62.
- Breiman, L., Friedman, J.H., Olshen, R.A. & Stone, C.J. (1984). *Classification and Regression Trees*. Wadsworth.
- Brier, G.W. (1950). *Verification of forecasts expressed in terms of probability*. Monthly Weather Review 78(1), 1–3.
- Brown, M.B. & Forsythe, A.B. (1974). *Robust Tests for the Equality of Variances*. Journal of the American Statistical Association 69(346), 364–367.
- Chan, T.F., Golub, G.H. & LeVeque, R.J. (1983). *Algorithms for Computing the Sample Variance: Analysis and Recommendations*. The American Statistician 37(3), 242–247.
- Cochran, W.G. (1954). *Some Methods for Strengthening the Common Chi-2 Tests*. Biometrics 10(4), 417–451.
- Davis, J. & Goadrich, M. (2006). *The relationship between Precision-Recall and ROC curves*. Proceedings of the 23rd International Conference on Machine Learning (ICML), 233–240.
- Fagerland, M.W., Hosmer, D.W. & Bofin, A.M. (2012). *Multinomial goodness-of-fit tests for logistic regression models*. Statistics in Medicine 31(30), 4238–4253.
- Fisher, R.A. (1925). *Statistical Methods for Research Workers*. Oliver & Boyd, Edinburgh.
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
- **EBA/GL/2017/16:** Directrices sobre estimación de PD y LGD y tratamiento de exposiciones en incumplimiento bajo enfoque IRB.
- **IFRS 9 §5.5 / Apéndice A:** TreeGov implementa un motor ECL simplificado de un periodo y escenario único (`PD × LGD × EAD`) con Staging determinista 1/2/3, descuento con EIR no negativa (`% -> decimal`), `PD = 1.0` obligatorio en Etapa 3 y provisión combinada por etapa (`docs/design_decisions.md` §29). Las PDs prudenciales de `BANKING` (Jeffreys + piso BCBS) se mantienen explícitamente separadas de las PDs contables PIT sin piso; las curvas multi-periodo y los escenarios macroeconómicos quedan fuera de alcance.

---

## Mapa de documentación

| Documento | Descripción |
|---|---|
| [CHANGELOG.md](CHANGELOG.md) | Historial cronológico completo por fases y releases (Fases 0 a 9.2, en inglés) |
| [docs/philosophy.es.md](docs/philosophy.es.md) · [English](docs/philosophy.md) | Principios de gobernanza nativa, diseño bimodal, privacidad y disciplina MRM |
| [docs/methodology.md](docs/methodology.md) | Fórmulas estadísticas explícitas de caja blanca y bibliografía completa |
| [docs/api.md](docs/api.md) | API pública estable 1.x, Fachada `Session`, `mcp_v3` (`36` tools) y capas `frontend_v3` |
| [docs/design_decisions.md](docs/design_decisions.md) | Registro de decisiones arquitectónicas y numéricas (§0–§39, `DEC-01..65`) |
| [docs/roadmap.md](docs/roadmap.md) | Hoja de ruta activa (Fases 9.3–9.4), deuda técnica diferida y backlog post-v1.0 |
| [docs/security_audit.md](docs/security_audit.md) | Modelo de amenazas, política de datos sensibles y controles MCP/exportación |
| [docs/estado_proyecto.md](docs/estado_proyecto.md) | Dossier ejecutivo del proyecto e inventario auditado de pruebas |

---

## Licencia

Licenciado bajo **Apache License 2.0** — ver [LICENSE](LICENSE) y [NOTICE.md](NOTICE.md).

## Contacto

**Autor:** Marco Rengel — marcrengel@gmail.com — [github.com/Marco-Rengel](https://github.com/Marco-Rengel)
