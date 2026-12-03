"""Ayudas breves de campos. Todo su estado y sus temporizadores pertenecen al hilo Tkinter"""
from __future__ import annotations

import tkinter as tk

class AyudaContextual:
    """Ayuda multilínea sin foco, acotada a la pantalla y con temporizadores propios"""
    def __init__(self, widget, texto, demora_ms=450):
        self.widget = widget
        self.texto = texto
        self.demora_ms = demora_ms
        self.pendiente = None
        self.pendiente_ocultar = None
        self.ventana = None
        self.desplazable = False
        widget.bind("<Enter>", self.programar, add="+")
        
        for evento in ("<Leave>", "<ButtonPress>", "<KeyPress>", "<Unmap>", "<Destroy>"):
            widget.bind(evento, self.ocultar, add="+")

    def _cancelar_temporizador(self, atributo):
        identificador = getattr(self, atributo)
        setattr(self, atributo, None)
        
        if identificador is not None:
            
            try:
                self.widget.after_cancel(identificador)
            except tk.TclError:
                pass  # El intérprete o el temporizador ya terminaron

    def programar(self, _evento=None):
        self.ocultar()
        self.pendiente = self.widget.after(self.demora_ms, self.mostrar)

    def _limites_pantalla(self):
        """Área virtual que informa Tk; no presupone un origen de coordenadas cero"""
        return (self.widget.winfo_vrootx(), self.widget.winfo_vrooty(),
                self.widget.winfo_vrootwidth(), self.widget.winfo_vrootheight())

    def mostrar(self):
        self.pendiente = None

        if not self.widget.winfo_exists() or not self.widget.winfo_viewable():
            return
        
        self.desplazable = False
        ventana = self.ventana = tk.Toplevel(self.widget)
        ventana.withdraw()
        ventana.wm_overrideredirect(True)
        ventana.transient(self.widget.winfo_toplevel())
        izquierda, arriba, ancho_pantalla, alto_pantalla = self._limites_pantalla()
        margen = 8
        ancho_maximo = max(1, ancho_pantalla - 2*margen)
        alto_maximo = max(1, alto_pantalla - 2*margen)
        puntero_x, puntero_y = self.widget.winfo_pointerxy()
        
        # Elegir arriba o abajo sin cubrir la cabecera que se está señalando
        debajo = max(1, arriba + alto_pantalla - margen - puntero_y - 20)
        encima = max(1, puntero_y - arriba - margen - 8)
        alto_disponible = min(alto_maximo, max(debajo, encima))
        etiqueta = tk.Label(ventana, text=self.texto, justify="left",
                 wraplength=min(420, max(1, ancho_maximo - 18)),
                 background="#fff8d6", foreground="#202020", relief="solid", borderwidth=1,
                 padx=8, pady=5, font="TkDefaultFont")
        
        etiqueta.pack()
        ventana.update_idletasks()
        
        if self.ventana is not ventana or not ventana.winfo_exists():
            return
        
        ancho = min(ancho_maximo, ventana.winfo_reqwidth())
        alto = min(alto_disponible, ventana.winfo_reqheight())
        
        if ventana.winfo_reqheight() > alto_disponible:
            # Pantalla pequeña o escalado grande. lcetura completa con desplazamiento, reutilizando la misma ayuda
            self.desplazable = True
            etiqueta.destroy()
            marco = tk.Frame(ventana, background="#fff8d6", relief="solid", borderwidth=1)
            marco.pack(fill="both", expand=True)
            contenido = tk.Text(marco, wrap="word", background="#fff8d6", foreground="#202020", font="TkDefaultFont", borderwidth=0, highlightthickness=0, padx=8, pady=5,
                takefocus=False, width=1, height=1)
            barra = tk.Scrollbar(marco, orient="vertical", command=contenido.yview)
            contenido.configure(yscrollcommand=barra.set)
            barra.pack(side="right", fill="y")
            contenido.pack(side="left", fill="both", expand=True)
            contenido.insert("1.0", self.texto)
            contenido.configure(state="disabled")
            contenido.bind('<Button-1>', lambda _evento: 'break')
            ventana.bind('<Enter>', self._cancelar_ocultacion)
            ventana.bind('<Leave>', self.ocultar)
        
        else:
            ventana.bind("<Enter>", self.ocultar)
        
        x = min(max(puntero_x+12, izquierda+margen), izquierda+ancho_pantalla-margen-ancho)
        y = puntero_y+20 if alto <= debajo else puntero_y-alto-8
        y = min(max(y, arriba+margen), arriba+alto_pantalla-margen-alto)
        ventana.geometry(f"{ancho}x{alto}{x:+d}{y:+d}")
        ventana.deiconify()

    def _cancelar_ocultacion(self, _evento=None):
        self._cancelar_temporizador('pendiente_ocultar')

    def _ocultar_si_fuera(self):
        """Permite pasar a una ayuda desplazable sin dejarla fija al abandonar ambas"""
        self.pendiente_ocultar = None
        
        try:
            x, y = self.widget.winfo_pointerxy()
            control = self.widget.winfo_containing(x, y)
            
            while control is not None:
                
                if control is self.widget or control is self.ventana:
                    return
                
                control = getattr(control, 'master', None)
        
        except tk.TclError:
            pass  # La destrucción del propietario también retira la ayuda.
        
        self.ocultar()

    def ocultar(self, _evento=None):
        
        if _evento is not None and _evento.type == tk.EventType.Leave and self.desplazable and self.ventana is not None:
            self._cancelar_ocultacion()
            self.pendiente_ocultar = self.widget.after(150, self._ocultar_si_fuera)
            return
        
        self._cancelar_temporizador('pendiente')
        self._cancelar_temporizador('pendiente_ocultar')
        
        if _evento is not None and _evento.type == tk.EventType.Destroy:
            # Tk ya ha destruido las ventanas hijas. No destruirlas por segunda ez
            self.ventana = None
            self.desplazable = False
            return
        
        if self.ventana is not None:
            ventana, self.ventana = self.ventana, None
            
            try:
                ventana.destroy()
            except tk.TclError:
                pass
        
        self.desplazable = False


