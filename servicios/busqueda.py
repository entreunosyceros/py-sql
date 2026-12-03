"""Preparación de informes en segundo plano y comunicación por cola. El motor local se comparte con cualquier origen"""
from __future__ import annotations

import os
import csv
from pathlib import Path
from aplicacion.almacenamiento.repositorio_csv import leer_csv_resultados, normalizar_resultados
from aplicacion.nucleo.inventarios import InventarioNormalizado
from aplicacion.nucleo.filtros import filtrar_resultados
from aplicacion.nucleo.ordenacion import ordenar_y_limitar_resultados
from aplicacion.servicios.intercambio_busqueda import finalizar_busqueda
from aplicacion.utilidades.fechas import fecha_activa, interpretar_fecha_modificacion

def preparar_informe(cola, datos, extra, cancelacion):
    """Lee y normaliza el informe fuera de Tkinter; solo comunica por la cola"""
    filas, origen = None, None
    progreso=extra.get('progreso_informe')
    
    try:
        
        ruta = extra.get("ruta_csv")
        
        if ruta and Path(ruta).is_file():
            
            try:
                
                filas = leer_csv_resultados(ruta, cancelacion)
                origen = "csv"

            
            except (OSError, ValueError, csv.Error) as exc:
                
                cola.put(("log", f"No se pudo interpretar el CSV: {exc}\n"))
        
        if not cancelacion.is_set() and filas is None and datos is not None:
            
            filas = datos if isinstance(datos,InventarioNormalizado) else normalizar_resultados(datos)
            origen = "json"
        
        if filas is None:
            
            raise ValueError("No se recibió un informe CSV o JSON válido.")
        
        rutas = set()
        
        for fila in (() if isinstance(filas,InventarioNormalizado) else filas):
            
            ruta = fila['Ruta']
            
            if ruta in rutas:
                
                raise ValueError('El informe contiene rutas duplicadas; no se publica ni se sustituye el índice anterior.')
            
            rutas.add(ruta)
        
        if not cancelacion.is_set():
            
            extra = dict(extra, _filas_indice=filas) if not extra.get("sin_conexion") else dict(extra)
            advertencias = {f.get("AdvertenciaModelo") for f in filas if f.get("AdvertenciaModelo")}
            
            for advertencia in advertencias:
                
                cola.put(("log", advertencia + "\n"))
            
            extra["inventario_resultados"] = filas
            recibidas = len(filas)
            filtros = extra.get("filtros", {})
            
            if progreso is not None:filas=progreso.acompanar(filas,cancelacion)
            
            if fecha_activa(filtros) or filtros.get("ordenar_por") == "Modificado":
                # Filtrar primero los demás criterios para limitar las consultas adicionales
                sin_fecha = dict(filtros, fecha_desde=None, fecha_hasta=None)
                filas = filtrar_resultados(filas, sin_fecha, cancelacion, aplicar_limite=False)
                
                if not extra.get("sin_conexion") and any(interpretar_fecha_modificacion(f.get("Modificado")) is None for f in filas):
                    
                    if not cancelacion.is_set():
                        
                        cola.put(("fechas_pendientes", filas, origen, extra, cancelacion))
                    
                    return
            
            if extra.get("sin_conexion") and (fecha_activa(filtros) or filtros.get("ordenar_por") == "Modificado"):
                
                extra["fechas_desconocidas"] = sum(interpretar_fecha_modificacion(f.get("Modificado")) is None for f in filas)
            
            coincidencias = filtrar_resultados(filas, filtros, cancelacion, aplicar_limite=False)
            
            filas = ordenar_y_limitar_resultados(coincidencias, filtros, cancelacion)
            
            if not cancelacion.is_set():
                
                cola.put(("log", f"Filtros de la GUI: {len(coincidencias)} de {recibidas} archivo(s) cumplen los filtros; se muestran {len(filas)}.\n"))
                finalizar_busqueda(cola, filas, "cache" if extra.get("sin_conexion") else origen, dict(extra, coincidencias=len(coincidencias)), cancelacion)
                
                if progreso is not None:progreso.terminar('cancelada' if cancelacion.is_set() else 'completada')
    
    except Exception as exc:
        
        if progreso is not None:progreso.terminar('interrumpida')
        
        if not cancelacion.is_set():
            
            cola.put(("error_informe", str(exc), cancelacion))
    
    finally:
        
        if progreso is not None and cancelacion.is_set():progreso.terminar('cancelada')
        
        temporal = extra.get("csv_temporal")
        
        if temporal:
            
            try:
                
                os.remove(temporal)
            
            except OSError:
                
                pass


