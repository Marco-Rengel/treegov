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

## Filosofía bimodal — Banca regulada vs. Investigación abierta

Los modos de gobernanza en TreeGov no son temas cosméticos; son contratos epistemológicos explícitos impuestos por `classify_governance_mode` y sellados en cada modelo, tabla y exportación (`GovernanceStamp`). Conforme a `DEC-78`, la interfaz de escritorio GUI y el asistente Model Wizard exponen estrictamente **dos modos oficiales de gobernanza (`BANKING` y `RESEARCH`)**, reforzados en la capa programática por una salvaguarda automática **`CUSTOM`** de fallo cerrado (*fail-closed*):

- **`BANKING` (Predeterminado Prudencial — GUI de escritorio y capa programática):** Exige suavizado de Jeffreys (`apply_jeffreys=True`) y el piso prudencial BCBS CRE 32.4 para exposiciones no soberanas (`pd_floor >= 0.0005`), impone categoría y justificación MRM obligatorias (`>= 10` caracteres) en intervenciones manuales de ramas, restringe a banca flujos como el motor ECL IFRS 9 simplificado (`ECL_REQUIRES_BANKING`) y aplica coloreado de riesgo relativo a la raíz. El validador bancario obtiene garantía estructural de que ningún árbol sin suavizado ni piso prudencial se filtre silenciosamente a gobernanza regulatoria.
- **`RESEARCH` (Modo Estadístico Puro — GUI de escritorio y capa programática):** Emite probabilidades empíricas crudas (`k/n`) sin suavizado bayesiano ni piso prudencial, cambia las etiquetas de toda la estación de trabajo a terminología estadística neutra (`tr_term`), suprime semáforos crediticios y renderiza encabezados uniformes neutros. Los investigadores y analistas de salud, biología, marketing y ciencias sociales trabajan directamente sobre frecuencias empíricas intactas sin jerga bancaria ni ajustes prudenciales.
- **`CUSTOM` (Salvaguarda programática de fallo cerrado):** Opera estrictamente como clasificación automática de salvaguarda dentro de `classify_governance_mode` en las capas Python y MCP (y en proyectos heredados abiertos), nunca como opción del asistente de escritorio. Cuando un script relaja explícitamente los invariantes prudenciales (por ejemplo, fijando un piso soberano de `0.0003` o desactivando el suavizado manteniendo un piso), TreeGov jamás etiqueta silenciosamente el artefacto como `BANKING`; estampa la huella criptográfica SHA-256, el HUD de trabajo y cada exportación posterior como `CUSTOM` para impedir cualquier deriva silenciosa fuera del régimen regulatorio.

En la práctica, este contrato bimodal en escritorio reforzado por la detección de fallo cerrado `CUSTOM` previene los dos fallos clásicos de las herramientas analíticas duales: que un banco despliegue sin advertirlo un prototipo estadístico sin pisos prudenciales, o que un investigador reporte tasas suavizadas con Jeffreys y acotadas por piso como si fueran frecuencias empíricas puras.

## El cribado univariado como puente auditable y extensibilidad algorítmica futura

En el *credit scoring* institucional, los árboles de decisión rara vez operan de forma aislada: los equipos de modelado criban rutinariamente cientos o miles de predictores candidatos para seleccionar variables monotónicas y económicamente interpretables antes de estimar una regresión logística regulatoria. El **Estudio de Cribado Univariado Masivo** de TreeGov convierte esa etapa previa en un puente gobernado y libre de fugas:

- **Cribado particionado y libre de fugas:** Cada predictor candidato se evalúa estrictamente desde Training bajo `Holdout`, `K-Fold CV` libre de fugas con imputación por pliegue o `In-Sample` advertido (`scheme="none"`), con guardas MRM de clase mayoritaria (`> 50%`) y modal más banderas deterministas de monotonicidad.
- **Exportaciones transparentes para regresión logística (cero `WOE`/`IV`):** Los predictores seleccionados exportan variables deterministas ajustadas solo en Training — `pd_<var>`, `node_<var>`, `bin_<var>` y `logit_pd_<var>` acotado — junto con tablas consolidadas de bins y ANSI SQL unificado (`CASE WHEN` + `COALESCE` de Training), evitando transformaciones `WOE`/`IV` opacas que oculten inestabilidad en colas o bins con cero eventos sin piso.
- **Promoción en un clic con procedencia inmutable:** Cualquier árbol univariado preseleccionado puede promoverse a una pestaña independiente del Workbench portando procedencia inmutable `UNIVARIATE` en Summary, Gains & Risks, Rules y exportaciones.

La misma disciplina Clean Room — fórmulas explícitas trazadas a literatura revisada por pares, contratos inmutables `SplitConfig`, descriptores declarativos en `EngineRegistry`, aislamiento AST bidireccional y bloqueo de cajas negras en intérprete — prepara a TreeGov para evolucionar con orden más allá de la versión `v1.0` estable. Mediante el `EngineRegistry` declarativo, futuras familias algorítmicas extensibles podrán incorporarse con limpieza heredando desde el primer día exactamente las mismas garantías de validación, costos y probabilidades a priori activos, poda automatizada `1-SE`, edición interactiva a nivel de nodo (`Manual Override Audit Trail`), persistencia `.tgproj` v2, exportación de reglas, MCP y auditoría MRM, sin sacrificar jamás la transparencia matemática.

