"""Panel especializado extraído de la interfaz existente. Solo el hilo principal debe invocar sus métodos Tkinter"""
from __future__ import annotations

from tkinter import messagebox, TclError
from aplicacion.configuracion import MAX_RUTAS_EN_AVISO
from aplicacion.nucleo.modelos import invalidar_versiones
from aplicacion.utilidades.formato import formatear_tamano
from copy import deepcopy
from uuid import uuid4
from aplicacion.interfaz.dialogos_versiones import confirmar_reciclado, seleccionar_versiones


class AccionesPapelera:
    """Agrupa controles y eventos de este panel.   Comparte el estado de Aplicacion"""

    def _rango_versiones(self, iid):
        """Recupera un historial vivo- seleccionar límites nunca modifica SharePoint"""
        self._solicitar_papelera([iid], 'rango_versiones')

    def _eliminar(self, iids):
        """Prepara en vivo uno o varios archivos completos antes de confrimar"""
        self._solicitar_papelera(iids, 'archivo')

    def _fin_eliminar(self, codigo, datos, extra):
        """ una respuesta del protocolo antiguo no autoriza cambios

        La ejecución actual usa preparación, confirmación, firma y la respuesta de EjecutarPapelera
        """
        self._registrar('Respuesta de papelera antigua descartada: faltan preparación y confirmación vinculadas.\n')
        messagebox.showerror('Respuesta no autorizada', 'El protocolo antiguo no permite confirmar una operación. Consulta el estado actual mediante las acciones de papelera.')

    def _solicitar_papelera(self, iids, operacion):
        """Consulta únicamente los seleccionados; el origen local no altera las operaciones"""
        if operacion not in ('archivo', 'rango_versiones', 'versiones_anteriores') or getattr(self, '_dialogo_papelera_activo', False):
            return
        

        iids=list(dict.fromkeys(i for i in iids if i in self.datos))
        
        if operacion != 'archivo' and len(iids) != 1:
            return
        
        if self.ocupado or not iids:
            return
        
        if not self._validar_operacion_gui() or not self._validar_contexto_papelera():
            return
        
        esperados={self.datos[i]['Ruta']:self.datos[i].get('FileId') or '' for i in iids}
        
        extra={'por_ruta':{self.datos[i]['Ruta']:i for i in iids},'esperados':esperados,
               'solicitud':uuid4().hex,'operacion':operacion,'contexto':self._contexto_resultados,'huella':self._huella_conexion()}
        
        comando=self._comando_papelera('PrepararPapelera',{'Operation':operacion,'Paths':list(esperados),'ExpectedFiles':esperados})
        self._preparacion_papelera = extra
        self._establecer_ocupado(True,'Consultando estado y permisos actuales de los archivos seleccionados...')
        
        try:
            self.ejecutor.ejecutar(comando,'preparar_papelera',extra)
        
        except Exception as error:
            self._preparacion_papelera = None
            self._establecer_ocupado(False)
            messagebox.showerror('No se pudo consultar el historial', str(error))

    def _todas_versiones(self, iid):
        """Solicita todas las versiones anteriores, conservando siempre la actual."""
        self._solicitar_papelera([iid],'versiones_anteriores')

    def _fin_preparar_papelera(self, codigo, datos, extra):
        
        """Confirma datos vivos coherentes y limita la ejecución a los elementos aceptados."""
        
        from aplicacion.servicios.papelera import validar_preparacion_papelera
        
        pendiente = getattr(self, '_preparacion_papelera', None)
        
        if pendiente is None or any(extra.get(k) != pendiente.get(k) for k in pendiente):
            return
        
        self._preparacion_papelera = None
        self._establecer_ocupado(False)
        
        if self.ejecutor.cancelacion.is_set():
            return
        
        if codigo != 0 or extra.get('huella') != self._huella_conexion() or extra.get('contexto') != self._contexto_resultados:
            messagebox.showerror('Preparación no completada','La conexión o los resultados cambiaron, o SharePoint rechazó la consulta. No se envió nada a la papelera.')
            return
        
        try:
            entradas,errores=validar_preparacion_papelera(datos,extra['esperados'],extra['operacion'])
        except (ValueError,KeyError,TypeError) as error:
            messagebox.showerror('Respuesta actual no válida',str(error));return
        
        if not entradas:
            messagebox.showinfo('Sin operaciones disponibles','\n'.join(errores) or 'No hay versiones anteriores disponibles.');return
        
        self._dialogo_papelera_activo = True
        self._actualizar_estado_controles()
        
        try:
            if extra['operacion'] == 'rango_versiones':
                
                seleccion = seleccionar_versiones(self, entradas[0])
                
                if seleccion is None:
                    return
                
                # No confiar en un resultado arbitrario del modal: reconstruir el rango a partir de la colección viva validada, incluidos IDs y firma.
                from aplicacion.nucleo.rango_versiones import seleccionar_rango
                
                entradas = [seleccionar_rango(entradas[0], *seleccion['Rango'])]
            
            if extra['operacion'] == 'archivo':
                texto = 'Se enviarán los archivos completos y todas sus versiones:\n\n' + '\n'.join(f"{e['EstadoActual']['Nombre']}\nRuta: {e['Ruta']} · GUID: {e['FileId']}\n"
                    f"{e['EstadoActual']['NumVersiones']} versiones totales · actual {formatear_tamano(e['EstadoActual']['TamanoActualMB'])} MB · "
                    f"historial completo {formatear_tamano(e['EstadoActual']['TamanoVersionesMB'])} MB" for e in entradas[:MAX_RUTAS_EN_AVISO])
                
                if len(entradas) > MAX_RUTAS_EN_AVISO:
                    texto += f'\nY {len(entradas)-MAX_RUTAS_EN_AVISO} archivo(s) más. Total: {len(entradas)}.'
                
                if errores:
                    texto += '\n\nNo se operará sobre:\n' + '\n'.join(errores[:MAX_RUTAS_EN_AVISO])
                
                aceptada = messagebox.askyesno('Enviar archivos completos con su historial', texto,
                    icon='warning', default='no', parent=self)
            else:
                aceptada = confirmar_reciclado(self, deepcopy(entradas))
            
            if aceptada is not True:
                return
        
        except (ValueError, KeyError, TypeError) as error:
            messagebox.showerror('Selección no válida', str(error))
            return
        
        finally:
            self._dialogo_papelera_activo = False
            
            try:
                
                if not self._cerrando_papelera and self.winfo_exists():
                    self._actualizar_estado_controles()
            
            except TclError:
                pass  # El cierre de la aplicación destruye también sus modales
        
        if self._cerrando_papelera:
            return
        
        if (self.ocupado or not self._validar_contexto_papelera() or
                extra['huella'] != self._huella_conexion() or extra['contexto'] != self._contexto_resultados):
            return
        
        import threading
        
        self._cancelacion_papelera = threading.Event()
        self._operacion_papelera_pendiente = dict(extra, entradas=entradas)
        
        import tempfile
        
        from pathlib import Path
        
        try:
            with tempfile.NamedTemporaryFile(prefix='archivos_pesados_cancelar_', delete=False) as archivo:
                self._ruta_cancelacion_papelera = archivo.name
            Path(self._ruta_cancelacion_papelera).unlink()
            extra = dict(extra, ruta_cancelacion=self._ruta_cancelacion_papelera)
            parametros = {'Confirmed': True, 'CancellationPath': self._ruta_cancelacion_papelera,
                'Operation': extra['operacion'],
                'Entries': [{k: v for k, v in e.items() if k != 'EstadoActual'} for e in entradas]}
            comando = self._comando_papelera('EjecutarPapelera', parametros)
        
        except (OSError, ValueError) as error:
            # Todavía no se lanzó ningún proceso: no alterar tabla ni caché
            self._operacion_papelera_pendiente = None
            messagebox.showerror('No se pudo preparar el reciclado', str(error))
            return
        
        self._establecer_ocupado(True, 'Enviando únicamente los elementos confirmados a la papelera...')
        
        try:
            self.ejecutor.ejecutar(comando, 'ejecutar_papelera', dict(extra, entradas=entradas))
        
        except Exception as error:
            # Frontera del ejecutor no asumir que una petición incierta no salió
            self._invalidar_papelera_incierta()
            self._establecer_ocupado(False)
            messagebox.showerror('No se pudo iniciar el reciclado', str(error))

    def _fin_ejecutar_papelera(self, codigo, datos, extra):
        """Usa el estado posterior obtenido por SharePoint y procesa solo las filas afectadas"""
        import threading
        from aplicacion.servicios.papelera import completar_papelera
        
        pendiente = getattr(self, '_operacion_papelera_pendiente', None)
        
        if pendiente is None or extra.get('entradas') != pendiente.get('entradas'):
            return
        
        self._operacion_papelera_pendiente = None
        
        from pathlib import Path
        
        if extra.get('ruta_cancelacion'):
            try:
                Path(extra['ruta_cancelacion']).unlink(missing_ok=True)
            except OSError as error:
                self._registrar(f'No se pudo retirar la señal temporal: {error}\n')
        
        from aplicacion.servicios.papelera import validar_respuesta_papelera
        
        try:
            validar_respuesta_papelera(datos,extra['entradas'])
        
        except ValueError as error:
            self._registrar('Respuesta de papelera no verificable: '+str(error)+'\n')
            datos=None  # El trabajador marca incertidumbre; no se reinterpreta el protocolo.
        
        if isinstance(datos, list) and any(d.get('HistorialCambiado') for d in datos if isinstance(d, dict)) and not any(d.get('VersionesRecicladas') or d.get('Eliminado') or d.get('ResultadoIncierto') for d in datos if isinstance(d, dict)):
            self._establecer_ocupado(False)
            messagebox.showwarning('Historial modificado', 'El historial cambió después de confirmar. No se recicló nada. Revisa los datos actuales y confirma de nuevo.')
            self._solicitar_papelera(list(extra['por_ruta'].values()), extra['operacion'])
            return
        
        if isinstance(datos, list):
            
            for dato in datos:
                
                if isinstance(dato, dict):
                    self._registrar(f"Papelera: procesadas {dato.get('Procesadas', 0)}, recicladas {len(dato['VersionesRecicladas']) if isinstance(dato.get('VersionesRecicladas'), list) else 0}, fallidas {dato.get('Fallidas', 0)}, no procesadas {dato.get('NoProcesadas', 0)}.\n")
                    if dato.get('Cancelada'):
                        messagebox.showinfo('Procesamiento cancelado', 'Se cancelaron las versiones pendientes. Las versiones ya recicladas no se restauran. Se actualizarán los datos verificados.')
        
        # Un rechazo previo a cualquier modificación no es un resultado parcial
        if isinstance(datos, list) and datos and len(datos) == len(extra['entradas']):
            esperados = {e['Ruta']:e['FileId'] for e in extra['entradas']}
            rechazados = {d.get('Ruta') for d in datos if isinstance(d,dict) and
                d.get('RechazadoSinCambios') is True and d.get('Error') and
                d.get('Ruta') in esperados and d.get('FileId') == esperados[d['Ruta']] and
                d.get('Eliminado') is False and d.get('ResultadoIncierto') is False and
                d.get('VersionesRecicladas') == [] and type(d.get('Procesadas')) is int and d['Procesadas'] == 0}
            
            if rechazados == set(esperados):
                self._establecer_ocupado(False, 'Operación rechazada: no se recicló ningún archivo ni versión.')
                errores = [str(d['Error']) for d in datos]
                self._registrar('Papelera rechazada sin cambios: '+'\n'.join(errores)+'\n')
                messagebox.showwarning('Operación rechazada sin cambios', '\n'.join(errores[:MAX_RUTAS_EN_AVISO]))
                return
        
        self._revision_rango_pendiente = (extra if isinstance(datos, list) and any(isinstance(d, dict) and d.get('HistorialCambiado') for d in datos) and not any(isinstance(d, dict) and d.get('ResultadoIncierto') for d in datos) else None)
        
        if codigo != 0:
            self._registrar(f'Papelera terminó con código {codigo}; solo se aplicarán confirmaciones verificables.\n')
        try:
            filtros=self._capturar_filtros_resultados()
            self._filtros_resultados=filtros
        
        except ValueError as error:
            self._registrar(f'Filtros editados no válidos. Se conservan los de la consulta: {error}\n')
            filtros=self._filtros_resultados
        
        self._actualizando_papelera = True
        self._establecer_ocupado(True,'Actualizando los archivos afectados y aplicando filtros...')
        threading.Thread(target=completar_papelera,args=(self.cola,self.cache,extra.get('contexto'),
            self._inventario_resultados or list(self.datos.values()),datos,extra['entradas'],filtros,self._cancelacion_papelera),daemon=False).start()

    def _recibir_papelera_actualizada(self, filas, informacion, contexto, errores, coincidencias, cancelacion=None, inventario=None):
        """La actualización local no vuelve a autenticar ni recorre bibliotecas"""
        if cancelacion is not None and (cancelacion is not self._cancelacion_papelera or cancelacion.is_set()):
            return
        self._actualizando_papelera = False
        estadisticas = getattr(filas,'estadisticas',None)
        self._inventario_resultados = inventario if inventario is not None else list(filas or ())
        
        if filas is None:
            filas=[invalidar_versiones(f) for f in self.datos.values()]
        
        if contexto is not None:
            self._revision_cache+=1
            self._perfiles_cache=[p for p in self._perfiles_cache if p['context']!=contexto]
            
            if informacion and self._cache_consultable(informacion):
                self._perfiles_cache.append(informacion)
            
            if self._contexto_cache == contexto:
                self._informacion_cache=informacion
                
                if not self._cache_disponible() and self.var_origen.get()=='Caché local — Consulta sin conexión':
                    self._cache_no_utilizable('El resultado de papelera requiere actualizar el índice.')
        self._coincidencias_actuales=coincidencias if coincidencias is not None else len(filas)
        
        def terminar():
            revision = getattr(self, '_revision_rango_pendiente', None)
            self._revision_rango_pendiente = None
            self._establecer_ocupado(False)
            
            if errores:
                self._registrar('Papelera: '+ '\n'.join(errores)+'\n')
                messagebox.showwarning('Resultado parcial o desactualizado','\n'.join(errores[:MAX_RUTAS_EN_AVISO]))
            
            else:
                messagebox.showinfo('Papelera completada','Operación confirmada. Se actualizaron los archivos afectados y sus filtros.')
            
            if revision and revision['operacion'] != 'archivo':
                rutas = set(revision['por_ruta'])
                self._solicitar_papelera([i for i, fila in self.datos.items() if fila['Ruta'] in rutas], revision['operacion'])
        
        self._actualizar_selector_cache()
        self._descubrir_cache(False)
        self._sincronizar_resultados(filas,terminar,estadisticas=estadisticas)

    
    def _invalidar_papelera_incierta(self):
        """Cancelar no deshace el servidor: una operación sin respuesta invalida su índice."""
        import threading
        
        pendiente=self._operacion_papelera_pendiente
        self._operacion_papelera_pendiente=None
        self._cancelacion_papelera.set()
        contexto=pendiente.get('contexto') if pendiente else None
        
        if contexto is None:
            return
        
        def trabajo():
            try:
                self.cache.invalidar(contexto,'Papelera cancelada sin confirmación completa; comprueba SharePoint antes de repetir.')
                self.cola.put(('cache_mutada','Operación de papelera de resultado incierto: índice invalidado. Comprueba SharePoint antes de repetir.'))
            except (OSError, ValueError) as error:
                self.cache._indices_bloqueados.add(self.cache.clave(contexto))
                self.cola.put(('cache_mutada','No se pudo invalidar en disco el índice tras cancelar papelera: '+str(error)))
        
        threading.Thread(target=trabajo,name='invalidar-papelera-incierta',daemon=False).start()
