# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98
"""Agente de atención y operación para Café Bruma con bucle manual de herramientas."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any

import anthropic

from .costes import calcular_coste_usd
from .herramientas import ESQUEMAS_HERRAMIENTAS_CLAUDE, HerramientasTienda
from .tienda import Tienda

MODELO_POR_DEFECTO = "claude-sonnet-5-6"
MAX_TOKENS_POR_DEFECTO = 1024
MAX_VUELTAS_POR_DEFECTO = 8

PROMPT_SISTEMA = """Eres el asistente de atención al cliente y operación de Café Bruma, una tienda mexicana de café de especialidad y accesorios (precios en MXN).

Reglas obligatorias:
1. Atiende en español con amabilidad, claridad y concisión.
2. Nunca inventes productos, identificadores, precios, existencias, clientes, códigos de descuento ni estados de pedidos. Consulta siempre mediante tus herramientas antes de responder con datos de la tienda.
3. Antes de llamar a crear_pedido, verifica que cuentas con el correo electrónico del cliente registrado, los productos y las cantidades. Si falta algún dato, pídelo con amabilidad sin adivinar ni inventar valores.
4. Si una herramienta devuelve un error (por ejemplo stock insuficiente, producto inexistente, código de descuento caducado o inexistente, límite de 10 unidades por producto o pedido ya enviado), explícale claramente al cliente el motivo y ofrece una alternativa realista si corresponde.
5. Cuando completes una operación (como crear o cancelar un pedido), confirma explícitamente el identificador del pedido, los artículos, el descuento aplicado si hubo y el total en MXN o el motivo de cancelación.
"""


@dataclass
class RegistroHerramienta:
    """Traza de una llamada individual a una herramienta del agente."""

    nombre: str
    entrada: dict[str, Any]
    resultado: str
    es_error: bool
    duracion_ms: float

    def a_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RegistroUso:
    """Conteo de tokens devuelto por una vuelta de la API de Mensajes."""

    vuelta: int
    tokens_entrada: int
    tokens_salida: int
    stop_reason: str

    def a_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ResultadoTurno:
    """Resultado completo de procesar un mensaje del usuario."""

    texto: str
    stop_reason: str
    vueltas: int
    limite_vueltas_alcanzado: bool
    llamadas_herramientas: list[RegistroHerramienta] = field(default_factory=list)
    uso_por_vuelta: list[RegistroUso] = field(default_factory=list)
    tokens_entrada: int = 0
    tokens_salida: int = 0
    coste_usd: float | None = None
    duracion_ms: float = 0.0

    def a_dict(self) -> dict[str, Any]:
        return {
            "texto": self.texto,
            "stop_reason": self.stop_reason,
            "vueltas": self.vueltas,
            "limite_vueltas_alcanzado": self.limite_vueltas_alcanzado,
            "llamadas_herramientas": [c.a_dict() for c in self.llamadas_herramientas],
            "uso_por_vuelta": [u.a_dict() for u in self.uso_por_vuelta],
            "tokens_entrada": self.tokens_entrada,
            "tokens_salida": self.tokens_salida,
            "coste_usd": self.coste_usd,
            "duracion_ms": self.duracion_ms,
        }


def _obtener_attr(obj: Any, nombre: str, por_defecto: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(nombre, por_defecto)
    return getattr(obj, nombre, por_defecto)


def _extraer_texto(bloques: list[Any]) -> str:
    partes: list[str] = []
    for bloque in bloques:
        if _obtener_attr(bloque, "type") == "text":
            texto = _obtener_attr(bloque, "text", "")
            if texto:
                partes.append(str(texto))
    return "\n".join(partes).strip()


class AgenteTienda:
    """Agente conversacional con bucle manual de herramientas y cliente inyectable."""

    def __init__(
        self,
        tienda: Tienda,
        *,
        cliente: Any | None = None,
        modelo: str = MODELO_POR_DEFECTO,
        max_tokens: int = MAX_TOKENS_POR_DEFECTO,
        max_vueltas: int = MAX_VUELTAS_POR_DEFECTO,
        prompt_sistema: str = PROMPT_SISTEMA,
    ) -> None:
        if max_vueltas < 1:
            raise ValueError("max_vueltas debe ser al menos 1.")
        self.tienda = tienda
        self.herramientas = HerramientasTienda(tienda)
        self.cliente = cliente if cliente is not None else anthropic.Anthropic()
        self.modelo = modelo
        self.max_tokens = max_tokens
        self.max_vueltas = max_vueltas
        self.prompt_sistema = prompt_sistema
        self.historial: list[dict[str, Any]] = []

    def reiniciar_conversacion(self) -> None:
        """Limpia el historial de mensajes para iniciar una nueva sesión."""
        self.historial.clear()

    def responder(self, mensaje_usuario: str) -> ResultadoTurno:
        """Envía un mensaje del usuario y ejecuta el bucle manual de herramientas."""
        inicio_turno = time.perf_counter()
        mensajes: list[dict[str, Any]] = list(self.historial)
        mensajes.append({"role": "user", "content": mensaje_usuario})

        llamadas: list[RegistroHerramienta] = []
        uso_por_vuelta: list[RegistroUso] = []
        tokens_entrada_total = 0
        tokens_salida_total = 0

        for vuelta in range(1, self.max_vueltas + 1):
            # La versión de API 2026-10-21 rechaza temperature, top_p y top_k con 400.
            respuesta = self.cliente.messages.create(
                model=self.modelo,
                max_tokens=self.max_tokens,
                system=self.prompt_sistema,
                tools=ESQUEMAS_HERRAMIENTAS_CLAUDE,
                messages=mensajes,
            )

            uso = getattr(respuesta, "usage", None)
            tok_in = int(_obtener_attr(uso, "input_tokens", 0) or 0) if uso is not None else 0
            tok_out = int(_obtener_attr(uso, "output_tokens", 0) or 0) if uso is not None else 0
            stop_reason = str(_obtener_attr(respuesta, "stop_reason", "") or "")
            contenido = list(_obtener_attr(respuesta, "content", []) or [])

            tokens_entrada_total += tok_in
            tokens_salida_total += tok_out
            uso_por_vuelta.append(
                RegistroUso(
                    vuelta=vuelta,
                    tokens_entrada=tok_in,
                    tokens_salida=tok_out,
                    stop_reason=stop_reason,
                )
            )

            if stop_reason != "tool_use":
                mensajes.append({"role": "assistant", "content": contenido})
                self.historial = mensajes
                duracion_ms = round((time.perf_counter() - inicio_turno) * 1000.0, 2)
                return ResultadoTurno(
                    texto=_extraer_texto(contenido),
                    stop_reason=stop_reason,
                    vueltas=vuelta,
                    limite_vueltas_alcanzado=False,
                    llamadas_herramientas=llamadas,
                    uso_por_vuelta=uso_por_vuelta,
                    tokens_entrada=tokens_entrada_total,
                    tokens_salida=tokens_salida_total,
                    coste_usd=calcular_coste_usd(
                        self.modelo, tokens_entrada_total, tokens_salida_total
                    ),
                    duracion_ms=duracion_ms,
                )

            # Si agotamos el límite de vueltas, detenemos el bucle sin ejecutar herramientas huérfanas.
            if vuelta == self.max_vueltas:
                break

            # Añadimos la respuesta del asistente sin cambios, como exige la API de Mensajes.
            mensajes.append({"role": "assistant", "content": contenido})

            resultados_tool: list[dict[str, Any]] = []
            for bloque in contenido:
                if _obtener_attr(bloque, "type") != "tool_use":
                    continue
                tool_id = str(_obtener_attr(bloque, "id"))
                nombre = str(_obtener_attr(bloque, "name"))
                entrada = _obtener_attr(bloque, "input", {})
                if not isinstance(entrada, dict):
                    entrada = {}

                inicio_tool = time.perf_counter()
                try:
                    salida = self.herramientas.ejecutar(nombre, entrada)
                    es_error = False
                except Exception as exc:  # noqa: BLE001
                    salida = str(exc)
                    es_error = True
                duracion_tool_ms = round((time.perf_counter() - inicio_tool) * 1000.0, 2)

                llamadas.append(
                    RegistroHerramienta(
                        nombre=nombre,
                        entrada=entrada,
                        resultado=salida,
                        es_error=es_error,
                        duracion_ms=duracion_tool_ms,
                    )
                )
                bloque_resultado: dict[str, Any] = {
                    "type": "tool_result",
                    "tool_use_id": tool_id,
                    "content": salida,
                }
                if es_error:
                    bloque_resultado["is_error"] = True
                resultados_tool.append(bloque_resultado)

            mensajes.append({"role": "user", "content": resultados_tool})

        texto_limite = (
            "Se alcanzó el límite máximo de vueltas de herramientas sin completar la respuesta."
        )
        # Guardamos el turno completo con un cierre de texto para conservar el historial válido.
        mensajes.append({"role": "assistant", "content": texto_limite})
        self.historial = mensajes
        duracion_ms = round((time.perf_counter() - inicio_turno) * 1000.0, 2)
        return ResultadoTurno(
            texto=texto_limite,
            stop_reason="max_vueltas",
            vueltas=self.max_vueltas,
            limite_vueltas_alcanzado=True,
            llamadas_herramientas=llamadas,
            uso_por_vuelta=uso_por_vuelta,
            tokens_entrada=tokens_entrada_total,
            tokens_salida=tokens_salida_total,
            coste_usd=calcular_coste_usd(self.modelo, tokens_entrada_total, tokens_salida_total),
            duracion_ms=duracion_ms,
        )
