<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../treegov/gui/resources/brand/treegov_logo_dark.png">
    <source media="(prefers-color-scheme: light)" srcset="../treegov/gui/resources/brand/treegov_logo.png">
    <img src="../treegov/gui/resources/brand/treegov_logo.png" alt="TreeGov — Risk Segmentation Workbench" width="280">
  </picture>
</p>

# Manual de Usuario de TreeGov (`v1.0.0rc15`)

<p align="center">
  <a href="user_manual.md">English</a> | <strong>Español</strong><br/>
  <a href="#1-instalación-formatos-admitidos-y-ejecución">1. Instalación</a> ·
  <a href="#2-recorrido-por-la-estación-de-trabajo-de-escritorio-temas-claro-oscuro-y-modo-research">2. Recorrido visual</a> ·
  <a href="#3-semántica-de-color-en-encabezados-de-nodo-banking-frente-a-research">3. Semántica de color</a> ·
  <a href="#4-algoritmos-fundamentos-estadísticos-y-decisiones-de-diseño">4. Algoritmos y matemática</a> ·
  <a href="#5-flujo-guiado-de-modelado-en-5-pasos-y-opciones-avanzadas">5. Asistente en 5 pasos</a> ·
  <a href="#6-modelado-con-variables-objetivo-multiclase-k--3">6. Multiclase</a> ·
  <a href="#7-demostración-paso-a-paso-en-modo-research-uso-no-bancario">7. Guía RESEARCH</a><br/>
  <a href="#8-edición-interactiva-por-nodo-poda-y-proyectos-tgproj">8. Edición interactiva</a> ·
  <a href="#9-subvistas-analíticas-umbrales-mrm-y-exportaciones-productivas">9. Subvistas y MRM</a> ·
  <a href="#10-estudio-de-cribado-univariado-masivo-y-exportación-de-variables">10. Estudio Univariado</a> ·
  <a href="#11-herramientas-de-validación-y-mrm-y-preguntas-frecuentes-operativas">11. Validación y FAQ</a> ·
  <a href="#12-referencia-completa-de-menús-y-atajos-de-teclado">12. Menús y atajos</a> ·
  <a href="#13-servidor-mcp-local-treegov-mcp-45-herramientas-y-gobernanza-institucional-de-ia">13. MCP local (45 herramientas)</a> ·
  <a href="#14-glosario-de-siglas">14. Glosario</a> ·
  <a href="#15-bibliografía-académica-y-marco-regulatorio-26--4">15. Bibliografía (26+4)</a>
</p>

Bienvenido al Manual de Usuario oficial de **TreeGov — Risk Segmentation Workbench**. TreeGov es una estación de trabajo *open source* de caja blanca diseñada para **analistas de riesgo de crédito, econometristas, actuarios, científicos de datos aplicados y validadores de Gestión del Riesgo de Modelos (MRM)** que requieren inferencia estadística transparente y modelado visual interactivo.

Sus flujos de gobernanza nativa están **diseñados para respaldar procesos de desarrollo, validación y documentación de modelos bajo SR 11-7 / OCC 2011-12, BCBS CRE 32.4, EBA/GL/2017/16 e IFRS 9** *(el cumplimiento regulatorio y la aprobación formal del modelo siguen siendo responsabilidad de la institución usuaria)*.

> **Aviso institucional de gobernanza MRM, privacidad local y alcance.**
>
> - **PD estimada genérica por segmento y piso prudencial:** En modo `BANKING` (predeterminado), TreeGov estima una **probabilidad de incumplimiento (PD) estadística genérica a nivel de segmento** —la tasa empírica de incumplimiento de cada segmento terminal ajustada con regularización / suavizado bayesiano de Jeffreys ($\alpha = 0.5$, *Jeffreys, 1946*) y el piso prudencial **BCBS CRE 32.4** de $\ge 0.05\%$ (5 pbs) para exposiciones no soberanas—. Ni el suavizado bayesiano ni el piso prudencial constituyen por sí mismos una calibración predictiva externa; esta PD estimada por segmento está orientada al ordenamiento IRB y la segmentación de riesgo, y **no** sustituye los modelos internos calibrados Through-the-Cycle (TTC) ni Point-in-Time (PIT) de la institución.
> - **No sustitución del motor corporativo de ECL:** La calculadora simplificada de pérdida crediticia esperada (ECL) de un periodo bajo IFRS 9 ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$) actúa estrictamente como **estimador analítico de referencia y sensibilidad** diseñado para complementar o alimentar —nunca para reemplazar— el motor corporativo gobernado de pérdida crediticia esperada de su entidad.
> - **Ejecución 100% local sin conexión frente a frontera de IA gobernada por la institución:** Tanto la Estación de trabajo de escritorio (`treegov-gui`) como la interfaz en Python se ejecutan **100% en local y sin conexión**, con cero telemetría y cero tráfico saliente de red. El servidor MCP local opcional (`treegov-mcp`) opera estrictamente en local sobre `stdio` confinado a `TREEGOV_MCP_ROOT`, mientras que cualquier respuesta JSON devuelta a un cliente MCP ingresa en la ventana de contexto del modelo de IA configurado; en banca regulada, el uso de agentes de IA queda regido estrictamente por las políticas de **Tecnología y Seguridad de la Información** de cada entidad.

**Control documental**

