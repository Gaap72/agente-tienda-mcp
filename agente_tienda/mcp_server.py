# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98
"""Servidor MCP (Model Context Protocol) que expone las herramientas de Café Bruma."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from .datos import RUTA_BD_POR_DEFECTO
from .herramientas import HerramientasTienda
from .tienda import ErrorTienda, Tienda

INSTRUCCIONES_MCP = (
    "Servidor MCP de la tienda ficticia Café Bruma (café de especialidad y accesorios). "
    "Consulta siempre el catálogo, clientes y pedidos con estas herramientas antes de afirmar "
    "precios, existencias o estados. Todas las respuestas se devuelven en JSON."
)


def crear_servidor_mcp(
    tienda: Tienda | None = None,
    ruta_bd: str | Path | None = None,
) -> MCPServer:
    """Crea una instancia de MCPServer conectada a la misma capa de herramientas que el agente."""
    if tienda is None:
        ruta = ruta_bd or os.environ.get("AGENTE_TIENDA_BD") or RUTA_BD_POR_DEFECTO
        tienda = Tienda(ruta)

    herramientas = HerramientasTienda(tienda)
    app = MCPServer("agente-tienda-mcp", instructions=INSTRUCCIONES_MCP)

    def _invocar(funcion: Any, **kwargs: Any) -> str:
        try:
            return str(funcion(**kwargs))
        except ErrorTienda as exc:
            raise ToolError(str(exc)) from exc

    @app.tool()
    def buscar_productos(texto: str = "", solo_disponibles: bool = False) -> str:
        """Busca productos de Café Bruma por nombre, categoría, descripción o ID.

        Args:
            texto: Término de búsqueda. Vacío devuelve el catálogo completo.
            solo_disponibles: Si es verdadero, filtra únicamente productos con stock > 0.
        """
        return _invocar(
            herramientas.buscar_productos,
            texto=texto,
            solo_disponibles=solo_disponibles,
        )

    @app.tool()
    def ver_producto(id: str) -> str:
        """Consulta la ficha completa de un producto por su identificador.

        Args:
            id: Identificador del producto (por ejemplo 'CAF-001').
        """
        return _invocar(herramientas.ver_producto, id=id)

    @app.tool()
    def ver_cliente(email: str) -> str:
        """Consulta los datos de un cliente registrado por correo electrónico.

        Args:
            email: Correo electrónico del cliente registrado.
        """
        return _invocar(herramientas.ver_cliente, email=email)

    @app.tool()
    def crear_pedido(
        email: str,
        lineas: list[dict[str, Any]],
        codigo_descuento: str | None = None,
    ) -> str:
        """Crea un pedido nuevo validando stock, límites y descuentos en una transacción.

        Args:
            email: Correo electrónico del cliente registrado.
            lineas: Lista de objetos con 'producto_id' (str) y 'cantidad' (int, 1 a 10).
            codigo_descuento: Código promocional opcional.
        """
        return _invocar(
            herramientas.crear_pedido,
            email=email,
            lineas=lineas,
            codigo_descuento=codigo_descuento,
        )

    @app.tool()
    def ver_pedido(id: str) -> str:
        """Consulta el detalle, estado, líneas y total de un pedido.

        Args:
            id: Identificador del pedido (por ejemplo 'PED-1001').
        """
        return _invocar(herramientas.ver_pedido, id=id)

    @app.tool()
    def cancelar_pedido(id: str, motivo: str) -> str:
        """Cancela un pedido pendiente o pagado y devuelve el stock al inventario.

        Args:
            id: Identificador del pedido a cancelar.
            motivo: Motivo breve de la cancelación.
        """
        return _invocar(herramientas.cancelar_pedido, id=id, motivo=motivo)

    @app.tool()
    def listar_pedidos_cliente(email: str) -> str:
        """Lista todos los pedidos de un cliente por su correo electrónico.

        Args:
            email: Correo electrónico del cliente registrado.
        """
        return _invocar(herramientas.listar_pedidos_cliente, email=email)

    return app


def ejecutar_servidor_stdio(ruta_bd: str | Path | None = None) -> None:
    """Inicia el servidor MCP escuchando por entrada/salida estándar (stdio)."""
    servidor = crear_servidor_mcp(ruta_bd=ruta_bd)
    servidor.run(transport="stdio")
