<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Marco-Rengel/treegov/main/docs/assets/treegov_banner_dark.jpg">
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Marco-Rengel/treegov/main/docs/assets/treegov_banner_light.jpg">
    <img src="https://raw.githubusercontent.com/Marco-Rengel/treegov/main/docs/assets/treegov_banner_light.jpg" alt="TreeGov — Risk Segmentation Workbench" width="760">
  </picture>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Versi%C3%B3n-v1.0.0rc12-0D47A1?style=flat-square" alt="Versión v1.0.0rc12">
  <a href="https://github.com/Marco-Rengel/treegov/blob/main/LICENSE"><img src="https://img.shields.io/badge/Licencia-Apache--2.0-2E7D32?style=flat-square" alt="Licencia Apache-2.0"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-37474F?style=flat-square" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Pruebas-991%2F991%20aprobadas-2E7D32?style=flat-square" alt="Pruebas 991/991 aprobadas">
  <img src="https://img.shields.io/badge/MCP-45%20herramientas-1565C0?style=flat-square" alt="MCP 45 herramientas">
  <img src="https://img.shields.io/badge/Arquitectura-Clean--Room%20White--Box-37474F?style=flat-square" alt="Arquitectura Clean-Room White-Box">
</p>

<p align="center">
  <a href="https://github.com/Marco-Rengel/treegov/blob/main/README.md">English</a> | <strong>Español</strong><br/>
  <a href="#resumen-ejecutivo">Resumen</a> ·
  <a href="#capacidades-analíticas-y-de-la-estación-de-trabajo">Capacidades</a> ·
  <a href="#fronteras-metodológicas-conocidas">Fronteras Metodológicas</a> ·
  <a href="#capa-mcp-local-45-herramientas">Arquitectura y MCP</a> ·
  <a href="#inicio-rápido">Inicio Rápido</a> ·
  <a href="#hitos-arquitectónicos">Hitos</a> ·
  <a href="#referencias-académicas">Referencias</a>
</p>

> **Gobernanza MRM Institucional, Privacidad Local frente a Agentes IA por MCP y Frontera Prudencial vs. IFRS 9 PIT.** TreeGov es una estación de trabajo analítica de caja blanca diseñada para alinearse con **SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4** y **EBA/GL/2017/16**. Como ocurre con cualquier software cuantitativo, el despliegue en producción regulada de los modelos construidos con TreeGov recae dentro del marco independiente de validación y gobierno de modelos de cada institución.
>
> - **Estación de trabajo de escritorio (`treegov-gui`) y API Python — Ejecución 100% local sin conexión:** TreeGov se desarrolla exclusivamente con conjuntos de datos públicos y datos sintéticos. En uso analítico, tanto la Estación de trabajo de escritorio como la API Python se ejecutan 100% en local y sin conexión, con cero telemetría y cero tráfico de red externo: los datos de cartera jamás salen del equipo del analista. Trate los registros `DEBUG`, los informes HTML o de resumen exportados, los archivos de proyecto `.tgproj` y los archivos CSV puntuados sobre carteras reales (que contienen estimaciones de PD por nodo, conteos por segmento, nombres reales de columnas y rutas de archivo) como material institucional confidencial.
> - **Servidor MCP local (`treegov-mcp`) y gobernanza de agentes IA:** El proceso del servidor MCP se ejecuta estrictamente en local sobre `stdio` sin acceso saliente a red, **pero** las respuestas de las herramientas devueltas a un cliente MCP (como nombres de columnas, métricas, reglas de decisión o filas de muestra de `get_data_preview` y `get_node_cases`) ingresan al contexto del modelo LLM configurado en dicho cliente. En instituciones bancarias reguladas, habilitar agentes de IA y elegir entre modelos locales (*on-premise*) frente a modelos corporativos autorizados queda regido estrictamente por las políticas de Tecnología y Seguridad de la Información de cada entidad.
> - **PD Estadística Genérica por Segmento, Piso Prudencial y No Sustitución del Motor ECL Institucional:** En modo `BANKING` (por defecto), TreeGov estima una **PD estadística genérica a nivel de segmento** (tasa empírica de incumplimiento por segmento con suavizado bayesiano de Jeffreys y el piso prudencial **BCBS CRE 32.4** de $\ge 0.05\%$ / 5 pbs para exposiciones no soberanas) destinada al ordenamiento IRB y la segmentación de riesgo; **no** sustituye los modelos internos calibrados Through-the-Cycle (TTC) ni Point-in-Time (PIT) exigidos por **IFRS 9 §5.5 / Apéndice A**. Asimismo, el motor ECL simplificado de un periodo ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$) actúa estrictamente como **estimador analítico de referencia y sensibilidad** para dimensionar el impacto económico de una segmentación; está diseñado para **complementar o alimentar** mediante reglas auditables el motor corporativo gobernado de pérdida crediticia esperada de cada entidad (curvas de PD a vida entera, escenarios macroeconómicos y modelos internos de LGD, CCF y EAD), **nunca para reemplazarlo**.

---

## Resumen ejecutivo

TreeGov es una estación de trabajo analítica *open source* de desarrollo **Clean Room** diseñada para que **los analistas de riesgo de crédito, econometristas, actuarios y científicos de datos aplicados no tengan que dedicar su tiempo a programar infraestructura y dejar el análisis estadístico en un segundo plano**. Las librerías de *scripting* de propósito general (`scikit-learn`, `statsmodels`, paquetes de R) obligan a escribir código repetitivo para particionar muestras, construir gráficos diagnósticos y exportar reglas, sin ofrecer gobernanza nativa de Gestión del Riesgo de Modelos (MRM); por su parte, las estaciones visuales clásicas de árboles de decisión fueron discontinuadas sin reemplazo. TreeGov restituye un entorno analítico visual, interactivo y de caja blanca con gobernanza regulatoria nativa (**SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, **EBA/GL/2017/16**, **IFRS 9**), al tiempo que ofrece interfaces en Python y MCP local para equipos que también requieren automatización *headless*.

La plataforma implementa cuatro motores de árboles de decisión de caja blanca — **CHAID** (clásico y **Exhaustive CHAID**), **C&RT** y **QUEST** — sobre una arquitectura declarativa y extensible preparada para incorporar futuras familias algorítmicas, donde cada fórmula estadística está escrita explícitamente en Python auditable y trazada a su publicación científica arbitrada (`26` referencias académicas y `4` estándares regulatorios). La gobernanza es explícita y nunca silenciosa: TreeGov opera bajo **dos modos oficiales de gobernanza — `BANKING` (predeterminado prudencial MRM / IFRS 9, que aplica suavizado bayesiano de Jeffreys y el piso prudencial de PD de BCBS CRE 32.4 de $\ge 0.05\%$ para exposiciones no soberanas) y `RESEARCH` (probabilidades empíricas crudas $k/n$ con terminología estadística neutra para salud, biología, mercadotecnia o ciencias sociales)** — sellados criptográficamente en la huella SHA-256 de cada modelo.

