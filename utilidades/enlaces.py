"""Construye enlaces de apertura web sin conceder permisos ni modificar archivos"""
from __future__ import annotations

from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

def construir_enlace_archivo(ruta, sitio=""):
    """URL HTTPS completa con apertura web, respetando rutas relativas del informe"""
    ruta = ruta.strip()
    
    if not ruta:
        
        raise ValueError("Selecciona un archivo de Resultados.")
    
    if ruta.lower().startswith(("https://", "http://")):
        
        partes = urlsplit(ruta)
        
        if partes.scheme != "https" or not partes.hostname or partes.username or partes.password:
            
            raise ValueError("El enlace debe ser una URL HTTPS válida de SharePoint.")
        
        esquema, host, camino = partes.scheme, partes.netloc, partes.path
        consulta, fragmento = partes.query, partes.fragment
    
    else:
        
        base = urlsplit(sitio.strip())
        
        if base.scheme != "https" or not base.hostname or base.username or base.password:
            
            raise ValueError("Indica la URL HTTPS del sitio para construir el enlace completo.")
        
        esquema, host = base.scheme, base.netloc
        camino = "/" + ruta.lstrip("/") if ruta.startswith("/") else base.path.rstrip("/") + "/" + ruta
        consulta, fragmento = "", ""
    
    # Conservar escapes existentes; codificar espacios, acentos y # de nombres del informe
    camino = quote(camino, safe="/%:@")
    parametros = [(k, v) for k, v in parse_qsl(consulta, keep_blank_values=True)
                  if k.casefold() not in ("web", "download")]
    parametros.append(("web", "1"))
    
    return urlunsplit((esquema, host, camino, urlencode(parametros), fragmento))



def construir_enlace_papelera(sitio):
    """Compatibilidad pública: primer nivel mediante el resolvedor centralizado"""
    from aplicacion.utilidades.papeleras import direcciones_automaticas
    return direcciones_automaticas(sitio)['primer_nivel']
