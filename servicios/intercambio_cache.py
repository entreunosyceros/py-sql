"""Importación de inventarios CSV y edición de procedencia informativa.

El CSV actual es autónomo; la lectura de metadatos antiguos se conserva solo por compatibilidad. Importar nunca autentica ni concede permisos SharePoint
"""
import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, unquote
from aplicacion.almacenamiento.repositorio_csv import leer_csv_resultados, MARCA_CSV
from aplicacion.servicios.cache import CAMPOS_DIAGNOSTICO, CAMPOS_MEMORIA, VERSION_ESQUEMA
from aplicacion.nucleo.inventarios import InventarioNormalizado
from aplicacion.utilidades.enlaces import construir_enlace_papelera

VERSION_PORTATIL = 1


def validar_ruta(ruta, sitio=''):
    """Acepta rutas de archivo, sin controles, navegación ascendente ni otro host/sitio"""
    
    if not isinstance(ruta, str) or not ruta.strip():
        raise ValueError('Falta la ruta del archivo.')
    
    partes = urlsplit(ruta) if ruta.lower().startswith(('https://','http://')) else None
    
    if partes:
        
        if partes.scheme != 'https' or not partes.hostname or partes.username or partes.password or partes.query or partes.fragment:
            
            raise ValueError('El informe contiene una URL de archivo no válida.')
        
        if sitio and partes.netloc.casefold() != urlsplit(sitio).netloc.casefold():
            
            raise ValueError('El archivo pertenece a otro servidor SharePoint.')
        
        camino = partes.path
    
    else:
        
        camino = ruta
    
    decodificado = camino
    
    for _ in range(4):
        
        nuevo = unquote(decodificado)
        
        if nuevo == decodificado:
            
            break
        
        decodificado = nuevo
    
    if (not camino.startswith('/') or camino.startswith('//') or '\\' in decodificado or
            any(ord(c) < 32 or ord(c) == 127 for c in decodificado) or
            any(c in ('.','..') for c in decodificado.split('/')) or '?' in decodificado):
        raise ValueError('El informe contiene una ruta de archivo no segura.')
    
    prefijo = unquote(urlsplit(sitio).path).rstrip('/').casefold() if sitio else ''
    
    if prefijo and not decodificado.casefold().startswith(prefijo + '/'):
        
        raise ValueError('La ruta no corresponde al sitio de origen indicado.')
    
    return camino


def _resumen_archivo(ruta, cancelacion):
    """Hash por bloques cancelable; detecta un CSV modificado durante su lectura"""
    resumen = hashlib.sha256()
    with Path(ruta).open('rb') as archivo:
        while True:
            
            if cancelacion is not None and cancelacion.is_set():
                
                raise InterruptedError('Importación cancelada.')
            
            bloque = archivo.read(1024*1024)
            
            if not bloque:
                
                return resumen.hexdigest()
            
            resumen.update(bloque)


