# Filosofía TreeGov

## La frase central

> «Python le da el motor. TreeGov le da el motor, el freno, el tablero, el cinturón de seguridad y el registro de mantenimiento. ¿Cuál prefiere para un modelo que va a ser auditado por el regulador?»

## ¿Por qué existe TreeGov?

Los analistas de riesgo de crédito, econometristas, actuarios, bioestadísticos, estadísticos aplicados, científicos de datos aplicados, investigadores y validadores independientes de Gestión del Riesgo de Modelos (MRM) deberían dedicar su tiempo a la **inferencia estadística, la segmentación de riesgo, la interpretación económica y la defensa ante comités y reguladores**, no a programar infraestructura repetitiva ni a dejar el modelado estadístico en un segundo plano.

Una generación de especialistas cuantitativos confió en las estaciones visuales clásicas de árboles de decisión para explorar segmentos de manera interactiva y explicar modelos con claridad ante comités de riesgo y pares científicos, pero esas herramientas fueron discontinuadas sin reemplazo. Las suites corporativas propietarias cerradas restringen la transparencia metodológica, mientras que las librerías de programación estadística de propósito general (`scikit-learn`, `statsmodels`, paquetes de R) obligan al analista a programar manualmente el particionado, los diagnósticos y las pistas de auditoría sin gobernanza MRM nativa. TreeGov llena ese vacío: restituye un entorno analítico visual, interactivo y de caja blanca con gobernanza regulatoria nativa (**SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, **EBA/GL/2017/16**, **IFRS 9**), acompañado de interfaces opcionales en Python y MCP local para flujos automatizados.

## El diferenciador

El valor diferencial definitorio de TreeGov es que no se limita a reimplementar estadística clásica arbitrada (`26` referencias académicas primarias): integra `4` estándares regulatorios internacionales (**SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, **EBA/GL/2017/16** e **IFRS 9**) directamente en las estimaciones matemáticas, los controles de gobernanza y la bitácora de auditoría desde el diseño, tendiendo un puente entre la estadística académica de caja blanca y las exigencias de la banca y los burós de crédito regulados. La gobernanza no es un añadido incorporado al final del entrenamiento: es el punto de partida:

- **Especificación inmutable del modelo y huella SHA-256:** evidencia verificable y reproducible sobre hiperparámetros, filtros poblacionales, modo de gobernanza e intervenciones manuales.
- **Registro transaccional de auditoría:** trazabilidad de extremo a extremo de cada paso analítico.
- **Matemática de caja blanca con estándares regulatorios integrados:** fórmulas explícitas, arbitradas y verificables a mano unificadas nativamente con controles prudenciales MRM.
- **Exclusión de librerías de caja negra a nivel de intérprete:** transparencia matemática impuesta por diseño.

## Independencia tecnológica

TreeGov es una reimplementación matemática moderna en **Clean Room** derivada exclusivamente de literatura académica arbitrada (`26` referencias primarias, entre ellas Kass, 1980; Biggs et al., 1991; Breiman et al., 1984; Loh & Shih, 1997) y de la metodología documentada de las estaciones visuales clásicas de árboles de decisión, enriquecida nativamente desde el diseño con `4` estándares regulatorios internacionales (**SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, **EBA/GL/2017/16** e **IFRS 9**). Toda su lógica estadística es de caja blanca, garantizando independencia algorítmica y máxima auditabilidad: sin envoltorios externos de *machine learning*, sin heurísticas opacas y con cada fórmula y control prudencial explícito y trazable a su fuente académica o regulatoria primaria (`docs/design_decisions.md` §0.5).

## ¿A quién sirve y qué disciplinas abarca?

**Concebido para la banca, construido para múltiples disciplinas.** Aunque TreeGov nació para el riesgo de crédito regulado, **no es exclusivo de la banca**. Sirve a analistas de riesgo de crédito, econometristas, actuarios, bioestadísticos, estadísticos aplicados, científicos de datos aplicados, investigadores y validadores independientes de MRM en seis disciplinas aplicadas:

