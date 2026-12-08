# AGENTS.md — TreeGov

Instrucciones para agentes de IA que trabajen en este repositorio.

## Comandos esenciales (Windows PowerShell — entorno externo `treegov-311`)

> **HARD RULE (since Phase 1 Repo Hygiene, 20/11/2026):** **FORBIDDEN** to recreate `.venv/` inside the repository or install packages with `pip` into global system Python. The repository remains lightweight (~6 MB) and uses exclusively the external clean virtual environment `$env:LOCALAPPDATA\venvs\treegov-311` (Python 3.11.9, verified **`731/731` tests**, **`32` MCP tools**, **`44` live `frontend_v3/` modules**, **`47` exact SVGs**, **`EN=1034 == ES=1034`**, `workbench_shell.py = 550 L`, `treegov_gui.py` launches the GUI v2 `WorkbenchShell` by default, version `1.0.0rc9` preserved).

- **Activated form (short commands in a human terminal):**

    & "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\Activate.ps1"
    python -m pytest tests -q
    python -m pytest tests/test_tree_canvas_v2.py -v
    python treegov.py
    python treegov_gui.py

- **Forma directa (sin activar):**

    & "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\python.exe" -m pytest tests -q
    & "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\python.exe" treegov_gui.py

    # GUI con auto-quit (headless/CI)
    $env:QT_QPA_PLATFORM="offscreen"; $env:TREEGOV_GUI_AUTOQUIT_MS="2000"; & "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\python.exe" treegov_gui.py

- **Regla de Sandbox de Antigravity IDE:** dentro del sandbox estándar, `$env:LOCALAPPDATA\venvs\treegov-311` puede arrojar `UnauthorizedAccessException` por ubicarse fuera del workspace; usar `@' ... '@ | python -` en memoria para inspecciones `ast`/stdlib, y para ejecutar `pytest` o `treegov_gui.py` invocar `treegov-311` fuera del sandbox con aprobación humana o delegar la corrida a la terminal PowerShell del usuario.

## Comandos esenciales (WSL bash — respaldo)

    cd "<RUTA_WSL_DEL_REPO>"
    # Usar entorno externo WSL equivalente (no recrear .venv_linux dentro del repo)
    python -m pytest tests -q
    python treegov.py

## Arquitectura: sala limpia

- `backend_v3/` — Pure analytical layer. Zero Qt/PySide6 imports.
- `frontend_v3/` — Presentation layer (`44` live modules across Layers L0–L4; v2 GUI `WorkbenchShell` launched by default from `treegov_gui.py`). Zero analytical logic and zero `numpy`/`pandas`/`scipy` imports.
- Communication exclusively via `frontend_v3.session_coordinator.SessionCoordinator` (Layer L4) over `backend_v3.session_state.Session`, enforced by `tests/test_packaging.py::test_frontend_v3_strict_l0_l4_isolation`.

## Reglas de caja blanca

Prohibido importar las **12 raíces** bloqueadas por `backend_v3/import_guard.py`: `sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`. Toda fórmula con cita bibliográfica.

## Documentación obligatoria

Actualizar docs/audit_log.md al modificar código (formato: fecha, estado, artefactos, hallazgos, tests).

Verificación obligatoria tras cada tarea de agente: `python -m pytest tests -q`
y `git status`. No confiar en la notificación de éxito del agente sin esa
doble verificación.
Los line endings del repo están normalizados vía `.gitattributes`
(ver commit 7040046). No tocar esa configuración sin motivo documentado.

Cuando una sub-fase cierra (commit pusheado, suite verde), la
actualización de `docs/audit_log.md`, `docs/roadmap.md`,
`docs/estado_proyecto.md` y los documentos de contexto se hace EN EL
MISMO BLOQUE de trabajo, nunca en una sesión aparte. Aplazar la
documentación desincroniza los documentos de contexto respecto al
código real y fuerza reconstrucciones costosas al abrir un chat nuevo.
Excepciones: solo 504/timeout del proveedor de IA (se documenta al
volver), o cambio trivial de 1 línea consolidado en la entrada de
bloque. Ver `docs/roadmap.md` sección "Recorded architectural
decisions: Phase closure documentation: never deferred".

