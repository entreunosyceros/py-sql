"""Checkpoint transaccional por lotes e inactividad efectiva, sin dependencias externas.

La recuperación reenumera y revalida. nunca promete una instantánea del servidor.
Los datos canónicos se guardan antes de notificar el progreso a Tkinter.
"""
import json
import sqlite3
import threading
import time
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

TIPOS_EVENTO = frozenset(('inicio','enumeracion','pagina','encontrado','procesando','procesado','omitido','error','lote','throttling','reintento','completada','cancelada','interrumpida','peticion','compatibilidad','respuesta'))


def ahora_utc():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


class VigilanciaConsulta:
    """Los latidos no reinician ni la inactividad efectiva ni el plazo de petición."""
    def __init__(self,reloj=time.monotonic,inactividad=1800,peticion=240):
        self.reloj=reloj;self.inactividad=inactividad;self.peticion=peticion
        self.inicio=self.ultimo_progreso=self.ultima_comunicacion=reloj()
        self.en_peticion=None;self.espera_hasta=0;self.ultimo_archivo='';self.fase='Inicio'
        self.hora_ultimo_progreso=''

    def recibir(self,evento,avance=None):
        """Una comunicación o reintento no equivale a un archivo nuevo procesado.

        El diario proporciona avance tras deduplicar por identidad; se mantieneel comportamiento autónomo para los consumidores del vigilante
        """
        actual=self.reloj();self.ultima_comunicacion=actual
        tipo=evento.get('Tipo');self.fase=evento.get('Fase') or tipo or self.fase
        
        if avance is None:avance=tipo in ('pagina','encontrado','procesado','omitido','error','lote')
        
        if avance:
            
            self.ultimo_progreso=actual
            self.hora_ultimo_progreso=evento.get('Hora') or ahora_utc()
        
        if tipo in ('peticion','procesando'):self.en_peticion=actual
        
        if tipo in ('pagina','procesado','omitido','error','lote','respuesta'):self.en_peticion=None
        
        if tipo=='throttling':
            
            segundos=evento.get('Espera',0)
            
            if not isinstance(segundos,(int,float)) or not 0<=segundos<=3600:raise ValueError('Retry-After no válido.')
            
            self.espera_hasta=actual+segundos;self.en_peticion=None
        
        if evento.get('Ruta'):self.ultimo_archivo=evento['Ruta']

    def comprobar(self):
        actual=self.reloj()
        
        if actual<self.espera_hasta:return
        
        if self.en_peticion is not None and actual-self.en_peticion>self.peticion:
            
            raise TimeoutError(f'Petición sin terminar: fase={self.fase}; último archivo={self.ultimo_archivo}; sin progreso={actual-self.ultimo_progreso:.1f}s; última comunicación hace {actual-self.ultima_comunicacion:.1f}s')
        
        if actual-max(self.ultimo_progreso,self.espera_hasta)>self.inactividad:
            
            raise TimeoutError(f'Inactividad efectiva: fase={self.fase}; último archivo={self.ultimo_archivo}; última comunicación hace {actual-self.ultima_comunicacion:.1f}s')


