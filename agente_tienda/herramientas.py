# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98
"""Herramientas compartidas entre el agente de Claude y el servidor MCP."""

from __future__ import annotations

import inspect
import json
from collections.abc import Callable
from typing import Any

from .tienda import CANTIDAD_MAXIMA_POR_LINEA, ReglaNegocioError, Tienda


def _a_json(datos: Any) -> str:
    return json.dumps(datos, ensure_ascii=False)


class HerramientasTienda:
    """Agrupa las 7 herramientas de la tienda serializadas en JSON."""

    def __init__(self, tienda: Tienda) -> None:
        self.tienda = tienda

    def buscar_productos(self, texto: str = "", solo_disponibles: bool = False) -> str:
        """Busca productos en el catálogo por nombre, categoría, descripción o ID."""
        productos = self.tienda.buscar_productos(
            texto=texto,
            solo_disponibles=solo_disponibles,
        )
        return _a_json({"total": len(productos), "productos": productos})

    def ver_producto(self, id: str) -> str:
        """Consulta la ficha completa de un producto por su identificador."""
        producto = self.tienda.ver_producto(id)
        return _a_json(producto)

    def ver_cliente(self, email: str) -> str:
        """Consulta los datos registrados de un cliente por su correo electrónico."""
        cliente = self.tienda.ver_cliente(email)
        return _a_json(cliente)

    def crear_pedido(
        self,
        email: str,
        lineas: list[dict[str, Any]],
        codigo_descuento: str | None = None,
    ) -> str:
        """Crea un pedido nuevo, valida reglas de negocio y descuenta el stock."""
        pedido = self.tienda.crear_pedido(
            email=email,
            lineas=lineas,
            codigo_descuento=codigo_descuento,
        )
        return _a_json(pedido)

    def ver_pedido(self, id: str) -> str:
        """Consulta el detalle, estado y líneas de un pedido por su identificador."""
        pedido = self.tienda.ver_pedido(id)
        return _a_json(pedido)

    def cancelar_pedido(self, id: str, motivo: str) -> str:
        """Cancela un pedido pendiente o pagado y devuelve el stock al inventario."""
        pedido = self.tienda.cancelar_pedido(id, motivo)
        return _a_json(pedido)

    def listar_pedidos_cliente(self, email: str) -> str:
        """Lista todos los pedidos de un cliente registrado por su correo electrónico."""
        pedidos = self.tienda.listar_pedidos_cliente(email)
        return _a_json({"email": email.strip().lower(), "total": len(pedidos), "pedidos": pedidos})

    def mapa_ejecucion(self) -> dict[str, Callable[..., str]]:
        """Devuelve el diccionario nombre -> función usado por el agente."""
        return {
            "buscar_productos": self.buscar_productos,
            "ver_producto": self.ver_producto,
            "ver_cliente": self.ver_cliente,
            "crear_pedido": self.crear_pedido,
            "ver_pedido": self.ver_pedido,
            "cancelar_pedido": self.cancelar_pedido,
            "listar_pedidos_cliente": self.listar_pedidos_cliente,
        }

    def ejecutar(self, nombre: str, argumentos: dict[str, Any] | None = None) -> str:
        """Ejecuta una herramienta por nombre validando que los argumentos correspondan."""
        mapa = self.mapa_ejecucion()
        if nombre not in mapa:
            raise ReglaNegocioError(f"Herramienta desconocida: '{nombre}'.")
        if argumentos is None:
            argumentos = {}
        if not isinstance(argumentos, dict):
            raise ReglaNegocioError("Los argumentos de la herramienta deben ser un objeto JSON.")
        funcion = mapa[nombre]
        try:
            enlace = inspect.signature(funcion).bind(**argumentos)
        except TypeError as exc:
            raise ReglaNegocioError(f"Argumentos inválidos para '{nombre}': {exc}") from exc
        return funcion(*enlace.args, **enlace.kwargs)


ESQUEMAS_HERRAMIENTAS_CLAUDE: list[dict[str, Any]] = [
    {
        "name": "buscar_productos",
        "description": (
            "Busca productos en el catálogo de Café Bruma por nombre, categoría, "
            "descripción o identificador. Úsala siempre antes de mencionar precios o existencias."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "texto": {
                    "type": "string",
                    "description": "Texto a buscar (puede ir vacío para listar todo el catálogo).",
                },
                "solo_disponibles": {
                    "type": "boolean",
                    "description": "Si es true, devuelve únicamente productos con stock mayor a 0.",
                },
            },
            "required": [],
        },
    },
    {
        "name": "ver_producto",
        "description": "Obtiene el precio en MXN, stock y descripción exacta de un producto por su ID.",
        "input_schema": {
            "type": "object",
            "properties": {
                "id": {
                    "type": "string",
                    "description": "Identificador del producto, por ejemplo 'CAF-001' o 'MET-001'.",
                },
            },
            "required": ["id"],
        },
    },
    {
        "name": "ver_cliente",
        "description": "Consulta si un cliente existe y obtiene su nombre, ciudad y número de pedidos.",
        "input_schema": {
            "type": "object",
            "properties": {
                "email": {
                    "type": "string",
                    "description": "Correo electrónico del cliente.",
                },
            },
            "required": ["email"],
        },
    },
    {
        "name": "crear_pedido",
        "description": (
            "Crea un pedido nuevo para un cliente registrado y descuenta el stock. "
            f"Máximo {CANTIDAD_MAXIMA_POR_LINEA} unidades por producto."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "email": {
                    "type": "string",
                    "description": "Correo electrónico del cliente registrado.",
                },
                "lineas": {
                    "type": "array",
                    "description": "Lista de productos y cantidades a comprar.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "producto_id": {
                                "type": "string",
                                "description": "Identificador del producto, por ejemplo 'CAF-001'.",
                            },
                            "cantidad": {
                                "type": "integer",
                                "description": f"Cantidad entera entre 1 y {CANTIDAD_MAXIMA_POR_LINEA}.",
                            },
                        },
                        "required": ["producto_id", "cantidad"],
                    },
                },
                "codigo_descuento": {
                    "type": ["string", "null"],
                    "description": "Código promocional opcional. Omitir o null si no aplica.",
                },
            },
            "required": ["email", "lineas"],
        },
    },
    {
        "name": "ver_pedido",
        "description": "Consulta el estado, líneas, descuento y total de un pedido por su ID.",
        "input_schema": {
            "type": "object",
            "properties": {
                "id": {
                    "type": "string",
                    "description": "Identificador del pedido, por ejemplo 'PED-1001'.",
                },
            },
            "required": ["id"],
        },
    },
    {
        "name": "cancelar_pedido",
        "description": (
            "Cancela un pedido que esté en estado 'pendiente' o 'pagado' y devuelve el stock. "
            "No permite cancelar pedidos enviados, entregados ni ya cancelados."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "id": {
                    "type": "string",
                    "description": "Identificador del pedido a cancelar.",
                },
                "motivo": {
                    "type": "string",
                    "description": "Motivo breve de la cancelación indicado por el cliente.",
                },
            },
            "required": ["id", "motivo"],
        },
    },
    {
        "name": "listar_pedidos_cliente",
        "description": "Lista el historial de pedidos de un cliente por su correo electrónico.",
        "input_schema": {
            "type": "object",
            "properties": {
                "email": {
                    "type": "string",
                    "description": "Correo electrónico del cliente.",
                },
            },
            "required": ["email"],
        },
    },
]