**Checklist de cierre ampliado a 8 documentos de sub-fase (12 en sincronización de release completo, alineado 29/11/2026).**
Al cerrar una sub-fase, la sincronización documental exige los 8 documentos núcleo (en cortes de release completos como Bloque `2H`/`2I` se sincronizan además `docs/philosophy.md`, `docs/philosophy.es.md`, `docs/security_audit.md` y `docs/methodology.md`, totalizando 12):
1. `docs/audit_log.md`: entrada de cierre.
2. `docs/roadmap.md`: estado de la fase y sección narrativa.
3. `docs/estado_proyecto.md`: conteo de tests real Y bloque narrativo de la fase cerrada.
4. `docs/contexto_para_nueva_sesion.md`: próximo paso.
5. `docs/prompt_para_asistente.md`: herramienta activa y estado.
6. `README.md` / `README.es.md`: versión, conteo de tests Y fila en la tabla de fases.
7. `docs/api.md`: superficie pública de la API.
8. `docs/design_decisions.md`: nueva entrada si el cambio introdujo un nuevo default o alteró un contrato de API.
Si alguno de los 8 no refleja el estado real, la sub-fase NO se considera cerrada. Motivo: el cierre de la Fase 3.8 el 19/10/2026 omitió la fila en el README, el bloque narrativo en `estado_proyecto.md` y la entrada en `design_decisions.md`, forzando un bloque de corrección post-cierre el 20/10/2026.

