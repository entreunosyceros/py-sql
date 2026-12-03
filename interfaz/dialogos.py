"""Panel especializado extraído de la interfaz existente"""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import font as tkfont, ttk
from tkinter.scrolledtext import ScrolledText
from aplicacion.interfaz.documentacion import DOCUMENTACION_CONEXION
from aplicacion.interfaz.buscador_ayuda import BuscadorAyuda


class Dialogos:
    """Agrupa controles y eventos de este panel"""

    def _crear_menu(self):
        """Menú superior- minimizar a bandeja u salir del todo"""
        self.menu_principal = tk.Menu(self)
        self.menu_archivo = tk.Menu(self.menu_principal, tearoff=False)
        self.menu_archivo.add_command(label="Importar CSV como caché local…", command=self._importar_csv_cache)
        self.menu_archivo.add_command(label="Gestionar cachés locales…", command=self._gestionar_caches_locales)
        self.menu_archivo.add_separator()
        self.menu_archivo.add_command(label="Recuperar resultados parciales…",command=self._recuperar_resultados_parciales)
        self.menu_archivo.add_command(label="Preferencias…", command=self._mostrar_preferencias)
        self.menu_archivo.add_separator()
        self.menu_archivo.add_command(label="Minimizar a bandeja", command=self._ocultar_a_bandeja)
        self.menu_archivo.add_separator()
        self.menu_archivo.add_command(label="Salir", command=self._cerrar)
        self.menu_principal.add_cascade(label="Archivo", menu=self.menu_archivo)
        self.menu_ayuda = tk.Menu(self.menu_principal, tearoff=False)
        self.menu_ayuda.add_command(label="Documentación", command=self._mostrar_documentacion)
        self.menu_principal.add_cascade(label="Ayuda", menu=self.menu_ayuda)
        self.configure(menu=self.menu_principal)


    def _mostrar_documentacion(self):
        """Abre la guía con índice automático y enlaces internos, sin bloquear la aplicación"""
        existente = getattr(self, "ventana_documentacion", None)
        
        if existente is not None and existente.winfo_exists():
            existente.deiconify()
            existente.lift()
            existente.focus_set()
            return
        
        ventana = self.ventana_documentacion = tk.Toplevel(self)
        ventana.title("Documentación — Archivos pesados de SharePoint")
        ventana.geometry("800x650")
        ventana.minsize(580, 420)
        ventana.transient(self)
        marco = ttk.Frame(ventana, padding=12)
        marco.pack(fill="both", expand=True)
        texto = ScrolledText(marco, wrap="word", padx=12, pady=12, font=("TkDefaultFont", 11))
        texto.pack(fill="both", expand=True)
        ventana.texto_documentacion = texto
        
        # Solo los títulos forman parte del índice: los pasos numerados conservan su formato, pero no se confunden con secciones de la documentación.
        secciones = [(numero,linea.strip()) for numero,linea in enumerate(DOCUMENTACION_CONEXION.splitlines(),1)
                     if numero > 1 and linea.strip().isupper() and any(c.isalpha() for c in linea)]
        
        prefijo = "ÍNDICE DE CONTENIDOS\n\n" + "".join(
            f"{posicion + 1}. {titulo}\n" for posicion,(_numero,titulo) in enumerate(secciones)) + "\nDOCUMENTACIÓN\n\n"
        
        desplazamiento = prefijo.count("\n")
        texto.insert("1.0", prefijo + DOCUMENTACION_CONEXION)
        texto.mark_set("indice_documentacion","1.0")
        
        def ir_a(marca):
            texto.yview(marca)
            texto.mark_set("insert",marca)
            texto.focus_set()
            return "break"
        
        ventana.secciones_documentacion = []
        
        for posicion,(numero,titulo) in enumerate(secciones):
            marca = f"seccion_documentacion_{posicion}"
            etiqueta = f"enlace_indice_{posicion}"
            texto.mark_set(marca,f"{desplazamiento + numero}.0")
            texto.tag_add(etiqueta,f"{posicion + 3}.0",f"{posicion + 3}.end")
            texto.tag_configure(etiqueta,foreground="#1559a6",underline=True)
            texto.tag_bind(etiqueta,"<Button-1>",lambda _evento,m=marca:ir_a(m))
            texto.tag_bind(etiqueta,"<Enter>",lambda _evento:texto.configure(cursor="hand2"))
            texto.tag_bind(etiqueta,"<Leave>",lambda _evento:texto.configure(cursor="xterm"))
            ventana.secciones_documentacion.append((titulo,marca,etiqueta))
        
        # Fuente derivada del texto normal
        texto.fuente_cabecera = tkfont.Font(font=texto.cget("font"))
        texto.fuente_cabecera.configure(weight="bold")
        texto.tag_configure("cabecera", font=texto.fuente_cabecera)
        texto.tag_add("cabecera","1.0","1.end")
        texto.tag_add("cabecera",f"{desplazamiento - 1}.0",f"{desplazamiento - 1}.end")
        
        for numero, linea in enumerate(DOCUMENTACION_CONEXION.splitlines(), start=1):
            titulo = linea.strip()
            
            if titulo and (titulo.isupper() or re.match(r"^\d+\.\s", titulo)):
                texto.tag_add("cabecera", f"{desplazamiento + numero}.0", f"{desplazamiento + numero}.end")
        
        texto.configure(state="disabled")
        botones = ttk.Frame(marco)
        botones.pack(fill="x",pady=(10,0))
        ventana.boton_indice = ttk.Button(botones,text="Volver al índice",command=lambda:ir_a("indice_documentacion"))
        ventana.boton_indice.pack(side="left")
        ttk.Button(botones,text="Cerrar",command=ventana.destroy).pack(side="right")
        ventana.buscador=BuscadorAyuda(ventana,marco,texto,DOCUMENTACION_CONEXION,f'{desplazamiento+1}.0')


