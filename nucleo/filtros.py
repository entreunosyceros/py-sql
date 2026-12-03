"""Validación y aplicación de filtros locales. no ejecuta PowerShell ni usa Tkinter."""
from __future__ import annotations

import re
from pathlib import Path
from datetime import datetime
from decimal import Decimal, InvalidOperation
from aplicacion.configuracion import ORDENES_RESULTADOS, SENTIDOS_RESULTADOS
from aplicacion.utilidades.fechas import fecha_activa, interpretar_fecha_modificacion
from aplicacion.nucleo.inventarios import registro_validado
from aplicacion.nucleo.ordenacion import ordenar_y_limitar_resultados
from aplicacion.nucleo.modelos import diferencia_total, decimal_valido, tamano_historial

def construir_filtros(nombre="", extensiones="", versiones_min="", versiones_max="",diferencia_min="", diferencia_max="", fecha_desde="", fecha_hasta="", maximo_archivos="", ordenar_por="Orden del informe", sentido=SENTIDOS_RESULTADOS[0], historial_min="", incluir_version_actual_en_historial=True):
    """Valida el formulario sin depender de Tk. Vacío significa sin límite"""
    def limite(texto, etiqueta, entero=False):
        
        texto = "" if texto is None else str(texto).strip()
        
        if not texto:
            
            return None
        
        try:
            
            numero = Decimal(texto.replace(",", "."))
        
        except InvalidOperation:
            
            raise ValueError(f"{etiqueta}: introduce un número válido.") from None
        
        if decimal_valido(numero) is None:
            
            raise ValueError(f"{etiqueta}: el número no es finito o supera el rango de representación admitido.")
        
        if not numero.is_finite() or numero < 0 or (entero and numero != numero.to_integral_value()):
            
            raise ValueError(f"{etiqueta}: introduce un {'entero' if entero else 'número'} mayor o igual que cero.")
        
        return int(numero) if entero else numero
    
    nombre = "" if nombre is None else str(nombre)
    extensiones = "" if extensiones is None else str(extensiones)
    fecha_desde = "" if fecha_desde is None else str(fecha_desde)
    fecha_hasta = "" if fecha_hasta is None else str(fecha_hasta)
    hmin = limite(historial_min, "Historial mínimo (MB)")
    
    if hmin == 0:
        hmin = None  # Cero desactiva el umbral, sin convertir tamaños desconocidos en cero

    vmin = limite(versiones_min, "Mínimo de versiones", True)
    vmax = limite(versiones_max, "Máximo de versiones", True)
    dmin = limite(diferencia_min, "Diferencia mínima (MB)")
    dmax = limite(diferencia_max, "Diferencia máxima (MB)")
    
    for minimo, maximo, etiqueta in ((vmin, vmax, "versiones"), (dmin, dmax, "diferencia")):
        
        if minimo is not None and maximo is not None and minimo > maximo:
            
            raise ValueError(f"El mínimo de {etiqueta} no puede superar al máximo.")
    
    def fecha_limite(texto, etiqueta):
        
        if not texto.strip():
            
            return None
        
        for formato in ("%d/%m/%Y", "%Y-%m-%d"):
            
            try:
                
                return datetime.strptime(texto.strip(), formato).date()
            
            except ValueError:
                
                pass
        
        raise ValueError(f"{etiqueta}: utiliza DD/MM/AAAA o AAAA-MM-DD, con una fecha válida.")
    
    desde = fecha_limite(fecha_desde, "Última modificación desde")
    hasta = fecha_limite(fecha_hasta, "Última modificación hasta")
    
    if desde is not None and hasta is not None and desde > hasta:
        
        raise ValueError("La fecha Desde no puede ser posterior a Hasta.")
    
    maximo = limite(maximo_archivos, "Máximo de archivos", True)
    
    if maximo is not None and maximo < 1:
        
        raise ValueError("Máximo de archivos: introduce un entero mayor que cero o deja el campo vacío para no limitar.")
    
    if ordenar_por not in ORDENES_RESULTADOS:
        
        raise ValueError("Selecciona una opción válida en Ordenar por.")
    
    if sentido not in SENTIDOS_RESULTADOS:
        
        raise ValueError("Selecciona un sentido de ordenación válido.")
    
    sufijos = []
    
    for extension in re.split(r"[,;\s]+", extensiones.strip().casefold()):
        
        if not extension:
            
            continue
        
        if extension.startswith("*."):
            
            extension = extension[1:]
        
        extension = extension.lstrip(".")
        
        if not extension or any(c in extension for c in "*/\\?:[]"):
            
            raise ValueError("Extensiones: escribe las que necesites, separadas por coma, punto y coma o espacios; admite extensión, .extensión o *.extensión.")
        
        sufijos.append("." + extension)
    
    return {"incluir_version_actual_en_historial": incluir_version_actual_en_historial, "historial_min": hmin, "nombre": nombre.strip().casefold(), "extensiones": tuple(dict.fromkeys(sufijos)),
            "versiones_min": vmin, "versiones_max": vmax,
            "diferencia_min": dmin, "diferencia_max": dmax,
            "fecha_desde": desde, "fecha_hasta": hasta, "maximo_archivos": maximo,
            "ordenar_por": ORDENES_RESULTADOS[ordenar_por], "descendente": sentido == SENTIDOS_RESULTADOS[0]}


def filtrar_resultados(filas, filtros, cancelacion=None, aplicar_limite=True):
    """Aplica AND entre filtros.Las extensiones alternativas se combinan con OR"""
    def numero(valor):
        try:
            
            resultado = Decimal(str(valor).strip().replace(",", "."))
            
            return resultado if resultado.is_finite() else None
        
        except (InvalidOperation, ValueError):
            
            return None
    
    def en_rango(valor, minimo, maximo):
        
        if minimo is None and maximo is None:
            
            return True
        
        return (valor is not None and (minimo is None or valor >= minimo) and (maximo is None or valor <= maximo))
    
    resultado = []
    
    for fila in filas:
        
        if cancelacion is not None and cancelacion.is_set():
            
            return []
        
        if filtros.get("historial_min") is not None and not en_rango(tamano_historial(fila, filtros.get("incluir_version_actual_en_historial", True)), filtros.get("historial_min"), None):
            
            continue
        
        nombre = str(fila.get("Nombre") or Path(str(fila.get("Ruta") or "")).name).casefold() if filtros.get("nombre") or filtros.get("extensiones") else ""
        
        if filtros.get("nombre") and filtros["nombre"] not in nombre:
            
            continue
        
        extensiones = filtros.get("extensiones", ())
        
        if extensiones and not nombre.endswith(extensiones):
            
            continue
        
        if (filtros.get("versiones_min") is not None or filtros.get("versiones_max") is not None) and not en_rango(numero(fila.get("NumVersiones")), filtros.get("versiones_min"), filtros.get("versiones_max")):
            
            continue
        
        if filtros.get("diferencia_min") is not None or filtros.get("diferencia_max") is not None:
            
            diferencia = fila.get("DiferenciaTotal") if registro_validado(fila) else diferencia_total(fila)
            
            if not en_rango(diferencia, filtros.get("diferencia_min"), filtros.get("diferencia_max")):
                
                continue
        
        if fecha_activa(filtros):
            
            fecha = interpretar_fecha_modificacion(fila.get("Modificado"))
            
            if not en_rango(fecha.date() if fecha else None, filtros.get("fecha_desde"), filtros.get("fecha_hasta")):
                
                continue
        
        resultado.append(fila)
    
    return ordenar_y_limitar_resultados(resultado, filtros, cancelacion) if aplicar_limite else resultado

