"""Diagnóstico informativo de solo lectura.

Se inspecciona exclusivamente la cabecera del contexto SharePoint existente en memoria. Get-PnPAccessToken admite SharePoint, pero puede adquirir otro token;
no se invoca para evitar nuevos ámbitos, consentimiento o autenticación
"""
from aplicacion.servicios.diagnostico_papelera import ocultar_secretos

PERMISOS = {
    'ViewListItems': 'Consultar archivos y elementos', 'OpenItems': 'Abrir archivos',
    'ViewVersions': 'Consultar versiones anteriores', 'AddListItems': 'Crear archivos',
    'EditListItems': 'Modificar archivos', 'DeleteListItems': 'Eliminar o reciclar archivos',
    'DeleteVersions': 'Eliminar o reciclar versiones anteriores', 'ManageLists': 'Administrar bibliotecas',
    'ManagePermissions': 'Administrar permisos', 'ManageWeb': 'Administrar el sitio',
}
ESTADOS = ('Concedido','Denegado','No comprobado','No disponible','Error durante la comprobación')
LIMITACIONES = (
    'Evaluación orientativa y de solo lectura. No se ha intentado crear, modificar, reciclar ni restaurar nada. '
    'La disponibilidad de CSOM, los permisos efectivos y los ámbitos del token son comprobaciones distintas. '
    'Los resultados favorables no garantizan la autorización del servidor. La retención y otras restricciones '
    'administrativas pueden impedir operaciones. La URL de una papelera no demuestra acceso a ella. '
    'El informe no describe la configuración completa de Entra ID. Aplique el principio de mínimo privilegio.'
)


def evaluar_operaciones(datos):
    """Explica evidencias sin convertir errores o ausencias en denegaciones."""
    ambitos=datos.get('Ambitos',{})
    archivo=ambitos.get('Archivo',{})
    recurso=archivo if archivo.get('Estado')!='No comprobado' and archivo else ambitos.get('Biblioteca',{})
    token=datos.get('Token',{})
    alcances=token.get('Ambitos',[])
    escritura=bool(set(alcances)&{'AllSites.Write','AllSites.Manage','AllSites.FullControl'})
    operaciones=[]
    
    for titulo,permiso in (
        ('Consultar bibliotecas','ViewListItems'),('Consultar archivos','ViewListItems'),
        ('Consultar historiales','ViewVersions'),('Crear archivos','AddListItems'),
        ('Modificar archivos','EditListItems'),('Reciclar archivos completos','DeleteListItems'),
        ('Reciclar versiones anteriores','DeleteVersions')):
        objetivo=ambitos.get('Sitio',{}) if titulo=='Consultar bibliotecas' else (
            ambitos.get('Biblioteca',{}) if titulo=='Crear archivos' else recurso)
        estado=objetivo.get('Permisos',{}).get(permiso,objetivo.get('Estado','No comprobado'))
        evidencias=[f'{permiso}: {estado}']
        
        if titulo=='Reciclar versiones anteriores':
            soporte=datos.get('Soporte',{}).get('Estado','No comprobado')
            evidencias.append('RecycleByID(Int32): '+soporte)
            
            if soporte=='No disponible':estado='No disponible'
        
        if titulo.startswith(('Crear','Modificar','Reciclar')):
            
            if token.get('Estado')=='Concedido':
                
                evidencias.append('Ámbitos de escritura identificados' if escritura else 'No se identificaron ámbitos AllSites de escritura suficientes; revisar con Entra ID')
            
            else:evidencias.append('No se han podido comprobar los permisos delegados')
        
        operaciones.append((titulo,estado,'; '.join(evidencias)+'; autorización real del servidor: No comprobado'))
    
    operaciones.append(('Acceder a las papeleras de reciclaje','No comprobado',
                        'No se han abierto las papeleras ni verificado el acceso. El segundo nivel puede requerir administración de la colección.'))
    return operaciones