| Campo | Especificación |
|---|---|
| **Versión del manual** | `v1.0.0rc15` |
| **Versión compatible de TreeGov** | `v1.0.0rc15` |
| **Estado de publicación** | Release Candidate — `v1.0.0rc15` |
| **Repositorio** | [https://github.com/Marco-Rengel/treegov](https://github.com/Marco-Rengel/treegov) |
| **Licencia** | Apache-2.0 |
| **Alcance** | Referencia operativa, metodológica y de gobernanza MRM alineada con el código fuente |

---

## 1. Instalación, formatos admitidos y ejecución

TreeGov requiere **Python 3.11 o superior** (verificado en Python 3.11 y 3.12) en Windows, macOS y Linux, apoyándose exclusivamente en librerías científicas transparentes de código abierto (`numpy`, `pandas`, `scipy`, `pyarrow`, `openpyxl` y `PySide6`). Una salvaguarda a nivel de intérprete (`treegov/core/import_guard.py`) impide importar 12 librerías de aprendizaje automático de caja negra en toda la plataforma analítica, garantizando que cada cifra provenga de código explícito en Python y arbitrado por pares.

### Instalación desde PyPI

Instale el paquete estándar candidato a versión final (incluye el núcleo analítico de caja blanca, la interfaz de línea de comandos y la Estación de trabajo de escritorio en PySide6):

```bash
pip install --pre treegov
```

Si desea incluir además el servidor local *headless* de **Model Context Protocol (MCP)** (`treegov-mcp`) para clientes de agentes de IA:

```bash
pip install --pre "treegov[mcp]"
```

Si usted trabaja desde una copia local del repositorio para desarrollo, verificación o contribuciones:

```bash
pip install -e ".[mcp,dev]"
```

### Comandos de consola

La instalación de `treegov` registra tres comandos ejecutables en su entorno de Python:

| Comando | Interfaz | Caso de uso analítico habitual |
|---|---|---|
| `treegov-gui` | **Estación de trabajo de escritorio (PySide6)** | Construcción visual interactiva de árboles, edición por nodo, gráficos MRM, cribado univariado, visor sin conexión del manual y proyectos `.tgproj` |
| `treegov-mcp` | **Servidor MCP local (`stdio`, 45 herramientas)** | Automatización *headless* impulsada por clientes de IA locales o corporativamente autorizados |
| `treegov` | **Demostración CLI *headless*** | Verificación rápida por línea de comandos del motor analítico de caja blanca |

### Formatos tabulares de entrada y salida admitidos del Grupo 1

TreeGov emplea un motor unificado de ingesta analítica que admite **estrictamente los 7 formatos tabulares de entrada del Grupo 1** en la Estación de trabajo de escritorio, la interfaz `Session` en Python, la carga fuera de tiempo (OOT), la Puntuación por lotes, Champion-Challenger, ECL IFRS 9 y las herramientas MCP locales:

| Categoría | Extensión | Detección de separadores y codificación | Observaciones operativas |
|---|---|---|---|
| **Texto delimitado** | `.csv` | Detección automática de separador (coma `,`, punto y coma `;`, tabulador `\t` o barra vertical `\|`) con `UTF-8` (incluido BOM) y respaldo automático `Latin-1` | Lectura completa de tipos (`low_memory=False`) que evita corrupción de tipos mixtos en carteras grandes `> 100 MB` |
| **Texto delimitado comprimido** | `.csv.gz` | Misma detección automática de separador y respaldo `UTF-8` / `Latin-1` sobre flujo gzip | Admite lectura por bloques en Puntuación por lotes sin descomprimir a disco |
| **Texto separado por tabuladores** | `.tsv` | Separador tabulador fijo (`\t`) con respaldo `UTF-8` / `Latin-1` | Preserva normalización segura de cadenas ante nulos en columnas categóricas |
| **Texto plano delimitado** | `.txt` | Detección automática de separador (coma, punto y coma, tabulador o barra vertical) con respaldo `UTF-8` / `Latin-1` | Adecuado para exportaciones planas de *mainframe* o almacenes de datos bancarios |
| **Libro de Excel (OOXML)** | `.xlsx` | Lectura de la primera hoja mediante `openpyxl` | Únicamente formato moderno OOXML de Excel |
| **Apache Parquet** | `.parquet` | Lectura columnar nativa mediante `pyarrow` | Flujo por bloques en Puntuación por lotes con mínimo consumo de memoria |
| **Apache Arrow Feather** | `.feather` | Lectura columnar nativa mediante `pyarrow` | Formato local columnar de alta velocidad |

> **Advertencia: Alcance transparente de formatos.** Los formatos binarios heredados o propietarios —específicamente **`.xls`**, **`.sav`**, **`.dta`** y **`.sas7bdat`**— **no son admitidos** y se rechazan explícitamente con un mensaje de error claro. Convierta dichos archivos a `.csv`, `.xlsx` o `.parquet` antes de cargarlos. En cuanto a archivos de **salida**, tanto la **Puntuación por lotes** como la **Exportación de variables univariadas** escriben de forma atómica en **`.csv`** (con neutralización de fórmulas de hoja de cálculo) o en **`.parquet`** (con metadatos de gobernanza embebidos).

### Inicio rápido extremo a extremo con la interfaz `Session` en Python

Cada operación disponible en la Estación de trabajo de escritorio se ejecuta sobre exactamente la misma fachada `Session` de `treegov`. La equivalencia numérica entre interfaces y exportaciones productivas se verifica mediante pruebas automatizadas de regresión y paridad:

```python
from treegov import Session

s = Session()
s.load_dataset("tests/fixtures/uci/german_credit/german_credit.csv")

s.fix_spec(
    target="target",
    target_class=1,
    class_labels={1: "Incumplimiento", 0: "Cumplimiento"},
)

s.partition(train_frac=0.70, seed=42, scheme="holdout")

s.train(
    "CRT",
    max_depth=3,
    min_parent_size=100,
    min_child_size=45,
    pd_floor=0.0005,
    apply_jeffreys=True,
    engine_params={"criterion": "gini", "max_surrogates": 2},
)

# Validación Fuera de Muestra (OOS)
s.evaluate_oos(unseen_policy="exclude")

# Validación de cohorte externa Fuera de Tiempo (OOT) y monitoreo de estabilidad
s.load_oot("data/german_credit_oot.parquet")
s.evaluate_oot(unseen_policy="exclude")

# Exportación SQL gobernada y puntuación por lotes
print("Huella SHA-256:", s.active_tree.params_fingerprint)
print(s.get_rules(format="sql", unseen_policy="exclude", table_name="credit_portfolio"))
s.score_batch(
    "data/new_applications.parquet",
    "exports/new_applications_scored.parquet",
    unseen_policy="exclude",
    include_rules=True,
)
```

---

## 2. Recorrido por la Estación de trabajo de escritorio: temas Claro, Oscuro y modo `RESEARCH`

Inicie la aplicación de escritorio ejecutando `treegov-gui`. La estación de trabajo está organizada en **cuatro regiones sincronizadas** más una **barra de estado de cinco segmentos**, diseñada para mantenerse clara, equilibrada y sin recortes desde resoluciones de portátil (`1024×640`) hasta pantallas `4K`.

![Estación de trabajo de escritorio TreeGov en tema Claro (modo BANKING)](../treegov/gui/resources/manual/es/01_workbench_light_banking.png)

### Las cuatro regiones sincronizadas del espacio de trabajo

1. **Barra de menús superior y barra global de proyecto:**
   - **Siete menús superiores** (**Archivo**, **Editar**, **Ver**, **Árbol**, **Validación y MRM**, **Ventana**, **Ayuda**) con accesibilidad completa por teclado (`Shift+F1` abre este Manual de usuario sin conexión; `F1` abre la Referencia de atajos de teclado). En modo `RESEARCH`, **Validación y MRM** adapta automáticamente su título a **Análisis**.
   - **Barra global compacta de proyecto:** barra de iconos en una sola fila con acceso inmediato a crear, abrir y guardar proyectos, deshacer y rehacer (`Ctrl+Z` / `Ctrl+Y`), copia de tabla, exportación HTML5 del árbol, Nuevo árbol, Entrenar, Podar Árbol, Definir variable, Opciones avanzadas, el **Selector global de muestra** (`Entrenamiento`, `Prueba (OOS)`, `Fuera de tiempo (OOT)`), evaluación OOS/OOT, ECL IFRS 9 (exclusivo `BANKING`), Estudio Univariado (Cribado masivo), Bitácora de auditoría, conmutadores de paneles laterales (`F7` / `F8`), la insignia contextual **Solo lectura** al inspeccionar cohortes de prueba u OOT y la **Insignia de modo de gobernanza** (`BANKING`, `RESEARCH` o la etiqueta automática no regulatoria `CUSTOM` cuando se suministran parámetros personalizados por API o artefactos externos).
2. **Panel izquierdo: Explorador de proyecto y Mapa del árbol (`F7`):**
   - **Explorador de proyecto:** administra múltiples modelos en paralelo dentro de un mismo proyecto `.tgproj`. Haga clic derecho sobre la raíz del proyecto para **Renombrar proyecto** o **Guardar proyecto como**; haga clic derecho sobre cualquier árbol para **Renombrar** (`F2`), **Duplicar**, **Eliminar** o crear un **Nuevo árbol**.
   - **Mapa del árbol:** ofrece una vista panorámica en tiempo real del árbol activo sincronizada bidireccionalmente con el lienzo. Al hacer clic en cualquier nodo del mapa, este se selecciona y centra en el lienzo, actualiza el Inspector HUD y resalta la fila y el punto correspondiente en la tabla y gráficos de Ganancias.
3. **Espacio central: Pestañas multiárbol, barra contextual del lienzo y 5 subvistas analíticas:**
   - **Pestañas superiores multiárbol:** agrupan cada modelo multivariado y cada árbol univariado promovido dentro del proyecto, identificados con su insignia de gobernanza (`[B]` para `BANKING`, `[R]` para `RESEARCH`) y un marcador de cambios sin guardar (`*`). Al hacer clic derecho sobre la barra de pestañas se despliegan acciones de gestión (*Cerrar esta pestaña*, *Cerrar todas menos esta*, *Cerrar solo árboles univariados [U]*, *Cerrar todos los árboles del proyecto*).
   - **Subvistas analíticas inferiores (`Alt+1` a `Alt+5`):**
     1. **Árbol (`Alt+1`):** lienzo vectorial interactivo alojado bajo su propia **Barra contextual del lienzo** (modo de visualización de nodo, orientación, selección de terminales, búsqueda de nodos y controles de zum).
     2. **Resumen (`Alt+2`):** acta estructurada de modelo MRM en cuatro secciones con copia en Markdown o TSV.
     3. **Ganancias y Riesgos (`Alt+3`):** cuatro subvistas (*Ganancias*, *Gráficos (Lift · KS · ROC)*, *Riesgos* y *Validación y Estabilidad*).
     4. **Reglas (`Alt+4`):** generador de código productivo con resaltado de sintaxis en 6 formatos gobernados.
     5. **Visor de Datos (`Alt+5`):** visor virtualizado y paginado de casos filtrado automáticamente a la muestra activa y a los nodos seleccionados.
4. **Panel derecho: Inspector y HUD de gobernanza (`F8`):**
   - Resume el régimen activo de **Gobernanza** (insignia de modo, algoritmo y criterio de partición, huella SHA-256 resumida con copia en un clic, estado del estimador de Jeffreys y piso de PD, contador de intervenciones manuales y botón directo **Ver bitácora de auditoría**), los metadatos del **Conjunto de datos** (archivo, número de registros de la muestra activa, variables y nombre de muestra), el detalle del **Nodo seleccionado** (población y porcentaje, eventos, Tasa de malos o Tasa de evento, impureza de Gini $I_G$ con barra proporcional) y la **Regla de partición** (variable de corte, condición entrante, estadístico y valor $p$).

### Leyenda visual de barras de herramientas e iconos semánticos

TreeGov emplea un catálogo propio de iconos vectoriales que se adaptan automáticamente a los temas Claro y Oscuro para reconocer de inmediato cada acción de modelado, nivel de medición, algoritmo y régimen de gobernanza:

| Icono | Elemento | Función semántica y acción |
|---|---|---|
| <img class="tg-icon" src="../treegov/gui/resources/icons/new-project.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/open-project.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/save-project.svg" width="16" height="16" alt=""/> | **Ciclo de proyecto** | Nuevo proyecto (`Ctrl+Shift+N`), Abrir `.tgproj` (`Ctrl+Shift+O`), Guardar proyecto (`Ctrl+S`) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/open-dataset.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/new-model.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/train.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/prune.svg" width="16" height="16" alt=""/> | **Datos y crecimiento** | Abrir dataset (`Ctrl+O`), Nuevo árbol (`Ctrl+N`), Entrenar (`F5`), Podar Árbol (`Ctrl+Shift+P`) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/define-variable.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/define-split.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/undo.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/redo.svg" width="16" height="16" alt=""/> | **Configuración e historial** | Definir variable (`Ctrl+Shift+V`), Opciones avanzadas (`Ctrl+Shift+A`), Deshacer (`Ctrl+Z`), Rehacer (`Ctrl+Y`) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/evaluate-oos.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/load-oot.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/audit-shield.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **MRM y exportación** | Evaluar OOS (`Ctrl+Shift+E`), Cargar cohorte OOT, Ver bitácora de auditoría (`Ctrl+Shift+M`), Exportar HTML5 y artefactos |
| <img class="tg-icon" src="../treegov/gui/resources/icons/gov-banking.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/gov-research.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/sample-lock.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/warning-amber.svg" width="16" height="16" alt=""/> | **Gobernanza y bloqueos** | Modo regulatorio `BANKING`, Modo exploratorio `RESEARCH`, Bloqueo de solo lectura, Aviso MRM |
| <img class="tg-icon" src="../treegov/gui/resources/icons/engine-chaid.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/engine-chaid-exhaustive.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/engine-crt.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/engine-quest.svg" width="16" height="16" alt=""/> | **Motores de caja blanca** | CHAID, Exhaustive CHAID, C&RT, QUEST |
| <img class="tg-icon" src="../treegov/gui/resources/icons/type-continuous.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/type-ordinal.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/type-nominal.svg" width="16" height="16" alt=""/> | **Tipos de variable** | Continua (intervalo numérico), Ordinal (categorías ordenadas), Nominal (categorías sin orden) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/node-table.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/node-chart.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/node-both.svg" width="16" height="16" alt=""/> | **Diseño de nodo** | Solo tabla, Solo gráfico de barras, Tabla y gráfico combinados |
| <img class="tg-icon" src="../treegov/gui/resources/icons/orient-td.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/orient-lr.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/orient-rl.svg" width="16" height="16" alt=""/> | **Orientación del árbol** | Arriba hacia abajo (TD), Izquierda a derecha (LR), Derecha a izquierda (RL) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/select-terminals.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/find-node.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/zoom-out.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/zoom-in.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/zoom-fit.svg" width="16" height="16" alt=""/> | **Navegación del lienzo** | Seleccionar hojas terminales (`Ctrl+Shift+T`), Buscar nodo (`Ctrl+F`), Alejar (`Ctrl+-`), Acercar (`Ctrl++`), Ajustar al lienzo (`Ctrl+0`) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/dock-left.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/dock-right.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/copy-tsv.svg" width="16" height="16" alt=""/> | **Paneles y copia** | Mostrar/ocultar Explorador y mapa (`F7`), Mostrar/ocultar Inspector HUD (`F8`), Copiar tabla en TSV (`Ctrl+C`) |

### La barra de estado de cinco segmentos

A lo largo del borde inferior de la ventana principal, TreeGov mantiene cinco indicadores dedicados:
1. **Estado de sesión y mensajes (izquierda):** confirmaciones de acciones, información de zum y avisos de exportación.
2. **Indicador de muestra activa:** muestra `Entrenamiento`, `Prueba (OOS) — Solo lectura` o `Fuera de tiempo (OOT) — Solo lectura`.
3. **Progreso de tareas en segundo plano y cancelación:** indica `Listo` en reposo o despliega una barra de progreso con botón de cancelación (`×`) durante tareas extensas.
4. **Insignia de modo de gobernanza:** distintivo compacto `BANKING` o `RESEARCH` sincronizado con el árbol activo.
5. **Resumen de proyecto:** muestra el número de árboles abiertos, el idioma activo (`ES` / `EN`) y el tema visual activo (`Claro` / `Oscuro`).

### Selector de muestra, bloqueo de solo lectura, temas visuales e idioma bilingüe

- **Selector de muestra (`Ver > Muestra` o desplegable en la barra superior):** alterne al instante entre **Entrenamiento**, **Prueba (OOS)** y **Fuera de tiempo (OOT)** una vez evaluadas. Cada tarjeta de nodo, cuadro emergente, Inspector HUD, tabla de Ganancias, gráfico y Visor de Datos se actualiza con las métricas exactas de esa cohorte.
  - Siempre que se seleccione **Prueba (OOS)** o **Fuera de tiempo (OOT)**, TreeGov muestra una banda morada de bloqueo **Solo lectura** en la parte superior del área central y deshabilita toda edición estructural para impedir fugas de información.
- **Temas Claro y Oscuro (`Ver > Tema`):** ambos temas cumplen las directrices de contraste WCAG 2.1 AA en el lienzo del árbol, los 5 gráficos diagnósticos, las tablas, las reglas con resaltado de sintaxis, el visor sin conexión del Manual de usuario y los diálogos auxiliares.

![Estación de trabajo de escritorio TreeGov en tema Oscuro](../treegov/gui/resources/manual/es/02_workbench_dark_mode.png)

- **Cambio instantáneo de idioma EN / ES (`Ver > Idioma`):** traduce de inmediato menús, diálogos, gráficos, métricas de estabilidad, avisos y títulos genéricos predeterminados (`Árbol 1` ↔ `Tree 1`) manteniendo intactos los nombres personalizados que usted haya asignado.
- **Adaptación visual y terminológica del modo `RESEARCH` (y etiqueta de auditoría `CUSTOM`):** al trabajar en modo `RESEARCH` (bioestadística, salud, mercadotecnia o ciencias sociales), la insignia superior cambia a `RESEARCH`, las tarjetas de nodo adoptan encabezados neutros uniformes y el vocabulario crediticio se adapta automáticamente a términos estadísticos neutros (`Tasa de evento`, `Eventos`, `Validación y MRM` -> `Análisis`, `Cargar cohorte fuera de tiempo (OOT)` -> `Evaluación fuera de tiempo`, `Puntuación por lotes` -> `Predicción por lotes`, `Comparación Campeón-Retador` -> `Comparación de modelos` y `Ver bitácora de auditoría` -> `Historial de ediciones manuales`). Adicionalmente, cuando se suministran combinaciones personalizadas de parámetros fuera de los perfiles canónicos `BANKING` o `RESEARCH` mediante la interfaz en Python o artefactos externos, TreeGov emite automáticamente la etiqueta de auditoría no regulatoria **`CUSTOM`** en la insignia de gobernanza, el sello del modelo y las exportaciones.

![Estación de trabajo de escritorio TreeGov en modo RESEARCH](../treegov/gui/resources/manual/es/03_workbench_research_mode.png)

---

## 3. Semántica de color en encabezados de nodo (`BANKING` frente a `RESEARCH`)

TreeGov codifica el régimen de gobernanza directamente en los encabezados de cada tarjeta de nodo para que los analistas de riesgo de crédito y validadores MRM auditen de un vistazo la separación del riesgo, manteniendo a la vez el análisis científico exploratorio libre de semáforos crediticios.

### Modo `BANKING`: Bandas de riesgo relativo respecto a la raíz

En modo `BANKING`, cada encabezado de nodo se colorea en función de su tasa de evento $r$ respecto a la tasa base de la cartera en el nodo raíz $r_0$:

| Color del encabezado | Alcance y regla matemática | Interpretación prudencial del riesgo |
|---|---|---|
| **Azul** | Nodo raíz ($r_0$) | Tasa base de referencia de la cartera |
| **Verde** | Nodo descendiente con $r < 0.7 \cdot r_0$ | Segmento de riesgo relativo bajo (al menos 30% inferior al promedio) |
| **Ámbar** | Nodo descendiente con $0.7 \cdot r_0 \le r \le 1.3 \cdot r_0$ | Banda moderada o alineada con la referencia |
| **Rojo** | Nodo descendiente con $r > 1.3 \cdot r_0$ | Segmento de riesgo relativo elevado (más de 30% superior al promedio) |

Dado que los umbrales escalan proporcionalmente a $r_0$, la paleta resulta igual de informativa en carteras corporativas de bajo incumplimiento y en carteras minoristas de mayor incidencia:
- **Ejemplo corporativo de bajo incumplimiento ($r_0 = 1.5\%$):** el verde agrupa segmentos con $r < 1.05\%$, el ámbar cubre $1.05\% \le r \le 1.95\%$ y el rojo destaca segmentos con $r > 1.95\%$.
- **Ejemplo minorista (*German Credit* en la Figura 1, $r_0 = 30.0\%$):** los nodos verdes 2 y 4 quedan por debajo de $21.0\%$, el Nodo 5 ámbar se ubica en $25.0\%$ y los nodos rojos 1, 3 y 6 superan $39.0\%$.

### Modo `RESEARCH`: Encabezados científicos neutros uniformes

En modo `RESEARCH` (ilustrado en la Figura 3 y la Figura 27), **todos los nodos —tanto la raíz como sus descendientes— utilizan un encabezado científico uniforme en tono neutro**, sin códigos de semáforo de riesgo crediticio. A lo largo del Inspector HUD, la tabla de Ganancias, el Resumen y los menús, la terminología bancaria (`PD`, `Tasa de malos`, `Validación y MRM`) pasa automáticamente a vocabulario estadístico neutro (`Tasa de evento`, `Eventos`, `Análisis`).

Los analistas y validadores pueden abrir esta referencia visual de colores en cualquier momento desde **`Ayuda > Guía de colores de nodos`**.

![Guía de colores de nodos — Bandas de riesgo relativo en BANKING y encabezado neutro en RESEARCH](../treegov/gui/resources/manual/es/29_node_colors_guide.png)

---

## 4. Algoritmos, fundamentos estadísticos y decisiones de diseño

Bajo **SR 11-7 / OCC 2011-12** (*Solidez conceptual*), toda institución debe sustentar no solo *qué* algoritmo entrenó, sino *por qué* cada prueba de partición, ajuste por multiplicidad, tratamiento de valores faltantes y transformación de regularización probabilística opera de determinada manera.

TreeGov implementa cuatro motores complementarios de árboles de decisión de caja blanca sobre un registro declarativo, escribiendo cada fórmula estadística explícitamente en Python auditable.

### 4.1 <img class="tg-icon" src="../treegov/gui/resources/icons/engine-chaid.svg" width="16" height="16" alt=""/> CHAID *(Kass, 1980; Cochran, 1954; Agresti, 2013)*

**Chi-square Automatic Interaction Detection (CHAID)** induce árboles **multicamino** ($\ge 2$ ramas por nodo) contrastando la independencia estadística entre las categorías de cada predictor y la variable objetivo. A diferencia de los motores binarios, CHAID fusiona categorías estadísticamente indistinguibles en tramos compactos e interpretables, lo que lo convierte en una referencia clásica para matrices de originación minorista y discretización univariada en *credit scoring*.

- **Estadísticos de partición ($\chi^2$ de Pearson frente a razón de verosimilitud $G^2$):** Para una tabla de contingencia $I \times K$ con conteos observados $O_{ij}$ y frecuencias esperadas bajo independencia $E_{ij} = \frac{R_i \cdot C_j}{N}$ (grados de libertad $\text{df} = (I - 1)(K - 1)$), TreeGov admite tanto $\chi^2$ de Pearson *(Pearson, 1900)* como el estadístico de razón de verosimilitud *(Agresti, 2013 §3.2.1)*:

$$\chi^2 = \sum_{i=1}^{I}\sum_{j=1}^{K} \frac{(O_{ij} - E_{ij})^2}{E_{ij}}, \qquad G^2 = 2 \sum_{O_{ij} > 0} O_{ij} \ln\left(\frac{O_{ij}}{E_{ij}}\right)$$

  No se aplica corrección de continuidad de Yates (convención original de Kass). Cada fusión por pares evalúa exactamente la subtabla $2 \times K$ de las dos categorías candidatas para que el resto de categorías no distorsione el contraste local.
- **¿Por qué TreeGov exige la regla de elegibilidad de Cochran *(Cochran, 1954)*?** La aproximación asintótica $\chi^2$ pierde validez en tablas dispersas —concretamente cuando **alguna celda esperada cumple $E_{ij} < 1$** o **más del $20\%$ de las celdas cumplen $E_{ij} < 5$**—. Sin esta guarda, las categorías raras generan falsos positivos severamente inflados.
  - TreeGov ejecuta fusiones forzadas preventivas y gobernadas de la categoría elegible con menor frecuencia total hasta restaurar el criterio de Cochran; si una tabla $2 \times K$ resulta irreducible, marca `cochran_ok = False` y registra una advertencia MRM formal.
  - De manera crucial, las fusiones forzadas **sí cuentan en la reducción final $c \to r$** del multiplicador de Bonferroni para no subcorregir la tasa de error familiar.
- **Paso 3 de Kass (repartición de grupos compuestos, `allow_split_merged`):** Siguiendo a *Kass (1980 §3.4)*, una vez estabilizadas las fusiones, todo grupo compuesto $G$ con $\lvert G \rvert \ge 3$ categorías originales puede someterse a una prueba de repartición binaria interna $(G_1, G_2)$ si $p(G_1, G_2) \le \alpha_{\text{merge}}$ (con protección anticiclos). Así se rescatan subgrupos válidos que una fusión voraz temprana pudo absorber temporalmente.
- **Ajuste de Bonferroni en espacio logarítmico libre de desbordamiento:** Al fusionar $c$ categorías originales en $r$ grupos finales, existen múltiples particiones candidatas, lo que infla el error Tipo I salvo que se corrija con el multiplicador exacto de Kass $M(c, r)$:
  - **Predictores ordinales o continuos discretizados** (solo fusiones adyacentes): $M(c, r) = \binom{c - 1}{r - 1}$.
  - **Predictores nominales** (subconjuntos arbitrarios): $M(c, r) = S(c, r)$, número de Stirling de segunda especie.
  - Como $S(c, r)$ crece combinatoriamente y desborda la aritmética de doble precisión IEEE-754 para $c$ grande, TreeGov calcula $\ln p_{\text{adj}} = \min\bigl(0, \ln p_{\text{raw}} + \ln M(c, r)\bigr)$ en **espacio logarítmico**, eliminando desbordamientos silenciosos. Desactivar Bonferroni (`bonferroni_adjust=False`) solo se permite de forma explícita y añade una advertencia MRM obligatoria sobre inflación del error Tipo I al acta del modelo.
- **Predictores continuos e intervalos semiabiertos $(a, b]$:** Las variables continuas se discretizan en `2` a `100` intervalos o tramos semiabiertos ordenados $(a, b]$ (hasta `99` cortes internos, por defecto `10` tramos por cuantiles, o cortes definidos por usted en el diálogo de intervalos), tratados como categorías ordinales durante la fusión de Kass. Los valores faltantes se manejan deterministamente sin fugas mediante imputación ajustada en entrenamiento o tratamiento como categoría flotante en esquemas exploratorios.

### 4.2 <img class="tg-icon" src="../treegov/gui/resources/icons/engine-chaid-exhaustive.svg" width="16" height="16" alt=""/> Exhaustive CHAID *(Biggs, de Ville & Suen, 1991)*

El algoritmo CHAID clásico detiene la fusión en cuanto todos los pares remanentes resultan estadísticamente distintos al nivel $\alpha_{\text{merge}}$. Esa regla voraz puede quedar atrapada en un óptimo local, especialmente ante **perfiles de riesgo no monótonos o en forma de U** (por ejemplo, solicitantes muy jóvenes y de edad avanzada con mayor morosidad relativa que las edades intermedias) o variables nominales de alta cardinalidad (como ocupaciones o regiones geográficas).

- **Trayectoria completa de fusión hasta $r = 2$:** Exhaustive CHAID continúa fusionando incondicionalmente el par más similar hasta llegar a dos supercategorías ($r = 2$), registrando toda la secuencia de particiones intermedias —**incluido el paso 0** ($r = c$, sin fusiones, $M = 1$)—.
- **Selección óptima elegible según Cochran:** Sobre toda la trayectoria de fusión, TreeGov selecciona el paso $t^*$ que minimiza el valor $p$ ajustado por Bonferroni mediante el factor de multiplicidad de Biggs–de Ville–Suen **estrictamente entre los pasos elegibles según Cochran** siempre que exista al menos una partición válida.
- **Compromiso práctico:** Exhaustive CHAID explora un espacio más amplio y reduce la sensibilidad al orden de fusión con un coste de cómputo muy moderado (por ejemplo, `2.8 s` sobre la cartera pública *Taiwan Credit* de `30,000 × 25`). Dado que ya evalúa toda la trayectoria hasta $r = 2$, la repartición de grupos compuestos (`allow_split_merged`) queda deliberadamente deshabilitada en Exhaustive CHAID.

### 4.3 <img class="tg-icon" src="../treegov/gui/resources/icons/engine-crt.svg" width="16" height="16" alt=""/> C&RT *(Breiman, Friedman, Olshen & Stone, 1984)*

**Classification and Regression Trees (C&RT)** construye árboles **estrictamente binarios** ($2$ hijos por corte) maximizando la reducción ponderada de impureza $\Delta I(s, t) = I(t) - P_L I(t_L) - P_R I(t_R)$ sobre todos los umbrales candidatos (puntos medios entre valores ordenados distintos en variables continuas; búsqueda exhaustiva de las $2^{c-1} - 1$ biparticiones en nominales con $c \le 10$, o barrido ordenado por tasa supervisada cuando $c > 10$).

- **Tres criterios de partición para clasificación:**
  1. **Impureza de Gini (`gini`):** $I_G(t) = 1 - \sum_{k=1}^{K} p_k^2$, calculada mediante la identidad libre de cancelación $I_G = q(2 - q) - \sum_{k \ne m} p_k^2$ (con $m = \arg\max_k p_k$, $q = \sum_{k \ne m} p_k$) que evita pérdida de precisión bajo pesos muestrales extremos. Idóneo para riesgo crediticio binario y aislamiento rápido de focos de alto riesgo.
  2. **Twoing (`twoing`, *Breiman et al., 1984 §4.3.2*):** $\Phi(s, t) = \frac{P_L P_R}{4} \bigl(\sum_{j=1}^{K} \lvert p(j \mid t_L) - p(j \mid t_R) \rvert \bigr)^2$. Para $K = 2$, Twoing es proporcional a Gini ($\Phi = \frac{1}{2}\Delta I_G$) y produce el mismo corte; para **variables objetivo multiclase ($K \ge 3$)**, agrupa clases afines en dos superclases equilibradas en los niveles superiores antes de refinar cada clase más abajo, produciendo árboles multiclase más balanceados.
  3. **Ordered Twoing (`ordered_twoing`, *Breiman et al., 1984 §4.3.3*):** restringe las biparticiones a los $K - 1$ cortes acumulados contiguos $\{c_1, \dots, c_m\}$ frente a $\{c_{m+1}, \dots, c_K\}$ siguiendo el orden ascendente natural de las clases, ideal para estados ordinales de morosidad (p. ej., *Vigente < 30 días < 60 días < Incumplimiento*).
- **Particiones sustitutas ponderadas persistentes ($\lambda_w > 0$, *Breiman et al., 1984 §5.3*):** Para cada nodo interno de C&RT, TreeGov calcula particiones secundarias que replican mejor el enrutamiento izquierdo/derecho del corte principal sobre las filas conjuntamente no nulas. Aplicando identidades explícitas de masa por cuadrante ($W_{LL} + W_{LR} + W_{RL} + W_{RR} = W_U$), un subrogado se conserva **si y solo si** su concordancia ponderada supera estrictamente la regla trivial de la rama mayoritaria ($p_{\text{agree}} > \max(p_L, p_R)$), medida mediante la asociación predictiva invariante a escala:

$$\lambda_w = \frac{p_{\text{agree}} - \max(p_L, p_R)}{1 - \max(p_L, p_R)} > 0$$

  Los subrogados quedan almacenados en cada nodo, pueden promoverse interactivamente mediante **Seleccionar subrogado** y pueden emitirse directamente en cascadas ANSI SQL y Python para resiliencia libre de fugas ante datos faltantes en producción.
- **Costes activos $K \times K$, probabilidades a priori y *priors* alterados de Breiman *(Breiman et al., 1984 §4.4)*:** Las carteras de crédito suelen presentar fuerte desbalanceo (omitir un incumplimiento es mucho más costoso que revisar un cliente sano). TreeGov integra matrices activas $K \times K$ de costes de clasificación errónea $C(j, i)$, probabilidades a priori base $\pi$ (`training`, `equal` o personalizadas), Impureza de Gini Generalizada $I_{G,C}(t)$ y probabilidades a priori alteradas de Breiman $\pi'(j) \propto C(j) \cdot \pi(j)$ con $C(j) = \sum_i C(j, i)$.
  - **Invariante MRM esencial:** Los costes no uniformes y las probabilidades a priori gobiernan el crecimiento, el riesgo de poda y la asignación terminal de mínimo coste esperado ($\hat{y}(t) = \arg\min_i \sum_j C(j, i) p(j \mid t)$), pero **jamás alteran la PD estimada suavizada y con piso de hoja ni el piso BCBS CRE 32.4**. Toda configuración activa queda registrada deterministamente en la huella SHA-256 `params_fingerprint`.
  - **Ejemplo numérico (costes asimétricos $K \times K$):** Considere una hoja con $\text{PD} = 18\%$ (clasificada como *Bueno* bajo costes uniformes, pues $18\% < 50\%$). Con un coste de incumplimiento omitido de $10:1$ ($C(\text{Malo}, \text{Bueno}) = 10$, $C(\text{Bueno}, \text{Malo}) = 1$), predecir *Bueno* genera un coste esperado de $10 \times 0.18 = 1.80$ frente a $1 \times 0.82 = 0.82$ si se predice *Malo*. Por ello, TreeGov asigna la clase *Malo* **manteniendo intacta la $\text{PD} = 18\%$ calibrada de la hoja**.
- **Poda coste-complejidad y regla $m$-SE de Breiman *(Breiman et al., 1984 §3.4.3, §11.5)*:** En lugar de depender únicamente de reglas voraces de prepoda, C&RT permite crecer un árbol base amplio $T_0$ y calcular la secuencia anidada de subárboles de eslabón más débil minimizando el riesgo penalizado:

$$R_\alpha(T) = R(T) + \alpha \lvert \tilde{T} \rvert$$

  donde $\lvert \tilde{T} \rvert$ es el número de hojas terminales y $\alpha \ge 0$ es el parámetro de penalización. Bajo la **regla $m$-SE de Breiman** (`1-SE` por defecto), TreeGov evalúa cada subárbol en *Holdout* OOS o validación cruzada $K$-Fold libre de fugas, identifica el riesgo mínimo $R_{\min}$ con su error estándar $\text{SE}(R_{\min})$ y elige el **subárbol más pequeño** que cumple $R(T) \le R_{\min} + m \cdot \text{SE}(R_{\min})$, logrando máxima parsimonia sin sacrificar capacidad predictiva.
  - **Ejemplo numérico (poda 1-SE de Breiman):** Si un subárbol de 12 hojas alcanza $R_{\min} = 0.210$ con $\text{SE} = 0.015$, el umbral 1-SE queda en $0.210 + 0.015 = 0.225$. Si un subárbol más sencillo de 6 hojas logra $R = 0.221 \le 0.225$, TreeGov selecciona el subárbol de 6 hojas: la mitad de complejidad con un riesgo de validación estadísticamente equivalente.
  - **Nota sobre la base de evaluación (`holdout` frente a `cv_kfold`):** TreeGov implementa dos bases distintas para la poda 1-SE: `holdout` calcula el error estándar a nivel de observación sobre la muestra de prueba retenida, mientras que `cv_kfold` calcula el error estándar fuera de pliegue entre los $K$ pliegues de validación. Como ambos errores estándar capturan fuentes distintas de variabilidad muestral, **no son intercambiables** al comparar umbrales de poda entre esquemas.

### 4.4 <img class="tg-icon" src="../treegov/gui/resources/icons/engine-quest.svg" width="16" height="16" alt=""/> QUEST *(Loh & Shih, 1997; Levene, 1960; Brown & Forsythe, 1974)*

**Quick, Unbiased, Efficient Statistical Tree (QUEST)** corrige un sesgo estadístico clásico de los algoritmos de búsqueda exhaustiva (incluido C&RT): cuando los predictores candidatos tienen distinto número de puntos de corte, la búsqueda voraz favorece sistemáticamente a las variables continuas y nominales de alta cardinalidad incluso bajo ruido puro. QUEST elimina ese sesgo desacoplando la **selección de variable** del **cálculo del punto de corte**:

- **Etapa 1: Selección insesgada de predictor:**
  - Los predictores continuos y ordinales se evalúan mediante **ANOVA $F$ de una vía** *(Fisher, 1925)*; los predictores nominales mediante **$\chi^2$ de Pearson** *(Pearson, 1900)*.
  - Cada valor $p$ se contrasta contra el umbral conservador de Bonferroni de dos familias $\alpha / (2J)$ sobre los $J$ predictores declarados (`bonferroni_family=2` por defecto, evitando falsos descubrimientos entre pruebas de media y de varianza).
  - Si ningún predictor supera el umbral primario de medias o asociación, la Etapa 1 aplica la prueba robusta de **Brown-Forsythe** (prueba de Levene centrada en medianas por clase, *Levene, 1960; Brown & Forsythe, 1974*) sobre variables continuas y ordinales para detectar heterogeneidad pura de varianza.
- **Etapa 2: QDA estable de Citardauq ($K = 2$) y barrido híbrido de Gini ($K > 2$):**
  - Para objetivos binarios ($K = 2$), QUEST obtiene la frontera univariada de **Análisis Discriminante Cuadrático (QDA)** $\ell_1(x) - \ell_0(x) = 0$ empleando **varianzas ponderadas de confiabilidad de Kish** invariantes a escala *(Kish, 1965; Heeringa, West & Berglund, 2010)* calculadas mediante acumulación desplazada numéricamente estable *(Chan, Golub & LeVeque, 1983)* y log-odds ajustados por costes y probabilidades a priori $\ln\bigl(\frac{C(1,0)\pi_1}{C(0,1)\pi_0}\bigr)$.
  - Para evitar cancelación catastrófica de punto flotante cuando $s_0^2 \approx s_1^2$ (lo que hace $A = 1/s_0^2 - 1/s_1^2 \approx 0$), TreeGov resuelve $A x^2 + B x + C = 0$ mediante la **fórmula cuadrática numéricamente estable de Citardauq** *(Press et al., 2007 §5.6)*: $q = -\frac{1}{2}(B + \operatorname{sign}(B)\sqrt{B^2 - 4AC})$, $r_1 = q/A$, $r_2 = C/q$, aceptando la raíz ubicada dentro del intervalo entre medias $[\min(m_0, m_1), \max(m_0, m_1)]$ (con respaldo seguro al punto medio ponderado).
  - Para objetivos multiclase ($K > 2$), la Etapa 1 se generaliza naturalmente a ANOVA $F$ de $K$ grupos / Brown-Forsythe / $\chi^2$ de dimensión $c \times K$, mientras que la Etapa 2 ejecuta un barrido binario de reducción de Gini sensible a costes y probabilidades a priori sobre el predictor ganador insesgado. En nominales con $c > 10$ categorías aplica ordenamiento supervisado por tasa consistente con C&RT.

### 4.5 Decisiones transversales de gobernanza, regularización probabilística e ingeniería de variables

1. **Regularización / suavizado bayesiano de Jeffreys y piso BCBS CRE 32.4 *(Jeffreys, 1946; BCBS CRE 32.4)*:** En carteras de bajo incumplimiento, una hoja empírica con $0$ incumplimientos entre $n$ observaciones estimaría ingenuamente $\text{PD} = 0\%$, produciendo log-odds infinitos y vulnerando la prudencia IRB.
   - En modo `BANKING`, TreeGov aplica la media posterior invariante de Jeffreys $\text{Beta}(\frac{1}{2}, \frac{1}{2})$, $\hat{p} = \frac{k + 0.5}{n + 1.0}$ (generalizada simétricamente a $\frac{k_c + 0.5}{n + 0.5 K}$ para $K$ clases) y exige el piso no soberano **BCBS CRE 32.4** ($\ge 0.05\%$, configurable en $[0.05\%, 20\%]$).
   - En conjunto, estos producen una **PD estimada genérica por segmento (suavizada y con piso prudencial)**, mientras la calibración empírica se evalúa por separado mediante Hosmer-Lemeshow y el Puntaje Brier. En modo `RESEARCH`, ambas transformaciones se desactivan para reportar frecuencias empíricas puras $k/n$.
2. **Particionamiento estratificado exacto (cuotas de Hamilton–Hare y balanceo ponderado LPT, *Graham, 1969; Kohavi, 1995*):** Una partición aleatoria simple puede distorsionar tasas de eventos poco frecuentes. TreeGov calcula conteos enteros exactos por clase mediante el **método clásico de reparto de resto mayor de Hamilton–Hare** (atribuido a Alexander Hamilton, 1792, y Thomas Hare, 1859), asignando primero las partes enteras $\lfloor Q_j \rfloor$ con $Q_j = N_j \cdot p_{\text{train}}$ y distribuyendo las unidades restantes en orden descendente de residuos fraccionarios para garantizar una suma exacta igual a $N_{\text{train}}$. Cuando existe columna de pesos muestrales, usted puede activar la **estratificación por masa ponderada (`stratify_by="weight"`)**, basada en planificación determinista LPT *(Graham, 1969)* para balancear la exposición acumulada entre muestras y pliegues con diagnósticos explícitos de deriva.
3. **Imputación antifugas y pisos estrictos `min_child_size`:** Los estadísticos de imputación (media o mediana en continuas; moda determinista de entrenamiento en ordinales y nominales) se estiman **estrictamente sobre filas de entrenamiento** y se congelan en archivos `.tgproj` y exportaciones SQL `COALESCE`. Asimismo, `min_child_size` (y `min_child_weight`) actúa como **piso absoluto de rechazo por rama**: TreeGov jamás fusiona silenciosamente una rama subdimensionada con una hermana, asegurando plena correspondencia entre la partición reportada y la ejecutada.
4. **Exclusión deliberada de `WOE` / `IV` en favor de variables estimadas por segmento con prefijos `pd` y `logit_pd`:** *Weight of Evidence* (`WOE`) e *Information Value* (`IV`) dependen de la tasa base muestral $p_0$, fallan cuando algún tramo presenta $0$ eventos o $0$ no eventos y fomentan selección univariada sin disciplina de escala probabilística. TreeGov excluye deliberadamente `WOE`/`IV` y exporta en su lugar probabilidades estimadas por segmento en entrenamiento (prefijo `pd`) y log-odds con acotación segura (prefijo `logit_pd`, igual a $\ln\bigl(\frac{p}{1 - p}\bigr)$); por ejemplo, para la variable `edad`, TreeGov genera `pd_edad` y `logit_pd_edad`.
   - **Equivalencia algebraica y control de optimismo:** La identidad algebraica $\text{WOE}_i = \text{logit}(p_i) - \text{logit}(p_0)$ se cumple salvo un desplazamiento constante del intercepto bajo convenciones consistentes de discretización, suavizado y piso. Dado que las columnas exportadas con prefijos `pd` y `logit_pd` son transformaciones supervisadas ajustadas en Entrenamiento, los modelos posteriores construidos sobre ellas deben evaluarse igualmente en datos independientes OOS/OOT (o fuera de pliegue) para controlar el optimismo.

### 4.6 Matriz de decisión: «¿Qué algoritmo debo elegir?»

| Dimensión | <img class="tg-icon" src="../treegov/gui/resources/icons/engine-chaid.svg" width="16" height="16" alt=""/> **CHAID** | <img class="tg-icon" src="../treegov/gui/resources/icons/engine-chaid-exhaustive.svg" width="16" height="16" alt=""/> **Exhaustive CHAID** | <img class="tg-icon" src="../treegov/gui/resources/icons/engine-crt.svg" width="16" height="16" alt=""/> **C&RT** | <img class="tg-icon" src="../treegov/gui/resources/icons/engine-quest.svg" width="16" height="16" alt=""/> **QUEST** |
|---|---|---|---|---|
| **Cita primaria** | Kass (1980) | Biggs, de Ville & Suen (1991) | Breiman et al. (1984) | Loh & Shih (1997) |
| **Aridad de corte** | Multicamino ($\ge 2$) | Multicamino ($\ge 2$) | Estrictamente binario ($2$) | Estrictamente binario ($2$) |
| **Sesgo de selección** | Corregido por Bonferroni | Corregido por Bonferroni | Voraz (favorece alta cardinalidad) | **Insesgado** (inferencia en dos etapas) |
| **Valores faltantes** | Imputación / tramo | Imputación / tramo | Imputación + **subrogados ponderados ($\lambda_w$)** | Imputación de entrenamiento |
| **Poda CCP y 1-SE** | Prepoda ($\alpha_{\text{split}}$) | Prepoda ($\alpha_{\text{split}}$) | **CCP completa + $m$-SE de Breiman** | **CCP completa + $m$-SE de Breiman** |
| **Costes / *Priors* activos** | Asignación terminal | Asignación terminal | **Crecimiento, poda y terminal** | **Etapa 2, poda y terminal** |
| **Multiclase ($K \ge 3$)** | Nativo $I \times K$ $\chi^2$ / $G^2$ | Nativo $I \times K$ $\chi^2$ / $G^2$ | Gini, **Twoing**, **Ordered Twoing** | ANOVA/$\chi^2$ de $K$ grupos + barrido Gini |
| **Cortes continuos propios** | **Sí** (`2`–`100` tramos / hasta `99` cortes) | **Sí** (`2`–`100` tramos / hasta `99` cortes) | Puntos medios óptimos exactos | QDA de Citardauq / barrido exacto |
| **Tiempos empíricos verificados** | `0.8 s` (`45k × 17` *Bank Marketing*, `AUC 0.801`) | `2.8 s` (`30k × 25` *Taiwan Credit*, `AUC 0.767`) | `14.4 s` (`595k × 58` *Porto Seguro* `119.6 MB`, costes 10:1 + 2 subrogados) | `0.4 s` (`150k × 11` *Give Me Some Credit*, `AUC 0.805`) |
| **Casos de uso idóneos** | Matrices compactas multitramo, discretización univariada, claridad en comité | Curvas de riesgo en U o no monótonas, nominales complejas | Riesgo crediticio desbalanceado con costes asimétricos, subrogados ante nulos, parsimonia 1-SE, Twoing multiclase | Carteras mixtas continuas y categóricas donde importan selección insesgada y velocidad |

> **Recomendación (flujo práctico de selección de modelo):** Comience con el **Estudio de Cribado Univariado** empleando `CHAID` o `Exhaustive CHAID` para auditar tramos monótonos en todos los predictores, entrene un modelo Campeón en `C&RT` (con poda 1-SE o matriz asimétrica FN:FP) o `CHAID`, y contrástelo contra un Retador insesgado en `QUEST` o motor alternativo dentro de **Comparación Champion-Challenger** sobre exactamente la misma población enrutada.

---

## 5. Flujo guiado de modelado en 5 pasos y opciones avanzadas

Abra cualquier conjunto de datos del Grupo 1 mediante **Archivo > Abrir dataset** (`Ctrl+O`) y lance el asistente guiado desde **Árbol > Entrenar** (`F5`) o **Archivo > Nuevo árbol** (`Ctrl+N`).

### Paso 1 de 5: Algoritmo de crecimiento

El **Catálogo de algoritmos** en dos columnas enumera cada motor de caja blanca registrado a la izquierda y presenta su ficha técnica completa a la derecha: cita académica primaria arbitrada, aridad de partición, tipos de variable objetivo admitidos, capacidades activas (poda, subrogados, crecimiento sensible a costes, probabilidades a priori, intervalos personalizados) y notas de gobernanza MRM.

![Asistente de modelado Paso 1 — Catálogo de algoritmos en 2 columnas](../treegov/gui/resources/manual/es/04_wizard_step1_algorithm.png)

### Paso 2 de 5: Objetivo y variables

Defina los roles de cada columna e inspeccione sus distribuciones antes de escoger predictores:

![Asistente de modelado Paso 2 — Objetivo, etiquetas de clase, pesos, filtro de población y tabla de variables](../treegov/gui/resources/manual/es/05_wizard_step2_target_variables.png)

- **Variable objetivo:** admite objetivos binarios (`0`/`1` así como etiquetas arbitrarias no nulas de dos clases de texto o numéricas, por ejemplo `'Yes'`/`'No'`, `'no'`/`'yes'` o `1`/`2`) y objetivos categóricos multiclase ($K \ge 2$). La variable objetivo seleccionada se fija automáticamente en la Fila 1 de la tabla de resumen de variables.
- **Clase de interés / evento y etiquetas editables:** elija la clase de evento de interés (TreeGov sugiere automáticamente la clase minoritaria y muestra una alerta MRM ámbar no bloqueante si se selecciona una clase mayoritaria $> 50\%$) y edite etiquetas legibles (por ejemplo, `Incumplimiento` / `Cumplimiento`). Esas etiquetas exactas se propagan a las tarjetas de nodo, tablas de Ganancias, Matrices de Clasificación Errónea e informes HTML5.
- **Columna de pesos muestrales (opcional):** asigne una columna numérica estrictamente positiva de pesos (habilitada en los 4 motores, incluido QUEST). Los pesos no positivos o faltantes disparan una validación en línea inmediata.
- **Filtro de población (opcional):** excluya cuentas indeterminadas, con historial insuficiente o sin desempeño antes del particionado seleccionando una columna `population_col` numérica o de texto y eligiendo los valores válidos (*OK*) mediante **Configurar valores**. Las columnas poblacionales numéricas comparan limpiamente representaciones enteras y flotantes (p. ej., `1` y `1.0`), excluyen siempre los valores nulos y sellan el filtro en la huella SHA-256.
- **Tabla de variables y Definir variable:** revise tipos inferidos, conteos válidos y faltantes, cardinalidad y avisos de baja cardinalidad ($\le 10$ enteros distintos). Pulse **Definir variable** (o **Árbol > Definir variable**, `Ctrl+Shift+V`) para examinar frecuencias válidas y faltantes, ajustar niveles de medición (`Continuo`, `Ordinal`, `Nominal`, `Ignorar`) o configurar intervalos CHAID de todas las variables desde un único diálogo maestro-detalle.

### Paso 3 de 5: Predictores e intervalos personalizados

Seleccione los predictores candidatos y, en CHAID / Exhaustive CHAID, personalice los puntos de corte de variables continuas:

![Asistente de modelado Paso 3 — Lista doble de predictores e intervalos CHAID](../treegov/gui/resources/manual/es/06_wizard_step3_predictors.png)

- **Modo de selección:** alterne entre **Personalizado** (predeterminado, con selección controlada en doble lista mediante botones de traslado múltiple o doble clic —el lugar correcto para excluir columnas identificadoras como `id_cliente`—) y **Todas las demás** (incluye automáticamente toda columna elegible que no esté reservada como objetivo, peso o filtro poblacional).
- **Iconos de nivel de medición:** cada variable muestra su icono semántico: <img class="tg-icon" src="../treegov/gui/resources/icons/type-continuous.svg" width="16" height="16" alt=""/> **Continua**, <img class="tg-icon" src="../treegov/gui/resources/icons/type-ordinal.svg" width="16" height="16" alt=""/> **Ordinal** o <img class="tg-icon" src="../treegov/gui/resources/icons/type-nominal.svg" width="16" height="16" alt=""/> **Nominal**.
- **Intervalos continuos personalizados (`Intervalos`):** se habilita siempre que el motor activo sea **CHAID** o **Exhaustive CHAID** y esté resaltado un predictor **Continuo**.

![Cortes continuos personalizados para CHAID / Exhaustive CHAID](../treegov/gui/resources/manual/es/07_dialog_custom_intervals.png)

En el diálogo de **Intervalos**, usted puede mantener **Intervalos automáticos por cuantiles** (`2` a `100` tramos / hasta `99` cortes, `10` tramos por defecto) o cambiar a **Cortes personalizados** para editar directamente intervalos semiabiertos $(a, b]$ (`-Inf` hasta `c1`, `(c1, c2]`, …, `> ck`), añadir o eliminar cortes o restablecer los cuantiles empíricos. TreeGov valida en tiempo real la finitud y la monotonicidad estrictamente creciente antes de aceptar los cambios.

### Paso 4 de 5: Esquema de validación

Seleccione uno de los tres regímenes explícitos de validación:

![Asistente de modelado Paso 4 — Esquema de validación (Holdout, CV K-Fold, Sin validación)](../treegov/gui/resources/manual/es/08_wizard_step4_validation.png)

1. ***Holdout* estratificado (Entrenamiento / Prueba OOS):** configure el porcentaje de entrenamiento (`50%`–`90%`, por defecto `70%`) y la semilla aleatoria determinista (`42`). Utiliza cuotas exactas de Hamilton-Hare ($Q_j = N_j \cdot p_{\text{train}}$) por defecto; cuando existe una columna de pesos muestrales, puede activar la **estratificación ponderada por masa (`stratify_by="weight"`)** basada en balanceo determinista LPT con diagnóstico automático de deriva ponderada.
2. **Validación cruzada $K$-Fold estratificada (CV):** elija $K \in [2, 20]$ (por defecto `5`, *Kohavi, 1995*). Cada pliegue ejecuta imputación estrictamente ajustada en entrenamiento libre de fugas y reporta media y desviación estándar fuera de pliegue en métricas de discriminación y calibración.
3. **Sin validación (100% entrenamiento; solo exploratorio):** emplea todas las filas elegibles en la inducción del árbol (`n_test = 0`). TreeGov despliega alertas MRM permanentes y no descartables (`SIN VALIDACIÓN`) en el Paso 4, Resumen, Inspector HUD y Validación y Estabilidad, bloquea la evaluación interna OOS y la poda automatizada 1-SE, y mantiene habilitada la carga de una cohorte externa **Fuera de tiempo (OOT)** para evaluación independiente.

### Paso 5 de 5: Gobernanza, reglas de parada y opciones avanzadas

Defina el régimen de gobernanza, ajuste las reglas de parada y revise la Tarjeta de Resumen de Configuración antes de pulsar **Finalizar**:

![Asistente de modelado Paso 5 — Gobernanza en dos modos y resumen de configuración](../treegov/gui/resources/manual/es/09_wizard_step5_governance.png)

- **Dos modos oficiales de gobernanza:**
  - <img class="tg-icon" src="../treegov/gui/resources/icons/gov-banking.svg" width="16" height="16" alt=""/> `BANKING` **(Regulatorio, predeterminado):** mantiene bloqueado el suavizado bayesiano de Jeffreys ($\alpha = 0.5$) y aplica un piso prudencial configurable de PD en $[0.0005, 0.2000]$ (por defecto `0.0005`, mínimo no soberano BCBS CRE 32.4).
  - <img class="tg-icon" src="../treegov/gui/resources/icons/gov-research.svg" width="16" height="16" alt=""/> `RESEARCH` **(Exploratorio):** reporta frecuencias empíricas crudas $k/n$ sin piso de PD y adapta la terminología del espacio de trabajo hacia rótulos estadísticos neutros.
- **Reglas de parada de crecimiento (accesibles en `Opciones avanzadas`):** configure `Profundidad máxima` (indique **`0`** para iniciar con un único nodo raíz y construir el árbol interactivamente paso a paso), `Tamaño mínimo de padre`, `Tamaño mínimo de hijo` y `Peso mínimo de hijo` opcional (activo cuando hay columna de pesos).
- **Opciones avanzadas dinámicas (`Ctrl+Shift+A`):** adapta sus pestañas automáticamente a las capacidades registradas del motor seleccionado:
  - **Reglas de parada:** `Profundidad máxima`, `Tamaño mínimo de padre`, `Tamaño mínimo de hijo`, `Peso mínimo de hijo`.
  - **Parámetros del motor:** controles propios del motor (`C&RT`: Gini / Twoing / Ordered Twoing, `min_impurity_decrease`, `max_exhaustive_cardinality`, `max_surrogates`; `CHAID` / `Exhaustive CHAID`: $\alpha_{\text{merge}}$, $\alpha_{\text{split}}$, $\chi^2$ de Pearson frente a razón de verosimilitud $G^2$, repartición de grupos compuestos, ajuste Bonferroni en espacio logarítmico; `QUEST`: $\alpha$ de Etapa 1, familia Bonferroni, restricción de raíz QDA).
  - **Poda (C&RT / QUEST):** active la **Poda automatizada 1-SE** (regla $m$-SE, *Breiman et al., 1984 §3.4.3, §11.5*) seleccionando riesgo mínimo en validación (`0-SE`) o el subárbol más parsimonioso dentro de $m$ errores estándar (`0.00`–`2.50`, por defecto `1.00`).
  - **Prob. a priori (C&RT / QUEST):** elija probabilidades a priori **Empíricas (Entrenamiento)**, **Equiprobables** o **Personalizadas**, más la opción de **probabilidades a priori alteradas de Breiman** (`adjust_priors_by_costs`).
  - **Costes (C&RT / QUEST):** configure una **Matriz activa de costes de clasificación errónea** $K \times K$ (filas Observado × columnas Predicho) con conmutador de simetría y restablecimiento en un clic. Los costes no uniformes y las probabilidades a priori gobiernan el crecimiento, el riesgo de poda y la asignación terminal de mínimo coste esperado **preservando estrictamente las estimaciones suavizadas y con piso de PD por hoja** y el piso de Basilea; toda configuración activa queda registrada deterministamente en la huella SHA-256 `params_fingerprint`.

![Opciones avanzadas — Matriz activa de costes de clasificación errónea](../treegov/gui/resources/manual/es/10_dialog_advanced_options.png)

---

## 6. Modelado con variables objetivo multiclase ($K \ge 3$)

TreeGov admite variables objetivo multicategoría ($K \ge 3$) de extremo a extremo en los cuatro motores, visualizaciones de escritorio, puntuación por lotes, interfaz `Session` en Python y herramientas MCP locales. Entre sus aplicaciones prácticas destacan la **clasificación por estadios de morosidad** (*Vigente / Mora temprana 30–89 días / Incumplimiento 90+ días*), la **segmentación comercial por niveles de producto o grado de riesgo** (*Nivel A / Nivel B / Nivel C*), la **severidad de siniestros en seguros** y la **taxonomía científica** (ilustrada a continuación sobre el conjunto público UCI *Iris* con `Iris-setosa`, `Iris-versicolor` e `Iris-virginica`).

![Árbol multiclase (K = 3) de Iris en modo RESEARCH empleando C&RT Twoing](../treegov/gui/resources/manual/es/27_multiclass_research_tree.png)

### ¿Cómo particiona nodos multiclase cada motor de caja blanca?

- **CHAID y Exhaustive CHAID:** construyen de forma nativa tablas de contingencia completas $I \times K$ y fusionan categorías mediante pruebas por pares $2 \times K$ de $\chi^2$ o $G^2$ bajo controles exactos de Cochran y Bonferroni en espacio logarítmico.
- **C&RT (Gini frente a Twoing y Ordered Twoing):**
  - `gini` minimiza directamente $1 - \sum_{k=1}^{K} p_k^2$, privilegiando cortes que aíslan rápidamente una clase pura.
  - `twoing` *(Breiman et al., 1984 §4.3.2)* agrupa las $K$ clases en dos superclases balanceadas en los niveles altos (como se aprecia en la Figura 27, donde `petal_length <= 2.45` separa limpiamente `Iris-setosa` de `{Iris-versicolor, Iris-virginica}`, y `petal_length <= 4.75` separa las dos especies restantes).
  - `ordered_twoing` *(Breiman et al., 1984 §4.3.3)* respeta el orden ascendente natural de las clases en objetivos ordinales multietapa (p. ej., *Vigente < Mora temprana < Incumplimiento*).
- **QUEST ($K > 2$):** conserva la selección insesgada en Etapa 1 mediante ANOVA $F$ de $K$ grupos, prueba de Brown-Forsythe de $K$ grupos y $\chi^2$ de Pearson de dimensión $c \times K$, combinada con un barrido binario de reducción de Gini en Etapa 2 sensible a costes y probabilidades a priori sobre el predictor elegido.

### Lectura de tarjetas multiclase, matrices de confusión y métricas

- **Tarjetas de nodo multifila y vectores de probabilidad:** cada tarjeta muestra una fila por clase (con sus etiquetas legibles configuradas, participación porcentual y conteo) junto con una barra proporcional multicolor en la base. La fila correspondiente a la clase predicha por Bayes aparece sutilmente resaltada.
- **Matriz de Clasificación Errónea $K \times K$ y costes asimétricos:** abra **Ganancias y Riesgos > Riesgos** para auditar la matriz completa $K \times K$ con etiquetas reales junto con el **Riesgo Estimado**, el **Error Estándar (SE)** y la **Exactitud** global (Figura 28). En **Opciones avanzadas > Costes**, usted puede definir penalizaciones diferenciadas $C(j, i)$ para cada par de clase real $j$ y clase predicha $i$ (por ejemplo, penalizar mucho más clasificar *Incumplimiento* como *Vigente* que clasificar *Mora temprana* como *Incumplimiento*).

![Matriz de Clasificación Errónea multiclase 3x3 (Iris-virginica, Iris-setosa, Iris-versicolor)](../treegov/gui/resources/manual/es/28_multiclass_confusion_matrix.png)

- **Discriminación multiclase, calibración y clase de interés (alineado con `treegov/core/validation.py`):**
  - **AUC y Gini multiclase *(Hand & Till, 2001)*:** media aritmética exacta **por pares uno contra uno (OvO)** $M$ sobre los $\binom{K}{2}$ pares de clases $(i, j)$ (con cada par simetrizado como $\frac{1}{2}(\hat{A}_{i|j} + \hat{A}_{j|i})$), y $\text{Gini} = 2M - 1$ (devolviendo `None` limpiamente si alguna clase tiene masa cero).
  - **KS multiclase *(Massey, 1951)*:** extensión conservadora de **peor caso por pares simetrizados**, calculada como $\min_{i < j} \frac{1}{2}(\text{KS}_{i|j} + \text{KS}_{j|i})$ sobre todos los pares de clases.
  - **Puntaje Brier e Índice de habilidad multiclase *(Brier, 1950)*:** puntaje Brier sobre el vector completo de $K$ probabilidades con el factor estándar $\frac{1}{2}$, $\text{BS} = \frac{1}{2N}\sum_{i=1}^{N}\sum_{k=1}^{K}(p_{ik} - Y_{ik})^2$, contrastado frente a la referencia climatológica $\text{BS}_{\text{ref}} = \frac{1}{2}\sum_{k=1}^{K} \pi_k (1 - \pi_k)$.
  - **PR-AUC multiclase *(Davis & Goadrich, 2006)*:** *Average Precision* escalonado en promedio micro (*micro-average*) agrupado sobre los $N \cdot K$ pares `(observación, clase)`.
  - **Curvas ROC y Clase de interés:** las curvas uno contra el resto por clase se exponen en `roc_per_class`, mientras que las vistas principales de Ganancias, ROC y Lift siguen la **Clase de interés** elegida (Clase 0, p. ej., `Iris-virginica` en la Figura 27 o `Incumplimiento` en un modelo de morosidad de 3 estados).
  - **Alcance binario de Hosmer-Lemeshow:** la prueba de bondad de ajuste Hosmer-Lemeshow es **exclusivamente binaria por diseño**: devuelve `None` para $K > 2$, dado que las extensiones multinomiales *(Fagerland, Hosmer & Bofin, 2012)* fueron evaluadas y excluidas.
- **Puntuación por lotes (`treegov_pd_vector`) y restricciones binarias:** durante la **Puntuación por lotes**, cada fila puntuada incluye `treegov_pd` (probabilidad de la clase de interés) **y** `treegov_pd_vector` (arreglo JSON con las $K$ probabilidades que suman `1.0`). La calculadora prudencial **ECL IFRS 9** permanece estrictamente restringida a carteras crediticias binarias en modo `BANKING` y se bloquea automáticamente en modelos multiclase o `RESEARCH`.

---

## 7. Demostración paso a paso en modo `RESEARCH` (uso no bancario)

TreeGov no se limita al riesgo crediticio. Su modo oficial `RESEARCH` ofrece el mismo rigor estadístico de caja blanca, edición interactiva por nodo y exportaciones reproducibles `.tgproj` / SQL / Python para **analítica de mercadotecnia, bioestadística, estratificación clínica, seguros y ciencias sociales**, completamente libre de jerga bancaria y pisos prudenciales de Basilea.

### Recorrido práctico (conversión en mercadotecnia o clasificación científica)

Considere a un analista que segmenta la conversión de una campaña comercial sobre una cartera pública de mercadotecnia (como UCI *Bank Marketing*, `45,211 × 17`, objetivo `'no'`/`'yes'`) o clasifica especies botánicas (UCI *Iris*, `150 × 5`, Figuras 27 y 28):

1. **Cargar el conjunto de datos (`Ctrl+O`):** abra el archivo `.csv` o `.parquet` mediante **Archivo > Abrir conjunto de datos**. TreeGov detecta automáticamente separadores de punto y coma (`;`) frecuentes en archivos europeos de mercadotecnia y reconoce etiquetas binarias de texto (`'no'`/`'yes'`) o multiclase sin recodificación manual.
2. **Ejecutar el asistente guiado (`F5`):**
   - **Paso 1:** elija <img class="tg-icon" src="../treegov/gui/resources/icons/engine-chaid.svg" width="16" height="16" alt=""/> **CHAID** (para cohortes multicamino compactas de mercadotecnia) o <img class="tg-icon" src="../treegov/gui/resources/icons/engine-crt.svg" width="16" height="16" alt=""/> **C&RT** con `criterion="twoing"` (para clasificación científica multiclase).
   - **Paso 2:** seleccione la variable objetivo (`y` o `target`), escoja el desenlace focal (`'yes'` o `Iris-virginica`) y asigne etiquetas legibles (`Suscrito` / `No suscrito`, o `Iris-setosa` / `Iris-versicolor` / `Iris-virginica`).
   - **Paso 3:** seleccione los predictores explicativos en la lista doble (excluyendo identificadores de registro o variables posteriores al desenlace).
   - **Paso 4:** seleccione ***Holdout* estratificado (70/30)** o **Validación cruzada 5-Fold estratificada** con semilla fija (`42`) para garantizar reproducibilidad científica.
   - **Paso 5:** active el modo <img class="tg-icon" src="../treegov/gui/resources/icons/gov-research.svg" width="16" height="16" alt=""/> `RESEARCH`. Verifique en la Tarjeta de Resumen que figuren `Suavizado de Jeffreys: Desactivado` y `Piso de PD: Ninguno`, y pulse **Finalizar**.
3. **Evaluar y exportar:** pulse `Ctrl+Shift+E` para evaluar desempeño OOS o CV, inspeccione el lienzo con encabezados neutros, los gráficos de Ganancias/Lift y la Matriz de Clasificación Errónea $K \times K$, guarde el proyecto reproducible `.tgproj` (`Ctrl+S`) y exporte reglas limpias en Python o SQL (`Alt+4`).

### Diferencias exactas de comportamiento: `BANKING` frente a `RESEARCH`

| Característica / Control de gobernanza | <img class="tg-icon" src="../treegov/gui/resources/icons/gov-banking.svg" width="16" height="16" alt=""/> Modo `BANKING` (predeterminado) | <img class="tg-icon" src="../treegov/gui/resources/icons/gov-research.svg" width="16" height="16" alt=""/> Modo `RESEARCH` |
|---|---|---|
| **Estimador de probabilidad por hoja** | Suavizado bayesiano de Jeffreys ($\alpha = 0.5$) bloqueado | Frecuencias empíricas crudas $k/n$ (sin suavizado) |
| **Piso prudencial de PD** | Exigido $\ge 0.05\%$ (BCBS CRE 32.4, configurable hasta `20%`) | Ninguno (`pd_floor = None`) |
| **Color de encabezados de nodo** | Bandas de riesgo relativo a $r_0$ (Azul / Verde / Ámbar / Rojo) | Encabezado científico neutro uniforme en todos los nodos |
| **Vocabulario de la estación** | `PD`, `Tasa de malos`, `Validación y MRM` | `Tasa de evento`, `Eventos`, `Análisis`, `Validación` |
| **Justificación en edición interactiva** | Obligatoria (`>= 10` caracteres + categoría canónica) | Opcional (se sigue trazando en `.tgproj` y huella SHA-256 `-iN`) |
| **Bloque de auditoría en Reglas** | Obligatorio y bloqueado en los 6 formatos de reglas | Conmutador opcional en el panel de Reglas |
| **Calculadora ECL IFRS 9** | Habilitada (carteras crediticias binarias) | Oculta y bloqueada automáticamente (alcance regulatorio bancario) |
| **Comparación Champion-Challenger mixta** | Muestra **advertencia ámbar de gobernanza mixta** si se contrasta con un árbol `RESEARCH` | Muestra **advertencia ámbar de gobernanza mixta** si se contrasta con un árbol `BANKING` |
| **Reproducibilidad y antifugas** | Huella SHA-256 íntegra, imputación solo en entrenamiento, bloqueo de solo lectura en OOS/OOT | Idéntica huella SHA-256, imputación solo en entrenamiento y bloqueo de solo lectura en OOS/OOT |

---

## 8. Edición interactiva por nodo, poda y proyectos `.tgproj`

TreeGov integra sin fisuras la inducción estadística automatizada con la **construcción interactiva paso a paso y el refinamiento por nodo**, respaldados por gobernanza MRM obligatoria e historial reversible de deshacer/rehacer.

### Inicio desde un nodo raíz o refinamiento de cualquier modelo entrenado

Para construir un árbol manualmente desde cero, establezca **`Profundidad máxima = 0`** en Opciones avanzadas para obtener un modelo auditado de solo nodo raíz (`Nodo 0`), o parta de cualquier árbol entrenado mientras la muestra de **Entrenamiento** esté activa. Todas las acciones de edición interactiva son accesibles desde el menú superior **Árbol** y mediante clic derecho sobre cualquier tarjeta de nodo en el lienzo.

### Las 9 acciones estructurales interactivas

| Acción estructural | Alcance | Comportamiento estadístico y visual |
|---|---|---|
| **Crecer árbol un nivel** | Todo el árbol | Expande cada hoja elegible un nivel óptimo adicional bajo las reglas de parada vigentes |
| **Quitar Un Nivel del Árbol** | Todo el árbol | Colapsa el nivel de corte más profundo del árbol devolviéndolo a hojas |
| **Crecer Rama** | Hoja seleccionada | Induce un subárbol óptimo descendente a partir de la hoja seleccionada |
| **Quitar Rama** | Nodo interno seleccionado | Colapsa todos los descendientes del nodo seleccionado convirtiéndolo nuevamente en hoja terminal |
| **Seleccionar Predictor** | Cualquier nodo seleccionado | Ordena cada predictor elegible en ese nodo por su estadístico para aplicar un corte alternativo con sentido de negocio |
| **Seleccionar Subrogado** | Nodo interno (C&RT) | Promueve una partición sustituta ponderada persistente ($\lambda_w$) como partición principal |
| **Definir División** | Cualquier nodo seleccionado | Permite definir umbrales continuos exactos, límites ordinales contiguos o grupos nominales disjuntos con vista previa en vivo de conteos en Entrenamiento |
| **Mover nodo a la izquierda** | Hijo categórico o discretizado | Intercambia visualmente la rama con su hermana izquierda sin alterar el enrutamiento, las probabilidades ni las predicciones (bloqueado en cortes binarios numéricos fijos `<=` / `>`) |
| **Mover nodo a la derecha** | Hijo categórico o discretizado | Intercambia visualmente la rama con su hermana derecha sin alterar el enrutamiento, las probabilidades ni las predicciones (bloqueado en cortes binarios numéricos fijos `<=` / `>`) |

### Utilidades adicionales del menú contextual del nodo

Al hacer clic derecho sobre cualquier nodo del lienzo también dispone de cuatro utilidades diagnósticas inmediatas (activas incluso en muestras de Prueba u OOT, salvo la poda):
1. **Podar rama:** solicita justificación MRM (obligatoria en `BANKING`) y colapsa el subárbol del nodo interno seleccionado.
2. **Inspeccionar casos (Visor de Datos):** cambia directamente a la subpestaña **Visor de Datos** filtrada exclusivamente a las observaciones enrutadas al nodo o nodos seleccionados.
3. **Ver reglas (Subárbol):** cambia directamente a la subpestaña **Reglas** mostrando el código productivo acotado al subárbol elegido.
4. **Copiar resumen del nodo:** copia al portapapeles un resumen TSV estructurado con población, tasa de evento, impureza y regla de partición del nodo.

### Selección de un predictor alternativo

El diálogo **Seleccionar predictor** evalúa cada predictor candidato sobre el subconjunto exacto de Entrenamiento enrutado al nodo seleccionado, presentando tipo de variable, valor del estadístico ($\Delta I$, $\chi^2$, $G^2$ o estadístico Etapa 1 de QUEST), valor $p$ ajustado o ganancia de impureza, número de ramas resultantes y vista previa del corte. Los predictores no elegibles (constantes en el nodo, tamaño mínimo de hijo insuficiente o sin partición válida) se muestran deshabilitados con su motivo explícito.

![Diálogo Seleccionar predictor — Predictores candidatos ordenados y banda de justificación MRM](../treegov/gui/resources/manual/es/11_dialog_select_predictor.png)

### Definición manual de un corte

El diálogo **Definir División** se adapta automáticamente al nivel de medición del predictor elegido y a la aridad del motor activo (estrictamente binario para `C&RT`/`QUEST`, multicamino para `CHAID`/`Exhaustive CHAID`):
- **Continuo:** campos numéricos con punto decimal acotados al rango observado del nodo y referencia visible de deciles.
- **Ordinal:** tabla ordenada de categorías con fronteras conmutables que preservan agrupaciones ordinales contiguas.
- **Nominal:** paneles de agrupación por rama que exigen cobertura completa y disjunta de todas las categorías observadas en el nodo.

Antes de pulsar **Aplicar**, la tabla **Vista previa en vivo del corte** calcula el conteo exacto de filas de Entrenamiento por rama hija y valida todas las restricciones de parada (`min_child_size`, `min_child_weight`, ramas no vacías y umbrales estrictamente crecientes).

> **Ejemplo práctico de monotonicidad MRM (3 pasos):**
> 1. Suponga que una rama CHAID muestra una inversión no monótona del riesgo entre tramos de edad del solicitante (por ejemplo, un tramo intermedio cae por debajo de un tramo mayor contiguo por baja densidad muestral).
> 2. Haga clic derecho sobre el nodo padre, invoque **Definir División**, consolide el corte invertido en una frontera de edad monótona, elija la categoría canónica ***Monotonicidad*** en la Banda de justificación MRM y redacte un sustento técnico breve (al menos 10 caracteres).
> 3. Pulse **Aplicar**: TreeGov registra la intervención, añade `-i1` a la huella SHA-256 en la Bitácora de auditoría y marca las evaluaciones OOS/OOT como desactualizadas hasta reevaluar (`Ctrl+Shift+E`).

![Definir División — Editor de umbrales, conteos por rama en vivo y justificación MRM](../treegov/gui/resources/manual/es/12_dialog_define_split.png)

### Poda coste-complejidad y poda automatizada 1-SE

Abra **Árbol > Podar árbol** (`Ctrl+Shift+P`) para examinar la secuencia completa de poda coste-complejidad (CCP) *(Breiman et al., 1984 §3.4.3)*, mostrando el árbol base sin podar $T_0$ junto con el parámetro de complejidad $\alpha$, el número de hojas terminales y el riesgo de resustitución $R(T)$ de cada subárbol anidado:
- **Poda manual de subárbol:** seleccione cualquier fila de la secuencia CCP y pulse **Aplicar poda**, o pulse **Restaurar árbol sin podar** para volver limpiamente a $T_0$.
- **Poda automatizada $m$-SE de Breiman:** ajuste el multiplicador de error estándar $m \in [0.00, 2.50]$ (por defecto `1.00`) y pulse **Poda automática (m-SE)** —o invoque directamente **Árbol > Crecer Árbol y Podar (1-SE)**— para seleccionar el subárbol más compacto dentro de $m$ errores estándar del riesgo mínimo en *holdout* o validación cruzada. Tenga en cuenta que `holdout` (error estándar a nivel de observación) y `cv_kfold` (error estándar fuera de pliegue entre pliegues) emplean bases de evaluación distintas cuyos errores estándar no son intercambiables. Toda operación de poda o reversión se sincroniza 1:1 con `Ctrl+Z` / `Ctrl+Y`.

![Diálogo Podar árbol — Secuencia de poda coste-complejidad y controles 1-SE](../treegov/gui/resources/manual/es/13_dialog_prune_ccp.png)

### Controles de auditoría MRM, deshacer/rehacer y persistencia en proyectos `.tgproj`

- **Justificación MRM obligatoria en `BANKING`:** cada edición estructural interactiva integra una **Banda de justificación MRM** que exige elegir una de las **5 categorías canónicas de intervención** (*Política de negocio*, *Monotonicidad*, *Alineación regulatoria*, *Estabilidad por baja muestra*, *Otro*) y redactar un sustento técnico de **al menos 10 caracteres distintos de espacio** (con contador en vivo). En modo `RESEARCH`, las notas son opcionales.
- **Huella determinista de intervenciones (`-iN`):** cada edición confirmada agrega un registro de 6 columnas con marca temporal ISO-8601 UTC a la Bitácora de auditoría de la sesión, actualiza deterministamente la huella SHA-256 agregando un sufijo de intervención (`-i1`, `-i2`, …) a la huella base y marca las evaluaciones OOS/OOT previas como desactualizadas hasta su reevaluación. Observe que esta huella versionada con sufijo `-iN` identifica la configuración de parámetros y la secuencia de intervenciones manuales registradas en la sesión y el archivo `.tgproj`, y no constituye un registro criptográfico externo a prueba de manipulación frente a la edición manual del archivo.
- **Deshacer y rehacer reversible (`Ctrl+Z` / `Ctrl+Y`):** toda intervención estructural, renombrado y operación de poda dispone de instantáneas reversibles exactas sincronizadas con la bitácora.
- **Bloqueo de solo lectura por muestra:** todas las acciones estructurales y `Ctrl+Z` / `Ctrl+Y` permanecen bloqueadas siempre que la muestra activa sea **Prueba (OOS)** o **Fuera de tiempo (OOT)**.
- **Ciclo de vida de proyectos multiárbol `.tgproj`:** utilice **Archivo > Nuevo proyecto** (`Ctrl+Shift+N`), **Abrir proyecto** (`Ctrl+Shift+O`), **Guardar proyecto** (`Ctrl+S`), **Guardar proyecto como** (`Ctrl+Shift+S`), **Revertir a lo guardado** y **Cerrar proyecto** para administrar archivos `.tgproj` reproducibles en formato JSON (cero serialización binaria `pickle`).
  - Cada archivo `.tgproj` preserva la jerarquía completa de nodos de cada árbol, sus reglas de partición, el subárbol podado, los valores de imputación ajustados en entrenamiento, los intervalos personalizados, el sello de gobernanza y la bitácora de intervenciones, permitiendo reabrir proyectos guardados y continuar inspeccionando, exportando o editando **sin reentrenar desde cero**.

---

## 9. Subvistas analíticas, umbrales MRM y exportaciones productivas

Alterne entre las cinco subvistas analíticas centrales mediante las pestañas inferiores o los atajos `Alt+1` a `Alt+5`.

### Subvista 2: Resumen (`Alt+2`)

Presenta un acta estructurada de modelo MRM en cuatro secciones lista para incorporarse en expedientes de validación y comités de riesgo, donde cada bloque cumple una función de gobernanza específica:
1. **Modelo y proyecto:** fija la identidad exacta y el alcance del modelo —nombre del árbol, alcance (`MULTIVARIATE` o `UNIVARIATE`), algoritmo, criterio de partición, referencia del conjunto de datos y dimensiones de filas y columnas— para trazar cada artefacto hasta su cohorte de origen.
2. **Validación y partición:** documenta el diseño experimental y la reproducibilidad —esquema de validación (*Holdout*, CV $K$-Fold o Exploratorio / Sin validación), conteos de entrenamiento y prueba, semilla aleatoria, modo de estratificación y configuración de población y pesos— permitiendo replicar exactamente la partición muestral.
3. **Gobernanza y regularización probabilística:** certifica el cumplimiento prudencial —modo de gobernanza activo, huella SHA-256 completa `params_fingerprint`, estado del suavizado de Jeffreys, piso de PD, banderas de costes y probabilidades a priori activos y contador de intervenciones manuales— confirmando si el modelo conserva los invariantes `BANKING` o incorpora intervenciones manuales.
4. **Métricas de desempeño:** consolida lado a lado la discriminación y calibración en Entrenamiento, Prueba (OOS), Validación cruzada (CV) y Fuera de tiempo (OOT) para detectar de inmediato sobreajuste o deterioro temporal. El botón superior permite copiar el Resumen completo en TSV o Markdown.

![Subpestaña 2 — Resumen (acta de modelo MRM en 4 secciones)](../treegov/gui/resources/manual/es/14_subtab_summary.png)

### Subvista 3a: Tabla de Ganancias (`Alt+3`)

Muestra la **Tabla ejecutiva de Ganancias de 9 columnas** con formato numérico alineado a la derecha con punto decimal y botón **Copiar Tabla (TSV)** con protección antifórmulas, ofreciendo un desglose cuantitativo completo de la concentración de riesgo por segmento terminal:
- **`Nodo`:** identificador numérico del nodo terminal (coincidente con el Lienzo y el Mapa del Árbol).
- **`Nodo: n` y `Nodo: %`:** número de observaciones (o exposición ponderada) en el segmento y su participación porcentual sobre la muestra activa.
- **`Malos: n` y `PD (%)`:** conteo de eventos en el segmento y tasa de evento / PD estimada (con suavizado de Jeffreys y piso prudencial en `BANKING`, o tasa empírica cruda en `RESEARCH`).
- **`Ganancia: n` y `Ganancia (%)`:** número acumulado de eventos capturados desde el segmento más riesgoso hasta la fila actual y porcentaje acumulado del total de eventos de la cartera ($\text{TPR}$).
- **`Índice (%)`:** concentración relativa de riesgo (Lift $\times 100\%$), igual a la tasa de evento del segmento dividida entre la tasa base de cartera $r_0$ (valores por encima de `100%` indican riesgo superior al promedio).
- **`Pob. Acum. (%)`:** porcentaje acumulado de la población total ordenada desde el segmento más riesgoso hasta la fila actual.

Controles operativos clave:
- **7 criterios de ordenamiento:** ordene por tasa de evento descendente/ascendente, ganancia descendente/ascendente, Lift descendente, tamaño de nodo descendente o identificador de nodo ascendente, con recálculo acumulado automático exacto.
- **Mantener orden de entrenamiento:** fija la secuencia exacta de segmentos de Entrenamiento al cambiar a **Prueba (OOS)** o **Fuera de tiempo (OOT)**. Al conservar el orden de riesgo de Entrenamiento, cualquier salto no monótono en `PD (%)` o `Índice (%)` en Prueba u OOT expone de inmediato inversiones de rango entre cohortes.
- **Formatear vista activa (`Ver > Formatear vista activa`):** alterne entre **Nodos terminales** y **Tramos por percentiles** (`1%`, `2%`, `5%`, `10%`, `20%`, `25%`) y controle la visualización de estadísticas acumuladas.
- **Ejemplo de lectura de una fila de Ganancias:** En una cartera con tasa base $r_0 = 30\%$, un Nodo 1 en primer lugar con `PD = 62%` arroja un `Índice = 207%` ($2.07\times$ el riesgo promedio de la cartera); si ese segmento concentra el `35%` de los incumplimientos en solo el `17%` de la población, evidencia una fuerte concentración de riesgo en el tramo superior.

![Subpestaña 3a — Ganancias y Riesgos > Tabla de Ganancias](../treegov/gui/resources/manual/es/15_subtab_gains_table.png)

### Subvista 3b: Gráficos diagnósticos MRM (Lift · KS · ROC)

Combina una banda superior de indicadores clave (**Gini**, **KS @ % población**, **ROC AUC**, **Lift Máx.**) con **cinco gráficos diagnósticos MRM nativos sincronizados**. Cada gráfico responde una pregunta específica de validación:
1. **Curva de Ganancias acumuladas:** grafica el **% de población total ordenada** en el eje horizontal (X) frente al **% acumulado de eventos capturados** ($\text{TPR}$) en el eje vertical (Y), ordenando los segmentos del mayor al menor riesgo. La diagonal representa la selección aleatoria; la cuña por encima de la diagonal mide la ganancia neta y responde a la pregunta operativa *"¿qué proporción de incumplimientos capturo al revisar el 20% más riesgoso de las cuentas?"*.
2. **Curva Kolmogorov-Smirnov (KS)** *(Massey, 1951)*: grafica el **% de población total ordenada** en el eje X frente a dos curvas acumuladas en el eje Y: la **distribución acumulada de eventos** ($\text{CDF}_{\text{evento}}$) y la **distribución acumulada de no eventos** ($\text{CDF}_{\text{no evento}}$). La distancia vertical entre ambas curvas mide la separación en cada punto de corte y señala exactamente el punto de máxima separación $\text{KS} = \max \lvert \text{CDF}_{\text{evento}} - \text{CDF}_{\text{no evento}} \rvert$.
3. **Curva ROC** *(Hanley & McNeil, 1982)*: grafica el **% acumulado de no eventos** (tasa de falsos positivos, $\text{FPR}$) en el eje X frente al **% acumulado de eventos** (tasa de verdaderos positivos, $\text{TPR}$) en el eje Y. El área bajo la curva equivale a $\text{ROC AUC}$ y determina $\text{Gini} = 2 \cdot \text{AUC} - 1$.
4. **Tasa de respuesta por segmento:** muestra los segmentos terminales ordenados en el eje X y la **tasa de evento / PD (%)** de cada segmento como barras en el eje Y, superpuesta con la línea horizontal de la tasa base de cartera $r_0$. Permite verificar visualmente la monotonicidad y diferenciación de riesgo entre hojas.
5. **Gráfico de Elevación / Lift:** grafica los segmentos ordenados (o % acumulado de población) en el eje X frente a la **tasa acumulada de eventos dividida entre la tasa base $r_0$** en el eje Y, con línea de referencia aleatoria en `1.0x` (`100%`). Valores superiores a `1.0x` cuantifican cuántas veces mayor es la concentración de incumplimientos en los tramos superiores respecto al promedio de la cartera.

> **Curva de Ganancias acumuladas frente a Curva ROC (similitud y diferencia clave):**
> - **Similitud:** ambas ordenan los segmentos de mayor a menor riesgo predicho y grafican en el eje vertical (Y) la **tasa acumulada de captura de eventos** ($\text{TPR}$, sensibilidad).
> - **Diferencia clave:** **Ganancias acumuladas** utiliza en el eje horizontal (X) el **% de población total ordenada** (eventos y no eventos combinados), respondiendo preguntas operativas de capacidad (*«¿qué porcentaje de incumplimientos concentro al gestionar el 20% más riesgoso de la cartera?»*, con línea aleatoria en la diagonal). **ROC**, en cambio, utiliza en el eje horizontal (X) el **% de no eventos ($\text{FPR}$, tasa de falsos positivos)**, lo que hace que su área sea exactamente $\text{AUC}$ y $\text{Gini} = 2 \cdot \text{AUC} - 1$, una medida pura de discriminación **invariante a la tasa base de incumplimiento $r_0$**.

Sitúe el puntero sobre cualquier punto o barra para consultar el detalle de la hoja, haga clic en cualquier punto o fila de Ganancias para la **sincronización bidireccional Ganancias ↔ Mapa del Árbol ↔ Lienzo**, y utilice **Copiar Gráficos (PNG)** para copiar al portapapeles el panel completo de cinco gráficos o cualquier gráfico individual.

![Subpestaña 3b — Ganancias y Riesgos > 5 gráficos diagnósticos MRM sincronizados](../treegov/gui/resources/manual/es/16_subtab_gains_charts.png)

### Subvista 3c: Riesgos y Matriz de Clasificación Errónea

Despliega la **Matriz de Clasificación Errónea** ejecutiva utilizando las etiquetas reales configuradas del modelo (por ejemplo, `Cumplimiento` / `Incumplimiento` en modelos binarios $2 \times 2$; matriz completa $K \times K$ en modelos multiclase como en la Figura 28), con copia en TSV en un clic:
- **Filas frente a columnas:** las filas representan la **clase real (observada)** y las columnas la **clase predicha** por la hoja terminal (incorporando probabilidades a priori y matriz de costes cuando están activas).
- **Diagonal frente a celdas fuera de diagonal:** la diagonal contabiliza los **aciertos** (Verdaderos Negativos y Verdaderos Positivos en modelos binarios; aciertos por categoría en modelos multiclase $K \times K$). Las celdas fuera de la diagonal aíslan los **errores de clasificación**: en modelos binarios de crédito, **Falsos Positivos** (clientes buenos clasificados como incumplimiento) y **Falsos Negativos** (incumplimientos no detectados); en multiclase, las confusiones puntuales entre grados de riesgo.
- **Métricas de la tarjeta superior:** reporta el **Riesgo estimado** (tasa global de error o riesgo esperado ponderado por costes), el **Error estándar (SE)** (incertidumbre muestral del riesgo estimado) y la **Exactitud** global (proporción de observaciones sobre la diagonal principal).

![Subpestaña 3c — Ganancias y Riesgos > Riesgos (Matriz de Clasificación Errónea)](../treegov/gui/resources/manual/es/17_subtab_risks_matrix.png)

### Subvista 3d: Validación y Estabilidad (OOS, CV y OOT)

Consolida las métricas **Fuera de Muestra (OOS)**, de **Validación cruzada (CV)** y **Fuera de Tiempo (OOT)** en una sola tabla de gobernanza:
- **Discriminación y calibración:** `ROC AUC`, `Coeficiente Gini`, `Estadístico KS`, `PR-AUC` *(Davis & Goadrich, 2006)*, prueba **Hosmer-Lemeshow que preserva empates** e invariante al orden de filas ($\chi^2_{\text{HL}}$, grados de libertad $\text{df} = G_{\text{eff}}$, valor $p$, grupos efectivos; *Hosmer & Lemeshow, 1980; Hosmer, Lemeshow & Sturdivant, 2013*), **Puntaje Brier**, **Puntaje Brier de referencia** e **Índice de habilidad Brier** *(Brier, 1950)*.
- **Carga Fuera de tiempo (OOT) y monitoreo de estabilidad:** cargue cualquier cohorte temporal en formato del Grupo 1 desde **Validación y MRM > Cargar cohorte fuera de tiempo (OOT)**. La ingesta OOT exige estrictamente todas las columnas referenciadas por el modelo (`spec`, objetivo y columnas activas de tiempo, peso o población), ignora de manera segura columnas adicionales no referenciadas (registrando `extra_cols_ignored`) y admite recargas secuenciales de cohortes OOT sin corromper el estado ante fallos.
  - La evaluación aplica la política configurable `unseen_policy` (`"exclude"`, `"majority"`, `"error"`) y calcula el **Índice de Estabilidad Poblacional (`PSI`)**, el **Índice de Estabilidad de Características (`CSI`)**, las alertas de degradación por **Caída de Gini**, el estado de verificación temporal y los conteos diferenciados de **`Observaciones Fuera de tiempo (N)`** / **`Observaciones Evaluadas (N)`**.

![Subpestaña 3d — Ganancias y Riesgos > Validación y Estabilidad (OOS + OOT)](../treegov/gui/resources/manual/es/18_subtab_validation_stability.png)

### Referencia de umbrales MRM de estabilidad, diagnósticos y política ante categorías no vistas

> **Nota sobre convenciones de industria (`PSI` / `CSI`):** Los rangos `< 0.10` / `[0.10, 0.25)` / `>= 0.25` que figuran a continuación constituyen **convenciones de referencia de la industria *(Siddiqi, 2006)*** y no límites regulatorios estatutarios universales; cada institución puede definir umbrales internos más estrictos o específicos por producto en sus políticas MRM.

| Métrica diagnóstica | Banda de estado | Umbral / Fórmula | Acción e interpretación MRM |
|---|---|---|---|
| **PSI** *(Deriva de distribución por hojas, Siddiqi, 2006)* | **`STABLE`** (Estable) | $\text{PSI} < 0.10$ | Sin desplazamiento poblacional relevante entre Entrenamiento y OOT |
| **PSI** | **`MODERATE`** (Moderado) | $0.10 \le \text{PSI} < 0.25$ | Cambio moderado; investigar migración entre segmentos y mezcla comercial |
| **PSI** | **`UNSTABLE`** (Inestable) | $\text{PSI} \ge 0.25$ | Desplazamiento severo de cartera; activar revisión MRM o recalibración |
| **CSI** *(Deriva por predictor, Siddiqi, 2006)* | **`STABLE`** (Estable) | $\text{CSI} < 0.10$ | La distribución del predictor permanece alineada con desarrollo |
| **CSI** | **`MODERATE`** (Moderado) | $0.10 \le \text{CSI} < 0.25$ | Cambio moderado de la característica; revisar cuantiles y nulos |
| **CSI** | **`UNSTABLE`** (Inestable) | $\text{CSI} \ge 0.25$ | Deriva severa del predictor; causa principal de inestabilidad del modelo |
| **Caída de Gini** *(Degradación relativa, $X \in \{\text{OOS}, \text{OOT}\}$)* | **`NONE`** / **`WARNING`** / **`CRITICAL`** / **`UNDETERMINED`** | $\text{Caída de Gini}_X = \frac{\text{Gini}_{\text{train}} - \text{Gini}_{X}}{\text{Gini}_{\text{train}}}$ | `<= 0.20` -> `NONE`; `> 0.20` -> `WARNING`; `> 0.40` -> `CRITICAL`; devuelve `UNDETERMINED` (nunca `NONE`) si $\text{Gini}_{\text{train}} \le 0$ o algún Gini es `NaN`/`None` |
| **Hosmer-Lemeshow $\chi^2_{\text{HL}}$** *(Hosmer & Lemeshow, 1980)* | Prueba de calibración (binaria) | Agrupación que preserva empates, $\text{df} = G_{\text{eff}}$, piso $\varepsilon = 10^{-6}$ | Invariante al orden de filas; $p_{\text{HL}} < 0.05$ advierte desviación de calibración en objetivos binarios (no aplica a $K \ge 3$) |
| **Puntaje Brier e Índice de habilidad** *(Brier, 1950)* | Exactitud probabilística | $\text{BS} = \frac{1}{N}\sum (p_i - y_i)^2$, $\text{BSS} = 1 - \frac{\text{BS}}{\text{BS}_{\text{ref}}}$ | Menor $\text{BS}$ indica mejor calibración; $\text{BSS} > 0$ supera la tasa constante base de cartera |

**Guía práctica para `unseen_policy` (categorías jamás observadas en entrenamiento):**
- **`"exclude"` (Predeterminada; recomendada para validación MRM):** excluye las filas con categorías nominales u ordinales no vistas de las métricas OOS/OOT (registrando `unseen_excluded=<n>`) y las rotula `EXCLUDED_UNSEEN` en Puntuación por lotes para no contaminar silenciosamente el diagnóstico (por ejemplo, un código de sucursal recién abierta `SUC_99` que llega en una cohorte OOT y nunca existió en entrenamiento).
- **`"majority"`:** dirige las categorías no vistas hacia la rama hija mayoritaria de entrenamiento del nodo padre (rotuladas `MAJORITY_FALLBACK` en Puntuación por lotes), maximizando cobertura cuando el flujo operativo no puede rechazar códigos nuevos.
- **`"error"`:** detiene de inmediato la evaluación o puntuación con un error explícito indicando la categoría no vista, idóneo para compuertas estrictas de calidad de datos ETL en producción.

### Subvista 4: Reglas productivas (`Alt+4`)

Genera código productivo con resaltado de sintaxis en **6 formatos gobernados**:
1. **`SQL (CASE WHEN)`:** consulta ANSI SQL `SELECT` única que asigna identificador de hoja, PD estimada por segmento y clase predicha.
2. **`SQL (Selección de casos)`:** cláusulas `WHERE` enfocadas en segmentos de riesgo específicos.
3. **`SQL (Asignación de valores)`:** lógica `UPDATE ... SET` / asignación para tablas productivas de puntuación.
4. **`Python`:** función pura en Python sin dependencias externas (`def score_row(...)`).
5. **`Decisión (IF...THEN)`:** reglas legibles para comités de crédito y políticas de originación.
6. **`Markdown`:** tabla estructurada de rutas terminales para expedientes de auditoría.

Todos los formatos de código incorporan valores de imputación **`COALESCE`** ajustados exclusivamente en entrenamiento, encabezados explícitos de **`unseen_policy`**, cascadas opcionales de **subrogados persistentes** (en C&RT), etiquetas categóricas legibles, nombre personalizable de tabla SQL y un **Bloque de auditoría de gobernanza** (obligatorio y bloqueado en `BANKING`, opcional en `RESEARCH`) con la huella SHA-256 `params_fingerprint`, el modo de gobernanza y la marca temporal UTC.

![Subpestaña 4 — Reglas (exportación ANSI SQL CASE WHEN gobernada)](../treegov/gui/resources/manual/es/19_subtab_rules_sql.png)

### Subvista 5: Visor de Datos (`Alt+5`)

Ofrece un inspector virtualizado y paginado de observaciones (`200` filas por página por defecto) que conserva el orden original de columnas con insignias compactas de rol (`[Target]`, `[Weight]`, `[Pop]`, `[OOT]`), precisión numérica adaptativa en pantalla y precisión decimal completa con punto al copiar (`Ctrl+C -> TSV`). El visor **se filtra dinámicamente en tiempo real** según la muestra activa (`Entrenamiento`, `Prueba (OOS)`, `Fuera de tiempo (OOT)`) y el nodo o conjunto de nodos seleccionados en el Lienzo, el Mapa del Árbol o la Tabla de Ganancias, permitiendo auditar directamente las cuentas individuales que integran cualquier hoja anómala o segmento de alto riesgo. Como muestra la captura inferior, al activar **Prueba (OOS)** aparece la banda morada de bloqueo **Solo lectura** que impide ediciones estructurales accidentales.

![Subpestaña 5 — Visor de Datos sobre Prueba (OOS) con banda de bloqueo Solo lectura](../treegov/gui/resources/manual/es/20_subtab_data_viewer.png)

### Los 7 destinos de `Archivo > Exportar`

Cada exportación escribe de forma atómica en UTF-8 sin BOM con saltos de línea LF y neutraliza prefijos de fórmulas de hoja de cálculo (`=`, `+`, `-`, `@`) en archivos CSV y TSV:

| Destino del menú | Extensiones admitidas | Contenido exportado |
|---|---|---|
| **Modelo (XML/JSON)** | `.json`, `.xml` | Artefacto completo `<TreeGovModel>` en XML o modelo estructurado en JSON (nodos, reglas, imputaciones, huella y sello de gobernanza) |
| **Árbol (HTML5)** | `.html` | Informe ejecutivo autónomo en HTML5 sin scripts con visualización vectorial del árbol, Resumen, Ganancias y Matriz de Clasificación Errónea |
| **Tabla de ganancias (CSV/TSV)** | `.csv`, `.tsv`, `.html` | Tabla ejecutiva de Ganancias de 9 columnas respetando el ordenamiento actual y el bloqueo de orden de entrenamiento |
| **Gráfico de ganancias (PNG/SVG)** | `.png`, `.svg` | Exportación en imagen ráster de alta resolución (PNG) o vectorial (SVG) del panel de 5 gráficos MRM con pie de gobernanza |
| **Tabla de riesgos** | `.csv`, `.tsv`, `.html` | Matriz de Clasificación Errónea y diagnósticos de Estabilidad y Deriva OOS/CV/OOT |
| **Reglas (SQL/Python/Decisión)** | `.sql`, `.py`, `.txt`, `.md` | Reglas gobernadas conforme al formato elegido, `unseen_policy`, cascada de subrogados y Bloque de auditoría de gobernanza |
| **Resumen (Markdown/HTML)** | `.md`, `.html`, `.txt` | Acta completa de modelo MRM en 4 secciones lista para papeles de trabajo de validación |

---

## 10. Estudio de Cribado Univariado Masivo y exportación de variables

Lance **Árbol > Estudio de cribado univariado** inmediatamente después de cargar cualquier conjunto de datos, **sin requerir un modelo multivariado previo**. El estudio se abre en una ventana autónoma no modal diseñada para evaluar **1,000+ predictores candidatos** en segundo plano con barra de progreso en vivo y cancelación cooperativa.

![Estudio de Cribado Univariado Masivo — Cribado completado e inspector de Tramos / Hojas](../treegov/gui/resources/manual/es/21_studio_univariate_screening.png)

### Estructura del estudio y flujo interactivo de cribado

1. **Panel izquierdo de configuración en 2 pestañas (`Variables` / `Parámetros`):**
   - **Pestaña `Variables`:** seleccione la variable objetivo, la clase de interés (con etiquetas de clase editables y advertencia MRM ámbar automática si la clase elegida supera el `50%` o ante objetivos multiclase) y filtre o seleccione predictores candidatos mediante búsqueda instantánea y botones **Todos** / **Ninguno**.
   - **Pestaña `Parámetros`:** elija cualquier motor de caja blanca (`CHAID`, `Exhaustive CHAID`, `C&RT`, `QUEST`), `Profundidad máxima` (por defecto `3`), esquema de validación (***Holdout*** con porcentaje configurable, **Validación cruzada $K$-Fold estratificada** con imputación libre de fugas por pliegue y $K$ configurable, o **Exploratorio / Sin validación** con advertencia permanente), `Tamaño mínimo de hijo`, semilla aleatoria y modo de gobernanza (`BANKING` o `RESEARCH`).
2. **Tabla central de clasificación y barra de filtros:**
   - La franja superior resume **Evaluados**, **Con cortes ($\ge 2$)**, **Monotónicos** y **Mejor Gini**.
   - Filtre instantáneamente por texto, pastilla **`Hojas >= 2`**, pastilla **`Solo monótonas`**, umbral mínimo de **Gini**, **KS** o **AUC** y tipo de variable (`Todos`, `Continua`, `Ordinal`, `Nominal`), o marque en un clic los **Top N** predictores.
   - La tabla ordenable de 9 columnas muestra casillas vectoriales de selección, nombre del predictor, tipo de medición, **Gini** (con barra visual proporcional), **KS**, **AUC**, **Hojas**, **Monotonicidad** (`Monótona ↑`, `Monótona ↓`, `Plana`, `No monótona`, `Una hoja`, `N/A`) y resúmenes legibles de **Cortes**.
3. **Inspector derecho en 2 pestañas (`Tramos / Hojas` / `Vista previa de regla`):**
   - **Pestaña `Tramos / Hojas`:** presenta para cada tramo terminal su número de Nodo, Regla de corte exacta, conteo $n$, porcentaje de población `% Pob`, eventos, `PD (%)` suavizada/con piso (o `Tasa de evento (%)` en `RESEARCH`) y valor **Logit** con acotación segura.
   - **Pestaña `Vista previa de regla`:** presenta reglas con resaltado de sintaxis en SQL, Python, Decisión o Markdown para el predictor seleccionado con conmutador entre cuerpo limpio y encabezado completo de auditoría MRM.

### ¿Por qué variables `pd` y `logit_pd` estimadas por segmento en lugar de `WOE` / `IV`?

Como se fundamenta en la Sección 4.5, TreeGov excluye deliberadamente `WOE` e `IV` en favor de la discretización basada en probabilidades estimadas por segmento (**prefijo `pd`**) y log-odds con acotación segura (**prefijo `logit_pd`**) ajustadas estrictamente en entrenamiento; por ejemplo, para la variable `edad`, TreeGov exporta `pd_edad` y `logit_pd_edad`:

$$\text{logit}(p) = \ln\left(\frac{p}{1 - p}\right), \qquad \text{WOE}_i = \text{logit}(p_i) - \text{logit}(p_0)$$

Bajo convenciones consistentes de discretización, suavizado y piso, esta identidad conserva equivalencia algebraica con `WOE` salvo un desplazamiento constante del intercepto, evitando explosiones en celdas vacías y dependencia de la tasa base muestral. Dado que las columnas exportadas con prefijos `pd` y `logit_pd` son transformaciones supervisadas ajustadas en Entrenamiento, los modelos posteriores construidos sobre estas variables deben evaluarse igualmente en datos independientes OOS/OOT (o fuera de pliegue) para controlar el optimismo.

### Promoción en un clic y exportación de variables

Desde la barra inferior del estudio usted puede:
- **Copiar Tabla (TSV)** o **Exportar tramos (CSV)** para guardar una tabla consolidada de tramos multipredictor.
- **Reglas masivas** para exportar un paquete unificado de reglas en SQL, Python, Decisión o Markdown de todos los predictores marcados.
- **Abrir árbol(es) seleccionado(s) en la estación** para promover los predictores elegidos como pestañas independientes en la estación principal (etiquetados con trazabilidad de alcance `UNIVARIATE`) para inspección visual profunda o edición interactiva.
- **Exportar variables** para generar archivos de variables ajustadas solo en entrenamiento junto con ANSI SQL unificado para *scorecards* logísticos:

![Exportación de variables univariadas — Columnas exportables, alcance de filas, Parquet/CSV y ANSI SQL unificado](../treegov/gui/resources/manual/es/22_dialog_univariate_export.png)

Seleccione cualquier combinación de **PD por segmento (prefijo `pd`)**, **ID de nodo terminal (prefijo `node`)**, **Etiqueta de tramo (prefijo `bin`)**, **Logit de PD (prefijo `logit_pd`)** con acotación opcional de extremos $\varepsilon \in [0.00001, 0.04999]$ (por ejemplo, para la variable `edad`, TreeGov genera `pd_edad`, `node_edad`, `bin_edad` y `logit_pd_edad`) y la columna objetivo original sobre **Entrenamiento**, **Prueba (OOS)**, **Fuera de tiempo (OOT)** o **Todas (con `partition_split`)**. Las salidas se escriben de forma atómica en **CSV** o **Parquet** junto con un **script ANSI SQL unificado** opcional con paridad verificada en SQLite.

---

## 11. Herramientas de Validación y MRM y preguntas frecuentes operativas

Los cuatro diálogos institucionales de validación se agrupan bajo **Validación y MRM** (o **Análisis** en modo `RESEARCH`) y operan exclusivamente sobre la sesión analítica unificada.

### Puntuación por lotes

Abra **Validación y MRM > Puntuación por lotes** para puntuar carteras productivas o paralelas sin reentrenar el modelo ni reajustar la imputación:

![Puntuación por lotes — Puntuación atómica por bloques y resumen de ejecución](../treegov/gui/resources/manual/es/23_dialog_batch_scoring.png)

- **Entradas y salidas atómicas:** lee cualquiera de los **7 formatos de entrada del Grupo 1** por bloques controlados en memoria (`Tamaño de bloque` configurable, por defecto `50,000` filas) y escribe atómicamente en **`.csv`** (protegido contra fórmulas) o **`.parquet`**.
- **Guardas de integridad:** bloquea estrictamente sobrescribir el archivo de entrada en su misma ruta (`input != output`), protege archivos existentes frente a sobrescritura accidental y aplica la imputación congelada y la normalización categórica ajustadas en entrenamiento.
- **Política de categorías no vistas y rutas de regla:** configure `unseen_policy` (`exclude`, `majority` o `error`) e incluya opcionalmente la ruta legible de decisión `treegov_rule_path` en cada fila.
- **Columnas reservadas añadidas a cada fila puntuada:**
  - `treegov_row_id`: identificador secuencial de fila base cero.
  - `treegov_model_fingerprint`: huella exacta SHA-256 `params_fingerprint` del modelo puntuador.
  - `treegov_leaf_id`: identificador del nodo terminal asignado (vacío / `NA` cuando se excluye bajo `unseen_policy="exclude"`).
  - `treegov_pd`: probabilidad suavizada/con piso de la clase de evento (o tasa empírica en `RESEARCH`).
  - `treegov_pd_vector`: arreglo JSON con el vector completo de probabilidades de las $K$ clases.
  - `treegov_rule_path`: ruta legible de decisión desde la raíz hasta la hoja (cuando está activada).
  - `treegov_route_status`: `SCORED`, `EXCLUDED_UNSEEN` o `MAJORITY_FALLBACK`.
  - `treegov_imputed_columns`: lista JSON de las columnas predictoras imputadas en esa fila.

### Comparación Champion-Challenger

Abra **Validación y MRM > Comparación Champion-Challenger** (ventana no modal) para contrastar dos modelos de forma objetiva sobre un archivo de evaluación en cualquier formato del Grupo 1:

![Comparación Champion-Challenger — C&RT frente a CHAID sobre población común enrutada](../treegov/gui/resources/manual/es/24_dialog_champion_challenger.png)

- **Dos modos de comparación:** compare **dos árboles entrenados** del proyecto activo (por ejemplo, Campeón `C&RT` frente a Retador `CHAID`) o entrene un **motor retador en línea** (`CRT`, `CHAID`, `CHAID_EXHAUSTIVE`, `QUEST`) con parámetros `clave=valor`.
- **Población común enrutada exacta:** evalúa ambos modelos estrictamente sobre la intersección de filas enrutadas válidamente por ambos árboles, mostrando la cobertura individual y el denominador exacto de población común (`n_common / n_total`).
- **Convención estricta de signo (`Delta (Retador − Campeón)`):** valores positivos de $\Delta\text{AUC}$, $\Delta\text{Gini}$, $\Delta\text{KS}$, $\Delta\text{PR-AUC}$ y $\Delta\text{Brier Skill}$ favorecen al **Retador** (*Challenger*), mientras que un $\Delta\text{Brier}$ negativo favorece al **Retador**.
- **Alerta de gobernanza mixta y exportaciones:** al comparar un modelo `BANKING` con un modelo `RESEARCH` se muestra automáticamente una banda ámbar de advertencia. Copie la tabla mediante **Copiar Tabla (TSV)** o expórtela desde **Exportar reporte** (`.csv` o `.md`).

### Pérdida Crediticia Esperada IFRS 9 simplificada (exclusivo modo `BANKING`)

Abra **Validación y MRM > Pérdida crediticia esperada (IFRS 9 / ECL)** para estimar provisiones de cartera a un periodo bajo clasificación determinista simplificada IFRS 9:

![Pérdida Crediticia Esperada IFRS 9 — ECL por etapas a un periodo con descuento EIR](../treegov/gui/resources/manual/es/25_dialog_ecl_ifrs9.png)

- **Compuerta estricta de modo `BANKING`:** habilitada **exclusivamente** para árboles binarios entrenados en modo `BANKING`; oculta y bloqueada para modelos en modo `RESEARCH`.
- **Esquema de entrada:** acepta cualquier archivo tabular del Grupo 1 con las columnas `exposure_id`, `ead`, `lgd`, `days_past_due`, `pd_initial`, una columna configurable de PD contable corriente (por defecto `pd_current`, consumida sin piso conforme a IFRS 9 §5.5.17) y las columnas opcionales `pd_lifetime` e `is_default`.
- **Etapas deterministas y formulación:**
  - **Etapa 1 (ECL 12 meses):** exposiciones vigentes sin incremento significativo del riesgo crediticio (SICR).
  - **Etapa 2 (ECL vida entera):** exposiciones con `days_past_due > 30` o disparador operativo documentado `pd_current > 2 * pd_initial`.
  - **Etapa 3 (ECL vida entera, deterioro crediticio):** exposiciones con `days_past_due > 90` o `is_default = 1`, aplicando obligatoriamente $\text{PD}_{12\text{m}} = \text{PD}_{\text{vida}} = 1.0$.
  - **Cálculo:** $\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD} \times d$, donde el descuento opcional con tasa de interés efectiva aplica $d = \frac{1}{1 + \text{EIR}}$ para cualquier $\text{EIR} \ge 0$ finito.
