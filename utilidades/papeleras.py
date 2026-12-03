"""Direcciones web de ambos niveles; no autentican ni cambian el reciclado"""
from urllib.parse import quote,unquote,urlsplit,urlunsplit,parse_qsl

NIVELES_PAPELERA = ('Primer nivel','Segundo nivel','Preguntar cada vez')
NOTA_PERMISOS_SEGUNDO_NIVEL = ('El acceso a la papelera de segundo nivel puede requerir permisos adicionales de administración de la colección de sitios. Configurar su dirección no concede dichos permisos')


def normalizar_sitio_papelera(url):
    """HTTPS sin credenciales, páginas, consultas, controles ni navegación ascendente"""
    partes = _partes_seguras(url)
    
    if partes.query or partes.fragment or partes.path.rstrip('/').lower().endswith('.aspx'):
        
        raise ValueError('Indica la URL HTTPS del sitio, no una página ni un enlace compartido.')
    
    return urlunsplit(('https',partes.netloc.lower(),quote(partes.path.rstrip('/'),safe='/%:@'),'',''))


def _partes_seguras(url):
    
    if not isinstance(url,str) or not url.strip() or any(ord(c)<32 or ord(c)==127 for c in url):
        
        raise ValueError('Introduce una dirección HTTPS válida, sin caracteres de control.')
    
    try:
        
        partes=urlsplit(url.strip());puerto=partes.port
        
        if partes.scheme!='https' or not partes.hostname or partes.username is not None or partes.password is not None or puerto==0:
            
            raise ValueError()
        
        if any(c.isspace() for c in partes.netloc) or '\\' in partes.netloc:
            
            raise ValueError()
        
        camino=partes.path
        
        for _ in range(4):camino=unquote(camino)
        
        if ('\\' in camino or camino.startswith('//') or any(c in ('.','..') for c in camino.split('/')) or any(ord(c)<32 or ord(c)==127 for c in camino)):
            
            raise ValueError()
    
    except ValueError:
        
        raise ValueError('La dirección debe ser HTTPS, sin credenciales ni rutas inseguras.') from None
    
    return partes


def pertenece_al_sitio(url,sitio):
    """Comprueba origen y límite de ruta; no demuestra permisos de acceso"""
    destino=_partes_seguras(url);base=_partes_seguras(normalizar_sitio_papelera(sitio))
    return ((destino.hostname.casefold(),destino.port or 443)==(base.hostname.casefold(),base.port or 443) and
            (unquote(destino.path).rstrip('/').casefold()==unquote(base.path).rstrip('/').casefold() or
             unquote(destino.path).casefold().startswith(unquote(base.path).rstrip('/').casefold()+'/')))


def validar_direccion_papelera(url,base):
    """Valida una dirección manual solo para el sitio/colección conocidos"""
    partes=_partes_seguras(url)
    
    if not pertenece_al_sitio(url,base):
        raise ValueError('La dirección pertenece a otro dominio, sitio o colección; no se utilizará en este contexto.')
    
    if any(k.casefold() in ('access_token','id_token','token','password','client_secret','authorization') for k,_ in parse_qsl(partes.query)+parse_qsl(partes.fragment)):
        raise ValueError('No incluyas credenciales ni tokens en la dirección.')
    
    return urlunsplit(('https',partes.netloc,quote(partes.path,safe='/%:@'),partes.query,partes.fragment))


def direcciones_automaticas(sitio,raiz=''):
    """Rutas estándar construidas: su existencia y accesibilidad no se han comprobado"""
    sitio=normalizar_sitio_papelera(sitio)
    primera=sitio+'/_layouts/15/RecycleBin.aspx'
    segunda=''
    
    if raiz:
        raiz=normalizar_sitio_papelera(raiz)
        
        if not pertenece_al_sitio(sitio,raiz):
            
            raise ValueError('La raíz de colección no corresponde al sitio efectivo.')
        
        segunda=raiz+'/_layouts/15/AdminRecycleBin.aspx?View=2'
    
    return {'primer_nivel':primera,'segundo_nivel':segunda}


def sanear_configuracion_papeleras(datos):
    """Descarta entradas inválidas, sin adoptar identidad o autorización del fichero"""
    resultado={'primer_nivel':{},'segundo_nivel':{}}
    
    if not isinstance(datos,dict):return resultado
    
    for nivel in resultado:
        
        entradas=datos.get(nivel,{})
        
        if not isinstance(entradas,dict):continue
        
        for base,opcion in entradas.items():
            
            try:
                
                base=normalizar_sitio_papelera(base)
                
                if not isinstance(opcion,dict) or opcion.get('modo') not in ('automatico','manual'):continue
                
                url=validar_direccion_papelera(opcion.get('url',''),base) if opcion['modo']=='manual' else ''
                
                resultado[nivel][base.casefold()]={'modo':opcion['modo'],'url':url}
            
            except ValueError:continue
    
    return resultado


def resolver_papeleras(sitio,raiz,configuracion):
    """Resuelve cada nivel independientemente y conserva la procedencia del enlace"""
    sitio=normalizar_sitio_papelera(sitio)
    raiz=normalizar_sitio_papelera(raiz) if raiz else ''
    automaticas=direcciones_automaticas(sitio,raiz)
    resultado={}
    
    for nivel,base in (('primer_nivel',sitio),('segundo_nivel',raiz)):
        
        opcion=configuracion.get(nivel,{}).get(base.casefold(),{}) if base else {}
        
        manual=opcion.get('modo')=='manual'
        
        url=validar_direccion_papelera(opcion.get('url',''),base) if manual else automaticas[nivel]
        
        resultado[nivel]={'url':url,'base':base,'modo':'manual' if manual else 'automatico',
                         'origen':'dirección manual; acceso no comprobado' if manual else 'ruta estándar construida; acceso no comprobado'}
    
    return resultado