1. **Banca, burós de crédito, riesgo de crédito y seguros (`BANKING`):** *credit scoring*, desarrollo de puntajes de buró, originación, cobranza, fijación de precios basada en riesgo, segmentación actuarial de siniestralidad y pérdidas, detección de fraude y validación independiente MRM.
2. **Salud, bioestadística y epidemiología (`RESEARCH`):** estratificación clínica de pacientes, diagnóstico multiclase, pronóstico, factores de riesgo epidemiológico y triaje interpretable.
3. **Economía aplicada, ciencias sociales y encuestas complejas (`RESEARCH`):** estudios socioeconómicos, demografía, política pública y análisis de encuestas con factores de expansión (Kish / Heeringa).
4. **Mercadotecnia e investigación de mercados (`RESEARCH`):** segmentación de clientes, propensión de compra, modelado de abandono y retención, y perfilamiento de respuesta.
5. **Biología, agronomía, ecología e ingeniería de calidad industrial (`RESEARCH`):** clasificación biológica y taxonómica multiclase, análisis experimental, diagnóstico de fallas y control estadístico de procesos.
6. **Academia y enseñanza de la estadística (`RESEARCH`):** docencia de la metodología clásica de árboles de decisión (Kass, Breiman et al., Loh & Shih) con fórmulas transparentes y verificables a mano.

## Compromiso

TreeGov compite en transparencia estadística, rigor metodológico y defendibilidad regulatoria. La precisión predictiva sigue siendo importante, pero nunca a costa de la explicabilidad y la auditabilidad. Si un equipo necesita potencia predictiva bruta de caja negra, debe recurrir a XGBoost o LightGBM. Si necesita un árbol de decisión que pueda comprenderse, cuestionarse, reproducirse y defenderse ante un comité de riesgo, un revisor por pares o un supervisor bancario, elige TreeGov.

## Referencias regulatorias

- **SR 11-7 / OCC 2011-12:** Guía supervisora sobre Gestión del Riesgo de Modelos (solidez conceptual, análisis de resultados, monitoreo continuo y documentación inmutable de gobernanza).
- **Basilea (BCBS CRE 32.4):** Pisos prudenciales IRB de PD ($\ge 0.05\%$ para exposiciones no soberanas).
- **EBA/GL/2017/16:** Directrices sobre especificación, estimación y validación de parámetros PD/LGD.
- **IFRS 9 §5.5 / Apéndice A:** Clasificación determinista por etapas y calculadora ECL de referencia a un periodo ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$) en modo `BANKING`. La PD estadística por segmento de TreeGov (con suavizado de Jeffreys y piso BCBS) es distinta de los modelos internos calibrados TTC o PIT sin piso de la entidad, y su calculadora ECL simplificada actúa estrictamente como referencia analítica de sensibilidad para complementar o alimentar — nunca reemplazar — el motor corporativo gobernado de pérdida esperada.

## Filosofía bimodal: banca regulada frente a investigación abierta

Los modos de gobernanza en TreeGov no son temas cosméticos; son contratos epistemológicos explícitos aplicados por el motor analítico y sellados criptográficamente en cada modelo, tabla y exportación en las seis disciplinas aplicadas:

- **`BANKING` (Predeterminado prudencial — Banca, burós de crédito, riesgo de crédito y seguros):** Aplica suavizado bayesiano de Jeffreys y el piso prudencial BCBS CRE 32.4 para exposiciones no soberanas ($\ge 0.05\%$), exige categoría regulatoria y justificación escrita ($\ge 10$ caracteres) en cada intervención manual de ramas, habilita flujos de referencia bancarios como el ECL IFRS 9 a un periodo y aplica coloreado de riesgo relativo a la raíz. El validador obtiene garantía estructural de que ningún árbol sin suavizado ni piso prudencial se filtre silenciosamente en la gobernanza crediticia regulada.
- **`RESEARCH` (Modo estadístico puro — Salud, economía, mercadotecnia, biología, ingeniería y academia):** Emite probabilidades empíricas crudas ($k/n$) sin suavizado bayesiano ni piso prudencial, cambia las etiquetas de la estación de trabajo a terminología estadística neutra, suprime los semáforos crediticios y presenta encabezados uniformes neutros. Los investigadores trabajan directamente sobre frecuencias empíricas intactas sin jerga bancaria ni ajustes prudenciales.