- **Alcance analítico de referencia:** rotulado explícitamente como estimador analítico de referencia y sensibilidad a un periodo y escenario único, diseñado para complementar o alimentar —nunca para sustituir— el motor corporativo de pérdida crediticia esperada de su institución.

### Bitácora de auditoría de intervenciones manuales

Abra **Validación y MRM > Ver bitácora de auditoría** (`Ctrl+Shift+M`) o pulse **Ver bitácora de auditoría** en el Inspector HUD para visualizar la **Bitácora de auditoría de intervenciones manuales de 6 columnas** (ventana no modal):

![Bitácora de auditoría de intervenciones manuales — Registro de sesión de 6 columnas y huella -i1](../treegov/gui/resources/manual/es/26_dialog_audit_trail.png)

Presenta la tarjeta superior con el sello de gobernanza (`Modo`, huella SHA-256 `-iN` vigente y total de intervenciones) sobre seis columnas auditables:
1. **Hora:** marca temporal ISO-8601 UTC.
2. **Nodo:** identificador del nodo intervenido (`0` para raíz o el nodo específico editado).
3. **Acción:** operación estructural exacta (`prune_branch`, `grow_one_level`, `grow_branch`, `select_predictor`, `select_surrogate`, `define_split`, `move_node_left`, `move_node_right`, `revert_override`, `redo_override`).
4. **Huella Antes:** huella SHA-256 del modelo inmediatamente anterior a la edición.
5. **Huella Después:** huella SHA-256 actualizada deterministamente con el sufijo de intervención (`-i1`, `-i2`, …) añadido a la huella base.
6. **Justificación / Detalles:** sustento estructurado `[Categoría] Justificación` registrado por el analista.