**Auditoría de consumidores antes de cambiar firmas públicas (regla #5 de `.treegovrules`).** Cuando una función gana parámetros obligatorios, todos sus consumidores se localizan y adaptan EN EL MISMO BLOQUE de trabajo, nunca en la sub-fase siguiente. Motivo: los 15 fallos evitables de la Fase 3.3.d vinieron de no auditar los helpers `_cfg()` de los tests E2E antes de cambiar `_train_pipeline`.

**Toda deuda técnica o pendiente detectado se registra en `docs/roadmap.md` en la misma sesión (regla #7 de `.treegovrules`).** Se anota en `Deferred` o en `Pending decisions`; mencionarlo solo en `audit_log.md` o en el chat no basta. El roadmap es la fuente de verdad de la deuda técnica; el `audit_log` es la bitácora cronológica. Motivo: el pendiente Aider/build/twine detectado el 12/10/2026 estuvo 4 días sin trazabilidad en el roadmap y hubo que reconstruir el contexto al reanudarlo el 16/10/2026.

### Mini-cierre: correcciones post-cierre, deudas diferidas y documentación pura

Cualquier corrección post-cierre, resolución de deuda técnica diferida o actualización documental pura (incluso si no hay cambios de código) DEBE ser tratada como un "mini-cierre" y DEBE generar su propia entrada en `docs/audit_log.md` con:

- fecha,
- artefactos tocados (por ruta exacta),
- hallazgos: qué se corrigió, por qué, y qué evidencia lo respalda,
- estado de la suite tras el bloque (`N/N PASSED`),
- referencias cruzadas a los documentos que se actualizan como parte del mismo bloque.

No basta con mencionar el cambio en la conversación, en el mensaje de commit o en otro documento. El `audit_log` es la bitácora cronológica del proyecto. Una sesión que modifica documentación estructural, resuelve una deuda diferida o corrige un cierre previo, y no genera entrada en el `audit_log`, deja un cabo suelto de trazabilidad.

**Anti-patrones observados (lecciones de sesiones recientes, codificadas para que no se repitan).**

1. **Saltarse la auditoría de diseño.** No se pide código fuente ni se redactan prompts de implementación antes de haber auditado el diseño documental y haber emitido veredicto explícito. Si un brief o un resumen parece suficiente, no lo es: el brief es un resumen, no la fuente de verdad. El orden es Diseñar → Auditar diseño → Implementar → Testear → Documentar.
2. **Asumir el estado de los documentos.** No se afirma que una sección existe, que una decisión está registrada o que un documento está desincronizado sin haberlo leído o verificado con `grep`. Los hallazgos de gobernanza se emiten solo con cita textual del documento; sin cita, no hay hallazgo. Si no se tiene el archivo, se pide antes de opinar.
3. **Proponer hallazgos sin revisar todos los documentos relevantes.** Un mismo hecho puede estar documentado en `estado_proyecto.md`, en `roadmap.md` o en `design_decisions.md` sin estarlo en la sección que el auditor esperaba. Antes de declarar un hueco, se busca en los cinco documentos canónicos (`roadmap`, `estado_proyecto`, `contexto_para_nueva_sesion`, `prompt_para_asistente`, `audit_log`) y en el documento específico de la fase.
4. **Verificación en una sola dirección.** La regla "verificación empírica sobre obediencia ciega" aplica en ambas direcciones: el humano verifica al agente con `pytest`, `git status` y `git diff`; el agente (y el asistente estratégico) verifica al humano contra el working tree, `git log` y los documentos. Ninguno de los dos lados del par humano-IA es infalible; el árbitro es el ground truth, no la autoridad de quien escribe.
5. **Correcciones post-cierre sin entrada.** El cierre de una sub-fase está cubierto por la regla "Phase closure documentation: never deferred". Las correcciones que ocurren FUERA de un cierre de sub-fase (post-cierre, resolución de deuda diferida, saneamiento documental) no estaban cubiertas hasta la fecha. Esta regla las cubre.

**Excepciones.** Solo dos, y ambas deben quedar registradas en la propia entrada (cuando se escriba):

1. Indisponibilidad del proveedor de IA (504/timeout/quota) que impida redactar la entrada en el mismo bloque. La entrada se redacta en cuanto el servicio vuelva, con nota explícita de la excepción.
2. Cambio trivial de una línea consolidado en una entrada de bloque mayor. La entrada consolidada debe nombrar el cambio trivial y su archivo.

**Motivo.** El cierre de la Fase 3.8 (19/10/2026) omitió la fila del README, el bloque narrativo en `estado_proyecto.md` y la entrada en `design_decisions.md`; el bloque de corrección del 20/10/2026 los corrigió, pero no generó entrada propia en `audit_log.md` hasta que se adoptó este protocolo. El resultado es que un auditor que lea solo el `audit_log` no puede reconstruir qué pasó entre el 19 y el 20/10/2026. La regla "Phase closure documentation: never deferred" cubre los cierres de sub-fase; esta regla cubre todo lo que ocurre fuera de un cierre de sub-fase.

**Referencias cruzadas.** `docs/roadmap.md` ("Recorded architectural decisions: Phase closure documentation: never deferred"), `docs/audit_log.md` entrada del 17/10/2026 (auditoría documental sin entrada en su momento), `docs/audit_log.md` entrada del 20/10/2026 (primer mini-cierre bajo este protocolo), `docs/prompt_para_asistente.md` Sección 11 (Protocolo de Redacción de Prompts).

**Manejo de Zonas Grises en Ráfaga.** Cuando el agente detecte una ambigüedad (zona gris) durante un bloque de prompts seguidos (ráfaga), NO debe detenerse a preguntar (rompe el flujo y la caché). Debe tomar la decisión más conservadora (preservando paridad K=2, sala limpia o inmutabilidad), documentarla con un comentario `# TODO(zona_gris): [descripción]` en el archivo correspondiente, y continuar con la tarea. El asistente estratégico resolverá el TODO en el siguiente turno.

**Protocolo PyPI (Actualizado 20/10/2026).** PyPI congela el README al subir. Para evitar inflación de versiones por cosmética:
- **Cambios materiales** (código, defaults, contratos, citas regulatorias): publicar nueva versión inmediatamente.
- **Cambios cosméticos** (fechas en diagramas, typos, tablas de estado, narrativa): NO publicar nueva versión. Esperar a la próxima release material y documentar la desincronización en `docs/roadmap.md` (sección Deferred).

**Regla de ráfaga (refinada el 10/10/2026).** Dentro de una sub-fase:
OpenCode abierto, los prompts de código, tests y documentación van
seguidos, sin cerrar el cliente. Al cerrar una sub-fase (commit
pusheado y suite verde): cerrar OpenCode. Al reabrir, el prefijo
vuelve a ser pequeño (entre cinco y quince mil tokens) y no arrastra
el contexto acumulado de sub-fases anteriores. El cierre documental
de una fase se trata como una unidad: los prompts de documentación
van seguidos sin cerrar entre ellos. Evitar salidas accidentales al
copiar un prompt. Prompts quirúrgicos: nombrar líneas exactas cuando
se edita código. Instrucciones de respuesta corta: el output del
modelo cuesta cinco veces más que el input nuevo. Presupuesto por
sub-fase de referencia: $2.29 (medido en la Fase 3.2). Si una
sub-fase futura excede $3, diagnosticar. Análisis completo en
`docs/audit_log.md`, entrada del 10/10/2026 (tarde).

**Flujo de Ráfaga Estricto (regla desde 25/10/2026).** Toda sub-fase se
ejecutará como UNA unidad atómica de trabajo: 1) todos los prompts de
código seguidos (diseño → implementación → tests, sin cerrar el
cliente), 2) un solo commit, 3) un solo prompt de documentación (el
cierre del checklist completo de 8 documentos en un bloque), y 4) un
solo push al final. Prohibido pedir commit/push entre micro-pasos de la
misma sub-fase: los conteos de suite intermedios viven solo en el
working tree y no generan commits ni entradas documentales separadas.
Refina la "Regla de ráfaga" anterior; motivo: los micro-commits
intermedios fragmentan la trazabilidad y multiplican el coste de
tokens. Formalizado como Skill 5 en `docs/playbook.md`.

