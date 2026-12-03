"""Coordinación de la aplicación: estados, cola, tareas y cierre. Los paneles conservan el diseño y las acciones existentes"""
from __future__ import annotations

import os
import sys
import csv
import json
import re
import math
import uuid
import queue
import shutil
import base64
import tempfile
import threading
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, ttk
from tkinter.scrolledtext import ScrolledText
from aplicacion.configuracion import MIGRACION_ORDENES_RESULTADOS, ALIAS_COLUMNAS, ALTO_FILA_TABLA, ARCHIVO_CONFIG, CLIENT_ID_POR_DEFECTO, COLOR_BOTON_PELIGRO, COLOR_FILA_ALTERNA, COLOR_FONDO_REGISTRO, COLOR_TEXTO_REGISTRO, COLUMNAS, COLUMNAS_NUMERICAS, COLUMNAS_TAMANO, FUENTE_REGISTRO, ICONO_BANDEJA, INTERVALO_COLA_MS, MARCA_FIN, MARCA_INICIO, MAX_RUTAS_EN_AVISO, MIN_TAMANO_HISTORIAL_MB_POR_DEFECTO, ORDENES_RESULTADOS, RAIZ_PROYECTO, SALIDA_POR_DEFECTO, SCRIPT_POR_DEFECTO, SENTIDOS_RESULTADOS, TAMANO_MINIMO, TAMANO_VENTANA, TEMA_TTK, TEXTO_BANDEJA_MOSTRAR, TEXTO_BANDEJA_SALIR, TEXTO_ELIMINAR, TITULO_ICONO_BANDEJA, TITULO_VENTANA, USAR_BANDEJA
from aplicacion.configuracion import resolver_ruta_script, resolver_ruta_usuario, ruta_script_configuracion
from aplicacion.interfaz.documentacion import DOCUMENTACION_CONEXION
from aplicacion.interfaz.ayudas_contextuales import AyudaContextual
from aplicacion.interfaz.menus_edicion import MenusEdicion
from aplicacion.nucleo.filtros import construir_filtros, filtrar_resultados
from aplicacion.nucleo.ordenacion import ordenar_y_limitar_resultados
from aplicacion.almacenamiento.repositorio_csv import validar_destino_exportacion, leer_csv_resultados, normalizar_resultados
from aplicacion.almacenamiento.repositorio_json import interpretar_json_resultados
from aplicacion.utilidades.fechas import interpretar_fecha_modificacion, formatear_fecha_modificacion, fecha_activa
from aplicacion.utilidades.enlaces import construir_enlace_archivo
from aplicacion.servicios.powershell import detectar_powershell, ComandoPowerShell, EjecutorPowerShell, construir_comando_integrado
from aplicacion.servicios.sharepoint import PS_SALIDA_JSON, PS_PAPELERA, PS_CONSULTA
from aplicacion.servicios.busqueda import preparar_informe, completar_fechas_informe

from aplicacion.interfaz.control_estado import ControlEstado
from aplicacion.interfaz.consultas_masivas import ConsultasMasivas
from aplicacion.servicios.registro_actividad import ColaAplicacion
from aplicacion.nucleo.estados import EstadoAplicacion
from aplicacion.interfaz.panel_busqueda import PanelBusqueda
from aplicacion.interfaz.panel_resultados import PanelResultados
from aplicacion.interfaz.panel_registro import PanelRegistro
from aplicacion.interfaz.diagnostico_permisos import DiagnosticoPermisos
from aplicacion.interfaz.preferencias import Preferencias
from aplicacion.interfaz.enlaces_papelera import EnlacesPapelera
from aplicacion.utilidades.papeleras import sanear_configuracion_papeleras,normalizar_sitio_papelera,pertenece_al_sitio,NIVELES_PAPELERA
from aplicacion.interfaz.dialogos import Dialogos
from aplicacion.interfaz.acciones_papelera import AccionesPapelera
from aplicacion.interfaz.bandeja_sistema import BandejaSistema
from aplicacion.interfaz.panel_cache import PanelCache, ORIGEN_REMOTO, ORIGEN_LOCAL
from aplicacion.servicios.busqueda import buscar_cache
from aplicacion.almacenamiento.configuracion import cargar_configuracion, guardar_configuracion
from aplicacion.nucleo.modelos import normalizar_fila, invalidar_versiones, diferencia_total, decimal_valido
from aplicacion.utilidades.formato import formatear_tamano