class DiarioConsulta:
    """SQLite WAL/FULL cada lote es un checkpoint atómico independiente de la caché"""
    def __init__(self,ruta,contexto,reanudar=False,filtros=None):
        self.filtros=filtros or {}
        self.ruta=Path(ruta);self.ruta.parent.mkdir(parents=True,exist_ok=True)
        self.bloqueo=threading.RLock();self.cerrado=False;self.visita=uuid.uuid4().hex
        self.conexion=sqlite3.connect(str(self.ruta),check_same_thread=False)
        self.conexion.execute('PRAGMA journal_mode=WAL');self.conexion.execute('PRAGMA synchronous=FULL')
        self.conexion.executescript('CREATE TABLE IF NOT EXISTS meta(clave TEXT PRIMARY KEY,valor TEXT NOT NULL); CREATE TABLE IF NOT EXISTS archivos(id TEXT PRIMARY KEY,ruta TEXT,datos TEXT,estado TEXT,visita TEXT,coincide INTEGER NOT NULL DEFAULT 0);')
        
        # Indicadores independientes del estado de revalidación: un reintento o una reanudación no vuelve a contar el mismo archivo. No crecen en RAM.
        self.conexion.execute('CREATE TABLE IF NOT EXISTS avance_archivos(id TEXT PRIMARY KEY,encontrados INTEGER DEFAULT 0,procesados INTEGER DEFAULT 0,omitidos INTEGER DEFAULT 0,errores INTEGER DEFAULT 0)')
        previa=self.metadatos()
        
        if previa and (previa.get('esquema')!=1 or previa.get('contexto')!=contexto):
            
            self.conexion.close();raise ValueError('El checkpoint no corresponde al sitio, biblioteca y usuario actuales.')
        
        if previa and not reanudar:
            
            self.conexion.close();raise ValueError('El checkpoint existente requiere reanudación explícita.')
        
        self.datos=dict(previa or {},esquema=1,modelo=2,contexto=contexto,inicio=previa.get('inicio',ahora_utc()),estado='en_curso',cobertura='parcial',visita=self.visita)
        self.contadores=dict(encontrados=0,procesados=0,omitidos=0,errores=0,coincidencias=0)
        self.conexion.execute('DELETE FROM avance_archivos')
        
        if reanudar:
            # Solo se recuperan resultados con datos confirmados; los eventosrecibidos antes de un lote incompleto no certifican un historial.
            self.conexion.execute("INSERT INTO avance_archivos(id,encontrados,procesados) SELECT id,1,1 FROM archivos WHERE estado='correcto' AND datos IS NOT NULL")
            cantidad=self.conexion.execute('SELECT COUNT(*) FROM avance_archivos').fetchone()[0]
            self.contadores.update(encontrados=cantidad,procesados=cantidad)
        
        self._guardar_meta();self.conexion.commit()

    def _contar_archivo(self,identidad,campo):
        """Cuenta una sola vez cada identidad, también si se repite el evento"""
        if not identidad:return False
        
        self.conexion.execute('INSERT OR IGNORE INTO avance_archivos(id) VALUES(?)',(identidad,))
        cambio=self.conexion.execute(f'UPDATE avance_archivos SET {campo}=1 WHERE id=? AND {campo}=0',(identidad,)).rowcount
        self.contadores[campo]+=cambio
        
        return bool(cambio)

    def metadatos(self):
        fila=self.conexion.execute("SELECT valor FROM meta WHERE clave='consulta'").fetchone()
        return json.loads(fila[0]) if fila else {}

    def _guardar_meta(self):
        self.conexion.execute("INSERT OR REPLACE INTO meta VALUES('consulta',?)",(json.dumps(self.datos,ensure_ascii=False),))

    def recibir(self,evento):
        with self.bloqueo:
            if self.cerrado:return
            
            tipo=evento['Tipo'];ruta=evento.get('Ruta','');identidad=str(evento.get('FileId') or ruta)
            avance=tipo=='pagina'
            
            if tipo=='inicio':
                identificador=evento.get('LibraryId','')
                
                if self.datos.get('biblioteca_id') and identificador and self.datos['biblioteca_id']!=identificador:raise ValueError('La biblioteca fue sustituida; comienza una consulta nueva.')
                
                self.datos['biblioteca_id']=identificador
                
                if evento.get('Identidad') and evento['Identidad']!=self.datos['contexto'].get('identidad'):raise ValueError('La identidad del evento no coincide con la sesión.')
            
            if tipo=='encontrado':
                
                anterior=self.conexion.execute('SELECT visita FROM archivos WHERE id=?',(identidad,)).fetchone()
                avance=self._contar_archivo(identidad,'encontrados')
                
                if not anterior or anterior[0]!=self.visita:
                    
                    avance=True
                    self.conexion.execute("INSERT INTO archivos(id,ruta,estado,visita) VALUES(?,?,'pendiente',?) ON CONFLICT(id) DO UPDATE SET ruta=excluded.ruta,estado='pendiente',visita=excluded.visita",(identidad,ruta,self.visita))
            
            if tipo=='error':
                
                from aplicacion.servicios.diagnostico_papelera import ocultar_secretos
                
                self.datos['ultimo_error']=ocultar_secretos(evento.get('Mensaje','Error de lectura'))
                avance=self._contar_archivo(identidad,'errores')
                self.conexion.execute("INSERT INTO archivos(id,ruta,estado,visita) VALUES(?,?,'error',?) ON CONFLICT(id) DO UPDATE SET estado='error',visita=excluded.visita",(identidad,ruta,self.visita))
            
            if tipo=='omitido' and evento.get('Unidad')!='carpeta':avance=self._contar_archivo(identidad,'omitidos')
            
            if tipo=='procesado':
                
                avance=self._contar_archivo(identidad,'procesados')
                previo=self.conexion.execute('SELECT estado,visita FROM archivos WHERE id=?',(identidad,)).fetchone()
                
                if not previo or previo[1]!=self.visita or previo[0] not in ('validado','correcto'):
                    
                    avance=True
                    self.conexion.execute("INSERT INTO archivos(id,ruta,estado,visita) VALUES(?,?,'validado',?) ON CONFLICT(id) DO UPDATE SET estado='validado',visita=excluded.visita",(identidad,ruta,self.visita))
            
            if tipo=='lote':
                
                filas=evento.get('Filas')
                
                if not isinstance(filas,list) or not filas or len(filas)>1000:raise ValueError('Lote de resultados no válido.')
                
                anteriores=dict(self.contadores)
                
                if not self.conexion.in_transaction:self.conexion.execute('BEGIN')
                
                self.conexion.execute('SAVEPOINT lote')
                
                try:
                    
                    for fila in filas:
                        
                        if not isinstance(fila,dict) or not fila.get('FileId') or not fila.get('Ruta'):raise ValueError('Registro incremental sin identidad o ruta.')
                        
                        # No convertir bytes a float ni redondear para persistir
                        from aplicacion.nucleo.modelos import normalizar_fila
                        from aplicacion.nucleo.filtros import filtrar_resultados
                        
                        coincide=int(bool(filtrar_resultados([normalizar_fila(fila)],self.filtros,aplicar_limite=False)))
                        previo=self.conexion.execute('SELECT visita,coincide FROM archivos WHERE id=?',(str(fila['FileId']),)).fetchone()
                        
                        # El lote también permite contabilizar resultados si se recupera un productor que no emitía eventos por archivio
                        avance=self._contar_archivo(str(fila['FileId']),'encontrados') or avance
                        avance=self._contar_archivo(str(fila['FileId']),'procesados') or avance
                        self.contadores['coincidencias']+=coincide-(previo[1] if previo and previo[0]==self.visita else 0)
                        self.conexion.execute("DELETE FROM archivos WHERE ruta=? AND id=?",(fila['Ruta'],fila['Ruta']))
                        self.conexion.execute("INSERT INTO archivos VALUES(?,?,?,'correcto',?,?) ON CONFLICT(id) DO UPDATE SET ruta=excluded.ruta,datos=excluded.datos,estado='correcto',visita=excluded.visita,coincide=excluded.coincide",(str(fila['FileId']),fila['Ruta'],json.dumps(fila,ensure_ascii=False),self.visita,coincide))
                    
                    self.conexion.execute('RELEASE lote')
                
                except Exception:
                    
                    self.conexion.execute('ROLLBACK TO lote');self.conexion.execute('RELEASE lote')
                    self.contadores=anteriores
                    raise
                
                self.checkpoint()
            
            self.datos.update(ultimo_evento=evento.get('Hora',ahora_utc()),fase=tipo,ultimo_archivo=ruta or self.datos.get('ultimo_archivo',''),contadores=dict(self.contadores))
            
            return avance

    def checkpoint(self):
        with self.bloqueo:
            self.datos.update(checkpoint=ahora_utc(),contadores=dict(self.contadores));self._guardar_meta();self.conexion.commit()

    def terminar(self,estado):
        with self.bloqueo:
            
            if self.cerrado:return
            
            self.datos['estado']=estado
            
            pendientes=self.conexion.execute("SELECT COUNT(*) FROM archivos WHERE visita=? AND estado!='correcto'",(self.visita,)).fetchone()[0]
            
            completa=estado=='completada' and not pendientes and not self.contadores['errores']
            
            self.datos['cobertura']='completa' if completa else 'parcial'
            
            if completa:self.conexion.execute('DELETE FROM archivos WHERE visita!=?',(self.visita,))
            
            self.checkpoint()

    def filas(self,solo_visita=True):
        with self.bloqueo:
            consulta="SELECT datos FROM archivos WHERE estado='correcto' AND datos IS NOT NULL"
            argumentos=()
            
            if solo_visita:consulta+=' AND visita=?';argumentos=(self.visita,)
            
            return [json.loads(fila[0]) for fila in self.conexion.execute(consulta,argumentos)]

    def exportar_parcial(self,destino):
        
        from aplicacion.almacenamiento.repositorio_csv import exportar_resultados
        
        with self.bloqueo:
            
            filas=(json.loads(f[0]) for f in self.conexion.execute("SELECT datos FROM archivos WHERE datos IS NOT NULL"))
            
            exportar_resultados(destino,filas,metadatos={'CoberturaInventario':'parcial','SitioOrigen':self.datos['contexto'].get('sitio',''),'BibliotecaOrigen':self.datos['contexto'].get('biblioteca',''),'FechaConsulta':self.datos.get('checkpoint','')})

    def cerrar(self):
        with self.bloqueo:
            
            if not self.cerrado:
                
                try:self.checkpoint()
                
                finally:self.conexion.close();self.cerrado=True


def buscar_pendiente(raiz,contexto):
    """Solo lee metadatos de checkpoints; importar no concede autenticación"""
    for ruta in sorted(Path(raiz).glob('*.sqlite3'),key=lambda p:p.stat().st_mtime,reverse=True):
        try:
            with closing(sqlite3.connect(ruta.resolve().as_uri()+'?mode=ro',uri=True)) as conexion:
                
                fila=conexion.execute("SELECT valor FROM meta WHERE clave='consulta'").fetchone()
                
                if fila:
                    
                    datos=json.loads(fila[0])
                    
                    if datos.get('contexto')==contexto and datos.get('cobertura')!='completa':return ruta
        
        except (sqlite3.Error,ValueError,OSError):continue
        
    return None
