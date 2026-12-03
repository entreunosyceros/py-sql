"""Progreso permanente y recuperación explícita, solo el hilo principal modifica Tk"""
import json
import sqlite3
import threading
import time
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tkinter import Canvas
from tkinter import ttk, filedialog, messagebox
from aplicacion.servicios.consultas_progresivas import buscar_pendiente
from aplicacion.almacenamiento.repositorio_csv import exportar_resultados
from aplicacion.servicios.progreso_informe import ProgresoInforme


def _duracion(segundos):
    """Horas sin límite de 24 horas. presentación independiente del reloj"""
    segundos=max(0,int(segundos))
    return f'{segundos//3600:02}:{segundos//60%60:02}:{segundos%60:02}'


def _texto_contadores(progreso,ahora):
    """Solo presenta una instantánea estructurada, nunca interpreta el registro"""
    final=progreso.get('Fin')
    actual=final if final is not None else ahora
    transcurrido=max(0,actual-progreso['Inicio'])
    sin_avance=max(0,actual-progreso['UltimoAvance'])
    hora=progreso.get('Hora','')
    
    try:
        fecha=datetime.fromisoformat(hora.replace('Z','+00:00'))
        
        if fecha.tzinfo is None:fecha=fecha.replace(tzinfo=timezone.utc)
        hora=fecha.astimezone(timezone.utc).strftime('%H:%M:%S')+' UTC'
    
    except (ValueError,TypeError):hora='pendiente'
    
    cantidades=' | '.join((f'{titulo}: no disponible' if progreso.get('SinTelemetria') else f'{titulo}: {progreso.get(clave,0):,}'.replace(',','.'))
        for clave,titulo in (('encontrados','Encontrados'),('procesados','Procesados'),('omitidos','Omitidos'),('errores','Errores')))
    texto=cantidades+' | '+f'Tiempo transcurrido: {_duracion(transcurrido)} | Último avance: {hora} | Sin avance: {_duracion(sin_avance)}'
    tipo=progreso.get('Tipo','inicio')
    estados={'inicio':'Preparando consulta','completada':'Consulta completada','cancelada':'Consulta cancelada',
             'interrumpida':'Consulta interrumpida (error o timeout)','compatibilidad':'Modo compatible: progreso no disponible'}
    
    fase=progreso.get('Fase') or tipo
    espera=progreso.get('EsperaHasta',0)-ahora
    
    if progreso.get('Terminado'):
        
        estado=estados.get(tipo,tipo)
    
    elif espera>0:
        
        estado=f'Espera de SharePoint (throttling): {_duracion(espera+1)} hasta el reintento'
    
    elif tipo=='throttling':estado='Reanudando tras la espera de SharePoint'
    
    elif sin_avance>=240:estado='Sin avance; posible bloqueo, comprobando la petición'
    
    else:estado=estados.get(tipo,'Consulta en curso')
    
    return (texto+' | '+f'{estado} | Fase: {fase}').replace('\r',' ').replace('\n',' ')