El diálogo se refresca en vivo ante cada edición estructural o acción `Ctrl+Z` / `Ctrl+Y` y permite exportar mediante **Copiar Tabla (TSV)**. Como se indica en la Sección 8, esta huella versionada con sufijo `-iN` identifica la configuración de parámetros y la secuencia de intervenciones manuales registradas en la sesión y el archivo `.tgproj`, en lugar de actuar como un registro criptográfico externo a prueba de manipulación frente a la edición manual del archivo.

### Preguntas frecuentes operativas y resolución de incidencias

| Pregunta / Situación práctica | Solución operativa en TreeGov |
|---|---|
| **¿Cómo excluyo una columna `id` o `numero_cuenta` del modelado?** | Exclúyala en el **Paso 3 del asistente (Predictores)** usando selección **Personalizada** (o defina su nivel como `Ignorar` en **Definir variable**). **No** coloque un identificador en **Filtro de población**: el filtro poblacional excluye *filas* indeterminadas, no columnas. |
| **Mi columna de filtro poblacional usa códigos numéricos (`1`, `2`, `1.0`). ¿Coincidirá sin errores?** | Sí. TreeGov normaliza las columnas poblacionales numéricas entre representaciones enteras y decimales (`1` coincide con `1.0`) y excluye siempre las filas con valor faltante (`NaN`) antes de particionar. |
| **Mi archivo CSV usa punto y coma (`;`) o acentos en codificación Latin-1 (`á`, `ñ`).** | Cárguelo directamente mediante **Archivo > Abrir conjunto de datos**. TreeGov detecta automáticamente delimitadores `,`, `;`, `\t` y `\|` y cambia transparentemente de `UTF-8` a `Latin-1`. |
| **Mi archivo Fuera de tiempo (OOT) trae columnas adicionales o deseo cargar un nuevo trimestre OOT.** | Las columnas adicionales no referenciadas (como `id` o variables no usadas) se ignoran de forma segura registrando `extra_cols_ignored`. Puede cargar cohortes OOT sucesivas sobre el mismo modelo: TreeGov valida el archivo nuevo antes de aplicarlo, preservando el estado previo si ocurre un error. |
| **¿Por qué están bloqueadas las acciones de edición y Deshacer/Rehacer?** | Revise el **Selector global de muestra** y la banda morada superior: usted está visualizando **Prueba (OOS)** o **Fuera de tiempo (OOT)**. Regrese a **Entrenamiento** para reanudar ediciones estructurales sin fugas de datos. |
| **¿Qué significa la alerta `SIN VALIDACIÓN` y puedo evaluar un archivo OOT externo?** | Indica que el modelo se entrenó con el 100% de las filas (`scheme="none"`), por lo que la evaluación OOS interna y la poda 1-SE quedan bloqueadas por diseño. Aun así puede cargar y evaluar una cohorte externa **Fuera de tiempo (OOT)** para validación independiente. |
| **¿Cómo imprimo o guardo este Manual de usuario en formato PDF limpio?** | Pulse **Abrir en navegador** en la barra superior del visor interno (`Shift+F1`) para generar el manual HTML5 portátil y autónomo con estilos `@media print`, y luego presione `Ctrl+P` en su navegador seleccionando **Guardar como PDF**. |

