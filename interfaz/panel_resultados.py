"""Panel especializado extraído de la interfaz existente"""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk
from aplicacion.interfaz.textos_ayuda import obtener_ayudas_cabeceras
from aplicacion.interfaz.enlaces_papelera import preguntar_nivel_papelera
from aplicacion.utilidades.papeleras import NIVELES_PAPELERA
from aplicacion.interfaz.ayudas_contextuales import AyudaContextual, AyudaCabeceras
from aplicacion.nucleo.inventarios import registro_validado
from aplicacion.configuracion import ALTO_FILA_TABLA, COLOR_FILA_ALTERNA, COLUMNAS, COLUMNAS_NUMERICAS, COLUMNAS_TAMANO, TEXTO_ELIMINAR, ORDENES_RESULTADOS, SENTIDOS_RESULTADOS
from aplicacion.nucleo.modelos import normalizar_fila, estadisticas_historial, valor_resultado
from aplicacion.utilidades.formato import formatear_tamano
from aplicacion.nucleo.ordenacion import ordenar_y_limitar_resultados
from aplicacion.utilidades.fechas import formatear_fecha_modificacion
from aplicacion.utilidades.enlaces import construir_enlace_archivo


class PanelResultados:
    """Agrupa controles y eventos de este panel; comparte el estado de Aplicacion"""

    def _crear_pestana_resultados(self):
        """Pestaña con la tabla de archivos y el panel de detalle del archivo seleccionado
        """
        marco = ttk.Frame(self.pestanas, padding=4)
        self.pestanas.add(marco, text="Resultados")

        # --- Tabla (ttk.Treeview) -------
        contenedor = ttk.Frame(marco)
        claves = [c[0] for c in COLUMNAS]

        # show="headings" -> sin columna de árbol a la izquierda. encabezados
        # selectmode="extended" -> permite selección múltiple (Ctrl/Mayús)
        
        self.tabla = ttk.Treeview(contenedor, columns=claves, show="headings", selectmode="extended", height=5)
        
        for clave, titulo, ancho, alinear in COLUMNAS:

            # Cada encabezado ordena al hacer clic (lambda con default arg = captura correcta)
            self.tabla.heading(clave, text=titulo, command=lambda c=clave: self._ordenar(c))
            
            # Solo "Ruta" se estira al redimensionar (stretch=True)
            self.tabla.column(clave, width=ancho, anchor=alinear, stretch=(clave == "Ruta"))
        
        self.tabla.tag_configure("par", background=COLOR_FILA_ALTERNA)
        self.tabla.tag_configure("pendiente", foreground="#9c4000", background="#fff0cf")  # Filas pares
        barra_v = ttk.Scrollbar(contenedor, orient="vertical", command=self.tabla.yview)
        barra_h = ttk.Scrollbar(contenedor, orient="horizontal", command=self.tabla.xview)
        
        def desplazamiento(barra, inicio, fin):
            
            barra.set(inicio, fin)
            
            if hasattr(self, "ayuda_cabeceras"):
                self.ayuda_cabeceras.ocultar()
            
            self._programar_botones()
        
        self.tabla.configure(
            yscrollcommand=lambda a, b: desplazamiento(barra_v, a, b),
            xscrollcommand=lambda a, b: desplazamiento(barra_h, a, b))
        
        for evento in ("<Configure>", "<Map>", "<Unmap>"):
            self.tabla.bind(evento, self._programar_botones, add="+")
        
        self.pestanas.bind("<<NotebookTabChanged>>", self._programar_botones, add="+")
        self.tabla.grid(row=0, column=0, sticky="nsew")
        barra_v.grid(row=0, column=1, sticky="ns")
        barra_h.grid(row=1, column=0, sticky="ew")
        contenedor.rowconfigure(0, weight=1)
        contenedor.columnconfigure(0, weight=1)

        # Eventos de la tabla
        self.tabla.bind("<<TreeviewSelect>>", self._mostrar_detalle)   # Selección -> detalle
        self.tabla.bind("<ButtonRelease-1>", self._clic_tabla)   # Clic -> ¿fue en Acción?
        self.tabla.bind("<Motion>", self._cursor_tabla)      # Cursor mano sobre Acción
        self.tabla.bind("<Delete>", lambda _evento: self._eliminar(self.tabla.selection()))
        self.tabla.bind("<Double-1>", self._doble_clic_archivo)

        # Las ayudas usan la columna bajo el puntero, incluso con desplazamiento horizontal
        self.ayuda_cabeceras = AyudaCabeceras(self.tabla, obtener_ayudas_cabeceras())

        # --- Panel de detalle ----
        # Muestra la ruta, versión, URL, etc. del elemento seleccionado
        # Usa Entry readonly (no Label) para poder seleccionar y copiar el texto
        
        detalle = ttk.LabelFrame(marco, text="Información del archivo seleccionado", style="Seccion.TLabelframe", padding=6)
        detalle.pack(fill="x", side="bottom", pady=(4, 0))
        contenedor.pack(fill="both", expand=True)
        detalle.columnconfigure(1, weight=1)
        detalle.columnconfigure(3, weight=1)

        # Campos que hoy trae el CSV de script.ps1
        self.var_det = {clave: tk.StringVar() for clave in (
            "Nombre", "Ruta", "NumVersiones", "NumVersionesAnteriores",
            "TamanoActualMB", "TamanoVersionesMB", "TamanoTotalMB", "DiferenciaTotal", "Modificado")}

        def campo(fila, col, texto, clave):
            """Crea etiqueta + Entry readonly enlazado a "self.var_det[clave]" """
            etiqueta = ttk.Label(detalle, text=texto)
            etiqueta.grid(row=fila, column=col, sticky="w", padx=(0, 4), pady=1)
            
            if clave == "TamanoVersionesMB":
                
                self.etiqueta_detalle_historial = etiqueta
            
            ttk.Entry(detalle, textvariable=self.var_det[clave], state="readonly").grid(row=fila, column=col + 1, sticky="ew", padx=(0, 12), pady=1)

        detalle.columnconfigure(5, weight=1)
        campo(0, 0, 'Nombre archivo:', 'Nombre')
        campo(0, 2, 'Versiones totales:', 'NumVersiones')
        campo(0, 4, 'Última modificación:', 'Modificado')
        campo(1, 0, 'Ruta SharePoint:', 'Ruta')
        campo(1, 2, 'Diferencia Total (MB):', 'DiferenciaTotal')
        campo(1, 4, 'Versiones anteriores:', 'NumVersionesAnteriores')
        campo(2, 0, 'Tam. actual (MB):', 'TamanoActualMB')
        campo(2, 2, 'Historial completo (MB):', 'TamanoVersionesMB')
        campo(2, 4, 'Tam. total (MB):', 'TamanoTotalMB')

        botones = ttk.Frame(detalle)
        botones.grid(row=3, column=0, columnspan=6, sticky="e", pady=(6, 0))
        self.boton_abrir_papelera = ttk.Button(botones, text="Abrir papelera de reciclaje", command=self._abrir_papelera)
        self.boton_abrir_papelera.pack(side="left", padx=(0, 6))
        self.boton_abrir_papelera.ayuda_contextual = AyudaContextual(self.boton_abrir_papelera,
            "Abre la papelera correspondiente al contexto de trabajo y al nivel elegido en Preferencias. La dirección no demuestra permisos: el navegador aplica su propia sesión y las restricciones de SharePoint.")
        
        ttk.Button(botones, text="Copiar enlace", command=self._copiar_ruta).pack(side="left")
        self.boton_abrir_navegador = ttk.Button(botones, text="Abrir en navegador", command=self._abrir_navegador)
        self.boton_abrir_navegador.pack(side="left", padx=(6, 0))
        self.boton_eliminar = ttk.Button(botones, text="Enviar archivos seleccionados a papelera", style="Peligro.TButton",command=lambda: self._eliminar(self.tabla.selection()))
        self.boton_eliminar.pack(side="left", padx=(6, 0))


    def _cargar_resultados(self, filas, al_terminar=None, estadisticas=None):
        """Inserta lotes de 200 filas y devuelve el control a Tk entre lotes"""
        self._limpiar()
        posicion = 0
        
        def lote():
            nonlocal posicion
            self._tarea_carga = None
            limite = min(posicion + 200, len(filas))
            
            for indice in range(posicion, limite):
                
                fila = filas[indice] if registro_validado(filas[indice]) else normalizar_fila(filas[indice])
                valores = [TEXTO_ELIMINAR] + [formatear_fecha_modificacion(fila.get(c[0])) if c[0] == "Modificado"
                                               else formatear_tamano(valor_resultado(fila,c[0],self.var_incluir_actual_historial.get())) if c[0] in COLUMNAS_TAMANO
                                               else ("" if fila.get(c[0]) is None else fila.get(c[0], "")) for c in COLUMNAS[1:]]
                
                iid = self.tabla.insert("", "end", values=valores,
                                        tags=(("par",) if indice % 2 else ()) + (("pendiente",) if fila.get("DatosPendientes") else ()))
                
                self.datos[iid] = fila
            
            posicion = limite
            self._programar_botones()
            
            if posicion < len(filas):
                
                self.var_estado.set(f"Cargando resultados: {posicion} / {len(filas)}...")
                self._tarea_carga = self.after(1, lote)
            
            else:
                
                self._actualizar_estado_resultados(estadisticas)
                
                if al_terminar:
                    
                    al_terminar()
        lote()


    def _sincronizar_resultados(self, filas, al_terminar=None, estadisticas=None):
        """Actualiza por ruta en lotes, conservando IDs, selección, orden y scroll

        Solo se escribe en los widgets desde este hilo de Tk. La preparación y persistencia ya se han realizado en el trabajador de papelera.
        """
        existentes = {f['Ruta']:iid for iid,f in self.datos.items()}
        deseadas = {f['Ruta'] for f in filas}
        seleccion = self.tabla.selection()
        foco = self.tabla.focus()
        vertical, horizontal = self.tabla.yview(), self.tabla.xview()

        # La fracción vertical usa filas de datos, sin incluir la cabecera.
        # identify_row puede incluir una fila anterior en el borde de cabecera.
        orden_anterior = self.tabla.get_children()
        indice_ancla = min(len(orden_anterior)-1, round(vertical[0]*len(orden_anterior))) if vertical else 0
        ancla = orden_anterior[indice_ancla] if orden_anterior else ''
        retiradas = [iid for ruta,iid in existentes.items() if ruta not in deseadas]
        
        if retiradas:
            self.tabla.delete(*retiradas)
        
        for ruta,iid in existentes.items():
            
            if ruta not in deseadas:
                
                for boton in self.botones_fila.pop(iid, ()):
                    
                    boton.destroy()
                
                self._geometria_botones.pop(iid,None)
                self.datos.pop(iid,None)
        
        posicion = 0
        orden = []
        
        def lote():
            nonlocal posicion
            self._tarea_carga = None
            fin = min(posicion+200,len(filas))
            
            for indice in range(posicion,fin):
                
                fila = filas[indice] if registro_validado(filas[indice]) else normalizar_fila(filas[indice])
                etiquetas = (('par',) if indice%2 else ()) + (('pendiente',) if fila.get('DatosPendientes') else ())
                iid = existentes.get(fila['Ruta'])
                
                if iid not in self.datos or self.datos[iid] != fila:
                    valores = [TEXTO_ELIMINAR] + [formatear_fecha_modificacion(fila.get(c[0])) if c[0]=='Modificado'
                        
                        else formatear_tamano(valor_resultado(fila,c[0],self.var_incluir_actual_historial.get())) if c[0] in COLUMNAS_TAMANO
                        else ('' if fila.get(c[0]) is None else fila.get(c[0],'')) for c in COLUMNAS[1:]]
                    
                    if iid in self.datos:
                        
                        self.tabla.item(iid,values=valores,tags=etiquetas)
                    
                    else:
                        
                        iid = self.tabla.insert('', 'end', values=valores,tags=etiquetas)
                    
                    self.datos[iid] = fila
                
                else:
                    
                    if getattr(self, '_refrescar_historial', False):
                        # La preferencia no cambia ninguna otra celda del modelo
                        self.tabla.set(iid,'TamanoVersionesMB',formatear_tamano(valor_resultado(fila,'TamanoVersionesMB',self.var_incluir_actual_historial.get())))
                    
                    if (indice >= len(orden_anterior) or orden_anterior[indice] != iid) and tuple(self.tabla.item(iid,'tags')) != etiquetas:
                        
                        self.tabla.item(iid,tags=etiquetas)
                
                orden.append(iid)
            
            posicion = fin
            
            if posicion < len(filas):
                
                self._tarea_carga = self.after(1,lote)
                
                return
            
            if tuple(self.tabla.get_children()) != tuple(orden):
                
                self.tabla.set_children('',*orden)
            
            conservadas = [iid for iid in seleccion if iid in self.datos]
            
            if tuple(self.tabla.selection()) != tuple(conservadas):
                
                self.tabla.selection_set(conservadas)
            
            if foco in self.datos:
                
                self.tabla.focus(foco)
            
            if ancla in orden:
                
                self.tabla.yview_moveto(orden.index(ancla)/max(1,len(orden)))
            
            elif vertical:
                
                self.tabla.yview_moveto(vertical[0])
            
            if horizontal:
                
                self.tabla.xview_moveto(horizontal[0])
            
            self._mostrar_detalle()
            self._programar_botones()
            self._actualizar_estado_resultados(estadisticas)
            
            if al_terminar:
                al_terminar()
        lote()

    def _programar_botones(self, _evento=None):
        """Agrupa scroll, redimensionados y cambios de estado en un único repintado """
        if self._tarea_botones is None:
            
            self._tarea_botones = self.after_idle(self._actualizar_botones_fila)


    def _actualizar_botones_fila(self):
        """Solo inspecciona las filas que ocupan píxeles de la zona visible"""
        if self._tarea_botones is not None:
            
            self.after_cancel(self._tarea_botones)
            self._tarea_botones = None
        
        visibles = {}
        
        if self.tabla.winfo_ismapped():
            # No recorrer get_children(). Depende del informe completo
            for y in range(0, self.tabla.winfo_height(), max(1, ALTO_FILA_TABLA // 2)):
                
                iid = self.tabla.identify_row(y)
                
                if iid and iid not in visibles:
                    
                    caja = self.tabla.bbox(iid, "_accion")
                    
                    if caja and caja[0] + caja[2] > 0:
                        
                        visibles[iid] = caja
        
        for iid in list(self.botones_fila):
            
            if iid not in visibles:
                
                for boton in self.botones_fila.pop(iid):
                    boton.destroy()
                
                self._geometria_botones.pop(iid, None)
        
        for iid, caja in visibles.items():
            
            if iid not in self.botones_fila:
                
                self.botones_fila[iid] = (
                    ttk.Button(self.tabla, style="Fila.TButton", text="Archivo completo", command=lambda fila=iid: self._eliminar([fila])),
                    ttk.Button(self.tabla, style="Fila.TButton", text="Rango de versiones", command=lambda fila=iid: self._rango_versiones(fila)))
                
                for boton in self.botones_fila[iid]:
                    
                    boton.ayuda_contextual = AyudaContextual(boton, "Consulta únicamente este archivo en SharePoint, verifica identidad, permisos e historial actual y pide confirmación. Las operaciones sobre versiones conservan siempre la actual; no se usa borrado permanente.")
            
            geometria = (caja, self.ocupado, self._conexion_comprobada())
            
            if self._geometria_botones.get(iid) == geometria:
                
                continue
            
            x, y, ancho, alto = caja
            
            for indice, boton in enumerate(self.botones_fila[iid]):
                
                mitad = ancho // len(self.botones_fila[iid])
                
                boton.place(x=x + indice * mitad, y=y, width=mitad, height=alto)
            
            self._geometria_botones[iid] = geometria
        
        self._actualizar_estado_controles()


    def _actualizar_estado_resultados(self, estadisticas=None):
        """Muestra en la barra de estado cuántos archivos hay y cuánto ocupa su historial"""
        coincidencias = getattr(self, '_coincidencias_actuales', len(self.datos))
        cantidad = (f'{len(self.datos)} archivo(s) mostrados de {coincidencias} coincidencia(s)'
                    if coincidencias > len(self.datos) else f'{len(self.datos)} archivo(s)')
        
        # Los flujos de consulta y preferencias suministran el acumulado deltrabajador; el cálculo local queda solo para llamadas aisladas pequeñas
        if estadisticas is None:
            
            estadisticas = estadisticas_historial(self.datos.values(),self.var_incluir_actual_historial.get())
        
        total = estadisticas['total_historial']
        
        if total is None:
            
            self.var_estado.set(f"{cantidad}. Hay tamaños pendientes de actualizar.")
            
            return
        
        self.var_estado.set(f"{cantidad} con historial pesado — {formatear_tamano(total)} MB de historial {'completo' if self.var_incluir_actual_historial.get() else 'anterior'}.")

    def _limpiar(self):
        """Botón "Limpiar resultados": vacía la tabla y el panel de detalle

        NO TOCA SHAREPOINT. Solo limpia la vista local
        """
        if self._tarea_carga is not None:
            
            self.after_cancel(self._tarea_carga)
            self._tarea_carga = None
        
        self._geometria_botones.clear()
        
        for botones in self.botones_fila.values():
            
            for boton in botones:
                
                boton.destroy()
        
        self.botones_fila.clear()
        self.tabla.delete(*self.tabla.get_children())
        self.datos.clear()
        self._inventario_resultados = []
        self.orden_inverso.clear()
        
        for clave, titulo, _ancho, _alineacion in COLUMNAS:
            
            self.tabla.heading(clave, text=self._titulo_historial(clave,titulo))
        
        for var in self.var_det.values():
            
            var.set("")


    def _ordenar(self, columna):
        """Ordena la tabla por columna; caa clic sobre el mismo encabezado invierte el orden

        Reglas de comparación:
            -COLUMNAS_NUMERICAS -> Decimal original; el primer clic ordena de mayor a menor
            - Desconocidos      -> al final en ambos sentidos
            -  Resto              -> como texto, sin distinguir mayúsculas
            - "_accion"          -> no se ordena (es el botón)
        """
        if columna == "_accion" or self._tarea_carga is not None:
            return
        
        # Si es la primera vez que se ordena esta columna y es numérica -> empezar descendente
        inverso = self.orden_inverso.get(columna, columna in COLUMNAS_NUMERICAS)

        # El encabezado usa el mismo motor que la búsqueda, sin truncar otra vez
        por_ruta = {fila['Ruta']:iid for iid,fila in self.datos.items()}
        ordenadas = ordenar_y_limitar_resultados(list(self.datos.values()), {'ordenar_por': columna, 'descendente': inverso, 'incluir_version_actual_en_historial': self.var_incluir_actual_historial.get()})
        
        # Reordenar todos los hijos en una única llamada evita el coste acumulado de desplazar individualmente cada fila en inventarios muy grandes.
        self.tabla.set_children('', *(por_ruta[fila['Ruta']] for fila in ordenadas))
        
        for posicion, fila in enumerate(ordenadas):
            iid = por_ruta[fila['Ruta']]
            self.tabla.item(iid, tags=(("par",) if posicion % 2 else ()) + (("pendiente",) if fila.get('DatosPendientes') else ()))
        
        self.orden_inverso[columna] = not inverso  # Próximo clic -> sentido contrario.
        etiqueta = next((nombre for nombre, clave in ORDENES_RESULTADOS.items() if clave == columna), None)
        
        if etiqueta is not None:
            self.var_ordenar_por.set(etiqueta)
            self.var_sentido_orden.set(SENTIDOS_RESULTADOS[0] if inverso else SENTIDOS_RESULTADOS[1])
        
        for clave_columna, titulo, _ancho, _alineacion in COLUMNAS:
            indicador = (" ▼" if inverso else " ▲") if clave_columna == columna else ""
            self.tabla.heading(clave_columna, text=self._titulo_historial(clave_columna,titulo) + indicador)
        
        self._programar_botones()


    def _mostrar_detalle(self, _evento=None):
        """Rellena el panel de detalle con la primera fila seleccionada (o lo vacía)"""
        seleccion = self.tabla.selection()
        fila = self.datos.get(seleccion[0]) if seleccion else None
        
        for clave, var in self.var_det.items():
            valor = valor_resultado(fila,clave,self.var_incluir_actual_historial.get()) if fila else None
            var.set(formatear_tamano(valor) if clave in COLUMNAS_TAMANO else
                    formatear_fecha_modificacion(valor) if clave == 'Modificado' else
                    '' if valor is None else str(valor))


    def _columna_accion(self, evento):
        """True si el ratón está sobre una celda de la columna "Acción" (la primera, "#1").

        Depende de que "_accion" sea la PRIMERA entrada de "COLUMNAS"
        """
        return (self.tabla.identify_region(evento.x, evento.y) == "cell" and self.tabla.identify_column(evento.x) == "#1")


    def _cursor_tabla(self, evento):
        """Muestra el cursor de "mano" sobre la columna Acción para que parezca un botón
        """
        self.tabla.configure(cursor="hand2" if self._columna_accion(evento) else "")


    def _clic_tabla(self, evento):
        """Clic en la tabla: si fue sobre "[ Eliminar ]", elimina esa fila"""
        if self._columna_accion(evento):
            iid = self.tabla.identify_row(evento.y)
            
            if iid:
                
                self.tabla.selection_set(iid)


    def _enlace_seleccionado(self):
        sitio = getattr(self, "sitio_resultados", None) or self.var_sitio.get().strip()
        
        try:
            
            return construir_enlace_archivo(self.var_det["Ruta"].get(), sitio)
        
        except ValueError as exc:
            
            self.var_estado.set(str(exc))
            return None


    def _copiar_ruta(self):
        """Copia el enlace web completo, no solo la ruta relativa de SharePoint"""
        enlace = self._enlace_seleccionado()
        
        if enlace:
            self.clipboard_clear()
            self.clipboard_append(enlace)
            self.var_estado.set(f"Enlace copiado al portapapeles: {enlace}")


    def _abrir_navegador(self):
        """Solicita la apertura web con el navegador predeterminado y web=1"""
        if self.ocupado or self._dialogo_papelera_activo or not self._validar_contexto_papelera():
            return
        
        if not self._contexto_remoto_resultados_valido():
            
            messagebox.showerror('Sitio diferente', 'Conecta con tus propias credenciales al sitio de origen del archivo.')
            return
        
        enlace = self._enlace_seleccionado()
        
        if enlace:
            
            webbrowser.open(enlace)


    def _abrir_papelera(self):
        """Abre la dirección del nivel escogido y su contexto. no se ejecuta PowerShell"""
        if self.ocupado or self._dialogo_papelera_activo:
            return
        
        try:
            opciones,sitio,origen = self._resolver_enlaces_papelera()
            predeterminada = self.var_papelera_predeterminada.get()
            
            if predeterminada not in NIVELES_PAPELERA:
                
                raise ValueError('Selecciona una papelera predeterminada válida en Preferencias.')
            
            if predeterminada == 'Preguntar cada vez':
                
                self._dialogo_papelera_activo = True
                self._actualizar_estado_controles()
                
                try:
                    nivel = preguntar_nivel_papelera(self,opciones)
                
                finally:
                    
                    self._dialogo_papelera_activo = False
                    
                    if not self._cerrando_papelera:self._actualizar_estado_controles()
                
                if nivel is None or self._cerrando_papelera:return
            
            else:
                
                nivel = 'segundo_nivel' if predeterminada == 'Segundo nivel' else 'primer_nivel'
            
            if nivel not in opciones or not opciones[nivel]['url']:
                
                raise ValueError('No se conoce la raíz de esta colección. Comprueba una conexión al sitio; no se deduce del CSV.')
            # Validar otra vez el contexto después del diálogo, sin iniciar red
            actuales,actual_sitio,_ = self._resolver_enlaces_papelera()
            
            if actual_sitio != sitio or actuales[nivel]['url'] != opciones[nivel]['url']:
                
                raise ValueError('El contexto cambió mientras elegías la papelera. Repite la apertura.')
            
            enlace = actuales[nivel]['url']
        
        except ValueError as exc:
            
            self._registrar('No se pudo resolver la dirección de papelera: '+str(exc)+'\n')
            messagebox.showerror('Papelera no disponible',str(exc))
            
            return
        
        try:
            
            abierto=webbrowser.open(enlace)
        
        except (webbrowser.Error,OSError) as error:
            
            self.var_estado.set(f'No se pudo abrir el navegador: {error}')
            messagebox.showerror('Navegador no disponible','No se pudo abrir la papelera. Comprueba el navegador predeterminado.')
            
            return
        
        if not abierto:
            
            self.var_estado.set('No se pudo abrir el navegador predeterminado.')
            messagebox.showerror('Navegador no disponible','No se pudo abrir el navegador predeterminado.')
            
            return
        
        self.var_estado.set(f'Papelera solicitada en el navegador: {enlace}')

    def _doble_clic_archivo(self, evento):
        
        if self.tabla.identify_region(evento.x, evento.y) != "cell" or self._columna_accion(evento):
            return
        
        iid = self.tabla.identify_row(evento.y)
        
        if iid:
            
            self.tabla.selection_set(iid)
            self.tabla.focus(iid)
            self._mostrar_detalle()
            self._abrir_navegador()