class Aplicacion(ConsultasMasivas, DiagnosticoPermisos, EnlacesPapelera, Preferencias, ControlEstado, PanelBusqueda, PanelResultados, PanelRegistro, Dialogos, AccionesPapelera, BandejaSistema, PanelCache, tk.Tk):
    """Coordina los paneles, los trabajos por cola y el ciclo de vida de la ventana"""

    def __init__(self):
        super().__init__()
        self.title(TITULO_VENTANA)
        self.geometry(TAMANO_VENTANA)
        self.minsize(*TAMANO_MINIMO)

        # --- Estado de la aplicación ----
        self.cola = ColaAplicacion()                          # Mensajes del hilo de PowerShell
        self.ejecutor = EjecutorPowerShell(self.cola)  # Lanza/detiene el script
        self.datos = {}                             # iid -> dict del archivo (JSON)
        self.botones_fila = {}
        self._tarea_botones = None
        self._geometria_botones = {}
        self._tarea_carga = None
        self._cancelacion_informe = threading.Event()
        self._tarea_cola = None
        self._detencion_solicitada = False
        self.sitio_resultados = None
        self._origen_resultados = None
        self._inventario_resultados = []
        self._coincidencias_actuales = 0
        self._filtros_resultados = {}
        self._cancelacion_papelera = threading.Event()
        self._actualizando_papelera = False
        self._operacion_papelera_pendiente = None
        self._dialogo_papelera_activo = False
        self._preparacion_papelera = None
        self._cerrando_papelera = False
        self.ocupado = False                              # True = operación en curso
        self.orden_inverso = {}                           # columna -> próximo clic invierte
        self._icono_bandeja = None                        # pystray.Icon o None
        self._hilo_bandeja = None

        # Orden de arranque: variables -> config guardada -> widgets -> habilitar CSV -> interceptar el cierre -> bandeja -> empezar a vaciar la cola
        self._inicializar_estado()
        self._inicializar_cache()
        self._crear_variables()
        self._cargar_config()          # Sobrescribe los defaults si hay ARCHIVO_CONFIG
        self._crear_interfaz()
        self.menus_edicion = MenusEdicion(self)
        self._crear_panel_progreso()
        self._actualizar_textos_historial()
        self._vigilar_estado()
        self._actualizar_salida()      # Activa/desactiva la ruta CSV según el radio

        # X / Alt+F4: ocultar a bandeja (si hay icono); Salir del menú cierra del todo
        self.protocol("WM_DELETE_WINDOW", self._ocultar_a_bandeja)
        self._iniciar_bandeja()
        self.after_idle(lambda: self._descubrir_cache(True))
        self._tarea_cola = self.after(INTERVALO_COLA_MS, self._procesar_cola)


    def _gestionar_error(self, operacion, error):
        """Última frontera de interfaz: restaura controles y registra diagnóstico en memoria"""
        import traceback
        
        self._cancelacion_informe.set()
        self.ejecutor.detener()
        self._establecer_ocupado(False, f"{operacion}: no se pudo completar. Puedes volver a intentarlo.")
        self.estado_aplicacion = EstadoAplicacion.ERROR
        self._actualizar_estado_controles()
        self._registrar(f"{operacion} · {type(error).__name__}: {error}\n" + ''.join(traceback.format_exception(type(error), error, error.__traceback__)))
        messagebox.showerror(operacion, "La operación no se ha completado. Revisa Registro y vuelve a intentarlo. Los datos anteriores se conservan.")

    def report_callback_exception(self, tipo, error, traza):
        """tkinter controla errores imprevistos en botones y temporizadores."""
        
        if not self._cerrando_papelera:
            self._gestionar_error("Interfaz", error)

    def _cargar_config(self):
        """Rellena el formulario con lo guardado en ARCHIVO_CONFIG (si existe y es válido)

        Si el archivo no existe, está corrupto o una clave tiene un tipo incompatible , se ignora esa clave y se sigue
        """
        configuracion = cargar_configuracion(ARCHIVO_CONFIG)
        self._preferencias_papeleras = sanear_configuracion_papeleras(configuracion.get('papeleras_por_contexto'))
        
        # El umbral inicial siempre muestra todo el inventario. Un valor guardado por una ejecución anterior no debe reactivar el filtro al arrancar
        self.var_min_mb.set(str(MIN_TAMANO_HISTORIAL_MB_POR_DEFECTO))
        
        for clave, var in self._campos_config().items():
            
            if clave == 'papelera_predeterminada' and configuracion.get(clave) not in NIVELES_PAPELERA:
                
                continue
            
            if clave == 'incluir_version_actual_en_historial' and type(configuracion.get(clave)) is not bool:
                
                continue
            
            if clave == 'min_mb':
                
                continue
            
            if configuracion.get(clave) not in (None, ""):
                
                try:
                    
                    var.set(configuracion[clave])
                
                except tk.TclError:
                    
                    pass  # Tipo incompatible; se deja el valor por defecto.

        if self.var_script.get().strip():self.var_script.set(str(resolver_ruta_script(self.var_script.get().strip())))
        
        if getattr(sys,'frozen',False) and (not Path(self.var_script.get()).is_file() or any(p.upper().startswith('_MEI') for p in Path(self.var_script.get()).parts)):
            
            self.var_script.set(str(SCRIPT_POR_DEFECTO))
        
        orden = self.var_ordenar_por.get()
        
        if orden in MIGRACION_ORDENES_RESULTADOS:
            
            self.var_ordenar_por.set(MIGRACION_ORDENES_RESULTADOS[orden])

    def _guardar_config(self):
        """Guarda el formulario en ARCHIVO_CONFIG. Se llama al buscar y al cerrar

        """
        
        configuracion = {}
        
        for clave, var in self._campos_config().items():
            
            try:
                
                configuracion[clave] = var.get()
            
            except tk.TclError:
                pass
        
        try:
            configuracion['papeleras_por_contexto'] = self._preferencias_papeleras
            configuracion['script'] = ruta_script_configuracion(self.var_script.get().strip())
            guardar_configuracion(ARCHIVO_CONFIG, configuracion)
        
        except OSError as exc:
            
            if hasattr(self, 'registro'):
                
                self._registrar(f"No se pudo guardar la configuración: {exc}\n")

    def _establecer_ocupado(self, ocupado, mensaje=""):
        """Activa/desactiva botones y barra de actividad mientras PowerShell trabaja

        Mientras "ocupado" es True:
        
        - no se puede lanzar otra búsqueda ni eliminar,
        - el botón Detener está habilitado,
        - la barra de progreso aparece y se anima.
        En reposo la barra no se muestra
        """
        self.ocupado = ocupado
        self._programar_botones()
        
        if self.estado_aplicacion != EstadoAplicacion.CERRANDO:
            
            if ocupado and self.estado_aplicacion not in (EstadoAplicacion.CONECTANDO, EstadoAplicacion.PROCESANDO, EstadoAplicacion.EXPORTANDO, EstadoAplicacion.CANCELANDO, EstadoAplicacion.DESCONECTANDO):
                self.estado_aplicacion = EstadoAplicacion.BUSCANDO
            
            elif not ocupado:
                self.estado_aplicacion = EstadoAplicacion.CONEXION_VERIFICADA if self._conexion_comprobada() else EstadoAplicacion.DESCONECTADO
        
        self._actualizar_estado_controles()
        
        if ocupado:
            
            if not self.barra.winfo_ismapped():
                
                self.barra.pack(side="left",before=self.contenedor_progreso,padx=(8,0))
            
            self.barra.start(12)
        
        else:
            
            self.barra.stop()
            self.barra.pack_forget()
        
        if mensaje:
            
            self.var_estado.set(mensaje)


    def _url_valida(self):
        
        from aplicacion.utilidades.enlaces import construir_enlace_papelera
        
        try:
            
            construir_enlace_papelera(self.var_sitio.get().strip())
            return True
        
        except ValueError:
            
            return False


    def _comando_base(self):
        """Valida script, ejecutable y URL y construye la parte común del comando

        Contrato actual con "script.ps1":
            pwsh ... -File script.ps1 -SiteUrl <url>
        Los parámetros opcionales se resuelven al ejecutar PS_CONSULTA.
        """
        script = self.var_script.get().strip()
        
        if script:script=str(resolver_ruta_script(script))
        
        ejecutable = self.var_ejecutable.get().strip()
        sitio = self.var_sitio.get().strip()

        if not script or not Path(script).is_file():
            
            messagebox.showerror(
                "Script no válido",
                "Carga primero un script de PowerShell (.ps1) existente.")
            
            return None
        
        if not ejecutable or not (shutil.which(ejecutable) or Path(ejecutable).is_file()):
            messagebox.showerror(
                "PowerShell no encontrado",
                f"No se encuentra '{ejecutable}'. Instala PowerShell 7 (pwsh) o indica su ruta.")
            
            return None
        
        if not self._url_valida():
            
            messagebox.showerror(
                "URL no válida",
                "Indica la URL del sitio, p. ej.\nhttps://cantoso.sharepoint.com/sites/Ventas")
            
            return None

        comando = [ejecutable, "-NoLogo", "-NoProfile", "-File", script, "-SiteUrl", sitio]
        # Los nombres y alias se resuelven en PowerShell con Get-Command
        # No interpretar la cabecera con expresiones regulares ni asumir su codificación
        return comando


    def _validar_autenticacion(self):
        try:
            
            if uuid.UUID(self.var_id_cliente.get().strip()).int == 0:
                
                raise ValueError()
        
        except ValueError:
            
            messagebox.showerror("Client ID obligatorio","Introduce el ID de aplicación (UUID) registrado por tu organización en Entra ID.")
            return False
        
        if self.var_autenticacion.get() == "DeviceLogin" and not self.var_tenant.get().strip():
            
            messagebox.showerror("Tenant obligatorio", "Indica el tenant, por ejemplo empresa.onmicrosoft.com.")
            
            return False
        
        if self.var_autenticacion.get() == "OSLogin" and sys.platform != "win32":
            
            messagebox.showerror("Inicio de sesión", "OSLogin requiere Windows.")
            
            return False
        
        return True


    def _validar_operacion_gui(self):
        
        ejecutable = self.var_ejecutable.get().strip()
        
        if not ejecutable or not (shutil.which(ejecutable) or Path(ejecutable).is_file()):
            
            messagebox.showerror("PowerShell no encontrado", "Indica la ruta de pwsh.")
            
            return False
        
        if not self._url_valida():
            
            messagebox.showerror("URL no válida", "Indica la URL HTTPS del sitio de SharePoint Online.")
            
            return False
        
        return self._validar_autenticacion()


    def _desconectar(self):
        """Finaliza la sesión propia y recoge PowerShell"""
        if self._dialogo_papelera_activo or getattr(self,'_preferencias_en_actualizacion',False):
            return
        
        self._preparacion_papelera = None
        self._actualizando_papelera = False
        self._invalidar_papelera_incierta()
        self.estado_aplicacion = EstadoAplicacion.DESCONECTANDO
        self._invalidar_conexion()
        self._detener()
        self.ejecutor.desconectar()
        self._identidad_verificada = None
        self._contexto_resultados = None
        self.sitio_resultados = None
        self.selector_biblioteca.configure(values=())
        self._limpiar()
        self.var_estado.set("Desconectado. La sesión Microsoft puede seguir abierta en el sistema.")
        self._registrar("Desconexión solicitada: se libera el contexto y se recoge el proceso propio, sin cerrar la sesión Microsoft.\n")

    def _cargar_bibliotecas(self):
        
        if self.ocupado or self._dialogo_papelera_activo:
            
            return
        
        if not self._validar_operacion_gui():
            
            return
        
        self._invalidar_conexion(conservar_sesion=True)
        self._contexto_conectando = self._huella_conexion()
        self._solicitud_conexion = uuid.uuid4().hex
        self.estado_aplicacion = EstadoAplicacion.CONECTANDO
        comando = self._comando_papelera("Bibliotecas")
        self.pestanas.select(1)
        self._establecer_ocupado(True, "Comprobando conexión y permisos de lectura...")
        
        try:
            
            self.ejecutor.ejecutar(comando, 'bibliotecas', {'solicitud_conexion':self._solicitud_conexion,'huella':self._contexto_conectando})
        
        except Exception as error:
            
            self._invalidar_conexion(conservar_sesion=True)
            self._establecer_ocupado(False, 'No se pudo iniciar la conexión.')
            messagebox.showerror('Conexión no iniciada', str(error))


    def _fin_bibliotecas(self, codigo, datos, extra=None):
        """Solo una respuesta satisfactoria del contexto solicitado autoriza consultas"""
        if extra and extra.get('_sesion_invalida'):
            
            self._invalidar_conexion(conservar_sesion=True)
            self._establecer_ocupado(False, 'Sesión no válida. Inicia conexión de nuevo cuando quieras autenticarte.')
            
            return
        
        if extra is not None and (extra.get('solicitud_conexion') != self._solicitud_conexion or extra.get('huella') != self._huella_conexion()):
            
            self._registrar('Respuesta de conexión anterior descartada; no altera el contexto actual.\n')
            
            if self._solicitud_conexion is None and self.estado_aplicacion == EstadoAplicacion.CONECTANDO:
                
                self._establecer_ocupado(False, 'Los parámetros cambiaron durante la conexión; comprueba de nuevo.')
            
            return
        
        def sitio_coincide(valor):
            
            try:
                
                return isinstance(valor,str) and normalizar_sitio_papelera(valor).casefold()==normalizar_sitio_papelera(self.var_sitio.get()).casefold()
            
            except ValueError:
                
                return False
        
        huella = self._contexto_conectando
        valida = (codigo == 0 and not self.ejecutor.cancelacion.is_set() and self._contexto_conectando == self._huella_conexion() and
                  isinstance(datos, list) and bool(datos) and
                  all(isinstance(f, dict) and isinstance(f.get('Titulo'), str) and f['Titulo'].strip() and
                      ('Id' not in f or isinstance(f['Id'],str) and f['Id'].strip()) and
                      ('SiteUrl' not in f or sitio_coincide(f['SiteUrl'])) for f in datos))
        
        self._invalidar_conexion(conservar_sesion=True)
        
        if not valida:
            
            self._establecer_ocupado(False, 'Conexión no verificada o sin bibliotecas utilizables.')
            self.estado_aplicacion = EstadoAplicacion.ERROR
            self._actualizar_estado_controles()
            messagebox.showerror('Conexión no comprobada', f'No se ha verificado {self.var_sitio.get().strip()}. Revisa Registro: conexión cancelada, URL de sitio incorrecta, respuesta inválida o biblioteca no disponible. Un NotFound no confirma acceso ni existencia del sitio.')
            return
        
        self._contexto_verificado = huella
        sitios = {f.get('SiteUrl') for f in datos if f.get('SiteUrl')}
        efectivo = next(iter(sitios)) if len(sitios)==1 else self.ejecutor.sesion.sitio
        
        try:
            self._sitio_papelera_efectivo = normalizar_sitio_papelera(efectivo)
            raices = {f.get('SiteCollectionUrl') for f in datos if isinstance(f.get('SiteCollectionUrl'),str) and f['SiteCollectionUrl']}
            
            if len(raices)==1:
                raiz = normalizar_sitio_papelera(next(iter(raices)))
                
                if pertenece_al_sitio(self._sitio_papelera_efectivo,raiz):
                    
                    self._raiz_coleccion_papelera = raiz
        
        except ValueError:
            
            self._registrar('Direcciones de papelera sin resolver: falta información válida del sitio o colección.\n')
        
        self._bibliotecas_verificadas = {f['Titulo'].strip().casefold() for f in datos}
        self._bibliotecas_verificadas.update(str(f['Id']).casefold() for f in datos if f.get('Id'))
        identidades = {f.get('UserIdentity') for f in datos if isinstance(f.get('UserIdentity'), str) and f.get('UserIdentity')}
        
        if len(identidades) == 1:
            
            self._identidad_verificada = next(iter(identidades))
        
        titulos = [f['Titulo'] for f in datos]
        self.selector_biblioteca.configure(values=titulos)
        
        if self.var_biblioteca.get().strip().casefold() not in self._bibliotecas_verificadas:
            self.var_biblioteca.set(titulos[0])
        
        self._establecer_ocupado(False, f'Conexión comprobada: {len(titulos)} biblioteca(s) disponibles.')


    def _capturar_filtros_resultados(self):
        """Captura única de los filtros para búsquedas y actualización tras papelera."""
        return construir_filtros(
            
            self.var_filtro_nombre.get(), self.var_filtro_extensiones.get(),
            self.var_versiones_min.get(), self.var_versiones_max.get(),
            self.var_diferencia_min.get(), self.var_diferencia_max.get(),
            self.var_fecha_desde.get(), self.var_fecha_hasta.get(), self.var_maximo_archivos.get(),
            self.var_ordenar_por.get(), self.var_sentido_orden.get(), historial_min=str(self.var_min_mb.get()),
            incluir_version_actual_en_historial=self.var_incluir_actual_historial.get())

    def _buscar(self):
        """Captura el formulario y usa el mismo motor local para ambos orígenes"""
        if self.ocupado or self._dialogo_papelera_activo or self.estado_aplicacion == EstadoAplicacion.CERRANDO:
            
            return
        
        sin_conexion = self.var_origen.get() == ORIGEN_LOCAL
        
        if not sin_conexion and (not self._exigir_conexion() or self._comando_base() is None):
            
            return
        
        biblioteca = (self._contexto_cache['library_name'] if sin_conexion and self._contexto_cache and (self._seleccion_cache_explicita or self._contexto_cache.get('portable_local')) else self.var_biblioteca.get().strip())
        
        if not biblioteca and not sin_conexion:
            
            messagebox.showerror('Biblioteca obligatoria', 'Indica la biblioteca que quieres consultar.')
            
            return
        
        try:
            
            filtros = self._capturar_filtros_resultados()
        
        except (tk.TclError, ValueError) as exc:
            
            messagebox.showerror('Filtro no válido', str(exc))
            
            return
        
        salida = self.var_salida.get()
        ruta_exportacion = self.var_ruta_salida.get().strip() if salida in ('Archivo', 'Ambos') else ''
        
        if salida in ('Archivo', 'Ambos') and not ruta_exportacion:
            
            self._elegir_salida()
            ruta_exportacion = self.var_ruta_salida.get().strip()
            
            if not ruta_exportacion:
                
                return
        
        if ruta_exportacion:ruta_exportacion=str(resolver_ruta_usuario(ruta_exportacion))
        ruta_origen = (self._informacion_cache or {}).get('source_path','') if sin_conexion else ''
        
        if ruta_exportacion:
            
            try:
                
                validar_destino_exportacion(ruta_exportacion, self.cache.raiz, (ruta_origen,))
            
            except (OSError, ValueError) as error:
                
                messagebox.showerror('Archivo CSV de salida no válido', str(error))
                
                return
        
        extra = {'ruta_origen_importada':ruta_origen, 'servicio_cache':self.cache, 'sitio': self.var_sitio.get().strip(), 'biblioteca': biblioteca,
                 'tenant': self.var_tenant.get().strip(), 'salida': salida, 'ruta_exportacion': ruta_exportacion,
                 'filtros': filtros, 'conexion_fechas': {'SiteUrl': self.var_sitio.get().strip(),
                    'ClientId': self.var_id_cliente.get().strip(), 'Tenant': self.var_tenant.get().strip(), 'Authentication': self.var_autenticacion.get()}}
        
        self._guardar_config()
        self._cancelacion_informe.set()
        self._cancelacion_informe = threading.Event()
        self._detencion_solicitada = False
        
        if sin_conexion:
            
            if not self._cache_disponible():
                
                self._cache_no_utilizable("Selecciona una caché válida o importa un CSV desde Archivo.")
                messagebox.showerror("Caché no disponible", "No hay una caché válida seleccionada para consultar.")
                
                return
            
            contexto = self._contexto_cache
            extra.update(sitio=contexto['site_url'], biblioteca=contexto['library_name'], tenant=contexto.get('tenant',''))
            self._establecer_ocupado(True, 'Buscando en la caché local, sin conexión...')
            extra['progreso_informe']=self._iniciar_contadores_informe('cache')
            self._registrar('Consulta local: instantánea histórica; permisos y archivos pueden haber cambiado. No se ejecuta PowerShell.\n')
            threading.Thread(target=buscar_cache, args=(self.cola, self.cache, contexto, extra, self._cancelacion_informe), daemon=True).start()
            
            return
        
        # Nunca entregar la ruta de exportación del usuario al scrip. el recorrido es independiente
        descriptor, temporal = tempfile.mkstemp(prefix='indice_sharepoint_', suffix='.csv')
        os.close(descriptor)

        # Un archivo que no se escriba no puede confundirse con una respuesta vacía válida
        os.unlink(temporal)
        extra.update(cancelacion_operacion=self._cancelacion_informe,ruta_csv=temporal, csv_temporal=temporal, ruta_metadatos=temporal+'.metadata.json',
                     ruta_script=str(resolver_ruta_script(self.var_script.get().strip())), servicio_cache=self.cache)
        comando = self._comando_consulta(biblioteca, 0, 'Archivo', temporal)
        self._filtros_resultados=filtros
        
        if not self._preparar_consulta_progresiva(comando,biblioteca):
            
            self._borrar_csv_temporal(extra);return
        
        self.pestanas.select(1)
        self._establecer_ocupado(True, 'Consultando el recorrido completo de SharePoint...')
        self._registrar(f"Script de consulta: {extra['ruta_script']}\nInforme temporal interno: {temporal}\n")
        self.ejecutor.ejecutar(comando, 'buscar', extra)

    def _fin_buscar(self, codigo, datos, extra):
        """La operación terminó. El CSV se prepara en un hilo sin tocar widgets"""
        self._cerrar_contadores_remotos(codigo)
        self._registrar(f"=== Operación PowerShell finalizada (código {codigo}) ===\n")
        
        if self._detencion_solicitada:
            self._borrar_csv_temporal(extra)
            self._establecer_ocupado(False, 'Consulta cancelada; la conexión continúa activa.' if self._conexion_comprobada() else 'Consulta cancelada; la sesión no está disponible.')
            
            return
        
        if codigo == 130:
            
            self._borrar_csv_temporal(extra)
            self._establecer_ocupado(False, 'Consulta cancelada; la conexión continúa activa.' if self._conexion_comprobada() else 'Consulta cancelada; la sesión no está disponible.')
            return
        
        if codigo != 0:
            
            self._establecer_ocupado(False, "La búsqueda terminó con errores.")
            self._borrar_csv_temporal(extra)
            messagebox.showerror("Error", f"El script terminó con código {codigo}. Revisa la pestaña Registro.")
            return
        
        self._cancelacion_informe.set()
        self._cancelacion_informe = threading.Event()
        progreso=self.ejecutor.sesion.progreso_actual
        
        if progreso is None or progreso.get('SinTelemetria') or (not progreso.get('procesados') and datos):
            
            self._registrar('La consulta no proporcionó progreso remoto por archivo. Los contadores seguirán el informe recibido, no el recorrido de SharePoint.\n')
            extra=dict(extra,progreso_informe=self._iniciar_contadores_informe('informe'))
        
        else:
            
            self._registrar(f"Progreso remoto verificado: encontrados {progreso.get('encontrados',0)}, procesados {progreso.get('procesados',0)}.\n")
        
        if extra.get('ruta_metadatos'):
            
            extra = dict(extra, metadatos_recorrido=cargar_configuracion(Path(extra['ruta_metadatos'])))
            
            try:
                
                Path(extra['ruta_metadatos']).unlink()
            
            except OSError:
                
                pass
        
        self.estado_aplicacion = EstadoAplicacion.PROCESANDO
        self._establecer_ocupado(True, "Leyendo y preparando el informe...")
        threading.Thread(target=preparar_informe,args=(self.cola, datos, extra, self._cancelacion_informe), daemon=True).start()


    def _consultar_fechas_faltantes(self, filas, origen, extra, cancelacion):
        if cancelacion is not self._cancelacion_informe or cancelacion.is_set():
            
            return
        
        conexion = extra.get("conexion_fechas", {})
        
        try:
            
            if uuid.UUID(conexion.get("ClientId", "")).int == 0:
                
                raise ValueError()
        
        except ValueError:
            
            self._establecer_ocupado(False, "El informe no incluye las fechas necesarias.")
            messagebox.showerror("Faltan fechas de modificación","El script no incluye fechas válidas. Para obtenerlas desde la GUI, indica el Client ID de la aplicación "
                "de tu organización y vuelve a buscar. También puedes usar un script que incluya la columna Modificado.")
            
            return
        
        pendientes = list(dict.fromkeys(f["Ruta"] for f in filas if interpretar_fecha_modificacion(f.get("Modificado")) is None))
        self._establecer_ocupado(True, f"Consultando la última modificación de {len(pendientes)} archivo(s)...")
        self._registrar(f"El informe no contiene todas las fechas: se consultarán {len(pendientes)} archivo(s) en SharePoint.\n")
        comando = self._comando_integrado(PS_PAPELERA, dict(conexion, Action="FechasModificacion", Paths=pendientes))
        self.ejecutor.ejecutar(comando, "fechas_modificacion", {"filas": filas, "origen": origen, "extra": extra, "cancelacion": cancelacion})


    def _fin_fechas_modificacion(self, codigo, datos, contexto):
        cancelacion = contexto["cancelacion"]
        if cancelacion is not self._cancelacion_informe or cancelacion.is_set():
            
            return  # Una respuesta antigua no puede liberar una operación nueva
        
        if codigo != 0 or not isinstance(datos, list):
            
            self._establecer_ocupado(False, "No se pudieron consultar las fechas.")
            messagebox.showerror("Consulta de fechas", "No se ha podido completar el filtro de fecha. Revisa la pestaña registro.")
            return
        
        threading.Thread(target=completar_fechas_informe,args=(self.cola, contexto["filas"], datos, contexto["origen"], contexto["extra"], cancelacion),daemon=True).start()


    def _informe_preparado(self, filas, origen, extra, cancelacion):
        
        if cancelacion is not self._cancelacion_informe or cancelacion.is_set():
        
            return
        
        self._registrar(f"Informe preparado desde {origen}: {len(filas)} fila(s).\n")
        reutilizar_vista = (self._origen_resultados == 'cache' and extra.get('sin_conexion') and self._contexto_resultados == extra.get('contexto_cache'))
        self._filtros_resultados = extra.get("filtros", {})
        self.sitio_resultados = extra.get("sitio")
        self._contexto_resultados = extra.get('contexto_cache')
        identidad_resultado = (self._contexto_resultados or {}).get('user_identity')
        
        if not extra.get('sin_conexion') and self._identidad_verificada and identidad_resultado and identidad_resultado != self._identidad_verificada:
            
            self._invalidar_conexion()
            self._registrar('La consulta se autenticó con otra identidad. Vuelve a comprobar la conexión antes de operar remotamente.\n')
        
        self._origen_resultados = 'cache' if extra.get('sin_conexion') else 'sharepoint'
        self._coincidencias_actuales = extra.get('coincidencias', len(filas))
        
        if (extra.get('informacion_cache') and
                extra.get('sitio') == self.var_sitio.get().strip() and
                extra.get('biblioteca') == self.var_biblioteca.get().strip() and
                extra.get('tenant', '') == self.var_tenant.get().strip()):
            
            self._revision_cache += 1
            self._contexto_cache = extra.get('contexto_cache')
            self._informacion_cache = extra['informacion_cache']
            self._seleccion_cache_explicita = True
            self._perfiles_cache = [p for p in self._perfiles_cache if p['context'] != self._contexto_cache]
            
            if self._cache_disponible():
                
                self._perfiles_cache.insert(0, self._informacion_cache)
            
            self.var_usuario_cache.set(self._contexto_cache.get('user_identity', ''))
            self.boton_estado_cache.configure(text='Caché: ' + self._informacion_cache['coverage'])
            self._actualizar_selector_cache()
            self._actualizar_gestor_cache()
            self._actualizar_estado_controles()
            
            if not extra.get('sin_conexion'):
                self._descubrir_cache(False)
        
        if extra.get('error_cache'):
            
            self._registrar('Caché no actualizada: ' + extra['error_cache'] + '\n')
        
        self.pestanas.select(0)
        
        def completado():
            
            self._inventario_resultados = extra.get('inventario_resultados', list(self.datos.values()))
            self._establecer_ocupado(False)  # La carga/sincronización ya actualizó los acumulados
            filtros = extra.get("filtros", {})
            columna_orden = filtros.get("ordenar_por")
            
            if columna_orden:
                
                descendente = filtros.get("descendente", True)
                self.orden_inverso[columna_orden] = not descendente
                
                for clave, titulo, _ancho, _alineacion in COLUMNAS:
                    
                    indicador = (" ▼" if descendente else " ▲") if clave == columna_orden else ""
                    self.tabla.heading(clave, text=self._titulo_historial(clave,titulo) + indicador)
            
            coincidencias = extra.get("coincidencias", len(filas))
            resumen = f"{len(filas)} archivo(s) mostrados de {coincidencias} coincidencia(s)"
            
            if len(filas) < coincidencias:
                
                self.var_estado.set(resumen)
            
            origen_visible = 'Caché local' if extra.get('sin_conexion') else 'SharePoint'
            self.var_estado.set(f"{origen_visible} · {resumen}")
            
            if extra.get('informacion_cache'):
                informacion = extra['informacion_cache']
                self._registrar(f"Índice: {informacion['record_count']} archivo(s), cobertura {informacion['coverage']}, generado {informacion['generated_at']}.\n")
                
                if informacion['coverage'] != 'completa' or informacion.get('pending_records'):
                    
                    self._registrar('Advertencia: cobertura parcial o registros pendientes; consulta Estado caché.\n')
            
            ruta = extra.get("ruta_exportada")
            
            if ruta:
                
                self.var_estado.set(f"{resumen} · CSV: {ruta}")
            
            if extra.get("fechas_desconocidas"):
                
                messagebox.showwarning("Fechas no disponibles",
                    
                    f"{extra['fechas_desconocidas']} archivo(s) no pudieron comprobarse. " +
                    ("Se excluyeron del filtro de fecha." if fecha_activa(filtros) else "Quedan al final al ordenar por fecha.") + " Revisa Registro.")
            
            if not filas:
                
                messagebox.showinfo("Sin resultados", "No se encontraron archivos que cumplan los filtros.")
            
            elif ruta:
                
                messagebox.showinfo("Búsqueda completada", f"{resumen}.\n\nCSV guardado en:\n{ruta}")
        
        if reutilizar_vista:
            
            self._sincronizar_resultados(filas,al_terminar=completado,estadisticas=extra.get("estadisticas_historial"))
        
        else:
            
            self._cargar_resultados(filas, al_terminar=completado,estadisticas=extra.get("estadisticas_historial"))


    @staticmethod
    def _borrar_csv_temporal(extra):
        """Elimina el CSV temporal del modo Pantalla, si existe"""
        for clave in ('csv_temporal', 'ruta_metadatos'):
            
            temporal = extra.get(clave) if extra else None
            
            if temporal:
                
                try:
                    
                    os.remove(temporal)
                
                except OSError:
                    
                    pass


    def _validar_contexto_papelera(self):
        """Exige autorización remota actual y un contexto de sitio/biblioteca compatible"""
        if not self._exigir_conexion():
            
            return False
        
        if not self._identidad_verificada:
            
            messagebox.showerror('Identidad de sesión desconocida', 'Comprueba la conexión con tus propias credenciales antes de operar. El autor del inventario no autentica la sesión.')
            
            return False
        
        contexto = getattr(self, '_contexto_resultados', None)
        
        if contexto:
            
            from aplicacion.servicios.cache import sitio_normalizado
            
            if (sitio_normalizado(self.var_sitio.get()) != contexto['site_url'] or
                    self.var_biblioteca.get().casefold() not in (contexto['library_name'].casefold(), contexto.get('library_id', '').casefold()) or
                    (not contexto.get('portable_local') and self.var_tenant.get().strip().casefold() != contexto.get('tenant', ''))):
                
                messagebox.showerror('Contexto modificado', 'Vuelve a buscar en el sitio y biblioteca seleccionados antes de operar.')
                
                return False
            
            if (getattr(self, '_origen_resultados', '') == 'cache' and not contexto.get('user_identity') and not self._identidad_verificada):
                
                messagebox.showerror('Identidad no verificada', 'Comprueba la conexión con una identidad de usuario válida antes de operar; la instantánea no autoriza por sí sola.')
                return False
        
        return True

    def _comando_papelera(self, accion, parametros=None):
        """PowerShell integrado de tamaño fijo; sus parámetros van por stdin"""
        datos = {"SiteUrl": self.var_sitio.get().strip(),
                 "ClientId": self.var_id_cliente.get().strip(),
                 "Tenant": self.var_tenant.get().strip(),
                 "Authentication": self.var_autenticacion.get(), "Action": accion}
        
        datos.update(parametros or {})
        contexto = getattr(self, '_contexto_resultados', None)
        
        if accion in ('Eliminar', 'Consultar', 'Reciclar', 'PrepararPapelera', 'EjecutarPapelera'):
            # La procedencia del CSV no es la identidad de la conexión autenticada
            datos['ExpectedIdentity'] = self._identidad_verificada or ''
            datos['ExpectedLibrary'] = self.var_biblioteca.get().strip()
            datos['ExpectedLibraryId'] = (contexto or {}).get('library_id','')
        
        return self._comando_integrado(PS_PAPELERA, datos)


    def _comando_consulta(self, biblioteca, minimo_mb, salida, ruta_csv):
        datos = {"ScriptPath": str(resolver_ruta_script(self.var_script.get().strip()).resolve()),
                 "SiteUrl": self.var_sitio.get().strip(), "Library": biblioteca,
                 "MinVersionSizeMB": minimo_mb, "OutputType": salida, "CsvPath": ruta_csv,
                 "ClientId": self.var_id_cliente.get().strip(), "Tenant": self.var_tenant.get().strip(),
                 "Authentication": self.var_autenticacion.get(), "MetadataPath": ruta_csv + ".metadata.json", "IncludeInternalData": True}
        
        return self._comando_integrado(PS_CONSULTA, datos)


    def _comando_integrado(self, programa, datos):
        """Delega en el único constructor de comandos del servicio PowerShell"""
        comando = construir_comando_integrado(self.var_ejecutable.get().strip(), programa, datos)
        
        if programa == PS_CONSULTA:
            
            comando.operacion_sesion = 'consulta'
        
        elif programa == PS_PAPELERA:
            
            comando.operacion_sesion = {'Bibliotecas':'bibliotecas','FechasModificacion':'metadatos',
                'PrepararPapelera':'preparar_papelera','EjecutarPapelera':'ejecutar_papelera'}.get(datos.get('Action'))
        
        comando.parametros_sesion = dict(datos)
        
        return comando

    def _procesar_cola(self):
        """Procesa hasta 200 mensajes por turno; se reprograma cada INTERVALO_COLA_MS

        Este método vive en el hilo de la GUI, así que SÍ puede tocar widgets.
        El hilo de PowerShell solo hace "cola.put"; aquí se hace el resto.
        """
        if self._cerrando_papelera:
            return
        
        self._actualizar_progreso_remoto()
        self._volcar_registro()
        
        try:
            
            for _ in range(200):
                mensaje = self.cola.get_nowait()
                
                if mensaje[0] == 'sesion_perdida':
                    
                    if mensaje[1] == self.ejecutor.sesion.generacion:
                        
                        self._invalidar_conexion(conservar_sesion=True)
                        self._registrar('Sesión no válida: '+mensaje[2]+'\n')
                        self.var_estado.set(mensaje[2])
                
                elif mensaje[0]=='parcial_exportado':
                    
                    if mensaje[1] is self._cancelacion_informe:
                        
                        self._establecer_ocupado(False,'Recuperación cancelada.' if mensaje[1].is_set() else 'Inventario parcial recuperado: '+mensaje[2])
                        
                        if mensaje[3]:messagebox.showerror('No se pudo recuperar',mensaje[3])
                
                elif mensaje[0] == 'cancelacion_bloqueada':
                    
                    self._ofrecer_cancelacion_forzada(*mensaje[1:])
                
                elif mensaje[0] == 'diagnostico_permisos':
                    
                    self._recibir_diagnostico(*mensaje[1:])
                
                elif mensaje[0] == 'preferencias_recalculadas':
                    
                    self._recibir_preferencias_recalculadas(*mensaje[1:])
                
                elif mensaje[0] == 'intercambio_cache':
                    
                    self._recibir_intercambio_cache(*mensaje[1:])
                
                elif mensaje[0] == 'cache_disponible':
                    
                    self._recibir_perfiles_cache(*mensaje[1:])
                
                elif mensaje[0] == 'cache_eliminada':
                    
                    if not mensaje[1]:
                        
                        self._cache_no_utilizable('La caché se ha eliminado.')
                    
                    if mensaje[1]:
                        
                        messagebox.showerror('Caché local', mensaje[1])
                    
                    self._descubrir_cache(False)
                
                elif mensaje[0] == 'cache_mutada':
                    
                    if mensaje[1]:
                        
                        messagebox.showwarning('Caché invalidada', mensaje[1])
                    
                    self._descubrir_cache(False)
                
                elif mensaje[0] == "papelera_actualizada":
                    
                    self._recibir_papelera_actualizada(*mensaje[1:])
                
                elif mensaje[0] == 'bandeja_error':
                    
                    self._icono_bandeja = None
                    self._registrar(mensaje[1]+'\n')
                    self.var_estado.set(mensaje[1])
                    
                    if self.state() == 'withdrawn':
                        
                        self._mostrar_desde_bandeja()
                
                elif mensaje[0] == "bandeja":
                    
                    (self._cerrar if mensaje[1] == "salir" else self._mostrar_desde_bandeja)()
                    
                    if mensaje[1] == "salir":
                        
                        return
                
                elif mensaje[0] == "log":
                    
                    self._registrar(mensaje[1])
                
                elif mensaje[0] == "fase":
                    
                    if mensaje[2] is self._cancelacion_informe and not mensaje[2].is_set():
                        
                        self.estado_aplicacion = EstadoAplicacion(mensaje[1])
                        self.var_estado.set(mensaje[1])
                        self._actualizar_estado_controles()
                
                elif mensaje[0] == "fechas_pendientes":
                    
                    self._consultar_fechas_faltantes(*mensaje[1:])
                
                elif mensaje[0] == "informe":
                    
                    self._informe_preparado(*mensaje[1:])
                
                elif mensaje[0] == "error_informe":
                    
                    _, error, cancelacion = mensaje
                    
                    if cancelacion is self._cancelacion_informe and not cancelacion.is_set():
                        
                        if self.var_origen.get() == ORIGEN_LOCAL:
                            
                            self._cache_no_utilizable(error)
                        
                        self._establecer_ocupado(False, "No se pudo cargar el informe.")
                        self._registrar(f"Error de informe: {error}\n")
                        messagebox.showerror("Informe no válido", error)
                
                elif mensaje[0] == "fin":
                    
                    _, tarea, codigo, datos, extra = mensaje
                    
                    if extra and extra.get("_revision_proceso", self.ejecutor._revision) != self.ejecutor._revision:
                        
                        self._borrar_csv_temporal(extra)
                        
                        continue
                    
                    if tarea=='buscar' and extra and extra.get('cancelacion_operacion') is not None and extra['cancelacion_operacion'] is not self._cancelacion_informe:
                        
                        self._borrar_csv_temporal(extra)
                        
                        continue
                    
                    if tarea=='fechas_modificacion' and extra and extra.get('cancelacion') is not None and extra['cancelacion'] is not self._cancelacion_informe:
                        
                        continue
                    
                    if extra and extra.get('_sesion_invalida'):
                        
                        self._invalidar_conexion(conservar_sesion=True)
                    
                    if self.ejecutor.cancelacion.is_set():
                        
                        if tarea=='buscar':self._cerrar_contadores_remotos(130)
                        
                        self._borrar_csv_temporal(extra or {})
                        
                        if self._intercambio_cache_activo is None and self._tarea_carga is None:
                            
                            texto=('Consulta cancelada; la conexión continúa activa.' if tarea in ('buscar','fechas_modificacion') and self._conexion_comprobada() else 'Operación cancelada o desconectada.')
                            self._establecer_ocupado(False,texto)
                        
                        continue
                    
                    if tarea == "preparar_papelera":
                        
                        self._fin_preparar_papelera(codigo, datos, extra)
                    
                    elif tarea == "ejecutar_papelera":
                        
                        self._fin_ejecutar_papelera(codigo, datos, extra)
                    
                    elif tarea == "fechas_modificacion":
                        
                        self._fin_fechas_modificacion(codigo, datos, extra)
                    
                    elif tarea == "bibliotecas":
                        
                        self._fin_bibliotecas(codigo, datos, extra)
                    
                    elif tarea == "buscar":
                        
                        self._fin_buscar(codigo, datos, extra)
                    
                    else:
                        
                        self._registrar(f'Respuesta de tarea desconocida descartada: {tarea}. No se alteran resultados.\n')
        
        except queue.Empty:
            pass  # No hay más mensajes por ahora
        
        except Exception as error:
            # Frontera de eventos: una respuesta inesperada no debe detener la cola Tk
            if self._cerrando_papelera:
                
                return
            
            self._gestionar_error("Procesar respuesta", error)
        
        if self._cerrando_papelera:
            
            return
        
        # Reprogramar: el bucle "en directo" de la GUI
        self._tarea_cola = self.after(INTERVALO_COLA_MS, self._procesar_cola)


    def _detener(self):
        """Cancela lecturas cooperativamente y conserva los mecanismos de papelera

        Si se detiene una eliminación a medias, los archivos YA enviados a la papelera siguen allí aunque la tabla no lo refleje.
        Conviene repetir la búsqueda.
        """
        if getattr(self,'_preferencias_en_actualizacion',False):
            
            return  # La aplicación de un ajuste ya guardado debe terminar de forma coherente
        
        if getattr(self,'_diagnostico_en_curso',None) is not None:
            
            self._cancelar_diagnostico()
            self.estado_aplicacion = EstadoAplicacion.CANCELANDO
            self._actualizar_estado_controles()
            
            return
        
        if self._actualizando_papelera:
            
            self.var_estado.set('La operación remota terminó; se está guardando el estado verificado. Espera a que finalice la actualización local.')
            
            return
        
        if self._intercambio_cache_activo is not None:
            
            self._cancelacion_informe.set()
            self.estado_aplicacion = EstadoAplicacion.CANCELANDO
            self.var_estado.set('Cancelando la operación local; se conservarán las cachés anteriores.')
            self._actualizar_estado_controles()
            
            return
        
        proceso_activo = (self.ejecutor.sesion.ocupada or (self.ejecutor.proceso is not None and self.ejecutor.proceso is not self.ejecutor.sesion.proceso and self.ejecutor.proceso.poll() is None))
        self.estado_aplicacion = EstadoAplicacion.CANCELANDO
        pendiente = self._operacion_papelera_pendiente
        
        if pendiente and pendiente.get('operacion') != 'archivo':
            
            from pathlib import Path
            Path(self._ruta_cancelacion_papelera).touch()
            self.var_estado.set('Cancelando pendientes; se comprobará el estado final. Las versiones ya recicladas no se restauran.')
            self._registrar('Cancelación solicitada: las versiones ya recicladas no se restauran.\n')
            
            return
        
        peticion=self.ejecutor.sesion._peticion_activa
        lectura=peticion is not None and peticion[2] in ('consulta','metadatos')
        trabajo=self.ejecutor._operacion_pendiente
        lectura_pendiente=trabajo is not None and trabajo[1] in ('buscar','fechas_modificacion')
        
        if pendiente is None and (lectura or lectura_pendiente or not proceso_activo or self.ejecutor.proceso is not self.ejecutor.sesion.proceso) and self._solicitud_conexion is None:
            self._detencion_solicitada=True
            self._cancelacion_informe.set()
            
            if lectura or lectura_pendiente or proceso_activo:
                
                self.ejecutor.cancelar_consulta()
                self.var_estado.set('Cancelando consulta…')
                self._registrar('Cancelando consulta en un punto seguro; se conserva la conexión de SharePoint.\n')
                self._actualizar_estado_controles()
            
            else:
                # Procesamiento/importación/exportación locales
                
                if self._tarea_carga is not None:self._limpiar()
                
                self._establecer_ocupado(False,'Consulta local cancelada; la sesión remota no se ha modificado.')
            
            return
        
        self._invalidar_papelera_incierta()
        self._detencion_solicitada = True
        self.ejecutor.detener()
        self._cancelacion_informe.set()
        
        if self._tarea_carga is not None:
            
            self._limpiar()
        
        if not proceso_activo:
            
            self._establecer_ocupado(False, "Operación detenida.")
        
        self._registrar("Proceso detenido por el usuario.\n")


    def _ofrecer_cancelacion_forzada(self,generacion,identificador,operacion):
        """Aviso excepcional- El uuario elige esperar o perder la sesión bloqueada"""
        sesion=self.ejecutor.sesion
        
        if sesion._peticion_activa!=(generacion,identificador,operacion) or not sesion.ocupada:return
        self.var_estado.set('Cancelando consulta… esperando a que termine la petición actual.')
        padre=getattr(self,'ventana_preferencias',None)
        
        if padre is None or not padre.winfo_exists():padre=self
        
        if messagebox.askyesno('Consulta bloqueada','La petición actual todavía no ha llegado a un punto seguro de cancelación. Puedes seguir esperando. '
                'Si terminas PowerShell, se perderá la sesión autenticada y tendrás que volver a conectar. '
                '¿Quieres terminar el proceso y desconectar?',parent=padre,default='no'):
            
            if sesion.forzar_cancelacion(generacion,identificador):
                
                self._registrar('Cancelación forzada confirmada: se pierde la sesión SharePoint. No se reintenta la operación.\n')
                self._invalidar_conexion(conservar_sesion=True)

    def _ocultar_ayudas(self):
        """Cancelar temporizadores desde su widget propietario antes de destruir Tk"""
        ayuda = getattr(self, 'ayuda_cabeceras', None)
        
        if ayuda is not None:
            ayuda.ocultar()
        
        def recorrer(padre):
            
            for control in list(padre.winfo_children()):
                
                ayuda = getattr(control, 'ayuda_contextual', None)
                
                if ayuda is not None:
                    
                    ayuda.ocultar()
                
                if control.winfo_exists():
                    
                    recorrer(control)
        
        recorrer(self)

    def destroy(self):
        """retirar ayudas antes del cierre de sus widgets propietarios"""
        if hasattr(self,'menus_edicion'):self.menus_edicion.cerrar()
        self._ocultar_ayudas()
        
        if hasattr(self,'gestor_registro'):self.gestor_registro.cerrar()
        
        super().destroy()

    def _cerrar(self):
        """Salir del todo (menú Archivo > Salir o bandeja > Salir)"""
        if self._cerrando_papelera:
            
            return
        
        self._cerrando_papelera = True
        self._preparacion_papelera = None
        self._invalidar_papelera_incierta()
        self.estado_aplicacion = EstadoAplicacion.CERRANDO
        self._actualizar_estado_controles()
        self._guardar_config()
        self.ejecutor.cerrar()
        self._cancelacion_informe.set()
        
        try:
            
            self.barra.stop()
        
        except tk.TclError:
            
            pass
        
        self._ocultar_ayudas()
        
        for identificador in self.tk.call("after", "info"):
            
            if identificador is not None:
                
                try:
                    
                    self.after_cancel(identificador)
                
                except tk.TclError:
                    
                    pass
        
        self._detener_bandeja()
        
        try:
            
            self.destroy()
        
        except tk.TclError:
            
            pass


