# Filosofía TreeGov

## La frase central

> «Python le da el motor. TreeGov le da el motor, el freno, el tablero, el cinturón de seguridad y el registro de mantenimiento. ¿Cuál prefiere para un modelo que va a ser auditado por el regulador?»

## ¿Por qué existe TreeGov?

Los analistas de riesgo de crédito, econometristas, actuarios y científicos de datos aplicados deberían poder dedicar su tiempo al **análisis estadístico, la interpretación económica y la defensa ante comités y reguladores**, no a programar infraestructura repetitiva ni a dejar el análisis estadístico en un segundo plano.

Una generación de profesionales cuantitativos confió en las estaciones visuales clásicas de árboles de decisión para explorar segmentos de manera interactiva y explicar modelos con claridad, pero esas herramientas fueron discontinuadas sin reemplazo. Las librerías de *scripting* de propósito general (`scikit-learn`, `statsmodels`, paquetes de R) ofrecen gran flexibilidad analítica, pero obligan al analista a programar manualmente el particionado, los diagnósticos y las pistas de auditoría, sin ofrecer gobernanza nativa de Gestión del Riesgo de Modelos (MRM). TreeGov llena ese vacío: restituye un entorno analítico visual, interactivo y de caja blanca con gobernanza regulatoria nativa (**SR 11-7**, **BCBS CRE 32.4**, **EBA/GL/2017/16**, **IFRS 9**), al tiempo que ofrece interfaces en Python y MCP local para los equipos que también requieren automatización *headless*.

## El diferenciador

La gobernanza no es un añadido incorporado al final del entrenamiento. Es el punto de partida:

- Configuración inmutable del modelo y huella SHA-256 = evidencia verificable y auditable.
- Registro transaccional de auditoría = trazabilidad regulatoria extremo a extremo.
- Matemática de caja blanca = fórmulas explícitas, citables y verificables a mano.
- Bloqueo de librerías de caja negra a nivel de intérprete = auditabilidad por diseño.

## Independencia Tecnológica

TreeGov es una reimplementación matemática moderna en **Clean Room** derivada exclusivamente de artículos académicos arbitrados (Kass, Biggs et al., Breiman et al., Loh & Shih) y de la metodología documentada de las estaciones visuales clásicas de árboles de decisión. Toda su lógica es de caja blanca, garantizando independencia algorítmica y máxima auditabilidad: sin implementaciones externas de *machine learning*, sin envoltorios opacos y con cada fórmula explícita y trazable a su fuente bibliográfica primaria (consulte `docs/design_decisions.md` §0.5).

## ¿A quién sirve?

- Analistas de riesgo de crédito y econometristas que desean dedicar su tiempo al análisis estadístico y a la segmentación de riesgo, no a programar infraestructura.
- Equipos de validación MRM que necesitan transparencia matemática completa y evidencia reproducible de auditoría.
- Supervisores bancarios y reguladores que exigen explicabilidad y auditabilidad en modelos de PD y clasificación.
- Actuarios, científicos de datos aplicados e investigadores de salud, biología, mercadotecnia y ciencias sociales que prefieren centrarse en la interpretación del modelo en lugar de escribir código auxiliar.

## Compromiso

TreeGov compite en transparencia, gobernanza y defendibilidad regulatoria. La precisión predictiva sigue siendo importante, pero nunca a costa de la explicabilidad y la auditabilidad. Si un equipo necesita potencia predictiva bruta de caja negra, debe recurrir a XGBoost. Si necesita un modelo que pueda comprenderse, cuestionarse y defenderse ante un regulador, elige TreeGov.

## Referencias regulatorias

- **Basilea (BCBS CRE 32.4):** pisos prudenciales IRB de PD ($\ge 0.05\%$ para exposiciones no soberanas).
- **EBA/GL/2017/16:** especificación, estimación y validación de parámetros PD/LGD.
- **IFRS 9 §5.5 / Apéndice A:** clasificación por etapas determinista y pérdida crediticia esperada simplificada a un periodo ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$). **Frontera metodológica:** en modo `BANKING`, la PD por hoja de TreeGov es una **probabilidad de incumplimiento estadística genérica a nivel de segmento** (tasa empírica de incumplimiento por segmento con suavizado bayesiano de Jeffreys y el piso prudencial BCBS CRE 32.4 para ordenamiento y segmentación IRB); **no** sustituye los modelos internos calibrados Through-the-Cycle (TTC) ni la PD contable Point-in-Time (PIT) sin piso exigida por IFRS 9. Asimismo, la calculadora ECL simplificada de un periodo actúa estrictamente como **estimador analítico de referencia y sensibilidad** para dimensionar el impacto económico de una segmentación; está diseñada para **complementar o alimentar** mediante reglas auditables el motor corporativo gobernado de pérdida crediticia esperada de cada entidad (curvas de PD a vida entera, ponderación de escenarios macroeconómicos y modelos internos de LGD, CCF y EAD), **nunca para reemplazarlo**.
- **SR 11-7 / OCC 2011-12:** Guía supervisora sobre Gestión del Riesgo de Modelos.

