"""Catálogos locales independiente de la autenticación SharePoint.

Los metadatos ddescriben procedencia/cobertura, nca conceden permisos remotos.
Las ventanas y controles solo se modifican desde el hilo principal.
"""
from __future__ import annotations
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from aplicacion.interfaz.ayudas_contextuales import AyudaContextual
from aplicacion.servicios.cache import CacheCSV, sitio_normalizado
from aplicacion.utilidades.fechas import formatear_fecha_modificacion
from aplicacion.interfaz.gestion_caches import GestionCaches

ORIGEN_REMOTO = 'SharePoint — Consulta en directo'
ORIGEN_LOCAL = 'Caché local — Consulta sin conexión'


class PanelCache(GestionCaches):
    """Gestiona la selección local, las revisiones de contexto y su diálogo de estado"""
    def _inicializar_cache(self):
        """Crear el servicio no escribe ficheros ni abre conexiones remotas"""
        self.cache = CacheCSV()
        self._contexto_cache = None
        self._contexto_resultados = None
        self._informacion_cache = None
        self._perfiles_cache = []
        self._catalogo_caches = []
        self._revision_cache = 0
        self._identidad_verificada = None
        self.ventana_estado_cache = None
        self.var_origen = tk.StringVar(value=ORIGEN_REMOTO)
        self.var_usuario_cache = tk.StringVar()
        self.var_cache_seleccionada = tk.StringVar()
        self.var_resumen_cache = tk.StringVar(value='Sin caché. Importa un CSV desde Archivo.')
        self._seleccion_cache_explicita = False
        self._intercambio_cache_activo = None

    def _crear_controles_cache(self, padre):
        """Un origen visible junto al destino, el estado completo se abre bajo demanda"""
        fila = ttk.Frame(padre)
        fila.grid(row=0, column=0, columnspan=4, sticky='ew', pady=(6, 0))
        self.selector_origen = ttk.Combobox(fila, textvariable=self.var_origen, state='readonly', width=22,
                                          values=(ORIGEN_REMOTO, ORIGEN_LOCAL))
        fila.columnconfigure(0, weight=1)
        self.selector_origen.grid(row=0, column=0, sticky='ew')
        self.selector_origen.bind('<<ComboboxSelected>>', self._cambiar_origen)
        self.boton_estado_cache = ttk.Button(fila, text='Estado caché', command=self._mostrar_estado_cache)
        self.boton_estado_cache.grid(row=0, column=1, sticky='e', padx=(6, 0))
        self.boton_estado_cache.ayuda_contextual = AyudaContextual(self.boton_estado_cache,
            'Abre el mismo gestor que Archivo: inventarios propios e importados, nombre, sitio, biblioteca, fecha, archivos, procedencia y cobertura. Seleccionar, renombrar, completar procedencia o eliminar copias locales no conecta ni modifica SharePoint.')
        self.selector_origen.ayuda_contextual = AyudaContextual(self.selector_origen,
            'Puedes generar una caché mediante SharePoint o importar un CSV desde Archivo, sin conexión. Las instantáneas parciales o desconocidas no representan necesariamente toda la biblioteca. Se valida su integridad antes de consultar.')
        
        ttk.Label(padre,text="Caché local seleccionada:",font=self.fuente_cabecera_seccion).grid(row=1,column=0,columnspan=4,sticky="w",pady=(4,0))
        self.selector_cache = ttk.Combobox(padre, textvariable=self.var_cache_seleccionada, state='disabled', width=25)
        self.selector_cache.grid(row=2,column=0,columnspan=4,sticky='ew',pady=(3,0))
        self.selector_cache.bind('<<ComboboxSelected>>',self._cambiar_cache_seleccionada)
        self.selector_cache.ayuda_contextual=AyudaContextual(self.selector_cache,
            'Selecciona el inventario local que quieres consultar, generado por la aplicación o importado desde un CSV.\nSe habilita al elegir Caché local como origen y existir una caché válida.\nDespués pulsa Ejecutar búsqueda para aplicar los filtros. La selección no inicia consultas ni conexiones a SharePoint y conserva el destino de los resultados.\nEl resumen inferior muestra nombre, fecha, número de archivos, procedencia y cobertura. Puedes importar y gestionar inventarios desde el menú Archivo.')
        self.etiqueta_resumen_cache = ttk.Label(padre,textvariable=self.var_resumen_cache,width=1,anchor='w',justify='left')
        self.etiqueta_resumen_cache.grid(row=3,column=0,columnspan=4,sticky='ew',pady=(3,0))
        self.etiqueta_resumen_cache.bind('<Configure>',lambda evento:self.etiqueta_resumen_cache.configure(wraplength=max(180,evento.width)))
        self.etiqueta_resumen_cache.ayuda_contextual=AyudaContextual(self.etiqueta_resumen_cache,'Inventario local: no autentica ni concede permisos sobre SharePoint.')
        
        for variable in (self.var_sitio, self.var_biblioteca, self.var_tenant):
            # El cambio de contexto solo programa lecturas locales. NO hay sincronización remota automática
            variable.trace_add('write', self._marcar_contexto_cache)
        
        self.selector_biblioteca.bind('<<ComboboxSelected>>', lambda _evento: self._descubrir_cache(True), add='+')

    @staticmethod
    def _cache_consultable(informacion):
        """Los informes antiguos importados permiten leer campos compatibles, no inventarlos"""
        return (informacion.get('valid') is not False and informacion.get('coverage') in ('completa','parcial','desconocida') and
            (not informacion.get('pending_records') or (informacion['context'].get('portable_local') and
             informacion.get('pending_records') == informacion.get('legacy_records', 0))))

    def _marcar_contexto_cache(self, *_argumentos):
        """Editar la conexión no altera inventarios ni dispara lecturas masivas del catálogo"""
        self._actualizar_estado_controles()

    def _descubrir_cache(self, preferir=False):
        """Valida todas las instantáneas del usuario en segundo plano. No autentica"""
        self._revision_cache += 1
        revision = self._revision_cache
        
        def trabajo():
            
            try:
                
                avisos=[]
                perfiles=self.cache.todas(avisos, incluir_invalidas=True)
                self.cola.put(('cache_disponible',revision,perfiles,preferir,avisos))
            
            except Exception as error:
                
                self.cola.put(('cache_disponible',revision,[],preferir,[str(error)]))
        
        threading.Thread(target=trabajo,daemon=True).start()

    def _recibir_perfiles_cache(self, revision, perfiles, preferir, avisos=()):
        
        if revision != self._revision_cache:
            
            return
        
        for aviso in dict.fromkeys(avisos):
            
            self._registrar('Caché no utilizable: '+aviso+'\n')
        
        self._catalogo_caches = list(perfiles)
        perfiles=[p for p in perfiles if self._cache_consultable(p)]
        self._perfiles_cache=perfiles
        elegido=next((p for p in perfiles if p['context']==self._contexto_cache),None)
        
        if elegido is None:
            
            compatibles=[p for p in perfiles if p['context']['site_url']==sitio_normalizado(self.var_sitio.get()) and
                self.var_biblioteca.get().casefold() in (p['context']['library_name'].casefold(),p['context'].get('library_id','').casefold())]
            
            elegido=next((p for p in compatibles if p['context'].get('user_identity')==self.var_usuario_cache.get()),None) or (compatibles[0] if compatibles else perfiles[0] if perfiles else None)
        
        if elegido:
            self.cache.seleccionar_inventario(elegido['context'])
            self._contexto_cache=elegido['context'];self._informacion_cache=elegido
            self.var_usuario_cache.set(elegido['context'].get('user_identity',''))
            self._seleccion_cache_explicita=True
            # Importar y descubrir nunca cambian el origen. Una elección orresponde exclusivamente al usuario
        else:
            self.cache.seleccionar_inventario(None)
            self._contexto_cache=None;self._informacion_cache=None
            
            if self.var_origen.get()==ORIGEN_LOCAL:
                
                self.var_origen.set(ORIGEN_REMOTO)
                self._registrar('No queda ninguna caché válida. Puedes importar desde Archivo o consultar SharePoint.\n')
        
        self._actualizar_selector_cache()
        self._actualizar_gestor_cache()
        self._actualizar_estado_controles()

    def _valores_cache(self, informacion):
        contexto=informacion['context']
        fecha=(informacion.get('original_date') if informacion.get('provenance')=='importada' else informacion.get('generated_at'))
        
        return (informacion.get('display_name') or contexto['library_name'] or 'Inventario sin nombre',contexto['site_url'],contexto['library_name'],
                formatear_fecha_modificacion(fecha) or 'Desconocida',informacion.get('record_count',''),
                informacion.get('provenance') or 'local',informacion.get('coverage','desconocida') + (' (no utilizable)' if informacion.get('valid') is False else ''))

    def _resumen_cache(self, informacion):
        if not informacion:
            
            return 'Sin caché. Importa un CSV desde Archivo.'
        
        nombre,sitio,biblioteca,fecha,archivos,procedencia,cobertura=self._valores_cache(informacion)
        
        return (f"{nombre} · Sitio: {sitio or 'Desconocido'} · Biblioteca: {biblioteca or 'Desconocida'} · Fecha: {fecha} · "
            f'Archivos: {archivos} · Procedencia: {procedencia} · Cobertura: {cobertura}' +
            ('\nAviso: estos datos no representan necesariamente todos los archivos de la biblioteca.' if cobertura!='completa' else ''))

    def _actualizar_selector_cache(self):
        nombres=[f"{self._valores_cache(p)[0]} · {self._valores_cache(p)[3]} · {self.cache.clave(p['context'])[:8]}" for p in self._perfiles_cache]
        self.selector_cache.configure(values=nombres)
        posicion=next((i for i,p in enumerate(self._perfiles_cache) if p['context']==self._contexto_cache),-1)
        self.var_cache_seleccionada.set(nombres[posicion] if posicion>=0 else '')
        self.var_resumen_cache.set(self._resumen_cache(self._informacion_cache))
        self.etiqueta_resumen_cache.ayuda_contextual.texto = self.var_resumen_cache.get()+'\nLos metadatos son informativos: no autentican al usuario ni conceden permisos remotos.'
        self.boton_estado_cache.configure(text='Estado caché' if self._informacion_cache else 'Sin caché válida')

    def _seleccionar_informacion_cache(self, informacion):
        if self.ocupado or self._dialogo_papelera_activo or not self._cache_consultable(informacion):
            
            return
        
        self.cache.seleccionar_inventario(informacion['context'])
        self._contexto_cache=informacion['context'];self._informacion_cache=informacion
        self._seleccion_cache_explicita=True
        self._actualizar_selector_cache();self._actualizar_estado_controles()

    def _cambiar_cache_seleccionada(self, evento=None):
        
        posicion=self.selector_cache.current()
        
        if 0<=posicion<len(self._perfiles_cache):
            self._seleccionar_informacion_cache(self._perfiles_cache[posicion])

    def _cambiar_origen(self, _evento=None):
        
        """Cambiar de origen no conecta ni ejecuta scripts"""
        
        if self.var_origen.get() == ORIGEN_LOCAL and not self._cache_disponible():
        
            self.var_origen.set(ORIGEN_REMOTO)
            messagebox.showinfo('Caché no disponible', 'No existe un índice compatible seleccionado. Ejecuta una consulta en SharePoint o revisa Estado caché.')
        
        if self.var_origen.get() == ORIGEN_LOCAL:
            
            self._registrar('Origen local: instantánea histórica. Los permisos y archivos pueden haber cambiado; no se consulta SharePoint.\n')

    def _mostrar_estado_cache(self):
        """El botón anterior reutiliza el mismo gestor que Archivo, sin duplicar ventanas"""
        self._gestionar_caches_locales()

    def _eliminar_cache_local(self, ventana=None):
        
        contexto=self._contexto_cache
        
        if self.ocupado or self._dialogo_papelera_activo or not contexto or not self._cache_disponible():
            
            return
        
        if not messagebox.askyesno('Eliminar caché local','Se borrará solo la instantánea local seleccionada. No se modifica SharePoint. ¿Continuar?',default='no',parent=self):
            
            return
        
        def trabajo(cancelacion):
            
            if cancelacion.is_set():
                
                raise InterruptedError('Eliminación cancelada.')
            
            self.cache.eliminar(contexto)
            return contexto
        
        self._iniciar_trabajo_cache('eliminar',trabajo)
