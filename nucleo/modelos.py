"""Modelo numérico canónico compartido por índices, filtros y exportaciones.

Los bytes originales son enteros; los MB son Decimal sin redondeo de presentación.
Los informes antiguos conservan solamente la precisión que realmente contienen.
"""
from __future__ import annotations
from aplicacion.nucleo.inventarios import registro_validado
from decimal import Decimal, InvalidOperation, localcontext
from typing import Any, Dict, Optional

VERSION_MODELO_DATOS = 2
CAMPOS_DIAGNOSTICO = tuple(k+'InformeOriginal' for k in ('NumVersiones','NumVersionesAnteriores','TamanoAnterioresBytes','TamanoAnterioresMB','TamanoVersionesMB','TamanoVersionesBytes','TamanoTotalMB','TamanoTotalBytes')) + ('AdvertenciaModelo',)
BYTES_MB = 1048576
MAX_DIGITOS_NUMERICOS = 1000  # Límite superior a cualquier tamaño de SharePoint
CAMPOS_BYTES = {'TamanoActualMB': 'TamanoActualBytes', 'TamanoVersionesMB': 'TamanoVersionesBytes', 'TamanoTotalMB': 'TamanoTotalBytes'}


def decimal_valido(valor: Any) -> Optional[Decimal]:
    """Convierte un número decimal invariante o español. vacío/NaN no es cero"""
    if valor is None or isinstance(valor, bool):
        
        return None
    
    try:
        
        if isinstance(valor,Decimal):
            
            numero = valor
        
        elif isinstance(valor,int):
            
            numero = Decimal(valor)
        
        else:
            
            texto = str(valor).strip()
            
            if not texto:
                
                return None
            
            numero = Decimal(texto.replace(',', '.'))
        
        if not numero.is_finite():
            
            return None
        
        representacion = numero.as_tuple()
        
        if (len(representacion.digits) > MAX_DIGITOS_NUMERICOS or abs(representacion.exponent) > MAX_DIGITOS_NUMERICOS or abs(numero.adjusted()) > MAX_DIGITOS_NUMERICOS):
            
            return None
        
        return numero
    
    except (InvalidOperation, ValueError):
        
        return None


def bytes_a_mb(valor: int) -> Decimal:
    """Conversión exacta de enteros a MB, incluso para tamaños grandes."""
    with localcontext() as contexto_decimal:
        contexto_decimal.prec = max(60, len(str(abs(valor))) + 30)
        return Decimal(valor) / Decimal(BYTES_MB)


def diferencia_total(fila: Dict[str, Any]) -> Optional[Decimal]:
    """Historial completo − actual, antes de redondear; rechaza inconsistencias."""
    valores = []
    for clave in ('TamanoVersionesMB', 'TamanoActualMB'):
        bruto = decimal_valido(fila.get(CAMPOS_BYTES[clave]))
        valores.append(bytes_a_mb(int(bruto)) if bruto is not None and bruto >= 0 and bruto == bruto.to_integral_value()
                       else decimal_valido(fila.get(clave)))
    return _diferencia_validada(*valores)


def _diferencia_validada(historial, actual):
    """Resta exacta compartida; el normalizador ya convirtió sus bytes a MB."""
    if historial is None or actual is None:
        return None
    with localcontext() as contexto_decimal:
        contexto_decimal.prec = max(60, len(historial.as_tuple().digits) + abs(historial.as_tuple().exponent) + 30,
                                    len(actual.as_tuple().digits) + abs(actual.as_tuple().exponent) + 30)
        diferencia = historial - actual
    if actual < 0 or historial < 0 or diferencia < 0:
        raise ValueError('Datos incoherentes: el historial completo no puede ser menor que el tamaño actual. No se corrige con valor absoluto ni con cero; repite la consulta a SharePoint.')
    return diferencia