## Filosofía bimodal — Banca regulada vs. Investigación abierta

Los modos de gobernanza en TreeGov no son temas cosméticos; son contratos epistemológicos explícitos aplicados por el motor analítico y sellados en cada modelo, tabla y exportación. TreeGov opera estrictamente bajo **dos modos oficiales de gobernanza (`BANKING` y `RESEARCH`)**:

- **`BANKING` (Predeterminado Prudencial — Estación de trabajo de escritorio y capa programática):** Aplica suavizado bayesiano de Jeffreys y el piso prudencial BCBS CRE 32.4 para exposiciones no soberanas ($\ge 0.05\%$), exige categoría regulatoria y justificación escrita ($\ge 10$ caracteres) en cada intervención manual de ramas, habilita flujos exclusivos de banca como el motor ECL IFRS 9 simplificado y aplica coloreado de riesgo relativo a la raíz. El validador bancario obtiene garantía estructural de que ningún árbol sin suavizado ni piso prudencial se filtre silenciosamente a la gobernanza regulatoria.
- **`RESEARCH` (Modo Estadístico Puro — Estación de trabajo de escritorio y capa programática):** Emite probabilidades empíricas crudas ($k/n$) sin suavizado bayesiano ni piso prudencial, cambia las etiquetas de toda la estación de trabajo a terminología estadística neutra, suprime los semáforos crediticios y presenta encabezados uniformes neutros. Los investigadores de salud, biología, mercadotecnia y ciencias sociales trabajan directamente sobre frecuencias empíricas intactas sin jerga bancaria ni ajustes prudenciales.

En la práctica, este contrato explícito de dos modos previene los dos fallos clásicos de las herramientas analíticas duales: que un banco despliegue sin advertirlo un prototipo estadístico sin pisos prudenciales, o que un investigador reporte tasas suavizadas con Jeffreys y acotadas por piso como si fueran frecuencias empíricas puras.

## El cribado univariado como puente auditable y extensibilidad algorítmica futura

En el *credit scoring* institucional, los árboles de decisión rara vez operan de forma aislada: los equipos de modelado criban rutinariamente cientos o miles de predictores candidatos para seleccionar variables monotónicas y económicamente interpretables antes de estimar una regresión logística regulatoria. El **Estudio de Cribado Univariado Masivo** de TreeGov convierte esa etapa previa en un puente gobernado y libre de fugas:

- **Cribado particionado y libre de fugas:** Cada predictor candidato se evalúa estrictamente sobre datos de entrenamiento bajo *holdout*, validación cruzada $K$-Fold libre de fugas con imputación por pliegue o modo exploratorio sin partición advertido (100% entrenamiento), con guardas MRM de clase mayoritaria ($> 50\%$) y clase modal, además de indicadores deterministas de monotonicidad.
- **Exportaciones transparentes para regresión logística (cero `WOE`/`IV`):** Los predictores seleccionados exportan variables deterministas ajustadas únicamente en entrenamiento mediante prefijos estandarizados — `pd`, `node`, `bin` y $\text{logit}(p) = \ln\left(\frac{p}{1 - p}\right)$ acotado con prefijo `logit_pd` (por ejemplo, `pd_edad`, `node_edad`, `bin_edad`, `logit_pd_edad`) — junto con tablas consolidadas de tramos y ANSI SQL unificado (`CASE WHEN` con valores por defecto `COALESCE` de entrenamiento), evitando transformaciones `WOE`/`IV` opacas que oculten inestabilidad en colas o tramos sin eventos y sin piso.
- **Promoción en un clic con procedencia inmutable:** Cualquier árbol univariado preseleccionado puede promoverse a una pestaña independiente de la estación de trabajo portando procedencia univariada inmutable en resumen diagnóstico, tablas de ganancias y riesgo, reglas y exportaciones.

La misma disciplina Clean Room — fórmulas explícitas trazadas a literatura arbitrada, especificaciones inmutables de modelo, arquitectura declarativa de motores de caja blanca, separación estricta entre cálculo analítico y presentación, y bloqueo de cajas negras a nivel de intérprete — prepara a TreeGov para evolucionar con orden más allá de la versión `v1.0` estable. Futuras familias algorítmicas extensibles podrán incorporarse con limpieza heredando desde el primer día exactamente las mismas garantías de validación, costes y probabilidades a priori activos, poda coste-complejidad automatizada bajo la regla de un error estándar de Breiman (1-SE, Breiman et al., 1984), edición interactiva por nodo con bitácora de auditoría, persistencia reproducible en archivos `.tgproj`, exportación de reglas, integración MCP local y gobernanza MRM, sin sacrificar jamás la transparencia matemática.

