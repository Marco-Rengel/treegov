<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Marco-Rengel/treegov/main/docs/assets/treegov_banner_dark.jpg">
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Marco-Rengel/treegov/main/docs/assets/treegov_banner_light.jpg">
    <img src="https://raw.githubusercontent.com/Marco-Rengel/treegov/main/docs/assets/treegov_banner_light.jpg" alt="TreeGov — Risk Segmentation Workbench" width="760">
  </picture>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Versi%C3%B3n-v1.0.0rc15-0D47A1?style=flat-square" alt="Versión v1.0.0rc15">
  <a href="https://github.com/Marco-Rengel/treegov/blob/main/LICENSE"><img src="https://img.shields.io/badge/Licencia-Apache--2.0-2E7D32?style=flat-square" alt="Licencia Apache-2.0"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-37474F?style=flat-square" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Pruebas-1%2C073%2F1%2C073%20aprobadas-2E7D32?style=flat-square" alt="Pruebas 1,073/1,073 aprobadas">
  <img src="https://img.shields.io/badge/MCP-45%20herramientas-1565C0?style=flat-square" alt="MCP 45 herramientas">
  <img src="https://img.shields.io/badge/Arquitectura-Clean--Room%20White--Box-37474F?style=flat-square" alt="Arquitectura Clean-Room White-Box">
</p>

<p align="center">
  <a href="https://github.com/Marco-Rengel/treegov/blob/main/README.md">English</a> | <strong>Español</strong><br/>
  <a href="#resumen-ejecutivo">Resumen</a> ·
  <a href="#capacidades-analíticas">Capacidades</a> ·
  <a href="#fronteras-metodológicas-conocidas">Fronteras metodológicas</a> ·
  <a href="#automatización-opcional-python-y-mcp-local-45-herramientas">Python y MCP</a> ·
  <a href="#inicio-rápido">Inicio rápido</a> ·
  <a href="#estado-del-proyecto">Estado</a> ·
  <a href="#referencias-académicas">Referencias</a>
</p>

> **Gobernanza institucional, privacidad local y alcance regulatorio.** TreeGov se alinea con **SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4** y **EBA/GL/2017/16**; el despliegue productivo de cualquier modelo construido con TreeGov corresponde al marco de validación independiente de cada entidad.
>
> - **Ejecución local sin conexión (Escritorio y Python):** Desarrollado exclusivamente con datos públicos y sintéticos, tanto `treegov-gui` como la interfaz en Python se ejecutan 100% en local y sin conexión, con cero telemetría y cero tráfico de red. Trate los registros `DEBUG`, los informes HTML exportados, los archivos de proyecto `.tgproj` y los archivos CSV o Parquet puntuados sobre carteras reales como material institucional confidencial.
> - **Frontera opcional de IA por MCP local:** El servidor opcional `treegov-mcp` se ejecuta en local sin tráfico saliente de red, pero sus respuestas ingresan al contexto del cliente LLM configurado. Habilitar asistentes de IA y elegir modelos locales frente a modelos corporativos autorizados queda regido estrictamente por la política de Seguridad de la Información de cada entidad.
> - **PD por segmento frente a modelos institucionales TTC/PIT y alcance ECL:** En modo `BANKING`, TreeGov estima una PD estadística genérica por segmento (suavizado de Jeffreys y piso BCBS CRE 32.4 $\ge 0.05\%$) para ordenamiento IRB, sin sustituir los modelos internos calibrados TTC ni PIT sin piso de **IFRS 9**; su calculadora ECL a un periodo es estrictamente una referencia analítica diseñada para alimentar o complementar —nunca reemplazar— el motor corporativo gobernado de pérdida esperada.

---

## Resumen ejecutivo

TreeGov es una estación de trabajo analítica *open source* de desarrollo **Clean Room** diseñada para que analistas de riesgo de crédito, econometristas, actuarios, bioestadísticos, estadísticos aplicados, científicos de datos aplicados, investigadores y validadores independientes de Gestión del Riesgo de Modelos (MRM) dediquen su criterio a la inferencia estadística, la segmentación de riesgo y la interpretación económica en lugar de programar infraestructura repetitiva. Las librerías de programación estadística de propósito general (`scikit-learn`, `statsmodels`, paquetes de R) exigen escribir código auxiliar para particionar muestras, calcular diagnósticos y exportar reglas sin gobernanza MRM nativa; las suites corporativas propietarias cerradas limitan la transparencia metodológica; y las estaciones visuales clásicas de árboles de decisión fueron discontinuadas sin reemplazo. TreeGov restituye un entorno visual, interactivo y de caja blanca con gobernanza regulatoria nativa (**SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, **EBA/GL/2017/16**, **IFRS 9**), acompañado de interfaces opcionales en Python y MCP local para flujos automatizados.