El flujo de trabajo está estandarizado en `docs/playbook.md`. Es de lectura obligatoria antes de iniciar una fase o generar prompts de código.

## Verificación del wheel antes de release (regla desde 08/11/2026)

Antes de cada `twine upload`, verificar que el wheel contiene los tres
archivos raíz (`treegov.py`, `treegov_gui.py`, `treegov_mcp.py`) y que
`frontend_v3.resources/icons/` incluye los 47 SVG (`test_svg_icons_inventory_47`). Motivación: de
`1.0.0rc1` a `1.0.0rc5` el wheel no incluía esos tres archivos (faltaba
`py-modules` en `pyproject.toml`), y `pip install treegov` producía un
paquete donde el entry point `treegov-mcp` fallaba con
`ModuleNotFoundError`. El fallo se detectó antes de publicar `1.0.0rc6`
y se corrigió con `py-modules` + `tests/test_packaging.py` (4 tests de
regresión). Ver `docs/audit_log.md` entrada del 08/11/2026 y
`docs/design_decisions.md` §25.

Comando de verificación (PowerShell, con el wheel ya construido en `dist/`):

    python -c "import zipfile, glob; z = zipfile.ZipFile(glob.glob('dist/*.whl')[0]); names = z.namelist(); [print(('OK   ' if r in names else 'MISS ') + r) for r in ('treegov.py', 'treegov_gui.py', 'treegov_mcp.py')]"

Los tres deben imprimir `OK`. Cualquier `MISS` bloquea el upload.

## Entorno

- **Plataforma principal:** Windows nativo.
- **Development & test Python:** 3.11.9 (verified `07/12/2026` on `feat/phase9-1-ux-rules-validation`, `treegov 1.0.0rc9`, **Phase 9.1 Completed (`DEC-52..55`)**: **`731/731` tests PASSED** across `43` test files, **`32` MCP tools** synced `32 == 32`, **`44` live `frontend_v3/` modules**, **`47` exact SVGs**, **`EN=1034 == ES=1034`**, `workbench_shell.py = 550 L`, `treegov_gui.py` launching v2 GUI `WorkbenchShell` by default).
- **Compatibilidad declarada:** 3.11+ (ver `pyproject.toml`).
- **Entorno virtual limpio externo:** `$env:LOCALAPPDATA\venvs\treegov-311` (creado fuera del repo en Fase 1 Higiene). Activar con `& "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\Activate.ps1"` o invocar directamente `& "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\python.exe"`. **PROHIBIDO** recrear `.venv/` dentro del repo o usar `pip install` en el Python global del sistema.
- **Respaldo:** WSL2 (Ubuntu) con Python 3.14.4 fuera del árbol del repositorio. Se mantiene operativo por si Windows vuelve a bloquear librerías (política WDAC).

**Herramientas CLI: SIEMPRE vía pipx, nunca en el entorno `treegov-311` ni en un `.venv` del proyecto.** Las herramientas de desarrollo (Aider, build, twine, linters, formatters) NO se instalan con pip dentro del entorno del proyecto. Se instalan globalmente con pipx, que las aísla en su propio entorno. Motivo: instalar herramientas CLI dentro del `.venv` degradó versiones compartidas (`numpy`, `scipy`, `packaging`, `rich`) el 27/09/2026 y el 12/10/2026. Verificación obligatoria tras instalar cualquier herramienta CLI: ejecutar `pip show <tool>` y confirmar que `Location` apunta a `%LOCALAPPDATA%\pipx\pipx\venvs\...`, no al entorno de TreeGov.