class ConsultasMasivas:
    def _crear_panel_progreso(self):
        """Contadores junto a la barra existente, fuera de las pestañas.

        Se reutiliza el refresco de la cola (100 ms), NJo se añade ninguna barra, temporizador ni actualización Tk desde los hilos de consulta
        """
        self._id_progreso=None;self._progreso_preparado=None
        self._progreso_informe=None
        
        # Una única línea, con desplazamiento solo si supera el ancho disponible
        self.contenedor_progreso=ttk.Frame(self.barra.master)
        self.contenedor_progreso.pack(side='right',fill='x',expand=True,padx=(8,0))
        self.contenedor_progreso.columnconfigure(0,weight=1)
        self.vista_progreso=Canvas(self.contenedor_progreso,height=20,width=1,highlightthickness=0,borderwidth=0)
        self.vista_progreso.grid(row=0,column=0,sticky='ew')
        self.desplazamiento_progreso=ttk.Scrollbar(self.contenedor_progreso,orient='horizontal',command=self.vista_progreso.xview)
        self.vista_progreso.configure(xscrollcommand=self.desplazamiento_progreso.set)
        self.etiqueta_progreso=ttk.Label(self.vista_progreso,
            text='Encontrados: 0 | Procesados: 0 | Omitidos: 0 | Errores: 0',
            justify='left',wraplength=0)
        self._ventana_contadores=self.vista_progreso.create_window(0,0,anchor='nw',window=self.etiqueta_progreso)
        self.vista_progreso.bind('<Configure>',self._ajustar_ancho_contadores)
        self.etiqueta_progreso.bind('<Configure>',self._ajustar_ancho_contadores)

    def _ajustar_ancho_contadores(self,evento):
        """Conserva una sola línea y habilita el desplazamiento cuando hace falta"""
        ancho=self.etiqueta_progreso.winfo_reqwidth()
        alto=self.etiqueta_progreso.winfo_reqheight()
        disponible=self.vista_progreso.winfo_width()
        self.vista_progreso.coords(self._ventana_contadores,max(0,disponible-ancho),0)
        self.vista_progreso.configure(height=alto,scrollregion=(0,0,max(ancho,disponible),alto))
        
        if ancho>self.vista_progreso.winfo_width():
            
            if not self.desplazamiento_progreso.winfo_manager():self.desplazamiento_progreso.grid(row=0,column=1,sticky='ew',padx=(6,0),ipadx=40)
        
        else:
            self.desplazamiento_progreso.grid_remove()
            self.vista_progreso.xview_moveto(0)

    def _preparar_consulta_progresiva(self,comando,biblioteca):
        contexto=dict(sitio=self.var_sitio.get().strip().rstrip('/').casefold(),biblioteca=biblioteca,identidad=self._identidad_verificada or '')
        raiz=self.cache.raiz.parent/'consultas_parciales';raiz.mkdir(parents=True,exist_ok=True,mode=0o700)
        anterior=buscar_pendiente(raiz,contexto)
        reanudar=False
        
        if anterior:
            decision=messagebox.askyesnocancel('Consulta incompleta encontrada','Existe un checkpoint de este sitio, biblioteca y usuario. ¿Quieres recuperarlo y reanudar la verificación? Se volverán a enumerar y comprobar los archivos, sin prometer una instantánea exacta.\n\nSí: reanudar. No: comenzar otra consulta. Cancelar: no consultar.')
            
            if decision is None:return False
            
            reanudar=decision
        
        ruta=anterior if reanudar else raiz/(uuid.uuid4().hex+'.sqlite3')
        comando.parametros_sesion.update(Progresiva=True,CheckpointPath=str(ruta),ContextoCheckpoint=contexto,Reanudar=reanudar)
        self.ejecutor.sesion.filtros_progreso=dict(self._filtros_resultados or {})
        self._id_progreso=None
        self._progreso_informe=None
        self.ejecutor.sesion.progreso_actual=None
        inicio=time.monotonic()
        self._progreso_preparado=dict(Id=None,Generacion=self.ejecutor.sesion.generacion,
            Tipo='inicio',Inicio=inicio,UltimoAvance=inicio,Hora='',Terminado=False,Fin=None,
            Fase='Recuperando contadores confirmados' if reanudar else 'Preparando consulta')
        
        self.vista_progreso.xview_moveto(0)
        self.etiqueta_progreso.configure(text='Encontrados: 0 | Procesados: 0 | Omitidos: 0 | Errores: 0 | Preparando consulta'+(' y recuperando contadores confirmados…' if reanudar else '…'))
        self._registrar('Resultados de trabajo y checkpoints: '+str(ruta)+'\n')
        return True

    def _iniciar_contadores_informe(self,origen):
        """La consulta local y la preparación compatible también tienen seguimiento"""
        self._progreso_preparado=None
        self._progreso_informe=ProgresoInforme(origen)
        self._actualizar_progreso_remoto()
        return self._progreso_informe

    def _cerrar_contadores_remotos(self,codigo):
        """También termina una consulta cancelada antes de enviar nada a PowerShell."""
        if self._progreso_preparado is not None and not self.ejecutor.sesion.progreso_actual:
            tipo='cancelada' if codigo==130 or self._detencion_solicitada else 'interrumpida' if codigo else 'compatibilidad'
            self._progreso_preparado.update(Tipo=tipo,Terminado=True,Fin=time.monotonic())
        self._actualizar_progreso_remoto()

    def _actualizar_progreso_remoto(self):
        """Agrupa todos los eventos desde el último turno y conserva el último valor"""
        progreso=self._progreso_informe.actual if self._progreso_informe is not None else self.ejecutor.sesion.progreso_actual
        if progreso:self._progreso_preparado=None
        
        else:progreso=self._progreso_preparado
        
        if not progreso:return
        
        if 'Generacion' in progreso and progreso['Generacion']!=self.ejecutor.sesion.generacion and not progreso.get('Terminado'):return
        
        self._id_progreso=progreso['Id']
        texto=_texto_contadores(progreso,time.monotonic())
        
        # Un reloj de segundos no requiere redibujar diez veces el mismo texto
        if self.etiqueta_progreso.cget('text')!=texto:
            self.etiqueta_progreso.configure(text=texto)

    def _recuperar_resultados_parciales(self):
        if self.ocupado:return
        
        raiz=self.cache.raiz.parent/'consultas_parciales'
        ruta=filedialog.askopenfilename(title='Seleccionar checkpoint recuperable',initialdir=str(raiz),filetypes=[('Checkpoint de consulta','*.sqlite3')])
        if not ruta:return
        
        destino=filedialog.asksaveasfilename(title='Guardar inventario parcial sin ordenación global',defaultextension='.csv',filetypes=[('CSV','*.csv')])
        
        if not destino:return
        
        if Path(destino).exists() and not messagebox.askyesno('Sobrescribir CSV','¿Sobrescribir el CSV de destino?',default='no'):return
        
        raiz_cache=self.cache.raiz
        
        if raiz.resolve() in Path(destino).resolve().parents:
            messagebox.showerror('Destino no permitido','Guarda el CSV fuera de la carpeta de checkpoints.');return
        
        self._cancelacion_informe=cancelacion=threading.Event()
        self._establecer_ocupado(True,'Recuperando inventario parcial local…')
        cola=self.cola
        
        def recuperar():
            try:
                with closing(sqlite3.connect(Path(ruta).resolve().as_uri()+'?mode=ro',uri=True)) as conexion:
                    if conexion.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('Checkpoint corrupto.')
                    
                    fila=conexion.execute("SELECT valor FROM meta WHERE clave='consulta'").fetchone()
                    meta=json.loads(fila[0])
                    
                    if meta.get('esquema')!=1:raise ValueError('Versión de checkpoint incompatible.')
                    
                    filas=(json.loads(f[0]) for f in conexion.execute("SELECT datos FROM archivos WHERE datos IS NOT NULL AND estado='correcto'"))
                    correcto=exportar_resultados(destino,filas,cancelacion,{'CoberturaInventario':'parcial','SitioOrigen':meta['contexto'].get('sitio',''),'BibliotecaOrigen':meta['contexto'].get('biblioteca',''),'FechaConsulta':meta.get('checkpoint','')},raiz_cache=raiz_cache,rutas_protegidas=(ruta,))
                    cola.put(('parcial_exportado',cancelacion,destino if correcto else '',None))
            
            except Exception as error:cola.put(('parcial_exportado',cancelacion,'',str(error)))
        
        threading.Thread(target=recuperar,daemon=False,name='recuperar-parcial').start()