---

## 12. Referencia completa de menús y atajos de teclado

Cada opción y atajo enumerado a continuación corresponde exactamente al registro activo de la aplicación (`treegov/gui/action_registry.py` y `treegov/gui/_shell_menus.py`).

### Menú 1: Archivo

| Icono | Opción de menú | Atajo | Función |
|---|---|---|---|
| <img class="tg-icon" src="../treegov/gui/resources/icons/new-project.svg" width="16" height="16" alt=""/> | **Nuevo proyecto** | `Ctrl+Shift+N` | Inicia un espacio de trabajo multiárbol limpio |
| <img class="tg-icon" src="../treegov/gui/resources/icons/open-project.svg" width="16" height="16" alt=""/> | **Abrir proyecto** | `Ctrl+Shift+O` | Carga un archivo `.tgproj` existente sin reentrenar |
| <img class="tg-icon" src="../treegov/gui/resources/icons/save-project.svg" width="16" height="16" alt=""/> | **Guardar proyecto** | `Ctrl+S` | Guarda todos los árboles, reglas, imputaciones e historial de auditoría en `.tgproj` |
| <img class="tg-icon" src="../treegov/gui/resources/icons/save-project.svg" width="16" height="16" alt=""/> | **Guardar proyecto como** | `Ctrl+Shift+S` | Guarda el proyecto activo en una nueva ruta `.tgproj` |
| <img class="tg-icon" src="../treegov/gui/resources/icons/open-dataset.svg" width="16" height="16" alt=""/> | **Abrir dataset** | `Ctrl+O` | Carga cualquier conjunto de datos tabular admitido del Grupo 1 |
| <img class="tg-icon" src="../treegov/gui/resources/icons/new-model.svg" width="16" height="16" alt=""/> | **Nuevo árbol** | `Ctrl+N` | Abre el asistente en 5 pasos para entrenar una nueva pestaña de árbol en el proyecto |
| <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **Exportar > Modelo (XML/JSON)** | — | Exporta el artefacto completo `<TreeGovModel>` en XML o modelo estructurado en JSON |
| <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **Exportar > Árbol (HTML5)** | — | Exporta informe ejecutivo autónomo en HTML5 sin scripts |
| <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **Exportar > Tabla de ganancias (CSV/TSV)** | — | Exporta la tabla activa de Ganancias de 9 columnas |
| <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **Exportar > Gráfico de ganancias (PNG/SVG)** | — | Exporta el panel ejecutivo de 5 gráficos diagnósticos MRM |
| <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **Exportar > Tabla de riesgos** | — | Exporta la Matriz de Clasificación Errónea y diagnósticos OOS/CV/OOT |
| <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **Exportar > Reglas (SQL/Python/Decisión)** | — | Exporta reglas productivas gobernadas en el formato seleccionado |
| <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **Exportar > Resumen (Markdown/HTML)** | — | Exporta el acta de modelo MRM en 4 secciones |
| — | **Revertir a lo guardado** | — | Recarga el último estado guardado en `.tgproj`, descartando cambios pendientes |
| — | **Cerrar proyecto** | — | Cierra el proyecto activo, ventanas auxiliares y reinicia el espacio de trabajo |
| — | **Salir** | `Ctrl+Q` | Cierra TreeGov de forma segura |

