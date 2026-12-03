"""Índice CSV persistente por sitio, biblioteca y usuario...

Cada generación contiene CSV y metadatos inmutables. Un puntero JSON atómico selecciona ambos a la vez. No hay TTL, sincronizadores ni conexiones de red.
El Client ID nunca identifica al usuario. Los contextos nativos desconocidos se ligan a sesión; los inventarios importados se autorizan para lectura local por el
usuario del sistema, sin adoptar identidad ni credenciales del autor
"""
from __future__ import annotations
import csv
from collections import OrderedDict
from copy import deepcopy
import getpass
import hashlib
import io
import json
import os
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit, urlunsplit
from aplicacion.nucleo.inventarios import InventarioNormalizado, registro_validado
from aplicacion.configuracion import RAIZ_PROYECTO
from aplicacion.nucleo.modelos import normalizar_fila, invalidar_versiones, CAMPOS_DIAGNOSTICO
from aplicacion.almacenamiento.escritura_atomica import escribir_bytes_atomico, escribir_json_atomico

VERSION_ESQUEMA = 2
CAMPOS_INDICE = ('VersionActual','VersionModeloDatos','NumVersionesAnteriores','TamanoAnterioresBytes','Nombre','Ruta','Modificado','NumVersiones','TamanoActualMB','TamanoVersionesMB','TamanoTotalMB','DiferenciaTotal',
                 'TamanoActualBytes','TamanoVersionesBytes','TamanoTotalBytes','FileId','DatosPendientes')
CAMPOS_MEMORIA = frozenset(CAMPOS_INDICE) | frozenset(CAMPOS_DIAGNOSTICO) | {'TamanoAnterioresMB'}


class ErrorCache(ValueError):
    """Índice ausente, incompatible, corrupto o no autorizado para esta sesión local"""


def sitio_normalizado(sitio: str) -> str:
    """La ruta del sitio distingue el contexto; se ignoran query y barra final"""
    partes = urlsplit(sitio.strip())
    
    return urlunsplit((partes.scheme.lower(), partes.netloc.lower(), partes.path.rstrip('/').casefold(), '', ''))


def directorio_cache() -> Path:
    """Ubicación por usuario del SO, fuera del proyecto, tanto Windows como Linux"""
    if os.name == 'nt':
        base = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData' / 'Local')))
    else:
        base = Path(os.environ.get('XDG_CACHE_HOME') or str(Path.home() / '.cache'))

    return base / 'ArchivosPesados' / 'cache'


def usuario_local() -> str:
    """Contexto del usuario del sistema, adicional a la identidad de SharePoint"""
    try:
        
        nombre = getpass.getuser()
    
    except (OSError, KeyError, ImportError):
        
        # Sin identidad local fiable, impedir reutilizar el índice en otra instancws
        nombre = 'sesion-local-no-identificada-' + uuid.uuid4().hex
    
    return os.environ.get('USERDOMAIN', '') + '\\' + nombre + ':' + str(getattr(os, 'getuid', lambda: '')())


def _validar_metadatos(metadatos):
    """Mismas comprobaciones antes de publicar, certificar y recuperar"""
    
    if (type(metadatos.get('record_count')) is not int or metadatos['record_count'] < 0 or metadatos.get('coverage') not in ('completa','parcial','desconocida') or
            not isinstance(metadatos.get('generated_at'),str) or not metadatos['generated_at'] or
            any(type(metadatos.get(k,0)) is not int or not 0 <= metadatos.get(k,0) <= metadatos['record_count'] for k in ('pending_records','legacy_records')) or
            any(k in metadatos and not isinstance(metadatos[k],str) for k in ('display_name','original_date','imported_at','provenance','precision','origin_evidence','source_path','source_name'))):
        
        raise ErrorCache('Metadatos del índice incompletos o con tipos no válidos.')