TreeGov integra el modelado automatizado con **construcción interactiva paso a paso desde el nodo raíz y edición estructural por nodo** — crecer un nivel o una rama completa, seleccionar predictores alternativos o subrogados, definir manualmente umbrales continuos o agrupaciones ordinales y nominales, reordenar nodos hijos y deshacer o rehacer ediciones de forma reversible, registrando cada intervención en una bitácora inmutable de auditoría. Los **archivos de proyecto `.tgproj`** reproducibles preservan la estructura completa de cada árbol, sus reglas de partición, las imputaciones de entrenamiento y el historial de auditoría para reabrir proyectos guardados y continuar editando sin necesidad de reentrenar. Asimismo, la plataforma incorpora crecimiento activo sensible a costes de clasificación errónea y probabilidades a priori, poda coste-complejidad automatizada bajo la regla de un error estándar de Breiman (1-SE, Breiman et al., 1984), **5 gráficos diagnósticos ejecutivos MRM** (Ganancias acumuladas, Curva KS, ROC/AUC y Gini, Tasa de respuesta y Lift, con copia individual en PNG y sincronización bidireccional Ganancias ↔ Mapa del Árbol), catálogo de algoritmos en 2 columnas, guía buscable de Referencias Académicas y Regulatorias con enlaces clicables y un **Estudio de Cribado Univariado Masivo** autónomo escalable a **1,000+ predictores candidatos** para *credit scoring* e ingeniería de variables en regresión logística.

---

## Filosofía

> *«Python le da el motor. TreeGov le da el motor, el freno, el tablero, el cinturón de seguridad y el registro de mantenimiento. ¿Cuál prefiere para un modelo que va a ser auditado por el regulador?»*

TreeGov parte de dos convicciones. Primero, los especialistas cuantitativos deben dedicar su criterio a la inferencia estadística, la segmentación de riesgo y la interpretación económica, no al mantenimiento de scripts repetitivos ni a la programación de reportes. Segundo, la gobernanza de modelos no es una capa de reporte añadida al final, sino un invariante arquitectónico tejido en cada cálculo. Mientras que las librerías de *scripting* ofrecen únicamente el motor analítico, TreeGov proporciona además el freno (controles MRM), el tablero (estación de trabajo visual interactiva), el cinturón de seguridad (auditabilidad matemática) y el registro de mantenimiento (bitácora inmutable). Para un modelo que será examinado por un validador interno o un supervisor bancario, la elección no es meramente técnica — es una decisión de gobernanza.

Más allá de incorporar controles MRM dentro de la herramienta, **el propio software se construye bajo disciplina MRM**: auditorías formales de diseño antes de escribir código, supervisión humana en el circuito, verificación adversarial frente a oráculos matemáticos calculados a mano y trazabilidad inmutable en cada versión. TreeGov es una reimplementación estricta en **Clean Room** derivada exclusivamente de literatura académica arbitrada (Kass, Biggs et al., Breiman et al., Loh & Shih) y de la metodología documentada de las estaciones visuales clásicas de árboles de decisión, garantizando independencia algorítmica y auditabilidad extremo a extremo (`docs/design_decisions.md` §0.5).

*Lea la filosofía completa del proyecto → [docs/philosophy.es.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.es.md) · [English](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.md)*

