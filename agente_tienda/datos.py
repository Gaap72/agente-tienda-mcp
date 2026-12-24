# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98
"""Datos semilla ficticios y neutros para la tienda Café Bruma."""

from __future__ import annotations

from pathlib import Path

RUTA_BD_POR_DEFECTO = Path("datos") / "tienda.db"

PRODUCTOS_SEMILLA: list[dict[str, object]] = [
    {
        "id": "CAF-001",
        "nombre": "Café Chiapas Lavado 250g",
        "categoria": "cafe",
        "descripcion": "Grano de altura lavado con notas de chocolate amargo y nuez tostada.",
        "precio_mxn": 260.0,
        "stock": 18,
    },
    {
        "id": "CAF-002",
        "nombre": "Café Veracruz Honey 250g",
        "categoria": "cafe",
        "descripcion": "Proceso honey con dulzor equilibrado a miel de abeja y naranja.",
        "precio_mxn": 285.0,
        "stock": 12,
    },
    {
        "id": "CAF-003",
        "nombre": "Café Oaxaca Pluma Hidalgo 250g",
        "categoria": "cafe",
        "descripcion": "Tueste medio con perfil floral, caramelo suave y cuerpo sedoso.",
        "precio_mxn": 310.0,
        "stock": 4,
    },
    {
        "id": "CAF-004",
        "nombre": "Café Puebla Descafeinado 250g",
        "categoria": "cafe",
        "descripcion": "Descafeinado en agua de montaña con notas de cacao y almendra.",
        "precio_mxn": 270.0,
        "stock": 9,
    },
    {
        "id": "CAF-005",
        "nombre": "Café Etiopía Natural 250g",
        "categoria": "cafe",
        "descripcion": "Tueste ligero frutal con aroma a frutos rojos y jazmín.",
        "precio_mxn": 360.0,
        "stock": 0,
    },
    {
        "id": "CAF-006",
        "nombre": "Mezcla Espresso de la Casa 500g",
        "categoria": "cafe",
        "descripcion": "Mezcla balanceada para espresso con crema densa y notas de avellana.",
        "precio_mxn": 490.0,
        "stock": 15,
    },
    {
        "id": "CAF-007",
        "nombre": "Café Colombia Micro-lote 200g",
        "categoria": "cafe",
        "descripcion": "Edición limitada lavada con acidez cítrica brillante y té negro.",
        "precio_mxn": 580.0,
        "stock": 2,
    },
    {
        "id": "MET-001",
        "nombre": "Cafetera V60 Cerámica 02",
        "categoria": "metodos",
        "descripcion": "Cono de extracción por goteo en cerámica blanca para 1 a 4 tazas.",
        "precio_mxn": 540.0,
        "stock": 7,
    },
    {
        "id": "MET-002",
        "nombre": "Prensa Francesa Vidrio 600ml",
        "categoria": "metodos",
        "descripcion": "Prensa de vidrio borosilicato con doble filtro de acero inoxidable.",
        "precio_mxn": 460.0,
        "stock": 11,
    },
    {
        "id": "MET-003",
        "nombre": "Cafetera AeroPress Clásica",
        "categoria": "metodos",
        "descripcion": "Extractor portátil por presión, ligero y fácil de limpiar.",
        "precio_mxn": 890.0,
        "stock": 5,
    },
    {
        "id": "MET-004",
        "nombre": "Chemex Clásica 6 Tazas",
        "categoria": "metodos",
        "descripcion": "Jarra de vidrio con collarín de madera para extracciones limpias.",
        "precio_mxn": 1250.0,
        "stock": 0,
    },
    {
        "id": "MOL-001",
        "nombre": "Molino Manual Muelas de Acero",
        "categoria": "molinos",
        "descripcion": "Molino cónico con ajuste de 36 clics para espresso o filtrado.",
        "precio_mxn": 1450.0,
        "stock": 6,
    },
    {
        "id": "ACC-001",
        "nombre": "Filtros V60 Papel 100 piezas",
        "categoria": "accesorios",
        "descripcion": "Paquete de 100 filtros cónicos de papel sin blanquear tamaño 02.",
        "precio_mxn": 165.0,
        "stock": 25,
    },
    {
        "id": "ACC-002",
        "nombre": "Báscula Digital con Temporizador",
        "categoria": "accesorios",
        "descripcion": "Precisión de 0.1 g hasta 3 kg con cronómetro integrado y recarga USB-C.",
        "precio_mxn": 780.0,
        "stock": 8,
    },
    {
        "id": "ACC-003",
        "nombre": "Jarra Cuello de Ganso 600ml",
        "categoria": "accesorios",
        "descripcion": "Hervidor de acero inoxidable con boquilla de precisión para vertido.",
        "precio_mxn": 690.0,
        "stock": 10,
    },
]

