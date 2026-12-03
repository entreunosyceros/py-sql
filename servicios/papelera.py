"""Coherencia local tras confirmaciones de papelera. No emite borrados permanentes

Las comprobaciones remotas están en sharepoint; este módulo solo adapta el índice correspondiente a una operación que ya ha sido confirmada por el servidor
"""
from __future__ import annotations


def validar_preparacion_papelera(datos, esperados, operacion):
    """Valida el estado vivo antes de confirmar; nunca usa tamaños de la caché"""
    from aplicacion.nucleo.modelos import normalizar_fila
    
    if not isinstance(datos, list) or operacion not in ('archivo','rango_versiones','versiones_anteriores'):
        
        raise ValueError('Respuesta de preparación no válida.')
    
    entradas, errores, vistas = [], [], set()
    
    for dato in datos:
        
        if not isinstance(dato, dict) or dato.get('Ruta') not in esperados or dato['Ruta'] in vistas:
            
            raise ValueError('La preparación contiene rutas ajenas o duplicadas.')
        
        ruta = dato['Ruta'];vistas.add(ruta)
        
        if dato.get('Preparado') is not True:
            
            errores.append(f"{ruta}: {dato.get('Error') or 'No se pudo comprobar el archivo.'}")
            continue
        
        estado = dato.get('EstadoActual')
        versiones = dato.get('Versiones')
        
        if (not isinstance(estado, dict) or estado.get('Ruta') != ruta or not isinstance(estado.get('FileId'), str) or
                not estado['FileId'] or not isinstance(dato.get('Signature'), str) or not dato['Signature'] or
                not isinstance(versiones, list)):
            
            raise ValueError('Faltan identidad, firma o historial del archivo actual.')
        
        if esperados[ruta] and estado['FileId'] != esperados[ruta]:
            
            raise ValueError('La identidad del archivo no coincide con el informe.')
        
        estado = normalizar_fila(estado)
        
        if any(estado.get(k) is None for k in ('NumVersiones','TamanoActualBytes','TamanoVersionesBytes','TamanoTotalBytes')):
            
            raise ValueError('No se recibieron los tamaños originales del archivo actual.')
        
        ids = set()
        
        for version in versiones:
            
            if (not isinstance(version,dict) or type(version.get('VersionId')) is not int or version['VersionId'] <= 0 or
                    type(version.get('Bytes')) is not int or version['Bytes'] < 0 or version.get('EsActual') is not False or
                    version['VersionId'] in ids or
                    (estado.get('VersionActual') and version.get('Etiqueta') == estado['VersionActual'])):
                
                raise ValueError('El historial contiene versiones incorrectas, actuales o duplicadas.')
            
            ids.add(version['VersionId'])
        
        if len(versiones) != estado['NumVersionesAnteriores'] or sum(v['Bytes'] for v in versiones) != estado['TamanoAnterioresBytes']:
            raise ValueError('El historial no coincide con sus recuentos o bytes actuales.')
        
        if estado['TamanoTotalBytes'] != estado['TamanoVersionesBytes']:
            
            raise ValueError('Los tamaños actuales del archivo no son coherentes.')
        
        from aplicacion.nucleo.rango_versiones import ordenar_versiones
        
        versiones = ordenar_versiones(versiones)
        
        if operacion != 'archivo' and not versiones:
            
            errores.append(f'{ruta}: no tiene versiones anteriores.');continue
        
        permisos = dato.get('Permisos')
        
        if permisos is not None:
            
            campos = ('PuedeArchivo','PuedeVersiones','SoportaVersiones')
            
            if not isinstance(permisos,dict) or any(type(permisos.get(c)) is not bool for c in campos):
                
                raise ValueError('La preparación contiene permisos desconocidos o mal tipados.')
            
            if not permisos['PuedeArchivo' if operacion=='archivo' else 'PuedeVersiones'] or (operacion!='archivo' and not permisos['SoportaVersiones']):
                
                raise ValueError('La preparación no autoriza el reciclado solicitado.')
        
        entradas.append({'Ruta':ruta,'FileId':estado['FileId'],'Signature':dato['Signature'],'Operacion':operacion,
                         'Versiones':versiones,
                         'EstadoActual':estado, **({'Permisos':dict(permisos)} if permisos is not None else {})})
    
    errores.extend(f'{ruta}: falta respuesta actual de SharePoint.' for ruta in esperados.keys()-vistas)
    return entradas, errores


