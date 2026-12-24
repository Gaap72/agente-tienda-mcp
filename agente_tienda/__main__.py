# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98
"""Permite ejecutar el paquete con `python -m agente_tienda`."""

from __future__ import annotations

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
