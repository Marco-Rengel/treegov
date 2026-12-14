<p align="center"><img src="docs/assets/treegov_logo.png" alt="TreeGov — Risk Segmentation Workbench" width="460"></p>

<p align="center">
  <strong>v1.0.0rc9</strong> ·
  <a href="LICENSE">Apache 2.0</a> ·
  <strong>778/778 tests passing</strong> ·
  <strong>36 herramientas MCP</strong> ·
  Python 3.11+ · PySide6<br/>
  <a href="README.md">English</a> · <strong>Español</strong>
</p>

> **Aviso Regulatorio y Frontera Metodológica.** TreeGov se encuentra en fase de validación técnica de Gestión del Riesgo de Modelos (MRM). **Uso restringido: validación técnica MRM — no certificado para producción bancaria regulada sin validación independiente institucional y aprobación regulatoria.**
>
> - **Privacidad 100% Local:** Todos los conjuntos de datos, entrenamientos y exportaciones permanecen estrictamente en el equipo del analista, sin telemetría ni llamadas remotas. Trate los logs `DEBUG`, reportes HTML/Resumen y CSVs calificados con carteras reales como material confidencial.
> - **Frontera PD Prudencial vs. PD PIT (IFRS 9):** En modo `BANKING`, TreeGov aplica suavizado de Jeffreys y el piso prudencial de PD de **BCBS CRE 32.4** ($\ge 0.05\%$ exposiciones no soberanas) para ordenamiento y segmentación IRB. Esta PD prudencial es **explícitamente distinta de la PD contable Point-in-Time (PIT)** sin piso requerida por **IFRS 9 §5.5 / Apéndice A**. El motor ECL de TreeGov (`PD × LGD × EAD`) es simplificado (un periodo, escenario único) y no certifica cumplimiento contable pleno.

---

## ¿Por qué TreeGov?

> *«Python le da el motor. TreeGov le da el motor, el freno, el tablero, el cinturón de seguridad y el registro de mantenimiento. ¿Cuál prefiere para un modelo que va a ser auditado por el regulador?»*

TreeGov es una estación de trabajo *open source* de desarrollo **Clean Room** para construir, validar y auditar árboles de decisión en entornos regulados (SR 11-7 / OCC 2011-12, BCBS CRE 32.4, EBA/GL/2017/16, IFRS 9) e investigación estadística transparente. Cada fórmula matemática está escrita explícitamente en Python auditable y trazada a su publicación académica original (24 referencias académicas + 4 marcos regulatorios).

---

## Capacidades Clave

- **4 Motores White-Box con Bloqueo en Intérprete:** Implementa **CHAID** clásico (con binning automático por cuantiles e intervalos personalizados), **Exhaustive CHAID** (selección elegible por Cochran), **C&RT** (con *surrogate splits* persistentes) y **QUEST** (selección insesgada, varianza de confiabilidad de Kish, raíces QDA estables de Citardauq). `backend_v3/import_guard.py` bloquea `12` librerías ML de caja negra (`sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`) a nivel de intérprete en todos los puntos de entrada.
- **Gobernanza Bimodal Nativa y Auditabilidad Radical:** Gobernanza tri-estado explícita (`BANKING`, `RESEARCH`, `CUSTOM`) derivada de `classify_governance_mode`, imputación sin fuga (`TrainOnlyImputer`), `SplitConfig` inmutable, huella criptográfica SHA-256 (`params_fingerprint`), ponderación muestral, filtros poblacionales (`Indet`/`No Perf`), soporte multiclase ($K \ge 2$) y trazabilidad inmutable **`Manual Override Audit Trail`** (progresión `-iN` y sellos ISO-8601 UTC).
- **Workbench Gráfico de Escritorio (PySide6):** Proyectos multi-árbol `.tgproj`, asistente modular de 5 pasos, lienzo interactivo `TD`/`LR`/`RL` con nodos hoja de auditoría colapsables (`both`/`table`/`chart`) y coloreado de riesgo relativo a la raíz, `TreeMap` limpio, `Data Viewer` virtualizado, acta `Summary`, panel `Gains & Risks` (9 columnas ejecutivas, orden OOS/OOT bloqueado a Training, gráficos sincronizados de Ganancias Acumuladas / Tasa de Respuesta / Lift), poda coste-complejidad reversible (`QUndoStack`) y **6 formatos gobernados de reglas** (`SQL CASE WHEN`, `SQL Selecting Cases`, `SQL Assigning Values`, `Python`, `Decision IF...THEN`, `Markdown`) con cascada de subrogados e imputación `COALESCE`.
- **Estudio de Cribado Univariado Masivo (Credit Scoring y Regresión Logística):** Ventana autónoma no modal Maestro-Detalle (`Tree > Univariate Screening Study...`) escalable a **1,000+ predictores** directamente desde un dataset cargado (`Holdout`, `K-Fold CV` libre de fugas o `In-Sample` advertido). Incluye selección explícita de objetivo/evento con alertas MRM de clase mayoritaria/modal, ejecución asíncrona en segundo plano con progreso y cancelación, banderas de monotonicidad, promoción a pestañas del Workbench en un clic y exportación libre de fugas ajustada solo en Training (`pd_<var>`, `node_<var>`, `bin_<var>`, `logit_pd_<var>` seguro — cero `WOE`/`IV`) hacia CSV anti-fórmulas, Parquet, tabla consolidada de Bins, paquetes masivos de reglas y script ANSI SQL unificado.
- **Validación Bancaria Completa y Adaptador MCP Local:** Partición Holdout (Hamilton-Hare), K-Fold CV estratificado, esquema exploratorio `scheme="none"` (con advertencias obligatorias `UNVALIDATED — 100% Training` y validación OOT externa activa), métricas OOS/OOT (`Gini`, `KS`, `Hosmer-Lemeshow` *tie-preserving*, `Brier`, `ROC/AUC`, `PR-AUC`), estabilidad (`PSI`/`CSI`/`Gini Drop`), Champion-Challenger, Batch Scoring atómico por bloques, ECL IFRS 9 simplificado y servidor local **`mcp_v3` `stdio` con `36` herramientas sincronizadas** confinadas estrictamente bajo `TREEGOV_MCP_ROOT`.

