"""Progreso real del inventario local o recibido, independiente de PowerShell y Tk."""
import time
import uuid
from datetime import datetime, timezone


class ProgresoInforme:
    """El trabajador sustituye instantáneas; la interfaz lee la última cada 100 ms.

    Los registros del inventario ya están validados y no se vuelven a consultar
    en SharePoint. No se presentan estas cifras como historiales leídos en vivo.
    """
    def __init__(self,origen):
        inicio=time.monotonic()
        self.actual=dict(Id=uuid.uuid4().hex,Origen=origen,Inicio=inicio,
            UltimoAvance=inicio,Hora='',Terminado=False,Fin=None,Tipo='inicio',
            encontrados=0,procesados=0,omitidos=0,errores=0,
            Fase='Leyendo caché local' if origen=='cache' else 'Preparando informe recibido; sin telemetría remota')

    def fase(self,texto):
        self.actual=dict(self.actual,Fase=texto)

    def acompanar(self,filas,cancelacion):
        """Acompaña el recorrido de filtros existente; no añade otro recorrido."""
        self.actual=dict(self.actual,Fase='Consultando inventario local' if self.actual['Origen']=='cache' else 'Procesando informe recibido; sin telemetría remota')
        for numero,fila in enumerate(filas,1):
            if cancelacion.is_set():return
            # Conocer el tamaño del inventario no significa haberlo recorrido.
            # Se encuentra cada archivo al alcanzarlo, antes de procesarlo.
            if numero>self.actual['encontrados']:
                self.actual=dict(self.actual,encontrados=numero,Tipo='encontrado',
                    UltimoAvance=time.monotonic(),Hora=datetime.now(timezone.utc).isoformat())
            yield fila
            if numero>self.actual['procesados']:
                self.actual=dict(self.actual,procesados=numero,Tipo='procesado',
                    UltimoAvance=time.monotonic(),Hora=datetime.now(timezone.utc).isoformat())

    def terminar(self,tipo):
        if self.actual['Terminado']:return
        self.actual=dict(self.actual,Tipo=tipo,Terminado=True,Fin=time.monotonic())