def preparar_importacion(ruta, cancelacion=None, progreso=None):
    """Lectura estricta en trabajador; no publica ni modifica el CSV original"""
    ruta = Path(ruta)
    resumen_inicial = _resumen_archivo(ruta, cancelacion)
    datos_lectura = {}
    filas = leer_csv_resultados(ruta, cancelacion, estricto=True, progreso=progreso, informacion=datos_lectura)
    
    if _resumen_archivo(ruta, cancelacion) != resumen_inicial:
        raise ValueError('El CSV cambió durante la lectura. Repite la importación con una copia estable.')
    
    if cancelacion is not None and cancelacion.is_set():
        
        raise InterruptedError('Importación cancelada.')
    
    metadatos = None
    csv_autonomo = datos_lectura.get('formato_autonomo') and all(f.get('FormatoCSV') == MARCA_CSV for f in filas)
    
    for candidata in (() if csv_autonomo else (ruta.with_suffix(ruta.suffix+'.metadata.json'), ruta.with_suffix('.json'), ruta.parent/'metadata.json')):
        
        if candidata.is_file():
            
            if candidata.stat().st_size > 2*1024*1024:
                raise ValueError('Los metadatos complementarios son demasiado grandes.')
            
            def objeto_estricto(pares):
                resultado = {}
                
                for clave, valor in pares:
                    
                    if clave in resultado:
                        
                        raise ValueError('Los metadatos contienen claves JSON duplicadas.')
                    
                    resultado[clave] = valor
                
                return resultado
            
            def constante_no_valida(valor):
                
                raise ValueError('Constante JSON no válida en los metadatos: '+valor)
            
            metadatos = json.loads(candidata.read_text(encoding='utf-8-sig'), object_pairs_hook=objeto_estricto, parse_constant=constante_no_valida)
            
            if not isinstance(metadatos, dict):
                
                raise ValueError('Los metadatos deben contener un objeto JSON.')
            
            break
    
    evidencia = 'manual'
    cobertura = 'desconocida'
    origen = {}
    escapadas = {}
    
    if metadatos is not None:
        
        if metadatos.get('portable_version') not in (None, VERSION_PORTATIL):
            
            raise ValueError('Versión de intercambio portátil incompatible.')
        
        if metadatos.get('schema_version') not in (None, VERSION_ESQUEMA):
            
            raise ValueError('Esquema de caché antiguo o incompatible. Importa el CSV sin metadatos como informe antiguo, sin reinterpretar sus campos.')
        
        if 'csv_sha256' in metadatos:
            
            if resumen_inicial != metadatos['csv_sha256'] or (type(metadatos.get('record_count')) is not int or metadatos['record_count'] != len(filas)):
                
                raise ValueError('El CSV y sus metadatos no coinciden: integridad o número de registros incorrecto.')
            
            evidencia = 'integridad del par CSV/JSON comprobada; origen remoto no autenticado'
            cobertura = metadatos.get('coverage', 'desconocida') if metadatos.get('schema_version') == VERSION_ESQUEMA else 'desconocida'
            escapadas = metadatos.get('escaped_cells', {}) if metadatos.get('portable_version') == VERSION_PORTATIL else {}
        
        contexto = metadatos.get('context', {})
        
        if not isinstance(contexto, dict):
            
            raise ValueError('Contexto de procedencia no válido.')
        
        # Lista blanca: no copiar user_identity, tenant, sesión, tokens ni ajustes
        origen = {k: contexto.get(k, '') for k in ('site_url','library_name','library_id')}
        origen.update({k: metadatos.get(k, '') for k in ('display_name','original_date')})
        origen['original_date'] = origen['original_date'] or (metadatos.get('generated_at') if evidencia != 'manual' else '') or ''
    
    if csv_autonomo and filas:
        columnas = {'site_url':'SitioOrigen','library_name':'BibliotecaOrigen','library_id':'BibliotecaIdOrigen','original_date':'FechaConsulta'}
        
        for clave,columna in columnas.items():
            
            valores = {f.get(columna,'') for f in filas}
            origen[clave] = valores.pop() if len(valores)==1 else ''
        
        coberturas = {f.get('CoberturaInventario') or 'desconocida' for f in filas}
        cobertura = coberturas.pop() if len(coberturas)==1 else 'desconocida'
        evidencia = 'CSV de inventario; procedencia informativa, no autenticada'
    
    if cobertura not in ('completa','parcial','desconocida'):
        
        raise ValueError('Cobertura de caché no reconocida.')
    
    if not isinstance(escapadas, dict):
        
        raise ValueError('Mapa de protección CSV no válido.')
    
    vistas = set()
    
    for indice, fila in enumerate(filas):
        
        if cancelacion is not None and cancelacion.is_set():
            
            raise InterruptedError('Importación cancelada.')
        
        for campo in escapadas.get(str(indice), []):
            
            if campo not in ('Nombre','Ruta','Modificado','VersionActual','FileId','DatosPendientes') and campo not in CAMPOS_DIAGNOSTICO:
                
                raise ValueError('Columna de intercambio no válida.')
            
            valor = fila.get(campo)
            
            if isinstance(valor, str) and valor.startswith("'"):
                
                fila[campo] = valor[1:]
        
        camino = validar_ruta(fila['Ruta'])
        clave = unquote(camino).casefold()
        
        if clave in vistas:
            
            raise ValueError(f'El CSV contiene registros duplicados: {camino}')
        
        vistas.add(clave)
    
    if cobertura == 'completa' and (evidencia == 'manual' or any(f.get('VersionModeloDatos') != 2 or f.get('DatosPendientes') for f in filas)):
        
        cobertura = 'desconocida'
    
    precision = 'bytes originales' if filas and all(all(f.get(k) is not None for k in ('TamanoActualBytes','TamanoVersionesBytes','TamanoTotalBytes')) for f in filas) else 'precisión original disponible en MB o campos desconocidos'
    canonicas = InventarioNormalizado.desde_filas_validadas({k:v for k,v in f.items() if k in CAMPOS_MEMORIA} for f in filas)
    
    return {'filas': canonicas if filas else [], 'origen': origen, 'cobertura': cobertura, 'evidencia': evidencia,
            'precision': precision, 'source_name': ruta.name, 'source_path': str(ruta.resolve())}


