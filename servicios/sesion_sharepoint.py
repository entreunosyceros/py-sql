"""Sesión PnP en un proceso propio: peticiones JSON serializadas y sin tokens en disco.

El servicio no inicia procesos al construirse. Solo Bibliotecas puede establecer
una conexión. No reintenta operaciones ni reautentica al fallar una petición.
"""
from __future__ import annotations

import base64
import gzip
import json
import sqlite3
import queue
import subprocess
import sys
import threading
import time
import tempfile
from contextlib import nullcontext
from pathlib import Path
import uuid
from urllib.parse import urlsplit
from aplicacion.servicios.servidor_sesion import MARCA_SESION, PS_SERVIDOR_SESION
from aplicacion.servicios.diagnostico_papelera import ocultar_secretos
from aplicacion.almacenamiento.repositorio_json import interpretar_json_resultados, _ANSI_CONSOLA
from aplicacion.configuracion import MARCA_INICIO, MARCA_FIN
from aplicacion.servicios.registro_actividad import EntradaRegistro
from aplicacion.servicios.consultas_progresivas import DiarioConsulta, VigilanciaConsulta, TIPOS_EVENTO

LECTURAS_CANCELABLES = frozenset(('consulta','metadatos','diagnostico_permisos'))

OPERACIONES_SESION = frozenset(('bibliotecas','consulta','metadatos','preparar_papelera','ejecutar_papelera','diagnostico_permisos'))


def comando_servidor(ejecutable):
    """Carga solo código constante; los parámetros se transmiten por stdin."""
    comprimido=base64.b64encode(gzip.compress(PS_SERVIDOR_SESION.encode('utf-8'),mtime=0)).decode('ascii')
    cargador="""
$memoria=[IO.MemoryStream]::new([Convert]::FromBase64String('%s'))
$flujo=[IO.Compression.GZipStream]::new($memoria,[IO.Compression.CompressionMode]::Decompress)
$lector=[IO.StreamReader]::new($flujo,[Text.Encoding]::UTF8)
try {$codigo=$lector.ReadToEnd()} finally {$lector.Dispose();$flujo.Dispose();$memoria.Dispose()}
& ([scriptblock]::Create($codigo))
""" % comprimido
    return [ejecutable,'-NoLogo','-NoProfile','-InputFormat','Text','-OutputFormat','Text',
            '-Command',cargador]