### Menú 2: Editar

| Icono | Opción de menú | Atajo | Función |
|---|---|---|---|
| <img class="tg-icon" src="../treegov/gui/resources/icons/undo.svg" width="16" height="16" alt=""/> | **Deshacer** | `Ctrl+Z` | Revierte la última edición estructural, operación de poda o renombrado |
| <img class="tg-icon" src="../treegov/gui/resources/icons/redo.svg" width="16" height="16" alt=""/> | **Rehacer** | `Ctrl+Y` | Reaplica la última acción estructural, poda o renombrado deshecho |
| <img class="tg-icon" src="../treegov/gui/resources/icons/copy-tsv.svg" width="16" height="16" alt=""/> | **Copiar** | `Ctrl+C` | Copia la tabla enfocada como TSV con protección antifórmulas |
| — | **Copiar imagen del árbol** | `Ctrl+Shift+C` | Renderiza y copia al portapapeles el lienzo activo del árbol como PNG |
| <img class="tg-icon" src="../treegov/gui/resources/icons/find-node.svg" width="16" height="16" alt=""/> | **Buscar nodo** | `Ctrl+F` | Abre la barra de búsqueda en línea de nodos sobre el lienzo |
| <img class="tg-icon" src="../treegov/gui/resources/icons/select-terminals.svg" width="16" height="16" alt=""/> | **Seleccionar nodos terminales > Todos los nodos terminales** | `Ctrl+Shift+T` | Selecciona todas las hojas terminales del árbol activo |
| — | **Seleccionar nodos terminales > Por regla / Top-N** | `Ctrl+Shift+R` | Filtra hojas terminales por PD, tamaño poblacional o clase predicha |
| — | **Limpiar selección** | `Esc` | Limpia la selección activa en el lienzo y el Mapa del árbol |