```mermaid
flowchart TB
    TG["<b>🌳 TreeGov</b><br/>Risk Segmentation Workbench<br/><i>por Marco Rengel</i>"]

    TG --> P["<b>🎯 Propósito</b><br/>Segmentación de riesgo y<br/>Cribado Univariado<br/>Gobernanza MRM/IFRS 9"]
    TG --> M["<b>🧮 Motores</b><br/>CHAID · Exhaustive CHAID<br/>C&RT · QUEST<br/>Caja blanca + citas"]
    TG --> G["<b>🔒 Gobernanza</b><br/>Configuración inmutable<br/>Huella SHA-256<br/>Bitácora de auditoría"]
    TG --> S["<b>🛠️ Stack</b><br/>Python 3.11+ · PySide6<br/>numpy · pandas · scipy<br/>Apache 2.0"]

    P --> ARQ["<b>🏗️ Arquitectura</b><br/>Sala limpia estricta"]
    M --> ARQ
    G --> ARQ
    S --> ARQ

    ARQ --> BE["<b>treegov.core</b><br/>Capa analítica<br/>cero acoplamiento GUI"]
    ARQ --> FE["<b>treegov.gui</b><br/>Capa de presentación<br/>cero matemática analítica"]
    ARQ --> MC["<b>treegov.mcp</b><br/>Capa MCP<br/>headless, cero GUI"]

    BE -.->|Session| FE
    BE -.->|Session| MC

    ARQ --> ST["<b>📊 Estado actual</b><br/>✅ Fases 0 → 9.4 Completadas<br/>📦 v1.0.0rc12 (release candidate)<br/>🧪 991/991 aprobadas · 47 iconos SVG + marca · 45 herramientas MCP · EN=1,643 == ES=1,643<br/>📅 29 dic 2026"]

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
- **Las decisiones:** los invariantes arquitectónicos, valores por defecto numéricos y compromisos metodológicos constan de forma transparente en [docs/design_decisions.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/design_decisions.md).
- **El modelo:** cada árbol entrenado o intervenido manualmente porta una huella criptográfica SHA-256 inmutable (actualizada de forma determinista ante cada intervención manual) y un sello inmutable de gobernanza.
- **La evidencia:** el registro transaccional de auditoría documenta cada paso del modelado, respaldado por **`991` pruebas automatizadas de verificación** (`49` suites) ancladas a oráculos matemáticos verificados a mano y `6` conjuntos de datos públicos de UCI.

### ¿Por qué TreeGov?

| Si su equipo necesita... | Utilice... |
|---|---|
| Decenas o cientos de algoritmos de *machine learning* exploratorio | scikit-learn |
| Redes neuronales profundas (*deep learning*) | PyTorch o TensorFlow |
| *Gradient boosting* de caja negra | XGBoost o LightGBM |
| **Árboles auditables con gobernanza MRM nativa** | **TreeGov** |

---

## Principios de diseño

1. **Separación estricta de capas en sala limpia:** El paquete canónico `treegov` desacopla estrictamente el motor analítico (`treegov/core/`), la interfaz de escritorio (`treegov/gui/`) y el servidor MCP *headless* (`treegov/mcp/`), con verificación continua mediante controles arquitectónicos automatizados. Todo cálculo estadístico reside exclusivamente en el motor analítico sin acoplamiento gráfico, garantizando resultados numéricos idénticos tanto desde la estación visual como desde Python o MCP.
2. **Caja blanca impuesta en intérprete y estabilidad numérica explícita:** Una salvaguarda a nivel de intérprete impide importar `12` librerías externas de *machine learning* de caja negra en cualquier módulo o punto de entrada de la plataforma. Las rutinas numéricas centrales priorizan estabilidad documentada: estimación de varianza centrada (Chan, Golub & LeVeque 1983), raíces cuadráticas estables de Citardauq para cortes discriminantes QDA en QUEST (Press et al. 2007), varianza ponderada de confiabilidad invariante a escala (Kish 1965), ajuste de Bonferroni en espacio logarítmico libre de desbordamiento, partición estratificada exacta de Hamilton-Hare ($Q_j=N_j \cdot p_{\text{train}}$) y prueba Hosmer-Lemeshow fuera de muestra que preserva empates (*tie-preserving*) e invariante al orden de filas ($\text{df} = G_{\text{eff}}$, piso numérico $\varepsilon = 10^{-6}$).
3. **Gobernanza MRM nativa y disciplina anti-fugas:** Las especificaciones del modelo son inmutables una vez selladas y quedan registradas en una huella criptográfica SHA-256 que abarca hiperparámetros, filtros poblacionales, modo de gobernanza e intervenciones manuales. La imputación de valores faltantes se ajusta estrictamente sobre la muestra de entrenamiento (media o mediana para variables continuas; moda determinista de entrenamiento para todos los predictores ordinales y nominales, con rechazo inmediato de valores no finitos). TreeGov aplica un contrato estricto de gobernanza en dos modos (`BANKING` y `RESEARCH`), sellado criptográficamente en cada modelo y exportación. El modo exploratorio sin partición (100% entrenamiento) muestra advertencias MRM permanentes y no descartables, y cada edición estructural interactiva queda registrada en una bitácora inmutable de auditoría con sellos temporales ISO-8601 UTC, justificación regulatoria obligatoria en `BANKING` y deshacer/rehacer reversible por instantáneas.

---

## Capacidades analíticas y de la estación de trabajo

| Capacidad | Referencia | Anclaje regulatorio | Características clave |
|---|---|---|---|
| **Registro Extensible de Motores de Caja Blanca** | — | SR 11-7 | Arquitectura declarativa que expone capacidades y parámetros tipados para **CHAID**, **Exhaustive CHAID**, **C&RT** y **QUEST** (preparada para incorporar futuras familias algorítmicas con limpieza), con descubrimiento automático en la Estación de trabajo de escritorio, el asistente de modelado en 5 pasos, los paneles de opciones avanzadas, la API Python y las herramientas MCP |
| **CHAID (Clásico y Exhaustive)** | Kass (1980 §3.4); Biggs, de Ville & Suen (1991); Cochran (1954); Agresti (2013); Chan, Golub & LeVeque (1983) | — | Prueba $\chi^2$ de Pearson y razón de verosimilitud $G^2$, fusión iterativa de categorías con re-partición opcional de grupos fusionados, ajuste de Bonferroni configurable en espacio logarítmico (con advertencia MRM al desactivarlo), fusión binaria exhaustiva elegible según Cochran, controles de tamaño mínimo de nodo padre e hijo, soporte multiclase ($K \ge 2$), discretización continua por 10 cuantiles $(a, b]$ e intervalos personalizados (hasta 100 cortes) |
| **C&RT** | Breiman et al. (1984 §4.3.2–§4.3.3, §4.4, §5.3); Chan, Golub & LeVeque (1983) | — | Criterios **Gini**, **Twoing** y **Ordered Twoing** (respetando el orden ascendente natural de las clases) numéricamente estables, crecimiento con Gini generalizado y probabilidades a priori, particiones sustitutas (*surrogate splits*) persistentes con **concordancia ponderada invariante a escala $\lambda_w$**, controles de tamaño mínimo de nodo padre e hijo y soporte multiclase ($K \ge 2$) |
| **QUEST** | Loh & Shih (1997); Breiman et al. (1984 §4.4); Kish (1965); Press et al. (2007) | — | Selección insesgada de predictores en Etapa 1 (ANOVA $F$, Brown-Forsythe, Levene y $\chi^2$ de Pearson), varianza ponderada de confiabilidad de Kish invariante a escala, raíces cuadráticas estables de Citardauq con desplazamiento log-odds QDA sensible a costes y probabilidades a priori ($K = 2$), y barrido híbrido de Gini sensible a costes y probabilidades a priori para multiclase ($K > 2$) |
| **Costes Activos, Probabilidades a Priori y Priors Alterados** | Breiman et al. (1984 §4.4) | SR 11-7 | Matriz activa $K \times K$ de costes de clasificación errónea, probabilidades a priori de clase (empíricas de entrenamiento, equiprobables o vector personalizado) y probabilidades a priori alteradas de Breiman que gobiernan crecimiento, poda y asignación terminal de mínimo coste esperado — **preservando estrictamente las estimaciones calibradas de PD por hoja** y el piso de Basilea, todo sellado en la huella SHA-256 |
| **Soporte Multiclase y Binario Arbitrario ($K \ge 2$)** | Hand & Till (2001) | — | Clasificación de extremo a extremo para $K \ge 2$, incluidos objetivos binarios no nulos de 2 clases arbitrarias (p. ej., `'Yes'`/`'No'`, `'no'`/`'yes'`, `1`/`2`) y objetivos multiclase de texto o no enteros, tabla de ganancias ordenada canónicamente, Gini multiclase y estadístico KS por pares, y matriz de clasificación dinámica $K \times K$ en la interfaz gráfica y reportes HTML |
| **Ponderación Muestral y Estratificación Ponderada** | Heeringa et al. (2010); Graham (1969) | SR 11-7 | Ponderación de observaciones propagada en criterios de partición, construcción del árbol, **concordancia ponderada de subrogados $\lambda_w$ invariante a escala**, **partición estratificada por masa ponderada** opcional en *holdout* y validación cruzada $K$-Fold (balanceo LPT con diagnóstico de deriva), métricas OOS/OOT, ganancias binarias ponderadas y monitoreo de estabilidad |
| **Filtros Poblacionales** | — | SR 11-7 | Exclusión opcional de observaciones indeterminadas, con historial insuficiente o sin desempeño previo al entrenamiento, trazada criptográficamente en la huella del modelo |
| **Estimador de Jeffreys y Piso Prudencial de PD** | Jeffreys (1946) | BCBS CRE 32.4 | Mitiga estimaciones de probabilidad nula en carteras de bajo incumplimiento; TreeGov opera estrictamente bajo dos modos oficiales de gobernanza — **`BANKING`** (suavizado bayesiano de Jeffreys y piso prudencial BCBS CRE 32.4 de $\ge 0.05\%$ para exposiciones no soberanas) y **`RESEARCH`** (frecuencias empíricas crudas $k/n$ con terminología estadística neutra) — sellados criptográficamente en la huella SHA-256 del modelo |
| **Partición Estratificada, Validación Cruzada $K$-Fold y Modo Exploratorio** | Kohavi (1995); Graham (1969) | SR 11-7 | *Holdout* estratificado exacto por conteo mediante cuotas de Hamilton-Hare ($Q_j=N_j \cdot p_{\text{train}}$) o estratificación ponderada LPT (con rechazo inmediato de objetivos faltantes), validación cruzada $K$-Fold estratificada y modo exploratorio sin partición (100% entrenamiento, con evaluación fuera de muestra bloqueada, validación externa OOT activa y advertencias MRM permanentes no descartables) |
| **Imputación Anti-Fugas y Consistencia de Tipos en CSV Grandes** | — | SR 11-7 / OCC 2011-12 | Estadísticos estimados estrictamente sobre entrenamiento (media o mediana para variables continuas; moda determinista de entrenamiento para todos los predictores ordinales y nominales, rechazando valores $\pm\infty$ de inmediato), carga determinista de lectura completa (`low_memory=False`) y normalización categórica consistente para carteras CSV de `> 100 MB`, propagados automáticamente como valores `COALESCE` en los exportadores productivos y en los archivos de proyecto `.tgproj` |
| **Crecimiento Interactivo, Edición por Nodo y Poda Automatizada 1-SE** | Breiman et al. (1984 §3.4.3, §11.5) | SR 11-7 / EBA | Edición interactiva completa a nivel de nodo — construcción interactiva paso a paso desde el nodo raíz, crecer un nivel o una rama específica, eliminar ramas o niveles, seleccionar predictores alternativos o subrogados, definir manualmente reglas de corte continuas, ordinales o nominales y reordenar nodos hijos — con deshacer/rehacer reversible por instantáneas, protección estricta de muestras de prueba y OOT, y bitácora inmutable de intervenciones manuales. Complementada con **poda coste-complejidad automatizada bajo la regla de un error estándar de Breiman (1-SE / $m$-SE, Breiman et al., 1984)** (bloqueada en modo exploratorio sin partición) y reversión explícita de poda |
| **Validación OOS / OOT** | Hanley & McNeil (1982); Hosmer & Lemeshow (1980); Hosmer, Lemeshow & Sturdivant (2013); Brier (1950); Massey (1951); Davis & Goadrich (2006) | Basilea; SR 11-7 | Diagnósticos de discriminación y calibración: $\text{Gini} = 2 \cdot \text{AUC} - 1$, $\text{KS} = \max \lvert \text{TPR} - \text{FPR} \rvert$, prueba Hosmer-Lemeshow que preserva empates (*tie-preserving*) e invariante al orden de filas ($\text{df} = G_{\text{eff}}$, $\varepsilon = 10^{-6}$), puntuación de Brier, ROC/AUC, PR-AUC, exactitud binaria ponderada, política configurable para categorías no vistas (`exclude`, `majority`, `error`) en validación *holdout* OOS, validación cruzada $K$-Fold y OOT, y evaluación OOT compatible con validación cruzada |
| **Monitoreo de Estabilidad (PSI / CSI / Caída de Gini)** | Siddiqi (2006) | Basilea / EBA | Índice de Estabilidad Poblacional (`PSI`) por hoja e Índice de Estabilidad de Características (`CSI`) por predictor con guarda de suavizado validada, intervalos semiabiertos $(a, b]$, categoría explícita para valores faltantes, detección de deriva en variables constantes y guarda de caída de Gini indeterminada cuando el Gini de entrenamiento no es positivo |
| **Validación con Conjuntos de Datos UCI** | UCI ML Repository | SR 11-7 | Suite reproducible anclada a `6` conjuntos de datos públicos UCI (`German Credit`, `Car Evaluation`, `Balance Scale`, `Breast Cancer WDBC`, `Iris`, `Blood Transfusion`) y oráculos estadísticos verificados a mano |
| **Estudio de Cribado Univariado Masivo** | — | SR 11-7 | Espacio de trabajo maestro-detalle autónomo escalable a **1,000+ predictores candidatos**, organizado en dos pestañas de configuración (`Variables` y `Parámetros`, con porcentaje *holdout* y pliegues de validación cruzada configurables) y dos pestañas de inspección (`Tramos / Hojas` y `Vista previa de regla`), con validación cruzada $K$-Fold libre de fugas con imputación por pliegue, *holdout* o modo exploratorio advertido, aislamiento paramétrico entre motores, guardas MRM binarias y multiclase, ejecución en segundo plano con cancelación, promoción en un clic a la estación principal con trazabilidad univariada y exportaciones ajustadas solo en entrenamiento para regresión logística (prefijos `pd`, `node`, `bin` y $\text{logit}(p)$ con prefijo `logit_pd` — por ejemplo `pd_edad`, `logit_pd_edad` — excluyendo `WOE`/`IV`) hacia CSV anti-fórmulas, Parquet, tabla consolidada de tramos, reglas masivas y ANSI SQL unificado |
| **Exportaciones Productivas Gobernadas** | — | SR 11-7 / EBA | **6 formatos auditables de reglas** (`SQL CASE WHEN`, `SQL Selecting Cases`, `SQL Assigning Values`, `Python`, `Decision IF...THEN` y `Markdown`) con cascadas opcionales de subrogados persistentes, etiquetas legibles, valores `COALESCE` de entrenamiento, políticas explícitas para categorías no vistas (`exclude`, `majority`, `error`), paridad numérica verificada entre SQL (SQLite), Python y puntuación interna, exportaciones estructuradas de modelos en JSON y XML con metadatos completos de gobernanza e informes HTML5 sin scripts |
| **Estación de trabajo de escritorio (PySide6)** | — | SR 11-7 | **Archivos de proyecto `.tgproj`** reproducibles (reabrir proyectos guardados y continuar editando sin necesidad de reentrenar), asistente guiado de modelado en 5 pasos con catálogo de algoritmos en 2 columnas y gobernanza estricta en 2 modos (`BANKING` / `RESEARCH`), paneles dinámicos de parámetros por motor, lienzo interactivo vertical u horizontal con desglose real por nodo en muestras de prueba/OOT y resaltado de clase predicha, **5 gráficos diagnósticos ejecutivos MRM** (Ganancias acumuladas, Curva KS, ROC/AUC y Gini, Tasa de respuesta y Lift, con copia individual en PNG y sincronización bidireccional Ganancias ↔ Mapa del Árbol), suite de Ayuda con Referencias Académicas y Regulatorias buscables, Atajos de teclado y Guía de gobernanza, temas Claro/Oscuro y paridad bilingüe exacta EN/ES (`1,643 == 1,643`) |
| **Puntuación por Lotes, Champion-Challenger y ECL IFRS 9 Simplificado** | — | SR 11-7; IFRS 9 §5.5 | Puntuación atómica por bloques (*batch scoring*) con protección anti-sobrescritura y contra edición sobre el archivo de entrada; comparación aislada Champion-Challenger sobre población común enrutada (alertando automáticamente ante comparaciones de gobernanza mixta); y motor ECL exclusivo de `BANKING` a un periodo ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$, clasificación determinista en Etapas 1/2/3, descuento con tasa efectiva no negativa $\frac{1}{1 + \text{EIR}}$, $\text{PD} = 1.0$ obligatorio en Etapa 3 y provisión combinada por etapa) |

### Semántica de color en encabezados de nodo

En el lienzo interactivo del árbol (`treegov/gui/node_item.py`), el color del encabezado de cada nodo responde al modo de gobernanza activo:

- **Modo `BANKING`:** Los encabezados codifican el riesgo relativo respecto a la tasa de evento de la cartera en el nodo raíz $r_0$:
  - **Azul:** Nodo raíz (referencia base de la cartera $r_0$).
  - **Verde:** Riesgo relativo bajo ($r < 0.7 \cdot r_0$).
  - **Ámbar:** Banda moderada o de referencia ($0.7 \cdot r_0 \le r \le 1.3 \cdot r_0$).
  - **Rojo:** Riesgo relativo elevado ($r > 1.3 \cdot r_0$).
- **Modo `RESEARCH`:** Todos los nodos (raíz y descendientes) emplean un encabezado neutro uniforme sin semáforos de riesgo crediticio.

### Validación empírica en carteras públicas a gran escala

Más allá de la suite de regresión sobre `6` conjuntos de datos UCI, TreeGov ha sido verificado en vivo sobre cuatro carteras públicas a gran escala de crédito, mercadotecnia y seguros que abarcan entre `30,000` y `595,212` observaciones (`119.6 MB`). *Nota: estas carteras públicas de UCI y OpenML se descargan localmente para verificación y no se redistribuyen dentro del repositorio.*

| Cartera pública | Dimensiones y objetivo | Motor y modo | Tiempo de ejecución | Discriminación OOS |
|---|---|---|---|---|
| **Taiwan Credit Card Default** (OpenML #42477) | `30,000 × 25` | `CHAID_EXHAUSTIVE` ($G^2$, `BANKING`) | `2.8 s` | `AUC = 0.7668` · `Gini = 0.5336` · `KS = 0.3981` |
| **Bank Marketing Full** (UCI #222) | `45,211 × 17` (`'no'`/`'yes'`) | `CHAID` (`RESEARCH`) | `0.8 s` | `AUC = 0.8010` · `Gini = 0.6020` · `KS = 0.4431` |
| **Give Me Some Credit** (OpenML #46929) | `150,000 × 11` (`'No'`/`'Yes'`) | `QUEST` (`BANKING`) | `0.4 s` | `AUC = 0.8045` · `Gini = 0.6089` · `KS = 0.5033` |
| **Porto Seguro Safe Driver** (OpenML #42742) | `595,212 × 58` (`119.6 MB`) | `C&RT` (costes 10:1 + *priors* ajustados + 2 subrogados, `BANKING`) | Carga `0.9 s` / Partición `1.3 s` / Entrenamiento `14.4 s` / OOS `0.6 s` | `AUC = 0.5943` · `Gini = 0.1885` · `KS = 0.1539` |

---

## Fronteras metodológicas conocidas

En cumplimiento de la solidez conceptual exigida por SR 11-7 y la transparencia de auditoría MRM, TreeGov documenta explícitamente **cuatro fronteras de alcance metodológico de la versión 1.0**:

1. **PD Estadística Genérica por Segmento frente a Modelos Internos TTC/PIT y Alcance ECL a Un Periodo:** En modo `BANKING`, TreeGov genera una **PD estadística genérica a nivel de segmento** (tasa empírica de incumplimiento con suavizado bayesiano de Jeffreys y piso **BCBS CRE 32.4** de $\ge 0.05\%$ para exposiciones no soberanas) orientada al ordenamiento IRB y la segmentación de riesgo; **no** sustituye los modelos internos calibrados Through-the-Cycle (TTC) ni la PD contable Point-in-Time (PIT) sin piso requerida por **IFRS 9 §5.5 / Apéndice A**. Asimismo, el motor ECL simplificado de un periodo y escenario único ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$, Etapas deterministas 1/2/3 y descuento opcional $\frac{1}{1 + \text{EIR}}$) es estrictamente un **estimador analítico de referencia y sensibilidad** para valorar el impacto económico de una segmentación: las entidades reguladas operan sus propios motores corporativos gobernados de pérdida crediticia esperada (curvas multi-periodo de PD a vida entera, ponderación de escenarios macroeconómicos y modelos internos de LGD, CCF y EAD), a los que TreeGov busca **complementar o alimentar** mediante reglas auditables, **nunca reemplazar** (`docs/7.0_design_ifrs9.md` §5–§6; `docs/design_decisions.md` §29).
2. **Variables Objetivo de Regresión Continua:** Si bien los núcleos matemáticos de CHAID (ANOVA $F$) y C&RT (varianza centrada) admiten variables respuesta continuas, la sesión integral de modelado, la Estación de trabajo de escritorio y el flujo de validación MRM están actualmente acotados a objetivos de clasificación (resultados binarios y categóricos multiclase, $K \ge 2$).
3. **Escalamiento Directo por Masa de Pesos (Sin Correcciones de Encuesta Compleja Rao-Scott / DEFF):** La ponderación muestral aplica momentos directos por masa de pesos sin correcciones de efecto de diseño (Rao-Scott / DEFF, Heeringa et al. 2010 §5.3). En consecuencia, $\chi^2$ de Pearson, la razón de verosimilitud $G^2$ y Hosmer-Lemeshow ponderado $\chi^2_{\text{HL}}$ escalan linealmente con el peso medio $\bar{w}$: cuando se suministran pesos monetarios crudos con media grande ($\bar{w} \gg 1$, por ejemplo EAD), el analista debe interpretar $p_{\text{HL}}$ en consonancia o proporcionar pesos normalizados a media unitaria ($\sum w_i = n$) si desea inferencia de calibración por peso de caso (`docs/methodology.md` §1.9bis, §8.9bis).
4. **Exclusión Deliberada de `WOE` e `IV`:** TreeGov omite deliberadamente *Weight of Evidence* (`WOE`) e *Information Value* (`IV`) en favor de la discretización calibrada por segmento (prefijo `pd`) y log-odds con acotación segura (prefijo `logit_pd`, por ejemplo `pd_edad` y `logit_pd_edad`). Dado que $\text{logit}(p) = \ln\left(\frac{p}{1 - p}\right)$ satisface la identidad exacta $\text{WOE}_i = \text{logit}(p_i) - \text{logit}(p_0)$ (donde $p_0$ es la tasa base de incumplimiento de la cartera), la discretización en log-odds calibrados conserva plena equivalencia matemática con `WOE` salvo el desplazamiento del intercepto, evitando fugas de tasa objetivo y preservando la calibración probabilística (`docs/design_decisions.md` §39).

---

## Capa MCP local (45 herramientas)

TreeGov expone su motor analítico a agentes LLM mediante el estándar **Model Context Protocol (MCP)** sobre transporte local `stdio` — completamente *headless* (cero dependencias gráficas), sin telemetría y sin tráfico saliente de red desde el proceso del servidor. Tenga en cuenta que las respuestas devueltas al cliente MCP ingresan al contexto del modelo LLM configurado en dicho cliente; en entidades bancarias reguladas, habilitar agentes de IA y elegir entre modelos locales (*on-premise*) frente a modelos corporativos autorizados queda regido estrictamente por las políticas de Tecnología y Seguridad de la Información de cada institución.

- **Paridad Analítica Completa (`45` herramientas sincronizadas):** Las **`45` herramientas** operan sobre la misma sesión analítica utilizada por la Estación de trabajo de escritorio, cubriendo descubrimiento de motores (distinguiendo capacidades matemáticas de tipos de objetivo soportados por la sesión v1.0), reinicio completo de sesión para flujos con múltiples conjuntos de datos, perfilado de variables, particionado estratificado (*holdout*, validación cruzada $K$-Fold y modo exploratorio, incluida estratificación ponderada), los cuatro motores de árboles (con costes de clasificación errónea, probabilidades a priori activos y objetivos binarios arbitrarios de 2 clases), poda coste-complejidad automatizada bajo la regla de un error estándar de Breiman (1-SE) y poda interactiva, edición interactiva por nodo (inspección de candidatos, crecimiento dirigido, definición manual de cortes, reordenamiento de hijos y deshacer/rehacer), validación OOS/OOT con `unseen_policy` configurable y monitoreo de estabilidad PSI/CSI, los 6 formatos gobernados de reglas, exportaciones estructuradas de modelos en JSON y XML, tablas de ganancias con orden bloqueado al entrenamiento, Estudio de Cribado Univariado Masivo y exportaciones para regresión logística, puntuación por lotes, comparación Champion-Challenger (diferencias `challenger - champion`) y cálculo ECL IFRS 9 exclusivo de `BANKING`.
- **Seguridad Local, Respuestas Compactas y Controles de Integridad:** Confinamiento estricto del sistema de archivos bajo `TREEGOV_MCP_ROOT` (por defecto el directorio de trabajo actual) para artefactos CSV, Parquet, SQL, JSON y XML; respuestas compactas de estado de sesión que eliminan los arreglos crudos de índices de fila (`n_train`, `n_test`, `n_cv_folds`) para que carteras de más de 500,000 filas se mantengan dentro de la ventana de contexto del LLM; escritura atómica y protección contra sobrescritura y contra escritura sobre el archivo de entrada en puntuación por lotes y exportaciones; serialización segura ante concurrencia en las `45` herramientas; tipado estricto de enteros en el esquema (rechazando conversión silenciosa de booleanos a enteros) y validación estricta de números finitos en JSON; guardas limpias previas al entrenamiento y validación inmediata de parámetros y gobernanza; y activación desde el arranque del bloqueador de librerías ML de caja negra.
- **Instalación e Invocación:** `pip install --pre "treegov[mcp]"` y ejecución mediante `treegov-mcp`. Compatible con **Claude Desktop**, **Claude Code**, **Antigravity**, **OpenCode** y cualquier cliente MCP local estándar sobre `stdio` (consulte [docs/user_manual.es.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/user_manual.es.md#13-servidor-mcp-local-treegov-mcp-45-herramientas-y-gobernanza-institucional-de-ia) para la configuración exacta por cliente y lineamientos institucionales de Seguridad de la Información).

### Stack tecnológico

| Capa | Dependencias | Propósito |
|---|---|---|
| **Entorno de ejecución** | Python `>= 3.11` (verificado en 3.11 / 3.12) | Intérprete principal del lenguaje |
| **Núcleo analítico** | `numpy >= 1.24`, `pandas >= 2.0`, `scipy >= 1.10` (`scipy.stats`) | Cálculo numérico y estadístico explícito de caja blanca |
| **Ingesta y exportación** | `pyarrow >= 12.0`, `openpyxl >= 3.1` | 7 formatos de entrada Grupo 1 (`.csv`, `.csv.gz`, `.tsv`, `.txt`, `.xlsx`, `.parquet`, `.feather`) y salidas atómicas `.csv` / `.parquet` |
| **Interfaz de escritorio** | `PySide6 >= 6.5` | Estación de trabajo de escritorio multiplataforma (`treegov/gui/`) |
| **Integraciones opcionales** | `mcp >= 1.0.0, < 2.0.0`, `pytest >= 7.0` | Servidor MCP local `stdio` (`treegov/mcp/`) y ejecutor de pruebas |

**Librerías de *machine learning* de caja negra bloqueadas (`12` raíces vetadas a nivel de intérprete por `treegov/core/import_guard.py`):**
`sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`.

### Estructura del repositorio

```text
TreeGov/
├── treegov/                     # Paquete canónico de Python (import treegov)
│   ├── __init__.py              # Exportaciones públicas (Session, FlowState, PredictorType, TargetType) e import_guard
│   ├── cli.py                   # Punto de entrada CLI headless (comando: treegov / python -m treegov)
│   ├── core/                    # Motor analítico de caja blanca puro (0 dependencias GUI, 0 ML caja negra)
│   │   ├── chaid_engine.py      # CHAID clásico (chi-cuadrado de Pearson, G², Bonferroni) y Exhaustive CHAID
│   │   ├── crt_engine.py        # C&RT (Gini, Twoing, Ordered Twoing, costes/priors, subrogados ponderados)
│   │   ├── quest_engine.py      # QUEST (pruebas insesgadas Etapa 1, QDA Citardauq, barrido Gini multiclase)
│   │   ├── statistics.py        # Pruebas estadísticas arbitradas y rutinas numéricas explícitas
│   │   ├── splitting.py         # Holdout estratificado (Hamilton-Hare / peso LPT) y K-Fold CV
│   │   ├── imputation.py        # Imputación anti-fugas solo en entrenamiento y normalización categórica
│   │   ├── validation.py        # Métricas OOS/OOT (Gini, KS, Hosmer-Lemeshow que preserva empates, Brier, ROC/PR)
│   │   ├── pruning.py           # Poda coste-complejidad y selección automatizada 1-SE
│   │   ├── stability.py         # Monitoreo de deriva PSI, CSI y caída de Gini
│   │   ├── exporters.py         # 6 formatos gobernados de reglas (SQL, Python, IF...THEN, Markdown) y JSON/XML
│   │   ├── scoring.py           # Puntuación atómica por lotes y comparación Champion-Challenger
│   │   ├── ecl.py               # Calculadora ECL IFRS 9 simplificada a un periodo (exclusivo BANKING)
│   │   ├── project_io.py        # Persistencia reproducible de archivos de proyecto .tgproj
│   │   ├── session_state.py     # API analítica unificada de sesión (compartida por GUI, Python y MCP)
│   │   └── import_guard.py      # Bloqueador en intérprete de 12 librerías ML de caja negra
│   ├── gui/                     # Estación de trabajo de escritorio PySide6 (cero lógica matemática analítica)
│   │   ├── app.py               # Punto de entrada de la Estación de trabajo (comando: treegov-gui)
│   │   └── resources/           # 47 iconos SVG semánticos y activos oficiales de identidad Claro/Oscuro
│   └── mcp/                     # Adaptador MCP local stdio headless (45 herramientas analíticas, cero GUI)
│       └── entrypoint.py        # Punto de entrada del servidor MCP (comando: treegov-mcp)
├── docs/                        # Metodología, referencia API, decisiones de gobernanza, auditoría y banners
├── tests/                       # 49 suites de pruebas (991/991 aprobadas, oráculos matemáticos, benchmark 1M)
├── scripts/                     # Utilidades de descarga UCI y validación reproducible
├── CHANGELOG.md                 # Historial cronológico completo de versiones y fases
├── treegov_gui.py               # Lanzador local ligero que delega en treegov.gui.app:main
├── treegov_mcp.py               # Lanzador local ligero que delega en treegov.mcp.entrypoint:main
├── pyproject.toml               # Metadatos, comandos de consola y dependencias opcionales [mcp]/[dev] (v1.0.0rc12)
├── requirements.txt             # Versiones mínimas de trabajo (pyproject.toml es la fuente oficial)
├── LICENSE                      # Apache License 2.0
└── NOTICE.md                    # Aviso legal y atribución
```

---

## Inicio rápido

### 1. Instalación (PyPI)

```bash
pip install --pre treegov
# Con el adaptador MCP local opcional para clientes LLM:
pip install --pre "treegov[mcp]"
```

*(Desde una copia local del repositorio: `pip install -e ".[mcp,dev]"`.)*

### 2. Estación de trabajo de escritorio (PySide6)

```bash
treegov-gui
```

### 3. Demo CLI *headless*

```bash
treegov
```

### 4. API Python *headless*

```python
from treegov import Session

