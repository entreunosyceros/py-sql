"""Único responsable de habilitar operaciones según conexión, origen y caché.

Las trazas de los parámetros invalidan la comprobación remota, nunca la renuevan.
Solo el hilo principal usa este módulo. La integridad de la caché se valida en un trabajador antes de consultar. Un fallo retira inmediatamente la opción local.
"""
from tkinter import messagebox, ttk
from aplicacion.nucleo.estados import EstadoAplicacion, permisos_operaciones
from aplicacion.servicios.cache import sitio_normalizado
from aplicacion.interfaz.panel_cache import ORIGEN_LOCAL, ORIGEN_REMOTO


class ControlEstado:
    """Coordina permisos visuales e internos con un contexto remoto verificable"""
    def _inicializar_estado(self):
        self.estado_aplicacion = EstadoAplicacion.DESCONECTADO
        self._contexto_verificado = None
        self._sitio_papelera_efectivo = ''
        self._raiz_coleccion_papelera = ''
        self._contexto_conectando = None
        self._solicitud_conexion = None
        self._bibliotecas_verificadas = set()

    def _huella_conexion(self):
        return tuple(v.get().strip() for v in (self.var_sitio, self.var_id_cliente, self.var_tenant,
                     self.var_autenticacion, self.var_script, self.var_ejecutable))

    def _vigilar_estado(self):
        nombres = {str(v) for v in (self.var_sitio, self.var_id_cliente, self.var_tenant,
                   self.var_autenticacion, self.var_script, self.var_ejecutable)}
        self._controles_conexion = []
        
        def recoger(padre):
            for control in padre.winfo_children():
                
                if isinstance(control, (ttk.Entry, ttk.Combobox)) and str(control.cget("textvariable")) in nombres:
                    self._controles_conexion.append(control)
                recoger(control)
        
        recoger(self)
        
        for variable in (self.var_sitio, self.var_id_cliente, self.var_tenant,self.var_autenticacion, self.var_script, self.var_ejecutable):
            variable.trace_add('write', self._invalidar_conexion)
        
        self.var_biblioteca.trace_add('write', lambda *_: self._actualizar_estado_controles())
        self.var_origen.trace_add('write', lambda *_: self._actualizar_estado_controles())
        self._actualizar_estado_controles()

    def _invalidar_conexion(self, *_argumentos, conservar_sesion=False):
        if not conservar_sesion:
            self.ejecutor.sesion.actualizar_contexto(self._huella_conexion())
        
        self._solicitud_conexion = None
        self._contexto_verificado = None
        self._sitio_papelera_efectivo = ''
        self._raiz_coleccion_papelera = ''
        self._bibliotecas_verificadas.clear()
        self._identidad_verificada = None
        self.selector_biblioteca.configure(values=())
        
        if not self.ocupado:
            self.estado_aplicacion = EstadoAplicacion.DESCONECTADO
        self._actualizar_estado_controles()

    def _conexion_comprobada(self):
        return (self._contexto_verificado is not None and self._contexto_verificado == self._huella_conexion() and
                (not self.ejecutor.sesion.usada or self.ejecutor.sesion.activa))

    def _cache_disponible(self):
        """Disponibilidad conocida para este formulario; la lectura se revalida en el trabajador."""
        contexto, informacion = self._contexto_cache, self._informacion_cache
        
        if not contexto or not informacion:
            return False
        
        # Una selección local válida no depende del formulario SharePoint. La correspondencia remota se comprueba exclusivamente al operar allí.
        return bool(informacion.get('context') == contexto and self._cache_consultable(informacion))

    def _contexto_remoto_resultados_valido(self):
        """Inventario, autenticación propia y autorización remota son independientes"""
        if not self._conexion_comprobada() or not self._identidad_verificada:
            
            return False
        
        contexto = self._contexto_resultados
        
        if contexto:
            
            if contexto.get('portable_local') and not self._identidad_verificada:
                
                return False
            
            return (contexto['site_url'] == sitio_normalizado(self.var_sitio.get()) and
                self.var_biblioteca.get().strip().casefold() in (contexto['library_name'].casefold(), contexto.get('library_id','').casefold()) and
                (contexto.get('portable_local') or contexto.get('tenant','') == self.var_tenant.get().strip().casefold()))
        
        return not self.sitio_resultados or sitio_normalizado(self.sitio_resultados) == sitio_normalizado(self.var_sitio.get())

    def _permisos_actuales(self):
        biblioteca = self.var_biblioteca.get().strip().casefold() in self._bibliotecas_verificadas
        permisos = permisos_operaciones(self.estado_aplicacion, self.ocupado or getattr(self, '_dialogo_papelera_activo', False), self._conexion_comprobada(),
               biblioteca, self.var_origen.get() == ORIGEN_LOCAL, self._cache_disponible(), bool(self.datos))
        
        if self._intercambio_cache_activo is not None:
            
            permisos['desconectar'] = False  # Un trabajo local no representa una conexión SharPoin
        
        permisos['papelera'] = permisos['papelera'] and self._contexto_remoto_resultados_valido()
        
        return permisos

    def _exigir_conexion(self):
        """También valida llamadas directas: un botón deshabilitado no es una garantía"""
        if not self._conexion_comprobada() or self.var_biblioteca.get().strip().casefold() not in self._bibliotecas_verificadas:
            
            messagebox.showerror('Conexión no verificada', 'Inicia conexión y carga bibliotecas; selecciona una biblioteca válida antes de consultar o usar la papelera.')
            return False
        
        return True

    def _actualizar_estado_controles(self):
        """Único punto de habilitación de botones y selectores de operaciones"""
        if hasattr(self,'_actualizar_diagnostico'):self._actualizar_diagnostico()
        
        permisos = self._permisos_actuales()
        
        if getattr(self,'_preferencias_en_actualizacion',False):
            permisos['detener'] = False
            permisos['desconectar'] = False
        
        if hasattr(self,'var_sesion'):
            
            if self._conexion_comprobada():
                self.var_sesion.set(f'Sesión verificada · {self._identidad_verificada or "Usuario desconocido"} · {self.var_sitio.get().strip()}')
            
            elif self.estado_aplicacion == EstadoAplicacion.CONECTANDO:
                self.var_sesion.set('Sesión SharePoint: conectando…')
            
            else:
                self.var_sesion.set('Sesión SharePoint: '+self.ejecutor.sesion.estado)
        
        for nombre, permiso in (('boton_conectar','conectar'), ('boton_desconectar','desconectar'),
                ('boton_buscar','consultar'), ('boton_eliminar','papelera'), ('boton_detener','detener'),
                ('boton_limpiar','limpiar'), ('boton_estado_cache','origen'), ('boton_eliminar_cache_local','eliminar_cache')):
            
            control = getattr(self, nombre, None)
            
            if control is not None and control.winfo_exists():
                control.configure(state='normal' if permisos[permiso] else 'disabled')
        
        if hasattr(self, 'boton_abrir_papelera'):
            disponible,ayuda = self._estado_enlace_papelera()
            self.boton_abrir_papelera.configure(state='normal' if permisos['configurar'] and disponible else 'disabled')
            self.boton_abrir_papelera.ayuda_contextual.texto = ayuda
        
        if hasattr(self, 'boton_abrir_navegador'):
            self.boton_abrir_navegador.configure(state='normal' if permisos['papelera'] else 'disabled')
        
        self.selector_origen.configure(state='readonly' if permisos['origen'] else 'disabled',
            values=(ORIGEN_REMOTO,ORIGEN_LOCAL) if self._cache_disponible() else (ORIGEN_REMOTO,))
        
        self.selector_cache.configure(state='readonly' if permisos['origen'] and self.var_origen.get()==ORIGEN_LOCAL and self._perfiles_cache else 'disabled')
        
        if hasattr(self, 'menu_archivo'):
            
            for etiqueta, habilitada in (('Importar CSV como caché local…', permisos['configurar']),
                    ('Gestionar cachés locales…', permisos['configurar']),
                    ('Recuperar resultados parciales…', permisos['configurar']),
                    ('Preferencias…', self.estado_aplicacion!=EstadoAplicacion.CERRANDO and not self._dialogo_papelera_activo)):
                self.menu_archivo.entryconfigure(etiqueta, state='normal' if habilitada else 'disabled')
        
        if getattr(self, 'ventana_estado_cache', None) is not None and self.ventana_estado_cache.winfo_exists() and hasattr(self,'botones_gestion_cache'):
            informacion = self._informacion_gestor_cache()
            
            for indice, boton in enumerate(self.botones_gestion_cache):
                seleccion = informacion is not None and (indice == 3 or self._cache_consultable(informacion))
                boton.configure(state='normal' if permisos['configurar'] and seleccion else 'disabled')
        
        self.selector_biblioteca.configure(state='normal' if permisos['configurar'] else 'disabled')
        
        for control in getattr(self, '_controles_conexion', ()):
            estado = ('readonly' if isinstance(control, ttk.Combobox) else 'normal') if permisos['configurar'] else 'disabled'
            control.configure(state=estado)
        
        self.boton_script.configure(state='normal' if permisos['configurar'] else 'disabled')
        
        for botones in self.botones_fila.values():
            
            for boton in botones:
                boton.configure(state='normal' if permisos['papelera'] else 'disabled')
        
        salida = permisos['configurar'] and self.var_salida.get() in ('Archivo','Ambos')
        self.entrada_ruta.configure(state='normal' if salida else 'disabled')
        self.boton_ruta.configure(state='normal' if salida else 'disabled')

    def _cache_no_utilizable(self, motivo):
        """No conecta: retira el origen local y recalcula los permisos al detectar un fallo"""
        self._contexto_cache = None
        self._informacion_cache = None
        self.var_origen.set(ORIGEN_REMOTO)
        self._registrar('Caché local no disponible: '+motivo+'\n')
        self._actualizar_estado_controles()