**UTF-8 en PowerShell (lección 18/10/2026).** Al verificar archivos con caracteres no-ASCII (acentos, comillas tipográficas, `§`, `≥`, guiones largos), `git diff` en la consola de PowerShell puede mostrar mojibake aunque el archivo en disco esté correcto. Motivo: PowerShell decodifica stdout con un codepage no UTF-8 y la corrupción ocurre en la tubería, no en el archivo. `git diff | Out-File -Encoding utf8` NO arregla el problema, porque el daño ocurre antes del `Out-File`.

Verificación fiable (una de dos):

1. Script Python en memoria (`@' ... '@ | python -`) que lee los archivos con `io.open(encoding="utf-8")` y comprueba contenido y puntos de código.
2. `git --no-pager diff --output=diff_utf8.txt <archivos>`, que escribe bytes directamente a disco sin pasar por la tubería de strings de PowerShell. Abrir `diff_utf8.txt` en Notepad o VS Code para revisión visual.

## Herramienta activa: Antigravity + Antigravity IDE (desde 28/11/2026)

- **Active workflow:** **Orchestrator + clean per-session/wave chats** in **Antigravity + Antigravity IDE** on `feat/phase9-1-ux-rules-validation` (`treegov 1.0.0rc9` preserved, **Phase 9.1 Completed (`DEC-52..55`)**, **`731/731` tests**, **`32` MCP tools**, **`44` live `frontend_v3/` modules**, **`47` exact SVGs**, **`EN=1034 == ES=1034`**, `workbench_shell.py = 550 L`, `DEC-01..55`). Each session or sub-phase starts with a self-contained surgical prompt anchored to `docs/8.0_*` and `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` without carrying noise from prior sessions.
- **Sandbox y ejecución de pruebas:** las inspecciones `ast`, de codificación UTF-8 y de escáner Clean Room se ejecutan en memoria vía `@' ... '@ | python -` dentro del sandbox (sin crear archivos temporales); para `pytest` o `treegov_gui.py` se utiliza el entorno externo `$env:LOCALAPPDATA\venvs\treegov-311` fuera del sandbox con aprobación humana o directamente desde la terminal PowerShell del propietario.
- **Control humano de Git:** ningún agente ejecuta `git add`, `git commit` ni `git push` sin autorización explícita; cada commit es decisión humana.
- **Clean Room Documental (`DEC-29`):** toda documentación activa y la serie `docs/8.0*.md` deben ser 100% autónomas, portables (solo rutas relativas `docs/...`, `backend_v3/...`, `frontend_v3/...`, `mcp_v3/...`, `tests/...`) y libres de referencias a software propietario de terceros o rutas personales locales.

## Herramienta de desarrollo: OpenCode (Histórico — Fases 0–7 / 2A–2I, conservado por trazabilidad MRM)

- **Versión:** 2.2.5 (global vía `npm`).
- **Modelo principal:** `deepseek-v4-flash-free` (OpenCode Zen, gratuito; ventana 200K).
- **Modelo de rotación:** `qwen3.6-plus-free` / `nemotron-3-ultra-free`.
- **Comodín de pago:** `moonshotai/kimi-k3` vía Moonshot AI directo (~$7 reservados).
- **Autenticación:** `opencode auth login` con provider `Moonshot AI`
  (internacional, endpoint `https://api.moonshot.ai/v1`). La key es
  propia de Moonshot, NO se pasa por NVIDIA NIM.
- **Configuración del proyecto:** `opencode.json` en la raíz
  (versionado), con `model` y `small_model` =
  `opencode/deepseek-v4-flash-free`, `autoupdate: false` y
  `share: "disabled"`. Sin array `plugin`: el plugin de caché
  (`@jimmyyen/opencode-context-cache`) se retiró en la migración a
  OpenCode v2 porque la caché ya es nativa.
- **Sin variables de entorno:** OpenCode gestiona la key internamente
  en `~/.local/share/opencode/auth.json`.

**Arranque (Windows PowerShell — histórico, actualizado a `treegov-311`):**

    cd "<RUTA_LOCAL_DEL_REPO>"
    & "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\Activate.ps1"
    opencode

**Reglas para OpenCode en este proyecto:**

