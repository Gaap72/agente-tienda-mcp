# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98
"""Interfaz de línea de comandos para agente-tienda-mcp."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

import anthropic

from .agente import MODELO_POR_DEFECTO, AgenteTienda
from .datos import RUTA_BD_POR_DEFECTO
from .evaluar import (
    DIRECTORIO_INFORMES_POR_DEFECTO,
    ejecutar_evaluacion,
)
from .mcp_server import ejecutar_servidor_stdio
from .tienda import Tienda


def _cargar_dotenv(ruta: Path = Path(".env")) -> None:
    """Carga variables KEY=VALUE desde .env sin sobrescribir las ya definidas en el entorno."""
    if not ruta.is_file():
        return
    try:
        contenido = ruta.read_text(encoding="utf-8")
    except OSError:
        return
    for linea in contenido.splitlines():
        limpia = linea.strip()
        if not limpia or limpia.startswith("#"):
            continue
        if limpia.startswith("export "):
            limpia = limpia.removeprefix("export ").strip()
        if "=" not in limpia:
            continue
        clave, valor = limpia.split("=", 1)
        clave = clave.strip()
        valor = valor.strip()
        if not clave:
            continue
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in {"'", '"'}:
            valor = valor[1:-1]
        os.environ.setdefault(clave, valor)


def _resolver_ruta_bd(ruta_arg: str | None) -> Path:
    """Resuelve la ruta SQLite priorizando --bd, luego AGENTE_TIENDA_BD y por último el valor por defecto."""
    ruta = ruta_arg or os.environ.get("AGENTE_TIENDA_BD") or RUTA_BD_POR_DEFECTO
    return Path(ruta)


def _cmd_chat(args: argparse.Namespace) -> int:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print(
            "Error: falta la variable de entorno ANTHROPIC_API_KEY para iniciar el chat.",
            file=sys.stderr,
        )
        return 1

    tienda = Tienda(_resolver_ruta_bd(args.bd))
    agente = AgenteTienda(tienda, modelo=args.modelo)
    print(f"Café Bruma — chat con {args.modelo} (escribe 'salir' para terminar).")

    while True:
        try:
            entrada = input("\nTú> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nHasta luego.")
            return 0

        if not entrada:
            continue
        if entrada.casefold() in {"salir", "exit", "quit"}:
            print("Hasta luego.")
            return 0

        try:
            resultado = agente.responder(entrada)
        except anthropic.APIError as exc:
            print(f"\nError al consultar la API de Anthropic: {exc}", file=sys.stderr)
            continue

        print(f"\nAgente> {resultado.texto}")
        if args.ver_traza and resultado.llamadas_herramientas:
            for llamada in resultado.llamadas_herramientas:
                marca = "ERROR" if llamada.es_error else "OK"
                print(
                    f"  [herramienta] {llamada.nombre}({llamada.entrada}) -> "
                    f"{marca} ({llamada.duracion_ms:.1f} ms)"
                )
        if args.ver_traza:
            coste_txt = f"${resultado.coste_usd:.6f} USD" if resultado.coste_usd is not None else "N/D"
            print(
                f"  [uso] vueltas={resultado.vueltas} "
                f"tokens={resultado.tokens_entrada}/{resultado.tokens_salida} "
                f"coste={coste_txt} tiempo={resultado.duracion_ms:.1f} ms"
            )


def _cmd_mcp(args: argparse.Namespace) -> int:
    ejecutar_servidor_stdio(ruta_bd=args.bd)
    return 0


def _cmd_reiniciar_datos(args: argparse.Namespace) -> int:
    ruta_bd = _resolver_ruta_bd(args.bd)
    tienda = Tienda(ruta_bd)
    tienda.reiniciar_datos()
    print(f"Base de datos restaurada al estado semilla en: {ruta_bd}")
    return 0


def _cmd_evaluar(args: argparse.Namespace) -> int:
    if not args.simulado and not os.environ.get("ANTHROPIC_API_KEY"):
        print(
            "Error: falta ANTHROPIC_API_KEY. Usa --simulado para ejecutar sin API.",
            file=sys.stderr,
        )
        return 1

    try:
        informe = ejecutar_evaluacion(
            modelo=args.modelo,
            simulado=args.simulado,
            ruta_casos=args.casos,
            directorio_informes=args.salida,
        )
    except anthropic.APIError as exc:
        print(f"Error al consultar la API de Anthropic: {exc}", file=sys.stderr)
        return 1
    totales = informe["totales"]
    etiqueta = "SIMULACIÓN" if informe["simulado"] else "EVALUACIÓN REAL"
    coste = (
        f"${totales['coste_estimado_usd']:.6f} USD"
        if totales["coste_estimado_usd"] is not None
        else "N/D"
    )
    print(f"[{etiqueta}] {informe['titulo']}")
    print(
        f"Aprobados: {totales['aprobados']}/{totales['casos']} "
        f"({totales['tasa_aprobacion_pct']}%) | "
        f"Vueltas: {totales['vueltas']} | "
        f"Herramientas: {totales['llamadas_herramientas']} | "
        f"Tokens in/out: {totales['tokens_entrada']}/{totales['tokens_salida']} | "
        f"Coste estimado: {coste}"
    )
    print(f"Informe JSON: {informe['archivos']['json']}")
    print(f"Informe HTML: {informe['archivos']['html']}")
    return 0 if totales["fallidos"] == 0 else 1


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agente-tienda",
        description="Agente de atención y servidor MCP para la tienda ficticia Café Bruma.",
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    p_chat = sub.add_parser("chat", help="Inicia una conversación interactiva en la terminal.")
    p_chat.add_argument("--modelo", default=MODELO_POR_DEFECTO, help="Modelo de Claude a usar.")
    p_chat.add_argument(
        "--bd",
        default=None,
        help="Ruta del archivo SQLite (si se omite, usa AGENTE_TIENDA_BD o datos/tienda.db).",
    )
    p_chat.add_argument(
        "--ver-traza",
        action="store_true",
        help="Muestra las llamadas a herramientas, tokens y coste por turno.",
    )
    p_chat.set_defaults(func=_cmd_chat)

    p_mcp = sub.add_parser("mcp", help="Arranca el servidor MCP por stdio.")
    p_mcp.add_argument(
        "--bd",
        default=None,
        help="Ruta del archivo SQLite (si se omite, usa AGENTE_TIENDA_BD o datos/tienda.db).",
    )
    p_mcp.set_defaults(func=_cmd_mcp)

    p_reset = sub.add_parser(
        "reiniciar-datos",
        help="Restaura la base de datos SQLite al estado semilla inicial.",
    )
    p_reset.add_argument(
        "--bd",
        default=None,
        help="Ruta del archivo SQLite (si se omite, usa AGENTE_TIENDA_BD o datos/tienda.db).",
    )
    p_reset.set_defaults(func=_cmd_reiniciar_datos)

    p_eval = sub.add_parser("evaluar", help="Ejecuta la batería de evaluaciones automáticas.")
    p_eval.add_argument("--modelo", default=MODELO_POR_DEFECTO, help="Modelo de Claude a evaluar.")
    p_eval.add_argument(
        "--simulado",
        action="store_true",
        help="Usa respuestas guionizadas sin llamar a la API (el informe se marca como SIMULACIÓN).",
    )
    p_eval.add_argument(
        "--casos",
        default=None,
        help="Ruta opcional a un archivo JSON de casos (por defecto usa la batería empaquetada).",
    )
    p_eval.add_argument(
        "--salida",
        default=str(DIRECTORIO_INFORMES_POR_DEFECTO),
        help="Directorio donde guardar los informes JSON y HTML.",
    )
    p_eval.set_defaults(func=_cmd_evaluar)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    _cargar_dotenv()
    parser = construir_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