def generar_informe(datos):
    """Informe TXT con campos permitidos"""
    lineas=['DIAGNÓSTICO DE PERMISOS DE SHAREPOINT','', 'INFORMACIÓN DE LA CONEXIÓN']
    conexion=datos.get('Conexion',{})
    
    for clave in ('Identidad','Sitio','RaizColeccion','Biblioteca','Archivo','ClientId','TenantId','Autenticacion','PowerShell','PnP','Fecha'):
        
        lineas.append(f'{clave}: {conexion.get(clave) or "No disponible"}')
    
    lineas.append('La cuenta y los permisos de la aplicación pueden diferir de los utilizados en el navegador.')
    lineas.append('Administrador de la colección: '+datos.get('Administrador','No comprobado'))
    
    for nombre in ('Sitio','Biblioteca','Archivo'):
        
        ambito=datos.get('Ambitos',{}).get(nombre,{})
        estado=ambito.get('Estado','No comprobado')
        lineas.extend(['',f'PERMISOS EFECTIVOS DEL {nombre.upper()}: '+('Comprobación completada; ver permisos individuales' if estado=='Concedido' else estado)])
        
        for permiso,descripcion in PERMISOS.items():
            
            lineas.append(f'{permiso} — {descripcion}: '+ambito.get('Permisos',{}).get(permiso,ambito.get('Estado','No comprobado')))
        
        if ambito.get('Error'):lineas.append('Error: '+str(ambito['Error']))
    
    token=datos.get('Token',{})
    lineas.extend(['','PERMISOS DELEGADOS DEL TOKEN DE SHAREPOINT',token.get('Estado','No disponible')])
    alcances=[a for a in token.get('Ambitos',[]) if isinstance(a,str) and len(a)<150 and all(c.isalnum() or c in '._-' for c in a)]
    lineas.append('Ámbitos identificados: '+(', '.join(alcances) or 'No se han podido comprobar los permisos delegados'))
    lineas.append('Son ámbitos del token actual; no son un inventario del registro de Entra ID.')
    lineas.extend(['','COMPATIBILIDAD DE LAS OPERACIONES DE RECICLADO'])
    soporte=datos.get('Soporte',{})
    
    for clave in ('Estado','Tipo','Ensamblado','Version','Firma','DeteccionPowerShell','Error'):
        
        if clave in soporte:lineas.append(f'{clave}: {soporte[clave]}')
    
    lineas.extend(['','DIAGNÓSTICO Y RECOMENDACIONES'])
    
    for titulo,estado,evidencia in evaluar_operaciones(datos):
        
        indicador={'Concedido':'[+]','Denegado':'[-]','No disponible':'[!]','Error durante la comprobación':'[!]'}.get(estado,'[?]')
        lineas.append(f'{indicador} {titulo}: {estado}. {evidencia}')
    
    for nombre,ambito in datos.get('Ambitos',{}).items():
        
        for permiso in ('DeleteListItems','DeleteVersions'):
            
            if ambito.get('Permisos',{}).get(permiso)=='Denegado':
                
                lineas.append(f'El usuario no dispone de {permiso} en {nombre}. Consulte al administrador del recurso.')
    
    if token.get('Estado')!='Concedido':lineas.append('No ha sido posible comprobar los permisos delegados. Consulte al administrador de Entra ID.')
    
    if datos.get('Error'):lineas.append('Error general: '+str(datos['Error']))
    
    if datos.get('Token',{}).get('Estado')=='Concedido' and set(alcances)&{'AllSites.Write','AllSites.Manage','AllSites.FullControl'} and not any(a.get('Estado')=='Error durante la comprobación' or 'Denegado' in a.get('Permisos',{}).values() for a in datos.get('Ambitos',{}).values()):
        lineas.append('No se han detectado restricciones en los permisos consultados. SharePoint podría rechazar la operación por otros motivos; revise retención y restricciones administrativas.')
    
    lineas.extend(['','LIMITACIONES',LIMITACIONES,
                   'No se han ejecutado pruebas destructivas. No se recomienda conceder control completo automáticamente.',
                   'Documentación: https://pnp.github.io/powershell/cmdlets/Get-PnPAccessToken.html',
                   'https://pnp.github.io/powershell/cmdlets/Get-PnPProperty.html',
                   'https://learn.microsoft.com/en-us/sharepoint/understanding-permission-levels'])
    
    return ocultar_secretos('\n'.join(lineas))


