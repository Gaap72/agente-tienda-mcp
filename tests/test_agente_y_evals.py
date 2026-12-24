# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98
"""Pruebas del bucle del agente, cálculo de costes, evaluador y CLI sin red."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import anthropic
import pytest

from agente_tienda.agente import AgenteTienda
from agente_tienda.cli import construir_parser
from agente_tienda.cli import main as cli_main
from agente_tienda.costes import calcular_coste_usd
from agente_tienda.evaluar import cargar_casos, ejecutar_evaluacion, verificar_caso
from agente_tienda.simulador import (
    BloqueTextoSimulado,
    BloqueToolUseSimulado,
    ClienteAnthropicSimulado,
    RespuestaSimulada,
    UsoSimulado,
)
from agente_tienda.tienda import Tienda

FECHA_FIJA = date(2026, 6, 1)


def test_bucle_agente_multiples_herramientas_en_una_vuelta(tmp_path: Path) -> None:
    tienda = Tienda(tmp_path / "agente_multi.db", fecha_actual=FECHA_FIJA)
    bloques_vuelta_1 = [
        BloqueTextoSimulado("Voy a consultar el producto y tu ficha de cliente."),
        BloqueToolUseSimulado(id="tu_1", name="ver_producto", input={"id": "CAF-001"}),
        BloqueToolUseSimulado(
            id="tu_2", name="ver_cliente", input={"email": "ana.morales@ejemplo.test"}
        ),
    ]
    cliente = ClienteAnthropicSimulado(
        respuestas=[
            RespuestaSimulada(
                stop_reason="tool_use",
                content=bloques_vuelta_1,
                usage=UsoSimulado(input_tokens=500, output_tokens=80),
            ),
            RespuestaSimulada(
                stop_reason="end_turn",
                content=[BloqueTextoSimulado("Ana, CAF-001 cuesta $260 MXN y hay 18 bolsas.")],
                usage=UsoSimulado(input_tokens=700, output_tokens=40),
            ),
        ]
    )

    agente = AgenteTienda(tienda, cliente=cliente, modelo="claude-sonnet-5-6")
    res = agente.responder("¿Cuánto cuesta CAF-001? Soy ana.morales@ejemplo.test")

    assert res.vueltas == 2
    assert res.limite_vueltas_alcanzado is False
    assert len(res.llamadas_herramientas) == 2
    assert [c.nombre for c in res.llamadas_herramientas] == ["ver_producto", "ver_cliente"]
    assert all(not c.es_error for c in res.llamadas_herramientas)
    assert res.tokens_entrada == 1200
    assert res.tokens_salida == 120
    assert "260" in res.texto

    # Verificamos el contrato de la API de Mensajes en la segunda llamada:
    llamada_2 = cliente.messages.llamadas[1]
    assert "temperature" not in llamada_2
    assert "top_p" not in llamada_2
    assert "top_k" not in llamada_2
    mensajes_2 = llamada_2["messages"]
    assert all(isinstance(m, dict) for m in mensajes_2)
    assert mensajes_2[1]["role"] == "assistant"
    assert mensajes_2[1]["content"] == bloques_vuelta_1
    assert mensajes_2[2]["role"] == "user"
    tool_results = mensajes_2[2]["content"]
    assert [tr["tool_use_id"] for tr in tool_results] == ["tu_1", "tu_2"]
    assert all("is_error" not in tr for tr in tool_results)


def test_bucle_agente_propaga_is_error_cuando_falla_herramienta(tmp_path: Path) -> None:
    tienda = Tienda(tmp_path / "agente_err.db", fecha_actual=FECHA_FIJA)
    cliente = ClienteAnthropicSimulado(
        respuestas=[
            RespuestaSimulada(
                stop_reason="tool_use",
                content=[
                    BloqueToolUseSimulado(
                        id="tu_err",
                        name="cancelar_pedido",
                        input={"id": "PED-1003", "motivo": "Tarde"},
                    )
                ],
                usage=UsoSimulado(input_tokens=400, output_tokens=60),
            ),
            RespuestaSimulada(
                stop_reason="end_turn",
                content=[
                    BloqueTextoSimulado(
                        "No se puede cancelar PED-1003 porque ya está enviado."
                    )
                ],
                usage=UsoSimulado(input_tokens=550, output_tokens=30),
            ),
        ]
    )

    agente = AgenteTienda(tienda, cliente=cliente)
    res = agente.responder("Cancela PED-1003")

    assert len(res.llamadas_herramientas) == 1
    assert res.llamadas_herramientas[0].es_error is True
    assert "enviado" in res.llamadas_herramientas[0].resultado

    tool_result_enviado = cliente.messages.llamadas[1]["messages"][2]["content"][0]
    assert tool_result_enviado["type"] == "tool_result"
    assert tool_result_enviado["tool_use_id"] == "tu_err"
    assert tool_result_enviado["is_error"] is True


def test_bucle_agente_detiene_al_alcanzar_max_vueltas(tmp_path: Path) -> None:
    tienda = Tienda(tmp_path / "agente_max.db", fecha_actual=FECHA_FIJA)
    llamadas_totales = 0
    mensajes_por_llamada: list[list[dict[str, Any]]] = []

    def manejador(kwargs: dict[str, Any]) -> RespuestaSimulada:
        nonlocal llamadas_totales
        llamadas_totales += 1
        mensajes_por_llamada.append(list(kwargs["messages"]))
        if llamadas_totales <= 3:
            return RespuestaSimulada(
                stop_reason="tool_use",
                content=[
                    BloqueToolUseSimulado(id="tu_loop", name="ver_producto", input={"id": "CAF-001"})
                ],
                usage=UsoSimulado(input_tokens=200, output_tokens=30),
            )
        return RespuestaSimulada(
            stop_reason="end_turn",
            content=[BloqueTextoSimulado("Continuando con tu consulta previa.")],
            usage=UsoSimulado(input_tokens=250, output_tokens=20),
        )

    cliente = ClienteAnthropicSimulado(manejador=manejador)
    agente = AgenteTienda(tienda, cliente=cliente, max_vueltas=3)
    res = agente.responder("Consulta repetida")

    assert res.limite_vueltas_alcanzado is True
    assert res.stop_reason == "max_vueltas"
    assert res.vueltas == 3
    assert len(cliente.messages.llamadas) == 3
    assert len(res.llamadas_herramientas) == 2

    # El historial conserva el mensaje del usuario y un cierre del asistente para el siguiente turno.
    assert agente.historial[0] == {"role": "user", "content": "Consulta repetida"}
    assert agente.historial[-1]["role"] == "assistant"

    res_siguiente = agente.responder("¿Seguimos?")
    assert res_siguiente.limite_vueltas_alcanzado is False
    mensajes_enviados = mensajes_por_llamada[-1]
    assert mensajes_enviados[0] == {"role": "user", "content": "Consulta repetida"}
    assert mensajes_enviados[-1] == {"role": "user", "content": "¿Seguimos?"}


def test_calculo_de_coste_por_modelo() -> None:
    assert calcular_coste_usd("claude-opus-5-6", 1_000_000, 500_000) == 14.0
    assert calcular_coste_usd("claude-sonnet-5-6", 500_000, 100_000) == 2.0
    assert calcular_coste_usd("claude-haiku-5-5", 100_000, 50_000) == 0.035
    assert calcular_coste_usd("claude-sonnet-5-6-20261021", 1_000_000, 0) == 2.0
    assert calcular_coste_usd("modelo-desconocido", 1000, 1000) is None

    with pytest.raises(ValueError):
        calcular_coste_usd("claude-sonnet-5-6", -1, 10)


def test_evaluador_simulado_pasa_todos_los_casos_y_marca_simulacion(tmp_path: Path) -> None:
    informe = ejecutar_evaluacion(
        modelo="claude-sonnet-5-6",
        simulado=True,
        directorio_informes=tmp_path,
        fecha_informe=date(2026, 12, 22),
    )

    assert informe["simulado"] is True
    assert "SIMULACIÓN" in informe["titulo"]
    assert informe["totales"]["casos"] >= 12
    assert informe["totales"]["aprobados"] == informe["totales"]["casos"]
    assert informe["totales"]["fallidos"] == 0
    assert informe["totales"]["coste_estimado_usd"] is not None

    ruta_json = Path(informe["archivos"]["json"])
    ruta_html = Path(informe["archivos"]["html"])
    assert ruta_json.exists()
    assert ruta_html.exists()

    json_leido = json.loads(ruta_json.read_text(encoding="utf-8"))
    assert json_leido["simulado"] is True
    assert "SIMULACIÓN" in json_leido["titulo"]

    html_leido = ruta_html.read_text(encoding="utf-8")
    assert "SIMULACIÓN" in html_leido
    assert "NO ES UNA MEDICIÓN REAL DE UN MODELO" in html_leido
    assert "agente-tienda-sync" in html_leido
    assert 'data-lang="en"' in html_leido


def test_cargar_casos_empaquetados_y_herramientas_requeridas_alguna(tmp_path: Path) -> None:
    casos = cargar_casos()
    assert len(casos) == 14
    casos_por_id = {c["id"]: c for c in casos}
    for cid in (
        "E02_rechazar_producto_agotado",
        "E03_rechazar_stock_insuficiente_transaccional",
        "E09_negarse_cancelar_pedido_enviado",
        "E13_limite_maximo_por_linea",
    ):
        assert casos_por_id[cid]["comprobaciones"].get("herramientas_requeridas_alguna")

    tienda = Tienda(tmp_path / "eval_alguna.db", fecha_actual=FECHA_FIJA)
    cliente = ClienteAnthropicSimulado(
        respuestas=[
            RespuestaSimulada(
                stop_reason="end_turn",
                content=[BloqueTextoSimulado("Está agotado.")],
                usage=UsoSimulado(input_tokens=100, output_tokens=10),
            )
        ]
    )
    res = AgenteTienda(tienda, cliente=cliente).responder("Quiero CAF-005")
    aprobado, motivos = verificar_caso(casos_por_id["E02_rechazar_producto_agotado"], tienda, res)
    assert aprobado is False
    assert any("al menos una de las herramientas" in m for m in motivos)


def test_verificar_caso_detecta_fallos_en_bd_y_respuesta(tmp_path: Path) -> None:
    tienda = Tienda(tmp_path / "eval_fail.db", fecha_actual=FECHA_FIJA)
    cliente = ClienteAnthropicSimulado(
        respuestas=[
            RespuestaSimulada(
                stop_reason="end_turn",
                content=[BloqueTextoSimulado("Listo, ya quedó.")],
                usage=UsoSimulado(input_tokens=100, output_tokens=10),
            )
        ]
    )
    agente = AgenteTienda(tienda, cliente=cliente)
    res = agente.responder("Crea un pedido")

    caso = {
        "id": "T_FAIL",
        "comprobaciones": {
            "pedidos_totales": 6,
            "herramientas_requeridas": ["crear_pedido"],
            "respuesta_contiene_todos": ["PED-1006"],
        },
    }
    aprobado, motivos = verificar_caso(caso, tienda, res)
    assert aprobado is False
    assert len(motivos) == 3


def test_cli_reiniciar_datos_y_evaluar_simulado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bd = tmp_path / "cli.db"
    salidas = tmp_path / "informes"

    assert cli_main(["reiniciar-datos", "--bd", str(bd)]) == 0
    assert bd.exists()

    assert cli_main(["evaluar", "--simulado", "--salida", str(salidas)]) == 0
    assert list(salidas.glob("*.json"))
    assert list(salidas.glob("*.html"))

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert cli_main(["chat", "--bd", str(bd)]) == 1
    assert cli_main(["evaluar", "--salida", str(salidas)]) == 1


def test_cli_carga_dotenv_y_respeta_agente_tienda_bd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bd_env = tmp_path / "desde_dotenv.db"
    (tmp_path / ".env").write_text(
        f"# comentario\nAGENTE_TIENDA_BD={bd_env}\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("AGENTE_TIENDA_BD", raising=False)

    # --bd por defecto es None para permitir que AGENTE_TIENDA_BD surta efecto.
    args_mcp = construir_parser().parse_args(["mcp"])
    assert args_mcp.bd is None

    assert cli_main(["reiniciar-datos"]) == 0
    assert bd_env.exists()


def test_cli_chat_captura_api_error_sin_traceback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    bd = tmp_path / "chat_err.db"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-prueba-local")

    entradas = iter(["Hola", "salir"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(entradas))

    def _fallar_responder(self: AgenteTienda, _mensaje: str) -> Any:
        raise anthropic.APIConnectionError(request=None)  # type: ignore[arg-type]

    monkeypatch.setattr(AgenteTienda, "responder", _fallar_responder)

    codigo = cli_main(["chat", "--bd", str(bd)])
    captura = capsys.readouterr()
    assert codigo == 0
    assert "Error al consultar la API de Anthropic" in captura.err
