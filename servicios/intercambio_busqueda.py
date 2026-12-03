"""Orquestación de almacenamiento al finalizar una búsqueda. índice completo e informe final.

No contiene Tkinter ni llamadas de red. Solo se publica un índice después de la alidación y se exportan las filas que el motor ha filtrado, ordenado y limitado.
"""
from __future__ import annotations
from pathlib import Path
from aplicacion.configuracion import SCRIPT_POR_DEFECTO
from aplicacion.almacenamiento.repositorio_csv import exportar_resultados
from aplicacion.servicios.cache import sitio_normalizado
from aplicacion.nucleo.modelos import estadisticas_historial


def describir_recorrido(cache, filas, extra):
    """Valida los metadatos del script incluido; los externos se declaran parciales"""
    metadatos = extra.get('metadatos_recorrido') or {}
    incluido = Path(extra.get('ruta_script', '')).resolve() == SCRIPT_POR_DEFECTO.resolve()
    identidad = metadatos.get('UserIdentity', '') if incluido else ''
    
    if not isinstance(identidad, str):
        
        identidad = ''
    
    contexto = cache.contexto(extra.get('sitio', ''), metadatos.get('LibraryName') or extra.get('biblioteca', ''),
                              extra.get('tenant', ''), identidad,
                              str(metadatos.get('LibraryId') or '') if incluido else '')
    
    if incluido and metadatos:
        
        if (metadatos.get('SchemaVersion') != 2 or type(metadatos.get('EnumeratedFiles')) is not int or
                type(metadatos.get('ExportedFiles')) is not int or metadatos.get('ExportedFiles') != len(filas) or
                (metadatos.get('FullEnumeration') is True and metadatos['EnumeratedFiles'] != len(filas))):
            
            raise ValueError('Los metadatos del recorrido no coinciden con sus filas; no se sustituye el índice anterior.')
    
    completa = (incluido and metadatos.get('SchemaVersion') == 2 and metadatos.get('FullEnumeration') is True
                and metadatos.get('MinimumHistoryMB') == 0 and type(metadatos.get('EnumeratedFiles')) is int
                and metadatos.get('EnumeratedFiles') == metadatos.get('ExportedFiles') == len(filas)
                and sitio_normalizado(metadatos.get('SiteUrl', '')) == sitio_normalizado(extra.get('sitio', ''))
                and metadatos.get('IncludesOriginalBytes') is True)
    
    if completa and any(f.get('VersionModeloDatos') != 2 or f.get('NumVersiones') is None or
                        any(f.get(k) is None for k in ('TamanoActualBytes','TamanoVersionesBytes','TamanoTotalBytes')) for f in filas):
        
        raise ValueError('El recorrido declara bytes originales pero faltan en sus filas. No se sustituye la caché anterior.')
    
    restricciones = [] if completa else ['No se puede certificar el recorrido completo del script externo o de sus metadatos.']
    
    if not identidad:
        
        restricciones.append('Identidad SharePoint no verificable: reutilización limitada a esta sesión Python.')
    
    if any(f.get('TamanoVersionesBytes') is None for f in filas):
        
        restricciones.append('Informe sin bytes: se conserva solamente la precisión original de los MB.')
    
    return contexto, 'completa' if completa else 'parcial', restricciones


def finalizar_busqueda(cola, filas, origen, extra, cancelacion):
    """Exporta la selección y publica el índice completo pendiente, sin truncarlo."""
    if cancelacion.is_set():
        
        return
    
    salida = dict(extra)
    cache = extra.get('servicio_cache')
    
    if cache is not None and not extra.get('sin_conexion'):
        
        try:
            originales = extra.get('_filas_indice', [])
            contexto, cobertura, restricciones = describir_recorrido(cache, originales, extra)
            anterior = None
            
            try:
                anterior = cache.cargar(contexto)
            except ValueError:
                pass
            
            if anterior is not None and anterior[1]['coverage'] == 'completa' and cobertura != 'completa':
                
                import uuid
                
                contexto = dict(contexto, cache_id=uuid.uuid4().hex)
                anterior = None  # El índice completo conserva su clave y sus datos.
            
            informacion = cache.publicar(originales, contexto, cobertura, restricciones, cancelacion)
            
            if anterior is not None and (cancelacion is None or not cancelacion.is_set()):
                
                import uuid
                
                archivo_contexto = dict(contexto, cache_id=uuid.uuid4().hex)
                archivo_info = dict(anterior[1], display_name=contexto['library_name']+' · '+anterior[1]['generated_at'], provenance='local')
                
                try:
                    cache.publicar(anterior[0], archivo_contexto, anterior[1]['coverage'], anterior[1].get('restrictions',()), generado=anterior[1]['generated_at'], informacion=archivo_info)
                
                except Exception as error:
                    cola.put(('log', 'No se pudo conservar una instantánea adicional: '+str(error)+'\n'))
            
            # Validar la generación publicada en el trabajador antes de habilitar su uso local
            _, informacion = cache.cargar(contexto)
            salida['contexto_cache'] = contexto
            salida['informacion_cache'] = informacion
            cola.put(('log', f"Índice publicado: {informacion['record_count']} archivos; cobertura {cobertura}.\n"))
        
        except InterruptedError:
            return
        
        except Exception as exc:
            salida['error_cache'] = str(exc)
            cola.put(('log', f'No se pudo actualizar el índice: {exc}. Se conserva el anterior.\n'))
    
    if extra.get('ruta_exportacion') and extra.get('salida') in ('Archivo','Ambos'):
        cola.put(('fase','Exportando',cancelacion))
        informacion = salida.get('informacion_cache') or {}
        contexto = salida.get('contexto_cache') or {}
        cobertura = informacion.get('coverage','desconocida')
        
        if informacion and len(filas) != informacion.get('record_count'):
            
            cobertura = 'parcial'
        
        fecha = informacion.get('original_date','') if informacion.get('provenance')=='importada' else informacion.get('generated_at','')
        procedencia = {'SitioOrigen':contexto.get('site_url') or extra.get('sitio',''),
            'BibliotecaOrigen':contexto.get('library_name') or extra.get('biblioteca',''),
            'BibliotecaIdOrigen':contexto.get('library_id',''),'FechaConsulta':fecha,'CoberturaInventario':cobertura}
        
        if not exportar_resultados(extra['ruta_exportacion'],filas,cancelacion,procedencia,cache.raiz if cache is not None else None, (extra.get('ruta_origen_importada',''),), incluir_version_actual_en_historial=extra.get('filtros',{}).get('incluir_version_actual_en_historial',True)):
            return
        
        salida['ruta_exportada'] = extra['ruta_exportacion']
    
    salida['estadisticas_historial'] = estadisticas_historial(filas,extra.get('filtros',{}).get('incluir_version_actual_en_historial',True))
    salida.pop('_filas_indice', None)
    
    if not cancelacion.is_set():
        
        cola.put(('informe', filas, origen, salida, cancelacion))