def validar_respuesta_papelera(datos, entradas):
    """Valida el protocolo antes de interpretar indicadores o tomar decisiones UI"""
    if not isinstance(datos,list):
        
        raise ValueError('No se recibió una respuesta de papelera verificable.')
    
    esperados={e['Ruta']:e for e in entradas}
    vistas=set()
    
    for dato in datos:
        
        if not isinstance(dato,dict) or not isinstance(dato.get('Ruta'),str) or dato['Ruta'] not in esperados or dato['Ruta'] in vistas:
            
            raise ValueError('Respuesta de papelera con rutas ajenas o duplicadas.')
        
        ruta=dato['Ruta'];vistas.add(ruta)
        
        if dato.get('FileId') != esperados[ruta]['FileId']:
            
            raise ValueError('La identidad de la respuesta no corresponde al archivo confirmado.')
        
        if type(dato.get('Eliminado')) is not bool:
            
            raise ValueError('El indicador Eliminado debe ser booleano.')
        
        for campo in ('ResultadoIncierto','Cancelada','HistorialCambiado','RechazadoSinCambios'):
            
            if campo in dato and type(dato[campo]) is not bool:
                
                raise ValueError('Indicador de papelera no booleano: '+campo)
        
        if dato.get('Error') is not None and not isinstance(dato['Error'],str):
            
            raise ValueError('El mensaje de error de papelera debe ser texto.')
        
        confirmadas=dato.get('VersionesRecicladas',[])
        ids={v['VersionId'] for v in esperados[ruta]['Versiones']}
        
        if not isinstance(confirmadas,list) or any(type(i) is not int or i not in ids for i in confirmadas) or len(set(confirmadas))!=len(confirmadas):
            
            raise ValueError('Se confirmaron versiones no autorizadas o duplicadas.')


def aplicar_resultados_papelera(filas, datos, entradas):
    """Solo transforma registros afectados y resultados verificables"""
    from aplicacion.nucleo.modelos import normalizar_fila, invalidar_versiones
    
    por_ruta = {f['Ruta']:f for f in filas}
    esperados = {e['Ruta']:e for e in entradas}
    vistas, eliminadas, actualizadas, pendientes, errores = set(), [], [], [], []
    
    if not isinstance(datos,list):
        
        datos=[]
    
    validar_respuesta_papelera(datos,entradas)
    
    for dato in datos:
        
        ruta=dato['Ruta'];vistas.add(ruta)
        confirmadas=dato.get('VersionesRecicladas',[])
        ids={v['VersionId'] for v in esperados[ruta]['Versiones']}
        
        if dato.get('RechazadoSinCambios') is True:
            
            if (not dato.get('Error') or dato.get('Eliminado') or dato.get('ResultadoIncierto') or
                    
                    confirmadas or type(dato.get('Procesadas')) is not int or dato['Procesadas'] != 0):
                
                raise ValueError('El rechazo sin cambios contradice los resultados de papelera.')
            
            errores.append(f"{ruta}: {dato['Error']}")
            
            continue  # No renovar ni invalidar el archivo que no se modificó
        
        operacion=esperados[ruta].get('Operacion')
        
        if not dato.get('Error') and not dato.get('ResultadoIncierto') and not dato.get('Cancelada'):
            
            if (operacion=='archivo' and dato.get('Eliminado') is not True) or (operacion!='archivo' and set(confirmadas)!=ids):
                
                raise ValueError('La respuesta no confirma la operación solicitada.')
        
        if dato.get('Eliminado') is True and operacion != 'archivo':
            
            raise ValueError('Una operación sobre versiones no autoriza reciclar el archivo actual.')
        
        if dato.get('Eliminado') is True and not dato.get('ResultadoIncierto'):
            
            por_ruta.pop(ruta,None);eliminadas.append(ruta)
        
        else:
            
            estado=dato.get('EstadoActual')
            
            if (isinstance(estado,dict) and estado.get('Ruta') == ruta and estado.get('FileId') == dato['FileId']):
                
                fila=normalizar_fila(estado)
                
                if (any(fila.get(k) is None for k in ('NumVersiones','TamanoActualBytes','TamanoVersionesBytes','TamanoTotalBytes')) or fila['TamanoTotalBytes'] != fila['TamanoVersionesBytes']):
                    fila=None
            
            else:
                fila=None
            
            if fila is not None:
                
                por_ruta[ruta]=fila;actualizadas.append(fila)
            
            elif ruta in por_ruta:
                
                por_ruta[ruta]=invalidar_versiones(por_ruta[ruta]);pendientes.append(ruta)
        
        if dato.get('Error') or dato.get('ResultadoIncierto') or dato.get('Cancelada'):
            
            mensaje=dato.get('Error') or ('operación cancelada; solo se aplica el estado real verificado.' if dato.get('Cancelada') else 'resultado incierto; revisar SharePoint antes de repetir.')
            
            errores.append(f"{ruta}: {mensaje}")
    
    for ruta in esperados.keys()-vistas:
        
        if ruta in por_ruta:por_ruta[ruta]=invalidar_versiones(por_ruta[ruta])
        
        pendientes.append(ruta);errores.append(f'{ruta}: sin confirmación; estado desactualizado.')
    
    return list(por_ruta.values()), eliminadas, actualizadas, pendientes, errores


