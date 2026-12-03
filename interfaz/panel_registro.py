"""Panel especializado extraído de la interfaz existente"""
from __future__ import annotations

import os
import subprocess
import sys
from tkinter import ttk
from aplicacion.servicios.registro_actividad import RegistroActividad
from tkinter.scrolledtext import ScrolledText
from aplicacion.configuracion import COLOR_FONDO_REGISTRO, COLOR_TEXTO_REGISTRO, FUENTE_REGISTRO


class PanelRegistro:
    """Agrupa controles y eventos de este panel. comparte el estado de Aplicacion."""

    def _crear_pestana_registro(self):
        """Pestaña de solo lectura donde se vuelca en directo la salida del script Ante cualquier error de conexión, filtrado o borrado: mirar aquí primero
        """
        self.gestor_registro=RegistroActividad(self.cache.raiz.parent/'registros')
        self.gestor_registro.configurar(self.var_debug.get(),self.var_registro_detallado.get())
        self.ejecutor.sesion.registro=self.gestor_registro
        self._volcado_registro=None
        marco = ttk.Frame(self.pestanas, padding=4)
        self.pestanas.add(marco, text="Registro")
        acciones_registro = ttk.Frame(marco)
        acciones_registro.pack(anchor='e', pady=(0, 4))
        self.boton_copiar_registro = ttk.Button(acciones_registro, text='Copiar registro', command=self._copiar_registro)
        self.boton_copiar_registro.pack(side='left', padx=(0, 6))
        ttk.Button(acciones_registro,text='Abrir ubicación del registro',command=self._abrir_ubicacion_registro).pack(side='left', padx=(0, 6))
        ttk.Button(acciones_registro,text='Copiar ruta del registro',command=lambda:(self.clipboard_clear(),self.clipboard_append(str(self.gestor_registro.ruta)))).pack(side='left')
        
        self.registro = ScrolledText(
            marco, wrap="word", height=10,
            font=FUENTE_REGISTRO,
            background=COLOR_FONDO_REGISTRO,
            foreground=COLOR_TEXTO_REGISTRO,
            insertbackground="white",
        )
        self.registro.pack(fill="both", expand=True)
        
        # disabled -> el usuario no puede editarlo; _log lo reactiva temporalmente
        self.registro.configure(state="disabled")


    def _registrar(self, texto):
        """Añade texto al final de la pestaña Registro y hace scroll hasta abajo"""
        self.gestor_registro.emitir(texto)
        
        if self._volcado_registro is None:
            
            self._volcado_registro=self.after(100,self._volcar_registro)

    def _volcar_registro(self):
        
        if self._volcado_registro is not None:
            
            self.after_cancel(self._volcado_registro);self._volcado_registro=None
        
        texto=self.gestor_registro.extraer()
        
        if not texto:return
        
        self.registro.configure(state='normal');self.registro.insert('end',texto)
        lineas=int(self.registro.index('end-1c').split('.')[0])
        
        if lineas>4000:self.registro.delete('1.0',str(lineas-4000)+'.0')
        
        if self.var_desplazamiento_registro.get():self.registro.see('end')
        
        self.registro.configure(state='disabled')

    def _abrir_ubicacion_registro(self):
        
        self.gestor_registro.vaciar()
        
        if sys.platform=='win32':os.startfile(str(self.gestor_registro.raiz))
        
        else:subprocess.Popen(['xdg-open',str(self.gestor_registro.raiz)])

    def _copiar_registro(self):
        """Copia la selección o todo el diagnóstico, sin modificar su contenido"""
        self._volcar_registro()
        seleccion = self.registro.tag_ranges('sel')
        texto = self.registro.get(*seleccion) if seleccion else self.registro.get('1.0', 'end-1c')
        self.clipboard_clear()
        self.clipboard_append(texto)
