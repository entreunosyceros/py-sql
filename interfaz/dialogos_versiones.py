"""Modales sin efectos remotos-. seleccionar no equivale a confirmar reciclado"""
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
from copy import deepcopy
from aplicacion.nucleo.rango_versiones import ordenar_versiones, seleccionar_rango, resumen_seleccion
from aplicacion.nucleo.modelos import bytes_a_mb
from aplicacion.utilidades.formato import formatear_tamano
from aplicacion.utilidades.fechas import formatear_fecha_modificacion


def tamano_visible(valor):
    return formatear_tamano(bytes_a_mb(valor)) if valor is not None else ''


def texto_confirmacion(entrada):
    """La confirmación describe exactamente los IDs que autorizará el usuario"""
    estado = entrada['EstadoActual']
    resumen = resumen_seleccion(entrada)
    rango = entrada.get('Rango', ['Primera anterior', 'Última anterior'])
    
    return (f"Archivo: {estado['Nombre']}\nRuta: {entrada['Ruta']}\n"
            f"Rango inclusivo: {rango[0]} a {rango[1]}\n"
            f"Versiones totales existentes: {estado['NumVersiones']}\n"
            f"Versiones que se enviarán a la papelera: {resumen['seleccionadas']}\n"
            f"Versiones que se conservarán: {resumen['conservadas']}\n"
            f"Espacio potencialmente recuperable: {tamano_visible(resumen['recuperable'])} MB\n"
            f"Historial completo estimado después: {tamano_visible(resumen['historial_posterior'])} MB\n"
            f"Diferencia Total estimada después: {tamano_visible(resumen['diferencia_posterior'])} MB\n"
            f"IDs exactos: {', '.join(str(v['VersionId']) for v in entrada['Versiones'])}\n\n"
            'La versión actual y las versiones situadas fuera del rango permanecerán intactas.\n'
            'La liberación efectiva depende de la retención y de la papelera de SharePoint.\n'
            'Cancelar el procesamiento no restaura versiones ya recicladas.')


class ConfirmacionReciclado(tk.Toplevel):
    """Solo el clic explícito en Confirmar autoriza. Enter no confirma"""
    def __init__(self, padre, texto):
        super().__init__(padre)
        self.resultado = False
        self.title('Confirmar reciclado de versiones')
        self.transient(padre)
        self.geometry('740x540')
        contenido = ScrolledText(self, wrap='word', padx=12, pady=12, font=('TkDefaultFont', 11))
        contenido.pack(fill='both', expand=True)
        contenido.insert('1.0', texto)
        contenido.configure(state='disabled')
        botones = ttk.Frame(self, padding=12)
        botones.pack(fill='x')
        self.boton_cancelar = ttk.Button(botones, text='Cancelar', command=self.cancelar)
        self.boton_cancelar.pack(side='right', padx=8)
        self.boton_confirmar = ttk.Button(botones, text='Confirmar reciclado', command=self.confirmar)
        self.boton_confirmar.pack(side='right')
        self.bind('<Escape>', lambda evento: self.cancelar())
        self.bind('<Return>', lambda evento: 'break')
        self.bind('<KP_Enter>', lambda evento: 'break')
        self.protocol('WM_DELETE_WINDOW', self.cancelar)
        self.wait_visibility()
        self.grab_set()
        self.focus_force()
        self.boton_cancelar.focus_set()

    def cancelar(self):
        self.resultado = False
        self.destroy()

    def confirmar(self):
        self.resultado = True
        self.destroy()


def confirmar_reciclado(padre, entradas):
    try:
        
        dialogo = ConfirmacionReciclado(padre, '\n\n'.join(texto_confirmacion(e) for e in entradas))
        padre.wait_window(dialogo)
        return dialogo.resultado is True
    
    except tk.TclError:
        
        if getattr(padre, '_cerrando_papelera', False):
            
            return False  # El cierre antes de mapear el modal también cancela
        
        raise