---

## Arquitectura Clean Room

TreeGov impone una separación bidireccional estricta verificada mediante guardrails AST automáticos:

```text
TreeGov/
├── backend_v3/   # Capa analítica white-box pura (0 imports Qt, 0 librerías ML caja negra)
├── frontend_v3/  # GUI de escritorio PySide6 en Capas L0–L4 (0 numpy/pandas/scipy; 45 módulos vivos)
│   └── resources/
│       ├── icons/  # 47 SVGs duotono semánticos tokenizados
│       └── brand/  # Isotipo vectorial y logotipo horizontal oficiales de TreeGov
├── mcp_v3/       # Adaptador MCP local stdio headless (36 herramientas, allow_nan=False, RLock)
├── docs/         # Metodología, API, decisiones de diseño, roadmap, auditoría de seguridad y activos
├── tests/        # 45 suites de pruebas (778/778 passing, oráculos matemáticos verificados a mano)
├── treegov.py    # Punto de entrada CLI headless
├── treegov_gui.py# Punto de entrada gráfico WorkbenchShell
└── treegov_mcp.py# Punto de entrada servidor MCP stdio (comando: treegov-mcp)
```

---

## Inicio Rápido

### 1. Instalación

```bash
pip install -r requirements.txt
# Adaptador MCP opcional para clientes LLM locales:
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
print(s.get_rules(format="sql", unseen_policy="majority"))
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

## Mapa de Documentación

| Documento | Descripción |
|---|---|
| [CHANGELOG.md](CHANGELOG.md) | Historial cronológico completo por fases y releases (Fases 0 a 9.2, en inglés) |
| [docs/philosophy.es.md](docs/philosophy.es.md) · [English](docs/philosophy.md) | Principios de gobernanza nativa, regímenes de privacidad y disciplina MRM |
| [docs/methodology.md](docs/methodology.md) | Fórmulas matemáticas de caja blanca y bibliografía académica/regulatoria completa |
| [docs/api.md](docs/api.md) | API pública 1.x, Fachada `Session`, `mcp_v3` (36 tools) y capas `frontend_v3` |
| [docs/design_decisions.md](docs/design_decisions.md) | Registro de decisiones arquitectónicas y numéricas (§0–§39, `DEC-01..65`) |
| [docs/roadmap.md](docs/roadmap.md) | Estado de fases, plan Fase 9.3–9.4, deuda diferida y backlog post-v1.0 |
| [docs/security_audit.md](docs/security_audit.md) | Modelo de amenazas, política de datos sensibles y controles MCP/exportación |
| [docs/estado_proyecto.md](docs/estado_proyecto.md) | Dossier ejecutivo del proyecto e inventario auditado de pruebas |

---

## Licencia y Contacto

Licenciado bajo **Apache License 2.0** — ver [LICENSE](LICENSE) y [NOTICE.md](NOTICE.md).  
**Autor:** Marco Rengel — marcrengel@gmail.com — [github.com/Marco-Rengel](https://github.com/Marco-Rengel)