def normalizar_fila(fila: Dict[str, Any]) -> Dict[str, Any]:
    """Modelo 2: historial completo incluye actual; total es ese mismo espacio.

    Los contratos internos usan el modelo actual. El lector marca explícitamente
    informes antiguos como modelo 0: no interpreta sus recuentos ni su historial.
    """
    salida = dict(fila)
    for campo in ('Nombre', 'Ruta', 'Modificado', 'FileId', 'DatosPendientes', 'VersionActual'):
        salida[campo] = '' if salida.get(campo) is None else str(salida.get(campo, ''))
    modelo = decimal_valido(salida.get('VersionModeloDatos', VERSION_MODELO_DATOS))
    salida['VersionModeloDatos'] = int(modelo) if modelo is not None and modelo == modelo.to_integral_value() else 0
    if salida['VersionModeloDatos'] != VERSION_MODELO_DATOS:
        for clave in ('NumVersiones', 'NumVersionesAnteriores', 'TamanoAnterioresBytes', 'TamanoAnterioresMB', 'TamanoVersionesMB', 'TamanoVersionesBytes', 'TamanoTotalMB', 'TamanoTotalBytes'):
            if salida.get(clave) is not None:
                salida.setdefault(clave + 'InformeOriginal', salida[clave])
            salida[clave] = None
        salida['NumVersionesAnteriores'] = None
        salida['DatosPendientes'] = 'Sí'
        salida['AdvertenciaModelo'] = 'Informe antiguo sin semántica verificable de versiones. Repite la consulta a SharePoint; no se suman versiones ni se reinterpretan tamaños.'
    for mb, campo in CAMPOS_BYTES.items():
        numero_mb = decimal_valido(salida.get(mb))
        numero_bytes = decimal_valido(salida.get(campo))
        if numero_mb is not None and numero_mb < 0 or numero_bytes is not None and (numero_bytes < 0 or numero_bytes != numero_bytes.to_integral_value()):
            raise ValueError('Tamaño no válido: los MB no pueden ser negativos y los bytes deben ser enteros no negativos.')
        bruto = numero_bytes
        if bruto is not None and bruto >= 0 and bruto == bruto.to_integral_value():
            salida[campo] = int(bruto)
            salida[mb] = bytes_a_mb(int(bruto))
        else:
            salida[campo] = None
            salida[mb] = decimal_valido(salida.get(mb))
    versiones = decimal_valido(salida.get('NumVersiones'))
    if versiones is not None and versiones == versiones.to_integral_value() and versiones < 1 and salida['VersionModeloDatos'] == VERSION_MODELO_DATOS:
        raise ValueError('Un archivo existente debe tener al menos una versión total: la actual.')
    salida['NumVersiones'] = int(versiones) if versiones is not None and versiones >= 1 and versiones == versiones.to_integral_value() else None
    anteriores = decimal_valido(salida.get('NumVersionesAnteriores'))
    if salida['VersionModeloDatos'] == VERSION_MODELO_DATOS and salida['NumVersiones'] is not None:
        esperado = salida['NumVersiones'] - 1
        if anteriores is not None and anteriores != esperado:
            raise ValueError('Recuento incoherente: versiones totales debe incluir exactamente una versión actual.')
        salida['NumVersionesAnteriores'] = esperado
    else:
        salida['NumVersionesAnteriores'] = None
    salida['DiferenciaTotal'] = _diferencia_validada(salida.get('TamanoVersionesMB'),salida.get('TamanoActualMB'))
    if salida['NumVersiones'] == 1 and salida['DiferenciaTotal'] is not None and salida['DiferenciaTotal'] != 0:
        raise ValueError('Archivo con una única versión: historial completo debe coincidir con actual y la diferencia debe ser cero.')
    historial, total = salida.get('TamanoVersionesMB'), salida.get('TamanoTotalMB')
    if historial is not None and total is not None and historial != total:
        raise ValueError('Tamaños incoherentes: total e historial completo deben coincidir, sin sumar otra vez la versión actual.')
    historial_bytes, actual_bytes = salida.get('TamanoVersionesBytes'), salida.get('TamanoActualBytes')
    salida['TamanoAnterioresBytes'] = (historial_bytes - actual_bytes
        if historial_bytes is not None and actual_bytes is not None else None)
    salida['TamanoAnterioresMB'] = salida['DiferenciaTotal']
    return salida


def invalidar_versiones(fila: Dict[str, Any]) -> Dict[str, Any]:
    """Marca un archivo como pendiente tras reciclar una versión; conserva el actual."""
    copia = dict(fila)
    for clave in ('NumVersiones', 'NumVersionesAnteriores', 'TamanoAnterioresBytes', 'TamanoAnterioresMB', 'TamanoVersionesMB', 'TamanoTotalMB', 'TamanoVersionesBytes', 'TamanoTotalBytes', 'DiferenciaTotal'):
        copia[clave] = None
    copia['DatosPendientes'] = 'Sí'
    return copia


def sumar_tamanos(valores: Any) -> Optional[Decimal]:
    """Suma exacta para acumulados; una entrada desconocida hace desconocido el total."""
    numeros = [decimal_valido(v) for v in valores]
    if any(v is None for v in numeros):
        return None
    with localcontext() as contexto_decimal:
        contexto_decimal.prec = max([60] + [len(v.as_tuple().digits) + abs(v.adjusted()) + abs(v.as_tuple().exponent) + 30 for v in numeros])
        return sum(numeros, Decimal(0))


def tamano_historial(fila, incluir_version_actual=True):
    """Selecciona MB exactos sin modificar el modelo ni su historial completo.

    La preferencia afecta a la interpretación del historial en vista, filtros y
    CSV público. Total y diferencia conservan siempre sus definiciones originales.
    """
    if registro_validado(fila):
        return fila.get('TamanoVersionesMB' if incluir_version_actual else 'TamanoAnterioresMB')
    if not incluir_version_actual:
        return diferencia_total(fila)
    bruto = decimal_valido(fila.get('TamanoVersionesBytes'))
    if bruto is not None and bruto >= 0 and bruto == bruto.to_integral_value():
        return bytes_a_mb(int(bruto))
    return decimal_valido(fila.get('TamanoVersionesMB'))


def valor_resultado(fila, columna, incluir_version_actual=True):
    """Acceso común para presentar, filtrar y ordenar sin alterar datos originales."""
    return tamano_historial(fila, incluir_version_actual) if columna == 'TamanoVersionesMB' else fila.get(columna)


def estadisticas_historial(filas,incluir_version_actual=True):
    """Acumulado exacto para calcular en trabajadores antes de publicar una vista."""
    return {'total_historial':sumar_tamanos(tamano_historial(f,incluir_version_actual) for f in filas)}
