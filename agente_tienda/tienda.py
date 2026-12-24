# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/agente-tienda-mcp · gaap72-fp-8527cf8b98
"""Dominio y reglas de negocio de la tienda Café Bruma sobre SQLite."""

from __future__ import annotations

import sqlite3
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from .datos import (
    CLIENTES_SEMILLA,
    CODIGOS_DESCUENTO_SEMILLA,
    PEDIDOS_SEMILLA,
    PRODUCTOS_SEMILLA,
    RUTA_BD_POR_DEFECTO,
)

CANTIDAD_MAXIMA_POR_LINEA = 10
ESTADOS_CANCELABLES = ("pendiente", "pagado")
ESTADOS_VALIDOS = ("pendiente", "pagado", "enviado", "entregado", "cancelado")

ESQUEMA_SQL = """
CREATE TABLE IF NOT EXISTS productos (
    id TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    categoria TEXT NOT NULL,
    descripcion TEXT NOT NULL,
    precio_mxn REAL NOT NULL CHECK (precio_mxn >= 0),
    stock INTEGER NOT NULL CHECK (stock >= 0)
);

CREATE TABLE IF NOT EXISTS clientes (
    email TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    ciudad TEXT NOT NULL,
    creado_en TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS codigos_descuento (
    codigo TEXT PRIMARY KEY,
    porcentaje INTEGER NOT NULL CHECK (porcentaje > 0 AND porcentaje <= 100),
    activo INTEGER NOT NULL CHECK (activo IN (0, 1)),
    expira_en TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pedidos (
    id TEXT PRIMARY KEY,
    cliente_email TEXT NOT NULL REFERENCES clientes(email),
    estado TEXT NOT NULL CHECK (estado IN ('pendiente', 'pagado', 'enviado', 'entregado', 'cancelado')),
    subtotal_mxn REAL NOT NULL,
    codigo_descuento TEXT REFERENCES codigos_descuento(codigo),
    descuento_mxn REAL NOT NULL DEFAULT 0,
    total_mxn REAL NOT NULL,
    creado_en TEXT NOT NULL,
    actualizado_en TEXT NOT NULL,
    motivo_cancelacion TEXT
);

CREATE TABLE IF NOT EXISTS lineas_pedido (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pedido_id TEXT NOT NULL REFERENCES pedidos(id) ON DELETE CASCADE,
    producto_id TEXT NOT NULL REFERENCES productos(id),
    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
    precio_unitario_mxn REAL NOT NULL,
    subtotal_linea_mxn REAL NOT NULL
);
"""


class ErrorTienda(ValueError):
    """Error base de dominio para operaciones inválidas de la tienda."""


class NoEncontradoError(ErrorTienda):
    """Se lanza cuando no existe el recurso solicitado."""


class StockInsuficienteError(ErrorTienda):
    """Se lanza cuando el stock disponible no cubre la cantidad solicitada."""


class ReglaNegocioError(ErrorTienda):
    """Se lanza al incumplir una regla de negocio (descuento, límite, cancelación)."""


def _normalizar_texto(texto: str) -> str:
    """Elimina acentos y pasa a minúsculas para búsquedas tolerantes en español."""
    descompuesto = unicodedata.normalize("NFD", texto.strip().casefold())
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def _ahora_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _validar_texto_no_vacio(valor: Any, nombre_campo: str) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise ReglaNegocioError(f"El campo '{nombre_campo}' es obligatorio y no puede estar vacío.")
    return valor.strip()


