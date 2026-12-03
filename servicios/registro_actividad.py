"""Registro único con logging, hora de origen, búfer y retención limitada.

La depuración y su copia en disco son independientes; los eventos de progreso
no atraviesan este filtro. Los registros pueden contener rutas corporativas.
"""
import logging
import logging.handlers
import queue
import threading
import sys
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from aplicacion.servicios.diagnostico_papelera import ocultar_secretos


class EntradaRegistro(str):
    """Texto compatible con la cola antigua, fechado en el productor."""
    def __new__(cls,texto,hora=None,nivel='INFO'):
        valor=super().__new__(cls,ocultar_secretos(texto))
        valor.hora=hora or datetime.now(timezone.utc).isoformat(timespec='milliseconds');valor.nivel=nivel
        return valor


class ColaAplicacion(queue.Queue):
    def put(self,elemento,block=True,timeout=None):
        if isinstance(elemento,tuple) and len(elemento)==2 and elemento[0]=='log' and not isinstance(elemento[1],EntradaRegistro):
            elemento=('log',EntradaRegistro(elemento[1]))
        return super().put(elemento,block,timeout)


class ArchivoRotativo(logging.handlers.RotatingFileHandler):
    """Propaga fallos de disco para desactivar el destino sin acumular memoria."""
    def handleError(self,registro):
        raise sys.exc_info()[1]


class RegistroActividad:
    """Un logger, un archivo rotativo y un búfer visible acotado; ningún widget."""
    def __init__(self,raiz,limite=4000):
        self.raiz=Path(raiz);self.ruta=self.raiz/'actividad.log'
        self.debug=False;self.detallado=False;self.limite=limite
        self.pendientes=deque(maxlen=limite);self.bloqueo=threading.RLock()
        self.logger=logging.Logger('ArchivosPesados.'+str(id(self)),logging.DEBUG)
        self.logger.propagate=False;self.archivo=None;self.buffer=None;self.error_archivo=''
        try:
            self.raiz.mkdir(parents=True,exist_ok=True,mode=0o700)
            self.archivo=ArchivoRotativo(self.ruta,maxBytes=10*1024*1024,backupCount=8,encoding='utf-8',delay=True)
            self.archivo.setFormatter(logging.Formatter('%(message)s'))
            self.buffer=logging.handlers.MemoryHandler(256,logging.ERROR,self.archivo)
            self.logger.addHandler(self.buffer)
        except OSError as error:self.error_archivo=ocultar_secretos(str(error))

    def configurar(self,debug=False,detallado=False):
        with self.bloqueo:self.debug=bool(debug);self.detallado=bool(detallado)

    def habilitado(self,nivel):
        return nivel!='DEBUG' or self.debug or self.detallado

    def emitir(self,texto,nivel='INFO',hora=None):
        with self.bloqueo:
            if not self.habilitado(nivel):return
            if isinstance(texto,EntradaRegistro):hora=texto.hora;nivel=texto.nivel
            hora=hora or datetime.now(timezone.utc).isoformat(timespec='milliseconds')
            texto=ocultar_secretos(texto)
            for linea in texto.splitlines():
                if not linea:continue
                try:
                    instante=datetime.fromisoformat(hora.replace('Z','+00:00'))
                    fecha=instante.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]+' UTC'
                    hora_visible=instante.astimezone().strftime('%H:%M:%S')
                except ValueError:
                    fecha=hora;hora_visible='--:--:--'
                entrada=f'{fecha} [{nivel}] {linea}\n'
                if nivel!='DEBUG' or self.debug:self.pendientes.append(f'{hora_visible} [{nivel}] {linea}\n')
                if self.buffer is not None and (nivel!='DEBUG' or self.detallado):
                    try:self.logger.log(getattr(logging,nivel,logging.INFO),entrada.rstrip('\n'))
                    except OSError as error:self._fallo_archivo(error)

    def extraer(self,maximo=1000):
        with self.bloqueo:
            return ''.join(self.pendientes.popleft() for _ in range(min(maximo,len(self.pendientes))))

    def vaciar(self):
        with self.bloqueo:
            if self.buffer is not None:
                try:self.buffer.flush()
                except OSError as error:self._fallo_archivo(error)

    def _fallo_archivo(self,error):
        self.error_archivo=ocultar_secretos(str(error))
        if self.buffer is not None:
            self.logger.removeHandler(self.buffer);self.buffer.buffer.clear();self.buffer.setTarget(None);self.buffer.close()
        if self.archivo is not None:self.archivo.close()
        self.buffer=None;self.archivo=None
        hora=datetime.now(timezone.utc).isoformat(timespec='milliseconds')
        self.pendientes.append(f'{hora} [ERROR] Registro en disco no disponible: {self.error_archivo}. La consulta y sus checkpoints continúan.\n')

    def cerrar(self):
        with self.bloqueo:
            self.vaciar()
            if self.buffer is not None:self.buffer.close()
            if self.archivo is not None:self.archivo.close()
            self.logger.handlers.clear();self.buffer=None;self.archivo=None
