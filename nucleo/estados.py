"""Estados explícitos y permisos de operación

Los datos guardados no verifican una conexión. Una comprobación verificada es uncontexto verificado respaldado por una sesión PowerShell persistente en memoria
La caché se consulta independientemente de esa sesión remota
"""
from enum import Enum


class EstadoAplicacion(Enum):
    
    DESCONECTADO = 'Desconectado'
    CONECTANDO = 'Conectando'
    CONEXION_VERIFICADA = 'Conexión verificada'
    BUSCANDO = 'Buscando'
    PROCESANDO = 'Procesando resultados'
    EXPORTANDO = 'Exportando'
    CANCELANDO = 'Cancelando'
    DESCONECTANDO = 'Desconectando'
    ERROR = 'Error'
    CERRANDO = 'Cerrando aplicación'


def permisos_operaciones(estado, ocupado, conexion, biblioteca, local, cache, resultados):
    """Decisión única para controles y validaciones internas. ninguna inicia operaciones"""
    disponible = not ocupado and estado != EstadoAplicacion.CERRANDO
    remoto = disponible and conexion and biblioteca
    
    return {'conectar': disponible, 'desconectar': estado != EstadoAplicacion.CERRANDO and (conexion or ocupado),
            'consultar': disponible and (cache if local else conexion and biblioteca),
            'papelera': remoto and resultados, 'detener': ocupado and estado != EstadoAplicacion.CERRANDO,
            'limpiar': disponible, 'origen': disponible, 'eliminar_cache': disponible and cache,
            'configurar': disponible}