s = Session()
s.load_dataset("data/credit_risk_dataset.csv")
s.fix_spec(target="default", target_class=1, class_labels={1: "Default", 0: "No Default"})
s.partition(train_frac=0.7, seed=42, scheme="holdout")
s.train("CRT", max_depth=4, min_child_size=50, pd_floor=0.0005, apply_jeffreys=True)
s.evaluate_oos(unseen_policy="exclude")

print(s.active_tree.params_fingerprint)
print(s.get_rules(format="sql", unseen_policy="majority", include_surrogates=True))
```

### 5. Servidor MCP Local (`stdio`, 45 Herramientas)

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
# Resultado esperado: 991 passed, 0 failed
```

---

## Hitos arquitectónicos

| Hito | Alcance | Estado |
|---|---|---|
| **Motores Core y Matemática de Caja Blanca** | CHAID (clásico y Exhaustive), C&RT, QUEST, rutinas estadísticas arbitradas explícitas, imputación anti-fugas solo en entrenamiento, configuraciones inmutables de modelo, bloqueo de librerías ML de caja negra en intérprete, soporte multiclase ($K \ge 2$), ponderación muestral, filtros poblacionales, validación UCI y alineación BCBS CRE 32.4 | Completado |
| **Validación, Poda y Estabilidad** | *Holdout* estratificado exacto de Hamilton-Hare, validación cruzada $K$-Fold estratificada, validación OOS/OOT (Hosmer-Lemeshow que preserva empates, Gini, KS, Brier, ROC/PR), poda coste-complejidad ponderada, monitoreo PSI/CSI/caída de Gini e inspección de Ganancias, Resumen y Reglas | Completado |
| **Exportadores Productivos y Puntuación por Lotes** | Exportadores gobernados en SQL, Python y Markdown (valores `COALESCE`, políticas de categorías no vistas, paridad verificada con SQLite), exportaciones estructuradas de modelos en JSON y XML, puntuación atómica por lotes y comparación aislada Champion-Challenger | Completado |
| **ECL IFRS 9 y Remediación de Auditoría MRM** | Motor ECL IFRS 9 simplificado a un periodo exclusivo `BANKING` ($\text{PD} \times \text{LGD} \times \text{EAD}$, Etapas 1/2/3 deterministas, descuento EIR), higiene de repositorio, cierre integral de hallazgos críticos de auditoría MRM y paridad bibliográfica verificada | Completado |
| **Servidor MCP Local** | Adaptador local `stdio` *headless* ampliado hasta **`45` herramientas analíticas sincronizadas** (incluyendo reinicio completo de sesión y exportaciones estructuradas de modelos en JSON y XML), tipado estricto de enteros, guardas limpias previas al entrenamiento, confinamiento por directorio de trabajo, protección anti-sobrescritura, validación estricta de números finitos en JSON y ejecución segura ante concurrencia | Completado |
| **Arquitectura de la Estación de Trabajo de Escritorio** | Fachada unificada de sesión analítica, persistencia multi-árbol en archivos `.tgproj`, sistema visual accesible WCAG 2.1 AA (`47` iconos SVG semánticos), asistente guiado de modelado en 5 pasos, lienzo interactivo vertical y horizontal y diálogos diagnósticos MRM completos | Completado |
| **Reglas Extendidas, Subrogados y Modo Exploratorio** | Definición multivariable de roles, particiones sustitutas persistentes en `6` formatos gobernados de reglas, orden de ganancias bloqueado al entrenamiento y modo exploratorio sin partición (100% entrenamiento) con advertencias MRM permanentes | Completado |
| **Estudio de Cribado Univariado Masivo e Identidad de Marca** | Estudio maestro-detalle autónomo para 1,000+ predictores, validación cruzada $K$-Fold libre de fugas con imputación por pliegue, exportaciones calibradas para regresión logística (CSV, Parquet y ANSI SQL; cero `WOE`/`IV`), jerarquía visual refinada, paridad en modo `RESEARCH` e identidad oficial de marca | Completado |
| **Registro Extensible de Motores y Completitud Algorítmica** | Registro declarativo de motores de caja blanca, CHAID con $G^2$, re-partición de grupos fusionados y Bonferroni en espacio logarítmico, C&RT Twoing y Ordered Twoing, tamaño mínimo de nodo padre, costes de clasificación errónea y probabilidades a priori activos sellados en huella SHA-256, poda coste-complejidad automatizada bajo la regla de un error estándar de Breiman (1-SE) y reversión de poda, subrogados ponderados $\lambda_w$, estratificación por masa ponderada, paneles dinámicos de parámetros y métricas en vivo en Resumen | Completado |
| **Crecimiento Interactivo, Endurecimiento a Gran Escala y Paquete Canónico `treegov`** | Construcción interactiva paso a paso desde el nodo raíz, crecimiento por nodo, selección de predictores y subrogados, definición manual de cortes (continuos, ordinales y nominales), reordenamiento de hijos, imputación por moda de entrenamiento para predictores ordinales, deshacer/rehacer reversible por instantáneas con huella determinista de intervenciones, persistencia completa en archivos `.tgproj` (reabrir y continuar editando sin reentrenar), gobernanza en dos modos (`BANKING` / `RESEARCH`), 5 gráficos diagnósticos ejecutivos MRM (Ganancias acumuladas, KS, ROC/AUC, Tasa de respuesta y Lift) con copia en PNG y sincronización Ganancias ↔ Mapa del Árbol, catálogo de algoritmos en 2 columnas, suite institucional de Ayuda (`26+4` referencias clicables), Estudio Univariado de 2 pestañas, activos oficiales Claro/Oscuro, endurecimiento para carteras de 30,000 a 595,000 filas (objetivos binarios arbitrarios de 2 clases, `unseen_policy` configurable en OOS/CV/OOT, consistencia de tipos en archivos CSV `> 100 MB`, respuestas compactas de sesión MCP), paquete canónico `treegov/` (`treegov`, `treegov-gui`, `treegov-mcp`), Manual de Usuario bilingüe EN/ES con capturas automatizadas, **`v1.0.0rc12`**, **`991/991` aprobadas** | Completado |

