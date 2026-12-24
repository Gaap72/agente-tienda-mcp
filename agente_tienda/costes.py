# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98
"""Cálculo de costes estimados por modelo según tarifas por millón de tokens (MTok)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TarifaModelo:
    """Tarifa en USD por millón de tokens de entrada y salida."""

    entrada_por_mtok: float
    salida_por_mtok: float
    nota: str = ""


TARIFAS_POR_MTOK: dict[str, TarifaModelo] = {
    "claude-opus-5-6": TarifaModelo(entrada_por_mtok=4.0, salida_por_mtok=20.0),
    "claude-sonnet-5-6": TarifaModelo(entrada_por_mtok=2.0, salida_por_mtok=10.0),
    "claude-haiku-5-5": TarifaModelo(
        entrada_por_mtok=0.10,
        salida_por_mtok=0.50,
        nota="Tarifa válida hasta 100k tokens de prompt.",
    ),
}


def obtener_tarifa(modelo: str) -> TarifaModelo | None:
    """Busca la tarifa del modelo por coincidencia exacta o prefijo de familia."""
    clave = modelo.strip().lower()
    if clave in TARIFAS_POR_MTOK:
        return TARIFAS_POR_MTOK[clave]
    for nombre_base, tarifa in TARIFAS_POR_MTOK.items():
        if clave.startswith(f"{nombre_base}-"):
            return tarifa
    return None


def calcular_coste_usd(
    modelo: str,
    tokens_entrada: int,
    tokens_salida: int,
) -> float | None:
    """Calcula el coste estimado en USD para un uso de tokens dado."""
    if tokens_entrada < 0 or tokens_salida < 0:
        raise ValueError("Los conteos de tokens no pueden ser negativos.")
    tarifa = obtener_tarifa(modelo)
    if tarifa is None:
        return None
    coste = (
        (tokens_entrada / 1_000_000.0) * tarifa.entrada_por_mtok
        + (tokens_salida / 1_000_000.0) * tarifa.salida_por_mtok
    )
    return round(coste, 8)
