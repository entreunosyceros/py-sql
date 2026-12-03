"""Menú Archivo y ventanas de intercambio local"""
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from tkinter.scrolledtext import ScrolledText
from aplicacion.servicios.intercambio_cache import preparar_importacion, incorporar_importacion, actualizar_procedencia
from aplicacion.interfaz.ayudas_contextuales import AyudaContextual
from aplicacion.servicios.cache import ErrorCache
from aplicacion.nucleo.estados import EstadoAplicacion


class GestionCaches:
    """Importación en dos fases: validar, revisar/confirmar y publicar atómicamente"""
    def _iniciar_trabajo_cache(self, accion, funcion):
        if self.ocupado or self._dialogo_papelera_activo:
            return
        self._cancelacion_informe.set()
        self._cancelacion_informe = threading.Event()
        cancelacion = self._cancelacion_informe
        self._intercambio_cache_activo = cancelacion
        self.estado_aplicacion = EstadoAplicacion.PROCESANDO
        self._establecer_ocupado(True, {'preparar':'Validando CSV y metadatos…', 'importar':'Incorporando caché local…',
            'procedencia':'Actualizando procedencia…', 'renombrar':'Actualizando nombre…', 'eliminar':'Eliminando solo la caché local…'}[accion])
        
        def trabajo():
            
            try:
                
                datos = funcion(cancelacion)
                self.cola.put(('intercambio_cache', accion, datos, None, cancelacion))
            
            except Exception as error:
                
                self.cola.put(('intercambio_cache', accion, None, error, cancelacion))
        
        threading.Thread(target=trabajo, name='intercambio-cache', daemon=False).start()

    def _importar_csv_cache(self):
        
        if self.ocupado or self._dialogo_papelera_activo:
            
            return
        
        ruta = filedialog.askopenfilename(parent=self, title='Importar CSV como caché local',filetypes=[('Informe CSV','*.csv'),('Todos los archivos','*.*')])
        
        if not ruta:
            
            return
        
        self._iniciar_trabajo_cache('preparar', lambda cancelacion: preparar_importacion(ruta, cancelacion,
            
            lambda numero: self.cola.put(('log', f'Importación: {numero} registros leídos.\n'))))

    def _recibir_intercambio_cache(self, accion, datos, error, cancelacion):
        
        if self._cerrando_papelera or cancelacion is not self._intercambio_cache_activo:
            
            return
        
        self._intercambio_cache_activo = None
        self._establecer_ocupado(False)
        
        if cancelacion.is_set():
            self._registrar('Intercambio de caché cancelado. No se modificó SharePoint.\n')
            
            # Una publicación puede haber terminado justo antes de cancelar: descubrir el catálogo muestra lo realmente escrito sin inventar éxito ni borrarlo
            self._descubrir_cache(False)
            return
        
        if error:
            self._registrar(f'Caché local · {type(error).__name__}: {error}\n')
            messagebox.showerror('No se pudo completar la operación local', str(error), parent=self)
            
            if isinstance(error, ErrorCache) and accion != 'preparar' and accion != 'importar':
                self._cache_no_utilizable(str(error))
                self._descubrir_cache(False)
            
            return
        
        if accion == 'preparar':
            
            self._confirmar_importacion_cache(datos)
            
            return
        
        if accion == 'importar':
            
            self._contexto_cache = datos['context']
            self._informacion_cache = datos
            self._seleccion_cache_explicita = True
            
            # Publicar el catálogo visual antes de habilitar la consulta. Intentamos no esperar a una segunda lectura asíncrona para poder seleccionar el inventario
            self._perfiles_cache = [p for p in self._perfiles_cache if p['context'] != datos['context']] + [datos]
            self._catalogo_caches = [p for p in self._catalogo_caches if p['context'] != datos['context']] + [datos]
            self._actualizar_selector_cache()
            self._actualizar_estado_controles()
            self._registrar(f"Caché importada: {datos['record_count']} archivos; cobertura {datos['coverage']}. No se ha conectado a SharePoint.\n")
        
        elif accion == 'procedencia':
            informacion = datos['informacion']
            self._perfiles_cache = [p for p in self._perfiles_cache if p['context'] != datos['anterior']] + [informacion]
            self._catalogo_caches = [p for p in self._catalogo_caches if p['context'] != datos['anterior']] + [informacion]
            
            if self._contexto_cache == datos['anterior']:
                self._contexto_cache = informacion['context'];self._informacion_cache = informacion
                self._seleccion_cache_explicita = True
            
            if self._contexto_resultados == datos['anterior']:
                self._limpiar();self._contexto_resultados = None;self.sitio_resultados = None
            
            if datos['aviso']:
                
                messagebox.showwarning('Copia anterior conservada',datos['aviso'],parent=self)
            
            self._actualizar_selector_cache();self._actualizar_gestor_cache()
            self.var_estado.set('Procedencia actualizada. Ejecuta de nuevo la consulta local.')
        
        elif accion == 'eliminar':
            
            if self._contexto_cache == datos:
                self._cache_no_utilizable('Se eliminó la instantánea seleccionada, sin modificar SharePoint.')
        
        self._descubrir_cache(False)

    def _confirmar_importacion_cache(self, preparada):
        """Confirma el inventario sin exigir ni solicitar procedencia desconocida"""
        self._dialogo_papelera_activo = True
        self._actualizar_estado_controles()
        try:
            origen = dict(preparada['origen'])
            # La procedencia ausente no se solicita durante la importación
            # Puede completarse después en el gestor
            for clave in ('site_url', 'library_name', 'library_id', 'original_date'):
                
                origen.setdefault(clave, '')
            
            origen['display_name'] = origen.get('display_name') or preparada['source_name']
            texto = (f"Nombre: {origen['display_name']}\nSitio: {origen['site_url'] or 'Desconocido'}\nBiblioteca: {origen['library_name'] or 'Desconocida'}\n"
                f"Identificador de biblioteca: {origen.get('library_id') or 'No disponible'}\n"
                f"Fecha de los datos: {origen.get('original_date') or 'Desconocida'}\nRegistros: {len(preparada['filas'])}\n"
                f"Cobertura: {preparada['cobertura']}\nPrecisión: {preparada['precision']}\n"
                f"Procedencia: importada · {preparada['evidencia']}\n\n"
                'Se conservará el CSV original y se creará una instantánea independiente.\n'
                'La procedencia introducida no verifica el origen remoto ni concede permisos.\n'
                + ('Los resultados no representan necesariamente toda la biblioteca.\n' if preparada['cobertura']!='completa' else '') + '\n¿Incorporar esta caché local?')
            
            if not messagebox.askyesno('Confirmar importación de caché', texto, default='no', parent=self):
                return
        
        finally:
            
            self._dialogo_papelera_activo = False
            
            if not self._cerrando_papelera:
                
                self._actualizar_estado_controles()
        
        if not self._cerrando_papelera:
            
            self._iniciar_trabajo_cache('importar', lambda cancelacion: incorporar_importacion(self.cache, preparada, origen, cancelacion))

    def _gestionar_caches_locales(self):
        
        if self.ocupado or self._dialogo_papelera_activo:
            
            return
        
        existente = self.ventana_estado_cache
        
        if existente is not None and existente.winfo_exists():
            existente.lift()
            return
        
        ventana = self.ventana_estado_cache = tk.Toplevel(self)
        ventana.title('Gestionar cachés locales')
        ventana.geometry('1000x620')
        ventana.minsize(760,460)
        ventana.transient(self)
        marco = ttk.Frame(ventana, padding=12)
        marco.pack(fill='both', expand=True)
        vista = ttk.Frame(marco)
        vista.pack(fill='both',expand=True)
        self.tabla_caches = ttk.Treeview(vista, columns=('nombre','sitio','biblioteca','fecha','archivos','procedencia','cobertura'), show='headings', height=9)
        
        for clave, texto, ancho in (('nombre','Nombre',160),('sitio','Sitio',230),('biblioteca','Biblioteca',120),
                ('fecha','Fecha de los datos',150),('archivos','Archivos',70),('procedencia','Procedencia',90),('cobertura','Cobertura',90)):
            self.tabla_caches.heading(clave,text=texto);self.tabla_caches.column(clave,width=ancho)
        
        vertical=ttk.Scrollbar(vista,orient='vertical',command=self.tabla_caches.yview)
        vertical.pack(side='right',fill='y')
        self.tabla_caches.configure(yscrollcommand=vertical.set)
        self.tabla_caches.pack(fill='both', expand=True)
        barra = ttk.Scrollbar(marco, orient='horizontal', command=self.tabla_caches.xview)
        barra.pack(fill='x');self.tabla_caches.configure(xscrollcommand=barra.set)
        self.detalle_cache = ScrolledText(marco, wrap='word', height=8, font=('TkDefaultFont',10))
        self.detalle_cache.pack(fill='x', pady=8)
        self.tabla_caches.bind('<<TreeviewSelect>>', self._detalle_gestor_cache)
        botones=ttk.Frame(marco);botones.pack(fill='x')
        self.botones_gestion_cache=[]
        
        for titulo, comando in (('Seleccionar',self._seleccionar_gestor_cache),('Cambiar nombre',self._renombrar_cache),
                ('Editar procedencia…',self._editar_procedencia_cache),('Eliminar caché local',self._eliminar_gestor_cache)):
            
            boton=ttk.Button(botones,text=titulo,command=comando);boton.pack(side='left',padx=(0,6))
            self.botones_gestion_cache.append(boton)
            boton.ayuda_contextual=AyudaContextual(boton,'Opera sobre la instantánea local seleccionada, sin conectar ni modificar SharePoint. La procedencia es opcional e informativa. Los CSV se guardan desde Destino de los resultados en la ventana principal.')
        
        self.boton_eliminar_cache_local=self.botones_gestion_cache[-1]
        ttk.Button(botones,text='Cerrar',command=ventana.destroy).pack(side='right')
        ventana.bind('<Escape>',lambda evento: ventana.destroy())
        self._actualizar_gestor_cache()
        self._descubrir_cache(False)

    def _actualizar_gestor_cache(self):
        
        ventana = self.ventana_estado_cache
        
        if ventana is None or not ventana.winfo_exists():
            
            return
        

        seleccion = self.tabla_caches.selection()
        self.tabla_caches.delete(*self.tabla_caches.get_children())
        

        for informacion in self._catalogo_caches:
            
            clave=self.cache.clave(informacion['context'])
            self.tabla_caches.insert('', 'end', iid=clave, values=self._valores_cache(informacion))
        
        if seleccion and self.tabla_caches.exists(seleccion[0]):
            
            self.tabla_caches.selection_set(seleccion)
        
        elif self._contexto_cache and self.tabla_caches.exists(self.cache.clave(self._contexto_cache)):
            
            self.tabla_caches.selection_set(self.cache.clave(self._contexto_cache))
        

        self._detalle_gestor_cache()

    def _informacion_gestor_cache(self):
        
        seleccion=self.tabla_caches.selection()
        
        return next((p for p in self._catalogo_caches if seleccion and self.cache.clave(p['context'])==seleccion[0]),None)

    def _detalle_gestor_cache(self, evento=None):
        
        informacion=self._informacion_gestor_cache()
        
        texto=self._resumen_cache(informacion) if informacion else 'Selecciona una instantánea local.'
        
        if informacion:
            texto += ('\nNo utilizable: '+informacion['error'] if informacion.get('valid') is False else '')
            texto += '\nGUID de biblioteca: '+informacion['context'].get('library_id','')+'\nFecha de importación: '+str(informacion.get('imported_at') or '')+'\nEsquema: '+str(informacion.get('schema_version',''))
            texto += '\nEvidencia de procedencia: '+informacion.get('origin_evidence','Consulta propia')+'\nPrecisión: '+informacion.get('precision','Bytes originales cuando están disponibles')
        
        self.detalle_cache.configure(state='normal');self.detalle_cache.delete('1.0','end')
        self.detalle_cache.insert('1.0',texto);self.detalle_cache.configure(state='disabled')
        self._actualizar_estado_controles()

    def _seleccionar_gestor_cache(self):
        
        if self.ocupado or self._dialogo_papelera_activo:
            
            return
        
        informacion=self._informacion_gestor_cache()
        
        if informacion:
            
            self._seleccionar_informacion_cache(informacion)

    

    def _eliminar_gestor_cache(self):
        if self.ocupado or self._dialogo_papelera_activo:
            return
        
        informacion = self._informacion_gestor_cache()
        
        if informacion is not None:
            
            if self._cache_consultable(informacion):
                self._seleccionar_gestor_cache();self._eliminar_cache_local()
            
            elif messagebox.askyesno('Eliminar caché local no utilizable', 'Se eliminará solo la copia local dañada seleccionada. No se modifica SharePoint. ¿Continuar?', default='no',parent=self):
                
                def eliminar(cancelacion):
                    
                    if cancelacion.is_set():
                        
                        raise InterruptedError('Eliminación cancelada.')
                    
                    self.cache.eliminar(informacion['context'])
                    
                    return informacion['context']
                
                self._iniciar_trabajo_cache('eliminar',eliminar)

    def _renombrar_cache(self):
        if self.ocupado or self._dialogo_papelera_activo:
            return
        
        informacion=self._informacion_gestor_cache()
        
        if not informacion or not self._cache_consultable(informacion):
            return
        
        nombre=simpledialog.askstring('Nombre de la caché','Nombre descriptivo:',parent=self.ventana_estado_cache,initialvalue=self._valores_cache(informacion)[0])
        
        if nombre is not None:
            self._iniciar_trabajo_cache('renombrar', lambda cancelacion: self.cache.renombrar(informacion['context'],nombre))

    def _editar_procedencia_cache(self):
        """Completa datos informativos. NO MODIFICA NI VERIFICA la conexión configurada"""
        if self.ocupado or self._dialogo_papelera_activo:
            
            return
        
        informacion = self._informacion_gestor_cache()
        
        if not informacion or not self._cache_consultable(informacion):
            
            return
        
        contexto = informacion['context']
        cambios = {}
        
        self._dialogo_papelera_activo = True
        self._actualizar_estado_controles()
        
        try:
            
            for clave,titulo in (('site_url','URL HTTPS del sitio'),('library_name','Biblioteca'),('library_id','GUID de biblioteca'),('original_date','Fecha de consulta ISO 8601')):
                inicial = contexto.get(clave,'') if clave != 'original_date' else (informacion.get('original_date','') if informacion.get('provenance')=='importada' else informacion.get('generated_at',''))
                valor = simpledialog.askstring('Procedencia informativa (opcional)',titulo+':\nDeja vacío si se desconoce. No concede permisos remotos.',parent=self.ventana_estado_cache,initialvalue=inicial)
                
                if valor is None:
                    return
                
                cambios[clave] = valor
            
            if not messagebox.askyesno('Guardar procedencia', 'Se actualizarán únicamente los metadatos del inventario local.\nNo se verificará SharePoint ni se concederán permisos. ¿Guardar?',default='no',parent=self):
                return
        
        finally:
            
            self._dialogo_papelera_activo = False
            
            if not self._cerrando_papelera:
                
                self._actualizar_estado_controles()
        
        if not self._cerrando_papelera:
            
            self._iniciar_trabajo_cache('procedencia',lambda cancelar:actualizar_procedencia(self.cache,contexto,cambios,cancelar))
