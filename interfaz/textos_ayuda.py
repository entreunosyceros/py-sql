"""Textos informativos compartidos por cabeceras, filtros y documentación

Este módulo no calcula tamaños ni interpreta versiones o datos de la caché.
"""
from datetime import datetime

ORIGEN_DATOS = ('Origen: datos recuperados de SharePoint o de la instantánea CSV local, '
                'según el origen elegido. La caché es un inventario histórico (propio o importado) de su fecha original; no autentica al usuario ni concede acceso.')
VALOR_DESCONOCIDO = 'Una celda vacía representa un valor desconocido, no un valor igual a cero.'
PRECISION_TAMANOS = ('1 MB equivale a 1.048.576 bytes.\n'
    'Los cálculos, filtros y ordenaciones usan los valores originales antes de redondear.\n'
    'Presentación: máximo dos decimales, sin ceros decimales innecesarios.')
FORMULA_VERSIONES = 'Número de versiones totales = Número de versiones anteriores + 1'
FORMULA_HISTORIAL = ('Tamaño historial completo = Tamaño actual\n'
                     '    + Suma del tamaño de todas las versiones anteriores')
FORMULA_TOTAL = 'Tamaño total = Tamaño historial completo'
FORMULA_DIFERENCIA = 'Diferencia Total = Tamaño del historial completo − Tamaño actual'


def _ayuda_dato(texto, tamano=False):
    """Añade una sola definición de origen, desconocidos y precisión visual."""
    return texto+'\n\n'+ORIGEN_DATOS+'\n'+(PRECISION_TAMANOS+'\n' if tamano else '')+VALOR_DESCONOCIDO


AYUDAS_CABECERAS = {
    '_accion': ('Acciones sobre el archivo: archivo completo, rango de versiones anteriores '
        'que puede abarcar todas las anteriores conservando la actual. Se comprueban datos actuales en '
        'SharePoint y se solicita confirmación; seleccionar una fila no ejecuta operaciones. '
        'Disponibles con resultados remotos o locales solo tras verificar la conexión propia al mismo sitio y biblioteca. Los metadatos importados son informativos; se comprueban identidad y permisos actuales en SharePoint.'),
    'Nombre': _ayuda_dato('Nombre del archivo almacenado en SharePoint, incluida su extensión.\n'
        'Pulsa para ordenar alfabéticamente; otro clic invierte el orden.'),
    'NumVersiones': _ayuda_dato('Número total de versiones del archivo, incluida la versión actual.\n\n'
        +FORMULA_VERSIONES+'\nEjemplo: 19 anteriores + 1 actual = 20 versiones totales.\n'
        'La actual se verifica y cuenta exactamente una vez. Pulsa para ordenar por cantidad.'),
    'TamanoActualMB': _ayuda_dato('Espacio ocupado exclusivamente por la versión actual del archivo.\n'
        'No incluye el tamaño de las versiones anteriores. Pulsa para ordenar por tamaño actual.',True),
    'TamanoVersionesMB': _ayuda_dato('Espacio del conjunto completo de versiones, incluida la actual.\n\n'
        +FORMULA_HISTORIAL+'\nEjemplo: 1024 MB + 19456 MB = 20480 MB.\n'
        'La versión actual se cuenta una sola vez. Pulsa para ordenar por historial completo.',True),
    'TamanoTotalMB': _ayuda_dato('Espacio total ocupado por el archivo y todas sus versiones.\n\n'
        +FORMULA_TOTAL+'\nEjemplo: historial completo 20480 MB = total 20480 MB.\n'
        'Columna conservada por compatibilidad: no vuelve a sumar el tamaño de la actual. '
        'Pulsa para ordenar por tamaño total.',True),
    'DiferenciaTotal': _ayuda_dato('Espacio ocupado exclusivamente por las versiones anteriores.\n\n'
        +FORMULA_DIFERENCIA+'\nEjemplo: 20480 MB − 1024 MB = 19456 MB.\n'
        'Permite localizar historiales pesados y estimar el espacio potencialmente recuperable. '
        'La liberación efectiva depende de las políticas de retención y de la papelera de SharePoint.\n'
        'El resultado nunca debe ser negativo: una inconsistencia se informa, sin valor absoluto '
        'ni sustitución por cero. Pulsa para ordenar por esta diferencia.',True),
    'Modificado': _ayuda_dato('Fecha y hora de la última modificación registrada para el archivo.\n'
        'Se presenta en la zona horaria local configurada en el equipo. Las fechas con zona '
        'se convierten a ella; las fechas sin zona se interpretan como locales. '
        'Pulsa para ordenar por fecha; los desconocidos quedan al final.'),
    'Ruta': _ayuda_dato('Ruta del archivo dentro de SharePoint.\n'
        'Copiar enlace y Abrir en navegador construyen la dirección completa con la URL del sitio. '
        'Pulsa para ordenar por ruta.'),
}