- Un prompt = un archivo (por claridad de diffs y auditoría).
- Prosa sin código literal (recomendado, no obligatorio).
- Hasta ~150 líneas de prosa por prompt.
- Cada commit es decisión humana (sin auto-commits).
- Verificación obligatoria tras cada tarea: `python -m pytest tests -q`,
  `git status` y `git diff` del archivo tocado.

**Nota histórica:** OpenCode se usó al inicio con NVIDIA NIM (key
gratuita) y dio problemas de tool calls. Aider lo sustituyó el
27/09/2026. El 03/10/2026 se migró a Moonshot directo con Aider. El
09/10/2026 se volvió a OpenCode, ahora con la versión 1.19.0 y key
propia de Moonshot; con esta combinación (OpenCode 1.19.0 + Moonshot
directo) los problemas anteriores no se reproducen y el consumo de
tokens es sustancialmente menor. Actualizado a 1.19.0 el 11/10/2026.

**Actualización Metodológica (01/11/2026): Migración a IA Gratuita.** 
Se ha migrado el flujo principal de Moonshot AI (Kimi K3 de pago) a **OpenCode Zen (Gratuito)** en su versión **v2.2.5**. 
*   **Modelo principal:** `deepseek-v4-flash-free` (ventana 200K, ideal para plomería y código acotado).
*   **Modelo de rotación:** `qwen3.6-plus-free` o `nemotron-3-ultra-free` (cuando DeepSeek agote su ventana o falle).
*   **Saldo de pago:** El remanente de Moonshot (~$7) se reserva exclusivamente como comodín para atascos críticos. La configuración antigua de Kimi K3 se conserva abajo como registro histórico.

**Actualización (01/11/2026): Política Multi-Proveedor.**
La herramienta activa es OpenCode con rotación de modelos:
1. **Principal (Código y Docs):** OpenCode Zen (GLM-5.3-Flash-Free / DeepSeek V4 Flash Free). Sin límites asfixiantes de RPM, ideal para agentes de código.
2. **Alternativa:** Google Gemini (vía API Key). Útil para consultas puntuales o ventanas de contexto gigantes, pero limitado a ~5 peticiones por minuto en el tier gratuito.
3. **Comodín de Pago:** Moonshot Kimi K3.1 Pro (saldo reservado, ~$7). Usado solo para bugs críticos cuando los gratuitos fallen.

### Herramienta de respaldo — Aider 0.86.2 (Histórico — Fases 0–7 / 2A–2I, conservado por trazabilidad MRM)

Se usa solo si OpenCode falla en algún caso concreto. No desinstalar.

- **Versión:** 0.86.2 (global vía `pipx`, Python 3.11.9).
- **Modelo:** `moonshot/kimi-k3` (endpoint `https://api.moonshot.ai/v1`).
- **Configuración local:** `.aider.conf.yml` (no versionado; ver `.gitignore`).
- **Plantilla versionada:** `.aider.conf.example.yml`.
- **Metadata de modelos (en el home del usuario):**
  - `~/.aider.model.metadata.json` — contexto (1M tokens) y costes reales
    ($3/M input, $15/M output).
  - `~/.aider.model.settings.yml` — comportamiento por modelo
    (`use_temperature: false` y `edit_format: whole` para Kimi K3).
- **Variable de entorno:** `$env:MOONSHOT_API_KEY`.

**Arranque del respaldo (Windows PowerShell — histórico, actualizado a `treegov-311`):**

    cd "<RUTA_LOCAL_DEL_REPO>"
    & "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\Activate.ps1"
    $key = Read-Host "Pega tu Moonshot API key" -AsSecureString
    $env:MOONSHOT_API_KEY = [System.Net.NetworkCredential]::new("", $key).Password
    Remove-Variable key
    aider <archivo1> <archivo2>

### Configuración correcta del modelo (Histórico - Kimi K3)

> **NOTA DE ACTUALIZACIÓN (01/11/2026):** Esta sección se conserva como registro del incidente del 05-06/10/2026. En la actualidad, el `opencode.json` usa `deepseek-v4-flash-free` (ver bloque de Migración a IA Gratuita arriba).