class CacheCSV:
    """Administra generaciones y su integridad. Las escrituras se serializan por instancia

    Identidades cloud conocidas provienen de la conexión autenticada del script, nunca de un texto escrito en el formulario. Las desconocidas solo sirven en la
    sesión Python actual. La búsqueda reutiliza un único inventario inmutable y comprueba cambios de sus archivos sin red. La carga inicial valida todo el CSV.
    """
    def __init__(self, raiz: Optional[Path] = None, sesion: Optional[str] = None):
        self.raiz = Path(raiz) if raiz is not None else directorio_cache()
        
        if self.raiz.resolve() == RAIZ_PROYECTO.resolve() or RAIZ_PROYECTO.resolve() in self.raiz.resolve().parents:
            
            raise ErrorCache('La caché debe estar fuera del repositorio/proyecto.')
        
        self.sesion = sesion or uuid.uuid4().hex
        self.local = usuario_local()
        self._bloqueo = threading.RLock()
        self._bloqueo_memoria = threading.RLock()
        self._indices_bloqueados = set()
        self._inventario_memoria = None
        self._clave_memoria = None
        self._firma_memoria = None
        self._informacion_memoria = None
        self._certificaciones = OrderedDict()

    def contexto(self, sitio: str, biblioteca: str, tenant: str = '', identidad: str = '', biblioteca_id: str = '') -> Dict[str, Any]:
        """Construye una clave de aislamiento, sin secretos ni Client ID como identidad"""
        return {'site_url': sitio_normalizado(sitio), 'library_name': biblioteca, 'library_id': biblioteca_id,
                'tenant': tenant.strip().casefold(), 'user_identity': identidad.strip(), 'local_user': self.local,
                'unknown_session': '' if identidad else self.sesion}

    def clave(self, contexto: Dict[str, Any]) -> str:
        """SHA-256 del contexto completo, independiente del contenido del índice"""
        return hashlib.sha256(json.dumps(contexto, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()

    def _directorio(self, contexto):
        return self.raiz / self.clave(contexto)

    def _autorizar(self, contexto):
        if not isinstance(contexto, dict) or any(not isinstance(contexto.get(k),str) for k in ('site_url','library_name','local_user')):
            raise ErrorCache('El contexto del índice no contiene sitio, biblioteca y usuario local válidos.')
        
        if 'portable_local' in contexto and type(contexto['portable_local']) is not bool:
            raise ErrorCache('El contexto contiene un indicador portable_local no booleano.')
        
        if contexto.get('local_user') != self.local:
            raise ErrorCache('La caché corresponde a otro usuario del sistema.')
        
        if not contexto.get('portable_local') and not contexto.get('user_identity') and contexto.get('unknown_session') != self.sesion:
            raise ErrorCache('Identidad desconocida: no se reutiliza entre sesiones.')

    def publicar(self, filas: List[Dict[str, Any]], contexto: Dict[str, Any], cobertura: str, restricciones=(), cancelacion=None, generado=None, informacion=None) -> Dict[str, Any]:
        """Valida, escribe CSV+JSON y finalmente mueve el puntero; no destruye el índice anterior."""
        with self._bloqueo:
            
            self._autorizar(contexto)
            
            if cobertura not in ('completa', 'parcial', 'desconocida'):
                
                raise ErrorCache('Cobertura no reconocida.')
            
            if cobertura == 'parcial':
                try:
                    
                    anterior = self.inspeccionar(contexto)
                
                except ErrorCache:
                    
                    anterior = None
                
                if anterior is not None and anterior['coverage'] == 'completa':
                    
                    raise ErrorCache('Un recorrido parcial no sustituye el índice completo anterior.')
            
            normalizadas = filas if isinstance(filas,InventarioNormalizado) else [normalizar_fila(fila) for fila in filas]
            rutas = [fila.get('Ruta') for fila in normalizadas]
            
            if any(not isinstance(ruta, str) or not ruta.strip() for ruta in rutas) or len(set(rutas)) != len(rutas):
                
                raise ErrorCache('El índice contiene rutas ausentes o duplicadas.')
            
            if cancelacion is not None and cancelacion.is_set():
                
                raise InterruptedError('Publicación cancelada.')
            
            salida = io.StringIO(newline='')
            campos = list(CAMPOS_INDICE) + sorted({k for f in normalizadas for k in f if k in CAMPOS_DIAGNOSTICO})
            escritor = csv.DictWriter(salida, fieldnames=campos, delimiter=';', lineterminator='\n')
            escritor.writeheader()
            
            for fila in normalizadas:
                
                if cancelacion is not None and cancelacion.is_set():
                    
                    raise InterruptedError('Publicación cancelada.')
                
                escritor.writerow({k: '' if fila.get(k) is None else str(fila.get(k, '')) for k in campos})
            
            contenido = salida.getvalue().encode('utf-8')
            metadatos = {'schema_version': VERSION_ESQUEMA, 'context': dict(contexto), 'generated_at': generado or datetime.now(timezone.utc).isoformat(),
                    'updated_at': datetime.now(timezone.utc).isoformat(),
                    'record_count': len(filas), 'coverage': cobertura, 'restrictions': list(restricciones),
                    'csv_sha256': hashlib.sha256(contenido).hexdigest(),
                    'legacy_records': sum(f.get('VersionModeloDatos') != 2 for f in normalizadas),
                    'pending_records': sum(bool(f.get('DatosPendientes')) for f in normalizadas)}
            
            for campo in ('display_name','provenance','imported_at','original_date','origin_evidence','precision','source_name','source_path','portable_version'):
                
                if informacion and campo in informacion:
                    
                    metadatos[campo] = informacion[campo]
            
            _validar_metadatos(metadatos)
            
            directorio = self._directorio(contexto)
            self.raiz.mkdir(parents=True, exist_ok=True, mode=0o700)
            directorio.mkdir(exist_ok=True, mode=0o700)
            
            if os.name != 'nt':
                
                os.chmod(str(self.raiz), 0o700)
                os.chmod(str(directorio), 0o700)
            
            generacion = 'gen-' + uuid.uuid4().hex
            destino = directorio / generacion
            
            try:
                escribir_bytes_atomico(destino / 'index.csv', contenido)
                escribir_json_atomico(destino / 'metadata.json', metadatos)
                hash_metadatos = hashlib.sha256((destino / 'metadata.json').read_bytes()).hexdigest()
                
                if cancelacion is not None and cancelacion.is_set():
                    
                    raise InterruptedError('Publicación cancelada.')
                
                # Solo este reemplazo hace visible la nueva pareja de ficheros
                escribir_json_atomico(directorio / 'current.json', {'generation': generacion, 'metadata_sha256': hash_metadatos, 'valid': True})
            
            except Exception:
                
                if destino.exists():
                    
                    shutil.rmtree(destino)
                
                raise
            
            self._indices_bloqueados.discard(self.clave(contexto))
            informacion_publicada = dict(metadatos, generation=generacion)
            firma = self._firma_generacion(contexto,generacion)
            
            # Escritura atómica completada: reutilizar lo validado, no releer el CSV
            canonicas = InventarioNormalizado.desde_filas_validadas(self._registro_indice(f) for f in normalizadas)
            self._recordar(contexto,canonicas,informacion_publicada,firma)
            return informacion_publicada

    def cargar(self, contexto: Dict[str, Any], cancelacion=None) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """Validación completa explícita, serializada con publicación y memoria"""
        
        with self._bloqueo:
            
            return self._cargar_validada(contexto,cancelacion)

    def _cargar_validada(self, contexto, cancelacion=None):
        """Lee una instantánea coherente y comprueba hashes, esquema, contexto y filas"""
        self._autorizar(contexto)
        
        if self.clave(contexto) in self._indices_bloqueados:
            
            raise ErrorCache("Índice bloqueado tras un fallo de papelera; actualiza desde SharePoint.")
        
        try:
            directorio = self._directorio(contexto)
            puntero = json.loads((directorio / 'current.json').read_text(encoding='utf-8'))
            
            if puntero.get('valid') is not True:
                
                raise ErrorCache('Índice invalidado: ' + puntero.get('reason', 'actualiza desde SharePoint.'))
            
            generacion = puntero['generation']
            
            if not isinstance(generacion, str) or not generacion.startswith('gen-') or len(generacion) != 36 or not all(c in '0123456789abcdef' for c in generacion[4:]):
                
                raise ErrorCache('Generación inválida.')
            
            destino = directorio / generacion
            firma_inicial = self._firma_generacion(contexto,generacion)
            metadatos_brutos = (destino / 'metadata.json').read_bytes()
            
            if hashlib.sha256(metadatos_brutos).hexdigest() != puntero['metadata_sha256']:
                
                raise ErrorCache('Metadatos corruptos.')
            
            metadatos = json.loads(metadatos_brutos.decode('utf-8'))
            
            _validar_metadatos(metadatos)
            contenido = (destino / 'index.csv').read_bytes()
            
            if metadatos.get('schema_version') != VERSION_ESQUEMA or metadatos.get('context') != contexto:
                
                raise ErrorCache('Caché antigua o incompatible: cambió el significado de versiones e historial. Realiza una nueva consulta a SharePoint; no se reinterpretan sus datos.')
            
            if hashlib.sha256(contenido).hexdigest() != metadatos.get('csv_sha256'):
                
                raise ErrorCache('El CSV no supera la comprobación de integridad.')
            
            lector = csv.DictReader(io.StringIO(contenido.decode('utf-8')), delimiter=';', strict=True)
            
            if (not lector.fieldnames or lector.fieldnames[:len(CAMPOS_INDICE)] != list(CAMPOS_INDICE) or any(k not in CAMPOS_INDICE and k not in CAMPOS_DIAGNOSTICO for k in lector.fieldnames)):
                
                raise ErrorCache('Cabeceras del índice incompatibles.')
            
            filas = []
            vistas = set()
            
            for registro in lector:
                
                if cancelacion is not None and cancelacion.is_set():
                    
                    raise InterruptedError('Consulta local cancelada.')
                
                if None in registro or any(v is None for v in registro.values()):
                    
                    raise ErrorCache('El CSV interno tiene filas incompletas o columnas sobrante')
                
                fila = normalizar_fila(registro)
                
                if not fila['Ruta'] or fila['Ruta'] in vistas:
                    
                    raise ErrorCache('El CSV interno contiene rutas vacías o duplicadas.')
                
                vistas.add(fila['Ruta'])
                filas.append(fila)
            
            if len(filas) != metadatos.get('record_count'):
                
                raise ErrorCache('Número de registros incorrecto.')
            
            informacion = dict(metadatos,generation=generacion)
            
            if firma_inicial != self._firma_generacion(contexto,generacion):
                
                raise ErrorCache('La caché cambió durante la validación. Repite la consulta.')
            
            self._certificar(contexto,informacion,firma_inicial)
            return filas, informacion
        
        except InterruptedError:
            
            raise
        
        except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error) as exc:
            
            if isinstance(exc, ErrorCache):
                
                raise
            
            raise ErrorCache('Caché inexistente o corrupta: ' + str(exc)) from exc

    def todas(self, avisos=None, incluir_invalidas=False):
        
        """Catálogo local: reutiliza certificados sin cambios y valida generaciones nuevas"""
        encontradas = []
        
        if not self.raiz.is_dir():
            
            return encontradas
        
        for puntero in self.raiz.glob('*/current.json'):
            
            contexto = None
            metadatos = None
            
            try:
                
                valor = json.loads(puntero.read_text(encoding='utf-8'))
                generacion = valor['generation']
                
                if not isinstance(generacion, str) or len(generacion) != 36 or not generacion.startswith('gen-') or any(c not in '0123456789abcdef' for c in generacion[4:]):
                    
                    continue
                
                metadatos = json.loads((puntero.parent / generacion / 'metadata.json').read_text(encoding='utf-8'))
                contexto = metadatos['context']
                
                if puntero.parent.name != self.clave(contexto):
                    
                    continue
                
                informacion = self.inspeccionar(contexto)
                encontradas.append(informacion)
            
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                
                if avisos is not None:
                    
                    avisos.append(str(error))
                
                if (incluir_invalidas and isinstance(contexto, dict) and isinstance(metadatos, dict) and
                        isinstance(contexto.get('site_url'),str) and isinstance(contexto.get('library_name'),str) and
                        contexto.get('local_user') == self.local and puntero.parent.name == self.clave(contexto)):
                    
                    encontradas.append(dict(metadatos, valid=False, error=str(error)))
        
        return sorted(encontradas, key=lambda m: str(m.get('generated_at') or ''), reverse=True)

    def renombrar(self, contexto, nombre):
        """Publica metadatos con nombre nuevo sin cambiar los registros ni la fecha original"""
        if not isinstance(nombre, str) or not nombre.strip() or len(nombre) > 160:
            
            raise ErrorCache('Escribe un nombre descriptivo de entre 1 y 160 caracteres.')
        
        with self._bloqueo:
            
            filas, informacion = self.cargar(contexto)
            informacion['display_name'] = nombre.strip()
            
            return self.publicar(filas, contexto, informacion['coverage'], informacion.get('restrictions', ()),generado=informacion['generated_at'], informacion=informacion)

    def disponibles(self, sitio: str, biblioteca: str, tenant: str = '', avisos=None) -> List[Dict[str, Any]]:
        """Enumera perfiles compatibles sin red. No ofrece identidades desconocidas de otra sesión"""
        encontrados = []
        if not self.raiz.is_dir():
            
            return encontrados
        
        for puntero in self.raiz.glob('*/current.json'):
            
            contexto = None
            
            try:
                
                valor = json.loads(puntero.read_text(encoding='utf-8'))
                generacion = valor['generation']
                
                if not isinstance(generacion, str) or '/' in generacion or '\\' in generacion or not generacion.startswith('gen-'):
                    
                    continue
                

                contexto = json.loads((puntero.parent / generacion / 'metadata.json').read_text(encoding='utf-8'))['context']
                
                if (contexto.get('site_url') != sitio_normalizado(sitio) or
                        biblioteca.casefold() not in (contexto.get('library_name', '').casefold(), contexto.get('library_id', '').casefold()) or
                        contexto.get('tenant', '') != tenant.strip().casefold()):
                    
                    continue
                
                if puntero.parent.name != self.clave(contexto):
                    
                    continue
                
                metadatos = self.inspeccionar(contexto)
                encontrados.append(metadatos)
            
            except (ErrorCache, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                
                if avisos is not None and isinstance(contexto, dict) and contexto.get("local_user") == self.local:
                    avisos.append(str(error))
                
                continue
        
        return sorted(encontrados, key=lambda m: m['generated_at'], reverse=True)

    def invalidar(self, contexto: Dict[str, Any], motivo: str) -> None:
        """Impide futuras lecturas conservando los ficheros por si hace falta diagnosticar"""
        
        with self._bloqueo:
            
            self._autorizar(contexto)
            self.liberar_inventario(contexto)
            self._certificaciones.pop(self.clave(contexto),None)
            ruta = self._directorio(contexto) / 'current.json'
            
            try:
                
                puntero = json.loads(ruta.read_text(encoding='utf-8'))
            
            except (OSError, ValueError):
                
                return
            
            puntero.update(valid=False, reason=motivo)
            escribir_json_atomico(ruta, puntero)

    def eliminar(self, contexto: Dict[str, Any]) -> None:
        """Borra solo el índice local seleccionado; la confirmación pertenece a la UI"""
        with self._bloqueo:
            
            self._autorizar(contexto)
            self.liberar_inventario(contexto)
            self._certificaciones.pop(self.clave(contexto),None)
            destino = self._directorio(contexto)
            
            if destino.exists():
                
                shutil.rmtree(destino)

    def aplicar_papelera(self, contexto, eliminadas=(), versiones=(), identidades=None, actualizadas=()) -> None:
        """Aplica confirmaciones remotas a la última generación; ante fallo, invalida"""
        with self._bloqueo:
            
            try:
                
                filas, metadatos = self.obtener_inventario(contexto)
                borrar = set(eliminadas)
                pendientes = set(versiones)
                renovadas = {f["Ruta"]: normalizar_fila(f) for f in actualizadas}
                
                for fila in filas:
                    
                    esperado = (identidades or {}).get(fila['Ruta'])
                    
                    if fila['Ruta'] in borrar | pendientes | renovadas.keys() and esperado and fila.get('FileId') and fila.get('FileId') != esperado:
                        
                        raise ErrorCache('El índice cambió de identidad durante la operación; requiere nueva consulta.')
                
                nuevas = [renovadas.get(f['Ruta'], invalidar_versiones(f) if f['Ruta'] in pendientes else f)
                          
                          for f in filas if f['Ruta'] not in borrar]
                
                self.publicar(InventarioNormalizado.desde_filas_validadas(nuevas), contexto, metadatos['coverage'], metadatos['restrictions'], generado=metadatos['generated_at'], informacion=metadatos)
            
            except Exception:
                
                self._indices_bloqueados.add(self.clave(contexto))
                
                try:
                    
                    self.invalidar(contexto, 'Falló la actualización tras una operación de papelera confirmada. Actualiza desde SharePoint.')
                
                except OSError:
                    
                    # Sin espacio para escribir una lápida, retirar el puntero evita reutilizarla
                    try:
                        (self._directorio(contexto) / 'current.json').unlink()
                    
                    except OSError:
                        
                        pass
                
                raise


    def _firma_generacion(self, contexto, generacion):
        """Huella ligera de ficheros, identidad y permisos; sin leer su contenido

        Incluye ctime además de mtime/tamaño para detectar sustituciones y cambios ue restauren la fecha anterior. La primera carga siempre valida SHA-256.
        """
        directorio = self._directorio(contexto)
        firmas = []
        
        for ruta in (directorio/'current.json',directorio/generacion/'metadata.json',directorio/generacion/'index.csv'):
            
            estado = ruta.stat()
            
            if not os.access(ruta,os.R_OK):
                
                raise ErrorCache('No hay permisos de lectura para la caché.')
            
            firmas.append((estado.st_dev,estado.st_ino,estado.st_mode,estado.st_size,estado.st_mtime_ns,estado.st_ctime_ns))
        
        return tuple(firmas)

    def _certificar(self, contexto, informacion, firma):
        clave = self.clave(contexto)
        self._certificaciones[clave] = (firma,deepcopy(informacion))
        self._certificaciones.move_to_end(clave)
        
        # Solo metadatos: nunca se retienen aquí todos los inventarios
        while len(self._certificaciones)>128:
            
            self._certificaciones.popitem(last=False)

    def _recordar(self, contexto, filas, informacion, firma):
        
        with self._bloqueo_memoria:
            
            self._clave_memoria = self.clave(contexto)
            self._inventario_memoria = filas
            self._firma_memoria = firma
            self._informacion_memoria = deepcopy(informacion)
        
        self._certificar(contexto,informacion,firma)

    def liberar_inventario(self, contexto=None):
        """Libera memoria sin esperar a operaciones de disco del trabajador"""
        with self._bloqueo_memoria:
            
            if contexto is None or self._clave_memoria == self.clave(contexto):
                
                self._inventario_memoria = None
                self._clave_memoria = self._firma_memoria = self._informacion_memoria = None

    def seleccionar_inventario(self, contexto):
        """Selección ligera para Tk: no espera a lecturas ni precarga el inventario"""
        with self._bloqueo_memoria:
            
            if contexto is None or self._clave_memoria != self.clave(contexto):
                
                self.liberar_inventario()

    def inspeccionar(self, contexto, conservar_inventario=False, cancelacion=None):
        """Reutiliza una validación completa solo si su huella de archivos no cambia"""
        with self._bloqueo:
            
            self._autorizar(contexto)
            clave = self.clave(contexto)
            
            if clave in self._indices_bloqueados:
                
                raise ErrorCache('Índice bloqueado tras una operación de papelera.')
            
            certificacion = self._certificaciones.get(clave)
            
            if certificacion is not None:
                
                firma,informacion = certificacion
                
                try:
                    
                    if firma == self._firma_generacion(contexto,informacion['generation']):
                        
                        self._certificaciones.move_to_end(clave)
                        
                        return deepcopy(informacion)
                
                except (OSError,ErrorCache):
                    
                    pass
                
                self._certificaciones.pop(clave,None)
                self.liberar_inventario(contexto)
            
            # Caché nueva en esta sesión o modificada
            filas, informacion = self.cargar(contexto) if cancelacion is None else self.cargar(contexto,cancelacion)
            
            if cancelacion is not None and cancelacion.is_set():
                
                raise InterruptedError('Consulta local cancelada.')
            
            if conservar_inventario:
                self._recordar(contexto,InventarioNormalizado.desde_filas_validadas(filas),informacion,self._certificaciones[clave][0])
            
            return informacion

    def obtener_inventario(self, contexto, cancelacion=None):
        """Carga completa inicial, sedpués reutiliza una sola instantánea inmutable

        Ante cambios externos se descartan los registros y se valida íntegramente la nueva generación. Nunca se publican datos parciales ni cancelados
        """
        with self._bloqueo:
            if cancelacion is not None and cancelacion.is_set():

                raise InterruptedError('Consulta local cancelada.')
            
            informacion = self.inspeccionar(contexto,conservar_inventario=True,cancelacion=cancelacion)
            clave = self.clave(contexto)
            firma = self._certificaciones[clave][0]
            
            with self._bloqueo_memoria:
                
                if self._clave_memoria == clave and self._firma_memoria == firma:
                    
                    return self._inventario_memoria,dict(informacion)
            
            filas,informacion = self.cargar(contexto) if cancelacion is None else self.cargar(contexto,cancelacion)
            
            if cancelacion is not None and cancelacion.is_set():
                
                raise InterruptedError('Consulta local cancelada.')
            
            firma = self._certificaciones[clave][0]
            inventario = InventarioNormalizado.desde_filas_validadas(filas)
            self._recordar(contexto,inventario,informacion,firma)
            
            return inventario,dict(informacion)


    @staticmethod
    def _registro_indice(fila):
        """Reutiliza registros internos sin cambios; adapta solo entradas nuevas

        Las columnas auxiliares del informe público no forman parte del índice. El diagnóstico textual tiene la misma representación que al releer CSV.
        """
        permitidas = CAMPOS_MEMORIA
        
        if registro_validado(fila) and fila.keys() <= permitidas and all(
                
                fila.get(k) is None or isinstance(fila[k],str) for k in CAMPOS_DIAGNOSTICO if k in fila):
            
            return fila
        
        return {k:(str(v) if k in CAMPOS_DIAGNOSTICO and v is not None else v)
                
                for k,v in fila.items() if k in permitidas}
