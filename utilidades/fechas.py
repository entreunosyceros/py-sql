"""Conversión de fechas ISO y españolas a la zona horaria local. Los valores desconocidos permanecen desconocidos"""
from __future__ import annotations

from datetime import datetime

def interpretar_fecha_modificacion(valor):
    """Normaliza ISO 8601 y fechas españolas a la zona horaria del equipo"""
    texto = str(valor or "").strip()

    if not texto:
        
        return None
    
    try:
        
        fecha = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    
    except ValueError:
        
        fecha = None
        
        for formato in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
            
            try:
                
                fecha = datetime.strptime(texto, formato)
                break
            
            except ValueError:
                
                pass
        
        if fecha is None:
            
            return None
    
    try:
        
        return fecha.astimezone()
    
    except (OverflowError, OSError, ValueError):
        
        return None


def formatear_fecha_modificacion(valor):
    fecha = interpretar_fecha_modificacion(valor)
    return fecha.strftime("%d/%m/%Y %H:%M") if fecha else ""


def fecha_activa(filtros):
    return filtros.get("fecha_desde") is not None or filtros.get("fecha_hasta") is not None

