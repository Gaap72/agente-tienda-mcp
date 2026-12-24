# agente-tienda-mcp

[![CI](https://github.com/Gaap72/agente-tienda-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/Gaap72/agente-tienda-mcp/actions/workflows/ci.yml)
[![Licencia: MIT](https://img.shields.io/badge/Licencia-MIT-8b451c.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab.svg)](pyproject.toml)

Agente de atención al cliente y operación para **Café Bruma** (una tienda ficticia de café de especialidad y accesorios), construido con la **API de Mensajes de Claude**, expuesto también como **servidor MCP (Model Context Protocol)** sobre la misma capa de herramientas y validado mediante **evaluaciones automáticas deterministas**.

- **Demo en GitHub Pages:** [https://gaap72.github.io/agente-tienda-mcp/](https://gaap72.github.io/agente-tienda-mcp/)
- **English version:** [Read in English](#english)

![Demo de agente-tienda-mcp: arquitectura del agente, el servidor MCP y las evaluaciones](docs/captura.png)

## Por qué importa este proyecto

Construir un agente útil en producción no consiste en conectar un prompt a una base de datos y esperar lo mejor. Requiere:

1. **Reglas de negocio en el dominio, no solo en el prompt:** stock, límite por producto, vigencia de descuentos y cancelaciones se aplican en transacciones SQLite (`BEGIN IMMEDIATE`) con errores explícitos.
2. **Una única fuente de verdad para las herramientas:** las mismas 7 funciones Python que ejecuta el agente de Claude se exponen por `stdio` mediante el SDK oficial `mcp` 2.x.
3. **Observabilidad y control del bucle:** bucle manual de `tool_use` con registro por herramienta (nombre, entrada, resultado o error, duración), uso de tokens por vuelta, cálculo de coste estimado y tope de vueltas (`max_vueltas`).
4. **Evaluación determinista:** cada caso corre con una base de datos fresca y verifica tanto el estado final en SQLite como la traza de herramientas y la respuesta.

## Arquitectura

```mermaid
flowchart LR
    U["Usuario (CLI chat)"] --> A["AgenteTienda\n(bucle manual tool_use)"]
    E["Evaluador\n(14 casos · BD fresca)"] --> A
    A <--> C["API de Mensajes de Claude\n(o ClienteAnthropicSimulado)"]
    M["Cliente MCP\n(Claude Desktop / Claude Code)"] <--> S["MCPServer (stdio)\nmcp_server.py"]
    A --> H["HerramientasTienda\n(7 funciones JSON)"]
    S --> H
    H --> T["Tienda (SQLite)\nTransacciones y reglas de negocio"]
    E --> R["Informes JSON + HTML\n(costes por MTok)"]
```

## Dominio, herramientas y reglas de negocio

La base de datos SQLite se inicializa con datos ficticios y neutros:

- **15 productos** de café, métodos, molinos y accesorios con precio en MXN y existencias (incluidos 2 productos agotados: `CAF-005` y `MET-004`).
- **5 clientes ficticios** con correos en dominio reservado `.test`.
- **5 pedidos iniciales** cubriendo todos los estados: `pendiente`, `pagado`, `enviado`, `entregado` y `cancelado`.
- **2 códigos de descuento:** `BRUMA10` (10%, vigente hasta `2099-12-31`) y `VERANO20` (20%, caducado el `2025-08-31`).

### Herramientas compartidas (Agente y MCP)

Todas devuelven JSON serializado (`json.dumps`) y lanzan excepciones con mensajes claros ante datos inválidos (`ToolError` en el servidor MCP y `tool_result` con `is_error: true` en el agente):

| Herramienta | Parámetros | Descripción |
| --- | --- | --- |
| `buscar_productos` | `texto`, `solo_disponibles` | Búsqueda tolerante a acentos por nombre, categoría, descripción o ID. |
| `ver_producto` | `id` | Consulta precio en MXN, stock y detalle de un producto. |
| `ver_cliente` | `email` | Consulta datos y conteo de pedidos de un cliente registrado. |
| `crear_pedido` | `email`, `lineas`, `codigo_descuento` | Crea un pedido, valida reglas y descuenta stock en una transacción. |
| `ver_pedido` | `id` | Devuelve estado, líneas, descuento y total en MXN de un pedido. |
| `cancelar_pedido` | `id`, `motivo` | Cancela pedidos `pendiente` o `pagado` y devuelve el stock. |
| `listar_pedidos_cliente` | `email` | Lista el historial completo de pedidos de un cliente. |

### Reglas de negocio (`agente_tienda/tienda.py`)

- No se puede vender más cantidad que el stock disponible; si falla cualquier línea, toda la transacción se revierte.
- Cantidad máxima por producto en un pedido: **10 unidades** (incluso si se repite el producto en varias líneas).
- Los códigos de descuento inexistentes, inactivos o caducados se rechazan sin crear pedido.
- Solo se pueden cancelar pedidos en estado `pendiente` o `pagado`; `enviado`, `entregado` y `cancelado` se rechazan.
- Toda cancelación exige motivo y devuelve atómicamente las unidades al inventario.

## Instalación y uso

Requiere **Python 3.11 o superior**.

```bash
python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows (PowerShell):
.venv\Scripts\Activate.ps1

pip install -e ".[dev]"
```

### 1. Chat interactivo en la terminal

Configura `ANTHROPIC_API_KEY` creando un archivo `.env` a partir de [`.env.example`](.env.example) (la CLI lo carga automáticamente sin sobrescribir variables ya definidas) o exportando la variable en tu terminal:

```bash
# Linux / macOS:
export ANTHROPIC_API_KEY="sk-ant-..."
# Windows (PowerShell):
$env:ANTHROPIC_API_KEY = "sk-ant-..."

agente-tienda chat --modelo claude-sonnet-5-6 --ver-traza
```

Modelos soportados por configuración: `claude-sonnet-5-6` (por defecto), `claude-opus-5-6` y `claude-haiku-5-5`. La ruta de SQLite se puede elegir con `--bd`, con la variable `AGENTE_TIENDA_BD` o dejarse por defecto en `datos/tienda.db`.


### 2. Servidor MCP (stdio)

Para arrancarlo directamente:

```bash
agente-tienda mcp
```

Ejemplo de configuración para **Claude Desktop** o **Claude Code** (también disponible en [`ejemplos/mcp_config.json`](ejemplos/mcp_config.json); puedes usar `AGENTE_TIENDA_BD` en `env` o pasar `--bd` en `args`):

```json
{
  "mcpServers": {
    "agente-tienda-mcp": {
      "command": "agente-tienda",
      "args": ["mcp"],
      "env": {
        "AGENTE_TIENDA_BD": "/ruta/a/mi-proyecto/datos/tienda.db"
      }
    }
  }
}
```

### 3. Reiniciar datos semilla

```bash
agente-tienda reiniciar-datos
```

## Evaluaciones automáticas

La batería empaquetada [`agente_tienda/evals/casos.json`](agente_tienda/evals/casos.json) contiene **14 casos** con base de datos fresca en cada ejecución: pedido válido, producto agotado, stock insuficiente con reversión transaccional, descuento válido (`BRUMA10`), descuento caducado (`VERANO20`), descuento inexistente, cancelación de pedido pendiente y pagado, negativa a cancelar uno enviado, no inventar productos inexistentes, pedir el correo si falta, consulta de estado, límite máximo de 10 unidades e historial de cliente.

Cada ejecución guarda un informe JSON y un HTML legible en `informes/<fecha>-<modelo>.json` (y `.html`) con resultados por caso, herramientas usadas, vueltas, tokens, tiempo y coste estimado según estas tarifas por millón de tokens (MTok):

| Modelo | Entrada (USD / MTok) | Salida (USD / MTok) | Nota |
| --- | ---: | ---: | --- |
| `claude-opus-5-6` | $4.00 | $20.00 | — |
| `claude-sonnet-5-6` | $2.00 | $10.00 | Modelo por defecto |
| `claude-haiku-5-5` | $0.10 | $0.50 | Hasta 100k tokens de prompt |

Ejecución en modo simulado (sin red ni clave de API):

```bash
python -m agente_tienda evaluar --simulado
```

Ejecución contra la API real (requiere `ANTHROPIC_API_KEY`):

```bash
python -m agente_tienda evaluar --modelo claude-sonnet-5-6
```

> **Nota de transparencia:** el informe publicado actualmente en [`docs/informe-simulado.html`](docs/informe-simulado.html) y en la demo de GitHub Pages se generó con `--simulado` usando respuestas guionizadas para comprobar el evaluador y mostrar el formato del reporte. **No es una medición real del rendimiento de ningún modelo de Claude.** Cuando se ejecute contra la API con clave real se podrá publicar un informe real junto a él.

## Pruebas y verificación local

```bash
python -B -m pytest -q -p no:cacheprovider
python -m ruff check .
python -m agente_tienda evaluar --simulado
```

La suite cubre sin red: reglas de negocio y transacciones SQLite, las 7 herramientas (casos válidos e inválidos), el servidor MCP en proceso (`list_tools` y `call_tool`), el bucle del agente con cliente simulado (múltiples herramientas por vuelta, `is_error`, máximo de vueltas y verificación de parámetros), el cálculo de costes, la CLI (`.env`, `AGENTE_TIENDA_BD`, manejo de `APIError`) y el evaluador simulado.

## Decisiones de diseño

- **Bucle manual de herramientas (`agente.py`):** en lugar de delegar a una abstracción opaca, se implementa el bucle oficial de Anthropic sobre `stop_reason == "tool_use"` para registrar latencia, argumentos, errores y uso de tokens por vuelta, y frenar bucles infinitos con `max_vueltas`.
- **Compatibilidad explícita con Anthropic SDK 2.x y API `2026-10-21`:** los mensajes se construyen como diccionarios planos (evitando `MessageParam(...)`) y no se envían `temperature`, `top_p` ni `top_k`.
- **Cliente inyectable:** `AgenteTienda(..., cliente=...)` permite sustituir `anthropic.Anthropic()` por `ClienteAnthropicSimulado` en pruebas unitarias y evaluaciones offline sin parchear globales.
- **Herramientas compartidas con MCP:** `mcp_server.py` envuelve directamente `HerramientasTienda` y traduce `ErrorTienda` a `ToolError`, garantizando comportamiento idéntico entre el agente CLI y cualquier cliente MCP externo.

## Limitaciones honestas

- **Sin medición real publicada todavía:** aún no se ha ejecutado contra la API real de Anthropic ni se ha probado en vivo la conexión con Claude Desktop o Claude Code; el informe incluido corresponde al modo `--simulado`.
- **Tienda ficticia local:** no incluye pagos reales, autenticación de usuarios, envío de correos ni concurrencia multi-nodo (usa SQLite en archivo local).
- **Evaluación de texto por reglas deterministas:** las comprobaciones sobre la respuesta verifican datos clave y frases esperadas, no calidad estilística con jueces LLM.

## Licencia

Distribuido bajo licencia [MIT](LICENSE) © 2026 Genaro Aurelio Antonio Pacheco.

## Uso y atribución

Puedes usar este código bajo la licencia MIT, también en proyectos comerciales. La condición es conservar el aviso de copyright y el texto de la licencia. Si te sirve, se agradece una mención con enlace a [este repositorio](https://github.com/Gaap72/agente-tienda-mcp).

Los archivos llevan un encabezado de autoría y un identificador de origen (`gaap72-fp-8527cf8b98`) que solo sirve para reconocer copias: es texto fijo y no recopila ni envía datos. Más en [NOTICE](NOTICE) y [CITATION.cff](CITATION.cff).

---

## English

**agente-tienda-mcp** is a customer service and operations agent for **Café Bruma** (a fictional specialty coffee and accessories store), built with the **Claude Messages API**, exposed over **MCP (Model Context Protocol)** using the exact same tool layer, and verified with **deterministic automated evaluations**.

- **Live GitHub Pages demo:** [https://gaap72.github.io/agente-tienda-mcp/](https://gaap72.github.io/agente-tienda-mcp/)

### Why this project matters

Production-ready tool-using agents rely on more than a system prompt:

1. **Business rules enforced in the domain layer:** inventory checks, per-product quantity cap (max 10 units), promo code expiration, and cancellation policies are enforced inside atomic SQLite transactions (`BEGIN IMMEDIATE`).
2. **Single source of truth for tools:** the same 7 Python functions used by the Claude agent are exposed over `stdio` via the official `mcp` 2.x SDK.
3. **Manual tool-use loop with full telemetry:** implements Anthropic's manual `stop_reason == "tool_use"` loop to log every tool invocation (name, arguments, output/error, latency), per-turn token usage, estimated USD cost, and a configurable turn cap (`max_vueltas`).
4. **Deterministic evaluations:** each of the 14 cases runs against a freshly seeded SQLite database and asserts the final database state, tool trace, and response content.

### Architecture

```mermaid
flowchart LR
    U["User (CLI chat)"] --> A["AgenteTienda\n(manual tool_use loop)"]
    E["Evaluator\n(14 cases · fresh DB)"] --> A
    A <--> C["Claude Messages API\n(or ClienteAnthropicSimulado)"]
    M["MCP Client\n(Claude Desktop / Claude Code)"] <--> S["MCPServer (stdio)\nmcp_server.py"]
    A --> H["HerramientasTienda\n(7 JSON functions)"]
    S --> H
    H --> T["Tienda (SQLite)\nTransactions & business rules"]
    E --> R["JSON + HTML reports\n(MTok cost estimates)"]
```

### Domain, shared tools & business rules

The SQLite database seeds 15 coffee and gear products (in MXN, including 2 out-of-stock items: `CAF-005` and `MET-004`), 5 fictional customers (`.test` emails), 5 orders covering all states (`pendiente`, `pagado`, `enviado`, `entregado`, `cancelado`), and 2 discount codes (`BRUMA10` 10% valid through `2099-12-31`, `VERANO20` 20% expired on `2025-08-31`).

#### Shared tools (Agent & MCP)

All tools return serialized JSON and raise clear domain errors on invalid inputs (`ToolError` in the MCP server and `tool_result` with `is_error: true` in the agent):

| Tool | Parameters | Description |
| --- | --- | --- |
| `buscar_productos` | `texto`, `solo_disponibles` | Accent-insensitive search by name, category, description, or ID. |
| `ver_producto` | `id` | Returns MXN price, stock, and full product details. |
| `ver_cliente` | `email` | Looks up customer profile and order count. |
| `crear_pedido` | `email`, `lineas`, `codigo_descuento` | Creates an order, validates business rules, and deducts stock atomically. |
| `ver_pedido` | `id` | Returns status, line items, discount, and MXN total for an order. |
| `cancelar_pedido` | `id`, `motivo` | Cancels `pendiente` or `pagado` orders and restores stock. |
| `listar_pedidos_cliente` | `email` | Lists the full order history of a registered customer. |

#### Business rules (`agente_tienda/tienda.py`)

- Orders cannot exceed available stock; if any line fails, the entire SQLite transaction rolls back.
- Maximum quantity per product in a single order: **10 units** (even if split across multiple lines).
- Unknown, inactive, or expired discount codes are rejected without creating an order.
- Only `pendiente` and `pagado` orders can be cancelled; `enviado`, `entregado`, and `cancelado` orders are rejected.
- Every cancellation requires a reason and atomically returns stock to inventory.

### Quick start

Requires **Python 3.11+**:

```bash
pip install -e ".[dev]"

# Configure ANTHROPIC_API_KEY in .env (loaded automatically by the CLI) or export it:
export ANTHROPIC_API_KEY="sk-ant-..."

# Interactive CLI chat
agente-tienda chat --modelo claude-sonnet-5-6 --ver-traza

# Run the MCP server over stdio (uses --bd, AGENTE_TIENDA_BD, or datos/tienda.db)
agente-tienda mcp

# Reset SQLite database to seed state
agente-tienda reiniciar-datos

# Run automated evaluations in offline simulated mode (no API key needed)
python -m agente_tienda evaluar --simulado

# Run tests and linter
python -B -m pytest -q -p no:cacheprovider
python -m ruff check .
```

An example MCP client configuration for Claude Desktop or Claude Code is provided in [`ejemplos/mcp_config.json`](ejemplos/mcp_config.json).

### Evaluations & transparency

The packaged [`agente_tienda/evals/casos.json`](agente_tienda/evals/casos.json) suite contains 14 cases. Running `evaluar` writes a JSON report and a standalone HTML report under `informes/` with per-case pass/fail reasons, tools called, turn count, token usage, latency, and estimated cost using the reference MTok pricing:

| Model | Input (USD / MTok) | Output (USD / MTok) | Note |
| --- | ---: | ---: | --- |
| `claude-opus-5-6` | $4.00 | $20.00 | — |
| `claude-sonnet-5-6` | $2.00 | $10.00 | Default model |
| `claude-haiku-5-5` | $0.10 | $0.50 | Up to 100k prompt tokens |

The report currently published in [`docs/informe-simulado.html`](docs/informe-simulado.html) and shown on GitHub Pages was generated with `--simulado` using scripted responses to verify the evaluation harness and demonstrate the report format. It is explicitly labeled as a **SIMULATION** and is **not** a real model benchmark.

### Key design choices & honest limitations

- **Manual tool loop** for structured logging, explicit `is_error: true` feedback, and loop termination (`max_vueltas`).
- **SDK 2.x & API `2026-10-21` compatibility:** plain dict messages (no `MessageParam(...)`) and no `temperature`, `top_p`, or `top_k` parameters.
- **Dependency-injected Anthropic client** so unit tests and simulated evals run completely offline.
- **Limitations:** local SQLite store with no authentication or real payment processing; live calls against the Anthropic API and live connections from Claude Desktop or Claude Code have not been run yet.

### License

[MIT License](LICENSE) © 2026 Genaro Aurelio Antonio Pacheco.

### Use and attribution

You may use this code under the MIT License, including in commercial projects, as long as you keep the copyright notice and the license text. If you find it useful, a mention linking to [this repository](https://github.com/Gaap72/agente-tienda-mcp) is appreciated.

Files carry an authorship header and an origin identifier (`gaap72-fp-8527cf8b98`) whose only purpose is to recognize copies: it is fixed text and neither collects nor sends data. See [NOTICE](NOTICE) and [CITATION.cff](CITATION.cff).