AYUDAS_FILTROS = {
    'historial_min': ('Historial completo mínimo (MB): actual más todas las anteriores, sin duplicar la actual.\n'
        +FORMULA_HISTORIAL+'\nEjemplo: 1024 MB + 19456 MB = 20480 MB.\n'
        'Límite inclusivo y no negativo; vacío o 0 desactivan este mínimo, incluso para tamaños desconocidos. No se convierten los desconocidos en cero.\n'
        +PRECISION_TAMANOS+'\nUn tamaño desconocido no cumple un filtro numérico activo.'),
    'versiones_min': ('Número mínimo de versiones totales, incluida la actual.\n'+FORMULA_VERSIONES+
        '\nEjemplo: 19 anteriores + 1 actual = 20 totales. Límite inclusivo: entero desde 0. '
        'Un archivo existente tiene al menos una versión total. Vacío: sin mínimo.'),
    'versiones_max': ('Número máximo de versiones totales, incluida la actual.\n'+FORMULA_VERSIONES+
        '\nEjemplo: máximo 1 selecciona archivos sin versiones anteriores. Límite inclusivo: entero '
        'desde 0, igual o mayor que el mínimo si se indica. Vacío: sin máximo.'),
    'diferencia_min': ('Diferencia mínima (MB): espacio exclusivo de versiones anteriores.\n'
        +FORMULA_DIFERENCIA+'\nEjemplo: 20480 MB − 1024 MB = 19456 MB.\n'
        'Límite inclusivo, admite punto o coma y no admite negativos. Vacío: sin mínimo.\n'
        +PRECISION_TAMANOS+'\nUn valor desconocido no cumple un filtro numérico activo.'),
    'diferencia_max': ('Diferencia máxima (MB): espacio exclusivo de versiones anteriores.\n'
        +FORMULA_DIFERENCIA+'\nEjemplo: máximo 0 selecciona diferencia cero.\n'
        'Límite inclusivo, admite punto o coma y no admite negativos; debe ser igual o mayor '
        'que el mínimo si se indica. Vacío: sin máximo.\n'+PRECISION_TAMANOS+
        '\nUn valor desconocido no cumple un filtro numérico activo.'),
}


def obtener_ayudas_cabeceras(incluir_version_actual=True):
    """Describe la configuración local real sin cambiar el formato de las fechas"""
    textos=dict(AYUDAS_CABECERAS)
    
    if not incluir_version_actual:
        
        textos['TamanoVersionesMB'] = ('Espacio exclusivo de las versiones anteriores.\nTamaño historial anterior = tamaño total − tamaño actual.\nEjemplo: 600 MB − 500 MB = 100 MB. Puede ser inferior al tamaño actual o cero.\n'+PRECISION_TAMANOS+'\nUna celda vacía indica valor desconocido. Pulsa para ordenar por historial anterior.')
    
    textos['DiferenciaTotal'] += '\nIndependientemente de la preferencia: Diferencia Total = tamaño total − tamaño actual.'
    local=datetime.now().astimezone()
    desfase=local.strftime('%z')
    
    if len(desfase)==5:desfase=desfase[:3]+':'+desfase[3:]
    
    textos['Modificado']+='\nConfiguración local actual: '+str(local.tzname())+' (UTC'+desfase+'). '
    textos['Modificado']+='El desfase puede variar con la fecha por los cambios estacionales.'
    
    return textos


def documentacion_ayudas_resultados():
    """La ayuda integrada reutiliza literalmente los textos de la interfa"""
    titulos={'_accion':'Acciones de papelera','Nombre':'Nombre del archivo','NumVersiones':'Número de versiones totales',
        'TamanoActualMB':'Tamaño actual (MB)','TamanoVersionesMB':'Tamaño historial completo (MB)',
        'TamanoTotalMB':'Tamaño total (MB)','DiferenciaTotal':'Diferencia Total (MB)',
        'Modificado':'Fecha de modificación','Ruta':'Ruta SharePoint'}
    
    partes=['\n\nAYUDAS DE LAS CABECERAS DE RESULTADOS\n']
    
    for clave,texto in obtener_ayudas_cabeceras().items():partes.append(titulos[clave].upper()+'\n'+texto)
    
    partes.append('AYUDA DE LOS FILTROS DE TAMAÑOS Y VERSIONES')
    partes.extend(AYUDAS_FILTROS.values())
    
    return '\n\n'.join(partes)


def ayuda_filtro_historial(incluir_version_actual=True):
    """Definicion del mínimo oherente con la preferencia. sin cambiar el modelo"""
    if incluir_version_actual:
        
        return AYUDAS_FILTROS['historial_min']
    
    return ('Historial anterior mínimo (MB): espacio exclusivo de las versiones anteriores.\n'
            'Historial anterior = tamaño total − tamaño actual.\n'
            'Ejemplo: 600 MB − 500 MB = 100 MB. Puede ser cero o menor que el tamaño actual.\n'
            'Límite inclusivo no negativo; vacío o cero desactivan el filtro.\n'+PRECISION_TAMANOS+'\n'+VALOR_DESCONOCIDO)
