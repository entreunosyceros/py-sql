"""Contexto y preferencias de apertura en navegador. separados del servicio de reciclado"""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from aplicacion.interfaz.ayudas_contextuales import AyudaContextual
from aplicacion.utilidades.papeleras import (NIVELES_PAPELERA,NOTA_PERMISOS_SEGUNDO_NIVEL,normalizar_sitio_papelera,resolver_papeleras,validar_direccion_papelera)


def preguntar_nivel_papelera(padre,opciones):
    """Elección modal Escape, X o Cancelar no abren el navegador"""
    ventana=tk.Toplevel(padre);ventana.title('Abrir papelera de reciclaje');ventana.transient(padre);ventana.resizable(False,False)
    resultado=[];marco=ttk.Frame(ventana,padding=12);marco.pack(fill='both',expand=True)
    ttk.Label(marco,text='Selecciona la papelera que quieres abrir:').pack(anchor='w')
    
    def cerrar(nivel=None):
        
        if nivel:resultado.append(nivel)
        
        ventana.grab_release();ventana.destroy()
    
    for nivel,titulo in (('primer_nivel','Primer nivel'),('segundo_nivel','Segundo nivel')):
        
        ttk.Button(marco,text=titulo,state='normal' if opciones[nivel]['url'] else 'disabled',command=lambda n=nivel:cerrar(n)).pack(fill='x',pady=(8,0))
    
    cancelar=ttk.Button(marco,text='Cancelar',command=cerrar);cancelar.pack(anchor='e',pady=(12,0))
    ventana.protocol('WM_DELETE_WINDOW',cerrar);ventana.bind('<Escape>',lambda _e:cerrar())
    ventana.grab_set();cancelar.focus_set()
    
    try:padre.wait_window(ventana)
    
    except tk.TclError:return None
    
    return resultado[0] if resultado else None