def completar_fechas_informe(cola, filas, metadatos, origen, extra, cancelacion):
    """Mezcla los metadatos consultados y aplica las fechas fuera del hilo gráfico"""
    try:
        
        por_ruta = {dato["Ruta"]: dato for dato in metadatos if isinstance(dato, dict) and isinstance(dato.get("Ruta"), str)}
        desconocidas = 0
        
        for fila in filas:
            
            if cancelacion.is_set():
                
                return
            
            if interpretar_fecha_modificacion(fila.get("Modificado")) is None:
                
                dato = por_ruta.get(fila["Ruta"], {})
                fila["Modificado"] = dato.get("Modificado", "")
                
                if interpretar_fecha_modificacion(fila["Modificado"]) is None:
                    
                    desconocidas += 1
                    cola.put(("log", f"Sin fecha verificable: {fila['Ruta']}. {dato.get('Error') or 'No se recibió una fecha válida.'}\n"))
        
        filtros = extra.get("filtros", {})
        coincidencias = filtrar_resultados(filas, filtros, cancelacion, aplicar_limite=False)
        resultado = ordenar_y_limitar_resultados(coincidencias, filtros, cancelacion)
        
        if not cancelacion.is_set():
            
            if desconocidas:
                
                cola.put(("log", f"Fecha no verificable en {desconocidas} archivo(s): se excluyen si hay filtro de fecha o se ordenan al final si solo se ordena por fecha.\n"))
            
            cola.put(("log", f"Filtros completos: {len(coincidencias)} coincidencia(s); se muestran {len(resultado)}.\n"))
            finalizar_busqueda(cola, resultado, origen, dict(extra, fechas_desconocidas=desconocidas,
                                                       coincidencias=len(coincidencias)), cancelacion)
            if extra.get('progreso_informe') is not None:extra['progreso_informe'].terminar('completada')
    
    except Exception as exc:
        
        if extra.get('progreso_informe') is not None:extra['progreso_informe'].terminar('interrumpida')
        
        if not cancelacion.is_set():
            
            cola.put(("error_informe", str(exc), cancelacion))


def buscar_cache(cola, cache, contexto, extra, cancelacion):
    """Consulta desconectada; nunca importa ni ejecuta el servicio PowerShell"""
    try:
        
        filas, informacion = cache.obtener_inventario(contexto,cancelacion)
        
        if (informacion.get("coverage") not in ('completa','parcial','desconocida') or
                (informacion.get('pending_records') and not (contexto.get('portable_local') and informacion.get('pending_records') == informacion.get('legacy_records', 0)))):
            
            raise ValueError("La caché es incompatible o contiene registros desactualizados tras una operación. Revisa el gestor de cachés.")
        
        if cancelacion.is_set():
            
            if extra.get('progreso_informe') is not None:extra['progreso_informe'].terminar('cancelada')
            
            return
        
        if informacion.get('coverage') != 'completa':
            
            cola.put(('log', 'Aviso: cobertura parcial o desconocida; la consulta local no representa necesariamente toda la biblioteca.\n'))
        
        preparar_informe(cola, filas, dict(extra, sin_conexion=True, contexto_cache=contexto, informacion_cache=informacion), cancelacion)
    
    except Exception as exc:
        
        if extra.get('progreso_informe') is not None:extra['progreso_informe'].terminar('interrumpida')
        
        if not cancelacion.is_set():
            
            cola.put(('error_informe', str(exc), cancelacion))
