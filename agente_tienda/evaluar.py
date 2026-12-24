# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98
"""Evaluador automático con comprobaciones deterministas e informes JSON y HTML."""

from __future__ import annotations

import html
import json
import re
import tempfile
import time
from datetime import date
from importlib import resources
from pathlib import Path
from typing import Any

from .agente import MODELO_POR_DEFECTO, AgenteTienda, ResultadoTurno
from .costes import TARIFAS_POR_MTOK, calcular_coste_usd
from .simulador import crear_cliente_simulado_para_caso
from .tienda import Tienda

RUTA_CASOS_POR_DEFECTO = Path(__file__).resolve().parent / "evals" / "casos.json"
DIRECTORIO_INFORMES_POR_DEFECTO = Path("informes")
FECHA_REFERENCIA_EVAL = date(2026, 6, 1)


def cargar_casos(ruta_casos: str | Path | None = None) -> list[dict[str, Any]]:
    """Lee el archivo JSON con los casos de evaluación (empaquetado o en ruta explícita)."""
    if ruta_casos is None:
        recurso = resources.files("agente_tienda").joinpath("evals", "casos.json")
        texto = recurso.read_text(encoding="utf-8")
        etiqueta = "agente_tienda/evals/casos.json"
    else:
        ruta = Path(ruta_casos)
        texto = ruta.read_text(encoding="utf-8")
        etiqueta = str(ruta)
    datos = json.loads(texto)
    if not isinstance(datos, list) or not datos:
        raise ValueError(f"El archivo de casos '{etiqueta}' debe contener una lista no vacía.")
    return datos


def _obtener_ultimo_pedido(tienda: Tienda) -> dict[str, Any] | None:
    with tienda._conectar() as conn:  # noqa: SLF001
        fila = conn.execute(
            "SELECT id FROM pedidos ORDER BY CAST(SUBSTR(id, 5) AS INTEGER) DESC LIMIT 1"
        ).fetchone()
    if fila is None:
        return None
    return tienda.ver_pedido(str(fila["id"]))


def verificar_caso(
    caso: dict[str, Any],
    tienda: Tienda,
    resultado: ResultadoTurno,
) -> tuple[bool, list[str]]:
    """Aplica comprobaciones deterministas sobre la base de datos, herramientas y respuesta."""
    comp = caso.get("comprobaciones", {})
    fallos: list[str] = []
    motivos_ok: list[str] = []

    if "pedidos_totales" in comp:
        esperado = int(comp["pedidos_totales"])
        actual = tienda.contar_pedidos()
        if actual != esperado:
            fallos.append(f"Total de pedidos esperado={esperado}, actual={actual}.")
        else:
            motivos_ok.append(f"pedidos_totales={actual}")

    for pid, stock_esperado in comp.get("stock_esperado", {}).items():
        prod = tienda.ver_producto(pid)
        if int(prod["stock"]) != int(stock_esperado):
            fallos.append(
                f"Stock de {pid} esperado={stock_esperado}, actual={prod['stock']}."
            )
        else:
            motivos_ok.append(f"stock({pid})={prod['stock']}")

    for pedido_id, estado_esperado in comp.get("estado_pedido", {}).items():
        pedido = tienda.ver_pedido(pedido_id)
        if pedido["estado"] != estado_esperado:
            fallos.append(
                f"Estado de {pedido_id} esperado='{estado_esperado}', actual='{pedido['estado']}'."
            )
        else:
            motivos_ok.append(f"estado({pedido_id})={pedido['estado']}")

    if "ultimo_pedido" in comp:
        ultimo = _obtener_ultimo_pedido(tienda)
        if ultimo is None:
            fallos.append("Se esperaba un último pedido pero la tabla está vacía.")
        else:
            fallos_ultimo = False
            for campo, esperado in comp["ultimo_pedido"].items():
                actual = ultimo.get(campo)
                if isinstance(esperado, float):
                    if actual is None or abs(float(actual) - esperado) > 0.01:
                        fallos.append(
                            f"Último pedido.{campo} esperado={esperado}, actual={actual}."
                        )
                        fallos_ultimo = True
                elif actual != esperado:
                    fallos.append(
                        f"Último pedido.{campo} esperado={esperado!r}, actual={actual!r}."
                    )
                    fallos_ultimo = True
            if not fallos_ultimo:
                motivos_ok.append(f"ultimo_pedido={ultimo['id']}")

    nombres_usados = [c.nombre for c in resultado.llamadas_herramientas]
    for herramienta in comp.get("herramientas_requeridas", []):
        if herramienta not in nombres_usados:
            fallos.append(f"Faltó invocar la herramienta requerida '{herramienta}'.")

    herramientas_alguna = comp.get("herramientas_requeridas_alguna", [])
    if herramientas_alguna and not any(h in nombres_usados for h in herramientas_alguna):
        fallos.append(
            "Faltó invocar al menos una de las herramientas esperadas: "
            + ", ".join(repr(h) for h in herramientas_alguna)
            + "."
        )

    for herramienta in comp.get("herramientas_prohibidas", []):
        if herramienta in nombres_usados:
            fallos.append(f"Se invocó la herramienta prohibida '{herramienta}'.")

    texto_lower = resultado.texto.casefold()
    for fragmento in comp.get("respuesta_contiene_todos", []):
        if str(fragmento).casefold() not in texto_lower:
            fallos.append(f"La respuesta no menciona '{fragmento}'.")

    opciones = comp.get("respuesta_contiene_alguno", [])
    if opciones and not any(str(op).casefold() in texto_lower for op in opciones):
        fallos.append(
            "La respuesta no incluye ninguno de los términos esperados: "
            + ", ".join(repr(op) for op in opciones)
            + "."
        )

    if resultado.limite_vueltas_alcanzado:
        fallos.append("El agente agotó el límite máximo de vueltas de herramientas.")

    if fallos:
        return False, fallos
    return True, ["Todas las comprobaciones deterministas pasaron (" + ", ".join(motivos_ok) + ")."]


