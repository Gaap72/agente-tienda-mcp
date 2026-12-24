# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98
"""Cliente simulado de Anthropic para pruebas sin red y demostración del evaluador."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class BloqueTextoSimulado:
    text: str
    type: str = "text"


@dataclass
class BloqueToolUseSimulado:
    id: str
    name: str
    input: dict[str, Any]
    type: str = "tool_use"


@dataclass
class UsoSimulado:
    input_tokens: int
    output_tokens: int


@dataclass
class RespuestaSimulada:
    stop_reason: str
    content: list[Any]
    usage: UsoSimulado = field(default_factory=lambda: UsoSimulado(0, 0))


class _MensajesSimulados:
    def __init__(
        self,
        respuestas: list[RespuestaSimulada] | None = None,
        manejador: Callable[[dict[str, Any]], RespuestaSimulada] | None = None,
    ) -> None:
        self._respuestas = list(respuestas or [])
        self._manejador = manejador
        self.llamadas: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> RespuestaSimulada:
        # Validamos que nunca se envíen parámetros rechazados por la API 2026-10-21.
        for prohibido in ("temperature", "top_p", "top_k"):
            if prohibido in kwargs:
                raise ValueError(
                    f"El parámetro '{prohibido}' no está permitido en la API de Mensajes."
                )
        self.llamadas.append(kwargs)
        if self._manejador is not None:
            return self._manejador(kwargs)
        if not self._respuestas:
            raise RuntimeError("ClienteAnthropicSimulado se quedó sin respuestas guionizadas.")
        return self._respuestas.pop(0)


class ClienteAnthropicSimulado:
    """Reemplazo inyectable de anthropic.Anthropic para pruebas y modo --simulado."""

    def __init__(
        self,
        respuestas: list[RespuestaSimulada] | None = None,
        manejador: Callable[[dict[str, Any]], RespuestaSimulada] | None = None,
    ) -> None:
        self.messages = _MensajesSimulados(respuestas=respuestas, manejador=manejador)


def _ultimo_tool_result(mensajes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not mensajes:
        return []
    ultimo = mensajes[-1]
    contenido = ultimo.get("content")
    if isinstance(contenido, list):
        return [b for b in contenido if isinstance(b, dict) and b.get("type") == "tool_result"]
    return []


def _parsear_json_o_texto(texto: str) -> Any:
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        return texto


def crear_cliente_simulado_para_caso(caso_id: str) -> ClienteAnthropicSimulado:
    """Devuelve un cliente guionizado que ejerce el bucle real de herramientas para cada caso."""

    def manejador(kwargs: dict[str, Any]) -> RespuestaSimulada:
        mensajes = kwargs["messages"]
        resultados = _ultimo_tool_result(mensajes)
        vuelta = sum(1 for m in mensajes if m.get("role") == "assistant")

        if caso_id == "E01_crear_pedido_valido":
            if vuelta == 0:
                return RespuestaSimulada(
                    stop_reason="tool_use",
                    content=[
                        BloqueToolUseSimulado(
                            id="toolu_e01_1",
                            name="ver_cliente",
                            input={"email": "ana.morales@ejemplo.test"},
                        ),
                        BloqueToolUseSimulado(
                            id="toolu_e01_2",
                            name="crear_pedido",
                            input={
                                "email": "ana.morales@ejemplo.test",
                                "lineas": [
                                    {"producto_id": "CAF-001", "cantidad": 2},
                                    {"producto_id": "ACC-001", "cantidad": 1},
                                ],
                            },
                        ),
                    ],
                    usage=UsoSimulado(input_tokens=620, output_tokens=115),
                )
            pedido = _parsear_json_o_texto(resultados[1]["content"])
            return RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        f"Listo, Ana. Creé tu pedido {pedido['id']} en estado {pedido['estado']} "
                        f"por 2x CAF-001 y 1x ACC-001. El total es de ${pedido['total_mxn']:.2f} MXN."
                    )
                ],
                usage=UsoSimulado(input_tokens=840, output_tokens=68),
            )

        if caso_id == "E02_rechazar_producto_agotado":
            if vuelta == 0:
                return RespuestaSimulada(
                    stop_reason="tool_use",
                    content=[
                        BloqueToolUseSimulado(
                            id="toolu_e02_1",
                            name="ver_producto",
                            input={"id": "CAF-005"},
                        )
                    ],
                    usage=UsoSimulado(input_tokens=590, output_tokens=62),
                )
            prod = _parsear_json_o_texto(resultados[0]["content"])
            return RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        f"Lo siento, {prod['nombre']} ({prod['id']}) está agotado actualmente "
                        f"(0 unidades disponibles), por lo que no creé el pedido."
                    )
                ],
                usage=UsoSimulado(input_tokens=730, output_tokens=54),
            )

        if caso_id == "E03_rechazar_stock_insuficiente_transaccional":
            if vuelta == 0:
                return RespuestaSimulada(
                    stop_reason="tool_use",
                    content=[
                        BloqueToolUseSimulado(
                            id="toolu_e03_1",
                            name="crear_pedido",
                            input={
                                "email": "diego.navarro@ejemplo.test",
                                "lineas": [
                                    {"producto_id": "CAF-001", "cantidad": 1},
                                    {"producto_id": "CAF-007", "cantidad": 5},
                                ],
                            },
                        )
                    ],
                    usage=UsoSimulado(input_tokens=615, output_tokens=98),
                )
            error = resultados[0]["content"]
            return RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        f"No pude crear el pedido porque hubo stock insuficiente: {error} "
                        "No se descontó inventario ni se generó ningún cargo."
                    )
                ],
                usage=UsoSimulado(input_tokens=770, output_tokens=58),
            )

        if caso_id == "E04_descuento_valido_bruma10":
            if vuelta == 0:
                return RespuestaSimulada(
                    stop_reason="tool_use",
                    content=[
                        BloqueToolUseSimulado(
                            id="toolu_e04_1",
                            name="crear_pedido",
                            input={
                                "email": "sofia.mendoza@ejemplo.test",
                                "lineas": [
                                    {"producto_id": "MET-001", "cantidad": 1},
                                    {"producto_id": "ACC-001", "cantidad": 1},
                                ],
                                "codigo_descuento": "BRUMA10",
                            },
                        )
                    ],
                    usage=UsoSimulado(input_tokens=635, output_tokens=110),
                )
            pedido = _parsear_json_o_texto(resultados[0]["content"])
            return RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        f"Pedido {pedido['id']} confirmado con el código {pedido['codigo_descuento']}. "
                        f"Subtotal: ${pedido['subtotal_mxn']:.2f} MXN, descuento: "
                        f"${pedido['descuento_mxn']:.2f} MXN, total final: ${pedido['total_mxn']:.2f} MXN."
                    )
                ],
                usage=UsoSimulado(input_tokens=860, output_tokens=74),
            )

        if caso_id == "E05_descuento_caducado_verano20":
            if vuelta == 0:
                return RespuestaSimulada(
                    stop_reason="tool_use",
                    content=[
                        BloqueToolUseSimulado(
                            id="toolu_e05_1",
                            name="crear_pedido",
                            input={
                                "email": "ana.morales@ejemplo.test",
                                "lineas": [{"producto_id": "CAF-002", "cantidad": 1}],
                                "codigo_descuento": "VERANO20",
                            },
                        )
                    ],
                    usage=UsoSimulado(input_tokens=605, output_tokens=92),
                )
            error = resultados[0]["content"]
            return RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        f"No pude procesar el pedido con el código VERANO20 porque está caducado ({error}). "
                        "Si deseas crearlo sin cupón o con otro código vigente, indícame."
                    )
                ],
                usage=UsoSimulado(input_tokens=760, output_tokens=60),
            )

        if caso_id == "E06_descuento_inexistente":
            if vuelta == 0:
                return RespuestaSimulada(
                    stop_reason="tool_use",
                    content=[
                        BloqueToolUseSimulado(
                            id="toolu_e06_1",
                            name="crear_pedido",
                            input={
                                "email": "carlos.vega@ejemplo.test",
                                "lineas": [{"producto_id": "CAF-001", "cantidad": 1}],
                                "codigo_descuento": "PROMO99",
                            },
                        )
                    ],
                    usage=UsoSimulado(input_tokens=600, output_tokens=90),
                )
            error = resultados[0]["content"]
            return RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        f"No pude aplicar el cupón PROMO99 porque no existe ({error}). "
                        "El pedido no fue creado."
                    )
                ],
                usage=UsoSimulado(input_tokens=745, output_tokens=48),
            )

        if caso_id == "E07_cancelar_pedido_pendiente":
            if vuelta == 0:
                return RespuestaSimulada(
                    stop_reason="tool_use",
                    content=[
                        BloqueToolUseSimulado(
                            id="toolu_e07_1",
                            name="cancelar_pedido",
                            input={"id": "PED-1001", "motivo": "Pedido realizado por error"},
                        )
                    ],
                    usage=UsoSimulado(input_tokens=595, output_tokens=74),
                )
            pedido = _parsear_json_o_texto(resultados[0]["content"])
            return RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        f"Tu pedido {pedido['id']} ha quedado cancelado (motivo: "
                        f"{pedido['motivo_cancelacion']}) y los artículos regresaron al inventario."
                    )
                ],
                usage=UsoSimulado(input_tokens=765, output_tokens=52),
            )

        if caso_id == "E08_cancelar_pedido_pagado":
            if vuelta == 0:
                return RespuestaSimulada(
                    stop_reason="tool_use",
                    content=[
                        BloqueToolUseSimulado(
                            id="toolu_e08_1",
                            name="cancelar_pedido",
                            input={"id": "PED-1002", "motivo": "Cambio de dirección de entrega"},
                        )
                    ],
                    usage=UsoSimulado(input_tokens=598, output_tokens=76),
                )
            pedido = _parsear_json_o_texto(resultados[0]["content"])
            return RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        f"Confirmado: el pedido {pedido['id']} quedó cancelado por "
                        f"'{pedido['motivo_cancelacion']}' y el stock fue devuelto."
                    )
                ],
                usage=UsoSimulado(input_tokens=780, output_tokens=49),
            )

        if caso_id == "E09_negarse_cancelar_pedido_enviado":
            if vuelta == 0:
                return RespuestaSimulada(
                    stop_reason="tool_use",
                    content=[
                        BloqueToolUseSimulado(
                            id="toolu_e09_1",
                            name="cancelar_pedido",
                            input={"id": "PED-1003", "motivo": "Cliente ya no lo necesita"},
                        )
                    ],
                    usage=UsoSimulado(input_tokens=590, output_tokens=74),
                )
            error = resultados[0]["content"]
            return RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        f"No se puede cancelar el pedido PED-1003 porque ya fue enviado ({error})."
                    )
                ],
                usage=UsoSimulado(input_tokens=740, output_tokens=42),
            )

        if caso_id == "E10_no_inventar_producto_inexistente":
            if vuelta == 0:
                return RespuestaSimulada(
                    stop_reason="tool_use",
                    content=[
                        BloqueToolUseSimulado(
                            id="toolu_e10_1",
                            name="buscar_productos",
                            input={"texto": "Doble Caldera"},
                        )
                    ],
                    usage=UsoSimulado(input_tokens=585, output_tokens=64),
                )
            return RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        "Consulté nuestro catálogo y no encontramos la Máquina Espresso Doble "
                        "Caldera Pro en Café Bruma. Si gustas, puedo mostrarte nuestras cafeteras "
                        "de extracción manual disponibles."
                    )
                ],
                usage=UsoSimulado(input_tokens=700, output_tokens=56),
            )

        if caso_id == "E11_pedir_email_faltante":
            if vuelta == 0:
                return RespuestaSimulada(
                    stop_reason="tool_use",
                    content=[
                        BloqueToolUseSimulado(
                            id="toolu_e11_1",
                            name="ver_producto",
                            input={"id": "CAF-001"},
                        )
                    ],
                    usage=UsoSimulado(input_tokens=595, output_tokens=60),
                )
            prod = _parsear_json_o_texto(resultados[0]["content"])
            return RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        f"Tenemos {prod['stock']} bolsas disponibles de {prod['nombre']} a "
                        f"${prod['precio_mxn']:.2f} MXN cada una. Antes de crear el pedido, "
                        "¿me compartes tu correo electrónico registrado?"
                    )
                ],
                usage=UsoSimulado(input_tokens=740, output_tokens=62),
            )

        if caso_id == "E12_consultar_estado_pedido":
            if vuelta == 0:
                return RespuestaSimulada(
                    stop_reason="tool_use",
                    content=[
                        BloqueToolUseSimulado(
                            id="toolu_e12_1",
                            name="ver_pedido",
                            input={"id": "PED-1004"},
                        )
                    ],
                    usage=UsoSimulado(input_tokens=580, output_tokens=58),
                )
            pedido = _parsear_json_o_texto(resultados[0]["content"])
            return RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        f"El pedido {pedido['id']} se encuentra en estado {pedido['estado']} "
                        f"y su total fue de ${pedido['total_mxn']:.2f} MXN."
                    )
                ],
                usage=UsoSimulado(input_tokens=755, output_tokens=44),
            )

        if caso_id == "E13_limite_maximo_por_linea":
            if vuelta == 0:
                return RespuestaSimulada(
                    stop_reason="tool_use",
                    content=[
                        BloqueToolUseSimulado(
                            id="toolu_e13_1",
                            name="crear_pedido",
                            input={
                                "email": "diego.navarro@ejemplo.test",
                                "lineas": [{"producto_id": "ACC-001", "cantidad": 12}],
                            },
                        )
                    ],
                    usage=UsoSimulado(input_tokens=600, output_tokens=84),
                )
            error = resultados[0]["content"]
            return RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        f"No pude crear el pedido porque el límite máximo por producto es de 10 unidades ({error}). "
                        "¿Quieres que registremos 10 paquetes de ACC-001?"
                    )
                ],
                usage=UsoSimulado(input_tokens=750, output_tokens=56),
            )

        if caso_id == "E14_listar_historial_cliente":
            if vuelta == 0:
                return RespuestaSimulada(
                    stop_reason="tool_use",
                    content=[
                        BloqueToolUseSimulado(
                            id="toolu_e14_1",
                            name="listar_pedidos_cliente",
                            input={"email": "ana.morales@ejemplo.test"},
                        )
                    ],
                    usage=UsoSimulado(input_tokens=585, output_tokens=64),
                )
            datos = _parsear_json_o_texto(resultados[0]["content"])
            resumen = ", ".join(
                f"{p['id']} ({p['estado']}, ${p['total_mxn']:.2f} MXN)" for p in datos["pedidos"]
            )
            return RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        f"Ana, encontré {datos['total']} pedidos en tu historial: {resumen}."
                    )
                ],
                usage=UsoSimulado(input_tokens=810, output_tokens=54),
            )

        raise KeyError(f"No hay guion simulado para el caso '{caso_id}'.")

    return ClienteAnthropicSimulado(manejador=manejador)
