"""Ordenación estable de todas las coincidencias antes de limitar. Los valores desconocidos quedan al final."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from aplicacion.configuracion import COLUMNAS_NUMERICAS
from aplicacion.nucleo.modelos import valor_resultado
from aplicacion.utilidades.fechas import interpretar_fecha_modificacion

def ordenar_y_limitar_resultados(filas, filtros, cancelacion=None):
    """Ordena todas las coincidencias antes de recortar; no modifica el CSV fuente"""
    columna = filtros.get("ordenar_por")
    resultado = filas
    if columna:
        def clave(fila):
            valor = valor_resultado(fila, columna, filtros.get("incluir_version_actual_en_historial", True))
            if columna in COLUMNAS_NUMERICAS:
                try:
                    numero = valor if isinstance(valor,Decimal) else Decimal(str(valor).strip().replace(",", "."))
                    return numero if numero.is_finite() else None
                except InvalidOperation:
                    return None
            if columna == "Modificado":
                fecha = interpretar_fecha_modificacion(valor)
                return fecha.timestamp() if fecha else None
            return str(valor or "").casefold()
        validas, desconocidas = [], []
        for fila in filas:
            if cancelacion is not None and cancelacion.is_set():
                return []
            valor = clave(fila)
            if valor is None:
                desconocidas.append(fila)
            else:
                validas.append((valor, fila))
        # sorted es estable: a igualdad de valor se conserva el orden del informe.
        resultado = [fila for _valor, fila in sorted(validas, key=lambda par: par[0],
                                                   reverse=filtros.get("descendente", True))] + desconocidas
    maximo = filtros.get("maximo_archivos")
    return resultado[:maximo] if maximo is not None else resultado