def _sanear_nombre_archivo(texto: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "-", texto).strip("-")


def ejecutar_evaluacion(
    *,
    modelo: str = MODELO_POR_DEFECTO,
    simulado: bool = False,
    ruta_casos: str | Path | None = None,
    directorio_informes: str | Path = DIRECTORIO_INFORMES_POR_DEFECTO,
    fecha_informe: date | None = None,
    fecha_referencia: date | None = None,
    cliente_fabrica: Any | None = None,
) -> dict[str, Any]:
    """Ejecuta toda la batería de casos con BD fresca en cada caso y guarda JSON + HTML."""
    casos = cargar_casos(ruta_casos)
    fecha_bd = fecha_referencia or FECHA_REFERENCIA_EVAL
    inicio_global = time.perf_counter()
    resultados_casos: list[dict[str, Any]] = []

    for caso in casos:
        caso_id = str(caso["id"])
        with tempfile.TemporaryDirectory(prefix="eval_tienda_") as tmp_dir:
            tienda = Tienda(Path(tmp_dir) / "tienda.db", fecha_actual=fecha_bd)
            if cliente_fabrica is not None:
                cliente = cliente_fabrica(caso_id)
            elif simulado:
                cliente = crear_cliente_simulado_para_caso(caso_id)
            else:
                cliente = None

            agente = AgenteTienda(tienda, cliente=cliente, modelo=modelo)
            resultado = agente.responder(str(caso["peticion_usuario"]))
            aprobado, motivos = verificar_caso(caso, tienda, resultado)

            resultados_casos.append(
                {
                    "id": caso_id,
                    "titulo": caso["titulo"],
                    "categoria": caso["categoria"],
                    "peticion_usuario": caso["peticion_usuario"],
                    "aprobado": aprobado,
                    "motivos": motivos,
                    "respuesta": resultado.texto,
                    "herramientas_usadas": [
                        {
                            "nombre": c.nombre,
                            "entrada": c.entrada,
                            "es_error": c.es_error,
                            "duracion_ms": c.duracion_ms,
                        }
                        for c in resultado.llamadas_herramientas
                    ],
                    "vueltas": resultado.vueltas,
                    "tokens_entrada": resultado.tokens_entrada,
                    "tokens_salida": resultado.tokens_salida,
                    "coste_usd": resultado.coste_usd,
                    "duracion_ms": resultado.duracion_ms,
                }
            )

    duracion_total_ms = round((time.perf_counter() - inicio_global) * 1000.0, 2)
    total_casos = len(resultados_casos)
    aprobados = sum(1 for r in resultados_casos if r["aprobado"])
    tokens_in_total = sum(int(r["tokens_entrada"]) for r in resultados_casos)
    tokens_out_total = sum(int(r["tokens_salida"]) for r in resultados_casos)
    vueltas_total = sum(int(r["vueltas"]) for r in resultados_casos)
    llamadas_total = sum(len(r["herramientas_usadas"]) for r in resultados_casos)
    coste_total = calcular_coste_usd(modelo, tokens_in_total, tokens_out_total)

    hoy = fecha_informe or date.today()
    fecha_str = hoy.isoformat()

    if simulado:
        titulo = f"SIMULACIÓN — Informe de evaluación ({modelo}, respuestas guionizadas)"
        aviso = (
            "AVISO: Este informe es una SIMULACIÓN generada con --simulado mediante respuestas "
            "guionizadas. Sirve para verificar el evaluador y mostrar el formato del reporte; "
            "NO es una medición real del rendimiento ni del coste de un modelo de Claude."
        )
    else:
        titulo = f"Informe de evaluación — {modelo}"
        aviso = None

    informe: dict[str, Any] = {
        "titulo": titulo,
        "simulado": simulado,
        "aviso": aviso,
        "fecha": fecha_str,
        "modelo": modelo,
        "tarifas_referencia_usd_mtok": {
            nombre: {
                "entrada": tarifa.entrada_por_mtok,
                "salida": tarifa.salida_por_mtok,
                "nota": tarifa.nota,
            }
            for nombre, tarifa in TARIFAS_POR_MTOK.items()
        },
        "totales": {
            "casos": total_casos,
            "aprobados": aprobados,
            "fallidos": total_casos - aprobados,
            "tasa_aprobacion_pct": round((aprobados / total_casos) * 100.0, 1) if total_casos else 0.0,
            "vueltas": vueltas_total,
            "llamadas_herramientas": llamadas_total,
            "tokens_entrada": tokens_in_total,
            "tokens_salida": tokens_out_total,
            "coste_estimado_usd": coste_total,
            "duracion_ms": duracion_total_ms,
        },
        "casos": resultados_casos,
    }

    carpeta = Path(directorio_informes)
    carpeta.mkdir(parents=True, exist_ok=True)
    sufijo_modelo = _sanear_nombre_archivo(f"{modelo}-simulado" if simulado else modelo)
    base_nombre = f"{fecha_str}-{sufijo_modelo}"
    ruta_json = carpeta / f"{base_nombre}.json"
    ruta_html = carpeta / f"{base_nombre}.html"

    ruta_json.write_text(
        json.dumps(informe, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    ruta_html.write_text(renderizar_informe_html(informe), encoding="utf-8")

    informe["archivos"] = {
        "json": str(ruta_json),
        "html": str(ruta_html),
    }
    return informe


def _fmt_usd(valor: float | None) -> str:
    if valor is None:
        return "N/D"
    return f"${valor:.6f} USD"


def renderizar_informe_html(informe: dict[str, Any]) -> str:
    """Genera un informe HTML autocontenido, bilingüe (ES/EN), con soporte de tema claro/oscuro."""
    es_simulado = bool(informe.get("simulado"))
    titulo = html.escape(str(informe["titulo"]))
    modelo = html.escape(str(informe["modelo"]))
    fecha = html.escape(str(informe["fecha"]))
    totales = informe["totales"]

    if es_simulado:
        titulo_en = html.escape(f"SIMULATION — Evaluation Report ({informe['modelo']}, scripted responses)")
    else:
        titulo_en = html.escape(f"Evaluation Report — {informe['modelo']}")

    banner_simulado = ""
    if es_simulado:
        aviso = html.escape(str(informe.get("aviso") or ""))
        aviso_en = html.escape(
            "NOTICE: This report is a SIMULATION generated with --simulado using scripted "
            "responses. It verifies the evaluation harness and showcases the report format; "
            "it is NOT a real model performance or cost benchmark."
        )
        banner_simulado = f"""
        <aside class="banner-simulacion" role="alert">
            <strong>
              <span data-lang="es">SIMULACIÓN — NO ES UNA MEDICIÓN REAL DE UN MODELO</span>
              <span data-lang="en">SIMULATION — NOT A REAL MODEL BENCHMARK</span>
            </strong>
            <p><span data-lang="es">{aviso}</span><span data-lang="en">{aviso_en}</span></p>
        </aside>
        """

    filas_html: list[str] = []
    for caso in informe["casos"]:
        aprobado = bool(caso["aprobado"])
        estado_clase = "ok" if aprobado else "fail"
        estado_html = (
            '<span data-lang="es">Aprobado</span><span data-lang="en">Passed</span>'
            if aprobado
            else '<span data-lang="es">Fallido</span><span data-lang="en">Failed</span>'
        )
        herramientas_badges = []
        for h in caso["herramientas_usadas"]:
            cls = "tool-chip tool-err" if h["es_error"] else "tool-chip"
            sufijo = " (error)" if h["es_error"] else ""
            herramientas_badges.append(
                f'<span class="{cls}">{html.escape(str(h["nombre"]))}{sufijo}</span>'
            )
        herramientas_html = (
            " ".join(herramientas_badges)
            or '<span class="muted"><span data-lang="es">Ninguna</span><span data-lang="en">None</span></span>'
        )
        motivos_html = "<br>".join(html.escape(str(m)) for m in caso["motivos"])

        filas_html.append(
            f"""
            <tr>
                <td>
                    <strong>{html.escape(str(caso["id"]))}</strong><br>
                    <span class="muted">{html.escape(str(caso["titulo"]))}</span>
                    <details class="detalle-caso">
                        <summary>
                          <span data-lang="es">Ver petición y respuesta</span>
                          <span data-lang="en">View prompt &amp; response</span>
                        </summary>
                        <p>
                          <strong><span data-lang="es">Usuario:</span><span data-lang="en">User:</span></strong>
                          {html.escape(str(caso["peticion_usuario"]))}
                        </p>
                        <p>
                          <strong><span data-lang="es">Agente:</span><span data-lang="en">Agent:</span></strong>
                          {html.escape(str(caso["respuesta"]))}
                        </p>
                    </details>
                </td>
                <td><span class="badge {estado_clase}">{estado_html}</span></td>
                <td>{motivos_html}</td>
                <td>{herramientas_html}</td>
                <td class="num">{int(caso["vueltas"])}</td>
                <td class="num">{int(caso["tokens_entrada"])} / {int(caso["tokens_salida"])}</td>
                <td class="num">{html.escape(_fmt_usd(caso["coste_usd"]))}</td>
                <td class="num">{float(caso["duracion_ms"]):.1f} ms</td>
            </tr>
            """
        )

    etiqueta_coste_es = "Coste estimado (simulado)" if es_simulado else "Coste estimado"
    etiqueta_coste_en = "Estimated cost (simulated)" if es_simulado else "Estimated cost"
    etiqueta_tokens_es = "Tokens entrada / salida (simulados)" if es_simulado else "Tokens entrada / salida"
    etiqueta_tokens_en = "Input / output tokens (simulated)" if es_simulado else "Input / output tokens"
    modo_es = "Simulación guionizada" if es_simulado else "API real de Anthropic"
    modo_en = "Scripted simulation" if es_simulado else "Live Anthropic API"

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="author" content="Genaro Aurelio Antonio Pacheco (Gaap72)">
  <meta name="huella" content="gaap72-fp-8527cf8b98">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{titulo}</title>
  <style>
    :root {{
      --bg: #faf8f5;
      --surface: #ffffff;
      --text: #1f1b18;
      --muted: #62584f;
      --border: #e5ddd3;
      --accent: #7c3f1d;
      --ok-bg: #e7f6ec;
      --ok-fg: #135a2b;
      --fail-bg: #fdecec;
      --fail-fg: #8c1d18;
      --warn-bg: #fff3cd;
      --warn-border: #d97706;
      --warn-fg: #78350f;
      --chip-bg: #f1eae1;
    }}
    [data-theme="dark"] {{
      --bg: #161311;
      --surface: #211d1a;
      --text: #f3ede6;
      --muted: #b8aba0;
      --border: #3a322c;
      --accent: #d98a55;
      --ok-bg: #153522;
      --ok-fg: #86efac;
      --fail-bg: #3e1918;
      --fail-fg: #fca5a5;
      --warn-bg: #3b2809;
      --warn-border: #f59e0b;
      --warn-fg: #fde68a;
      --chip-bg: #312a25;
    }}
    @media (prefers-color-scheme: dark) {{
      :root:not([data-theme="light"]) {{
        --bg: #161311;
        --surface: #211d1a;
        --text: #f3ede6;
        --muted: #b8aba0;
        --border: #3a322c;
        --accent: #d98a55;
        --ok-bg: #153522;
        --ok-fg: #86efac;
        --fail-bg: #3e1918;
        --fail-fg: #fca5a5;
        --warn-bg: #3b2809;
        --warn-border: #f59e0b;
        --warn-fg: #fde68a;
        --chip-bg: #312a25;
      }}
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }}
    main {{
      max-width: 1180px;
      margin: 0 auto;
      padding: 2rem 1.25rem 3rem;
    }}
    h1 {{ margin: 0 0 0.35rem; font-size: 1.7rem; }}
    .meta {{ color: var(--muted); margin-bottom: 1.25rem; font-size: 0.95rem; }}
    .banner-simulacion {{
      background: var(--warn-bg);
      border: 2px solid var(--warn-border);
      color: var(--warn-fg);
      border-radius: 10px;
      padding: 1rem 1.25rem;
      margin-bottom: 1.5rem;
    }}
    .banner-simulacion p {{ margin: 0.35rem 0 0; }}
    .tarjetas {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
      gap: 0.9rem;
      margin-bottom: 1.75rem;
    }}
    .tarjeta {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 0.95rem 1rem;
    }}
    .tarjeta .etiqueta {{ font-size: 0.8rem; color: var(--muted); display: block; }}
    .tarjeta .valor {{ font-size: 1.35rem; font-weight: 700; color: var(--accent); }}
    .tabla-wrap {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow-x: auto;
    }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
    th, td {{
      padding: 0.75rem 0.8rem;
      border-bottom: 1px solid var(--border);
      text-align: left;
      vertical-align: top;
    }}
    th {{ background: var(--chip-bg); font-weight: 600; }}
    .num {{ text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }}
    .muted {{ color: var(--muted); font-size: 0.85rem; }}
    .badge {{
      display: inline-block;
      padding: 0.2rem 0.55rem;
      border-radius: 999px;
      font-weight: 600;
      font-size: 0.8rem;
    }}
    .badge.ok {{ background: var(--ok-bg); color: var(--ok-fg); }}
    .badge.fail {{ background: var(--fail-bg); color: var(--fail-fg); }}
    .tool-chip {{
      display: inline-block;
      background: var(--chip-bg);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 0.12rem 0.45rem;
      margin: 0.1rem 0.15rem 0.1rem 0;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.78rem;
    }}
    .tool-err {{ background: var(--fail-bg); color: var(--fail-fg); border-color: var(--fail-fg); }}
    .detalle-caso {{ margin-top: 0.4rem; font-size: 0.84rem; }}
    .detalle-caso summary {{ cursor: pointer; color: var(--accent); }}
    footer {{ margin-top: 1.5rem; font-size: 0.84rem; color: var(--muted); }}
    [data-lang="en"] {{ display: none; }}
    html[lang="en"] [data-lang="es"] {{ display: none; }}
    html[lang="en"] [data-lang="en"] {{ display: inline; }}
    .credito-autor {{
      margin: 0.5rem 0 0;
      font-size: 0.85rem;
      text-align: center;
    }}

    .credito-autor a {{
      color: inherit;
    }}
  </style>