PS_DIAGNOSTICO_PERMISOS = r'''
function error_diagnostico_permisos($registro,[string]$fase,[string]$metodo) {
    establecer_fase_papelera $fase $metodo
    $null = registrar_error_papelera $registro
    $detalles = [System.Collections.Generic.List[string]]::new()
    $excepcion = $registro.Exception
    
    while ($null -ne $excepcion) {
        $detalle = "Tipo=$($excepcion.GetType().FullName); Mensaje=$(ocultar_secretos_papelera $excepcion.Message); HRESULT=0x$($excepcion.HResult.ToString('X8')); Fase=$fase; Metodo=$metodo"
        
        foreach($campo in @('ServerErrorCode','ServerErrorTypeName','ServerErrorValue','ServerErrorTraceCorrelationId','StatusCode')) {
            
            if ($null -ne $excepcion.PSObject.Properties[$campo]) { $detalle += "; ${campo}=$(ocultar_secretos_papelera $excepcion.$campo)" }
        
        }
        
        $detalle += "; Posicion=$(ocultar_secretos_papelera $registro.InvocationInfo.PositionMessage)"
        $detalles.Add($detalle); $excepcion = $excepcion.InnerException
    }
    
    return ($detalles -join "`n")
}

function consultar_permisos_diagnostico($objeto,[string]$ambito) {
    comprobar_cancelacion_sesion
    
    try {
        # fuerza una consulta actual, aunque el contexto ya tenga la propiedad
        $objeto.Retrieve('EffectiveBasePermissions')
        $contexto.ExecuteQuery()
        comprobar_cancelacion_sesion
        $null = Get-PnPProperty -ClientObject $objeto -Property EffectiveBasePermissions -Connection $connection -ErrorAction Stop
        $permisos = $objeto.EffectiveBasePermissions
        
        if ($permisos -isnot [Microsoft.SharePoint.Client.BasePermissions] -or -not $objeto.IsPropertyAvailable('EffectiveBasePermissions')) {
            return @{Estado='No disponible';Permisos=@{}}
        }
        
        $valores = @{}
        
        foreach($nombre in @('ViewListItems','OpenItems','ViewVersions','AddListItems','EditListItems','DeleteListItems','DeleteVersions','ManageLists','ManagePermissions','ManageWeb')) {
            
            $tipo = [Microsoft.SharePoint.Client.PermissionKind]::$nombre
            $valores[$nombre] = if ($permisos.Has($tipo)) {'Concedido'} else {'Denegado'}
        
        }
        
        return @{Estado='Concedido';Permisos=$valores}
    
    } catch {
        
        if (es_cancelacion_lectura $_) { throw }
        
        $detalleError=error_diagnostico_permisos $_ "Permisos del $ambito" 'Retrieve / ExecuteQuery / Get-PnPProperty'
        
        comprobar_cancelacion_sesion
        
        return @{Estado='Error durante la comprobación';Permisos=@{};Error=$detalleError}
    }
}

function inspeccionar_token_diagnostico([string]$cabecera) {
    
    # Ningún valor sensible sale de esta función, tampoco en excepciones
    try {
        
        if ($cabecera -notmatch '^Bearer\s+(.+)$') { return }
        
        $token = $Matches[1]; $partes = $token.Split('.')
        
        if ($partes.Count -ne 3) { return }
        
        $contenido = $partes[1].Replace('-','+').Replace('_','/')
        $contenido = $contenido.PadRight($contenido.Length + ((4 - $contenido.Length % 4) % 4), '=')
        $claims = ConvertFrom-Json ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($contenido))) -ErrorAction Stop
        $audiencia = [string]$claims.aud
        $hostSitio = ([uri]$contexto.Url).Authority
        $principalSP = '00000003-0000-0ff1-ce00-000000000000'
        
        if ($audiencia -ne $principalSP -and $audiencia -ne "https://$hostSitio" -and $audiencia -ne "https://$hostSitio/" -and $audiencia -notlike "$principalSP/$hostSitio@*") { return }
        
        if ([string]::IsNullOrWhiteSpace([string]$claims.scp)) { return }
        
        $alcances = @(([string]$claims.scp).Split(' ',[StringSplitOptions]::RemoveEmptyEntries) | Where-Object {$_ -match '^[A-Za-z0-9_.-]{1,149}$'})
        $script:tokenDiagnostico = @{Estado='Concedido';Ambitos=$alcances}
        $tenantToken = [guid]::Empty
        
        if ([guid]::TryParse([string]$claims.tid,[ref]$tenantToken)) { $script:tenantDiagnostico = $tenantToken.ToString() }
    
    } catch { } finally { $cabecera=$null;$token=$null;$partes=$null;$contenido=$null;$claims=$null }
}

function ejecutar_diagnostico_permisos {
    comprobar_cancelacion_sesion
    
    $script:tokenDiagnostico = @{Estado='No disponible';Ambitos=@()}
    $script:tenantDiagnostico = ''
    $informe = @{Conexion=@{Identidad=$script:usuarioSesion;Sitio=[string]$contexto.Url;
        RaizColeccion='';Biblioteca=[string]$p.Library;Archivo=[string]$p.Path;ClientId=[string]$p.ClientId;
        TenantId='';Autenticacion=[string]$p.Authentication;PowerShell=$PSVersionTable.PSVersion.ToString();
        PnP=[string](Get-Module PnP.PowerShell | Select-Object -First 1 -ExpandProperty Version);Fecha=[DateTime]::UtcNow.ToString('o')};
        Ambitos=@{Sitio=@{Estado='No comprobado'};Biblioteca=@{Estado='No comprobado'};Archivo=@{Estado='No comprobado'}};
        Administrador='No comprobado';Soporte=@{Estado='No comprobado'}}
    
    # Observa la cabecera de una petición de lectura de ESTA sesión
    $observador = [System.EventHandler[Microsoft.SharePoint.Client.WebRequestEventArgs]]{
        param($emisor,$evento)
        try { inspeccionar_token_diagnostico ([string]$evento.WebRequestExecutor.RequestHeaders['Authorization']) } catch { }
    }
    
    try {
        $contexto.add_ExecutingWebRequest($observador)
        
        Write-Host 'Diagnóstico: comprobando sitio y usuario (solo lectura).'
        
        $informe.Ambitos.Sitio = consultar_permisos_diagnostico $contexto.Web 'sitio'
        
        try {
            
            comprobar_cancelacion_sesion
            

            $contexto.Web.CurrentUser.Retrieve('LoginName','IsSiteAdmin');$contexto.ExecuteQuery()
            
            comprobar_cancelacion_sesion
            
            if ($contexto.Web.CurrentUser.LoginName -ne $script:usuarioSesion) { throw 'La identidad de la sesión ha cambiado.' }
            
            $informe.Administrador = if ($contexto.Web.CurrentUser.IsSiteAdmin) {'Concedido'} else {'Denegado'}
        
        } catch { if (es_cancelacion_lectura $_) { throw }; $informe.Administrador='Error durante la comprobación';$informe.Error = error_diagnostico_permisos $_ 'Consultar usuario y administración' 'CurrentUser' }
        
        try {
            
            comprobar_cancelacion_sesion
            
            $coleccion = Get-PnPSite -Includes RootWeb -Connection $connection -ErrorAction Stop
            $informe.Conexion.RaizColeccion = [string](Get-PnPProperty -ClientObject $coleccion.RootWeb -Property Url -Connection $connection -ErrorAction Stop)
        
        } catch { if (es_cancelacion_lectura $_) { throw }; $informe.Error = ([string]$informe.Error + "`n" + (error_diagnostico_permisos $_ 'Consultar raíz de colección' 'Get-PnPSite.RootWeb')) }
        
        comprobar_cancelacion_sesion
        
        $lista = $null
        
        if ($p.Library) {
            
            Write-Host 'Diagnóstico: comprobando biblioteca seleccionada.'
            
            try {
                comprobar_cancelacion_sesion
                
                $lista = Get-PnPList -Identity $p.Library -Connection $connection -ErrorAction Stop
                $informe.Ambitos.Biblioteca = consultar_permisos_diagnostico $lista 'biblioteca'
            
            } catch { if (es_cancelacion_lectura $_) { throw }; $informe.Ambitos.Biblioteca=@{Estado='Error durante la comprobación';Error=(error_diagnostico_permisos $_ 'Localizar biblioteca' 'Get-PnPList')} }
        }
        
        comprobar_cancelacion_sesion
        
        if ($p.Path -and $null -ne $lista) {
            
            Write-Host 'Diagnóstico: comprobando exclusivamente el archivo seleccionado.'
            
            try {
                
                comprobar_cancelacion_sesion
                
                $archivo = $contexto.Web.GetFileByServerRelativePath([Microsoft.SharePoint.Client.ResourcePath]::FromDecodedUrl([string]$p.Path))
                $archivo.Retrieve('Exists','UniqueId');$contexto.Load($archivo);$contexto.ExecuteQuery()
                
                comprobar_cancelacion_sesion
                
                if (-not $archivo.Exists) { throw 'El archivo ya no existe.' }
                
                if ($p.FileId -and [string]$archivo.UniqueId -ne [string]$p.FileId) { throw 'La identidad del archivo no coincide con el inventario.' }
                
                $elemento = Get-PnPProperty -ClientObject $archivo -Property ListItemAllFields -Connection $connection -ErrorAction Stop
                $null = Get-PnPProperty -ClientObject $elemento -Property ParentList -Connection $connection -ErrorAction Stop
                $null = Get-PnPProperty -ClientObject $elemento.ParentList -Property Id -Connection $connection -ErrorAction Stop
                
                if ([string]$elemento.ParentList.Id -ne [string]$lista.Id) { throw 'El archivo no pertenece a la biblioteca seleccionada.' }
                
                $informe.Ambitos.Archivo = consultar_permisos_diagnostico $elemento 'archivo'
                
                try {
                
                $null = Get-PnPProperty -ClientObject $archivo -Property Versions -Connection $connection -ErrorAction Stop
                $coleccionVersiones = $archivo.Versions
                $soporta = obtener_soporte_reciclado $coleccionVersiones
                $tipo = $coleccionVersiones.GetType();$ensamblado=$tipo.Assembly.GetName()
                $informe.Soporte = @{Estado=if($soporta){'Concedido'}else{'No disponible'};Tipo=$tipo.FullName;
                    Ensamblado=$ensamblado.Name;Version=$ensamblado.Version.ToString();
                    Firma=(@($tipo.GetMethods() | Where-Object {$_.Name -eq 'RecycleByID'} | ForEach-Object {$_.ToString()}) -join '; ');
                    DeteccionPowerShell=($null -ne $coleccionVersiones.PSObject.Methods['RecycleByID'])}
                } catch { if (es_cancelacion_lectura $_) { throw }; $informe.Soporte=@{Estado='Error durante la comprobación';Error=(error_diagnostico_permisos $_ 'Comprobar soporte CSOM' 'FileVersionCollection / reflexión')} }
            
            } catch { if (es_cancelacion_lectura $_) { throw }; $informe.Ambitos.Archivo=@{Estado='Error durante la comprobación';Error=(error_diagnostico_permisos $_ 'Consultar archivo seleccionado' 'File / ListItemAllFields / Versions')} }
        }
    
    } finally {
        
        $contexto.remove_ExecutingWebRequest($observador)
        $informe.Token=$script:tokenDiagnostico;$informe.Conexion.TenantId=$script:tenantDiagnostico
        $script:tokenDiagnostico=$null;$script:tenantDiagnostico=$null
    
    }
    
    escribir_resultado_json -Datos @([pscustomobject]$informe)
}
'''