def incorporar_importacion(cache, preparada, procedencia, cancelacion=None):
    """Crea una instantánea independiente autorizada solo para lectura local por este SO"""
    if any(not isinstance(procedencia.get(k, ''), str) or any(ord(c)<32 for c in procedencia.get(k,'')) for k in ('site_url','library_name','library_id','display_name','original_date')):
        
        raise ValueError('La procedencia debe contener textos válidos, sin caracteres de control.')
    
    sitio = procedencia.get('site_url', '').strip()
    
    if sitio:
        construir_enlace_papelera(sitio)  # Procedencia opcional; no verifica conexión.
    
    biblioteca = procedencia.get('library_name', '').strip()
    
    nombre = procedencia.get('display_name', '').strip()
    nombre = nombre or preparada['source_name']
    
    if len(nombre) > 160:
        
        raise ValueError('El nombre descriptivo no puede superar 160 caracteres.')
    
    fecha = procedencia.get('original_date', '').strip()
    
    if fecha:
        
        from aplicacion.utilidades.fechas import interpretar_fecha_modificacion
        
        if interpretar_fecha_modificacion(fecha) is None:
        
            raise ValueError('La fecha de los datos debe ser ISO 8601; déjala vacía si se desconoce.')
    
    filas = []
    
    for original in preparada['filas']:
        
        fila = original
        camino = validar_ruta(fila['Ruta'], sitio)
        
        if sitio or not fila['Ruta'].lower().startswith('https://'):
            
            if fila['Ruta'] != camino:
                
                fila = dict(fila,Ruta=camino)
        
        filas.append(fila)
    
    contexto = cache.contexto(sitio, biblioteca, biblioteca_id=procedencia.get('library_id', '').strip())
    contexto.update(cache_id=uuid.uuid4().hex, portable_local=True, unknown_session='', user_identity='')
    ahora = datetime.now(timezone.utc).isoformat()
    datos = {'display_name': nombre, 'original_date': fecha, 'imported_at': ahora,
             'provenance': 'importada', 'origin_evidence': preparada['evidencia'],
             'precision': preparada['precision'], 'source_name': preparada['source_name'], 'source_path': preparada.get('source_path',''), 'portable_version': VERSION_PORTATIL}
    
    if any(procedencia.get(k, '') != preparada['origen'].get(k, '') for k in ('site_url','library_name','library_id','original_date')):
        datos['origin_evidence'] += '; procedencia completada o modificada manualmente'
    
    restricciones = ['Instantánea importada: no concede permisos ni autentica el origen remoto.']
    
    if preparada['cobertura'] != 'completa':
        
        restricciones.append('Cobertura parcial o desconocida: no representa necesariamente toda la biblioteca.')
    
    if cache._directorio(contexto).exists():
        
        raise FileExistsError('Ya existe una instantánea con este identificador. Repite la importación; no se ha sobrescrito ninguna caché.')
    
    try:
        
        validadas = InventarioNormalizado.desde_filas_validadas(filas) if isinstance(preparada['filas'],InventarioNormalizado) else filas
        informacion = cache.publicar(validadas, contexto, preparada['cobertura'], restricciones, cancelacion, generado=fecha or ahora, informacion=datos)
        
        return informacion
    
    except Exception:
        
        cache.eliminar(contexto)
        
        raise



def actualizar_procedencia(cache, contexto, cambios, cancelacion=None):
    """Reincorpora el inventario con procedencia opcional

    La copia nueva se valida antes de retirar la antigua. Un fallo de eliminación conserva abas copias y se informa, nunca elimina una caché válida por error
    """
    filas, informacion = cache.cargar(contexto)
    preparada = {'filas': filas, 'origen': {}, 'cobertura': informacion['coverage'],
        'evidencia': 'procedencia editada manualmente; no autenticada',
        'precision': informacion.get('precision') or 'precisión original disponible',
        'source_name': informacion.get('source_name') or informacion.get('display_name') or 'Inventario local',
        'source_path': informacion.get('source_path','')}
    procedencia = {k: cambios.get(k, contexto.get(k,'')) for k in ('site_url','library_name','library_id')}
    procedencia['display_name'] = informacion.get('display_name') or contexto.get('library_name') or 'Inventario local'
    procedencia['original_date'] = cambios.get('original_date', informacion.get('original_date') if informacion.get('provenance')=='importada' else informacion.get('generated_at')) or ''
    
    if any(procedencia.get(k,'') != contexto.get(k,'') for k in ('site_url','library_name','library_id')):
        
        preparada['cobertura'] = 'desconocida'  # Editar el origen no certifica el alcance remoto.
    
    nueva = incorporar_importacion(cache, preparada, procedencia, cancelacion)
    
    try:
        
        if cancelacion is not None and cancelacion.is_set():
            
            raise InterruptedError('Actualización de procedencia cancelada.')
        
        nuevas_filas, nueva = cache.cargar(nueva['context'])
        nueva['imported_at'] = informacion.get('imported_at') or nueva['imported_at']
        cache.publicar(nuevas_filas, nueva['context'], nueva['coverage'], nueva.get('restrictions',()),
            cancelacion, generado=informacion['generated_at'], informacion=nueva)
        _, nueva = cache.cargar(nueva['context'])
    
    except Exception:
        
        cache.eliminar(nueva['context'])
        
        raise
    
    aviso = ''
    
    try:
        
        cache.eliminar(contexto)
    
    except OSError as error:
        
        aviso = 'La procedencia se guardó; se conserva también la copia anterior porque no pudo retirarse: '+str(error)
    
    return {'anterior': contexto, 'informacion': nueva, 'aviso': aviso}