## Metodología de trabajo

TreeGov se desarrolla con asistencia de IA bajo un flujo con disciplina MRM:

- Rigor metodológico: Diseñar, luego auditar el diseño, luego implementar, luego verificar, luego documentar. Nunca se codifica sin auditar el diseño primero.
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

TreeGov se desarrolla hoy con datasets públicos (German Credit, UCI) y sintéticos. Durante el desarrollo, la regla de privacidad es estricta: nunca se envían datos reales a API de IA de terceros. Solo se comparte código *open source*, documentación pública y datos sintéticos.

Cuando TreeGov se use en producción, el escenario es otro: el analista carga su propio CSV con datos reales en su escritorio, y el modelo se entrena y evalúa localmente. Los datos nunca salen del equipo del analista. TreeGov no tiene servidor remoto, ni autenticación remota, ni base de datos, ni conexión a internet en tiempo de ejecución. Junto a la GUI de escritorio (incluido el **Estudio de Cribado Univariado Masivo** autónomo para *credit scoring* sobre 1,000+ predictores), TreeGov incluye además un adaptador MCP local sobre `stdio` (`mcp_v3`, **42 herramientas**) para clientes LLM — estrictamente local sin red ni telemetría, confinado bajo `TREEGOV_MCP_ROOT` (por defecto `CWD`) con soporte para exportaciones y scoring CSV/Parquet/SQL/JSON/XML, y con protección anti-sobrescritura de archivos existentes.

Esta distinción tiene consecuencias que el proyecto asume explícitamente:

- Los registros DEBUG contienen información sensible. Cuando se entrena sobre datos reales, el registro anota la PD por nodo, distribuciones de hojas, nombres de columnas del CSV real, huella del modelo y rutas de archivo. El analista debe tratarlos como material confidencial.
- Los reportes HTML exportados contienen información sensible: tabla de ganancias, matriz de clasificación, conteos por segmento y PD por hoja. Compartir un reporte es compartir parte del modelo.
- La política de datos sensibles se trata como trabajo explícito. TreeGov implementó el bloque de auditoría de seguridad y privacidad en la Fase 3.7.a (`docs/security_audit.md`): retención y limpieza de registros, advertencias en la GUI y un documento dedicado al modelo de amenazas. La auditoría se amplió después (§0, §1.1 y §8) para cubrir las exportaciones de producción (SQL / Python / Markdown), los archivos CSV de Batch Scoring, los artefactos de proyecto `.tgproj` v2 y las copias al portapapeles (tablas TSV y gráficos diagnósticos PNG).

Resumen operativo: durante el desarrollo, cero datos reales en API de IA. En uso final, los datos quedan en el escritorio del analista, bajo su responsabilidad y las políticas de su institución.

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
- Extensibilidad declarativa, costos y probabilidades a priori activos y
  poda automatizada `1-SE` → `EngineRegistry` centraliza metadatos y
  capacidades de motores de caja blanca para futuras familias
  algorítmicas extensibles, mientras los costos de clasificación
  incorrecta activos, las probabilidades a priori de clase y la poda
  automatizada `1-SE` de Breiman operan de forma determinista sobre la
  misma tubería auditable.
- Edición interactiva a nivel de nodo y persistencia `.tgproj` v2 → el
  crecimiento por nodo, la selección de predictores y sustitutos, la
  definición manual de cortes y el reordenamiento de nodos hermanos
  registran cada intervención en el `Manual Override Audit Trail`
  inmutable, estampan huellas canónicas `<base_fp>-iN` con deshacer y
  rehacer reversibles, y persisten árboles completos serializados en
  archivos de proyecto `.tgproj` v2 con rehidratación en vivo de la caché
  de entrenamiento.
- Gobernanza estricta y validación transparente SR 11-7 → conforme a
  `DEC-78`, la GUI de escritorio y `ModelWizard` exponen estrictamente
  dos modos oficiales de gobernanza (`BANKING` y `RESEARCH`), mientras
  `classify_governance_mode` conserva la clasificación automática de
  fallo cerrado `CUSTOM` para scripts Python/MCP que relajen
  explícitamente invariantes prudenciales (exigiendo `apply_jeffreys=True`
  y `pd_floor >= 0.0005` bajo BCBS CRE 32.4 para `BANKING`, explícitamente
  separada de la PD contable PIT de IFRS 9). Tanto `ModelWizard` como el
  Estudio de Cribado Univariado Masivo soportan Holdout, K-Fold CV
  estratificado y el esquema exploratorio completo `scheme="none"` con
  advertencias MRM obligatorias (`UNVALIDATED — 100% Training`,
  `Evaluate OOS` bloqueado, `Load OOT` externo disponible). Aunque nació
  en riesgo de crédito, TreeGov puede utilizarse en dominios no bancarios
  (salud, biología, marketing y ciencias sociales) sin sacrificar el
  rigor MRM donde importa.

**Estado actual:** Fases 0–9.4 completadas (`v1.0.0rc10`, `943/943` pruebas aprobadas, `42` herramientas MCP).

---
*[Read in English](philosophy.md)*
