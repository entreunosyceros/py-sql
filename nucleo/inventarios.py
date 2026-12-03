"""Inventarios ya validados, solo en memoria y de solo lectura.

Este tipo no se deserializa de CSV/JSON: solo lo construyen los lectores y servicios después de validar. Impide que la vista altere registros reutilizados
"""
from types import MappingProxyType


class InventarioNormalizado(tuple):
    """Secuencia inmutable de registros canónicos; los filtros comparten referencias"""
    def __new__(cls, *argumentos):
        raise TypeError('El inventario solo se crea después de validar sus registros.')

    @classmethod
    def desde_filas_validadas(cls, filas):
        """Toma propiedad de diccionarios privados recién validados, sin recalcular.

        No pasar aquí diccionarios externos pendientes de validación ni conservar eferencias a sus registros. Los servicios públicos los normalizan
        """
        return tuple.__new__(cls,(fila if isinstance(fila,MappingProxyType) else MappingProxyType(fila) for fila in filas))


def registro_validado(fila):
    """Identifica exclusivamente registros de solo lectura creados internamente"""
    return isinstance(fila, MappingProxyType)


class ResultadosPreparados(list):
    """Filas de una respuesta interna con sus acumulados, sin cambiar su mensaje.

    Conserva el contrato de lista y las posiciones de la cola existente. Solo agrupa referencias a registros. no duplica el inventario ni se persiste
    """
    def __init__(self, filas, estadisticas):
        super().__init__(filas)
        self.estadisticas = estadisticas