Para el historial cronológico completo por fase y versión, consulte [CHANGELOG.md](https://github.com/Marco-Rengel/treegov/blob/main/CHANGELOG.md). Para el plan activo y la deuda técnica diferida, consulte [docs/roadmap.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/roadmap.md).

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
- **Basilea (BCBS CRE 32.4):** Pisos prudenciales IRB de PD ($\ge 0.05\%$ / 5 pbs para exposiciones corporativas, bancarias y minoristas; las excepciones soberanas como $0.03\%$ deben configurarse explícitamente fuera del piso no soberano predeterminado de `BANKING`).
- **EBA/GL/2017/16:** Directrices sobre especificación, estimación y validación de parámetros PD/LGD y tratamiento de exposiciones en incumplimiento bajo enfoque IRB.
- **IFRS 9 §5.5 / Apéndice A:** TreeGov incorpora una calculadora simplificada de pérdida crediticia esperada a un periodo y escenario único ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$) con clasificación determinista en Etapas 1/2/3, descuento con tasa efectiva de interés no negativa ($\frac{1}{1 + \text{EIR}}$), $\text{PD} = 1.0$ obligatorio en Etapa 3 (deterioro crediticio o incumplimiento) y provisión combinada por etapa en la Estación de trabajo de escritorio, la API Python y el servidor MCP local (`docs/7.0_design_ifrs9.md` §5–§6; `docs/design_decisions.md` §29). Conforme al aviso regulatorio, la PD por hoja en modo `BANKING` es una probabilidad estadística genérica a nivel de segmento (con suavizado de Jeffreys y piso BCBS CRE 32.4) distinta de la PD contable Point-in-Time (PIT) sin piso de la entidad, y la calculadora ECL simplificada actúa estrictamente como estimador analítico de referencia y sensibilidad diseñado para complementar — nunca reemplazar — el motor corporativo gobernado de pérdida crediticia esperada de la institución.