class AyudaCabeceras(AyudaContextual):
    """Ayuda por columna de Treeview; identifica la cabecera visible tras desplazarla."""
    def __init__(self, tabla, textos, demora_ms=450):
        self.textos = dict(textos)
        self.columna = None
        self.arrastrando = False
        super().__init__(tabla, '', demora_ms)
        tabla.bind('<Motion>', self.programar, add='+')
        tabla.bind('<ButtonPress-1>', self._iniciar_arrastre, add='+')
        
        for evento in ('<ButtonRelease-1>', '<Unmap>', '<Destroy>'):
            tabla.bind(evento, self._finalizar_arrastre, add='+')
        
        for evento in ('<Configure>', '<MouseWheel>'):
            tabla.bind(evento, self.ocultar, add='+')

    def _iniciar_arrastre(self, _evento=None):
        self.arrastrando = True
        self.ocultar()

    def _finalizar_arrastre(self, _evento=None):
        self.arrastrando = False
        self.ocultar(_evento)

    def _columna_en(self, x, y):
        
        if self.widget.identify_region(x, y) != 'heading':
            return None
        
        columna = self.widget.identify_column(x)
        
        if not columna or columna == '#0':
            return None
        
        return self.widget.column(columna, 'id')

    def programar(self, evento=None):
        if evento is None:
            return
        
        estado = getattr(evento, 'state', 0)
        
        if self.arrastrando or (isinstance(estado, int) and estado & 0x700):
            self.ocultar()
            return  # No interferir con arrastre, selección o redimensionamiento.
        
        columna = self._columna_en(evento.x, evento.y)
        
        if columna not in self.textos:
            self.ocultar()
            return
        
        if columna == self.columna and (self.pendiente is not None or self.ventana is not None):
            return
        
        self.ocultar()
        self.columna = columna
        self.texto = self.textos[columna]
        self.pendiente = self.widget.after(self.demora_ms, self.mostrar)

    def mostrar(self):
        self.pendiente = None
        x, y = self.widget.winfo_pointerxy()
        
        if self._columna_en(x - self.widget.winfo_rootx(), y - self.widget.winfo_rooty()) != self.columna:
            self.ocultar()
            return
        
        super().mostrar()

    def ocultar(self, _evento=None):
        self.columna = None
        super().ocultar(_evento)