class SesionSharePoint:
    """Serializa peticiones; las lecturas se cancelan por una señal local única.

    Una cancelación cooperativa espera la respuesta y conserva PnP. Solo una
    fuerza explícita, un timeout o un fallo real descartan la sesión.
    """
    def __init__(self,cola,tiempo_espera=None,constructor_comando=None,tiempo_aviso_cancelacion=10):
        self.cola=cola
        # Consultas compatibles sin telemetría: cuatro horas; las progresivas no tienen límite total.
        self.tiempo_espera=14400 if tiempo_espera is None else tiempo_espera
        self.tiempo_otras_operaciones=1800 if tiempo_espera is None else tiempo_espera
        self.tiempo_inactividad=1800 if tiempo_espera is None else tiempo_espera
        self.tiempo_aviso_cancelacion=tiempo_aviso_cancelacion
        self._peticion_activa=None
        self.constructor_comando=constructor_comando or comando_servidor
        self.proceso=None
        self.generacion=0
        self.verificada=False
        self.usada=False
        self.ocupada=False
        self.estado='Desconectada'
        self.usuario=''
        self.sitio=''
        self.configuracion=None
        self.procesos_creados=0
        self.conexiones_realizadas=0
        self._conexiones_proceso=0
        self._serial=threading.Lock()
        self._estado=threading.RLock()
        self._pendientes={}
        self._consultas={}
        self.progreso_actual=None
        self.registro=None
        self.filtros_progreso={}
        self._cerrada=False
        self._esperado=None
        self._escritores=[]

    @property
    def activa(self):
        """La validación no sobrevive a un proceso terminado o sustituido."""
        with self._estado:
            return self.verificada and self.proceso is not None and self.proceso.poll() is None

    @staticmethod
    def huella(ejecutable,datos):
        return (str(ejecutable),datos.get('SiteUrl','').strip().rstrip('/').casefold(),
                datos.get('ClientId','').strip().casefold(),datos.get('Tenant','').strip().casefold(),datos.get('Authentication','Interactive'))

    def _registrar(self,texto,nivel='INFO',hora=None):
        self.cola.put(('log',EntradaRegistro(ocultar_secretos(texto)+'\n',hora=hora,nivel=nivel)))

    def actualizar_contexto(self,huella_gui):
        """Retiene memoria solo para un cambio explícito compatible de sitio/script.

        No conecta: la nueva URL debe verificarse mediante Bibliotecas. Otro host,
        tenant, Client ID, autenticación o ejecutable requiere otro proceso.
        """
        sitio,cliente,tenant,autenticacion,_script,ejecutable=huella_gui
        nueva=self.huella(ejecutable,dict(SiteUrl=sitio,ClientId=cliente,Tenant=tenant,Authentication=autenticacion))
        anterior=self.configuracion
        if anterior is None:
            if self.ocupada or self.estado=='Iniciando':
                self.desconectar()
            return
        self.verificada=False
        self.estado='Pendiente de comprobar conexión'
        compatible=(nueva[0]==anterior[0] and nueva[2:]==anterior[2:] and
                    urlsplit(nueva[1]).hostname==urlsplit(anterior[1]).hostname)
        if not compatible or self.ocupada:
            self.desconectar()

    def _iniciar(self,ejecutable):
        with self._estado:
            if self._cerrada:
                raise RuntimeError('La sesión se está cerrando.')
            if self.proceso is not None and self.proceso.poll() is None:
                return
            self.generacion+=1
            generacion=self.generacion
            self.estado='Iniciando'
            esperado=threading.Event()
        opciones={'creationflags':subprocess.CREATE_NO_WINDOW} if sys.platform=='win32' else {}
        try:
            proceso=subprocess.Popen(self.constructor_comando(ejecutable),stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,text=True,encoding='utf-8',errors='replace',bufsize=1,**opciones)
        except OSError:
            with self._estado:
                if generacion==self.generacion:
                    self.estado='Error'
                    self.verificada=False
            raise
        with self._estado:
            vigente=generacion==self.generacion and not self._cerrada
            if vigente:
                self.proceso=proceso;self._esperado=esperado
                self.usada=True;self.procesos_creados+=1
                self._conexiones_proceso=0
        if not vigente:
            self._recoger(proceso,False)
            raise RuntimeError('La conexión se canceló mientras se iniciaba PowerShell.')
        self._registrar(f'Sesión: proceso propio iniciado ({self.procesos_creados}); generación {generacion}.')
        threading.Thread(target=self._leer_salida,args=(proceso,generacion,esperado),daemon=True,name='sesion-salida').start()
        threading.Thread(target=self._leer_errores,args=(proceso,generacion),daemon=True,name='sesion-errores').start()

    def _leer_errores(self,proceso,generacion):
        try:
            for linea in proceso.stderr:
                if generacion==self.generacion:
                    self._registrar(linea.rstrip())
        except (OSError,ValueError) as error:
            if generacion==self.generacion:
                self._registrar('No se pudo leer el diagnóstico de sesión: '+str(error))
        finally:
            proceso.stderr.close()

    def _leer_salida(self,proceso,generacion,esperado):
        bloque=None
        datos_externos=None
        try:
            for linea in proceso.stdout:
                if generacion!=self.generacion:
                    continue
                texto=_ANSI_CONSOLA.sub('',linea).strip().lstrip('\ufeff')
                if texto.startswith(MARCA_SESION):
                    marco=json.loads(texto[len(MARCA_SESION):])
                    if not isinstance(marco,dict) or type(marco.get('Version')) is not int or marco.get('Version')!=1 or marco.get('Canal') not in ('registro','respuesta','progreso'):
                        raise ValueError('Marco de sesión no válido.')
                    with self._estado:
                        pendiente=self._pendientes.get(marco.get('Id'))
                    if pendiente is None:
                        if esperado.is_set() or marco.get('Canal') in ('progreso','registro'):
                            continue
                        raise ValueError('Respuesta de sesión sin petición correspondiente.')
                    if marco['Canal']=='progreso':
                        self._recibir_progreso(marco,generacion)
                    elif marco['Canal']=='registro':
                        if marco.get('Id') in self._consultas:self._consultas[marco['Id']]['vigilancia'].ultima_comunicacion=time.monotonic()
                        self._registrar(marco.get('Texto',''),hora=marco.get('Hora'))
                    else:
                        if marco.get('Datos') is None and datos_externos is not None:
                            marco['Datos']=datos_externos
                        pendiente.put(marco)
                        datos_externos=None;bloque=None
                elif texto==MARCA_INICIO:
                    bloque=[];datos_externos=None
                elif texto==MARCA_FIN and bloque is not None:
                    datos_externos=interpretar_json_resultados(''.join(bloque));bloque=None
                elif bloque is not None:
                    bloque.append(linea)
                else:
                    self._registrar(linea.rstrip())
        except (OSError,ValueError,TypeError,sqlite3.Error) as error:
            if not esperado.is_set():
                self._perder_sesion(generacion,'Error de protocolo de sesión: '+str(error))
        finally:
            proceso.stdout.close()
            if not esperado.is_set():
                self._perder_sesion(generacion,'El proceso PowerShell terminó inesperadamente. Comprueba la conexión; no se reintentará ninguna operación.')

    def _recibir_progreso(self,marco,generacion):
        """Persiste antes de publicar contadores; jamás inserta archivos en la cola Tk."""
        consulta=self._consultas.get(marco['Id'])
        if consulta is None or consulta['generacion']!=generacion or generacion!=self.generacion:return
        evento=marco.get('Evento')
        if not isinstance(evento,dict) or evento.get('Tipo') not in TIPOS_EVENTO:raise ValueError('Evento de consulta no válido.')
        secuencia=evento.get('Secuencia')
        if type(secuencia) is not int or secuencia<=consulta['secuencia']:return
        consulta['secuencia']=secuencia
        avance=consulta['diario'].recibir(evento)
        consulta['vigilancia'].recibir(evento,avance=avance)
        consulta['ultimo']=evento
        if evento['Tipo']=='compatibilidad':consulta['compatible']=True
        self._publicar_progreso(marco['Id'],consulta,evento['Tipo'])
        if self.registro is not None:
            tipo=evento['Tipo'];detalle=tipo in ('encontrado','procesando','procesado','omitido','peticion','respuesta')
            nivel='ERROR' if tipo=='error' else 'WARNING' if tipo in ('throttling','reintento','interrumpida') else 'DEBUG' if detalle else 'INFO'
            if self.registro.habilitado(nivel):
                numero=consulta['diario'].contadores['procesados']
                texto=f"[{numero}] {tipo}: {evento.get('Ruta','')}"
                if 'Versiones' in evento:texto+=f" | Versiones: {evento['Versiones']} | {evento.get('DuracionMS',0)} ms"
                if evento.get('Mensaje'):texto+=' | '+evento['Mensaje']
                if 'TamanoActualBytes' in evento:
                    from decimal import Decimal
                    from aplicacion.utilidades.formato import formatear_tamano
                    texto+=' | Actual MB: '+formatear_tamano(Decimal(evento['TamanoActualBytes'])/1048576)+' | Historial MB: '+formatear_tamano(Decimal(evento['TamanoVersionesBytes'])/1048576)
                if tipo=='throttling':texto+=f" | Espera: {evento.get('Espera')} s | Reintento: {evento.get('Intento')}"
                self.registro.emitir(texto,nivel,evento.get('Hora'))
            if evento['Tipo']=='lote':self.registro.vaciar()

    def _publicar_progreso(self,identificador,consulta,tipo,terminado=None):
        """Publica una instantánea pequeña; Tk la consulta cada 100 ms.

        La hora del avance pertenece al productor y no a la inserción en Tk.
        El cierre conserva todos los contadores, incluso si falla PowerShell.
        """
        vigilancia=consulta['vigilancia']
        if terminado is None:terminado=tipo in ('completada','interrumpida','cancelada')
        self.progreso_actual=dict(consulta['diario'].contadores,Id=identificador,Generacion=self.generacion,
            SinTelemetria=bool(consulta.get('compatible') or (terminado and not consulta['ultimo'])),
            Tipo=tipo,Fase=vigilancia.fase,Ruta=vigilancia.ultimo_archivo,
            Hora=vigilancia.hora_ultimo_progreso,UltimoAvance=vigilancia.ultimo_progreso,
            Inicio=vigilancia.inicio,EsperaHasta=vigilancia.espera_hasta,
            Fin=time.monotonic() if terminado else None,Terminado=terminado)

    def _perder_sesion(self,generacion,motivo):
        with self._estado:
            if generacion!=self.generacion:
                return
        estado_anterior=self.estado
        self.desconectar()
        self.estado='Caducada' if estado_anterior=='Caducada' else 'Error'
        if self.progreso_actual is not None and not self.progreso_actual.get('Terminado'):
            self.progreso_actual=dict(self.progreso_actual,Generacion=self.generacion,Tipo='interrumpida',Terminado=True,Fin=time.monotonic())
        self._registrar(motivo,'ERROR')
        self.cola.put(('sesion_perdida',self.generacion,ocultar_secretos(motivo)))

    def ejecutar(self,ejecutable,operacion,datos,cancelacion=None):
        if operacion not in OPERACIONES_SESION:
            raise ValueError('Operación de sesión no permitida.')
        if not isinstance(datos,dict):
            raise ValueError('Los parámetros de sesión deben ser un objeto JSON.')
        cancelacion=cancelacion or threading.Event()
        cooperativa=operacion in LECTURAS_CANCELABLES
        temporal=tempfile.TemporaryDirectory(prefix='cancelacion_sharepoint_') if cooperativa else nullcontext(None)
        with self._serial, temporal as carpeta_cancelacion:
            if cooperativa:
                datos=dict(datos,CancellationPath=str(Path(carpeta_cancelacion)/'cancelar'))
            if cancelacion.is_set():
                raise RuntimeError('Petición cancelada antes de enviarse.')
            nueva=self.huella(ejecutable,datos)
            if operacion!='bibliotecas' and (not self.verificada or nueva!=self.configuracion):
                raise RuntimeError('La operación requiere una sesión verificada en el mismo sitio y contexto.')
            url=urlsplit(nueva[1])
            if url.scheme!='https' or not url.hostname or url.username or url.password or url.query or url.fragment:
                raise ValueError('La sesión requiere una URL HTTPS de sitio sin credenciales ni parámetros.')
            if operacion=='bibliotecas' and self.configuracion and (nueva[0:1]+nueva[2:]!=self.configuracion[0:1]+self.configuracion[2:] or url.hostname!=urlsplit(self.configuracion[1]).hostname):
                self.desconectar()
            identificador=uuid.uuid4().hex
            progresiva=operacion=='consulta' and datos.get('Progresiva') is True
            consulta=None
            mensaje=json.dumps({'Version':1,'Id':identificador,'Operacion':operacion,'Parametros':datos},ensure_ascii=False,allow_nan=False)+'\n'
            if operacion=='diagnostico_permisos':
                if not self.activa:
                    raise RuntimeError('El diagnóstico requiere una sesión existente y activa.')
            else:
                self._iniciar(ejecutable)
            if cancelacion.is_set():
                if not cooperativa:self.desconectar()
                raise RuntimeError('Operación cancelada antes de enviar la petición; no se modifica una sesión verificada.')
            if progresiva:
                diario=DiarioConsulta(datos['CheckpointPath'],datos['ContextoCheckpoint'],datos.get('Reanudar',False),self.filtros_progreso)
                vigilancia=VigilanciaConsulta(inactividad=self.tiempo_inactividad,peticion=240)
                vigilancia.en_peticion=vigilancia.inicio
                consulta=dict(diario=diario,vigilancia=vigilancia,secuencia=0,generacion=self.generacion,ultimo={})
                self._consultas[identificador]=consulta
                self._publicar_progreso(identificador,consulta,'inicio',False)
            respuesta=queue.Queue()
            with self._estado:
                proceso=self.proceso;generacion=self.generacion
                if proceso is None or proceso.poll() is not None:
                    raise RuntimeError('PowerShell terminó al iniciar la sesión.')
                self._pendientes[identificador]=respuesta
                self.ocupada=True
                self._peticion_activa=(generacion,identificador,operacion)
                if operacion=='bibliotecas':self.estado='Conectando'
            def escribir():
                try:
                    proceso.stdin.write(mensaje);proceso.stdin.flush()
                except (OSError,ValueError) as error:
                    self._perder_sesion(generacion,'No se pudo enviar la petición: '+str(error))
            escritor=threading.Thread(target=escribir,daemon=True,name='sesion-entrada')
            escritor.start()
            respuesta_verificada=False
            estado='interrumpida'
            try:
                limite=time.monotonic()+(self.tiempo_espera if operacion=='consulta' else self.tiempo_otras_operaciones)
                inicio_cancelacion=None
                aviso_cancelacion=False
                while True:
                    if cancelacion.is_set():
                        if not cooperativa:
                            self._perder_sesion(generacion,'Operación interrumpida; contexto descartado. Vuelve a comprobar la conexión.')
                            raise RuntimeError('Operación interrumpida. No se repite la petición.')
                        if inicio_cancelacion is None:
                            Path(datos['CancellationPath']).touch()
                            inicio_cancelacion=time.monotonic()
                            self.estado='Cancelando consulta…'
                            self._registrar('Cancelación cooperativa solicitada; esperando un punto seguro. La sesión permanece ocupada.')
                        if not aviso_cancelacion and time.monotonic()-inicio_cancelacion>=self.tiempo_aviso_cancelacion:
                            aviso_cancelacion=True
                            self.cola.put(('cancelacion_bloqueada',generacion,identificador,operacion))
                    if consulta is not None and not consulta.get('compatible'):
                        consulta['vigilancia'].comprobar()
                    if (consulta is None or consulta.get('compatible')) and time.monotonic()>limite:
                        self._perder_sesion(generacion,'Tiempo de espera agotado; resultado remoto posiblemente incierto. No se repite la petición.')
                        raise TimeoutError('La petición de sesión agotó su tiempo de espera.')
                    try:
                        marco=respuesta.get(timeout=.1);break
                    except queue.Empty:
                        pass
                with self._estado:
                    if generacion!=self.generacion or proceso.poll() is not None:
                        raise RuntimeError('La sesión terminó antes de verificar su respuesta.')
                    if marco.get('Id')!=identificador or type(marco.get('Codigo')) is not int:
                        raise RuntimeError('Respuesta de sesión no válida o desconexión durante la petición.')
                    self.verificada=marco.get('SesionValida') is True
                    self.estado='Verificada' if self.verificada else 'Caducada' if marco.get('Caducada') else 'No válida'
                    if self.verificada:
                        sitio=str(marco.get('Sitio','')).rstrip('/').casefold()
                        usuario=marco.get('Usuario')
                        if sitio!=nueva[1] or not isinstance(usuario,str) or not usuario.strip() or (self.usuario and self.usuario.casefold()!=usuario.casefold()):
                            raise RuntimeError('La identidad o el sitio de la respuesta no coincide con la sesión.')
                        self.configuracion=nueva;self.sitio=marco['Sitio'];self.usuario=usuario
                    conexiones=marco.get('Conexiones',self._conexiones_proceso)
                    if type(conexiones) is not int or conexiones < self._conexiones_proceso:
                        raise RuntimeError('Contador de conexiones no válido.')
                    self.conexiones_realizadas+=conexiones-self._conexiones_proceso
                    self._conexiones_proceso=conexiones
                    respuesta_verificada=True
                self._registrar(f'Sesión: operación {operacion}; procesos {self.procesos_creados}; Connect-PnPOnline {self.conexiones_realizadas}; estado {self.estado}.')
                if marco.get('Error'):
                    self._registrar(marco['Error'])
                if not self.verificada:
                    motivo='La sesión requiere autenticación de nuevo.' if marco.get('Caducada') else 'El contexto de sesión ya no es reutilizable. Comprueba la conexión.'
                    self._perder_sesion(generacion,motivo)
                if consulta is not None:
                    estado='cancelada' if cancelacion.is_set() or marco['Codigo']==130 else 'completada' if marco['Codigo']==0 and consulta['ultimo'].get('Tipo')=='completada' else 'interrumpida'
                    consulta['diario'].terminar(estado)
                    if (not consulta['ultimo'] or consulta.get('compatible')) and marco['Codigo']==0:
                        self._registrar('Script externo sin eventos progresivos: se conserva la vía compatible, sin recuperación incremental certificada.')
                    elif estado=='completada':
                        marco['Datos']=consulta['diario'].filas()
                        meta=consulta['diario'].datos
                        metadatos=dict(SchemaVersion=2,VersionModeloDatos=2,SiteUrl=datos['SiteUrl'],LibraryName=datos['Library'],LibraryId=meta.get('biblioteca_id',''),UserIdentity=self.usuario,FullEnumeration=meta['cobertura']=='completa',MinimumHistoryMB=0,EnumeratedFiles=len(marco['Datos']),ExportedFiles=len(marco['Datos']),IncludesOriginalBytes=True)
                        if datos.get('MetadataPath'):Path(datos['MetadataPath']).write_text(json.dumps(metadatos),encoding='utf-8')
                    elif estado!='cancelada' and marco['Codigo']==0:
                        raise RuntimeError('El script no proporcionó un recorrido progresivo completo. Se conserva el checkpoint parcial.')
                if cooperativa and cancelacion.is_set():
                    return 130,None  # Incluso una respuesta completa llegada tras Detener se descarta.
                return marco['Codigo'],marco.get('Datos')
            except Exception:
                estado='interrumpida'
                if consulta is not None:
                    try:consulta['diario'].terminar('interrumpida')
                    except (OSError,sqlite3.Error) as error:self._registrar('No se pudo actualizar el estado del checkpoint: '+str(error),'ERROR')
                if generacion==self.generacion and not respuesta_verificada:
                    self._perder_sesion(generacion,'La petición no pudo verificarse. No se reintentará automáticamente.')
                raise
            finally:
                with self._estado:
                    self._pendientes.pop(identificador,None)
                    self.ocupada=False
                    if self._peticion_activa==(generacion,identificador,operacion):self._peticion_activa=None
                escritor.join(timeout=.2)
                if consulta is not None:
                    self._publicar_progreso(identificador,consulta,estado,True)
                    try:consulta['diario'].cerrar()
                    except (OSError,sqlite3.Error) as error:self._registrar('Error al cerrar checkpoint: '+str(error))
                    self._consultas.pop(identificador,None)

    def forzar_cancelacion(self,generacion,identificador):
        """Medida excepcional tras advertir al usuario; jamás alcanza otra petición."""
        with self._estado:
            if self._peticion_activa is None or self._peticion_activa[:2]!=(generacion,identificador):return False
            if self._peticion_activa[2] not in LECTURAS_CANCELABLES:return False
            if self.generacion!=generacion or not self.ocupada:return False
            self._perder_sesion(generacion,'Cancelación forzada: se terminó PowerShell y se perdió la sesión autenticada. Vuelve a conectar.')
            return True

    def _recoger(self,proceso,gracioso):
        """Recolector no daemon, con espera acotada y kill si la salida no coopera."""
        def terminar():
            try:
                if gracioso and proceso.poll() is None:
                    mensaje=json.dumps({'Version':1,'Id':uuid.uuid4().hex,'Operacion':'desconectar','Parametros':{}})+'\n'
                    proceso.stdin.write(mensaje);proceso.stdin.flush()
                    proceso.wait(timeout=2)
                elif proceso.poll() is None:
                    proceso.terminate()
                proceso.wait(timeout=2)
            except (OSError,ValueError,subprocess.TimeoutExpired):
                try:
                    proceso.kill();proceso.wait(timeout=2)
                except (OSError,subprocess.TimeoutExpired):
                    self._registrar('No se pudo recoger el proceso propio; revisa el Administrador de tareas.')
            finally:
                if proceso.poll() is not None:
                    for flujo in (proceso.stdin,proceso.stdout,proceso.stderr):
                        if flujo:
                            try:flujo.close()
                            except (OSError,ValueError):pass
        hilo=threading.Thread(target=terminar,daemon=False,name='recoger-sesion')
        self._escritores=[anterior for anterior in self._escritores if anterior.is_alive()]
        self._escritores.append(hilo);hilo.start()

    def desconectar(self):
        with self._estado:
            self.generacion+=1
            proceso=self.proceso
            gracioso=not self.ocupada
            if self._esperado is not None:self._esperado.set()
            self.proceso=None;self.verificada=False;self.estado='Desconectada'
            self.configuracion=None;self.usuario='';self.sitio=''
            for respuesta in self._pendientes.values():
                respuesta.put({'Codigo':-1})
        if proceso is not None:
            self._recoger(proceso,gracioso)

    def cerrar(self):
        self._cerrada=True
        self.desconectar()
