"""Selección inclusiva por secuencia de versiones. NUNCA por coma flotante"""
import re
from copy import deepcopy


def ordenar_versiones(versiones):
    """Las etiquetas mayores/menores se comparan como tuplas de enteros"""
    vistas = set()
    etiquetas = set()
    
    for version in versiones:
        
        etiqueta = version.get('Etiqueta', '')
        identificador = version.get('VersionId')
        
        if (not isinstance(etiqueta, str) or not re.fullmatch(r'\d+\.\d+', etiqueta) or type(identificador) is not int or identificador <= 0 or identificador in vistas or
                etiqueta in etiquetas or version.get('EsActual') is not False):

            raise ValueError('Historial con etiquetas, identificadores duplicados o versiones actuales no seleccionables.')
        
        vistas.add(identificador)
        etiquetas.add(etiqueta)
    
    return sorted(deepcopy(versiones), key=lambda v: tuple(int(n) for n in v['Etiqueta'].split('.')))


def seleccionar_rango(entrada, desde, hasta):
    """Devuelve solo IDs reales dentro de ambos límites"""
    versiones = ordenar_versiones(entrada['Versiones'])
    etiquetas = [v['Etiqueta'] for v in versiones]
    
    if desde not in etiquetas or hasta not in etiquetas:
        
        raise ValueError('Selecciona ambos límites entre las versiones anteriores existentes.')
    
    inicio, fin = etiquetas.index(desde), etiquetas.index(hasta)
    
    if inicio > fin:
        
        raise ValueError('El límite inicial no puede ser posterior al final.')
    
    seleccion = deepcopy(entrada)
    seleccion['Versiones'] = versiones[inicio:fin + 1]
    seleccion['Rango'] = [desde, hasta]
    
    return seleccion


def resumen_seleccion(entrada):
    """Cálculos exactos sobre bytes vivos, sin modificar el estado del archivo"""
    estado = entrada['EstadoActual']
    tamanos = [v.get('Bytes') for v in entrada['Versiones']]
    recuperable = sum(tamanos) if all(type(t) is int and t >= 0 for t in tamanos) else None
    completo, actual = estado.get('TamanoVersionesBytes'), estado.get('TamanoActualBytes')
    posterior = completo - recuperable if completo is not None and recuperable is not None else None
    diferencia = posterior - actual if posterior is not None and actual is not None else None
    
    if any(n is not None and n < 0 for n in (posterior, diferencia)):
        
        raise ValueError('Los tamaños del historial son incoherentes.')
    
    return {'seleccionadas': len(tamanos), 'conservadas': estado['NumVersiones'] - len(tamanos),
            'recuperable': recuperable, 'historial_posterior': posterior, 'diferencia_posterior': diferencia}