---

## Mapa de documentación

| Documento | Descripción |
|---|---|
| [docs/user_manual.es.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/user_manual.es.md) · [English](https://github.com/Marco-Rengel/treegov/blob/main/docs/user_manual.md) | Manual de Usuario bilingüe completo en 14 secciones: instalación, formatos Grupo 1, recorrido visual de la Estación de trabajo, semántica de color por nodo, fundamentos algorítmicos, asistente en 5 pasos, multiclase ($K \ge 3$), demostración `RESEARCH`, edición interactiva, subvistas analíticas y umbrales MRM, estudio univariado, herramientas de validación y FAQ, referencia completa de menús/atajos, configuración MCP local (Claude Desktop, Claude Code, Antigravity, OpenCode) y bibliografía íntegra `26 + 4` (28 capturas EN + 28 ES) |
| [CHANGELOG.md](https://github.com/Marco-Rengel/treegov/blob/main/CHANGELOG.md) | Historial cronológico completo por fases y versiones (`v1.0.0rc12`, en inglés) |
| [docs/philosophy.es.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.es.md) · [English](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.md) | Principios de gobernanza nativa, diseño bimodal, privacidad y disciplina MRM |
| [docs/methodology.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/methodology.md) | Fórmulas estadísticas explícitas de caja blanca y bibliografía completa (`26` + `4`) |
| [docs/api.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/api.md) | API pública estable 1.x en Python, registro de motores, sesión unificada, archivos de proyecto `.tgproj` y MCP local (`45` herramientas) |
| [docs/design_decisions.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/design_decisions.md) | Registro completo de decisiones arquitectónicas y numéricas |
| [docs/roadmap.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/roadmap.md) | Hoja de ruta activa (`v1.0.0` estable y PyPI), deuda técnica diferida y plan posterior a v1.0 |
| [docs/security_audit.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/security_audit.md) | Modelo de amenazas, política de datos sensibles y controles de seguridad MCP/exportación |

---

## Licencia y Contacto

Licenciado bajo **Apache License 2.0** — ver [LICENSE](https://github.com/Marco-Rengel/treegov/blob/main/LICENSE) y [NOTICE.md](https://github.com/Marco-Rengel/treegov/blob/main/NOTICE.md).

**Autor:** Marco Rengel — marcrengel@gmail.com — [github.com/Marco-Rengel](https://github.com/Marco-Rengel)
