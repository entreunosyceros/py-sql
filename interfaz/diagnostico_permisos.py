"""Pestaña de diagnóstico. Trabajadores y sus colas y widgets solo en el hilo principal"""
import threading
import weakref
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
from pathlib import Path
from aplicacion.servicios.diagnostico_permisos import generar_informe
from aplicacion.servicios.diagnostico_papelera import ocultar_secretos
from aplicacion.interfaz.ayudas_contextuales import AyudaContextual


class DiagnosticoPermisos:
    """Contexto efímero del diagnóstico. no se guarda en configuración ni en cachés"""
    def _contexto_diagnostico(self):
        seleccion=self.tabla.selection()
        fila=self.datos.get(seleccion[0],{}) if len(seleccion)==1 else {}
        sesion=self.ejecutor.sesion
        
        return (self._huella_conexion(),sesion.generacion,self._identidad_verificada,self.var_biblioteca.get().strip(),fila.get('Ruta',''),fila.get('FileId',''),
                self._contexto_remoto_resultados_valido() if fila else True)

    def _crear_diagnostico_permisos(self,ventana,pestanas):
        panel=ttk.Frame(pestanas,padding=10);pestanas.add(panel,text='Diagnóstico de permisos')
        ventana.estado_diagnostico=tk.StringVar(ventana)
        ttk.Label(panel,textvariable=ventana.estado_diagnostico,wraplength=510,justify='left').pack(fill='x')
        botones=ttk.Frame(panel);botones.pack(fill='x',pady=6)
        ventana.comprobar_permisos=ttk.Button(botones,text='Comprobar permisos',command=self._comprobar_permisos)
        ventana.comprobar_permisos.pack(side='left')
        ventana.cancelar_diagnostico=ttk.Button(botones,text='Cancelar comprobación',command=self._cancelar_diagnostico)
        ventana.cancelar_diagnostico.pack(side='left',padx=5)
        ventana.informe_diagnostico=ScrolledText(panel,width=65,height=17,wrap='word')
        ventana.informe_diagnostico.pack(fill='both',expand=True)
        ventana.informe_diagnostico.configure(state='disabled')
        pie=ttk.Frame(panel);pie.pack(fill='x',pady=(6,0))
        ventana.copiar_diagnostico=ttk.Button(pie,text='Copiar informe',command=self._copiar_diagnostico)
        ventana.copiar_diagnostico.pack(side='left')
        ventana.exportar_diagnostico=ttk.Button(pie,text='Exportar informe TXT',command=self._exportar_diagnostico)
        ventana.exportar_diagnostico.pack(side='left',padx=5)
        ventana.contexto_diagnostico=None;ventana.texto_informe=''
        ventana.comprobar_permisos.ayuda_contextual=AyudaContextual(ventana.comprobar_permisos,'Consulta de solo lectura con la sesión existente. No conecta ni prueba operaciones de reciclado. Los resultados son orientativos.')
        ventana.informe_diagnostico.ayuda_contextual=AyudaContextual(ventana.informe_diagnostico,'Informe de permisos por recurso, ámbitos del token SharePoint y soporte CSOM. Un error no equivale a un permiso denegado.')
        
        def destruir(evento):
            
            if evento.widget is ventana:self._cancelar_diagnostico()
        
        ventana.bind('<Destroy>',destruir,add='+')
        
        # La asociación a la tabla vive mientras viva esta ventana
        identificador=self.tabla.bind('<<TreeviewSelect>>',lambda _evento:self._actualizar_diagnostico(),add='+')
        
        def liberar(evento):
            
            if evento.widget is ventana:
                try:
                    
                    if self.tabla.winfo_exists():self.tabla.unbind('<<TreeviewSelect>>',identificador)
                
                except tk.TclError:pass  # El intérprete puede estar cerrándose.
        
        ventana.bind('<Destroy>',liberar,add='+')
        self._actualizar_diagnostico()

    def _actualizar_diagnostico(self):
        ventana=getattr(self,'ventana_preferencias',None)
        
        if ventana is None or not ventana.winfo_exists() or not hasattr(ventana,'comprobar_permisos') or not ventana.comprobar_permisos.winfo_exists():return
        
        contexto=self._contexto_diagnostico()
        
        if ventana.contexto_diagnostico is not None and ventana.contexto_diagnostico!=contexto:
            
            ventana.contexto_diagnostico=None;ventana.texto_informe=''
            self._escribir_diagnostico('No comprobado: cambió la cuenta, el sitio, la biblioteca, el archivo o la sesión. Repite la comprobación.')
        
        activa=self._conexion_comprobada() and self.ejecutor.sesion.activa
        tarea=getattr(self,'_diagnostico_en_curso',None)
        habilitada=activa and not self.ocupado and tarea is None and self._tarea_carga is None
        ventana.comprobar_permisos.configure(state='normal' if habilitada else 'disabled')
        ventana.cancelar_diagnostico.configure(state='normal' if tarea is not None and not tarea['cancelacion'].is_set() else 'disabled')
        disponible=bool(ventana.texto_informe) and tarea is None
        
        for boton in (ventana.copiar_diagnostico,ventana.exportar_diagnostico):boton.configure(state='normal' if disponible else 'disabled')
        
        mensaje=('Cancelando comprobación…' if tarea is not None and tarea['cancelacion'].is_set() else
                 'Comprobación en curso (solo lectura)…' if tarea is not None else
                 'Sesión disponible. El diagnóstico no realiza modificaciones.' if activa else
                 'No comprobado: establece una conexión desde la ventana principal. Esta pestaña no inicia autenticaciones.')
        
        ventana.estado_diagnostico.set(mensaje)

    def _escribir_diagnostico(self,texto):
        ventana=self.ventana_preferencias
        campo=ventana.informe_diagnostico
        campo.configure(state='normal');campo.delete('1.0','end');campo.insert('1.0',texto);campo.configure(state='disabled')

    def _comprobar_permisos(self):
        """Valida también las llamadas directas.- nunca lanza un proceso nuevo"""
        ventana=getattr(self,'ventana_preferencias',None)
        
        if (ventana is None or not ventana.winfo_exists() or self.ocupado or
                getattr(self,'_diagnostico_en_curso',None) is not None or self._tarea_carga is not None or
                not self._conexion_comprobada() or not self.ejecutor.sesion.activa):
            

            self._actualizar_diagnostico();return False
        

        contexto=self._contexto_diagnostico()
        datos=dict(SiteUrl=self.var_sitio.get().strip(),ClientId=self.var_id_cliente.get().strip(),
                   Tenant=self.var_tenant.get().strip(),Authentication=self.var_autenticacion.get(),
                   ExpectedIdentity=self._identidad_verificada or '',Library=contexto[3],Action='DiagnosticoPermisos')
        
        if contexto[4] and contexto[6]:datos.update(Path=contexto[4],FileId=contexto[5])
        
        cancelacion=threading.Event()
        tarea={'ventana':weakref.ref(ventana),'contexto':contexto,'cancelacion':cancelacion}
        self._diagnostico_en_curso=tarea
        ventana.texto_informe='';ventana.contexto_diagnostico=None
        self._escribir_diagnostico('No comprobado: consultando permisos efectivos…')
        self._establecer_ocupado(True,'Comprobando permisos de SharePoint…')
        self._actualizar_diagnostico()
        ejecutable=self.var_ejecutable.get().strip()
        
        # El trabajador no retiene widgets ni la aplicación al cerrar preferencias
        sesion=self.ejecutor.sesion
        cola=self.cola
        
        def comprobar():
            
            try:
                
                codigo,respuesta=sesion.ejecutar(ejecutable,'diagnostico_permisos',datos,cancelacion)
                
                if not isinstance(respuesta,list) or len(respuesta)!=1 or not isinstance(respuesta[0],dict):
                    
                    raise RuntimeError('SharePoint no devolvió un diagnóstico válido. Consulta el registro de actividad.')
                
                informe=generar_informe(respuesta[0])
                error=None if codigo==0 else informe
            
            except Exception as exc:
                
                informe=None;error=ocultar_secretos(str(exc))
            
            cola.put(('diagnostico_permisos',tarea,informe,error))
        
        threading.Thread(target=comprobar,daemon=False,name='diagnostico-permisos').start()
        
        return True

    def _cancelar_diagnostico(self):
        tarea=getattr(self,'_diagnostico_en_curso',None)
        
        if tarea is not None:
            tarea['cancelacion'].set()
            self.var_estado.set('Cancelando diagnóstico…')
            self._actualizar_diagnostico()

    def _recibir_diagnostico(self,tarea,informe,error):
        
        if tarea is not getattr(self,'_diagnostico_en_curso',None):return
        
        self._diagnostico_en_curso=None
        
        if tarea['cancelacion'].is_set():
            
            mensaje='Diagnóstico cancelado; la conexión continúa activa.' if self._conexion_comprobada() else 'Diagnóstico cancelado; la sesión no está disponible.'
        
        else:
            
            mensaje='Diagnóstico finalizado con errores.' if error else 'Diagnóstico de permisos finalizado.'
        
        self._establecer_ocupado(False,mensaje)
        
        ventana=tarea['ventana']()
        
        if ventana is None or not ventana.winfo_exists():return
        
        if tarea['cancelacion'].is_set():
            
            self._escribir_diagnostico('No comprobado: diagnóstico cancelado; la conexión continúa activa.' if self._conexion_comprobada() else 'No comprobado: diagnóstico cancelado; la sesión no está disponible.')
        
        elif error and informe:
            
            ventana.texto_informe=informe
            ventana.contexto_diagnostico=self._contexto_diagnostico()
            self._escribir_diagnostico(informe)
            self._registrar('Diagnóstico de permisos: falló la comprobación de la sesión. Informe técnico disponible.\n')
        
        elif tarea['contexto']!=self._contexto_diagnostico():
            
            self._escribir_diagnostico('No comprobado: contexto modificado; se descarta el diagnóstico anterior.')
        
        elif error:
            
            ventana.contexto_diagnostico=tarea['contexto']
            ventana.texto_informe='Error durante la comprobación: '+error+'\nNo se ha confirmado ninguna denegación de permisos. Consulte también el registro de actividad.'
            self._escribir_diagnostico(ventana.texto_informe)
            self._registrar('Diagnóstico de permisos: '+error+'\n')
        
        else:
            
            ventana.contexto_diagnostico=tarea['contexto'];ventana.texto_informe=informe
            self._escribir_diagnostico(informe)
            self._registrar('Diagnóstico de permisos completado (solo lectura). Informe disponible en Preferencias.\n')
        
        self._actualizar_diagnostico()

    def _copiar_diagnostico(self):
        self._actualizar_diagnostico()
        ventana=self.ventana_preferencias
        
        if not ventana.texto_informe or getattr(self,'_diagnostico_en_curso',None) is not None:return
        
        self.clipboard_clear();self.clipboard_append(ventana.texto_informe)

    def _exportar_diagnostico(self):
        self._actualizar_diagnostico()
        ventana=self.ventana_preferencias
        
        if not ventana.texto_informe or getattr(self,'_diagnostico_en_curso',None) is not None:return
        
        ruta=filedialog.asksaveasfilename(parent=ventana,defaultextension='.txt',filetypes=[('Informe de texto','*.txt')],initialfile='diagnostico_permisos_sharepoint.txt')
        
        if not ruta:return
        
        try:
            
            if Path(ruta).exists() and not messagebox.askyesno('Sobrescribir informe','¿Deseas sobrescribir el informe existente?',parent=ventana,default='no'):return
            Path(ruta).write_text(ventana.texto_informe,encoding='utf-8-sig')
        
        except OSError as exc:messagebox.showerror('No se pudo exportar',ocultar_secretos(str(exc)),parent=ventana)