La estación de trabajo implementa cuatro motores clásicos de árboles de decisión de caja blanca —**CHAID** (clásico y **Exhaustive CHAID**), **C&RT** y **QUEST**— en los que cada estadístico de contraste, criterio de partición y fórmula de calibración está escrito explícitamente y citado a su publicación científica arbitrada (`26` referencias académicas y `4` estándares regulatorios). La gobernanza es explícita bajo **dos modos oficiales**: **`BANKING`** (predeterminado prudencial MRM/IFRS 9, con suavizado bayesiano de Jeffreys y piso prudencial BCBS CRE 32.4 de $\ge 0.05\%$ para exposiciones no soberanas) y **`RESEARCH`** (frecuencias empíricas crudas $k/n$ con terminología estadística neutra para salud, economía, mercadotecnia, biología y academia), sellados criptográficamente en la huella SHA-256 de cada modelo. TreeGov unifica inducción automatizada, construcción interactiva paso a paso y edición por nodo, costes de clasificación errónea y probabilidades a priori activos, poda coste-complejidad automatizada bajo la regla 1-SE de Breiman, diagnósticos ejecutivos MRM, archivos de proyecto `.tgproj` reproducibles y un **Estudio de Cribado Univariado Masivo** autónomo escalable a **1,000+ predictores candidatos**.

---

## Filosofía

> *«Python le da el motor. TreeGov le da el motor, el freno, el tablero, el cinturón de seguridad y el registro de mantenimiento. ¿Cuál prefiere para un modelo que va a ser auditado por el regulador?»*

TreeGov parte de dos convicciones: los especialistas cuantitativos deben dedicar su criterio a la inferencia estadística y la interpretación económica en lugar de mantener código auxiliar, y la gobernanza de modelos debe ser un invariante tejido en cada cálculo y no un informe añadido al final. Construido como una reimplementación estricta en **Clean Room** a partir de literatura académica arbitrada (Kass, Biggs et al., Breiman et al., Loh & Shih), TreeGov garantiza independencia algorítmica, matemática verificable a mano y auditabilidad de extremo a extremo ([docs/design_decisions.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/design_decisions.md) §0.5).

*Lea la filosofía completa del proyecto → [docs/philosophy.es.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.es.md) · [English](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.md)*

