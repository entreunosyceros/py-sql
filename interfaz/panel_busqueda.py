"""Panel especializado extraído de la interfaz existente. Solo el hilo principal invocar sus métodos Tkinter"""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import filedialog, font as tkfont, ttk
from aplicacion.configuracion import ALTO_FILA_TABLA, CLIENT_ID_POR_DEFECTO, COLOR_BOTON_PELIGRO, MIN_TAMANO_HISTORIAL_MB_POR_DEFECTO, ORDENES_RESULTADOS, SALIDA_POR_DEFECTO, SCRIPT_POR_DEFECTO, SENTIDOS_RESULTADOS, TEMA_TTK
from aplicacion.interfaz.ayudas_contextuales import AyudaContextual
from aplicacion.interfaz.textos_ayuda import AYUDAS_FILTROS
from aplicacion.servicios.powershell import detectar_powershell


class PanelBusqueda:
    """Agrupa controles y eventos de este panel, comparte el estado de Aplicacion."""

    def _crear_variables(self):
        """Crea las variables Tk enlazadas a cada campo del formulario
        """

        # Script: si existe el .ps1 por defecto en la misma carpeta, se precarga
        self.var_debug = tk.BooleanVar(value=False)
        self.var_registro_detallado = tk.BooleanVar(value=False)
        self.var_desplazamiento_registro = tk.BooleanVar(value=True)
        self.var_incluir_actual_historial = tk.BooleanVar(value=True)
        self.var_papelera_predeterminada = tk.StringVar(value='Primer nivel')
        self._preferencias_papeleras = {'primer_nivel':{},'segundo_nivel':{}}
        self.var_script = tk.StringVar(value=str(SCRIPT_POR_DEFECTO) if SCRIPT_POR_DEFECTO.exists() else "")
        self.var_ejecutable = tk.StringVar(value=detectar_powershell())   # Campo "PowerShell"
        self.var_sitio = tk.StringVar()          # URL del sitio SharePoint -> -SiteUrl

        # Mismo ClientId que script.ps1 (mismo usuario en búsqueda y borrado)
        self.var_id_cliente = tk.StringVar(value=CLIENT_ID_POR_DEFECTO)
        self.var_tenant = tk.StringVar()
        self.var_autenticacion = tk.StringVar(value="Interactive")
        self.var_biblioteca = tk.StringVar()     # -> -ListName (obligatorio en script.ps1)
        self.var_min_mb = tk.StringVar(value=str(MIN_TAMANO_HISTORIAL_MB_POR_DEFECTO))  # -> -MinVersionSizeMB
        self.var_filtro_nombre = tk.StringVar()
        self.var_filtro_extensiones = tk.StringVar()
        self.var_versiones_min = tk.StringVar()
        self.var_versiones_max = tk.StringVar()
        self.var_diferencia_min = tk.StringVar()
        self.var_diferencia_max = tk.StringVar()
        self.var_fecha_desde = tk.StringVar()
        self.var_fecha_hasta = tk.StringVar()
        self.var_maximo_archivos = tk.StringVar()
        self.var_ordenar_por = tk.StringVar(value="Tam. total (MB)")
        self.var_sentido_orden = tk.StringVar(value=SENTIDOS_RESULTADOS[0])
        self.var_sesion = tk.StringVar(value='Sesión SharePoint: desconectada')
        self.var_salida = tk.StringVar(value=SALIDA_POR_DEFECTO)   # -> -OutputType
        self.var_ruta_salida = tk.StringVar()    # -> -CsvPath
        self.var_estado = tk.StringVar(value="Listo.")


    def _campos_config(self):
        """Relación "clave en ARCHIVO_CONFIG -> variable Tk" de los campos que se recuerdan.

        QUÉ SE PUEDE CAMBIAR:
            Para que la GUI recuerde un campo nuevo, basta con añadirlo a este diccionario (y crear su "tk.*Var" en "_crear_variables")
        """
        return {
            "incluir_version_actual_en_historial": self.var_incluir_actual_historial,
            "papelera_predeterminada": self.var_papelera_predeterminada,
            "debug": self.var_debug,
            "registro_detallado": self.var_registro_detallado,
            "desplazamiento_registro": self.var_desplazamiento_registro,
            "script": self.var_script,
            "exe": self.var_ejecutable,
            "sitio": self.var_sitio,
            "client_id": self.var_id_cliente,
            "tenant": self.var_tenant,
            "authentication": self.var_autenticacion,
            "biblioteca": self.var_biblioteca,
            "min_mb": self.var_min_mb,
            "filtro_nombre": self.var_filtro_nombre,
            "filtro_extensiones": self.var_filtro_extensiones,
            "versiones_min": self.var_versiones_min,
            "versiones_max": self.var_versiones_max,
            "diferencia_min": self.var_diferencia_min,
            "diferencia_max": self.var_diferencia_max,
            "fecha_desde": self.var_fecha_desde,
            "fecha_hasta": self.var_fecha_hasta,
            "maximo_archivos": self.var_maximo_archivos,
            "ordenar_por": self.var_ordenar_por,
            "sentido_orden": self.var_sentido_orden,
            "usuario_cache": self.var_usuario_cache,
            "salida": self.var_salida,
            "ruta_salida": self.var_ruta_salida,
        }


    def _crear_interfaz(self):
        """Construye la parte superior (formulario y botones), las pestañas y la barra de estado.

        Salida:
            superior (grid 2 columnas)
                fila 0: Script de PowerShell (ocupa las 2 columnas)
                fila 1: Conexión (izq) | Destino de los resultados (der)
                fila 2: Biblioteca y filtros en cuatro columnas
                fila 3: Botones de acción
            pestanas (Notebook): Resultados | Registro
            barra de estado (abajo)
        """
        self._crear_menu()

        # --- Estilos ttk ---
        estilo = ttk.Style(self)
        if TEMA_TTK in estilo.theme_names():
            
            estilo.theme_use(TEMA_TTK)
        
        estilo.configure("Treeview", rowheight=ALTO_FILA_TABLA)
        estilo.configure("Fila.TButton", padding=0)
        
        # Derivar la fuente del sistema conserva el tamaño y escalado del equipo.
        self.fuente_cabecera_seccion = tkfont.nametofont("TkDefaultFont", root=self).copy()
        self.fuente_cabecera_seccion.configure(weight="bold")
        estilo.configure("Seccion.TLabelframe.Label", font=self.fuente_cabecera_seccion)
        
        # Estilo propio para el botón de borrar (texto en rojo)
        estilo.configure("Peligro.TButton", foreground=COLOR_BOTON_PELIGRO)

        superior = ttk.Frame(self, padding=(8, 4))
        superior.pack(fill="x")
        superior.columnconfigure(0, weight=1)  # Columna izquierda crece
        superior.columnconfigure(1, weight=1)  # Columna derecha crece

        #==============================
        # Bloque: Script de PowerShell
    #   - Campo "Script"     -> ruta del .ps1 (var_script)
        #      - "Cargar script..." -> diálogo de apertura
        #     - Campo "PowerShell" -> ejecutable (var_ejecutable); normalmente "pwsh"
       
        marco_script = ttk.LabelFrame(superior, text="Script de PowerShell", style="Seccion.TLabelframe", padding=6)
        marco_script.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        marco_script.columnconfigure(1, weight=1)  # El Entry del script se estira
        ttk.Label(marco_script, text="Script:").grid(row=0, column=0, sticky="w")
        self.entrada_script = ttk.Entry(marco_script, textvariable=self.var_script)
        self.entrada_script.grid(row=0, column=1, sticky="ew", padx=4)
        self.entrada_script.ayuda_contextual = AyudaContextual(self.entrada_script,
            "Ruta del archivo script.ps1 que consulta SharePoint. Ejemplo: C:/ArchivosPesados/script.ps1. Puedes escribirla sin comillas o seleccionarla con Cargar script...")
        self.boton_script = ttk.Button(marco_script, text="Cargar script...", command=self._elegir_script)
        self.boton_script.grid(row=0, column=2)
        ttk.Label(marco_script, text="PowerShell:").grid(row=0, column=3, sticky="w", padx=(12, 0))
        self.entrada_powershell = ttk.Entry(marco_script, textvariable=self.var_ejecutable, width=28)
        self.entrada_powershell.grid(row=0, column=4, padx=4)
        self.entrada_powershell.ayuda_contextual = AyudaContextual(self.entrada_powershell,
            "Escribe pwsh si PowerShell 7 está disponible en PATH, o la ruta completa de pwsh.exe. Ejemplo: C:/Program Files/PowerShell/7/pwsh.exe. Introduce solo el ejecutable, sin comillas ni parámetros.")

        # ===============================================
        # Bloque: Conexión segura  (izquierda)
        #   script.ps1 recibe URL, Client ID, tenant y método de autenticación
        # =============================================
        marco_con = ttk.LabelFrame(superior, text="Conexión segura", style="Seccion.TLabelframe", padding=6)
        marco_con.grid(row=1, column=0, sticky="nsew", padx=(0, 4))
        marco_con.columnconfigure(1, weight=1)
        marco_con.columnconfigure(3, weight=1)
        ayudas_conexion = {
            str(self.var_sitio): "URL HTTPS del sitio de SharePoint Online. Ejemplo: https://empresa.sharepoint.com/sites/Equipo. Introduce la dirección del sitio, no la de un archivo ni un enlace de uso compartido.",
            str(self.var_id_cliente): "Application (client) ID de la aplicación registrada en Microsoft Entra ID, con formato UUID. Solicítalo a TI. No es tu identificador personal ni el Object ID.",
            str(self.var_tenant): "Dominio del tenant, por ejemplo empresa.onmicrosoft.com, o su Directory (tenant) ID. Es obligatorio para DeviceLogin; debe corresponder a la organización del sitio.",
        }
        for fila, columna, etiqueta, variable in (
                (0, 0, "URL del sitio:", self.var_sitio),
                (0, 2, "Client ID (aplicación Entra):", self.var_id_cliente),
                (1, 0, "Tenant:", self.var_tenant)):
            ttk.Label(marco_con, text=etiqueta).grid(row=fila, column=columna, sticky="w", padx=(0 if columna == 0 else 8, 4), pady=2)
            entrada = ttk.Entry(marco_con, textvariable=variable, width=12)
            entrada.grid(row=fila, column=columna + 1, sticky="ew", pady=2)
            entrada.ayuda_contextual = AyudaContextual(entrada, ayudas_conexion[str(variable)])
        ttk.Label(marco_con, text="Inicio de sesión:").grid(row=1, column=2, sticky="w", padx=(8, 4))
        self.selector_auth = ttk.Combobox(marco_con, textvariable=self.var_autenticacion, state="readonly", width=12,values=("Interactive", "DeviceLogin", "OSLogin"))
        self.selector_auth.grid(row=1, column=3, sticky="ew")
        self.selector_auth.ayuda_contextual = AyudaContextual(self.selector_auth,
            "Método de autenticación: Interactive abre el navegador y admite MFA; DeviceLogin muestra una URL y un código en Registro y requiere Tenant; OSLogin usa la cuenta de Windows mediante WAM. TI debe permitir y configurar el método elegido.")
        self.boton_conectar = ttk.Button(marco_con, text="Iniciar conexión y cargar bibliotecas", command=self._cargar_bibliotecas)
        self.boton_conectar.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        self.boton_desconectar = ttk.Button(marco_con, text="Desconectar", command=self._desconectar)
        self.boton_desconectar.grid(row=2, column=3, sticky="ew", pady=(8, 0), padx=(6, 0))

        self.etiqueta_sesion = ttk.Label(marco_con,textvariable=self.var_sesion,wraplength=500)
        self.etiqueta_sesion.grid(row=3,column=0,columnspan=4,sticky='ew',pady=(4,0))
        self.etiqueta_sesion.bind('<Configure>',lambda evento:self.etiqueta_sesion.configure(wraplength=max(180,evento.width)))

        # ===================================================================================================
        # Columna derecha: origen y destino independientes. Los filtros ocupan todo el ancho debajo
        # =========================================================================================================
        marco_der = ttk.Frame(superior)
        marco_der.grid(row=1, column=1, sticky="nsew", padx=(4, 0))
        marco_der.columnconfigure(0, weight=1)
        marco_der.columnconfigure(1, weight=1)

        # Biblioteca arriba; debajo, dos filas de cuatro columnas de igual ancho
        marco_fil = ttk.LabelFrame(superior, text="Filtros de búsqueda", style="Seccion.TLabelframe", padding=8)
        marco_fil.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        marco_fil.columnconfigure(0, weight=1)
        biblioteca = ttk.Frame(marco_fil)
        biblioteca.grid(row=0, column=0, sticky="w", pady=(0, 4))
        ttk.Label(biblioteca, text="Biblioteca:").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.selector_biblioteca = ttk.Combobox(biblioteca, textvariable=self.var_biblioteca, width=42)
        self.selector_biblioteca.grid(row=0, column=1, sticky="w")
        self.campos_filtro = {"biblioteca": self.selector_biblioteca}
        
        def registrar(variable, entrada):
            self.campos_filtro[str(variable)] = entrada
            return entrada

        self.rejilla_filtros = ttk.Frame(marco_fil)
        self.rejilla_filtros.grid(row=2, column=0, sticky="ew")
        
        for columna in range(4):
            
            self.rejilla_filtros.columnconfigure(columna, weight=1, uniform="filtros")

        def grupo(fila, columna, titulo):
            
            marco = ttk.Frame(self.rejilla_filtros)
            marco.grid(row=fila, column=columna, sticky="nsew", padx=(0 if columna == 0 else 6, 0),pady=(0 if fila == 0 else 6, 0))
            marco.columnconfigure(0, weight=1)
            ttk.Label(marco, text=titulo).grid(row=0, column=0, sticky="w", pady=(0, 3))
            return marco

        def campo(fila, columna, titulo, variable):
            marco = grupo(fila, columna, titulo)
            entrada = registrar(variable, ttk.Entry(marco, textvariable=variable, width=12))
            entrada.grid(row=1, column=0, sticky="ew")

        campo(0, 0, "Nombre contiene", self.var_filtro_nombre)
        campo(0, 1, "Extensiones", self.var_filtro_extensiones)
        historial = grupo(0, 2, "Historial mínimo (MB)")
        self.etiqueta_filtro_historial = historial.winfo_children()[0]
        minimo_historial = registrar(self.var_min_mb, ttk.Spinbox(historial, from_=0, to=1_000_000, increment=10,textvariable=self.var_min_mb, width=12))
        minimo_historial.grid(row=1, column=0, sticky="ew")
        versiones = grupo(0, 3, "Nº de versiones totales")
        rango = ttk.Frame(versiones)
        rango.grid(row=1, column=0, sticky="ew")
        rango.columnconfigure(1, weight=1)
        rango.columnconfigure(3, weight=1)
        
        for columna, titulo, variable in ((0, "Mín.", self.var_versiones_min), (2, "Máx.", self.var_versiones_max)):
            ttk.Label(rango, text=titulo).grid(row=0, column=columna, padx=(0 if columna == 0 else 6, 4))
            entrada = registrar(variable, ttk.Entry(rango, textvariable=variable, width=5))
            entrada.grid(row=0, column=columna + 1, sticky="ew")

        campo(1, 0, "Diferencia mínima (MB)", self.var_diferencia_min)
        campo(1, 1, "Diferencia máxima (MB)", self.var_diferencia_max)
        campo(1, 2, "Última modificación: desde", self.var_fecha_desde)
        campo(1, 3, "Última modificación: hasta", self.var_fecha_hasta)
        
        # Cantidad y criterio de selección comparten una única fila junto a Biblioteca.
        self.grupo_ordenacion = ordenacion = ttk.Frame(marco_fil)
        ordenacion.grid(row=1, column=0, sticky="w", pady=(0, 4))
        
        ttk.Label(ordenacion, text="Máximo de archivos:").pack(side="left", padx=(0, 6))
        maximo = registrar(self.var_maximo_archivos, ttk.Entry(ordenacion, textvariable=self.var_maximo_archivos, width=8))
        maximo.pack(side="left")
        
        ttk.Label(ordenacion, text="Ordenar por:").pack(side="left", padx=(16, 6))
        self.selector_orden = ttk.Combobox(ordenacion, textvariable=self.var_ordenar_por, state="readonly", values=tuple(ORDENES_RESULTADOS), width=23)
        self.selector_orden.pack(side="left")

        ttk.Label(ordenacion, text="Sentido:").pack(side="left", padx=(16, 6))
        self.selector_sentido = ttk.Combobox(ordenacion, textvariable=self.var_sentido_orden, state="readonly",values=SENTIDOS_RESULTADOS, width=22)
        self.selector_sentido.pack(side="left")
        
        registrar(self.var_ordenar_por, self.selector_orden)
        registrar(self.var_sentido_orden, self.selector_sentido)
        
        #Tooltips
        ayudas = {
            "biblioteca": "Selecciona la biblioteca de documentos o escribe su título exacto o GUID. Ejemplo: Documentos.",
            str(self.var_filtro_nombre): "Parte del nombre del archivo, sin distinguir mayúsculas. Ejemplo: informe. Vacío: todos los nombres.",
            str(self.var_filtro_extensiones): "Escribe las extensiones que necesites, separadas por coma o punto y coma. Ejemplo: pdf; dwg; zip. Vacío: todos los tipos.",
            str(self.var_min_mb): AYUDAS_FILTROS['historial_min'],
            str(self.var_versiones_min): AYUDAS_FILTROS['versiones_min'],
            str(self.var_versiones_max): AYUDAS_FILTROS['versiones_max'],
            str(self.var_diferencia_min): AYUDAS_FILTROS['diferencia_min'],
            str(self.var_diferencia_max): AYUDAS_FILTROS['diferencia_max'],
            str(self.var_fecha_desde): "Última modificación desde este día, incluido. Formato DD/MM/AAAA o AAAA-MM-DD. Ejemplo: 01/01/2025. Vacío: sin fecha inicial.",
            str(self.var_fecha_hasta): "Última modificación hasta el final de este día. Ejemplo: 20/11/2026. Formato DD/MM/AAAA o AAAA-MM-DD. Vacío: sin fecha final.",
            str(self.var_maximo_archivos): "Máximo de archivos a mostrar después de filtrar y ordenar. Ejemplo: 10. Entero positivo; vacío: todas las coincidencias.",
            str(self.var_ordenar_por): "Elige el dato por el que se ordenarán todas las coincidencias ANTES de aplicar el máximo. Para los más grandes: Tam. total (MB).",
            str(self.var_sentido_orden): "Mayor a menor muestra primero los más grandes o recientes. Menor a mayor, los más pequeños o antiguos. Se aplica antes del máximo.",
        }
        for clave, entrada in self.campos_filtro.items():
            entrada.ayuda_contextual = AyudaContextual(entrada, ayudas[clave])

        # ----------- Destino de los resultados (parte 4 del script) ------------
        # Pantalla   -> CSV temporal interno -> tabla con botón Eliminar por fila
        # Archivo    -> CSV en la ruta elegida + tabla con botón Eliminar por fila
        # Ambos    -> igual que Archivo (CSV persistente + tabla)
        self.marco_origen = ttk.LabelFrame(marco_der, text="Origen de los datos", style="Seccion.TLabelframe", padding=6)
        self.marco_origen.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        self.marco_origen.columnconfigure(0, weight=1)
        self._crear_controles_cache(self.marco_origen)
        marco_sal = ttk.LabelFrame(marco_der, text="Destino de los resultados", style="Seccion.TLabelframe", padding=6)
        marco_sal.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        self.marco_destino = marco_sal
        marco_sal.columnconfigure(0, weight=1)  # La ruta del CSV se estira.
        self.opciones_salida = ttk.Frame(marco_sal)
        self.opciones_salida.grid(row=0, column=0, columnspan=4, sticky="w")
        ayudas_salida = {
            "Pantalla": "Muestra los resultados en la tabla sin exportar un informe CSV público. La caché interna se gestiona por separado.",
            "Archivo": "Guarda en la ruta indicada un CSV para Excel con los resultados finales, después de filtrar, ordenar y limitar. La tabla también permanece disponible.",
            "Ambos": "Muestra los resultados y guarda el CSV para Excel en la ruta indicada. El informe contiene las mismas filas finales de la tabla; es independiente de la caché.",
        }
        for col, opcion in enumerate(("Pantalla", "Archivo", "Ambos")):
            
            selector = ttk.Radiobutton(
                self.opciones_salida, text="Archivo CSV" if opcion == "Archivo" else opcion, value=opcion, variable=self.var_salida,
                command=self._actualizar_salida,  # Activa/desactiva la ruta al cambiar
            )
            
            selector.grid(row=0, column=col, padx=(0, 8))
            selector.ayuda_contextual = AyudaContextual(selector, ayudas_salida[opcion])
        
        ttk.Label(marco_sal, text="Archivo CSV de salida:").grid(row=1, column=0, columnspan=4, sticky="w", pady=(5, 0))
        self.entrada_ruta = ttk.Entry(marco_sal, textvariable=self.var_ruta_salida)
        self.entrada_ruta.grid(row=2, column=0, columnspan=3, sticky="ew", padx=(0, 6), pady=(8, 0))
        self.entrada_ruta.ayuda_contextual = AyudaContextual(self.entrada_ruta,
            "Ruta completa y nombre del CSV que deseas exportar. Ejemplo: C:/Informes/archivos_pesados.csv. Se utiliza con Archivo o Ambos. Puedes elegirla mediante Guardar como...; este archivo no es la caché interna. Para cargar un CSV usa Archivo → Importar CSV como caché local. Para guardar el inventario completo elimina los filtros y el límite de resultados.")
        self.boton_ruta = ttk.Button(marco_sal, text="Guardar como...", command=self._elegir_salida)
        self.boton_ruta.grid(row=2, column=3, pady=(8, 0))

        # =====================================================================
        # Botones de acción + barra de progreso indeterminada

        acciones = ttk.Frame(superior)
        acciones.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.boton_buscar = ttk.Button(acciones, text="Ejecutar búsqueda", command=self._buscar)
        self.boton_buscar.pack(side="left")
        self.boton_detener = ttk.Button(acciones, text="Detener", command=self._detener, state="disabled")
        self.boton_detener.pack(side="left", padx=6)

        # "Limpiar resultados" SOLO vacía la tabla local. NO borra nada en SharePoint
        self.boton_limpiar = ttk.Button(acciones, text="Limpiar resultados", command=self._limpiar)
        self.boton_limpiar.pack(side="left")

        # Solo se muestra (pack) mientras hay una operación en curso; ver _establecer_ocupado
        self.barra = ttk.Progressbar(acciones, mode="indeterminate", length=180)

        # --- Pestañas: Resultados (índice 0) y Registro (índice 1) 
        self.pestanas = ttk.Notebook(self)
        self._crear_pestana_resultados()
        self._crear_pestana_registro()

        # Barra de estado inferior (relief=sunken -> aspecto de status bar clásico)
        ttk.Label(self, textvariable=self.var_estado, relief="sunken",anchor="w", padding=(6, 2)).pack(fill="x", side="bottom")
        self.pestanas.pack(fill="both", expand=True, padx=8)


    def _actualizar_salida(self):
        """Habilita la ruta del CSV solo si el destino es "Archivo" o "Ambos".

        Se llama al construir la interfaz y cada vez que se cambia el radiobutton.
        """
        self._actualizar_estado_controles()


    def _elegir_script(self):
        """Botón "Cargar script...": selecciona el .ps1 que se va a ejecutar.

        Debe respetar los parámetros y alias de consulta documentados.
        La papelera utiliza código integrado, no modifica este script externo.
        """
        ruta = filedialog.askopenfilename(
            title="Seleccionar script de PowerShell",
            filetypes=[("Scripts de PowerShell", "*.ps1"), ("Todos los archivos", "*.*")])
        
        if ruta:
            
            self.var_script.set(ruta)


    def _elegir_salida(self):
        """Botón "Guardar como...": elige el CSV de destino (propone un nombre con fecha y hora)"""
        ruta = filedialog.asksaveasfilename(
            title="Guardar resultados como",
            defaultextension=".csv",
            initialfile=f"VersionesPesadas_{datetime.now():%Y%m%d_%H%M%S}.csv",
            filetypes=[("CSV", "*.csv"), ("Todos los archivos", "*.*")])
        
        if ruta:
            self.var_ruta_salida.set(ruta)

