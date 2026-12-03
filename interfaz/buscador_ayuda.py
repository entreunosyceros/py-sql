"""Controles de búsqueda de la ventana existente. NO SE CREA crea hilos ni temporizadores"""
import tkinter as tk
from tkinter import ttk
from aplicacion.nucleo.busqueda_ayuda import IndiceAyuda


class BuscadorAyuda:
    def __init__(self,ventana,marco,texto,contenido,inicio):
        self.ventana=ventana;self.texto=texto;self.inicio=inicio
        self.indice=IndiceAyuda(contenido);self.resultados=[];self.actual=-1
        self.consulta=tk.StringVar(ventana);self.estado=tk.StringVar(ventana,value='Escribe una palabra o una frase.')
        self.marco=ttk.Frame(marco);self.marco.pack(fill='x',before=texto,pady=(0,8))
        self.marco.columnconfigure(1,weight=1)
        ttk.Label(self.marco,text='Buscar en la ayuda:').grid(row=0,column=0,padx=(0,6))
        self.entrada=ttk.Entry(self.marco,textvariable=self.consulta)
        self.entrada.grid(row=0,column=1,sticky='ew')
        self.boton_buscar=ttk.Button(self.marco,text='Buscar',command=self.buscar)
        self.boton_buscar.grid(row=0,column=2,padx=4)
        self.boton_limpiar=ttk.Button(self.marco,text='Limpiar',command=self.limpiar)
        self.boton_limpiar.grid(row=0,column=3)
        self.selector=ttk.Combobox(self.marco,state='disabled')
        self.selector.grid(row=1,column=0,columnspan=2,sticky='ew',pady=5)
        self.anterior=ttk.Button(self.marco,text='Anterior',command=lambda:self.mover(-1),state='disabled')
        self.anterior.grid(row=1,column=2,padx=4)
        self.siguiente=ttk.Button(self.marco,text='Siguiente',command=lambda:self.mover(1),state='disabled')
        self.siguiente.grid(row=1,column=3)
        ttk.Label(self.marco,textvariable=self.estado).grid(row=2,column=0,columnspan=3,sticky='w')
        self.boton_seccion=ttk.Button(self.marco,text='Ver sección',command=self.ver_seccion,state='disabled')
        self.boton_seccion.grid(row=2,column=3)
        texto.tag_configure('coincidencia_ayuda',background='#fff0a6',foreground='#111111')
        texto.tag_configure('actual_ayuda',background='#ffc16e',foreground='#111111')
        self.entrada.bind('<Return>',self.buscar)
        self.selector.bind('<<ComboboxSelected>>',lambda _e:self.seleccionar(self.selector.current()))
        ventana.bind('<Control-f>',self.enfocar)
        ventana.bind('<Control-F>',self.enfocar)
        ventana.bind('<Escape>',self.escape)

    def posicion(self,desplazamiento):
        return self.texto.index(f'{self.inicio}+{desplazamiento}c')

    def enfocar(self,_evento=None):
        self.entrada.focus_set();self.entrada.selection_range(0,'end');return 'break'

    def buscar(self,_evento=None):
        self.limpiar(mantener_consulta=True)
        consulta=self.consulta.get().strip()
        
        if not consulta:return 'break'
        
        self.resultados=self.indice.buscar(consulta)
        
        if not self.resultados:
            self.estado.set('No se han encontrado coincidencias. Prueba otra palabra o frase.');return 'break'
        
        self.selector.configure(state='readonly',values=[r.seccion+' — '+r.fragmento for r in self.resultados])
        
        for resultado in self.resultados:
            self.texto.tag_add('coincidencia_ayuda',self.posicion(resultado.inicio),self.posicion(resultado.fin))
        
        for boton in (self.anterior,self.siguiente,self.boton_seccion):boton.configure(state='normal')
        
        self.seleccionar(0);return 'break'

    def seleccionar(self,numero):
        if not self.resultados:return
        
        self.actual=numero%len(self.resultados);resultado=self.resultados[self.actual]
        self.selector.current(self.actual)
        self.texto.tag_remove('actual_ayuda','1.0','end')
        inicio=self.posicion(resultado.inicio)
        self.texto.tag_add('actual_ayuda',inicio,self.posicion(resultado.fin))
        self.texto.tag_raise('actual_ayuda');self.texto.see(inicio);self.texto.mark_set('insert',inicio)
        self.estado.set(f'{self.actual+1} de {len(self.resultados)} coincidencias. Sección: {resultado.seccion}')

    def mover(self,paso):self.seleccionar(self.actual+paso)

    def ver_seccion(self):
        if self.actual<0:return
        
        inicio=self.posicion(self.resultados[self.actual].inicio_seccion)
        self.texto.yview(inicio);self.texto.mark_set('insert',inicio)

    def limpiar(self,mantener_consulta=False):
        if not mantener_consulta:self.consulta.set('')
        
        self.resultados=[];self.actual=-1
        
        for etiqueta in ('coincidencia_ayuda','actual_ayuda'):self.texto.tag_remove(etiqueta,'1.0','end')
        
        self.selector.configure(state='disabled',values=());self.selector.set('')
        
        for boton in (self.anterior,self.siguiente,self.boton_seccion):boton.configure(state='disabled')
        
        self.estado.set('Escribe una palabra o una frase.')

    def escape(self,_evento=None):
        if self.consulta.get() or self.resultados:self.limpiar();self.enfocar()
        else:self.ventana.destroy()
        
        return 'break'