```mermaid
flowchart TB
    TG["<b>🌳 TreeGov</b><br/>Risk Segmentation Workbench<br/><i>por Marco Rengel</i>"]

    TG --> P["<b>🎯 Propósito</b><br/>Segmentación de riesgo y<br/>Cribado Univariado<br/>Gobernanza MRM/IFRS 9"]
    TG --> M["<b>🧮 Motores</b><br/>CHAID · Exhaustive CHAID<br/>C&RT · QUEST<br/>Caja blanca + citas"]
    TG --> G["<b>🔒 Gobernanza</b><br/>Configuración inmutable<br/>Huella SHA-256<br/>Bitácora de auditoría"]
    TG --> S["<b>🛠️ Entorno</b><br/>Python 3.11+ · PySide6<br/>numpy · pandas · scipy<br/>Apache 2.0"]

    P --> ARQ["<b>🏗️ Separación</b><br/>Sala limpia estricta"]
    M --> ARQ
    G --> ARQ
    S --> ARQ

    ARQ --> BE["<b>treegov.core</b><br/>Motor analítico<br/>cero acoplamiento GUI"]
    ARQ --> FE["<b>treegov.gui</b><br/>Estación visual<br/>cero matemática analítica"]
    ARQ --> MC["<b>treegov.mcp</b><br/>MCP programático<br/>cero acoplamiento GUI"]

    BE -.->|Session| FE
    BE -.->|Session| MC

    ARQ --> ST["<b>📊 Estado actual</b><br/>✅ Fases 0 → 9.4 Completadas<br/>📦 v1.0.0rc15 (release candidate)<br/>🧪 4 motores de caja blanca · 1,073/1,073 pruebas · 45 herramientas MCP · Manual bilingüe EN/ES<br/>📅 31 dic 2026"]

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

Una estación de trabajo analítica de segmentación concebida para el riesgo de crédito con gobernanza nativa MRM/IFRS 9 —que implementa CHAID (Kass, 1980), Exhaustive CHAID (Biggs et al., 1991), C&RT (Breiman et al., 1984) y QUEST (Loh & Shih, 1997) con matemática auditable de caja blanca— y diseñada para servir tanto a las finanzas reguladas como a disciplinas cuantitativas no bancarias sin requerir infraestructura de programación.

Cada etapa del ciclo de vida del modelo genera evidencia determinista y verificable para validadores internos de MRM, revisores por pares y supervisores bancarios:

- **El código y las fórmulas:** cada criterio de partición, estimador de varianza, ajuste de p-valor y métrica de calibración está escrito explícitamente en Python y citado a su publicación arbitrada primaria.
- **Las decisiones metodológicas:** los valores por defecto numéricos, convenciones estadísticas y compromisos metodológicos constan con transparencia en [docs/design_decisions.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/design_decisions.md).
- **La huella del modelo:** cada árbol entrenado o editado manualmente porta una huella criptográfica SHA-256 inmutable (actualizada de forma determinista ante cada intervención manual) y un sello criptográfico del modo de gobernanza.
- **La evidencia empírica:** el registro transaccional de auditoría documenta cada paso del modelado, respaldado por **`1,073` pruebas automatizadas de verificación** en **`56` suites** ancladas a oráculos matemáticos verificados a mano y **`6` conjuntos de datos públicos UCI**.

### ¿Por qué TreeGov?

| Si su equipo necesita... | Utilice... |
|---|---|
| Amplias librerías exploratorias de *machine learning* mediante programación a medida | `scikit-learn` |
| Redes neuronales profundas | `PyTorch` o `TensorFlow` |
| *Gradient boosting* de caja negra para maximizar el poder predictivo bruto | `XGBoost` o `LightGBM` |
| Suites corporativas propietarias cerradas con lógica interna opaca | Suites comerciales tradicionales cerradas |
| Flujos visuales e interactivos de árboles de decisión como los de las herramientas clásicas discontinuadas, reconstruidos en caja blanca auditable con gobernanza MRM nativa | **TreeGov** |

### Más allá de la banca: disciplinas aplicadas

**Concebido para la banca, construido para múltiples disciplinas.** Aunque TreeGov nació para el riesgo de crédito regulado, **no es exclusivo de la banca**. Su contrato explícito de dos modos (`BANKING` frente a `RESEARCH`) permite que especialistas cuantitativos de seis disciplinas aplicadas trabajen con la misma metodología clásica de árboles de decisión de caja blanca sin jerga bancaria donde la regulación no aplica:

1. **Banca, burós de crédito, riesgo de crédito y seguros (`BANKING`):** *credit scoring*, desarrollo de puntajes de buró, originación, cobranza, fijación de precios basada en riesgo, segmentación actuarial de siniestralidad y pérdidas, detección de fraude y validación independiente MRM.
2. **Salud, bioestadística y epidemiología (`RESEARCH`):** estratificación clínica de pacientes, diagnóstico multiclase, pronóstico, factores de riesgo epidemiológico y triaje interpretable.
3. **Economía aplicada, ciencias sociales y encuestas complejas (`RESEARCH`):** estudios socioeconómicos, demografía, política pública y análisis de encuestas con factores de expansión (Kish / Heeringa).
4. **Mercadotecnia e investigación de mercados (`RESEARCH`):** segmentación de clientes, propensión de compra, modelado de abandono y retención, y perfilamiento de respuesta.
5. **Biología, agronomía, ecología e ingeniería de calidad industrial (`RESEARCH`):** clasificación biológica y taxonómica multiclase, análisis experimental, diagnóstico de fallas y control estadístico de procesos.
6. **Academia y enseñanza de la estadística (`RESEARCH`):** docencia de la metodología clásica de árboles de decisión (Kass, Breiman et al., Loh & Shih) con fórmulas transparentes y verificables a mano.

---

## Principios de diseño

1. **Matemática estadística explícita de caja blanca y estabilidad numérica documentada:** Cada cifra proviene de fórmulas arbitradas escritas en Python auditable: estimación de varianza centrada (Chan, Golub & LeVeque 1983), raíces cuadráticas estables de Citardauq para cortes discriminantes de QUEST (Press et al. 2007), varianza ponderada de confiabilidad invariante a escala (Kish 1965), ajuste de Bonferroni en espacio logarítmico libre de desbordamiento, partición estratificada exacta de Hamilton-Hare ($Q_j = N_j \cdot p_{\text{train}}$) y prueba Hosmer-Lemeshow fuera de muestra que preserva empates e invariante al orden de filas ($\text{df} = G_{\text{eff}}$, piso numérico $\varepsilon = 10^{-6}$). Una salvaguarda a nivel de intérprete bloquea la importación de `12` librerías externas de *machine learning* de caja negra en toda la plataforma, garantizando transparencia matemática por construcción.
2. **Gobernanza MRM nativa y disciplina antifugas:** Las especificaciones del modelo se sellan en una configuración inmutable y se identifican mediante huella criptográfica SHA-256 sobre hiperparámetros, filtros poblacionales, modo de gobernanza e intervenciones manuales. La imputación de valores faltantes se ajusta estrictamente sobre la muestra de entrenamiento (media o mediana para variables continuas; moda determinista de entrenamiento para predictores ordinales y nominales, rechazando valores no finitos de inmediato). TreeGov aplica su contrato bimodal explícito (`BANKING` frente a `RESEARCH`) en cada cálculo y exportación, muestra advertencias MRM permanentes y no descartables en corridas exploratorias sin partición (100% entrenamiento) y registra cada intervención manual en una bitácora inmutable con sellos temporales ISO-8601 UTC, justificación regulatoria obligatoria en `BANKING` y deshacer/rehacer reversible por instantáneas.
3. **Separación limpia entre el motor matemático y la interfaz visual:** TreeGov mantiene una separación estricta entre el cálculo matemático (`treegov.core`) y la presentación visual (`treegov.gui`), sin lógica estadística dentro de la interfaz y sin acoplamiento gráfico dentro del motor. Cada estadístico, umbral de partición, métrica de calibración y exportación de reglas es numéricamente idéntico ya sea que se ejecute de forma interactiva en la Estación de trabajo de escritorio, programáticamente en Python o mediante la interfaz MCP local opcional.

---

## Capacidades analíticas

| Capacidad | Referencia académica | Anclaje regulatorio | Características analíticas clave |
|---|---|---|---|
| **CHAID (Clásico y Exhaustive)** | Kass (1980 §3.4); Biggs, de Ville & Suen (1991); Cochran (1954); Agresti (2013); Chan, Golub & LeVeque (1983) | — | Prueba $\chi^2$ de Pearson y razón de verosimilitud $G^2$, fusión iterativa de categorías con repartición opcional de grupos compuestos, ajuste de Bonferroni configurable en espacio logarítmico (con advertencia MRM al desactivarlo), fusión binaria exhaustiva elegible según Cochran, controles de tamaño mínimo de nodo padre e hijo, soporte multiclase ($K \ge 2$), discretización continua por 10 cuantiles $(a, b]$ e intervalos personalizados (`2`–`100` tramos / hasta `99` cortes) |
| **C&RT** | Breiman et al. (1984 §4.3.2–§4.3.3, §4.4, §5.3); Chan, Golub & LeVeque (1983) | — | Criterios **Gini**, **Twoing** y **Ordered Twoing** (respetando el orden ascendente natural de las clases) numéricamente estables, crecimiento con Gini generalizado y probabilidades a priori, particiones sustitutas (*surrogate splits*) persistentes con **concordancia ponderada invariante a escala $\lambda_w$**, controles de tamaño mínimo de nodo padre e hijo y soporte multiclase ($K \ge 2$) |
| **QUEST** | Loh & Shih (1997); Breiman et al. (1984 §4.4); Kish (1965); Press et al. (2007) | — | Selección insesgada de predictores en Etapa 1 (ANOVA $F$, Brown-Forsythe, Levene y $\chi^2$ de Pearson), varianza ponderada de confiabilidad de Kish invariante a escala, raíces cuadráticas estables de Citardauq con desplazamiento log-odds QDA sensible a costes y probabilidades a priori ($K = 2$), y barrido híbrido de Gini sensible a costes y probabilidades a priori para multiclase ($K > 2$) |
| **Costes Activos, Probabilidades a Priori y Priors Alterados** | Breiman et al. (1984 §4.4) | SR 11-7 | Matriz activa $K \times K$ de costes de clasificación errónea, probabilidades a priori de clase (empíricas de entrenamiento, equiprobables o vector personalizado) y probabilidades a priori alteradas de Breiman que gobiernan crecimiento, poda y asignación terminal de mínimo coste esperado, **preservando estrictamente las estimaciones calibradas de PD por hoja** y el piso de Basilea, todo sellado en la huella SHA-256 |
| **Soporte Multiclase y Binario Arbitrario ($K \ge 2$)** | Hand & Till (2001) | — | Clasificación de extremo a extremo para $K \ge 2$, incluidos objetivos binarios no nulos de 2 clases arbitrarias (p. ej., `'Yes'`/`'No'`, `'no'`/`'yes'`, `1`/`2`) y etiquetas multiclase de texto o no enteras, tabla de ganancias ordenada canónicamente, Gini multiclase y estadístico KS por pares, y matriz de clasificación dinámica $K \times K$ |
| **Ponderación Muestral y Estratificación Ponderada** | Heeringa et al. (2010); Graham (1969) | SR 11-7 | Ponderación de observaciones propagada en criterios de partición, construcción del árbol, **concordancia ponderada de subrogados $\lambda_w$ invariante a escala**, **partición estratificada por masa ponderada** opcional en *holdout* y validación cruzada $K$-Fold (balanceo LPT con diagnóstico de deriva), métricas OOS/OOT, ganancias binarias ponderadas y monitoreo de estabilidad |
| **Filtros Poblacionales** | — | SR 11-7 | Exclusión opcional de observaciones indeterminadas, con historial insuficiente o sin desempeño previo al entrenamiento, trazada criptográficamente en la huella del modelo |
| **Estimador de Jeffreys y Piso Prudencial de PD** | Jeffreys (1946) | BCBS CRE 32.4 | Mitigación de eventos nulos en carteras de bajo incumplimiento bajo los dos modos oficiales de TreeGov: **`BANKING`** (suavizado bayesiano de Jeffreys y piso prudencial BCBS CRE 32.4 de $\ge 0.05\%$ para exposiciones no soberanas) y **`RESEARCH`** (frecuencias empíricas crudas $k/n$ con terminología estadística neutra), sellados criptográficamente en la huella SHA-256 |
| **Partición Estratificada, Validación Cruzada $K$-Fold y Modo Exploratorio** | Kohavi (1995); Graham (1969) | SR 11-7 | *Holdout* estratificado exacto por conteo mediante cuotas de Hamilton-Hare ($Q_j = N_j \cdot p_{\text{train}}$) o estratificación ponderada LPT (rechazando objetivos faltantes de inmediato), validación cruzada $K$-Fold estratificada y modo exploratorio sin partición (100% entrenamiento, bloqueando la evaluación fuera de muestra y permitiendo validación externa OOT, con advertencias MRM permanentes no descartables) |
| **Imputación Antifugas y Consistencia en Carteras Grandes** | — | SR 11-7 / OCC 2011-12 | Estadísticos estimados estrictamente sobre entrenamiento (media o mediana para variables continuas; moda determinista de entrenamiento para predictores ordinales y nominales, rechazando valores $\pm\infty$ de inmediato), ingesta determinista de lectura completa de tipos y normalización categórica consistente para conjuntos `> 100 MB`, propagados automáticamente como valores `COALESCE` a exportadores de reglas y archivos `.tgproj` |
| **Construcción Interactiva, Edición por Nodo y Poda 1-SE** | Breiman et al. (1984 §3.4.3, §11.5) | SR 11-7 / EBA | Construcción interactiva paso a paso desde el nodo raíz, crecer un nivel o una rama específica, podar ramas o niveles, seleccionar predictores alternativos o subrogados, definir manualmente reglas de corte continuas, ordinales o nominales y reordenar nodos hijos, con deshacer/rehacer reversible por instantáneas, protección estricta de muestras de prueba y OOT, y bitácora inmutable de intervenciones manuales. Complementada con **poda coste-complejidad automatizada bajo la regla 1-SE ($m$-SE) de Breiman** (bloqueada en modo exploratorio sin partición) y reversión de poda |
| **Validación OOS / OOT** | Hanley & McNeil (1982); Hosmer & Lemeshow (1980); Hosmer, Lemeshow & Sturdivant (2013); Brier (1950); Massey (1951); Davis & Goadrich (2006) | Basilea; SR 11-7 | Diagnósticos de discriminación y calibración: $\text{Gini} = 2 \cdot \text{AUC} - 1$, $\text{KS} = \max \lvert \text{TPR} - \text{FPR} \rvert$, prueba Hosmer-Lemeshow que preserva empates e invariante al orden de filas ($\text{df} = G_{\text{eff}}$, $\varepsilon = 10^{-6}$), puntuación de Brier, ROC/AUC, PR-AUC, exactitud binaria ponderada, política configurable para categorías no vistas (`exclude`, `majority`, `error`) en validación *holdout* OOS, validación cruzada $K$-Fold y OOT, y evaluación OOT compatible con validación cruzada |
| **Monitoreo de Estabilidad (PSI / CSI / Caída de Gini)** | Siddiqi (2006) | Basilea / EBA | Índice de Estabilidad Poblacional (`PSI`) por hoja e Índice de Estabilidad de Características (`CSI`) por predictor con guarda de suavizado validada, intervalos semiabiertos $(a, b]$, categoría explícita para valores faltantes, detección de deriva en variables constantes y guarda de caída de Gini indeterminada cuando el Gini de entrenamiento no es positivo |
| **Validación con Conjuntos UCI** | UCI ML Repository | SR 11-7 | Suite reproducible anclada a `6` conjuntos de datos públicos UCI (`German Credit`, `Car Evaluation`, `Balance Scale`, `Breast Cancer WDBC`, `Iris`, `Blood Transfusion`) y oráculos estadísticos verificados a mano |
| **Estudio de Cribado Univariado Masivo** | — | SR 11-7 | Estudio de cribado autónomo escalable a **1,000+ predictores candidatos**, con validación cruzada $K$-Fold libre de fugas con imputación por pliegue, *holdout* o modo exploratorio advertido, guardas MRM binarias y multiclase, promoción en un clic a la estación principal con trazabilidad univariada y exportaciones ajustadas solo en entrenamiento para regresión logística (prefijos `pd`, `node`, `bin` y $\text{logit}(p)$ con prefijo `logit_pd`, p. ej., `pd_edad` y `logit_pd_edad`; cero `WOE`/`IV`) hacia CSV antifórmulas, Parquet, tabla consolidada de tramos, reglas masivas y ANSI SQL unificado |
| **Exportaciones Productivas Gobernadas** | — | SR 11-7 / EBA | **6 formatos auditables de reglas** (`SQL CASE WHEN`, `SQL Selecting Cases`, `SQL Assigning Values`, `Python`, `Decision IF...THEN` y `Markdown`) con cascadas opcionales de subrogados persistentes, etiquetas legibles, valores `COALESCE` de entrenamiento, políticas explícitas para categorías no vistas (`exclude`, `majority`, `error`), paridad numérica verificada entre SQL (SQLite), Python y puntuación interna, exportaciones estructuradas de modelos en JSON y XML con metadatos completos de gobernanza e informes HTML5 sin scripts |
| **Estación de trabajo visual de escritorio** | — | SR 11-7 | **Archivos de proyecto `.tgproj`** reproducibles (reabrir proyectos guardados y continuar editando sin reentrenar), asistente guiado de modelado en 5 pasos, lienzo interactivo vertical u horizontal con desglose por nodo en muestras de prueba/OOT y resaltado de clase predicha, **5 gráficos diagnósticos ejecutivos MRM** (Ganancias acumuladas, Curva KS, ROC/AUC y Gini, Tasa de respuesta y Lift, con exportación PNG y sincronización Ganancias ↔ Mapa del Árbol), guía buscable de Referencias Académicas y Regulatorias, temas Claro/Oscuro e interfaz bilingüe EN/ES completa |
| **Puntuación por Lotes, Champion-Challenger y ECL de Referencia** | — | SR 11-7; IFRS 9 §5.5 | Puntuación atómica por bloques a CSV o Parquet (con protección antisobrescritura y contra edición sobre el archivo de entrada); comparación aislada Champion-Challenger sobre población común enrutada (alertando ante gobernanza mixta); y calculadora ECL de referencia a un periodo exclusiva de `BANKING` ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$, clasificación determinista en Etapas 1/2/3, descuento con tasa efectiva no negativa $\frac{1}{1 + \text{EIR}}$, $\text{PD} = 1.0$ obligatorio en Etapa 3 y provisión combinada por etapa) |

### Semántica de color en encabezados de nodo

En el lienzo interactivo del árbol, el color del encabezado de cada nodo responde al modo de gobernanza activo:

- **Modo `BANKING`:** Los encabezados codifican el riesgo relativo respecto a la tasa de evento de la cartera en el nodo raíz $r_0$:
  - **Azul:** Nodo raíz (referencia base de la cartera $r_0$).
  - **Verde:** Riesgo relativo bajo ($r < 0.7 \cdot r_0$).
  - **Ámbar:** Banda moderada o de referencia ($0.7 \cdot r_0 \le r \le 1.3 \cdot r_0$).
  - **Rojo:** Riesgo relativo elevado ($r > 1.3 \cdot r_0$).
- **Modo `RESEARCH`:** Todos los nodos (raíz y descendientes) emplean un encabezado neutro uniforme sin semáforos de riesgo crediticio.

### Validación empírica a gran escala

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

1. **PD Estadística Genérica por Segmento frente a Modelos Internos TTC/PIT y Alcance ECL a Un Periodo:** En modo `BANKING`, TreeGov genera una **PD estadística genérica a nivel de segmento** (tasa empírica de incumplimiento con suavizado bayesiano de Jeffreys y piso **BCBS CRE 32.4** de $\ge 0.05\%$ para exposiciones no soberanas) orientada al ordenamiento IRB y la segmentación de riesgo; **no** sustituye los modelos internos calibrados Through-the-Cycle (TTC) ni la PD contable Point-in-Time (PIT) sin piso requerida por **IFRS 9 §5.5 / Apéndice A**. Asimismo, el motor ECL simplificado de un periodo y escenario único ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$, Etapas deterministas 1/2/3 y descuento opcional $\frac{1}{1 + \text{EIR}}$) es estrictamente un **estimador analítico de referencia y sensibilidad** para valorar el impacto económico de una segmentación: las entidades reguladas operan sus propios motores corporativos gobernados de pérdida crediticia esperada (curvas multiperiodo de PD a vida entera, ponderación de escenarios macroeconómicos y modelos internos de LGD, CCF y EAD), a los que TreeGov busca **complementar o alimentar** mediante reglas auditables, **nunca reemplazar** ([docs/7.0_design_ifrs9.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/7.0_design_ifrs9.md) §5–§6; [docs/design_decisions.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/design_decisions.md) §29).
2. **Variables Objetivo de Regresión Continua:** Si bien los núcleos matemáticos de CHAID (ANOVA $F$) y C&RT (varianza centrada) admiten variables respuesta continuas, la sesión integral de modelado, la Estación de trabajo de escritorio y el flujo de validación MRM están actualmente acotados a objetivos de clasificación (resultados binarios y categóricos multiclase, $K \ge 2$).
3. **Escalamiento Directo por Masa de Pesos (Sin Correcciones de Encuesta Compleja Rao-Scott / DEFF):** La ponderación muestral aplica momentos directos por masa de pesos sin correcciones de efecto de diseño (Rao-Scott / DEFF, Heeringa et al. 2010 §5.3). En consecuencia, $\chi^2$ de Pearson, la razón de verosimilitud $G^2$ y Hosmer-Lemeshow ponderado $\chi^2_{\text{HL}}$ escalan linealmente con el peso medio $\bar{w}$: cuando se suministran pesos monetarios crudos con media grande ($\bar{w} \gg 1$, por ejemplo EAD), el analista debe interpretar $p_{\text{HL}}$ en consonancia o proporcionar pesos normalizados a media unitaria ($\sum w_i = n$) si desea inferencia de calibración por peso de caso ([docs/methodology.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/methodology.md) §1.9bis, §8.9bis).
4. **Exclusión Deliberada de `WOE` e `IV`:** TreeGov omite deliberadamente *Weight of Evidence* (`WOE`) e *Information Value* (`IV`) en favor de la discretización calibrada por segmento (prefijo `pd`) y log-odds con acotación segura (prefijo `logit_pd`, por ejemplo `pd_edad` y `logit_pd_edad`). Dado que $\text{logit}(p) = \ln\left(\frac{p}{1 - p}\right)$ satisface la identidad exacta $\text{WOE}_i = \text{logit}(p_i) - \text{logit}(p_0)$ (donde $p_0$ es la tasa base de incumplimiento de la cartera), la discretización en log-odds calibrados conserva plena equivalencia matemática con `WOE` salvo el desplazamiento del intercepto, evitando fugas de tasa objetivo y preservando la calibración probabilística ([docs/design_decisions.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/design_decisions.md) §39).

---

## Automatización opcional: Python y MCP local (45 herramientas)

Cada capacidad analítica disponible en la Estación de trabajo de escritorio —carga de datos, particionado estratificado, entrenamiento en los cuatro motores de caja blanca, edición interactiva por nodo, poda 1-SE de Breiman, validación OOS/OOT, monitoreo de estabilidad PSI/CSI, Cribado Univariado Masivo, exportación gobernada de reglas y modelos JSON/XML, puntuación por lotes, comparación Champion-Challenger y ECL IFRS 9 de referencia— puede invocarse igualmente de forma programática desde Python (`from treegov import Session`) o mediante un servidor local opcional del estándar Model Context Protocol (`treegov-mcp`, `45` herramientas sincronizadas) compatible con Claude Desktop, Claude Code, Antigravity, OpenCode y otros clientes MCP locales. Ambas interfaces ejecutan exactamente el mismo motor analítico con confinamiento de espacio de trabajo (`TREEGOV_MCP_ROOT`) y protección antisobrescritura; conforme al aviso institucional inicial, habilitar asistentes de IA en entornos regulados queda regido estrictamente por la política de Seguridad de la Información de cada entidad (consulte el [Manual de Usuario §13](https://github.com/Marco-Rengel/treegov/blob/main/docs/user_manual.es.md#13-servidor-mcp-local-treegov-mcp-45-herramientas-y-gobernanza-institucional-de-ia) y [docs/api.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/api.md)).

### Entorno técnico

| Capa | Dependencias | Propósito |
|---|---|---|
| **Entorno de ejecución** | Python `>= 3.11` (verificado en 3.11 / 3.12) | Intérprete principal del lenguaje |
| **Núcleo analítico** | `numpy >= 1.24`, `pandas >= 2.0`, `scipy >= 1.10` (`scipy.stats`) | Cálculo numérico y estadístico explícito de caja blanca |
| **Ingesta y exportación** | `pyarrow >= 12.0`, `openpyxl >= 3.1` | 7 formatos de entrada (`.csv`, `.csv.gz`, `.tsv`, `.txt`, `.xlsx`, `.parquet`, `.feather`) y salidas atómicas `.csv` / `.parquet` |
| **Estación de escritorio** | `PySide6 >= 6.5` | Estación de trabajo visual multiplataforma (`treegov/gui/`) |
| **Integraciones opcionales** | `mcp >= 1.0.0, < 2.0.0`, `pytest >= 7.0` | Servidor MCP local opcional (`treegov/mcp/`) y ejecutor de verificación |

**Librerías de *machine learning* de caja negra bloqueadas (`12` raíces vetadas a nivel de intérprete por `treegov/core/import_guard.py`):**
`sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`.

### Estructura del repositorio

```text
TreeGov/
├── treegov/                     # Paquete canónico de Python (import treegov)
│   ├── __init__.py              # API analítica pública (Session, FlowState, PredictorType, TargetType) e import_guard
│   ├── cli.py                   # Punto de entrada de demostración por consola (treegov / python -m treegov)
│   ├── core/                    # Motor estadístico de caja blanca puro (cero acoplamiento GUI, cero ML caja negra)
│   │   ├── chaid_engine.py      # CHAID clásico (chi-cuadrado de Pearson, G², Bonferroni) y Exhaustive CHAID
│   │   ├── crt_engine.py        # C&RT (Gini, Twoing, Ordered Twoing, costes/priors, subrogados ponderados)
│   │   ├── quest_engine.py      # QUEST (pruebas insesgadas Etapa 1, QDA Citardauq, barrido Gini multiclase)
│   │   ├── statistics.py        # Pruebas estadísticas arbitradas y rutinas numéricas explícitas
│   │   ├── splitting.py         # Holdout estratificado (Hamilton-Hare / peso LPT) y K-Fold CV
│   │   ├── imputation.py        # Imputación antifugas solo en entrenamiento y normalización categórica
│   │   ├── validation.py        # Métricas OOS/OOT (Gini, KS, Hosmer-Lemeshow que preserva empates, Brier, ROC/PR)
│   │   ├── pruning.py           # Poda coste-complejidad y selección automatizada 1-SE de Breiman
│   │   ├── stability.py         # Monitoreo de deriva PSI, CSI y caída de Gini
│   │   ├── exporters.py         # 6 formatos gobernados de reglas (SQL, Python, IF...THEN, Markdown) y JSON/XML
│   │   ├── scoring.py           # Puntuación atómica por lotes y comparación Champion-Challenger
│   │   ├── ecl.py               # Calculadora ECL IFRS 9 de referencia a un periodo (exclusivo BANKING)
│   │   ├── project_io.py        # Persistencia reproducible de archivos de proyecto .tgproj
│   │   ├── session_state.py     # Sesión analítica unificada compartida por Escritorio, Python y MCP
│   │   └── import_guard.py      # Bloqueador en intérprete de 12 librerías ML de caja negra
│   ├── gui/                     # Estación de trabajo de escritorio PySide6 (cero lógica matemática analítica)
│   │   ├── app.py               # Punto de entrada de la Estación de trabajo (treegov-gui)
│   │   └── resources/           # Iconos de interfaz, identidad Claro/Oscuro y manual bilingüe integrado (58 figuras)
│   └── mcp/                     # Adaptador MCP local opcional (45 herramientas analíticas, cero acoplamiento GUI)
│       └── entrypoint.py        # Punto de entrada del servidor MCP (treegov-mcp)
├── docs/                        # Manual de Usuario (EN/ES), metodología, referencia API, decisiones y auditoría de seguridad
├── tests/                       # 56 suites de verificación (1,073/1,073 aprobadas, oráculos matemáticos, benchmark 1M)
├── scripts/                     # Utilidades de descarga UCI y validación reproducible
├── CHANGELOG.md                 # Historial cronológico completo de versiones y fases
├── pyproject.toml               # Metadatos, comandos de consola y dependencias opcionales [mcp]/[dev] (v1.0.0rc15)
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

