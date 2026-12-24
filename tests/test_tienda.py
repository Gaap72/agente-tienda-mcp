# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98
"""Pruebas de dominio, reglas de negocio y transacciones en SQLite."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from agente_tienda.tienda import (
    CANTIDAD_MAXIMA_POR_LINEA,
    NoEncontradoError,
    ReglaNegocioError,
    StockInsuficienteError,
    Tienda,
)


def _nueva_tienda(tmp_path: Path, fecha: date | None = None) -> Tienda:
    return Tienda(tmp_path / "tienda_test.db", fecha_actual=fecha or date(2026, 6, 1))


def test_datos_semilla_iniciales(tmp_path: Path) -> None:
    tienda = _nueva_tienda(tmp_path)
    todos = tienda.buscar_productos()
    disponibles = tienda.buscar_productos(solo_disponibles=True)

    assert len(todos) == 15
    assert len(disponibles) == 13  # CAF-005 y MET-004 están agotados
    assert tienda.contar_pedidos() == 5

    estados = {tienda.ver_pedido(f"PED-100{i}")["estado"] for i in range(1, 6)}
    assert estados == {"pendiente", "pagado", "enviado", "entregado", "cancelado"}


def test_buscar_productos_ignora_acentos_y_filtra_stock(tmp_path: Path) -> None:
    tienda = _nueva_tienda(tmp_path)
    sin_acento = tienda.buscar_productos("bascula")
    assert [p["id"] for p in sin_acento] == ["ACC-002"]

    etiopia_todos = tienda.buscar_productos("etiopia", solo_disponibles=False)
    etiopia_disp = tienda.buscar_productos("etiopia", solo_disponibles=True)
    assert [p["id"] for p in etiopia_todos] == ["CAF-005"]
    assert etiopia_disp == []


def test_crear_pedido_valido_y_descuento_de_stock(tmp_path: Path) -> None:
    tienda = _nueva_tienda(tmp_path)
    pedido = tienda.crear_pedido(
        email="ANA.MORALES@ejemplo.test",
        lineas=[
            {"producto_id": "caf-001", "cantidad": 2},
            {"producto_id": "ACC-001", "cantidad": 1},
        ],
    )

    assert pedido["id"] == "PED-1006"
    assert pedido["estado"] == "pendiente"
    assert pedido["subtotal_mxn"] == 685.0
    assert pedido["descuento_mxn"] == 0.0
    assert pedido["total_mxn"] == 685.0
    assert tienda.ver_producto("CAF-001")["stock"] == 16
    assert tienda.ver_producto("ACC-001")["stock"] == 24


def test_crear_pedido_rechaza_stock_insuficiente_y_revierte_transaccion(tmp_path: Path) -> None:
    tienda = _nueva_tienda(tmp_path)

    with pytest.raises(StockInsuficienteError, match="Stock insuficiente"):
        tienda.crear_pedido(
            email="diego.navarro@ejemplo.test",
            lineas=[
                {"producto_id": "CAF-001", "cantidad": 3},
                {"producto_id": "CAF-007", "cantidad": 5},  # Solo hay 2
            ],
        )

    # Atomicidad: ni CAF-001 se descontó ni se insertó el pedido.
    assert tienda.contar_pedidos() == 5
    assert tienda.ver_producto("CAF-001")["stock"] == 18
    assert tienda.ver_producto("CAF-007")["stock"] == 2


def test_crear_pedido_respeta_limite_maximo_por_linea(tmp_path: Path) -> None:
    tienda = _nueva_tienda(tmp_path)

    with pytest.raises(ReglaNegocioError, match=str(CANTIDAD_MAXIMA_POR_LINEA)):
        tienda.crear_pedido(
            email="diego.navarro@ejemplo.test",
            lineas=[{"producto_id": "ACC-001", "cantidad": 11}],
        )

    # Tampoco debe poder evadirse dividiendo el mismo producto en dos líneas.
    with pytest.raises(ReglaNegocioError, match=str(CANTIDAD_MAXIMA_POR_LINEA)):
        tienda.crear_pedido(
            email="diego.navarro@ejemplo.test",
            lineas=[
                {"producto_id": "ACC-001", "cantidad": 6},
                {"producto_id": "ACC-001", "cantidad": 5},
            ],
        )
    assert tienda.ver_producto("ACC-001")["stock"] == 25


def test_descuentos_valido_caducado_e_inexistente(tmp_path: Path) -> None:
    tienda = _nueva_tienda(tmp_path, fecha=date(2026, 6, 1))

    pedido = tienda.crear_pedido(
        email="sofia.mendoza@ejemplo.test",
        lineas=[{"producto_id": "MET-001", "cantidad": 1}],
        codigo_descuento="bruma10",
    )
    assert pedido["codigo_descuento"] == "BRUMA10"
    assert pedido["subtotal_mxn"] == 540.0
    assert pedido["descuento_mxn"] == 54.0
    assert pedido["total_mxn"] == 486.0

    with pytest.raises(ReglaNegocioError, match="caducado"):
        tienda.crear_pedido(
            email="sofia.mendoza@ejemplo.test",
            lineas=[{"producto_id": "CAF-001", "cantidad": 1}],
            codigo_descuento="VERANO20",
        )

    with pytest.raises(ReglaNegocioError, match="no existe"):
        tienda.crear_pedido(
            email="sofia.mendoza@ejemplo.test",
            lineas=[{"producto_id": "CAF-001", "cantidad": 1}],
            codigo_descuento="INEXISTENTE",
        )

    assert tienda.ver_producto("CAF-001")["stock"] == 18


def test_cancelacion_devuelve_stock_y_bloquea_pedidos_enviados(tmp_path: Path) -> None:
    tienda = _nueva_tienda(tmp_path)

    cancelado_pend = tienda.cancelar_pedido("PED-1001", "Error de captura")
    assert cancelado_pend["estado"] == "cancelado"
    assert cancelado_pend["motivo_cancelacion"] == "Error de captura"
    assert tienda.ver_producto("CAF-001")["stock"] == 19
    assert tienda.ver_producto("ACC-001")["stock"] == 26

    cancelado_pag = tienda.cancelar_pedido("PED-1002", "Cambio de domicilio")
    assert cancelado_pag["estado"] == "cancelado"
    assert tienda.ver_producto("MET-002")["stock"] == 12
    assert tienda.ver_producto("CAF-002")["stock"] == 14

    for pedido_no_cancelable in ("PED-1003", "PED-1004", "PED-1005"):
        with pytest.raises(ReglaNegocioError):
            tienda.cancelar_pedido(pedido_no_cancelable, "Intento tardío")

    assert tienda.ver_pedido("PED-1003")["estado"] == "enviado"
    assert tienda.ver_producto("MOL-001")["stock"] == 6


def test_reiniciar_datos_restaura_estado_semilla(tmp_path: Path) -> None:
    tienda = _nueva_tienda(tmp_path)
    tienda.crear_pedido(
        email="ana.morales@ejemplo.test",
        lineas=[{"producto_id": "CAF-001", "cantidad": 2}],
    )
    assert tienda.contar_pedidos() == 6
    assert tienda.ver_producto("CAF-001")["stock"] == 16

    tienda.reiniciar_datos()
    assert tienda.contar_pedidos() == 5
    assert tienda.ver_producto("CAF-001")["stock"] == 18


def test_errores_recursos_inexistentes_y_validaciones(tmp_path: Path) -> None:
    tienda = _nueva_tienda(tmp_path)

    with pytest.raises(NoEncontradoError):
        tienda.ver_producto("NO-EXISTE")
    with pytest.raises(NoEncontradoError):
        tienda.ver_cliente("desconocido@ejemplo.test")
    with pytest.raises(NoEncontradoError):
        tienda.ver_pedido("PED-9999")
    with pytest.raises(NoEncontradoError):
        tienda.listar_pedidos_cliente("desconocido@ejemplo.test")
    with pytest.raises(ReglaNegocioError):
        tienda.cancelar_pedido("PED-1001", "   ")
    with pytest.raises(ReglaNegocioError):
        tienda.crear_pedido("ana.morales@ejemplo.test", [])
    with pytest.raises(ReglaNegocioError):
        tienda.crear_pedido(
            "ana.morales@ejemplo.test",
            [{"producto_id": "CAF-001", "cantidad": True}],
        )