def completar_papelera(cola, cache, contexto, filas, datos, entradas, filtros, cancelacion=None):
    """Actualiza solo afectados y reaplica filtros al índice, sin consultar la biblioteca"""
    from aplicacion.nucleo.filtros import filtrar_resultados
    from aplicacion.nucleo.ordenacion import ordenar_y_limitar_resultados
    from aplicacion.nucleo.modelos import estadisticas_historial
    from aplicacion.nucleo.inventarios import ResultadosPreparados
    
    try:
        nuevas, eliminadas, actualizadas, pendientes, errores = aplicar_resultados_papelera(filas,datos,entradas)
        informacion=None
        
        if contexto is not None:
            
            try:
                
                cache.aplicar_papelera(contexto,eliminadas=eliminadas,versiones=pendientes,identidades={e['Ruta']:e['FileId'] for e in entradas},actualizadas=actualizadas)
                nuevas,informacion=cache.obtener_inventario(contexto)
            
            except Exception as error:
                errores.append('No se pudo actualizar el índice; queda invalidado: '+str(error))
        
        coincidencias=filtrar_resultados(nuevas,filtros,aplicar_limite=False)
        finales=ordenar_y_limitar_resultados(coincidencias,filtros)
        
        if cancelacion is not None and cancelacion.is_set():
            
            cola.put(('cache_mutada',None))
        
        else:
            
            finales=ResultadosPreparados(finales,estadisticas_historial(finales,filtros.get('incluir_version_actual_en_historial',True)))
            cola.put(('papelera_actualizada',finales,informacion,contexto,errores,len(coincidencias),cancelacion,nuevas))
    
    except Exception as error:
        
        if contexto is not None:
            
            try:cache.invalidar(contexto,'Respuesta de papelera no válida: requiere actualización.')
            except (OSError, ValueError):
                cache._indices_bloqueados.add(cache.clave(contexto))
        
        if cancelacion is None or not cancelacion.is_set():
            
            from aplicacion.nucleo.modelos import invalidar_versiones
            afectadas={e['Ruta'] for e in entradas}
            conservadas=[invalidar_versiones(f) if f['Ruta'] in afectadas else f for f in filas]
            coincidencias=filtrar_resultados(conservadas,filtros,aplicar_limite=False)
            finales=ordenar_y_limitar_resultados(coincidencias,filtros)
            finales=ResultadosPreparados(finales,estadisticas_historial(finales,filtros.get('incluir_version_actual_en_historial',True)))
            cola.put(('papelera_actualizada',finales,None,contexto,[str(error)],len(coincidencias),cancelacion,conservadas))