### 3. Demostración por consola sin interfaz gráfica

```bash
treegov
```

### 4. Interfaz programática en Python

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

### 5. Servidor MCP local (45 herramientas)

```bash
# Linux / macOS:
export TREEGOV_MCP_ROOT="/ruta/al/espacio_de_trabajo"
treegov-mcp
```

```powershell
# Windows PowerShell:
$env:TREEGOV_MCP_ROOT = "C:\ruta\al\espacio_de_trabajo"
treegov-mcp
```

### 6. Benchmark de rendimiento a gran escala (`N = 1,000,000`)

```bash
python tests/benchmark_1m.py --n 1000000 --seed 42
```

### 7. Suite de verificación

```bash
python -m pytest tests -q
# Resultado esperado: 1073 passed, 0 failed
```

---

## Estado del proyecto

TreeGov se encuentra actualmente en **`v1.0.0rc15`** (*release candidate*), con todas sus capacidades estadísticas, de validación, gobernanza y modelado interactivo completadas y verificadas tanto en modo `BANKING` como en modo `RESEARCH`:

- **Cobertura de verificación:** **`1,073/1,073` pruebas automatizadas aprobadas** en **`56` suites**, ancladas a oráculos matemáticos verificados a mano y paridad numérica estricta entre la ejecución visual, Python, SQL (SQLite) y MCP.
- **Validación empírica:** Verificado sobre **`6` conjuntos de datos públicos UCI** y **`4` carteras públicas a gran escala de crédito, mercadotecnia y seguros** de `30,000` a `595,212` observaciones (`119.6 MB`).
- **Suite analítica completa:** Cuatro motores clásicos de caja blanca (**CHAID**, **Exhaustive CHAID**, **C&RT**, **QUEST**), costes y probabilidades a priori activos, poda automatizada 1-SE de Breiman, edición interactiva paso a paso por nodo con persistencia `.tgproj`, Estudio de Cribado Univariado Masivo (`1,000+` predictores), `6` formatos gobernados de exportación de reglas, puntuación por lotes, comparación Champion-Challenger y `45` herramientas MCP sincronizadas.
- **Documentación bilingüe:** **Manual de Usuario bilingüe de 15 secciones** integrado (inglés y español, paridad i18n **`EN=1,668 == ES=1,668`**) ilustrado con **`58` figuras** (`29` EN + `29` ES) y `26` referencias académicas + `4` estándares regulatorios.

