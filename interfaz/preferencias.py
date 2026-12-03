"""Preferencias de presentación: borrador y aplicación local sin red
"""
import threading
import tkinter as tk
from tkinter import ttk
from aplicacion.configuracion import COLUMNAS
from aplicacion.nucleo.estados import EstadoAplicacion
from aplicacion.nucleo.modelos import estadisticas_historial
from aplicacion.nucleo.inventarios import ResultadosPreparados
from aplicacion.nucleo.filtros import filtrar_resultados
from aplicacion.interfaz.textos_ayuda import obtener_ayudas_cabeceras, ayuda_filtro_historial

NOTA_HISTORIAL = (
    'Al desactivar esta opción, el tamaño del historial puede ser inferior al tamaño actual del archivo, '
    'incluso ser de 0 MB si no existen versiones anteriores. Este comportamiento es correcto y no representa un error de cálculo.\n\n'
    'El tamaño total, la diferencia total y el número de versiones no se ven afectados por esta preferencia.'
)



class Preferencias:
    """Borrador independiente: Cancelar, Escape y X nunca aplican cambios"""
    def _titulo_historial(self, clave, titulo):
        
        if clave == 'TamanoVersionesMB':
            
            return 'Tamaño historial '+('completo' if self.var_incluir_actual_historial.get() else 'anterior')+' (MB)'
        
        return titulo

    def _actualizar_textos_historial(self):
        incluir = self.var_incluir_actual_historial.get()
        self.tabla.heading('TamanoVersionesMB',text=self._titulo_historial('TamanoVersionesMB',''))
        self.etiqueta_detalle_historial.configure(text='Historial '+('completo' if incluir else 'anterior')+' (MB):')
        self.etiqueta_filtro_historial.configure(text='Historial '+('completo' if incluir else 'anterior')+' mínimo (MB)')
        self.ayuda_cabeceras.ocultar()
        self.ayuda_cabeceras.textos = obtener_ayudas_cabeceras(incluir)
        entrada = self.campos_filtro.get(str(self.var_min_mb))
        
        if entrada is not None and hasattr(entrada,'ayuda_contextual'):
            
            entrada.ayuda_contextual.texto = ayuda_filtro_historial(incluir)

    def _mostrar_preferencias(self):
        
        if self._dialogo_papelera_activo or self._cerrando_papelera:
            
            return
        
        existente = getattr(self,'ventana_preferencias',None)
        
        if existente is not None and existente.winfo_exists():
            
            existente.lift();return
        
        ventana = self.ventana_preferencias = tk.Toplevel(self)
        ventana.title('Preferencias');ventana.transient(self);ventana.resizable(False,False)
        marco = ttk.Frame(ventana,padding=12);marco.pack(fill='both',expand=True)
        pestanas = ttk.Notebook(marco);pestanas.pack(fill='both',expand=True)
        calculo = ttk.Frame(pestanas);pestanas.add(calculo,text='Cálculo de tamaños')
        papelera = ttk.Frame(pestanas);pestanas.add(papelera,text='Papelera de SharePoint')
        seccion = ttk.LabelFrame(calculo,text='Cálculo de tamaños',style='Seccion.TLabelframe',padding=10)
        seccion.pack(fill='both',expand=True)
        borrador = ventana.incluir_actual = tk.BooleanVar(ventana,value=self.var_incluir_actual_historial.get())
        ventana.casilla = ttk.Checkbutton(seccion,text='Incluir la versión actual en el tamaño del historial',variable=borrador)
        ventana.casilla.pack(anchor='w')
        ttk.Label(seccion,text='Nota sobre el cálculo del historial',font=self.fuente_cabecera_seccion).pack(anchor='w',pady=(10,0))
        ventana.nota = ttk.Label(seccion,text=NOTA_HISTORIAL,wraplength=510,justify='left')
        ventana.nota.pack(fill='x',pady=(4,10))
        self._crear_preferencias_papelera(ventana,papelera)
        self._crear_diagnostico_permisos(ventana,pestanas)
        depuracion=ttk.Frame(pestanas,padding=10);pestanas.add(depuracion,text='Depuración')
        ventana.debug=tk.BooleanVar(ventana,value=self.var_debug.get())
        ventana.detallado=tk.BooleanVar(ventana,value=self.var_registro_detallado.get())
        ventana.desplazamiento=tk.BooleanVar(ventana,value=self.var_desplazamiento_registro.get())
        
        from aplicacion.interfaz.ayudas_contextuales import AyudaContextual
        
        for texto,variable,ayuda in (('Habilitar modo Debug',ventana.debug,'Muestra los siguientes eventos técnicos por archivo. No reinicia la consulta ni cambia los contadores.'),('Guardar registro detallado en disco',ventana.detallado,'Conserva DEBUG aunque no se muestre en pantalla. Rotación: ocho copias de 10 MB. Puede contener nombres y rutas corporativos, nunca credenciales.'),('Desplazamiento automático del registro',ventana.desplazamiento,'Desplaza el registro al final al recibir nuevas líneas. Desactívalo para leer entradas anteriores.')):
            control=ttk.Checkbutton(depuracion,text=texto,variable=variable);control.pack(anchor='w',pady=6)
            control.ayuda_contextual=AyudaContextual(control,ayuda)
            ttk.Label(depuracion,text=ayuda,wraplength=510,justify='left').pack(fill='x')
        
        ttk.Label(depuracion,text='Los contadores y checkpoints siempre funcionan. Los errores y avisos permanecen visibles. El registro normal se conserva con retención limitada; el detalle es opcional.',wraplength=510).pack(fill='x',pady=10)
        
        if self.ocupado:
            
            for pagina in pestanas.tabs():
                
                if pagina!=str(depuracion):pestanas.tab(pagina,state='disabled')
            
            pestanas.select(depuracion)
        
        error = ventana.error = tk.StringVar(ventana)
        ttk.Label(marco,textvariable=error,wraplength=510).pack(fill='x',pady=(6,0))
        botones = ttk.Frame(marco);botones.pack(fill='x',pady=(8,0))
        
        def cancelar(_evento=None):
            ventana.grab_release();ventana.destroy()
        
        def guardar():
            
            if self._dialogo_papelera_activo or self._cerrando_papelera:
                
                error.set('Espera a que termine la operación actual.');return
            
            if self.ocupado or self._tarea_carga is not None:
            
                self.var_debug.set(ventana.debug.get());self.var_registro_detallado.set(ventana.detallado.get());self.var_desplazamiento_registro.set(ventana.desplazamiento.get())
                self.gestor_registro.configurar(self.var_debug.get(),self.var_registro_detallado.get())
                self._guardar_config()
                
                if getattr(self,'_diagnostico_en_curso',None) is None:cancelar()
                else:error.set('Preferencias de depuración guardadas; la comprobación continúa.')
                
                return
            
            nuevo = borrador.get()
            cambio = nuevo != self.var_incluir_actual_historial.get()
            
            try:
                configuracion_papeleras,predeterminada = self._validar_borrador_papeleras(ventana)
                filtros = self._capturar_filtros_resultados() if cambio else None
            
            except (ValueError,tk.TclError) as exc:
                
                error.set(str(exc));return
            
            self.var_debug.set(ventana.debug.get());self.var_registro_detallado.set(ventana.detallado.get());self.var_desplazamiento_registro.set(ventana.desplazamiento.get())
            self.gestor_registro.configurar(self.var_debug.get(),self.var_registro_detallado.get())
            self.var_incluir_actual_historial.set(nuevo)
            self._preferencias_papeleras = configuracion_papeleras
            self.var_papelera_predeterminada.set(predeterminada)
            self._guardar_config()
            cancelar()
            self._actualizar_estado_controles()
            
            if cambio:
                
                self._aplicar_preferencia_historial(dict(filtros,incluir_version_actual_en_historial=nuevo))
        
        ventana.guardar = ttk.Button(botones,text='Guardar preferencias',command=guardar)
        ventana.guardar.pack(side='right')
        ventana.cancelar = ttk.Button(botones,text='Cancelar',command=cancelar)
        ventana.cancelar.pack(side='right',padx=(0,8))
        ventana.protocol('WM_DELETE_WINDOW',cancelar);ventana.bind('<Escape>',cancelar)
        ventana.grab_set();ventana.cancelar.focus_set()

    def _aplicar_preferencia_historial(self, filtros):
        """Reaplica sobre el inventario completo disponible, sin exportar ni tocar cachés"""
        self._actualizar_textos_historial()
        self._filtros_resultados = filtros
        originales = self._inventario_resultados or list(self.datos.values())
        
        if not originales:
            self._mostrar_detalle();self._actualizar_estado_resultados();return
        
        self._preferencias_en_actualizacion = True
        self._cancelacion_informe = cancelacion = threading.Event()
        self._establecer_ocupado(True,'Aplicando preferencias al inventario disponible...')
        
        def preparar():
            
            try:
                
                todas = filtrar_resultados(originales,filtros,cancelacion,aplicar_limite=False)
                
                from aplicacion.nucleo.ordenacion import ordenar_y_limitar_resultados
                
                filas = ordenar_y_limitar_resultados(todas,filtros,cancelacion)
                estadisticas = estadisticas_historial(filas,filtros.get('incluir_version_actual_en_historial',True))
                self.cola.put(('preferencias_recalculadas',ResultadosPreparados(filas,estadisticas),len(todas),cancelacion))
            
            except Exception as exc:
                
                self.cola.put(('preferencias_recalculadas',None,str(exc),cancelacion))
        
        threading.Thread(target=preparar,daemon=False).start()

    def _recibir_preferencias_recalculadas(self, filas, cantidad, cancelacion):
        
        if cancelacion is not self._cancelacion_informe or cancelacion.is_set() or self.estado_aplicacion == EstadoAplicacion.CERRANDO:
            
            return
        
        if filas is None:
            
            self._preferencias_en_actualizacion = False
            self.var_incluir_actual_historial.set(not self.var_incluir_actual_historial.get())
            self._guardar_config();self._actualizar_textos_historial()
            self._establecer_ocupado(False)
            self._registrar('No se pudo aplicar la preferencia; se conserva la anterior: '+cantidad+'\n')
            
            return
        
        estadisticas = getattr(filas,'estadisticas',None)
        self._coincidencias_actuales = cantidad
        self._refrescar_historial = True
        
        def terminado():
            
            columna = self._filtros_resultados.get('ordenar_por')
            descendente = self._filtros_resultados.get('descendente',True)
            
            for clave,titulo,_ancho,_alineacion in COLUMNAS:
                
                indicador = (' ▼' if descendente else ' ▲') if clave == columna else ''
                self.tabla.heading(clave,text=self._titulo_historial(clave,titulo)+indicador)
            
            if columna:
                
                self.orden_inverso[columna] = not descendente
            
            self._refrescar_historial = False
            self._preferencias_en_actualizacion = False
            self._establecer_ocupado(False)
        
        self._sincronizar_resultados(filas,terminado,estadisticas=estadisticas)
