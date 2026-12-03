"""Presentación regional de tamaños. No debe usarse para cálculos ni para índices."""
from __future__ import annotations
from decimal import Decimal, ROUND_HALF_UP, localcontext
from typing import Any
from aplicacion.nucleo.modelos import decimal_valido


def formatear_tamano(valor: Any) -> str:
    """Como máximo dos decimales, coma y sin ceros sobrantes; desconocido = vacío."""
    numero = decimal_valido(valor)
    if numero is None:
        return ''
    with localcontext() as contexto_decimal:
        contexto_decimal.prec = max(60, len(numero.as_tuple().digits) + abs(numero.adjusted()) + 10)
        redondeado = numero.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    if not redondeado:
        return '0'
    texto = format(redondeado, 'f')
    return texto.rstrip('0').rstrip('.').replace('.', ',') if '.' in texto else texto