# Alias público mantiene integraciones sin duplicar módulos ni clases
Tooltip = AyudaContextual

# Compatibilidad
Aplicacion._log = Aplicacion._registrar
Aplicacion._set_ocupado = Aplicacion._establecer_ocupado

# Reexportaciones intencionadas 
__all__ = ['ALIAS_COLUMNAS', 'ALTO_FILA_TABLA', 'ARCHIVO_CONFIG', 'AccionesPapelera', 'Aplicacion', 'AyudaContextual', 'BandejaSistema', 'CLIENT_ID_POR_DEFECTO', 'COLOR_BOTON_PELIGRO', 'COLOR_FILA_ALTERNA', 'COLOR_FONDO_REGISTRO', 'COLOR_TEXTO_REGISTRO', 'COLUMNAS', 'COLUMNAS_NUMERICAS', 'COLUMNAS_TAMANO', 'ComandoPowerShell', 'ControlEstado', 'DOCUMENTACION_CONEXION', 'Dialogos', 'EjecutorPowerShell', 'EstadoAplicacion', 'FUENTE_REGISTRO', 'ICONO_BANDEJA', 'INTERVALO_COLA_MS', 'MARCA_FIN', 'MARCA_INICIO', 'MAX_RUTAS_EN_AVISO', 'MIN_TAMANO_HISTORIAL_MB_POR_DEFECTO', 'ORDENES_RESULTADOS', 'ORIGEN_LOCAL', 'ORIGEN_REMOTO', 'PS_CONSULTA', 'PS_PAPELERA', 'PS_SALIDA_JSON', 'PanelBusqueda', 'PanelCache', 'PanelRegistro', 'PanelResultados', 'Path', 'RAIZ_PROYECTO', 'SALIDA_POR_DEFECTO', 'SCRIPT_POR_DEFECTO', 'SENTIDOS_RESULTADOS', 'ScrolledText', 'TAMANO_MINIMO', 'TAMANO_VENTANA', 'TEMA_TTK', 'TEXTO_BANDEJA_MOSTRAR', 'TEXTO_BANDEJA_SALIR', 'TEXTO_ELIMINAR', 'TITULO_ICONO_BANDEJA', 'TITULO_VENTANA', 'Tooltip', 'USAR_BANDEJA', 'base64', 'buscar_cache', 'cargar_configuracion', 'completar_fechas_informe', 'construir_comando_integrado', 'construir_enlace_archivo', 'construir_filtros', 'csv', 'datetime', 'decimal_valido', 'detectar_powershell', 'diferencia_total', 'fecha_activa', 'filedialog', 'filtrar_resultados', 'formatear_fecha_modificacion', 'formatear_tamano', 'guardar_configuracion', 'interpretar_fecha_modificacion', 'interpretar_json_resultados', 'invalidar_versiones', 'json', 'leer_csv_resultados', 'math', 'messagebox', 'normalizar_fila', 'normalizar_resultados', 'ordenar_y_limitar_resultados', 'os', 'preparar_informe', 'queue', 're', 'shutil', 'sys', 'tempfile', 'threading', 'tk', 'tkfont', 'ttk', 'uuid', 'webbrowser']