Este contrato explícito de dos modos previene los dos fallos clásicos de las herramientas analíticas duales: que una entidad financiera despliegue sin advertirlo un prototipo estadístico sin pisos prudenciales, o que un investigador reporte tasas suavizadas con Jeffreys y acotadas por piso como si fueran frecuencias empíricas puras.

## El cribado univariado como puente auditable

En el *credit scoring* institucional y la econometría aplicada, los árboles de decisión rara vez operan de forma aislada: los equipos de modelado criban rutinariamente cientos o miles de predictores candidatos para seleccionar variables monotónicas y económicamente interpretables antes de estimar una regresión logística regulatoria o un modelo lineal generalizado. El **Estudio de Cribado Univariado Masivo** de TreeGov convierte esa etapa previa en un puente gobernado y libre de fugas:

- **Cribado particionado y libre de fugas:** Cada predictor candidato se evalúa estrictamente sobre datos de entrenamiento bajo *holdout*, validación cruzada $K$-Fold libre de fugas con imputación por pliegue o modo exploratorio sin partición advertido (100% entrenamiento), con guardas MRM de clase mayoritaria ($> 50\%$) y clase modal, además de indicadores deterministas de monotonicidad.
- **Exportaciones transparentes para regresión logística (cero `WOE`/`IV`):** Los predictores seleccionados exportan variables deterministas ajustadas únicamente en entrenamiento mediante prefijos estandarizados — `pd`, `node`, `bin` y $\text{logit}(p) = \ln\left(\frac{p}{1 - p}\right)$ acotado con prefijo `logit_pd` (por ejemplo, `pd_edad`, `node_edad`, `bin_edad`, `logit_pd_edad`) — junto con tablas consolidadas de tramos y ANSI SQL unificado (`CASE WHEN` con valores por defecto `COALESCE` de entrenamiento), evitando cocientes `WOE`/`IV` opacos que oculten inestabilidad en colas o tramos sin eventos y sin piso.
- **Promoción en un clic con procedencia inmutable:** Cualquier árbol univariado preseleccionado puede promoverse a una pestaña independiente de la estación de trabajo portando procedencia univariada inmutable en resumen diagnóstico, tablas de ganancias, reglas y exportaciones.

La misma disciplina Clean Room — fórmulas arbitradas explícitas, especificaciones inmutables y bloqueo de cajas negras a nivel de intérprete — asegura que cualquier familia algorítmica de caja blanca que se incorpore después de `v1.0` herede las mismas garantías de validación, costes y probabilidades a priori activos, poda 1-SE de Breiman, edición interactiva por nodo y gobernanza MRM.

## Disciplina MRM en la construcción de TreeGov

La ingeniería de software en TreeGov está subordinada a la confiabilidad estadística, pero la propia plataforma se construye bajo la misma disciplina MRM exigida a los modelos cuantitativos regulados:

- **Diseño antes que código:** Cada fase exige una auditoría formal de diseño metodológico y estructural antes de su implementación; la especificación es la fuente de verdad.
- **Humano en el circuito:** Ningún agente autónomo opera sin supervisión. Cada supuesto estadístico, valor numérico por defecto e invariante es revisado, cuestionado y aprobado por el modelador humano.
- **Verificación empírica y adversarial:** La asistencia de IA se trata como falible. Todo cambio aceptado requiere aprobar la suite completa de verificación frente a oráculos matemáticos calculados a mano y superar una inspección limpia de diferencias.
- **Trazabilidad inmutable:** Cada versión, ajuste de un valor por defecto y remediación de defectos se documenta con su justificación, impacto numérico y cita bibliográfica o regulatoria antes de ser aceptado.

## Desarrollo frente a uso final: dos regímenes de datos