class SelectorRango(tk.Toplevel):
    """Vista previa local de un historial vivo no ejecuta comandos PowerShell"""
    def __init__(self, padre, entrada):
        super().__init__(padre)
        self.entrada = deepcopy(entrada)
        self.resultado = None
        self.title('Seleccionar rango de versiones anteriores')
        self.transient(padre)
        self.geometry('820x650')
        self.protocol('WM_DELETE_WINDOW', self.destroy)
        self.bind('<Escape>', lambda evento: self.destroy())
        estado = entrada['EstadoActual']
        cabecera = (f"Archivo: {estado['Nombre']}\nRuta: {entrada['Ruta']}\n"
                    f"Versiones totales: {estado['NumVersiones']} · Anteriores: {estado['NumVersionesAnteriores']} · "
                    f"Actual: {estado.get('VersionActual') or 'Desconocida'}\n"
                    f"Actual: {tamano_visible(estado['TamanoActualBytes'])} MB · "
                    f"Historial completo: {tamano_visible(estado['TamanoVersionesBytes'])} MB · "
                    f"Diferencia Total: {tamano_visible(estado['TamanoAnterioresBytes'])} MB")
        
        ttk.Label(self, text=cabecera, wraplength=780, padding=12).pack(fill='x')
        limites = ttk.Frame(self, padding=12)
        limites.pack(fill='x')
        etiquetas = [v['Etiqueta'] for v in ordenar_versiones(entrada['Versiones'])]
        self.desde = tk.StringVar(self)
        self.hasta = tk.StringVar(self)
        
        for titulo, variable in (('Desde la versión', self.desde), ('Hasta la versión', self.hasta)):
            ttk.Label(limites, text=titulo).pack(side='left', padx=6)
            selector = ttk.Combobox(limites, textvariable=variable, values=etiquetas, state='readonly', width=16)
            selector.pack(side='left')
            variable.trace_add('write', self.actualizar)
        
        self.boton_seleccionar_todas = ttk.Button(self, text='Seleccionar todas las versiones anteriores',command=self.seleccionar_todas, state='normal' if etiquetas else 'disabled')
        self.boton_seleccionar_todas.pack(anchor='w', padx=18, pady=(0, 6))
        vista_previa = ttk.Frame(self, padding=(12, 0))
        vista_previa.pack(fill='both', expand=True)
        self.tabla = ttk.Treeview(vista_previa, columns=('Etiqueta','Fecha','Tamano','Autor'), show='headings')
        
        for columna in self.tabla['columns']:
            self.tabla.heading(columna, text={'Tamano':'Tamaño (MB)'}.get(columna,columna))
            self.tabla.column(columna, width=160, stretch=True)
        
        barra = ttk.Scrollbar(vista_previa, orient='vertical', command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=barra.set)
        barra.pack(side='right', fill='y')
        self.tabla.pack(fill='both', expand=True)
        self.resumen = tk.StringVar(self)
        ttk.Label(self, textvariable=self.resumen, wraplength=780, padding=12).pack(fill='x')
        botones = ttk.Frame(self, padding=12)
        botones.pack(fill='x')
        ttk.Button(botones, text='Cancelar', command=self.destroy).pack(side='right')
        self.continuar = ttk.Button(botones, text='Revisar confirmación...', command=self.aceptar, state='disabled')
        self.continuar.pack(side='right', padx=8)
        self.actualizar()
        self.wait_visibility()
        self.grab_set()
        self.focus_force()

    def seleccionar_todas(self):
        """Acota el rango complrto solo actualiza la vista previa, sin confirmar"""
        versiones = ordenar_versiones(self.entrada['Versiones'])
        
        if versiones:
            
            self.desde.set(versiones[0]['Etiqueta'])
            self.hasta.set(versiones[-1]['Etiqueta'])

    def actualizar(self, *argumentos):
        
        if not hasattr(self, 'tabla'):
            
            return
        
        self.tabla.delete(*self.tabla.get_children())
        self.seleccion = None
        self.continuar.configure(state='disabled')
        
        try:
            seleccion = seleccionar_rango(self.entrada, self.desde.get(), self.hasta.get())
            resumen = resumen_seleccion(seleccion)
        
        except ValueError as error:
            
            self.resumen.set(str(error))
            return
        
        for version in seleccion['Versiones']:
            
            self.tabla.insert('', 'end', values=(version['Etiqueta'], formatear_fecha_modificacion(version.get('Fecha')),
                tamano_visible(version.get('Bytes')), version.get('Autor') or ''))
        
        self.resumen.set(f"Seleccionadas: {resumen['seleccionadas']} · Conservadas: {resumen['conservadas']}\n"
            f"Suma / espacio potencialmente recuperable: {tamano_visible(resumen['recuperable'])} MB\n"
            f"Historial posterior: {tamano_visible(resumen['historial_posterior'])} MB · "
            f"Diferencia Total posterior: {tamano_visible(resumen['diferencia_posterior'])} MB")
        
        self.seleccion = seleccion
        self.continuar.configure(state='normal')

    def aceptar(self):
        self.actualizar()
        
        if self.seleccion is not None:
            self.resultado = deepcopy(self.seleccion)
            self.destroy()


def seleccionar_versiones(padre, entrada):
    try:
        
        dialogo = SelectorRango(padre, entrada)
        padre.wait_window(dialogo)
        
        return dialogo.resultado
    
    except tk.TclError:
        
        if getattr(padre, '_cerrando_papelera', False):
            
            return None
        
        raise