## Metodología de trabajo

TreeGov se desarrolla con asistencia de IA bajo un flujo gobernado por disciplina MRM:

- **Rigor metodológico:** Diseñar, auditar el diseño, implementar, verificar empíricamente y documentar. Nunca se escribe código sin auditar el diseño primero.
- **Bloques cortos con compuertas claras de verificación:** El trabajo se agrupa en subfases coherentes y la suite completa de pruebas se ejecuta al cerrar cada bloque, manteniendo la verificación empírica como un punto de control claro e innegociable.
- **Verificación empírica por encima de la confianza ciega:** Un asistente de IA puede reportar éxito sin haber comprobado cada detalle. Por ello, todo cambio aceptado exige una suite de verificación aprobada, un estado limpio del repositorio y una inspección coherente de las diferencias.
- **Alcance supervisado por humanos:** Ningún agente autónomo se ejecuta sin supervisión durante horas o días. Cada cambio afecta invariantes estructurales y estadísticos (como la paridad entre clasificación binaria y multiclase o la integridad del árbol) y es auditado por un modelador humano. Los agentes autónomos prolongados pertenecen a prototipos de bajo riesgo, no a modelos auditables por un regulador.
- **Documentación de cierre obligatoria:** Cada subfase concluye con la actualización sincronizada de la documentación de estado, metodología y bitácora de auditoría; nada se aplaza.

## Disciplina MRM en el Desarrollo de Software

TreeGov no es solo una herramienta que *implementa* MRM; el software en sí mismo se *construye* bajo la misma disciplina MRM:

- **Diseño antes que Código:** Cada fase exige una auditoría formal del diseño antes de escribir una sola línea de código. El documento de diseño es la fuente de verdad.
- **Humano en el Circuito:** Ningún agente autónomo opera sin supervisión humana. Cada decisión arquitectónica, transición de estado y valor numérico por defecto es revisado, cuestionado y aprobado explícitamente por el modelador humano.
- **Verificación Adversarial:** La salida de la IA se trata como falible. La IA actúa como co-auditor para desafiar supuestos, pero la verificación empírica (suites automatizadas de pruebas, oráculos matemáticos calculados a mano y comprobaciones en entornos aislados) es siempre el árbitro final.
- **Trazabilidad Inmutable:** Cada versión, cambio en un valor por defecto y remediación de defectos se documenta con su justificación, impacto numérico y cita regulatoria antes de ser aceptado.

## Desarrollo vs uso final: dos regímenes de datos distintos

TreeGov se desarrolla exclusivamente con conjuntos de datos públicos (German Credit, UCI) y datos sintéticos. Durante el desarrollo, la frontera de privacidad es absoluta: jamás se envían datos reales a API de IA de terceros. Solo se comparte código *open source*, documentación pública y datos sintéticos.

En uso final, el régimen analítico es estrictamente local, con una distinción explícita entre la ejecución sin conexión y la integración de agentes IA por MCP:

- **Estación de trabajo de escritorio (`treegov-gui`) y API Python (`from treegov import Session`):** Ejecución 100% local y sin conexión, con cero telemetría y cero tráfico de red externo: los datos de cartera jamás salen del equipo del analista. TreeGov no tiene servidor remoto, ni autenticación remota, ni base de datos externa.
- **Servidor MCP local (`treegov-mcp`, `treegov/mcp/`, 45 herramientas):** El proceso del servidor se ejecuta estrictamente en local sobre `stdio` sin acceso saliente a red, confinado bajo `TREEGOV_MCP_ROOT` (por defecto el directorio de trabajo actual) en flujos CSV, Parquet, SQL, JSON y XML, emitiendo respuestas compactas de estado de sesión (sin arreglos crudos de índices de fila para carteras de más de 500,000 filas) y con protección contra la sobrescritura de archivos existentes. Sin embargo, las respuestas de herramientas devueltas a un cliente MCP (nombres de columnas, métricas, reglas o filas de muestra de `get_data_preview` y `get_node_cases`) ingresan al contexto del modelo LLM configurado en dicho cliente. En instituciones bancarias reguladas, habilitar agentes de IA y elegir entre modelos locales (*on-premise*) frente a modelos corporativos autorizados queda regido estrictamente por las políticas de Tecnología y Seguridad de la Información de cada entidad.

Este régimen local conlleva responsabilidades prácticas que el proyecto asume de forma explícita:

