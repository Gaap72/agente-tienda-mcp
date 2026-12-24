# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98
"""Pruebas de las 7 herramientas compartidas (casos válidos e inválidos)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from agente_tienda.herramientas import HerramientasTienda
from agente_tienda.tienda import (
    NoEncontradoError,
    ReglaNegocioError,
    StockInsuficienteError,
    Tienda,
)


def _crear_herramientas(tmp_path: Path) -> HerramientasTienda:
    return HerramientasTienda(
        Tienda(tmp_path / "herramientas.db", fecha_actual=date(2026, 6, 1))
    )


def test_todas_las_herramientas_casos_validos(tmp_path: Path) -> None:
    h = _crear_herramientas(tmp_path)

    busqueda = json.loads(h.buscar_productos("molino", solo_disponibles=True))
    assert busqueda["total"] == 1
    assert busqueda["productos"][0]["id"] == "MOL-001"

    producto = json.loads(h.ver_producto("MOL-001"))
    assert producto["precio_mxn"] == 1450.0

    cliente = json.loads(h.ver_cliente("ana.morales@ejemplo.test"))
    assert cliente["nombre"] == "Ana Morales"
    assert cliente["total_pedidos"] == 2

    creado = json.loads(
        h.crear_pedido(
            email="ana.morales@ejemplo.test",
            lineas=[{"producto_id": "CAF-002", "cantidad": 2}],
            codigo_descuento="BRUMA10",
        )
    )
    assert creado["id"] == "PED-1006"
    assert creado["total_mxn"] == 513.0

    consultado = json.loads(h.ver_pedido("PED-1006"))
    assert consultado["estado"] == "pendiente"

    cancelado = json.loads(h.cancelar_pedido("PED-1006", "Prueba de herramienta"))
    assert cancelado["estado"] == "cancelado"

    historial = json.loads(h.listar_pedidos_cliente("ana.morales@ejemplo.test"))
    assert historial["total"] == 3
    ids = {p["id"] for p in historial["pedidos"]}
    assert {"PED-1001", "PED-1005", "PED-1006"} == ids


def test_herramientas_casos_invalidos_lanzan_excepciones_claras(tmp_path: Path) -> None:
    h = _crear_herramientas(tmp_path)

    with pytest.raises(NoEncontradoError):
        h.ver_producto("XXX-999")
    with pytest.raises(NoEncontradoError):
        h.ver_cliente("nadie@ejemplo.test")
    with pytest.raises(StockInsuficienteError):
        h.crear_pedido(
            email="ana.morales@ejemplo.test",
            lineas=[{"producto_id": "CAF-005", "cantidad": 1}],
        )
    with pytest.raises(NoEncontradoError):
        h.ver_pedido("PED-0000")
    with pytest.raises(ReglaNegocioError):
        h.cancelar_pedido("PED-1003", "Ya enviado")
    with pytest.raises(NoEncontradoError):
        h.listar_pedidos_cliente("nadie@ejemplo.test")
    with pytest.raises(ReglaNegocioError, match="desconocida"):
        h.ejecutar("herramienta_inexistente", {})
    with pytest.raises(ReglaNegocioError, match="Argumentos inválidos"):
        h.ejecutar("ver_producto", {"parametro_erroneo": "CAF-001"})


def test_ejecutar_no_oculta_type_error_interno(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    h = _crear_herramientas(tmp_path)

    def fallo_interno(_producto_id: str) -> dict[str, object]:
        raise TypeError("fallo interno inesperado")

    monkeypatch.setattr(h.tienda, "ver_producto", fallo_interno)
    with pytest.raises(TypeError, match="fallo interno inesperado"):
        h.ejecutar("ver_producto", {"id": "CAF-001"})