TreeGov se desarrolla exclusivamente con conjuntos de datos públicos (como los referentes de UCI) y datos sintéticos; durante el desarrollo, jamás ingresan datos reales de carteras ni de pacientes a servicios externos de IA.

En uso final, el régimen analítico es estrictamente local, con una frontera clara entre la ejecución sin conexión y la integración opcional de agentes de IA por MCP:

- **Estación de trabajo de escritorio (`treegov-gui`) e interfaz Python (`from treegov import Session`):** Ejecución 100% local y sin conexión, con cero telemetría y cero tráfico de red externo: los datos jamás salen del equipo del analista.
- **Servidor MCP local opcional (`treegov-mcp`, 45 herramientas):** El servidor se ejecuta en local sin tráfico saliente de red, confinado al directorio de trabajo configurado (`TREEGOV_MCP_ROOT`) y con protección anti-sobrescritura. Sin embargo, las respuestas devueltas a un cliente MCP (nombres de columnas, métricas, reglas o filas de muestra) ingresan al contexto del modelo LLM configurado en dicho cliente. En instituciones reguladas, habilitar asistentes de IA y elegir entre modelos locales frente a modelos corporativos autorizados queda regido estrictamente por la política de Tecnología y Seguridad de la Información.

Las obligaciones prácticas de confidencialidad son explícitas: los registros `DEBUG`, los informes HTML exportados, los archivos de proyecto `.tgproj`, las exportaciones de reglas, las copias al portapapeles y los archivos CSV o Parquet de puntuación por lotes generados sobre carteras reales contienen información sensible del modelo y de los segmentos, y deben tratarse como material institucional confidencial. Los controles técnicos de privacidad y seguridad constan auditados en `docs/security_audit.md`.

*Nota sobre estabilidad poblacional:* aunque el entrenamiento puede aplicar filtros poblacionales estrictos (por ejemplo, excluir observaciones indeterminadas o sin desempeño), el monitoreo de estabilidad (`PSI`/`CSI`) puede y debe evaluarse sobre la población total de admisión para capturar la deriva real de distribución.

## Cómo se refleja esto en el diseño

Estos principios se traducen en cuatro garantías concretas y verificables:

- **Separación estricta entre cálculo e interfaz:** El cálculo matemático está completamente aislado de la estación visual y de los adaptadores programáticos, garantizando resultados numéricos idénticos en la Estación de trabajo de escritorio, en Python y en los flujos locales de MCP.
- **Matemática de caja blanca verificada con alineación regulatoria nativa:** Cada rutina estadística está citada a su publicación primaria (`26` referencias académicas, entre ellas Kass 1980, Breiman et al. 1984, Loh & Shih 1997, Cochran 1954, Kish 1965, Chan, Golub & LeVeque 1983, Hosmer, Lemeshow & Sturdivant 2013) y acoplada directamente con `4` estándares regulatorios internacionales (**SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, **EBA/GL/2017/16** e **IFRS 9**) dentro de las estimaciones, los controles de gobernanza y la bitácora de auditoría, mientras una salvaguarda a nivel de intérprete bloquea `12` librerías de *machine learning* de caja negra en toda la plataforma.
- **Gobernanza y reproducibilidad de extremo a extremo:** Especificaciones inmutables, huellas SHA-256, imputación exclusiva en entrenamiento, costes y probabilidades a priori activos, poda automatizada 1-SE de Breiman, edición reversible por nodo con bitácoras de intervención manual y persistencia `.tgproj` preservan la reproducibilidad completa sin necesidad de reentrenar.
- **Validación bimodal explícita:** Los contratos estrictos `BANKING` frente a `RESEARCH`, el particionado *holdout* y la validación cruzada $K$-Fold, junto con advertencias MRM no descartables en corridas exploratorias sin partición, garantizan inferencia rigurosa en banca, salud, economía, mercadotecnia, biología, ingeniería y academia.

**Estado actual:** Fases 0–9.4 completadas (`v1.0.0rc12`, `991/991` pruebas de verificación en `51` suites, `45` herramientas MCP, Manual de Usuario bilingüe de 15 secciones integrado).

---
*[Read in English](philosophy.md)*