- Los registros `DEBUG` contienen información confidencial de la cartera (estimaciones de PD por nodo, distribuciones de hojas, nombres reales de columnas, huella del modelo y rutas locales de archivo) y deben tratarse como material institucional reservado.
- Los informes HTML exportados contienen resultados sensibles del modelo (tablas de ganancias, matrices de clasificación, conteos por segmento y estimaciones de PD por hoja); compartir un informe equivale a compartir parte del modelo.
- El tratamiento de datos sensibles se aborda como trabajo explícito de ingeniería: TreeGov mantiene una auditoría dedicada de seguridad y privacidad (`docs/security_audit.md`) que abarca retención y limpieza de registros, advertencias en la interfaz, exportaciones productivas de reglas (SQL, Python, Markdown), archivos CSV de puntuación por lotes, archivos de proyecto `.tgproj` y copias al portapapeles (tablas TSV y gráficos diagnósticos PNG).

Resumen operativo: durante el desarrollo, cero datos reales en API de IA externas. En uso final, la Estación de trabajo de escritorio y la API Python se ejecutan estrictamente sin conexión en el equipo del analista, mientras que cualquier flujo con agentes de IA mediante MCP se rige estrictamente por las políticas de Tecnología y Seguridad de la Información de la institución.

Nota sobre estabilidad poblacional: aunque el entrenamiento puede aplicar filtros poblacionales estrictos (por ejemplo, excluir observaciones indeterminadas o sin desempeño), el monitoreo de estabilidad (`PSI`/`CSI`) puede y debe evaluarse sobre la población total de admisión para capturar la deriva real de distribución.

## Cómo se refleja esto en el diseño

Esta filosofía no es abstracta: se traduce en garantías concretas y auditables en toda la plataforma:

- **Arquitectura de sala limpia:** El paquete canónico `treegov` desacopla estrictamente el motor analítico (`treegov/core/`), la interfaz de escritorio (`treegov/gui/`) y el servidor MCP local (`treegov/mcp/`), con verificación continua mediante controles arquitectónicos automatizados. El motor analítico tiene cero acoplamiento gráfico y la interfaz de escritorio no contiene lógica estadística.
- **Matemática de caja blanca:** Cada fórmula estadística está escrita explícitamente y citada a su publicación primaria (Kass 1980, Breiman et al. 1984, Loh & Shih 1997, Cochran 1954, Kish 1965, Chan, Golub & LeVeque 1983, Hosmer, Lemeshow & Sturdivant 2013). Una salvaguarda a nivel de intérprete bloquea `12` librerías externas de *machine learning* de caja negra (`sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`) en todos los paquetes y puntos de entrada.
- **Gobernanza nativa:** Las configuraciones del modelo son inmutables una vez selladas; una huella criptográfica SHA-256 identifica de forma única cada modelo; y el registro transaccional de auditoría documenta cada paso del modelado.
- **Extensibilidad declarativa, costes/priors activos y poda automatizada 1-SE:** Una arquitectura declarativa de motores de caja blanca prepara la plataforma para futuras familias algorítmicas extensibles, mientras los costes de clasificación errónea activos, las probabilidades a priori de clase y la poda coste-complejidad automatizada bajo la regla de un error estándar de Breiman (1-SE, Breiman et al., 1984) operan de forma determinista sobre la misma tubería auditable.
- **Edición interactiva por nodo y archivos de proyecto `.tgproj` reproducibles:** El crecimiento por nodo, la selección de predictores y subrogados, la definición manual de cortes y el reordenamiento de nodos hijos registran cada intervención en una bitácora inmutable de auditoría, actualizan de forma determinista la huella SHA-256 con deshacer y rehacer reversibles, y guardan árboles completos, reglas e imputaciones en archivos de proyecto `.tgproj` para reabrir proyectos guardados y continuar editando sin necesidad de reentrenar.
- **Gobernanza estricta en dos modos y validación transparente SR 11-7:** TreeGov opera bajo dos modos oficiales de gobernanza (`BANKING` y `RESEARCH`), aplicando suavizado bayesiano de Jeffreys y el piso prudencial BCBS CRE 32.4 de $\ge 0.05\%$ en `BANKING` (explícitamente separado de la PD contable PIT de IFRS 9) y frecuencias empíricas crudas en `RESEARCH`. Tanto la estación principal como el Estudio de Cribado Univariado Masivo admiten *holdout*, validación cruzada $K$-Fold estratificada y modo exploratorio sin partición (100% entrenamiento) con advertencias MRM permanentes y no descartables. Nacido en riesgo de crédito, TreeGov se extiende con naturalidad a salud, biología, mercadotecnia y ciencias sociales sin sacrificar jamás el rigor MRM donde rige la regulación.

**Estado actual:** Fases 0–9.4 completadas (`v1.0.0rc11`, `952/952` pruebas aprobadas, `45` herramientas MCP, paquete canónico `treegov/`).

---
*[Read in English](philosophy.md)*