Para el historial cronológico completo por fase y versión, consulte [CHANGELOG.md](https://github.com/Marco-Rengel/treegov/blob/main/CHANGELOG.md). Para la hoja de ruta activa y los planes posteriores a `v1.0`, consulte [docs/roadmap.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/roadmap.md).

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
- **IFRS 9 §5.5 / Apéndice A:** TreeGov ofrece una calculadora ECL de referencia a un periodo exclusiva de `BANKING` ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$, Etapas deterministas 1/2/3, descuento opcional $\frac{1}{1 + \text{EIR}}$ y $\text{PD} = 1.0$ obligatorio en Etapa 3) para análisis de sensibilidad económica ([docs/7.0_design_ifrs9.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/7.0_design_ifrs9.md) §5–§6). Consulte [Fronteras metodológicas conocidas (#1)](#fronteras-metodológicas-conocidas) para la distinción completa entre la PD prudencial por segmento y los motores corporativos TTC/PIT/ECL.

---

## Mapa de documentación

| Documento | Descripción |
|---|---|
| [docs/user_manual.es.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/user_manual.es.md) · [English](https://github.com/Marco-Rengel/treegov/blob/main/docs/user_manual.md) | Manual de Usuario bilingüe completo en 15 secciones: instalación, formatos de datos admitidos, recorrido por la Estación de trabajo, semántica de color por nodo, fundamentos estadísticos de los algoritmos, asistente de modelado en 5 pasos, multiclase ($K \ge 3$), demostración `RESEARCH`, edición interactiva, gráficos diagnósticos y umbrales MRM, estudio de cribado univariado, validación y preguntas frecuentes, referencia de menús/atajos, configuración MCP local y bibliografía íntegra `26 + 4` (`58` figuras: 29 EN + 29 ES) |
| [CHANGELOG.md](https://github.com/Marco-Rengel/treegov/blob/main/CHANGELOG.md) | Historial cronológico completo por fases y versiones (`v1.0.0rc15`, en inglés) |
| [docs/philosophy.es.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.es.md) · [English](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.md) | Principios de gobernanza nativa, alcance multidisciplinario, diseño bimodal, regímenes de privacidad y disciplina MRM |
| [docs/methodology.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/methodology.md) | Fórmulas estadísticas explícitas de caja blanca y bibliografía completa (`26` + `4`) |
| [docs/api.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/api.md) | API pública estable 1.x en Python, sesión unificada, archivos de proyecto `.tgproj` y MCP local (`45` herramientas) |
| [docs/design_decisions.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/design_decisions.md) | Registro completo de decisiones metodológicas y numéricas |
| [docs/roadmap.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/roadmap.md) | Hoja de ruta activa (`v1.0.0` estable y PyPI) y planes posteriores a `v1.0` |
| [docs/security_audit.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/security_audit.md) | Modelo de amenazas, política de datos sensibles y controles de seguridad MCP/exportación |

---

## Licencia y contacto

Licenciado bajo **Apache License 2.0**: consulte [LICENSE](https://github.com/Marco-Rengel/treegov/blob/main/LICENSE) y [NOTICE.md](https://github.com/Marco-Rengel/treegov/blob/main/NOTICE.md).

**Autor:** Marco Rengel · marcrengel@gmail.com · [github.com/Marco-Rengel](https://github.com/Marco-Rengel)
