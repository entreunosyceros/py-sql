"""Integración opcional con pystray/Pillow. Los callbacks externos envían eventos por cola y no llaman a Tkinter"""
from __future__ import annotations

import threading
import tkinter as tk
from aplicacion.configuracion import ICONO_BANDEJA, TEXTO_BANDEJA_MOSTRAR, TEXTO_BANDEJA_SALIR, TITULO_ICONO_BANDEJA, USAR_BANDEJA
try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = ImageDraw = None
pystray = None


def _imagen_bandeja():
    """Devuelve una imagen PIL para el icono de bandeja (archivo o generado)"""
    if Image is None:
        return None
    
    for candidato in (ICONO_BANDEJA, ICONO_BANDEJA.with_suffix(".ico")):
        if candidato.is_file():
            
            try:
                with Image.open(candidato) as imagen:
                    return imagen.convert("RGBA")
            except OSError:
                pass
    
    # Icono sencillo (azul tipo SharePoint) si no hay fichero ni icono.ico en la carpeta de la GUI
    imagen = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    dibujo = ImageDraw.Draw(imagen)
    dibujo.ellipse([4, 4, 60, 60], fill=(0, 120, 212, 255))
    dibujo.rectangle([18, 22, 46, 48], outline=(255, 255, 255, 255), width=3)
    dibujo.rectangle([24, 30, 40, 48], fill=(255, 255, 255, 255))
    return imagen


class BandejaSistema:
    """Bandeja opcional y ciclo de ocultación/restauración de la ventana"""

    def _iniciar_bandeja(self):
        """Crea el icono en la bandeja (hilo daemon). Si faltan libs, no bloquea el arranque"""
        global pystray
        
        if not USAR_BANDEJA:
            return
        
        try:
            
            if pystray is None:
                
                import pystray as implementacion
                
                pystray = implementacion
        
        except Exception:
            pystray = None
        
        if pystray is None or Image is None:
            self.var_estado.set(
                "Bandeja no disponible: instala pystray y pillow (pip install pystray pillow)")
            return
        
        imagen = _imagen_bandeja()
        
        if imagen is None:
            return

        def _en_interfaz(accion):
            # pystray llama desde otro hilo
            self.cola.put(("bandeja", "salir" if accion == self._cerrar else "mostrar"))

        menu = pystray.Menu(
            pystray.MenuItem(
                TEXTO_BANDEJA_MOSTRAR,
                lambda _icono, _elemento: _en_interfaz(self._mostrar_desde_bandeja),
                default=True,  # Clic izquierdo en Windows = mostrar
            ),
            pystray.MenuItem(
                TEXTO_BANDEJA_SALIR,
                lambda _icono, _elemento: _en_interfaz(self._cerrar),
            ),
        )

        self._icono_bandeja = pystray.Icon("archivos_pesados", imagen, TITULO_ICONO_BANDEJA, menu)
        icono = self._icono_bandeja
        
        def ejecutar_bandeja():
            
            try:
                icono.run()
            
            except Exception as error:
                self.cola.put(('bandeja_error', f'Bandeja no disponible: {type(error).__name__}: {error}'))
            
            else:
                
                if not getattr(self, '_cerrando_papelera', False):
                    self.cola.put(('bandeja_error', 'La bandeja terminó; se mantiene accesible la ventana.'))
        
        self._hilo_bandeja = threading.Thread(target=ejecutar_bandeja, name="bandeja-sistema", daemon=True)
        self._hilo_bandeja.start()


    def _ocultar_a_bandeja(self):
        """X de la ventana / menú oculta a la bandeja si hay icono, si no sale"""
        if self._icono_bandeja is None:
            self._cerrar()
            return
        
        self._guardar_config()
        self.withdraw()
        self.var_estado.set("Aplicación en la bandeja del sistema. Clic derecho en el icono para salir")


    def _mostrar_desde_bandeja(self):
        """Trae la ventana al primer plano (desde el menú o clic del icono)"""
        try:
            self.deiconify()
            self.state("normal")
        
        except tk.TclError:
            return
        
        self.lift()
        
        try:
            self.attributes("-topmost", True)
            self.after(200, lambda: self.attributes("-topmost", False))
        
        except tk.TclError:
            pass
        
        self.focus_force()


    def _detener_bandeja(self):
        """Para el icono de la bandeja de forma segura"""
        icono = self._icono_bandeja
        self._icono_bandeja = None
        
        if icono is not None:
            try:
                icono.stop()
            
            except Exception:
                pass