class Tienda:
    """Capa de acceso a datos y reglas de negocio transaccionales en SQLite."""

    def __init__(
        self,
        ruta_bd: str | Path = RUTA_BD_POR_DEFECTO,
        *,
        fecha_actual: date | None = None,
    ) -> None:
        self.ruta_bd = Path(ruta_bd)
        self._fecha_actual = fecha_actual
        self.asegurar_inicializada()

    def _hoy(self) -> date:
        return self._fecha_actual or date.today()

    @contextmanager
    def _conectar(self) -> Iterator[sqlite3.Connection]:
        self.ruta_bd.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.ruta_bd, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            yield conn
        finally:
            conn.close()

    def asegurar_inicializada(self) -> None:
        """Crea el esquema y carga los datos semilla si la base está vacía."""
        with self._conectar() as conn:
            conn.executescript(ESQUEMA_SQL)
            total = conn.execute("SELECT COUNT(*) FROM productos").fetchone()[0]
            if total == 0:
                self._cargar_semilla(conn)

    def reiniciar_datos(self) -> None:
        """Restaura la base de datos exactamente al estado semilla inicial."""
        with self._conectar() as conn:
            conn.executescript(ESQUEMA_SQL)
            conn.execute("BEGIN IMMEDIATE")
            try:
                for tabla in (
                    "lineas_pedido",
                    "pedidos",
                    "codigos_descuento",
                    "clientes",
                    "productos",
                ):
                    conn.execute(f"DELETE FROM {tabla}")
                conn.execute("DELETE FROM sqlite_sequence WHERE name = 'lineas_pedido'")
                self._cargar_semilla(conn)
                conn.execute("COMMIT")
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    def _cargar_semilla(self, conn: sqlite3.Connection) -> None:
        iniciar_tx = not conn.in_transaction
        if iniciar_tx:
            conn.execute("BEGIN IMMEDIATE")
        try:
            conn.executemany(
                """
                INSERT INTO productos (id, nombre, categoria, descripcion, precio_mxn, stock)
                VALUES (:id, :nombre, :categoria, :descripcion, :precio_mxn, :stock)
                """,
                PRODUCTOS_SEMILLA,
            )
            conn.executemany(
                """
                INSERT INTO clientes (email, nombre, ciudad, creado_en)
                VALUES (:email, :nombre, :ciudad, :creado_en)
                """,
                CLIENTES_SEMILLA,
            )
            conn.executemany(
                """
                INSERT INTO codigos_descuento (codigo, porcentaje, activo, expira_en)
                VALUES (:codigo, :porcentaje, :activo, :expira_en)
                """,
                CODIGOS_DESCUENTO_SEMILLA,
            )
            for pedido in PEDIDOS_SEMILLA:
                conn.execute(
                    """
                    INSERT INTO pedidos (
                        id, cliente_email, estado, subtotal_mxn, codigo_descuento,
                        descuento_mxn, total_mxn, creado_en, actualizado_en, motivo_cancelacion
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pedido["id"],
                        pedido["cliente_email"],
                        pedido["estado"],
                        pedido["subtotal_mxn"],
                        pedido["codigo_descuento"],
                        pedido["descuento_mxn"],
                        pedido["total_mxn"],
                        pedido["creado_en"],
                        pedido["actualizado_en"],
                        pedido["motivo_cancelacion"],
                    ),
                )
                lineas: list[dict[str, Any]] = pedido["lineas"]  # type: ignore[assignment]
                for linea in lineas:
                    subtotal_linea = round(linea["cantidad"] * linea["precio_unitario_mxn"], 2)
                    conn.execute(
                        """
                        INSERT INTO lineas_pedido (
                            pedido_id, producto_id, cantidad, precio_unitario_mxn, subtotal_linea_mxn
                        )
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            pedido["id"],
                            linea["producto_id"],
                            linea["cantidad"],
                            linea["precio_unitario_mxn"],
                            subtotal_linea,
                        ),
                    )
            if iniciar_tx:
                conn.execute("COMMIT")
        except Exception:
            if iniciar_tx and conn.in_transaction:
                conn.execute("ROLLBACK")
            raise

    def buscar_productos(
        self,
        texto: str = "",
        solo_disponibles: bool = False,
    ) -> list[dict[str, Any]]:
        """Busca productos por nombre, categoría, descripción o identificador."""
        if not isinstance(texto, str):
            raise ReglaNegocioError("El parámetro 'texto' debe ser una cadena de texto.")
        if not isinstance(solo_disponibles, bool):
            raise ReglaNegocioError("El parámetro 'solo_disponibles' debe ser booleano.")

        consulta = "SELECT id, nombre, categoria, descripcion, precio_mxn, stock FROM productos"
        if solo_disponibles:
            consulta += " WHERE stock > 0"
        consulta += " ORDER BY id ASC"

        with self._conectar() as conn:
            filas = conn.execute(consulta).fetchall()

        termino = _normalizar_texto(texto)
        resultados: list[dict[str, Any]] = []
        for fila in filas:
            producto = self._fila_producto(fila)
            if not termino:
                resultados.append(producto)
                continue
            campos = " ".join(
                [
                    str(producto["id"]),
                    str(producto["nombre"]),
                    str(producto["categoria"]),
                    str(producto["descripcion"]),
                ]
            )
            if termino in _normalizar_texto(campos):
                resultados.append(producto)
        return resultados

    def ver_producto(self, producto_id: str) -> dict[str, Any]:
        """Devuelve el detalle completo de un producto por su identificador."""
        clave = _validar_texto_no_vacio(producto_id, "id").upper()
        with self._conectar() as conn:
            fila = conn.execute(
                "SELECT id, nombre, categoria, descripcion, precio_mxn, stock FROM productos WHERE id = ?",
                (clave,),
            ).fetchone()
        if fila is None:
            raise NoEncontradoError(f"No existe ningún producto con identificador '{clave}'.")
        return self._fila_producto(fila)

    def ver_cliente(self, email: str) -> dict[str, Any]:
        """Devuelve la ficha de un cliente registrado por su correo electrónico."""
        correo = _validar_texto_no_vacio(email, "email").lower()
        with self._conectar() as conn:
            fila = conn.execute(
                "SELECT email, nombre, ciudad, creado_en FROM clientes WHERE email = ?",
                (correo,),
            ).fetchone()
            if fila is None:
                raise NoEncontradoError(f"No existe ningún cliente registrado con el correo '{correo}'.")
            total_pedidos = conn.execute(
                "SELECT COUNT(*) FROM pedidos WHERE cliente_email = ?",
                (correo,),
            ).fetchone()[0]
        return {
            "email": fila["email"],
            "nombre": fila["nombre"],
            "ciudad": fila["ciudad"],
            "creado_en": fila["creado_en"],
            "total_pedidos": int(total_pedidos),
        }

    def crear_pedido(
        self,
        email: str,
        lineas: list[dict[str, Any]],
        codigo_descuento: str | None = None,
    ) -> dict[str, Any]:
        """Crea un pedido validando cliente, límites, stock y código de descuento en una transacción."""
        correo = _validar_texto_no_vacio(email, "email").lower()
        if not isinstance(lineas, list) or len(lineas) == 0:
            raise ReglaNegocioError("El pedido debe incluir al menos una línea de producto.")

        # Agrupamos productos repetidos para aplicar el límite por línea y stock de forma consistente.
        cantidades_por_producto: dict[str, int] = {}
        for indice, linea in enumerate(lineas, start=1):
            if not isinstance(linea, dict):
                raise ReglaNegocioError(f"La línea {indice} debe ser un objeto con 'producto_id' y 'cantidad'.")
            pid = _validar_texto_no_vacio(linea.get("producto_id"), f"lineas[{indice}].producto_id").upper()
            cantidad = linea.get("cantidad")
            if isinstance(cantidad, bool) or not isinstance(cantidad, int):
                raise ReglaNegocioError(f"La cantidad para '{pid}' debe ser un número entero.")
            if cantidad <= 0:
                raise ReglaNegocioError(f"La cantidad para '{pid}' debe ser mayor que cero.")
            nueva_cantidad = cantidades_por_producto.get(pid, 0) + cantidad
            if nueva_cantidad > CANTIDAD_MAXIMA_POR_LINEA:
                raise ReglaNegocioError(
                    f"La cantidad máxima por producto es {CANTIDAD_MAXIMA_POR_LINEA} unidades "
                    f"(solicitadas {nueva_cantidad} para '{pid}')."
                )
            cantidades_por_producto[pid] = nueva_cantidad

        codigo_normalizado: str | None = None
        if codigo_descuento is not None:
            if not isinstance(codigo_descuento, str):
                raise ReglaNegocioError("El código de descuento debe ser una cadena de texto.")
            if codigo_descuento.strip():
                codigo_normalizado = codigo_descuento.strip().upper()

        with self._conectar() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                cliente = conn.execute(
                    "SELECT email FROM clientes WHERE email = ?",
                    (correo,),
                ).fetchone()
                if cliente is None:
                    raise NoEncontradoError(
                        f"No existe ningún cliente registrado con el correo '{correo}'."
                    )

                detalles_lineas: list[dict[str, Any]] = []
                subtotal = 0.0
                for pid, cantidad in cantidades_por_producto.items():
                    prod = conn.execute(
                        "SELECT id, nombre, precio_mxn, stock FROM productos WHERE id = ?",
                        (pid,),
                    ).fetchone()
                    if prod is None:
                        raise NoEncontradoError(f"No existe ningún producto con identificador '{pid}'.")
                    stock_actual = int(prod["stock"])
                    if stock_actual < cantidad:
                        raise StockInsuficienteError(
                            f"Stock insuficiente para '{prod['nombre']}' ({pid}): "
                            f"solicitadas {cantidad}, disponibles {stock_actual}."
                        )
                    precio_unitario = float(prod["precio_mxn"])
                    subtotal_linea = round(precio_unitario * cantidad, 2)
                    subtotal = round(subtotal + subtotal_linea, 2)
                    detalles_lineas.append(
                        {
                            "producto_id": pid,
                            "nombre_producto": prod["nombre"],
                            "cantidad": cantidad,
                            "precio_unitario_mxn": precio_unitario,
                            "subtotal_linea_mxn": subtotal_linea,
                        }
                    )

                porcentaje_descuento = 0
                if codigo_normalizado is not None:
                    fila_desc = conn.execute(
                        "SELECT codigo, porcentaje, activo, expira_en FROM codigos_descuento WHERE codigo = ?",
                        (codigo_normalizado,),
                    ).fetchone()
                    if fila_desc is None:
                        raise ReglaNegocioError(
                            f"El código de descuento '{codigo_normalizado}' no existe."
                        )
                    if int(fila_desc["activo"]) != 1:
                        raise ReglaNegocioError(
                            f"El código de descuento '{codigo_normalizado}' no está activo."
                        )
                    fecha_exp = date.fromisoformat(fila_desc["expira_en"])
                    if fecha_exp < self._hoy():
                        raise ReglaNegocioError(
                            f"El código de descuento '{codigo_normalizado}' está caducado "
                            f"(expiró el {fila_desc['expira_en']})."
                        )
                    porcentaje_descuento = int(fila_desc["porcentaje"])

                descuento_mxn = round(subtotal * porcentaje_descuento / 100.0, 2)
                total_mxn = round(subtotal - descuento_mxn, 2)
                pedido_id = self._siguiente_id_pedido(conn)
                marca_tiempo = _ahora_iso()

                for item in detalles_lineas:
                    cursor = conn.execute(
                        "UPDATE productos SET stock = stock - ? WHERE id = ? AND stock >= ?",
                        (item["cantidad"], item["producto_id"], item["cantidad"]),
                    )
                    if cursor.rowcount != 1:
                        raise StockInsuficienteError(
                            f"No se pudo reservar stock para '{item['producto_id']}'."
                        )

                conn.execute(
                    """
                    INSERT INTO pedidos (
                        id, cliente_email, estado, subtotal_mxn, codigo_descuento,
                        descuento_mxn, total_mxn, creado_en, actualizado_en, motivo_cancelacion
                    )
                    VALUES (?, ?, 'pendiente', ?, ?, ?, ?, ?, ?, NULL)
                    """,
                    (
                        pedido_id,
                        correo,
                        subtotal,
                        codigo_normalizado,
                        descuento_mxn,
                        total_mxn,
                        marca_tiempo,
                        marca_tiempo,
                    ),
                )
                for item in detalles_lineas:
                    conn.execute(
                        """
                        INSERT INTO lineas_pedido (
                            pedido_id, producto_id, cantidad, precio_unitario_mxn, subtotal_linea_mxn
                        )
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            pedido_id,
                            item["producto_id"],
                            item["cantidad"],
                            item["precio_unitario_mxn"],
                            item["subtotal_linea_mxn"],
                        ),
                    )
                conn.execute("COMMIT")
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

        return self.ver_pedido(pedido_id)

    def ver_pedido(self, pedido_id: str) -> dict[str, Any]:
        """Devuelve el detalle de un pedido y sus líneas."""
        clave = _validar_texto_no_vacio(pedido_id, "id").upper()
        with self._conectar() as conn:
            fila = conn.execute(
                """
                SELECT id, cliente_email, estado, subtotal_mxn, codigo_descuento,
                       descuento_mxn, total_mxn, creado_en, actualizado_en, motivo_cancelacion
                FROM pedidos
                WHERE id = ?
                """,
                (clave,),
            ).fetchone()
            if fila is None:
                raise NoEncontradoError(f"No existe ningún pedido con identificador '{clave}'.")
            return self._construir_pedido(conn, fila)

    def cancelar_pedido(self, pedido_id: str, motivo: str) -> dict[str, Any]:
        """Cancela un pedido pendiente o pagado y devuelve el stock en una transacción."""
        clave = _validar_texto_no_vacio(pedido_id, "id").upper()
        motivo_limpio = _validar_texto_no_vacio(motivo, "motivo")

        with self._conectar() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                fila = conn.execute(
                    "SELECT id, estado FROM pedidos WHERE id = ?",
                    (clave,),
                ).fetchone()
                if fila is None:
                    raise NoEncontradoError(f"No existe ningún pedido con identificador '{clave}'.")

                estado_actual = str(fila["estado"])
                if estado_actual == "cancelado":
                    raise ReglaNegocioError(f"El pedido '{clave}' ya estaba cancelado.")
                if estado_actual not in ESTADOS_CANCELABLES:
                    raise ReglaNegocioError(
                        f"No se puede cancelar el pedido '{clave}' porque su estado es '{estado_actual}'. "
                        "Solo pueden cancelarse pedidos en estado pendiente o pagado."
                    )

                lineas = conn.execute(
                    "SELECT producto_id, cantidad FROM lineas_pedido WHERE pedido_id = ?",
                    (clave,),
                ).fetchall()
                for linea in lineas:
                    conn.execute(
                        "UPDATE productos SET stock = stock + ? WHERE id = ?",
                        (int(linea["cantidad"]), linea["producto_id"]),
                    )

                conn.execute(
                    """
                    UPDATE pedidos
                    SET estado = 'cancelado',
                        motivo_cancelacion = ?,
                        actualizado_en = ?
                    WHERE id = ?
                    """,
                    (motivo_limpio, _ahora_iso(), clave),
                )
                conn.execute("COMMIT")
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

        return self.ver_pedido(clave)

    def listar_pedidos_cliente(self, email: str) -> list[dict[str, Any]]:
        """Lista todos los pedidos de un cliente existente ordenados del más reciente al más antiguo."""
        correo = _validar_texto_no_vacio(email, "email").lower()
        with self._conectar() as conn:
            existe = conn.execute(
                "SELECT 1 FROM clientes WHERE email = ?",
                (correo,),
            ).fetchone()
            if existe is None:
                raise NoEncontradoError(
                    f"No existe ningún cliente registrado con el correo '{correo}'."
                )
            filas = conn.execute(
                """
                SELECT id, cliente_email, estado, subtotal_mxn, codigo_descuento,
                       descuento_mxn, total_mxn, creado_en, actualizado_en, motivo_cancelacion
                FROM pedidos
                WHERE cliente_email = ?
                ORDER BY creado_en DESC, id DESC
                """,
                (correo,),
            ).fetchall()
            return [self._construir_pedido(conn, fila) for fila in filas]

    def contar_pedidos(self) -> int:
        """Devuelve el número total de pedidos almacenados (útil en pruebas y evaluaciones)."""
        with self._conectar() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM pedidos").fetchone()[0])

    @staticmethod
    def _siguiente_id_pedido(conn: sqlite3.Connection) -> str:
        filas = conn.execute("SELECT id FROM pedidos").fetchall()
        maximo = 1000
        for fila in filas:
            pid = str(fila["id"])
            if pid.startswith("PED-"):
                parte = pid.removeprefix("PED-")
                if parte.isdigit():
                    maximo = max(maximo, int(parte))
        return f"PED-{maximo + 1}"

    @staticmethod
    def _fila_producto(fila: sqlite3.Row) -> dict[str, Any]:
        stock = int(fila["stock"])
        return {
            "id": fila["id"],
            "nombre": fila["nombre"],
            "categoria": fila["categoria"],
            "descripcion": fila["descripcion"],
            "precio_mxn": float(fila["precio_mxn"]),
            "stock": stock,
            "disponible": stock > 0,
        }

    @staticmethod
    def _construir_pedido(conn: sqlite3.Connection, fila: sqlite3.Row) -> dict[str, Any]:
        lineas_filas = conn.execute(
            """
            SELECT lp.producto_id, p.nombre AS nombre_producto, lp.cantidad,
                   lp.precio_unitario_mxn, lp.subtotal_linea_mxn
            FROM lineas_pedido lp
            JOIN productos p ON p.id = lp.producto_id
            WHERE lp.pedido_id = ?
            ORDER BY lp.id ASC
            """,
            (fila["id"],),
        ).fetchall()
        lineas = [
            {
                "producto_id": lf["producto_id"],
                "nombre_producto": lf["nombre_producto"],
                "cantidad": int(lf["cantidad"]),
                "precio_unitario_mxn": float(lf["precio_unitario_mxn"]),
                "subtotal_linea_mxn": float(lf["subtotal_linea_mxn"]),
            }
            for lf in lineas_filas
        ]
        return {
            "id": fila["id"],
            "cliente_email": fila["cliente_email"],
            "estado": fila["estado"],
            "subtotal_mxn": float(fila["subtotal_mxn"]),
            "codigo_descuento": fila["codigo_descuento"],
            "descuento_mxn": float(fila["descuento_mxn"]),
            "total_mxn": float(fila["total_mxn"]),
            "creado_en": fila["creado_en"],
            "actualizado_en": fila["actualizado_en"],
            "motivo_cancelacion": fila["motivo_cancelacion"],
            "lineas": lineas,
        }