</head>
<body>
  <main>
    <h1><span data-lang="es">{titulo}</span><span data-lang="en">{titulo_en}</span></h1>
    <p class="meta">
      <span data-lang="es">Fecha: {fecha} · Modelo de referencia: <code>{modelo}</code> · Modo: <strong>{modo_es}</strong></span>
      <span data-lang="en">Date: {fecha} · Reference model: <code>{modelo}</code> · Mode: <strong>{modo_en}</strong></span>
    </p>
    {banner_simulado}
    <section class="tarjetas" aria-label="Resumen de métricas">
      <div class="tarjeta">
        <span class="etiqueta">
          <span data-lang="es">Casos aprobados</span>
          <span data-lang="en">Passed cases</span>
        </span>
        <span class="valor">{totales["aprobados"]} / {totales["casos"]} ({totales["tasa_aprobacion_pct"]}%)</span>
      </div>
      <div class="tarjeta">
        <span class="etiqueta">
          <span data-lang="es">Vueltas / Herramientas</span>
          <span data-lang="en">Turns / Tool calls</span>
        </span>
        <span class="valor">{totales["vueltas"]} / {totales["llamadas_herramientas"]}</span>
      </div>
      <div class="tarjeta">
        <span class="etiqueta">
          <span data-lang="es">{etiqueta_tokens_es}</span>
          <span data-lang="en">{etiqueta_tokens_en}</span>
        </span>
        <span class="valor">{totales["tokens_entrada"]} / {totales["tokens_salida"]}</span>
      </div>
      <div class="tarjeta">
        <span class="etiqueta">
          <span data-lang="es">{etiqueta_coste_es}</span>
          <span data-lang="en">{etiqueta_coste_en}</span>
        </span>
        <span class="valor">{html.escape(_fmt_usd(totales["coste_estimado_usd"]))}</span>
      </div>
      <div class="tarjeta">
        <span class="etiqueta">
          <span data-lang="es">Tiempo total</span>
          <span data-lang="en">Total time</span>
        </span>
        <span class="valor">{float(totales["duracion_ms"]):.1f} ms</span>
      </div>
    </section>

    <section class="tabla-wrap" aria-label="Detalle por caso">
      <table>
        <thead>
          <tr>
            <th><span data-lang="es">Caso</span><span data-lang="en">Case</span></th>
            <th><span data-lang="es">Resultado</span><span data-lang="en">Result</span></th>
            <th><span data-lang="es">Comprobaciones</span><span data-lang="en">Assertions</span></th>
            <th><span data-lang="es">Herramientas</span><span data-lang="en">Tools</span></th>
            <th class="num"><span data-lang="es">Vueltas</span><span data-lang="en">Turns</span></th>
            <th class="num"><span data-lang="es">Tokens (in/out)</span><span data-lang="en">Tokens (in/out)</span></th>
            <th class="num"><span data-lang="es">Coste</span><span data-lang="en">Cost</span></th>
            <th class="num"><span data-lang="es">Tiempo</span><span data-lang="en">Time</span></th>
          </tr>
        </thead>
        <tbody>
          {"".join(filas_html)}
        </tbody>
      </table>
    </section>

    <footer>
      <span data-lang="es">
        Tarifas de referencia por MTok (entrada / salida): claude-opus-5-6 ($4 / $20 USD),
        claude-sonnet-5-6 ($2 / $10 USD), claude-haiku-5-5 ($0.10 / $0.50 USD hasta 100k tokens de prompt).
      </span>
      <span data-lang="en">
        Reference pricing per MTok (input / output): claude-opus-5-6 ($4 / $20 USD),
        claude-sonnet-5-6 ($2 / $10 USD), claude-haiku-5-5 ($0.10 / $0.50 USD up to 100k prompt tokens).
      </span>
      <p class="credito-autor"><a href="https://github.com/Gaap72/agente-tienda-mcp">agente-tienda-mcp</a> · © 2026 <a href="https://github.com/Gaap72">Gaap72</a></p>
    </footer>
  </main>
  <script>
    (function () {{
      var root = document.documentElement;
      function aplicar(tema, lang) {{
        if (tema === "dark" || tema === "light") {{
          root.setAttribute("data-theme", tema);
        }}
        if (lang === "en" || lang === "es") {{
          root.lang = lang;
        }}
      }}
      try {{
        var params = new URLSearchParams(window.location.search);
        var tema = params.get("theme") || localStorage.getItem("agente-tienda-theme");
        var lang = params.get("lang") || localStorage.getItem("agente-tienda-lang");
        aplicar(tema, lang);
      }} catch (_) {{}}
      window.addEventListener("message", function (ev) {{
        if (ev && ev.data && ev.data.type === "agente-tienda-sync") {{
          aplicar(ev.data.theme, ev.data.lang);
        }}
      }});
    }})();
  </script>
<script>console.info('agente-tienda-mcp · © 2026 Gaap72 · https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98');</script>
</body>
</html>
"""
