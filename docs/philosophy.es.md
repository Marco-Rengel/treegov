# Filosofía TreeGov

## La frase central

> «Python le da el motor. TreeGov le da el motor, el freno, el tablero, el cinturón de seguridad y el registro de mantenimiento. ¿Cuál prefiere para un modelo que va a ser auditado por el regulador?»

## ¿Por qué existe TreeGov?

Existe una generación de analistas de riesgo que necesita herramientas GUI para construir árboles auditables, y las herramientas que existían fueron discontinuadas sin reemplazo. Las librerías estadísticas y los entornos de scripting ofrecen potencia analítica, pero no gobernanza nativa. TreeGov llena ese vacío.

## El diferenciador

La gobernanza no es un añadido. Es el punto de partida:

- Configuración inmutable (*SplitConfig frozen*) = evidencia auditable.
- *Logging DEBUG* transaccional = trazabilidad regulatoria.
- Caja blanca matemática = fórmulas citables y verificables.
- Bloqueo de librerías de caja negra = auditabilidad por diseño.

## Independencia Tecnológica

TreeGov es una reimplementación matemática moderna basada en papers académicos y en el estándar clásico de estaciones de árboles. Toda su lógica es de caja blanca, garantizando la independencia algorítmica y la máxima auditabilidad: sin implementaciones de terceros, sin cajas negras, cada fórmula explícita y trazable a su fuente bibliográfica (ver `docs/design_decisions.md` §0.5).

## ¿A quién sirve?

- Analistas de riesgo de crédito que quieren dedicar tiempo al análisis, no a la programación.
- Equipos de validación MRM que necesitan trazabilidad completa.
- Reguladores que exigen auditabilidad de modelos de PD y clasificación.
- Científicos de datos y analistas de negocio que prefieren centrarse en la interpretación del modelo en lugar de escribir código de infraestructura.

## Compromiso

TreeGov compite en transparencia, gobernanza y defendibilidad regulatoria. La precisión predictiva sigue siendo importante, pero nunca a costa de la explicabilidad y la auditabilidad. Si un equipo necesita potencia predictiva bruta, debería usar *XGBoost*. Si necesita un modelo defendible ante un regulador, usa TreeGov.

## Referencias regulatorias

- Basilea (BCBS CRE 32.4): pisos prudenciales de PD (0.05% para exposiciones no soberanas).
- EBA/GL/2017/16: validación de parámetros PD/LGD.
- IFRS 9: clasificación por etapas determinista y ECL simplificado de un periodo. **Frontera metodológica:** en modo `BANKING`, la PD por hoja de TreeGov integra suavizado de Jeffreys y el piso prudencial BCBS CRE 32.4 para ordenamiento y segmentación IRB; esta PD prudencial es explícitamente distinta de la PD contable Point-in-Time (PIT) sin piso exigida por IFRS 9 §5.5 / Apéndice A.
- SR 11-7 / OCC 2011-12: Model Risk Management.

## Metodología de trabajo

TreeGov se desarrolla con asistencia de IA bajo un flujo con disciplina MRM:

- Rigor metodológico: Diseñar, luego auditar el diseño, luego implementar, luego testear, luego documentar. Nunca se codifica sin auditar el diseño primero.
- Ráfagas cortas, verificación al final del bloque. Los prompts de una sub-fase se agrupan; la suite de tests se ejecuta al cerrar cada bloque, no entre prompts. Esto preserva la caché del proveedor de IA, reduce el coste, y mantiene la verificación como un punto de control claro.
- Verificación empírica mayor que obediencia ciega. El asistente de IA puede reportar éxito sin haber ejecutado la tarea. Por eso cada commit exige `pytest` verde, `git status` limpio y `git diff --stat` coherente antes de aceptar el cambio.
- Ningún agente corre solo durante horas o días. Cada cambio afecta invariantes estructurales (por ejemplo, la paridad binaria K=2 desde la Fase 3.1, o los invariantes de `TreeModel`). El humano audita cada sub-fase. Los agentes de larga duración tienen su lugar en proyectos desechables o de bajo riesgo; no en un modelo auditable por un regulador.
- Documentación de cierre obligatoria. Cada sub-fase cierra con la actualización sincronizada de los documentos de estado, contexto y bitácora. Nada se aplaza a la siguiente sesión.

## Disciplina MRM en el Desarrollo de Software

TreeGov no es solo una herramienta que *implementa* MRM; el software en sí mismo se *construye* bajo la misma disciplina MRM. Esto implica:
- **Diseño antes que Código**: Cada fase o sub-fase exige una auditoría formal del diseño antes de escribir una sola línea de código. El documento de diseño es la fuente de verdad.
- **Humano en el Circuito**: Ningún agente autónomo corre sin supervisión. Cada decisión arquitectónica, cada transición de estado y cada valor por defecto numérico es revisado, desafiado y aprobado explícitamente por el modelador humano.
- **Verificación Adversarial**: Asumimos que el asistente de IA puede alucinar. La IA se utiliza como co-auditor para desafiar al humano, pero la verificación empírica (pytest, git diff, pruebas en entornos aislados) es siempre el árbitro final.
- **Trazabilidad Inmutable**: Cada release, cada cambio en un valor por defecto y cada corrección de error se documenta en la bitácora con su justificación, impacto numérico y cita regulatoria antes de aceptar el commit.