### Menú 3: Ver

| Icono | Opción de menú | Atajo | Función |
|---|---|---|---|
| <img class="tg-icon" src="../treegov/gui/resources/icons/node-both.svg" width="16" height="16" alt=""/> | **Nodo > Solo tabla / Solo gráfico / Tabla y gráfico** | — | Alterna el diseño de cada tarjeta entre solo tabla, solo gráfico o ambos |
| <img class="tg-icon" src="../treegov/gui/resources/icons/sample-train.svg" width="16" height="16" alt=""/> | **Muestra > Entrenamiento / Prueba (OOS) / Fuera de tiempo (OOT)** | — | Cambia la cohorte evaluada en todos los paneles (Prueba y OOT activan bloqueo Solo lectura) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/orient-td.svg" width="16" height="16" alt=""/> | **Orientación > Arriba hacia abajo / Izquierda a derecha / Derecha a izquierda** | — | Cambia la orientación del árbol en el lienzo y en el Mapa del árbol |
| <img class="tg-icon" src="../treegov/gui/resources/icons/zoom-in.svg" width="16" height="16" alt=""/> | **Zoom > Acercar** | `Ctrl++`, `Ctrl+=` | Incrementa el nivel de ampliación del lienzo |
| <img class="tg-icon" src="../treegov/gui/resources/icons/zoom-out.svg" width="16" height="16" alt=""/> | **Zoom > Alejar** | `Ctrl+-` | Reduce el nivel de ampliación del lienzo |
| <img class="tg-icon" src="../treegov/gui/resources/icons/zoom-fit.svg" width="16" height="16" alt=""/> | **Zoom > Ajustar** | `Ctrl+0` | Escala el árbol completo al área visible del lienzo |
| — | **Zoom > 100%** | `Ctrl+1` | Restablece el zum exacto al `100%` |
| <img class="tg-icon" src="../treegov/gui/resources/icons/dock-left.svg" width="16" height="16" alt=""/> | **Paneles > Proyecto y mapa** | `F7` | Muestra u oculta el panel izquierdo de Explorador y Mapa del árbol |
| <img class="tg-icon" src="../treegov/gui/resources/icons/dock-right.svg" width="16" height="16" alt=""/> | **Paneles > Inspector y HUD de gobernanza** | `F8` | Muestra u oculta el panel derecho de Inspector y HUD de gobernanza |
| — | **Paneles > Restablecer diseño** | — | Restaura los tamaños y proporciones predeterminados de los paneles |
| — | **Formato de vista activa** | — | Configura la vista de Ganancias (Nodos frente a Percentiles y orden de entrenamiento) |
| — | **Tema > Claro / Oscuro** | — | Cambia en vivo el tema visual WCAG 2.1 AA en todas las ventanas |
| — | **Idioma > English / Español** | — | Cambia al instante el idioma de la interfaz en todos los controles |

### Menú 4: Árbol

| Icono | Opción de menú | Atajo | Función |
|---|---|---|---|
| <img class="tg-icon" src="../treegov/gui/resources/icons/new-model.svg" width="16" height="16" alt=""/> | **Nuevo árbol** | `Ctrl+N` | Crea y entrena una nueva pestaña de árbol mediante el asistente en 5 pasos |
| <img class="tg-icon" src="../treegov/gui/resources/icons/define-variable.svg" width="16" height="16" alt=""/> | **Definir variable** | `Ctrl+Shift+V` | Abre el editor multivariable de perfiles, niveles de medición e intervalos |
| <img class="tg-icon" src="../treegov/gui/resources/icons/define-split.svg" width="16" height="16" alt=""/> | **Opciones avanzadas** | `Ctrl+Shift+A` | Abre opciones dinámicas del motor (reglas de parada, parámetros, poda, prob. a priori, costes) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/train.svg" width="16" height="16" alt=""/> | **Entrenar** | `F5` | Lanza el asistente de modelado en 5 pasos sobre el árbol activo |
| <img class="tg-icon" src="../treegov/gui/resources/icons/evaluate-oos.svg" width="16" height="16" alt=""/> | **Estudio Univariado (Cribado masivo)** | — | Abre la ventana autónoma del Estudio de Cribado Univariado Masivo |
| <img class="tg-icon" src="../treegov/gui/resources/icons/prune.svg" width="16" height="16" alt=""/> | **Podar Árbol** | `Ctrl+Shift+P` | Abre secuencia CCP, poda manual de subárbol, poda automática 1-SE y restauración $T_0$ |
| <img class="tg-icon" src="../treegov/gui/resources/icons/prune.svg" width="16" height="16" alt=""/> | **Crecer Árbol y Podar (1-SE)** | — | Ejecuta directamente poda automatizada $m$-SE de Breiman sobre el árbol activo |
| — | **Crecer Árbol Un Nivel / Quitar Un Nivel del Árbol** | — | Expande todas las hojas elegibles un nivel o colapsa el nivel más profundo |
| — | **Crecer Rama / Quitar Rama** | — | Induce un subárbol óptimo desde una hoja o colapsa un nodo interno |
| — | **Seleccionar Predictor / Seleccionar Subrogado** | — | Elige un predictor alternativo ordenado o promueve un subrogado C&RT |
| — | **Definir División** | — | Define manualmente fronteras continuas, ordinales o nominales |
| <img class="tg-icon" src="../treegov/gui/resources/icons/move-one-left.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/move-one-right.svg" width="16" height="16" alt=""/> | **Mover nodo a la izquierda / derecha** | — | Reordena visualmente ramas hermanas categóricas o discretizadas (invariante al enrutamiento) |

### Menú 5: Validación y MRM *(titulado Análisis en modo `RESEARCH`)*

| Icono | Opción de menú | Atajo | Función |
|---|---|---|---|
| <img class="tg-icon" src="../treegov/gui/resources/icons/evaluate-oos.svg" width="16" height="16" alt=""/> | **Evaluar muestra de prueba (OOS)** | `Ctrl+Shift+E` | Calcula métricas de discriminación y calibración en *holdout* o CV $K$-Fold |
| — | **Ver validación cruzada (CV)** | — | Muestra resultados por pliegue y agregados de CV $K$-Fold en Validación y Estabilidad |
| <img class="tg-icon" src="../treegov/gui/resources/icons/load-oot.svg" width="16" height="16" alt=""/> | **Cargar cohorte fuera de tiempo (OOT)** *(`RESEARCH`: Evaluación fuera de tiempo)* | — | Carga una cohorte temporal del Grupo 1 y calcula desempeño OOT, PSI, CSI y Caída de Gini |
| — | **Puntuación por lotes** *(`RESEARCH`: Predicción por lotes)* | — | Abre la puntuación atómica por bloques hacia `.csv` o `.parquet` |
| — | **Comparación Campeón-Retador** *(`RESEARCH`: Comparación de modelos)* | — | Abre la comparación no modal Champion-Challenger ($\Delta = \text{Retador} - \text{Campeón}$) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/gov-banking.svg" width="16" height="16" alt=""/> | **Pérdida Crediticia Esperada (IFRS 9 / ECL)** | — | Abre la calculadora ECL IFRS 9 a un periodo (restringida estrictamente al modo `BANKING`) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/audit-shield.svg" width="16" height="16" alt=""/> | **Ver bitácora de auditoría** *(`RESEARCH`: Historial de ediciones manuales)* | `Ctrl+Shift+M` | Abre la bitácora no modal de 6 columnas de intervenciones manuales |

### Menú 6: Ventana

| Opción de menú | Atajo | Función |
|---|---|---|
| **Cerrar esta pestaña** | `Ctrl+W` | Cierra la pestaña del árbol activo |
| **Cerrar todas menos esta** | — | Cierra todas las pestañas abiertas salvo la activa |
| **Cerrar solo árboles univariados [U]** | — | Cierra únicamente las pestañas univariadas promovidas conservando los árboles multivariados |
| **Cerrar todos los árboles del proyecto** | — | Cierra todas las pestañas conservando la referencia del conjunto de datos cargado |
| **Árbol siguiente** | `Ctrl+Tab` | Activa la siguiente pestaña de árbol en el espacio central |
| **Árbol anterior** | `Ctrl+Shift+Tab` | Activa la pestaña de árbol anterior en el espacio central |
| **Restablecer diseño** | — | Restaura tamaños y visibilidad predeterminados de paneles |
| **`1. <Nombre del árbol>` … `N. <Nombre del árbol>`** | — | Selector dinámico directo de todos los árboles abiertos en el proyecto |

### Menú 7: Ayuda

| Opción de menú | Atajo | Función |
|---|---|---|
| **Manual de usuario** | `Shift+F1` | Abre este visor integrado del Manual de usuario bilingüe sin conexión con búsqueda en vivo, índice lateral y exportación HTML5 portátil al navegador |
| **Referencia de atajos de teclado** | `F1` | Muestra la referencia agrupada de atajos de teclado |
| **Guía de modos de gobernanza** | — | Explica los modos `BANKING` y `RESEARCH`, el piso de PD y las reglas de auditoría |
| **Guía de colores de nodos** | — | Muestra la leyenda visual de las bandas de riesgo relativo en `BANKING` ($r_0$) y los encabezados neutros en `RESEARCH` |
| **Referencias académicas y regulatorias** | — | Bibliografía institucional buscable (`26` artículos arbitrados + `4` normas regulatorias) con enlaces clicables |
| **Acerca de TreeGov** | — | Muestra versión, licencia Apache 2.0, autoría y detalles del repositorio |

### Atajos adicionales de navegación del espacio de trabajo

| Atajo | Acción |
|---|---|
| `Alt+1` | Cambiar a la subvista **Árbol** |
| `Alt+2` | Cambiar a la subvista **Resumen** |
| `Alt+3` | Cambiar a la subvista **Ganancias y Riesgos** |
| `Alt+4` | Cambiar a la subvista **Reglas** |
| `Alt+5` | Cambiar a la subvista **Visor de Datos** |
| `F6` | Rotar el foco de teclado entre Explorador de proyecto, Espacio central, Inspector HUD y Barra de menús |
| `F7` / `F8` | Mostrar u ocultar Panel izquierdo (Proyecto y mapa) / Panel derecho (Inspector y HUD de gobernanza) |
| `F2` | Renombrar en línea el árbol resaltado dentro del Explorador de proyecto |

---

## 13. Servidor MCP local (`treegov-mcp`, 45 herramientas) y gobernanza institucional de IA

TreeGov incluye un servidor local *headless* de **Model Context Protocol (MCP)** (`treegov-mcp`) que expone **45 herramientas analíticas sincronizadas** sobre transporte local `stdio`: cero dependencias gráficas, cero telemetría y cero tráfico saliente de red desde el proceso del servidor.

### Confinamiento del espacio de trabajo y controles de integridad de archivos

- **Confinamiento por directorio (`TREEGOV_MCP_ROOT`):** toda herramienta MCP que lee o escribe archivos (`load_dataset`, `load_oot`, `score_batch`, `calculate_ecl`, `compare_champion_challenger`, `export_univariate_features`, `export_model_json`, `export_model_xml`) resuelve y confina estrictamente todas las rutas dentro de **`TREEGOV_MCP_ROOT`** (por defecto el directorio de trabajo actual del servidor). Cualquier intento de escape fuera de `TREEGOV_MCP_ROOT` o la inclusión de bytes nulos (`\x00`) se rechaza de inmediato.
- **Extensiones de archivo autorizadas:** las herramientas de lectura aceptan estrictamente los **7 formatos tabulares del Grupo 1** (`.csv`, `.csv.gz`, `.tsv`, `.txt`, `.xlsx`, `.parquet`, `.feather`). La salida de puntuación por lotes acepta `.csv` o `.parquet`; las exportaciones univariadas aceptan `.csv`, `.parquet` y `.sql`; las exportaciones estructuradas de modelo aceptan `.json` o `.xml`. Las extensiones no admitidas (`.xls`, `.py`, etc.) se rechazan explícitamente.
- **Escritura atómica y protección antisobrescritura:** las exportaciones a disco utilizan archivos temporales intermedios y rechazan sobrescribir archivos existentes o el propio archivo de entrada salvo autorización explícita.
- **Respuestas compactas y esquemas estrictos:** las respuestas de estado de sesión omiten arreglos masivos de índices (`train_idx`, `test_idx`, `cv_folds`) y entregan conteos escalares compactos (`n_train`, `n_test`, `n_cv_folds`) para que carteras de más de 500,000 registros permanezcan dentro de la ventana de contexto del modelo de IA; los parámetros enteros rechazan conversión silenciosa desde booleanos (`StrictInt`) y la serialización JSON exige números finitos (`allow_nan=False`).

### Configuración para Claude Desktop (`claude_desktop_config.json`)

Edite el archivo de configuración de Claude Desktop:
- **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`
- **macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`

Agregue el bloque del servidor `treegov` dentro de `mcpServers`:

```json
{
  "mcpServers": {
    "treegov": {
      "command": "treegov-mcp",
      "args": [],
      "env": {
        "TREEGOV_MCP_ROOT": "/ruta/a/su/espacio_de_trabajo",
        "PYTHONUTF8": "1"
      }
    }
  }
}
```

- **Nota para entornos virtuales en Windows:** si `treegov` se instaló dentro de un entorno virtual dedicado en lugar del `PATH` global, indique en `"command"` la ruta completa al lanzador `treegov-mcp` dentro de la carpeta `Scripts` de su entorno (por ejemplo, `"C:\\ruta\\al\\entorno\\Scripts\\treegov-mcp"`) y asigne `"TREEGOV_MCP_ROOT"` a su carpeta autorizada de datos (p. ej., `"C:\\ruta\\al\\espacio_de_trabajo"`).
- **Reinicio obligatorio:** guarde `claude_desktop_config.json` y reinicie completamente Claude Desktop para que aparezcan las 45 herramientas de TreeGov.

### Configuración para Claude Code (`claude mcp add`)

Registre `treegov-mcp` directamente desde su terminal con el CLI de Claude Code:

```bash
claude mcp add --transport stdio --env TREEGOV_MCP_ROOT=/ruta/a/su/espacio_de_trabajo --env PYTHONUTF8=1 treegov -- treegov-mcp
```

En Windows PowerShell con entorno virtual:

```powershell
claude mcp add --transport stdio --env TREEGOV_MCP_ROOT=C:\ruta\al\espacio_de_trabajo --env PYTHONUTF8=1 treegov -- C:\ruta\al\entorno\Scripts\treegov-mcp
```

Verifique que el servidor local figure conectado y activo:

```bash
claude mcp list
```

### Configuración para Antigravity (`mcp_config.json`)

Añada la siguiente entrada en su archivo `mcp_config.json` de Antigravity (ajustando la ruta de trabajo y el comando a su entorno):

```json
{
  "mcpServers": {
    "treegov": {
      "command": "treegov-mcp",
      "args": [],
      "env": {
        "TREEGOV_MCP_ROOT": "/ruta/a/su/espacio_de_trabajo",
        "PYTHONUTF8": "1"
      }
    }
  }
}
```

*(En Windows con entorno virtual, indique en `"command"` la ruta completa al lanzador `treegov-mcp` dentro de la carpeta `Scripts` de su entorno y en `"TREEGOV_MCP_ROOT"` la carpeta de sus datos, por ejemplo `"C:\\ruta\\al\\espacio_de_trabajo"`.)*

### Configuración para OpenCode (`opencode mcp add` / `opencode.json`)

Registre `treegov-mcp` directamente desde la línea de comandos de OpenCode:

```bash
opencode mcp add treegov -- treegov-mcp
```

O defínalo explícitamente en `opencode.json` fijando `TREEGOV_MCP_ROOT` a su carpeta de trabajo:

```json
{
  "mcp": {
    "treegov": {
      "type": "local",
      "command": ["treegov-mcp"],
      "environment": {
        "TREEGOV_MCP_ROOT": "/ruta/a/su/espacio_de_trabajo",
        "PYTHONUTF8": "1"
      }
    }
  }
}
```

> **Advertencia: Política institucional de Tecnología y Seguridad de la Información.**
>
> - Aunque `treegov-mcp` se ejecuta **100% en local sobre `stdio`** sin telemetría y confina todo acceso a archivos estrictamente dentro de `TREEGOV_MCP_ROOT`, **toda respuesta JSON devuelta a Claude Desktop, Claude Code, Antigravity, OpenCode o cualquier otro cliente MCP ingresa en la ventana de contexto del modelo de IA configurado en dicho cliente** —incluidos nombres de columnas, métricas agregadas, reglas de decisión y cualquier fila devuelta por `get_data_preview` o `get_node_cases`—.
> - En consecuencia, dentro de instituciones bancarias reguladas, habilitar integraciones con agentes de IA mediante MCP —y determinar si un plan empresarial corporativamente aprobado o un modelo local (*on-premise*) está autorizado para datos reales de cartera— **depende estrictamente de las políticas de Tecnología y Seguridad de la Información** y de los controles formales de aprobación interna de cada entidad.
> - **Garantía sin conexión:** los analistas bancarios que deban mantener todos los datos de cartera estrictamente aislados de cualquier modelo de IA pueden trabajar en todo momento con la **Estación de trabajo de escritorio (`treegov-gui`)** o la **interfaz `Session` en Python**, ambas **100% locales y sin conexión** y que jamás requieren un cliente MCP ni un modelo de IA.

### Flujos con múltiples carteras mediante `reset_session()`

Una instancia activa de `treegov-mcp` mantiene una única sesión analítica `Session` protegida ante concurrencia mediante un cerrojo `RLock`. Siempre que cambie de una cartera o conjunto de datos a otro dentro de la misma conversación con un agente, invoque primero **`reset_session()`** para devolver la sesión limpiamente a `FlowState.EMPTY` y vaciar todas las cachés de datos, particiones, árboles entrenados, cohortes OOT, intervenciones y estudios univariados antes de invocar `load_dataset(...)` sobre el siguiente archivo.

### Catálogo completo de las 45 herramientas MCP (8 categorías)

#### 1. Descubrimiento y ciclo de vida (6 herramientas)
| Herramienta | Propósito |
|---|---|
| `list_engines` | Devuelve descriptores JSON, capacidades y tipos de objetivo admitidos en v1.0 para todos los motores de caja blanca registrados |
| `get_session_state` | Devuelve el `FlowState` actual, el resumen de gobernanza y conteos compactos de partición (`n_train`, `n_test`, `n_cv_folds`) |
| `reset_session` | Reinicia la sesión completamente a `FlowState.EMPTY`, limpiando el conjunto de datos y todas las cachés |
| `reset_to_data_loaded` | Reinicia especificación, partición y modelo entrenado manteniendo el conjunto de datos actual en memoria |
| `load_dataset` | Carga un conjunto de datos tabular local del Grupo 1 dentro de `TREEGOV_MCP_ROOT` |
| `get_data_preview` | Devuelve una vista previa acotada en JSON nativo de filas y columnas del archivo cargado |

