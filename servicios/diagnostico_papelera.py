"""Diagnóstico y comprobaciones PowerShell de papelera; nunca imprime conexiones.

Los detalles reales se obtienen en el equipo que ejecuta CSOM. Este módulo no supone que una colección, un permiso o una versión estén disponibles.
"""

PS_DIAGNOSTICO_PAPELERA = r'''
$script:fasePapelera = 'Inicio'
$script:metodoPapelera = 'Inicializar'

function ocultar_secretos_papelera([object]$valor) {
    $texto = [string]$valor
    $texto = [regex]::Replace($texto, '(?i)\bBearer\s+[^\s"'';,]+', 'Bearer [OCULTO]')
    $texto = [regex]::Replace($texto, '\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', '[TOKEN OCULTO]')
    $texto = [regex]::Replace($texto, '(?i)((?:access_token|refresh_token|id_token|client_secret|password|passwd|authorization|cookie|set-cookie)["'']?\s*[=:]\s*)(?:"[^"]*"|''[^'']*''|[^\s;&]+)', '$1[OCULTO]')
    $texto = [regex]::Replace($texto, '(?im)\b(?:set-cookie|cookie|authorization)["'']?\s*[:=]\s*[^\r\n]*', '[CABECERA OCULTA]')
    $texto = [regex]::Replace($texto, '(?i)(https?://)[^/\s:@]+:[^/\s@]+@', '$1[CREDENCIALES OCULTAS]@')
    return $texto
}

function establecer_fase_papelera([string]$fase,[string]$metodo) {
    $script:fasePapelera = $fase
    $script:metodoPapelera = $metodo
    
    Write-Host "Papelera · fase: $fase · método: $metodo"
}

function consultar_contexto_papelera([string]$fase,[string]$metodo) {
    establecer_fase_papelera $fase $metodo

    try { $contexto.ExecuteQuery() }

    catch {
        $script:sesionContextoIncierto = $true
        $_.Exception.Data['FasePapelera'] = $fase
        $_.Exception.Data['MetodoPapelera'] = $metodo
        throw
    }
}

function registrar_error_papelera($registro) {
    # No volcar $p, el objeto de conexión, cabeceras HTTP ni cuerpos de respuestas
    $pendientes = [System.Collections.Generic.Queue[System.Exception]]::new()
    $vistas = [System.Collections.Generic.HashSet[System.Exception]]::new()
    $pendientes.Enqueue($registro.Exception)
    
    while ($pendientes.Count) {
        
        $excepcion = $pendientes.Dequeue()
        
        if (-not $vistas.Add($excepcion)) { continue }
        
        if ($excepcion.GetType().FullName -match 'MsalUiRequired|MsalInteractionRequired' -or
            $excepcion.Message -match 'interaction_required|login_required|AADSTS50076|AADSTS50079') { $script:sesionAutenticacionCaducada = $true }
        
        try {
            
            if (($null -ne $excepcion.PSObject.Properties['StatusCode'] -and [int]$excepcion.StatusCode -eq 401) -or
                ($null -ne $excepcion.PSObject.Properties['Response'] -and $null -ne $excepcion.Response -and [int]$excepcion.Response.StatusCode -eq 401)) { $script:sesionAutenticacionCaducada = $true }
        
        } catch { }
        
        $fase = $script:fasePapelera; $metodo = $script:metodoPapelera
        
        if ($excepcion.Data.Contains('FasePapelera')) { $fase = $excepcion.Data['FasePapelera'] }
        
        if ($excepcion.Data.Contains('MetodoPapelera')) { $metodo = $excepcion.Data['MetodoPapelera'] }
        
        $detalle = [ordered]@{Tipo=$excepcion.GetType().FullName;
            Mensaje=(ocultar_secretos_papelera $excepcion.Message);Fase=$fase;Metodo=$metodo;
            Posicion=(ocultar_secretos_papelera $registro.InvocationInfo.PositionMessage);
            Pila=(ocultar_secretos_papelera $registro.ScriptStackTrace)}
        
        foreach($nombre in @('ServerErrorCode','ServerErrorTypeName','ServerErrorValue','ServerErrorTraceCorrelationId','StatusCode')) {
            try {
                
                $propiedad = $excepcion.PSObject.Properties[$nombre]
                
                if ($null -ne $propiedad -and $null -ne $propiedad.Value) { $detalle[$nombre] = ocultar_secretos_papelera $propiedad.Value }
            
            } catch { } # Una propiedad de diagnóstico no puede ocultar el error original
        }
        
        try {
            if ($null -ne $excepcion.PSObject.Properties['Response'] -and $null -ne $excepcion.Response -and $null -ne $excepcion.Response.StatusCode) {
                
                $detalle['CodigoHTTP'] = [int]$excepcion.Response.StatusCode
            
            } elseif ($null -ne $excepcion.PSObject.Properties['StatusCode'] -and $null -ne $excepcion.StatusCode) {
                
                $detalle['CodigoHTTP'] = [int]$excepcion.StatusCode
            }
        
        } catch { }
        
        Write-Host ('Diagnóstico papelera: ' + (ConvertTo-Json -InputObject $detalle -Compress -Depth 4))
        
        if ($null -ne $excepcion.InnerException) { $pendientes.Enqueue($excepcion.InnerException) }
        
        if ($excepcion -is [System.AggregateException]) {
            
            foreach($interna in $excepcion.InnerExceptions) { $pendientes.Enqueue($interna) }
        
        }
    }
    return (ocultar_secretos_papelera $registro.Exception.Message)

}

function comprobar_capacidad_papelera($estado,[string]$operacion,$anterior=$null) {
    
    establecer_fase_papelera 'Validar permisos y soporte' 'EffectiveBasePermissions.Has / reflexión CSOM'
    
    if ($estado.EstadoPermisos -ne 'verificados') {
        
        throw 'Permisos desconocidos: no se obtuvo una propiedad EffectiveBasePermissions válida. No se autoriza el reciclado.'
    
    }
    
    $campo = if ($operacion -eq 'archivo') { 'PuedeArchivo' } else { 'PuedeVersiones' }
    $valor = $estado.$campo
    
    if ($valor -isnot [bool]) { throw 'Permisos desconocidos: el resultado del permiso no es booleano.' }
    
    if (-not $valor) {
        
        if ($null -ne $anterior -and $anterior.$campo -is [bool] -and $anterior.$campo) {
            
            throw "Permisos insuficientes: cambio real de $campo (antes True; ahora False). No se autoriza continuar."
        
        }
        
        throw "Permisos insuficientes: $campo=False en la conexión actual. Los permisos del navegador pueden ser distintos."
    }
    
    if ($operacion -ne 'archivo' -and $estado.SoportaVersiones -ne $true) {
        
        throw 'Método de reciclado no disponible: falta RecycleByID(Int32) en la colección CSOM instalada. No se utilizará eliminación permanente.'
    
    }
}

function obtener_soporte_reciclado($coleccion) {
    
    $tipo = $coleccion.GetType()
    $ensamblado = $tipo.Assembly.GetName()
    $metodos = @($tipo.GetMethods() | Where-Object {       
        $_.Name -eq 'RecycleByID' -and $_.IsPublic -and -not $_.IsStatic -and
        $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType -eq [int]
    })

    $deteccionPS = $null -ne $coleccion.PSObject.Methods['RecycleByID']
    $firmas = @($tipo.GetMethods() | Where-Object {$_.Name -eq 'RecycleByID'} | ForEach-Object {$_.ToString()})
    $soporte = $metodos.Count -eq 1
    
    Write-Host ('Soporte reciclado: ' + (ConvertTo-Json -Compress -InputObject ([ordered]@{
        Tipo=$tipo.FullName;Ensamblado=$ensamblado.Name;VersionEnsamblado=$ensamblado.Version.ToString();
        PnP=([string](Get-Module PnP.PowerShell | Select-Object -First 1 -ExpandProperty Version));
        RecycleByID=$soporte;Firmas=$firmas;DeteccionPowerShell=$deteccionPS})))
    return $soporte
}
'''


def ocultar_secretos(texto):
    """Oculta credenciales conocidas en diagnóstico de transporte, nunca en datos"""
    import re
    texto = str(texto)
    texto = re.sub(r'(?i)\bBearer\s+[^\s"\';,]+', 'Bearer [OCULTO]', texto)
    texto = re.sub(r'\beyJ[\w-]+\.[\w-]+\.[\w-]+', '[TOKEN OCULTO]', texto)
    texto = re.sub(r"(?i)((?:access_token|refresh_token|id_token|client_secret|password|authorization|cookie)[\"']?\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s;&]+)", r'\1[OCULTO]', texto)
    texto = re.sub(r"(?im)\b(?:set-cookie|cookie|authorization)[\"']?\s*[:=][^\r\n]*", '[CABECERA OCULTA]', texto)
    texto = re.sub(r'(?i)(https?://)[^/\s:@]+:[^/\s@]+@', r'\1[CREDENCIALES OCULTAS]@', texto)
    return texto