## Desarrollo vs uso final: dos regímenes de datos distintos

TreeGov se desarrolla hoy con datasets públicos (German Credit, UCI) y sintéticos. Durante el desarrollo, la regla de privacidad es estricta: nunca se envían datos reales a APIs de IA de terceros. Solo se comparte código *open source*, documentación pública y datos sintéticos.

Cuando TreeGov se use en producción, el escenario es otro: el analista carga su propio *CSV* con datos reales en su escritorio, y el modelo se entrena y evalúa localmente. Los datos nunca salen del equipo del analista. TreeGov no tiene servidor remoto, ni autenticación remota, ni base de datos, ni conexión a internet en tiempo de ejecución. Junto a la GUI de escritorio (incluido el **Estudio de Cribado Univariado Masivo** autónomo para *credit scoring* sobre 1,000+ predictores), TreeGov incluye además un adaptador MCP local sobre `stdio` (`mcp_v3`, **36 herramientas**) para clientes LLM — estrictamente local sin red ni telemetría, confinado bajo `TREEGOV_MCP_ROOT` (por defecto `CWD`) con soporte para exportaciones y scoring CSV/Parquet/SQL/JSON/XML, y con protección anti-sobrescritura de archivos existentes.

Esta distinción tiene consecuencias que el proyecto asume explícitamente:

- *Los logs DEBUG* contienen información sensible. Cuando se entrena sobre datos reales, el log registra PD por nodo, distribuciones de hojas, nombres de columnas del *CSV* real, fingerprint del modelo y rutas de archivo. El analista debe tratarlos como material confidencial.
- Los reports *HTML* exportados contienen información sensible. Gains table, matriz de clasificación, conteos por segmento, PD por hoja. Compartir un reporte es compartir parte del modelo.
- La política de datos sensibles se trata como trabajo explícito. TreeGov implementó el bloque de auditoría de seguridad y privacidad en la Fase 3.7.a (`docs/security_audit.md`): retención y limpieza de logs, advertencias en la *GUI* y un documento dedicado al modelo de amenazas. La auditoría se amplió después (§0 y §1.1) para cubrir los exports de producción (SQL / Python / Markdown), los CSV de Batch Scoring y las copias al portapapeles.

Resumen operativo: durante el desarrollo, cero datos reales en APIs de IA. En uso final, los datos quedan en el escritorio del analista, bajo su responsabilidad y las políticas de su institución.

Nota sobre estabilidad poblacional: aunque el entrenamiento aplica filtros estrictos (ej. excluir categorías Indet/No Perf), el monitoreo de estabilidad (PSI/CSI) puede y debe evaluarse sobre la población total de admisión para capturar la deriva real.

## Cómo se refleja esto en el diseño

La filosofía no es abstracta: se traduce en decisiones de diseño
concretas y auditables en el código.

- Arquitectura de sala limpia → `backend_v3/` no tiene imports de
  GUI; `frontend_v3/` no tiene lógica analítica. Se verifica mediante
  guardrails AST bidireccionales (`test_frontend_clean_room` y
  `test_backend_clean_room`).
- Matemática de caja blanca → Cada fórmula estadística está escrita
  explícitamente, con citas bibliográficas (Kass 1980, Breiman 1984,
  Loh & Shih 1997, Cochran 1954, Kish 1965, Chan, Golub & LeVeque 1983,
  Hosmer, Lemeshow & Sturdivant 2013). El bloqueo ampliado de librerías
  de caja negra (`sklearn`, `scikit-learn`, `statsmodels`, `xgboost`,
  `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`,
  `tensorflow`, `keras`) se aplica a nivel de intérprete mediante
  `backend_v3/import_guard.py` y se auto-instala en `backend_v3`,
  `frontend_v3`, `mcp_v3` y todos los puntos de entrada (`treegov.py`,
  `treegov_gui.py`, `treegov_mcp.py`, `scripts/validate_uci.py`).
- Gobernanza nativa → `SplitConfig` es un *dataclass frozen*
  (evidencia auditable inmutable); `params_fingerprint` identifica cada
  modelo de forma única; el logger transaccional DEBUG registra cada
  decisión.
- Gobernanza estricta y validación transparente SR 11-7 →
  `classify_governance_mode` impone clasificación estricta `BANKING` /
  `RESEARCH` / `CUSTOM` (exigiendo `apply_jeffreys=True` y
  `pd_floor >= 0.0005` bajo BCBS CRE 32.4 para `BANKING`, explícitamente
  separada de la PD contable PIT de IFRS 9), mientras `ModelWizard` y el
  Estudio de Cribado Univariado Masivo soportan Holdout, K-Fold CV
  estratificado y el esquema exploratorio completo `scheme="none"` con
  advertencias MRM obligatorias (`UNVALIDATED — 100% Training`,
  `Evaluate OOS` bloqueado, `Load OOT` externo disponible). Aunque nació
  en riesgo de crédito, TreeGov puede utilizarse en dominios no bancarios
  (salud, ciencias sociales) sin sacrificar el rigor MRM donde importa.

**Estado actual:** Fases 0–9.2 completadas (`1.0.0rc9`, `778/778` tests PASSED, `36` herramientas MCP).

---
*[Read in English](philosophy.md)*