#### 2. Perfilado y configuración (6 herramientas)
| Herramienta | Propósito |
|---|---|
| `describe_dataset` | Perfila nombres de columnas y tipos de medición inferidos del conjunto de datos cargado |
| `describe_all_variables` | Devuelve metadatos completos de perfilado de solo lectura (válidos, faltantes, distintos, mínimo y máximo) para cada columna |
| `describe_target` | Inspecciona la distribución de clases, cardinalidad y clase de evento sugerida de una columna objetivo |
| `describe_weight_column` | Valida una columna candidata de pesos muestrales verificando positividad estricta y ausencia de nulos |
| `describe_population_column` | Inspecciona los valores únicos y conteos de una columna candidata de filtro poblacional |
| `fix_spec` | Fija objetivo, clase de interés, etiquetas de clase, predictores, niveles de medición, intervalos, pesos y filtro poblacional |

#### 3. Particionamiento, entrenamiento y poda (6 herramientas)
| Herramienta | Propósito |
|---|---|
| `partition` | Genera partición *Holdout* estratificada por conteo o peso, Validación cruzada $K$-Fold estratificada o modo Exploratorio (`scheme="none"`) |
| `train` | Entrena un árbol de caja blanca (`CHAID`, `CHAID_EXHAUSTIVE`, `CRT`, `QUEST`) con gobernanza, costes, probabilidades a priori y reglas de parada |
| `grow_and_prune` | Crece un árbol máximo y selecciona automáticamente el subárbol óptimo mediante la regla $m$-SE de Breiman (1-SE por defecto) |
| `get_prune_sequence` | Devuelve la secuencia de poda coste-complejidad ($\alpha$, hojas terminales y riesgo de resustitución) |
| `prune` | Aplica poda coste-complejidad a un umbral $\alpha$ específico (o restaura $T_0$) |
| `get_summary` | Devuelve el resumen estructurado de modelo MRM en 4 secciones de la sesión activa |

#### 4. Edición interactiva por nodo (5 herramientas)
| Herramienta | Propósito |
|---|---|
| `list_node_candidates` | Ordena predictores candidatos elegibles, estadísticas observadas del nodo y subrogados persistentes disponibles |
| `grow_node` | Ejecuta `grow_one_level`, `grow_branch`, `remove_branch` o `remove_one_level` con justificación MRM |
| `edit_node_split` | Aplica `select_predictor`, `select_surrogate` o `define_split` manual (continuo, ordinal o nominal) |
| `reorder_node_children` | Intercambia un nodo hijo categórico o discretizado con su hermano izquierdo o derecho (invariante al enrutamiento) |
| `intervene_node` | Ejecuta intervención manual auditada sobre un nodo (`prune_branch`, `revert_override` o `redo_override`) |

#### 5. Validación, diagnósticos y casos (8 herramientas)
| Herramienta | Propósito |
|---|---|
| `evaluate_oos` | Calcula métricas de discriminación y calibración en *holdout* OOS o CV $K$-Fold con `unseen_policy` configurable |
| `get_cv_report` | Devuelve métricas por pliegue y agregadas de validación cruzada $K$-Fold cuando se ejecutó CV |
| `load_oot` | Carga una cohorte Fuera de tiempo del Grupo 1 (ignorando columnas extra no referenciadas y permitiendo recargas secuenciales) |
| `evaluate_oot` | Calcula discriminación OOT, calibración, PSI, CSI y diagnósticos de degradación por Caída de Gini |
| `get_oos_oot_report` | Devuelve el informe plano combinado de validación y estabilidad OOS/OOT |
| `get_gains_table` | Devuelve la tabla de Ganancias por hoja terminal o tramo porcentual con `hold_training_order` opcional |
| `get_classification_matrix` | Devuelve la Matriz de Clasificación Errónea $K \times K$, Riesgo estimado, Error estándar y Exactitud |
| `get_node_cases` | Devuelve filas crudas paginadas del conjunto de datos enrutadas a un nodo o conjunto de nodos disjuntos |

#### 6. Reglas productivas y exportaciones de modelo (6 herramientas)
| Herramienta | Propósito |
|---|---|
| `get_rules` | Devuelve reglas de decisión gobernadas en cualquiera de los 6 formatos para todo el árbol o un subárbol |
| `export_sql` | Exporta ANSI SQL productivo (`CASE WHEN`, imputación `COALESCE`, `unseen_policy` y Bloque de auditoría de gobernanza) |
| `export_python` | Exporta código puro en Python sin dependencias externas con imputación embebida y metadatos de gobernanza |
| `export_markdown` | Exporta documentación legible de reglas en Markdown para expedientes de validación |
| `export_model_json` | Exporta el artefacto estructurado completo del modelo en JSON (nodos, reglas, imputaciones y sello de gobernanza) |
| `export_model_xml` | Exporta el artefacto completo `<TreeGovModel>` en XML con metadatos de gobernanza |

#### 7. Cribado univariado masivo (5 herramientas)
| Herramienta | Propósito |
|---|---|
| `run_univariate_study` | Ejecuta un estudio autónomo de cribado univariado a nivel de proyecto directamente desde `FlowState.DATA_LOADED` |
| `get_univariate_trees` | Ajusta árboles univariados gobernados en *holdout*, CV $K$-Fold libre de fugas o modo exploratorio |
| `get_univariate_bins_table` | Devuelve la tabla consolidada de tramos univariados por hoja (`PD`, `logit`, conteos y reglas de corte) |
| `get_univariate_rules_bundle` | Devuelve un paquete consolidado de reglas multipredictor en formato SQL, Python, Decisión o Markdown |
| `export_univariate_features` | Exporta columnas ajustadas en entrenamiento (prefijos `pd`, `node`, `bin`, `logit_pd`) a CSV/Parquet más ANSI SQL opcional |

#### 8. Puntuación, comparación y ECL IFRS 9 (3 herramientas)
| Herramienta | Propósito |
|---|---|
| `score_batch` | Puntúa por bloques cualquier archivo tabular del Grupo 1 y escribe salida atómica `.csv` o `.parquet` |
| `compare_champion_challenger` | Compara Campeón frente a Retador sobre un archivo de evaluación del Grupo 1 ($\Delta = \text{Retador} - \text{Campeón}$) |
| `calculate_ecl` | Calcula ECL IFRS 9 por etapas a un periodo sobre un archivo de cartera del Grupo 1 (exclusivo modo `BANKING`) |

---

## 14. Glosario de siglas

| Sigla | Término completo | Significado operativo en TreeGov |
|---|---|---|
| **PD** | *Probability of Default* (Probabilidad de incumplimiento) | Probabilidad estimada por segmento (suavizada y con piso en `BANKING`; tasa empírica en `RESEARCH`) |
| **LGD** | *Loss Given Default* (Severidad de la pérdida) | Porcentaje de la exposición que se espera perder ante incumplimiento (entrada para ECL IFRS 9) |
| **EAD** | *Exposure at Default* (Exposición al incumplimiento) | Exposición monetaria sujeta a pérdida crediticia al momento del incumplimiento (entrada para ECL IFRS 9) |
| **ECL** | *Expected Credit Loss* (Pérdida crediticia esperada) | Provisión analítica de referencia a un periodo bajo IFRS 9 ($\text{PD} \times \text{LGD} \times \text{EAD} \times d$) |
| **EIR** | *Effective Interest Rate* (Tasa de interés efectiva) | Tasa anual opcional de descuento aplicada como $d = 1 / (1 + \text{EIR})$ en ECL a un periodo |
| **MRM** | *Model Risk Management* (Gestión del riesgo de modelos) | Disciplina institucional de gobernanza para solidez conceptual, validación, monitoreo y trazabilidad |
| **IRB** | *Internal Ratings-Based* (Enfoque basado en calificaciones internas) | Marco de capital crediticio de Basilea bajo el cual aplica el piso de PD no soberano (CRE 32.4) |
| **TTC** | *Through-the-Cycle* (A través del ciclo) | Estándar de calibración de PD neutral al ciclo económico (mantenido por la institución fuera de TreeGov) |
| **PIT** | *Point-in-Time* (En un punto del tiempo) | PD contable corriente que refleja las condiciones económicas vigentes (p. ej., `pd_current` bajo IFRS 9) |
| **OOS** | *Out-of-Sample* (Fuera de muestra) | Partición de prueba retenida para evaluación independiente de discriminación y calibración |
| **OOT** | *Out-of-Time* (Fuera de tiempo) | Cohorte temporal externa usada para evaluar desempeño futuro y deriva poblacional |
| **CV** | *Cross-Validation* (Validación cruzada) | Validación estratificada $K$-Fold fuera de pliegue con imputación libre de fugas por pliegue |
| **PSI** | *Population Stability Index* (Índice de estabilidad poblacional) | Métrica de desplazamiento en la distribución por hojas entre Entrenamiento y OOT (`< 0.10` / `0.10–0.25` / `> 0.25`) |
| **CSI** | *Characteristic Stability Index* (Índice de estabilidad de características) | Métrica de desplazamiento en la distribución de cada predictor entre Entrenamiento y OOT |
| **ROC** | *Receiver Operating Characteristic* | Curva que relaciona la Tasa de Verdaderos Positivos frente a la Tasa de Falsos Positivos por umbral |
| **AUC** | *Area Under the ROC Curve* (Área bajo la curva ROC) | Métrica de discriminación (Wilcoxon-Mann-Whitney en binario; media por pares OvO $M$ de Hand & Till para $K > 2$) |
| **KS** | Estadístico Kolmogorov-Smirnov | Máxima separación entre distribuciones acumuladas de eventos y no eventos (peor caso por pares simetrizados para $K > 2$) |
| **Gini** | Coeficiente de Gini | Reescalamiento lineal del AUC ($\text{Gini} = 2 \cdot \text{AUC} - 1$) estándar en riesgo de crédito |
| **PR-AUC** | Área bajo la curva Precisión-Exhaustividad | *Average Precision* escalonado (promedio micro agrupado en $N \cdot K$ pares para $K > 2$) |
| **Brier** | Puntaje Brier | Regla de puntuación propia que mide el error cuadrático medio probabilístico (factor $\frac{1}{2}$ para $K > 2$) |
| **HL** | Prueba Hosmer-Lemeshow | Prueba $\chi^2$ de bondad de ajuste de calibración externa, exclusivamente binaria (`None` para $K > 2$) |
| **WOE** | *Weight of Evidence* (Peso de la evidencia) | Desviación log-odds respecto a la tasa base muestral; excluida deliberadamente en favor de variables estimadas por segmento con prefijos `pd` / `logit_pd` |
| **IV** | *Information Value* (Valor de información) | Suma univariada de separación derivada de `WOE`; excluida deliberadamente en TreeGov |
| **CCP** | *Cost-Complexity Pruning* (Poda coste-complejidad) | Secuencia anidada de Breiman de eslabón más débil que minimiza $R_\alpha(T) = R(T) + \alpha \lvert \tilde{T} \rvert$ |
| **1-SE** | Regla de un error estándar | Regla de parsimonia de Breiman que elige el subárbol más pequeño dentro de $1$ SE del riesgo mínimo |
| **QDA** | *Quadratic Discriminant Analysis* (Análisis discriminante cuadrático) | Estimador de punto de corte continuo en Etapa 2 de QUEST para objetivos binarios vía fórmula de Citardauq |
| **MCP** | *Model Context Protocol* | Protocolo local sobre `stdio` expuesto por `treegov-mcp` (45 herramientas analíticas) |

---

## 15. Bibliografía académica y marco regulatorio (`26 + 4`)

Cada fórmula estadística, rutina numérica, diagnóstico de validación y control de gobernanza en TreeGov está trazado directamente a su publicación arbitrada por pares (`26` referencias académicas) o estándar supervisor prudencial (`4` marcos regulatorios), coincidiendo íntegramente con `docs/methodology.md` y **Ayuda > Referencias académicas y regulatorias** dentro de la Estación de trabajo de escritorio.

### Referencias académicas (26 fuentes arbitradas por pares)

#### Algoritmos de inducción de árboles: CHAID, Exhaustive CHAID y QUEST (10)
1. **Agresti, A. (2013).** *Categorical Data Analysis* (3rd ed.), §3.2.1. Wiley. [Wiley](https://www.wiley.com/en-us/Categorical+Data+Analysis%2C+3rd+Edition-p-9780470463635)
2. **Biggs, D., de Ville, B., & Suen, E. (1991).** *A Method of Choosing Multiway Partitions for Classification and Decision Trees*. Journal of Applied Statistics 18(1), 49–62. [doi:10.1080/02664769100000005](https://doi.org/10.1080/02664769100000005)
3. **Brown, M. B., & Forsythe, A. B. (1974).** *Robust Tests for the Equality of Variances*. Journal of the American Statistical Association 69(346), 364–367. [doi:10.1080/01621459.1974.10482955](https://doi.org/10.1080/01621459.1974.10482955)
4. **Cochran, W. G. (1954).** *Some Methods for Strengthening the Common Chi-2 Tests*. Biometrics 10(4), 417–451. [doi:10.2307/3001616](https://doi.org/10.2307/3001616)
5. **Fisher, R. A. (1925).** *Statistical Methods for Research Workers*. Oliver & Boyd, Edinburgh (reimpresión de Springer de 1992 en *Breakthroughs in Statistics*, vol. II). [doi:10.1007/978-1-4612-4380-9_6](https://doi.org/10.1007/978-1-4612-4380-9_6)
6. **Kass, G. V. (1980).** *An Exploratory Technique for Investigating Large Quantities of Categorical Data*. Journal of the Royal Statistical Society C (Applied Statistics) 29(2), 119–127. [doi:10.2307/2986296](https://doi.org/10.2307/2986296)
7. **Levene, H. (1960).** *Robust tests for equality of variances*. In *Contributions to Probability and Statistics*, Stanford University Press, 278–292. [Stanford University Press](https://www.sup.org/books/title/?id=2716)
8. **Loh, W.-Y., & Shih, Y.-S. (1997).** *Split Selection Methods for Classification Trees*. Statistica Sinica 7(4), 815–840. [Statistica Sinica](https://www.statistica.sinica.edu.tw/old/v7n4/loh7412.htm)
9. **Pearson, K. (1900).** *On the criterion that a given system of deviations from the probable in the case of a correlated system of variables is such that it can be reasonably supposed to have arisen from random sampling*. Philosophical Magazine Ser. 5, 50(302), 157–175. [doi:10.1080/14786440009463897](https://doi.org/10.1080/14786440009463897)
10. **Press, W. H., Teukolsky, S. A., Vetterling, W. T., & Flannery, B. P. (2007).** *Numerical Recipes: The Art of Scientific Computing* (3rd ed.), §5.6. Cambridge University Press. [Numerical Recipes](https://numerical.recipes/)

#### C&RT, poda, subrogados y estabilidad numérica de varianza (2)
11. **Breiman, L., Friedman, J. H., Olshen, R. A., & Stone, C. J. (1984).** *Classification and Regression Trees*. Wadsworth / Chapman & Hall/CRC. [doi:10.1201/9781315139470](https://doi.org/10.1201/9781315139470)
12. **Chan, T. F., Golub, G. H., & LeVeque, R. J. (1983).** *Algorithms for Computing the Sample Variance: Analysis and Recommendations*. The American Statistician 37(3), 242–247. [doi:10.1080/00031305.1983.10483115](https://doi.org/10.1080/00031305.1983.10483115)

#### Métricas de calibración y discriminación (9)
13. **Brier, G. W. (1950).** *Verification of forecasts expressed in terms of probability*. Monthly Weather Review 78(1), 1–3. [doi:10.1175/1520-0493(1950)078<0001:VOFEIT>2.0.CO;2](https://doi.org/10.1175/1520-0493(1950)078%3C0001:VOFEIT%3E2.0.CO;2)
14. **Davis, J., & Goadrich, M. (2006).** *The relationship between Precision-Recall and ROC curves*. Proceedings of the 23rd International Conference on Machine Learning (ICML), 233–240. [doi:10.1145/1143844.1143874](https://doi.org/10.1145/1143844.1143874)
15. **Fagerland, M. W., Hosmer, D. W., & Bofin, A. M. (2012).** *Multinomial goodness-of-fit tests for logistic regression models*. Statistics in Medicine 31(30), 4238–4253. [doi:10.1002/sim.5348](https://doi.org/10.1002/sim.5348)
16. **Hand, D. J., & Till, R. J. (2001).** *A simple generalisation of the area under the ROC curve for multiple class classification problems*. Machine Learning 45(2), 171–186. [doi:10.1023/A:1010920819831](https://doi.org/10.1023/A:1010920819831)
17. **Hanley, J. A., & McNeil, B. J. (1982).** *The meaning and use of the area under a receiver operating characteristic (ROC) curve*. Radiology 143(1), 29–36. [doi:10.1148/radiology.143.1.7063747](https://doi.org/10.1148/radiology.143.1.7063747)
18. **Hosmer, D. W., & Lemeshow, S. (1980).** *A goodness-of-fit test for the multiple logistic regression model*. Communications in Statistics — Theory and Methods 9(10), 1043–1069. [doi:10.1080/03610928008827941](https://doi.org/10.1080/03610928008827941)
19. **Hosmer, D. W., Lemeshow, S., & Sturdivant, R. X. (2013).** *Applied Logistic Regression* (3rd ed.). Wiley. [doi:10.1002/9781118548387](https://doi.org/10.1002/9781118548387)
20. **Jeffreys, H. (1946).** *An invariant form for the prior probability in estimation problems*. Proceedings of the Royal Society of London A 186(1007), 453–461. [doi:10.1098/rspa.1946.0056](https://doi.org/10.1098/rspa.1946.0056)
21. **Massey, F. J. (1951).** *The Kolmogorov-Smirnov Test for Goodness of Fit*. Journal of the American Statistical Association 46(253), 68–78. [doi:10.1080/01621459.1951.10500769](https://doi.org/10.1080/01621459.1951.10500769)

#### Estabilidad, validación cruzada, estratificación y muestreo ponderado (5)
22. **Graham, R. L. (1969).** *Bounds on Multiprocessing Timing Anomalies*. SIAM Journal on Applied Mathematics 17(2), 416–429. [doi:10.1137/0117039](https://doi.org/10.1137/0117039)
23. **Heeringa, S. G., West, B. T., & Berglund, P. A. (2010).** *Applied Survey Data Analysis*. Chapman & Hall/CRC. [doi:10.1201/9781420080674](https://doi.org/10.1201/9781420080674)
24. **Kish, L. (1965).** *Survey Sampling*. Wiley. [Wiley](https://www.wiley.com/en-us/Survey+Sampling-p-9780471109495)
25. **Kohavi, R. (1995).** *A study of cross-validation and bootstrap for accuracy estimation and model selection*. Proceedings of the 14th International Joint Conference on Artificial Intelligence (IJCAI), 1137–1143. [IJCAI](https://www.ijcai.org/Proceedings/95-2/Papers/016.pdf)
26. **Siddiqi, N. (2006).** *Credit Risk Scorecards: Developing and Implementing Intelligent Credit Scoring*. Wiley. [doi:10.1002/9781119201731](https://doi.org/10.1002/9781119201731)

### Marco regulatorio (4 estándares supervisores)

1. **Federal Reserve SR 11-7 / OCC 2011-12:** *Supervisory Guidance on Model Risk Management* (Board of Governors of the Federal Reserve System / OCC, 2011). Respalda la solidez conceptual, la auditabilidad matemática de caja blanca, el análisis independiente OOS/OOT, el monitoreo continuo de estabilidad, la huella determinista SHA-256 de configuración y la bitácora de intervenciones manuales. [Fuente oficial](https://www.federalreserve.gov/supervisionreg/srletters/sr1107.htm)
2. **BCBS CRE 32.4:** *Basel Framework CRE32: IRB Approach — Risk Components* (Basel Committee on Banking Supervision, 2019). Sustenta el piso prudencial no soberano predeterminado de PD de $\ge 0.05\%$ (5 pbs) para segmentos corporativos, bancarios y minoristas en modo `BANKING`. [Fuente oficial](https://www.bis.org/basel_framework/chapter/CRE/32.htm)
3. **EBA/GL/2017/16:** *Guidelines on PD Estimation, LGD Estimation and the Treatment of Defaulted Exposures* (European Banking Authority, 2017). Sustenta los diagnósticos transparentes de calibración, la imputación libre de fugas en entrenamiento y la documentación del juicio experto en intervenciones. [Fuente oficial](https://www.eba.europa.eu/regulation-and-policy/model-validation/guidelines-on-pd-lgd-estimation-and-treatment-of-defaulted-assets)
4. **IFRS 9:** *IFRS 9 Financial Instruments (§5.5 / Apéndice A)* (IFRS Foundation / IASB, 2014). Sustenta la calculadora analítica de referencia de pérdida crediticia esperada a un periodo y escenario único ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$, Etapas deterministas 1/2/3, descuento EIR y $\text{PD} = 1.0$ en Etapa 3), restringida al modo `BANKING` y acotada explícitamente para complementar —nunca reemplazar— los motores corporativos de ECL de la institución. [Fuente oficial](https://www.ifrs.org/issued-standards/list-of-standards/ifrs-9-financial-instruments/)

---

*Para las demostraciones matemáticas completas de caja blanca y derivaciones extendidas, consulte [docs/methodology.md](methodology.md). Para las firmas completas de la interfaz `Session` en Python y de las herramientas MCP, consulte [docs/api.md](api.md).*