El archivo `opencode.json` del proyecto debe tener
`"model": "moonshotai/kimi-k3"` y `"small_model": "moonshotai/kimi-k3"`
(con "ai" al final). Un typo como `"moonshot"` hace que OpenCode caiga
silenciosamente a un modelo de fallback más caro. Este fue el origen
del gasto anómalo del 05-06/10/2026 ($5.14 y $13.75 en Model
Inference respectivamente). Verificado: los logs de OpenCode mostraban
"Model not found: moonshot/kimi-k3. Did you mean: moonshotai,
moonshotai-cn?".

### Plugin de caché (Histórico - Obsoleto en OpenCode v2)

> **NOTA DE ACTUALIZACIÓN (01/11/2026):** Este plugin fue eliminado en la migración a OpenCode v2.2.5 porque la nueva versión ya tiene una caché nativa. No intentar instalarlo.

El plugin `@jimmyyen/opencode-context-cache` debe estar en el array
`plugin` del `opencode.json`. Sin él, la caché de prompt de Moonshot
no se activa correctamente. Con él, el coste por tarea dentro de la
ventana de 5 minutos es prácticamente cero.

### Plugins fantasma eliminados

La carpeta `.opencode/` del proyecto fue eliminada el 10/10/2026.
Contenía un archivo `opencode.json` con dos plugins problemáticos:
`opencode-supermemory` (roto) y `opencode-auto-resume`. No recrear esa
carpeta sin justificación. Si algún día se necesita un plugin global,
usar la configuración global en `~/.config/opencode/`.

### Nivel de razonamiento del agente (política desde 11/10/2026)

OpenCode permite elegir el nivel de razonamiento del modelo con el comando `/variants`. La política del proyecto es:

- **`high`** (default): documentación pura, ediciones quirúrgicas simples (< 20 líneas), actualizaciones de comentarios y docstrings.
- **`max`** (obligatorio): cambios de firma de funciones públicas, sub-fases con múltiples archivos, refactors estructurales, depuración de bugs.
- **`low`**: NO es válido para trabajo técnico.

El criterio central: **si el cambio puede romper consumidores en cascada, `max`**.

Evidencia: durante la Fase 3.3.d, la configuración por defecto de OpenCode quedó en `low` tras la actualización a 1.19.0, y produjo 15 fallos evitables en la suite. Al subir a `max`, los errores se detectan antes de escribir el código. El coste por prompt sube de ~$0.15 a ~$0.37, pero el ahorro en correcciones lo compensa.

Verificación: la cabecera del chat de OpenCode muestra el nivel activo (p. ej. `Build · DeepSeek V4.1 Flash Free · max` en la versión actual).

## Gobernanza

Ver .treegovrules para principios completos. SplitConfig frozen, params_fingerprint único.

**Desarrollo Clean Room (regla desde 25/10/2026; reforzada por `DEC-29` el 28/11/2026).** El código y la documentación activa (`docs/8.0*.md`) se derivan exclusivamente de papers académicos y estándares públicos documentados, con rutas relativas portables y cero referencias a software propietario de terceros ni insumos externos. Queda prohibida la inclusión de código de terceros o lógica que no pueda ser trazada a una fórmula matemática explícita y auditable. Ver `docs/design_decisions.md` §0.5 y `docs/8.0_gui_design_system_v2.md` §1.1.

**GUI Design System & Phase 9.0 Contracts (updated 07/12/2026 — Phase 9.1 Completed):**
- **`docs/8.0_gui_design_system_v2.md`** (and its flat modules `docs/8.0.a`–`8.0.f` + `docs/8.0_design_session_ledger.md`) is the active **`AS-BUILT VIGENTE — PHASE 8.0 COMPLETED (WAVES 1–4)`** normative v2 GUI contract (`DEC-01..51`, `WorkbenchShell` launched by default from `treegov_gui.py`).
- **`docs/9.0_design_phase9_mrm_and_interactive_workbench.md`** is the active **`AS-BUILT — PHASE 9.1 COMPLETED (DEC-52..55) · PHASES 9.2–9.4 PLANNED`** contract (`731/731` passing tests across `43` test files, `32` MCP tools, `44` live `frontend_v3/` modules, `workbench_shell.py = 550 L`, `47` exact duotone SVGs, `EN=1034 == ES=1034`, `DEC-01..55`, version `1.0.0rc9` preserved; next stage: Phase 9.2).
- **`archive/legacy_docs/3.11_gui_design_system.md`** preserves the retired legacy v1 GUI contract as a historical audit record with an explicit archival banner.