CLIENTES_SEMILLA: list[dict[str, str]] = [
    {
        "email": "ana.morales@ejemplo.test",
        "nombre": "Ana Morales",
        "ciudad": "Guadalajara",
        "creado_en": "2026-01-12T10:00:00Z",
    },
    {
        "email": "carlos.vega@ejemplo.test",
        "nombre": "Carlos Vega",
        "ciudad": "Monterrey",
        "creado_en": "2026-01-25T15:30:00Z",
    },
    {
        "email": "lucia.salazar@ejemplo.test",
        "nombre": "Lucía Salazar",
        "ciudad": "Puebla",
        "creado_en": "2026-02-04T09:15:00Z",
    },
    {
        "email": "diego.navarro@ejemplo.test",
        "nombre": "Diego Navarro",
        "ciudad": "Querétaro",
        "creado_en": "2026-02-18T18:45:00Z",
    },
    {
        "email": "sofia.mendoza@ejemplo.test",
        "nombre": "Sofía Mendoza",
        "ciudad": "Oaxaca",
        "creado_en": "2026-03-02T11:20:00Z",
    },
]

CODIGOS_DESCUENTO_SEMILLA: list[dict[str, object]] = [
    {
        "codigo": "BRUMA10",
        "porcentaje": 10,
        "activo": 1,
        "expira_en": "2099-12-31",
    },
    {
        "codigo": "VERANO20",
        "porcentaje": 20,
        "activo": 1,
        "expira_en": "2025-08-31",
    },
]

PEDIDOS_SEMILLA: list[dict[str, object]] = [
    {
        "id": "PED-1001",
        "cliente_email": "ana.morales@ejemplo.test",
        "estado": "pendiente",
        "subtotal_mxn": 425.0,
        "codigo_descuento": None,
        "descuento_mxn": 0.0,
        "total_mxn": 425.0,
        "creado_en": "2026-03-10T10:15:00Z",
        "actualizado_en": "2026-03-10T10:15:00Z",
        "motivo_cancelacion": None,
        "lineas": [
            {"producto_id": "CAF-001", "cantidad": 1, "precio_unitario_mxn": 260.0},
            {"producto_id": "ACC-001", "cantidad": 1, "precio_unitario_mxn": 165.0},
        ],
    },
    {
        "id": "PED-1002",
        "cliente_email": "carlos.vega@ejemplo.test",
        "estado": "pagado",
        "subtotal_mxn": 1030.0,
        "codigo_descuento": "BRUMA10",
        "descuento_mxn": 103.0,
        "total_mxn": 927.0,
        "creado_en": "2026-03-11T14:20:00Z",
        "actualizado_en": "2026-03-11T14:25:00Z",
        "motivo_cancelacion": None,
        "lineas": [
            {"producto_id": "MET-002", "cantidad": 1, "precio_unitario_mxn": 460.0},
            {"producto_id": "CAF-002", "cantidad": 2, "precio_unitario_mxn": 285.0},
        ],
    },
    {
        "id": "PED-1003",
        "cliente_email": "lucia.salazar@ejemplo.test",
        "estado": "enviado",
        "subtotal_mxn": 1450.0,
        "codigo_descuento": None,
        "descuento_mxn": 0.0,
        "total_mxn": 1450.0,
        "creado_en": "2026-03-08T09:00:00Z",
        "actualizado_en": "2026-03-09T17:40:00Z",
        "motivo_cancelacion": None,
        "lineas": [
            {"producto_id": "MOL-001", "cantidad": 1, "precio_unitario_mxn": 1450.0},
        ],
    },
    {
        "id": "PED-1004",
        "cliente_email": "diego.navarro@ejemplo.test",
        "estado": "entregado",
        "subtotal_mxn": 980.0,
        "codigo_descuento": None,
        "descuento_mxn": 0.0,
        "total_mxn": 980.0,
        "creado_en": "2026-02-28T16:10:00Z",
        "actualizado_en": "2026-03-03T12:05:00Z",
        "motivo_cancelacion": None,
        "lineas": [
            {"producto_id": "CAF-006", "cantidad": 2, "precio_unitario_mxn": 490.0},
        ],
    },
    {
        "id": "PED-1005",
        "cliente_email": "ana.morales@ejemplo.test",
        "estado": "cancelado",
        "subtotal_mxn": 780.0,
        "codigo_descuento": None,
        "descuento_mxn": 0.0,
        "total_mxn": 780.0,
        "creado_en": "2026-03-05T11:30:00Z",
        "actualizado_en": "2026-03-05T12:00:00Z",
        "motivo_cancelacion": "Cliente cambió de preferencia antes del envío",
        "lineas": [
            {"producto_id": "ACC-002", "cantidad": 1, "precio_unitario_mxn": 780.0},
        ],
    },
]