class EnlacesPapelera:
    """No ejecuta PowerShell ni realiza peticiones de red al resolver o configurar"""
    def _contexto_enlace_papelera(self):
        
        local=self.var_origen.get().startswith('Caché local')
        
        if local:
            
            contexto=(self._contexto_resultados if self._origen_resultados=='cache' else self._contexto_cache) or {}
            sitio=contexto.get('site_url','')
            
            if not sitio:raise ValueError('El inventario no indica su sitio de procedencia. Completa la procedencia desde el gestor de cachés.')
            
            sitio=normalizar_sitio_papelera(sitio)
            raiz=self._raiz_coleccion_papelera if self._conexion_comprobada() and self._sitio_papelera_efectivo.casefold()==sitio.casefold() else ''
            
            return sitio,raiz,'sitio de procedencia del inventario; no autenticado por el CSV'
        
        if not self._conexion_comprobada() or not self._contexto_remoto_resultados_valido() or not self._sitio_papelera_efectivo:
            
            raise ValueError('No hay un contexto remoto verificado apropiado para abrir esta papelera.')
        
        return self._sitio_papelera_efectivo,self._raiz_coleccion_papelera,'sitio de la conexión verificada'

    def _resolver_enlaces_papelera(self):
        
        sitio,raiz,origen=self._contexto_enlace_papelera()
        
        return resolver_papeleras(sitio,raiz,self._preferencias_papeleras),sitio,origen

    def _estado_enlace_papelera(self):
        """Resultado y ayuda del botón, sin confundir URL con acceso concedido"""
        try:
            opciones,sitio,origen=self._resolver_enlaces_papelera()
            predeterminada=self.var_papelera_predeterminada.get()
            
            if predeterminada not in NIVELES_PAPELERA:raise ValueError('Selecciona una papelera predeterminada válida en Preferencias.')
            
            niveles=('primer_nivel','segundo_nivel') if predeterminada=='Preguntar cada vez' else ('segundo_nivel',) if predeterminada=='Segundo nivel' else ('primer_nivel',)
            disponible=any(opciones[n]['url'] for n in niveles)
            texto=f'{origen}: {sitio}\n'+'\n'.join(f"{titulo}: {opciones[nivel]['url'] or 'raíz de colección desconocida'} ({opciones[nivel]['origen']})." for nivel,titulo in (('primer_nivel','Primer nivel'),('segundo_nivel','Segundo nivel')))
            
            return disponible,texto+'\n'+NOTA_PERMISOS_SEGUNDO_NIVEL
        
        except ValueError as exc:return False,str(exc)

    def _crear_preferencias_papelera(self,ventana,padre):
        """Borrador de ambos niveles, asociado al sitio y colección del contexto actual"""
        seccion=ttk.LabelFrame(padre,text='Papelera de reciclaje de SharePoint',style='Seccion.TLabelframe',padding=10)
        seccion.pack(fill='both',expand=True)
        
        try:
            
            sitio,raiz,origen=self._contexto_enlace_papelera()
            opciones=resolver_papeleras(sitio,raiz,self._preferencias_papeleras)
        
        except ValueError:
            sitio=raiz='';origen='Sin sitio conocido. Conecta a SharePoint o selecciona un inventario con procedencia.'
            opciones={n:{'modo':'automatico','url':'','base':''} for n in ('primer_nivel','segundo_nivel')}
        
        ventana.contexto_papeleras=(sitio,raiz)
        ventana.papeleras={}
        ventana.trazas_papeleras=[]
        
        def liberar_trazas(evento):
            
            if evento.widget is not ventana:return
            
            for variable,identificador in ventana.trazas_papeleras:
                
                try:variable.trace_remove('write',identificador)
                except tk.TclError:pass
            
            ventana.trazas_papeleras.clear()
        
        ventana.bind('<Destroy>',liberar_trazas,add='+')
        ttk.Label(seccion,text=origen+('\n'+sitio if sitio else ''),wraplength=540).pack(fill='x',pady=(0,8))
        
        for nivel,titulo in (('primer_nivel','Primer nivel'),('segundo_nivel','Segundo nivel')):
            grupo=ttk.Frame(seccion);grupo.pack(fill='x',pady=(0,8));grupo.columnconfigure(0,weight=1)
            ttk.Label(grupo,text=titulo,font=self.fuente_cabecera_seccion).grid(row=0,column=0,sticky='w')
            modo=tk.StringVar(ventana,value=opciones[nivel]['modo']);url=tk.StringVar(ventana,value=opciones[nivel]['url'])
            controles=ttk.Frame(grupo);controles.grid(row=1,column=0,sticky='w')
            entrada=ttk.Entry(grupo,textvariable=url,width=70);entrada.grid(row=2,column=0,sticky='ew',pady=(3,0))
            entrada.ayuda_contextual=AyudaContextual(entrada,'Dirección HTTPS de este nivel. Automática: ruta estándar construida, sin comprobar acceso. Manual: solo se aplica a este sitio o colección. No concede permisos.')
            base=opciones[nivel]['base'];automatica=resolver_papeleras(sitio,raiz,{})[nivel]['url'] if sitio else ''
            
            def actualizar(*_args,m=modo,u=url,e=entrada,b=base,a=automatica):
                
                e.configure(state='normal' if b and m.get()=='manual' else 'readonly')
                
                if m.get()=='automatico':u.set(a)
            
            for valor,texto in (('automatico','Detectar automáticamente la URL'),('manual','Configurar la URL manualmente')):
                ttk.Radiobutton(controles,text=texto,variable=modo,value=valor,state='normal' if base else 'disabled').pack(side='left',padx=(0,10))
            
            ventana.trazas_papeleras.append((modo,modo.trace_add('write',actualizar)));actualizar()
            ventana.papeleras[nivel]={'modo':modo,'url':url,'entrada':entrada,'base':base}
        
        def restaurar():
            
            for opcion in ventana.papeleras.values():opcion['modo'].set('automatico')
        
        ventana.restaurar_papeleras=ttk.Button(seccion,text='Restaurar detección automática',command=restaurar)
        ventana.restaurar_papeleras.pack(anchor='w',pady=(0,8))
        fila=ttk.Frame(seccion);fila.pack(fill='x')
        ttk.Label(fila,text='Papelera que se abrirá por defecto:').pack(side='left',padx=(0,6))
        ventana.predeterminada_papelera=tk.StringVar(ventana,value=self.var_papelera_predeterminada.get())
        ttk.Combobox(fila,textvariable=ventana.predeterminada_papelera,values=NIVELES_PAPELERA,state='readonly',width=20).pack(side='left')
        ttk.Label(seccion,text='En modo automático, la aplicación adapta la dirección de la papelera al sitio de SharePoint conectado. Si la dirección detectada no es correcta, puede configurarla manualmente',wraplength=540).pack(fill='x',pady=(10,6))
        ttk.Label(seccion,text=NOTA_PERMISOS_SEGUNDO_NIVEL,wraplength=540).pack(fill='x')
        
        if not raiz:ttk.Label(seccion,text='Raíz de colección desconocida: el segundo nivel no se deduce del CSV. Comprueba una conexión al sitio para identificarla.',wraplength=540).pack(fill='x',pady=(6,0))

    def _validar_borrador_papeleras(self,ventana):
        
        try:sitio,raiz,_=self._contexto_enlace_papelera()
        
        except ValueError:sitio=raiz=''
        
        if ventana.contexto_papeleras!=(sitio,raiz):raise ValueError('El contexto cambió. Cierra y abre de nuevo las preferencias.')
        
        predeterminada=ventana.predeterminada_papelera.get()
        
        if predeterminada not in NIVELES_PAPELERA:raise ValueError('Selecciona un nivel de papelera válido.')
        
        configuracion=deepcopy(self._preferencias_papeleras)
        
        for nivel,opcion in ventana.papeleras.items():
            base=opcion['base']
            
            if not base:continue
            
            modo=opcion['modo'].get()
            
            if modo not in ('automatico','manual'):raise ValueError('Selecciona un modo de dirección válido.')
            
            url=validar_direccion_papelera(opcion['url'].get(),base) if modo=='manual' else ''
            configuracion[nivel][base.casefold()]={'modo':modo,'url':url}
        
        return configuracion,predeterminada
