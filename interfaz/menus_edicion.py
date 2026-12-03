"""Menú de edición común para los controles actuales y las ventanas que se abran"""
import tkinter as tk
from tkinter import ttk


class MenusEdicion:
    """Una sola instancia por aplicación; no instala temporizadores ni recorre filas."""
    def __init__(self,raiz):
        self.raiz=raiz;self.control=None;self.cerrado=False
        self.propietario=None;self.enlace_propietario=None
        self.menu=tk.Menu(raiz,tearoff=False)
        self.menu.bind('<Escape>',self.ocultar)
        self.menu.bind('<Unmap>',self._al_ocultar)
        
        for titulo,accion in (('Cortar','cortar'),('Copiar','copiar'),('Pegar','pegar')):
            
            self.menu.add_command(label=titulo,command=lambda a=accion:self.ejecutar(a))
        
        self.menu.add_separator()
        self.menu.add_command(label='Seleccionar todo',command=lambda:self.ejecutar('seleccionar'))
        secuencias=['<Button-3>','<Shift-F10>','<Key-Menu>']
        
        if raiz.tk.call('tk','windowingsystem')=='aqua':secuencias.append('<Button-2>')
        
        self.enlaces=[(s,raiz.bind_all(s,self.mostrar,add='+')) for s in secuencias]

    @staticmethod
    def tipo(control):
        if isinstance(control,tk.Text):return 'texto'
        
        if isinstance(control,ttk.Treeview):return 'tabla'
        
        if isinstance(control,(tk.Entry,tk.Spinbox,ttk.Entry)):return 'campo'
        
        return None

    def seleccion(self):
        
        control=self.control;tipo=self.tipo(control)
        
        if tipo=='texto':
            
            rangos=control.tag_ranges('sel')
            
            return control.get(*rangos) if rangos else ''
        
        if tipo=='campo' and control.selection_present():
            
            return control.get()[int(control.index('sel.first')):int(control.index('sel.last'))]
        
        if tipo=='tabla':
            
            columnas=list(control.cget('columns'))
            
            indices=[i for i,c in enumerate(columnas) if c!='_accion']
            
            filas=[]
            
            for identificador in control.selection():
                
                valores=control.item(identificador,'values')
                
                filas.append('\t'.join(str(valores[i]) if i<len(valores) else '' for i in indices))
            
            return '\n'.join(filas)
        
        return ''

    def editable(self):
        control=self.control
        
        if self.tipo(control) not in ('campo','texto'):return False
        
        if str(control.cget('state')) in ('disabled','readonly'):return False
        
        if isinstance(control,ttk.Widget) and (control.instate(['disabled']) or control.instate(['readonly'])):return False
        
        return True

    def permisos(self):
        """Se comprueban al abrir y al ejecutar; el estado puede cambiar entre ambos"""
        tipo=self.tipo(self.control)
        
        if tipo=='texto':seleccion=bool(self.control.tag_ranges('sel'))
        
        elif tipo=='campo':seleccion=bool(self.control.selection_present())
        
        else:seleccion=bool(self.control.selection()) if tipo=='tabla' else False
        
        editable=self.editable()
        
        try:portapapeles=editable and bool(self.raiz.clipboard_get())
        
        except tk.TclError:portapapeles=False
        
        return dict(cortar=editable and seleccion,copiar=seleccion,pegar=editable and portapapeles,seleccionar=self.tipo(self.control) in ('campo','texto','tabla'))

    def preparar(self,control):
        if self.cerrado or not self.tipo(control) or not control.winfo_exists():return False
        self.control=control
        permisos=self.permisos()
        
        for titulo,accion in (('Cortar','cortar'),('Copiar','copiar'),('Pegar','pegar'),('Seleccionar todo','seleccionar')):
            self.menu.entryconfigure(titulo,state='normal' if permisos[accion] else 'disabled')
        
        return True

    def mostrar(self,evento):
        control=evento.widget if getattr(evento,'num',None) in (2,3) else self.raiz.focus_get()
        
        if not self.tipo(control):return
        try:
            self.ocultar()
            
            if self.tipo(control)=='tabla' and getattr(evento,'num',None) in (2,3):
                
                fila=control.identify_row(evento.y)
                
                if fila and fila not in control.selection():control.selection_set(fila)
            
            control.focus_set()
            
            if not self.preparar(control):return
            
            x=getattr(evento,'x_root',control.winfo_rootx()+8)
            
            y=getattr(evento,'y_root',control.winfo_rooty()+8)
            
            if getattr(evento,'num',None) not in (2,3):x,y=control.winfo_rootx()+8,control.winfo_rooty()+8
            
            self.propietario=control
            
            self.enlace_propietario=control.bind('<Destroy>',self._al_destruir_propietario,add='+')
            
            # tk_popup mantiene el grab hasta Escape, clic exterior o selección
            # Liberarlo al retornar deja el menú visible, pero sin su gestión de eventos
            
            self.menu.tk_popup(x,y)
        
        except tk.TclError:
            # El propietario puede haberse cerrado mientras se abría el menú.

            self.ocultar()
            return
        
        return 'break'

    def _liberar_propietario(self):
        propietario,enlace=self.propietario,self.enlace_propietario
        self.propietario=None;self.enlace_propietario=None
        
        if propietario is not None and enlace:
            
            try:propietario.unbind('<Destroy>',enlace)
            
            except tk.TclError:pass

    def _al_ocultar(self,_evento):
        if not self.menu.winfo_ismapped():self._liberar_propietario()

    def _al_destruir_propietario(self,evento):
        if evento.widget is self.propietario:self.ocultar()

    def ocultar(self,_evento=None):
        """Usa el cierre de Tk para restaurar el foco y el grab previo de un modal"""
        try:
            
            if self.menu.winfo_ismapped():
                
                self.menu.tk.call('tk::MenuUnpost',self.menu)
        
        except tk.TclError:pass
        
        finally:self._liberar_propietario()
        
        return 'break'

    def ejecutar(self,accion):
        control=self.control
        
        self.ocultar()
        
        try:
            
            if self.cerrado or control is None or not control.winfo_exists() or not self.permisos().get(accion):return
            
            if accion=='copiar':
                
                texto=self.seleccion();self.raiz.clipboard_clear();self.raiz.clipboard_append(texto)
            
            elif accion=='seleccionar':
                
                tipo=self.tipo(control)
                
                if tipo=='texto':control.tag_add('sel','1.0','end-1c')
                
                elif tipo=='campo':control.selection_range(0,'end')
                
                elif tipo=='tabla':control.selection_set(control.get_children())
            
            else:
                
                if accion=='pegar':
                    
                    # Tk en Linux puede insertar sin sustituir la selección

                    if self.tipo(control)=='texto':
                        rangos=control.tag_ranges('sel')
                        if rangos:
                            control.mark_set('insert',rangos[0]);control.delete(*rangos)
                    
                    elif control.selection_present():
                        inicio=control.index('sel.first');fin=control.index('sel.last')
                        control.icursor(inicio);control.delete(inicio,fin)
                
                control.event_generate('<<Cut>>' if accion=='cortar' else '<<Paste>>')
        
        except tk.TclError:
            
            return  # Un control destruido no debe provocar un error durante el cierre

    def cerrar(self):
        if self.cerrado:return
        
        self.ocultar()
        self.cerrado=True;self.control=None
        
        for secuencia,identificador in self.enlaces:

            # Tkinter no ofrece unbind_all por identificador. Se retira solo la función, sin borrar asociaciones ajenas de la etiqueta all
            
            try:self.raiz._unbind(('bind','all',secuencia),identificador)
            
            except tk.TclError:pass
        
        try:self.menu.unpost();self.menu.destroy()
        
        except tk.TclError:pass
