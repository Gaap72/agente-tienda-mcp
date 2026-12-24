# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98
"""Pruebas en proceso del servidor MCP con mcp 2.x."""

from __future__ import annotations

import asyncio
import json
from datetime import date
from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from agente_tienda.mcp_server import crear_servidor_mcp
from agente_tienda.tienda import Tienda

FECHA_FIJA = date(2026, 6, 1)


def test_mcp_lista_las_siete_herramientas(tmp_path: Path) -> None:
    app = crear_servidor_mcp(tienda=Tienda(tmp_path / "mcp.db", fecha_actual=FECHA_FIJA))

    async def _listar() -> set[str]:
        herramientas = await app.list_tools()
        return {h.name for h in herramientas}

    nombres = asyncio.run(_listar())
    assert nombres == {
        "buscar_productos",
        "ver_producto",
        "ver_cliente",
        "crear_pedido",
        "ver_pedido",
        "cancelar_pedido",
        "listar_pedidos_cliente",
    }


def test_mcp_flujo_completo_en_proceso(tmp_path: Path) -> None:
    app = crear_servidor_mcp(tienda=Tienda(tmp_path / "mcp_flujo.db", fecha_actual=FECHA_FIJA))

    async def _flujo() -> dict[str, object]:
        r_buscar = await app.call_tool(
            "buscar_productos",
            {"texto": "V60", "solo_disponibles": True},
        )
        datos_buscar = json.loads(r_buscar.content[0].text)

        r_prod = await app.call_tool("ver_producto", {"id": "MET-001"})
        datos_prod = json.loads(r_prod.content[0].text)

        r_cli = await app.call_tool("ver_cliente", {"email": "sofia.mendoza@ejemplo.test"})
        datos_cli = json.loads(r_cli.content[0].text)

        r_crear = await app.call_tool(
            "crear_pedido",
            {
                "email": "sofia.mendoza@ejemplo.test",
                "lineas": [{"producto_id": "MET-001", "cantidad": 1}],
                "codigo_descuento": "BRUMA10",
            },
        )
        datos_crear = json.loads(r_crear.content[0].text)

        r_ver = await app.call_tool("ver_pedido", {"id": datos_crear["id"]})
        datos_ver = json.loads(r_ver.content[0].text)

        r_cancelar = await app.call_tool(
            "cancelar_pedido",
            {"id": datos_crear["id"], "motivo": "Prueba MCP"},
        )
        datos_cancelar = json.loads(r_cancelar.content[0].text)

        r_listar = await app.call_tool(
            "listar_pedidos_cliente",
            {"email": "sofia.mendoza@ejemplo.test"},
        )
        datos_listar = json.loads(r_listar.content[0].text)

        return {
            "buscar": datos_buscar,
            "prod": datos_prod,
            "cli": datos_cli,
            "crear": datos_crear,
            "ver": datos_ver,
            "cancelar": datos_cancelar,
            "listar": datos_listar,
        }

    res = asyncio.run(_flujo())
    assert res["buscar"]["total"] == 2  # MET-001 y ACC-001
    assert res["prod"]["id"] == "MET-001"
    assert res["cli"]["nombre"] == "Sofía Mendoza"
    assert res["crear"]["total_mxn"] == 486.0
    assert res["ver"]["estado"] == "pendiente"
    assert res["cancelar"]["estado"] == "cancelado"
    assert res["listar"]["total"] == 1


def test_mcp_devuelve_tool_error_claro_ante_regla_incumplida(tmp_path: Path) -> None:
    app = crear_servidor_mcp(tienda=Tienda(tmp_path / "mcp_err.db", fecha_actual=FECHA_FIJA))

    async def _invocar_error() -> None:
        await app.call_tool(
            "cancelar_pedido",
            {"id": "PED-1003", "motivo": "Intento sobre pedido enviado"},
        )

    with pytest.raises(ToolError, match="enviado"):
        asyncio.run(_invocar_error())


def test_mcp_usa_variable_entorno_agente_tienda_bd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ruta_env = tmp_path / "desde_env.db"
    monkeypatch.setenv("AGENTE_TIENDA_BD", str(ruta_env))
    app = crear_servidor_mcp(ruta_bd=None)

    async def _consultar() -> str:
        res = await app.call_tool("ver_producto", {"id": "CAF-001"})
        return str(res.content[0].text)

    datos = json.loads(asyncio.run(_consultar()))
    assert datos["id"] == "CAF-001"
    assert ruta_env.exists()
