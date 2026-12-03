"""Órdenes PowerShell de consulta y metadatos. Incluye detección de parámetros y alias del script externo."""
from __future__ import annotations
from aplicacion.servicios.modelo_versiones import PS_MODELO_VERSIONES
from aplicacion.servicios.diagnostico_papelera import PS_DIAGNOSTICO_PAPELERA



PS_SALIDA_JSON = r'''
function escribir_resultado_json {
    param([object[]]$Datos)
    $json = ConvertTo-Json -InputObject @($Datos) -Depth 8 -Compress -ErrorAction Stop -WarningAction Stop
    [Console]::Out.WriteLine('###JSON_INICIO###')
    [Console]::Out.WriteLine($json)
    [Console]::Out.WriteLine('###JSON_FIN###')
}
'''


PS_PAPELERA = PS_SALIDA_JSON + PS_MODELO_VERSIONES + PS_DIAGNOSTICO_PAPELERA + r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
function conectar_archivos_pesados {
    param([string]$SiteUrl, [string]$ClientId, [string]$Tenant,
          [ValidateSet('Interactive', 'DeviceLogin', 'OSLogin')] [string]$Authentication = 'Interactive')
    if ($PSVersionTable.PSEdition -ne 'Core') {
        throw 'Utiliza PowerShell 7 (pwsh), no Windows PowerShell 5.1.'
    }
    $appId = [guid]::Empty
    if (-not [guid]::TryParse($ClientId, [ref]$appId) -or $appId -eq [guid]::Empty) {
        throw 'Indica el Client ID válido de la aplicación Entra ID de tu organización.'
    }
    if (-not (Get-Module PnP.PowerShell)) {
        establecer_fase_papelera 'Cargar módulo PnP' 'Import-Module PnP.PowerShell'
        Import-Module PnP.PowerShell -ErrorAction Stop
    }
    $parametros = @{ Url = $SiteUrl; ClientId = $ClientId; ReturnConnection = $true; ErrorAction = 'Stop' }
    if ($Tenant) { $parametros.Tenant = $Tenant }
    switch ($Authentication) {
        'Interactive' { $parametros.Interactive = $true }
        'DeviceLogin' {
            if (-not $Tenant) { throw 'El inicio mediante código de dispositivo requiere el tenant.' }
            $parametros.DeviceLogin = $true
        }
        'OSLogin' {
            if (-not $IsWindows) { throw 'El inicio de sesión de Windows solo está disponible en Windows.' }
            $parametros.OSLogin = $true
        }
    }
    Write-Host "PowerShell $($PSVersionTable.PSVersion) · PnP.PowerShell $((Get-Module PnP.PowerShell).Version)"
    $comandoReciclado = Get-Command Remove-PnPFile -Module PnP.PowerShell -ErrorAction SilentlyContinue | Select-Object -First 1
    $parametroReciclado = $null -ne $comandoReciclado -and $comandoReciclado.Parameters.ContainsKey('Recycle')
    Write-Host "Remove-PnPFile disponible: $($null -ne $comandoReciclado); parámetro Recycle: $parametroReciclado; uso automático alternativo: False"
    establecer_fase_papelera 'Autenticar sesión actual' 'Connect-PnPOnline'
    $script:cuentaConexiones = [int]$script:cuentaConexiones + 1
    Connect-PnPOnline @parametros
}

# Operaciones dirigidas: nunca enumeran de nuevo la biblioteca.
function obtener_estado_papelera([string]$ruta,[string]$idEsperado) {
    if (-not $ruta.StartsWith('/')) { throw 'Ruta de archivo no valida.' }
    establecer_fase_papelera 'Localizar archivo concreto' 'Web.GetFileByServerRelativePath'
    # ResourcePath utiliza la ruta decodificada FileRef; no adivinar codificaciones de %/#.
    $archivo = $contexto.Web.GetFileByServerRelativePath([Microsoft.SharePoint.Client.ResourcePath]::FromDecodedUrl($ruta))
    $contexto.Load($archivo)
    $contexto.Load($archivo.Versions)
    $archivo.Retrieve('Exists','ETag','UIVersionLabel','TimeLastModified')
    consultar_contexto_papelera 'Obtener archivo e historial' 'GetFileByServerRelativePath / ExecuteQuery'
    if (-not $archivo.Exists) {throw 'El archivo actual ya no existe.'}
    if ($idEsperado -and $archivo.UniqueId.ToString() -ne $idEsperado) { throw 'El archivo ha sido sustituido desde el informe.' }
    establecer_fase_papelera 'Cargar elemento del archivo' 'Get-PnPProperty(ListItemAllFields)'
    $elemento = Get-PnPProperty -ClientObject $archivo -Property ListItemAllFields -Connection $connection -ErrorAction Stop
    if ($null -eq $elemento) { throw 'No se pudo identificar el elemento del archivo para consultar sus permisos.' }
    try {
        # Una sesión persistente no autoriza reutilizar un permiso ya cargado.
        $elemento.Retrieve('EffectiveBasePermissions')
        consultar_contexto_papelera 'Actualizar permisos efectivos del archivo' 'ListItem.Retrieve / ExecuteQuery'
        establecer_fase_papelera 'Consultar permisos efectivos del archivo' 'Get-PnPProperty(EffectiveBasePermissions)'
        $null = Get-PnPProperty -ClientObject $elemento -Property EffectiveBasePermissions -Connection $connection -ErrorAction Stop
    } catch {
        $script:sesionContextoIncierto = $true
        throw [System.InvalidOperationException]::new('Error al consultar EffectiveBasePermissions del archivo. No se autoriza el reciclado.', $_.Exception)
    }
    if ($p.ExpectedLibrary) {
        $contexto.Load($elemento.ParentList)
        consultar_contexto_papelera 'Comprobar biblioteca del archivo' 'ListItem.ParentList / ExecuteQuery'
    }
    if ($p.ExpectedLibrary) {
        establecer_fase_papelera 'Verificar biblioteca concreta' 'Get-PnPList'
        $bibliotecaViva = Get-PnPList -Identity $p.ExpectedLibrary -Connection $connection -ErrorAction Stop
        if ($p.ExpectedLibraryId -and $p.ExpectedLibraryId -ne $bibliotecaViva.Id.ToString()) { throw 'El identificador de biblioteca importado no coincide con la biblioteca actual.' }
        if ($elemento.ParentList.Id -ne $bibliotecaViva.Id) { throw 'El archivo importado no pertenece a la biblioteca verificada.' }
    }
    $permisos = $null; $puedeArchivo = $null; $puedeVersiones = $null
    $estadoPermisos = 'desconocidos'
    if ($elemento.IsPropertyAvailable('EffectiveBasePermissions')) {
        $permisos = $elemento.EffectiveBasePermissions
        if ($permisos -is [Microsoft.SharePoint.Client.BasePermissions]) {
            try {
                $puedeArchivo = $permisos.Has([Microsoft.SharePoint.Client.PermissionKind]::DeleteListItems)
                $puedeVersiones = $permisos.Has([Microsoft.SharePoint.Client.PermissionKind]::DeleteVersions)
                $estadoPermisos = 'verificados'
            } catch {
                throw [System.InvalidOperationException]::new('Error al evaluar los permisos efectivos del archivo.', $_.Exception)
            }
        }
    }
    if ($elemento.FieldValues.ContainsKey('UniqueId') -and [string]$elemento.FieldValues['UniqueId'] -ne $archivo.UniqueId.ToString()) { throw 'El elemento de permisos no corresponde al identificador del archivo.' }
    $tipoPermisos = if ($null -eq $permisos) { 'null' } else { $permisos.GetType().FullName }
    $permisosActivos = @()
    if ($estadoPermisos -eq 'verificados') {
        $permisosActivos = @([Enum]::GetValues([Microsoft.SharePoint.Client.PermissionKind]) | Where-Object {$permisos.Has($_)} | ForEach-Object {$_.ToString()})
    }
    Write-Host ('Permisos del archivo: ' + (ConvertTo-Json -Compress -InputObject ([ordered]@{
        Ruta=$ruta;FileId=$archivo.UniqueId.ToString();ElementoId=$elemento.Id;TipoElemento=$elemento.GetType().FullName;
        TipoPermisos=$tipoPermisos;Estado=$estadoPermisos;PuedeArchivo=$puedeArchivo;PuedeVersiones=$puedeVersiones;PermisosActivos=$permisosActivos})))
    $soportaVersiones = obtener_soporte_reciclado $archivo.Versions
    establecer_fase_papelera 'Comprobar historial actual' 'resumir_historial_archivo'
    if ([string]::IsNullOrWhiteSpace([string]$archivo.UIVersionLabel)) { throw 'No se pudo identificar la version actual.' }
    $resumen = resumir_historial_archivo ([long]$archivo.Length) @($archivo.Versions) ([string]$archivo.UIVersionLabel)
    $versiones = @($resumen.Anteriores | Sort-Object ID)
    # El autor es informativo: su ausencia no inventa un nombre ni altera permisos.
    establecer_fase_papelera 'Cargar autores informativos' 'ClientContext.Load(CreatedBy)'
    foreach($version in $versiones) {
        try { $contexto.Load($version.CreatedBy) } catch { $null = registrar_error_papelera $_; Write-Host 'Autor de version no disponible.' }
    }
    if ($versiones.Count) {
        try { consultar_contexto_papelera 'Cargar autores informativos' 'FileVersion.CreatedBy / ExecuteQuery' } catch { $null = registrar_error_papelera $_; Write-Host 'Autores desconocidos; no se alteran permisos.' }
    }
    $lista = @(foreach($version in $versiones) {
        $autor = $null
        try { $autor = $version.CreatedBy.Title } catch {}
        $fecha = [datetime]$version.Created
        if ($fecha.Kind -eq [DateTimeKind]::Unspecified) { $fecha = [datetime]::SpecifyKind($fecha, [DateTimeKind]::Utc) }
        [pscustomobject]@{VersionId=[int]$version.ID;Bytes=[long]$version.Size;Etiqueta=$version.VersionLabel;Fecha=$fecha.ToUniversalTime().ToString('o');Autor=$autor;EsActual=$false}
    })
    $firmaVersiones = (@($versiones | Sort-Object ID | ForEach-Object {"$($_.ID):$($_.Size)"}) -join ',')
    $firma = "$($archivo.UniqueId)|$($archivo.ETag)|$($archivo.Length)|$($archivo.UIVersionLabel)|$firmaVersiones"
    $estado = [pscustomobject]@{Nombre=$archivo.Name;Ruta=$ruta;FileId=$archivo.UniqueId.ToString();
        Modificado=$archivo.TimeLastModified.ToUniversalTime().ToString('o');VersionActual=[string]$archivo.UIVersionLabel;VersionModeloDatos=2;
        NumVersiones=$resumen.NumVersiones;NumVersionesAnteriores=$resumen.NumVersionesAnteriores;
        TamanoActualBytes=$resumen.TamanoActualBytes;TamanoVersionesBytes=$resumen.TamanoVersionesBytes;
        TamanoTotalBytes=$resumen.TamanoTotalBytes;TamanoAnterioresBytes=$resumen.TamanoAnterioresBytes;DatosPendientes=''}
    return [pscustomobject]@{Archivo=$archivo;Estado=$estado;Versiones=$lista;Signature=$firma;
        PuedeArchivo=$puedeArchivo;PuedeVersiones=$puedeVersiones;EstadoPermisos=$estadoPermisos;
        SoportaVersiones=$soportaVersiones}
}
function preparar_papelera_actual {
    $salida = [System.Collections.Generic.List[object]]::new()
    foreach($ruta in @($p.Paths)) {
        try {
            $esperado = ''
            if ($p.ExpectedFiles) {
                $propiedad = $p.ExpectedFiles.PSObject.Properties[$ruta]
                if ($null -ne $propiedad) { $esperado = [string]$propiedad.Value }
            }
            $actual = obtener_estado_papelera $ruta $esperado
            comprobar_capacidad_papelera $actual $p.Operation
            $salida.Add([pscustomobject]@{Ruta=$ruta;Preparado=$true;EstadoActual=$actual.Estado;
                Versiones=@($actual.Versiones);Signature=$actual.Signature;Error=$null;
                Permisos=[pscustomobject]@{PuedeArchivo=$actual.PuedeArchivo;PuedeVersiones=$actual.PuedeVersiones;SoportaVersiones=$actual.SoportaVersiones}})
        } catch { $mensaje = registrar_error_papelera $_; $salida.Add([pscustomobject]@{Ruta=$ruta;Preparado=$false;Error=$mensaje}) }
    }
    escribir_resultado_json -Datos @($salida.ToArray())
}
function ejecutar_papelera_actual {
    if ($p.Confirmed -isnot [bool] -or $p.Confirmed -ne $true) { throw 'Falta la confirmacion explicita de reciclado.' }
    $salida = [System.Collections.Generic.List[object]]::new()
    foreach($entrada in @($p.Entries)) {
        $confirmadas = [System.Collections.Generic.List[int]]::new()
        $eliminado = $false
        $incierto = $false
        $errorOperacion = $null
        $estadoNuevo = $null
        $idReciclado = $null
        $historialCambiado = $false
        $cancelada = $false
        $fallidas = 0
        $procesadas = 0
        try {
            $actual = obtener_estado_papelera $entrada.Ruta $entrada.FileId
            if ($actual.Signature -ne $entrada.Signature) { $historialCambiado = $true; throw 'El archivo o su historial cambio despues de confirmar. Consulta de nuevo.' }
            comprobar_capacidad_papelera $actual $p.Operation $entrada.Permisos
            if ($p.Operation -eq 'archivo') {
                $incierto = $true
                establecer_fase_papelera 'Preparar reciclado del archivo completo' 'File.Recycle'
                $reciclado = $actual.Archivo.Recycle()
                consultar_contexto_papelera 'Enviar archivo completo a papelera' 'File.Recycle / ExecuteQuery'
                if ($reciclado.Value -eq [guid]::Empty) { throw 'SharePoint no confirmo el identificador de papelera.' }
                $idReciclado = $reciclado.Value.ToString()
                $eliminado = $true
                $incierto = $false
            } else {
                $solicitadas = @($entrada.Versiones)
                if (-not $solicitadas.Count) { throw 'No se confirmaron versiones anteriores.' }
                if ($p.Operation -eq 'versiones_anteriores' -and $solicitadas.Count -ne $actual.Versiones.Count) { throw 'La lista confirmada no coincide con todas las versiones anteriores.' }
                if ($p.Operation -eq 'rango_versiones') {
                    if (@($entrada.Rango).Count -ne 2) { throw 'Faltan los limites inclusivos confirmados.' }
                    $ordenadas = @($actual.Versiones | Sort-Object VersionId)
                    $inicio = -1; $fin = -1
                    for ($indice=0; $indice -lt $ordenadas.Count; $indice++) {
                        if ($ordenadas[$indice].Etiqueta -eq $entrada.Rango[0]) {$inicio=$indice}
                        if ($ordenadas[$indice].Etiqueta -eq $entrada.Rango[1]) {$fin=$indice}
                    }
                    if ($inicio -lt 0 -or $fin -lt $inicio) { throw 'Rango confirmado no valido en el historial vivo.' }
                    $rangoVivo = @($ordenadas[$inicio..$fin])
                    if ($rangoVivo.Count -ne $solicitadas.Count) { throw 'El rango no coincide con los identificadores confirmados.' }
                    foreach($version in $rangoVivo) {
                        if (@($solicitadas | Where-Object {$_.VersionId -eq $version.VersionId}).Count -ne 1) { throw 'No se ampliara el conjunto de versiones confirmado.' }
                    }
                }
                $idsUnicos = @($solicitadas | Select-Object -ExpandProperty VersionId -Unique)
                if ($idsUnicos.Count -ne $solicitadas.Count) {throw 'Lista de versiones duplicada.'}
                foreach($version in $solicitadas) {
                    $previstas = @($actual.Versiones | Where-Object {$_.VersionId -eq $version.VersionId -and $_.Bytes -eq $version.Bytes})
                    if ($previstas.Count -ne 1) {throw 'La version confirmada no pertenece al historial actual.'}
                }
                Write-Host "Versiones: pendientes $($solicitadas.Count), procesadas 0, recicladas 0, fallidas 0, no procesadas $($solicitadas.Count)"
                $firmaEsperada = $actual.Signature
                foreach($version in $solicitadas) {
                    if ($p.CancellationPath -and (Test-Path -LiteralPath $p.CancellationPath)) { $cancelada = $true; break }
                    # Revalidar antes de cada reciclado: nunca operar sobre una version actual.
                    $vivo = obtener_estado_papelera $entrada.Ruta $entrada.FileId
                    if ($vivo.Signature -ne $firmaEsperada) { $historialCambiado = $true; throw 'El historial cambio durante el procesamiento. Revise y confirme de nuevo.' }
                    $candidatas = @($vivo.Versiones | Where-Object { $_.VersionId -eq $version.VersionId -and $_.Bytes -eq $version.Bytes -and -not $_.EsActual })
                    if ($candidatas.Count -ne 1) { throw 'Una version confirmada ya no existe o ha cambiado.' }
                    comprobar_capacidad_papelera $vivo $p.Operation $actual
                    $procesadas++
                    $incierto = $true
                    establecer_fase_papelera 'Preparar reciclado de versión' 'FileVersionCollection.RecycleByID(Int32)'
                    $null = $vivo.Archivo.Versions.RecycleByID([int]$version.VersionId)
                    consultar_contexto_papelera 'Enviar versión a papelera' 'RecycleByID / ExecuteQuery'
                    $verificacion = obtener_estado_papelera $entrada.Ruta $entrada.FileId
                    $restantes = @($vivo.Versiones | Where-Object { $_.VersionId -ne $version.VersionId })
                    $firmaRestantes = (@($restantes | Sort-Object VersionId | ForEach-Object {"$($_.VersionId):$($_.Bytes)"}) -join ',')
                    $firmaObservada = (@($verificacion.Versiones | Sort-Object VersionId | ForEach-Object {"$($_.VersionId):$($_.Bytes)"}) -join ',')
                    if ($firmaRestantes -ne $firmaObservada -or $vivo.Estado.VersionActual -ne $verificacion.Estado.VersionActual -or $vivo.Estado.TamanoActualBytes -ne $verificacion.Estado.TamanoActualBytes -or $vivo.Estado.Modificado -ne $verificacion.Estado.Modificado) { $historialCambiado = $true; throw 'El historial cambio al verificar el reciclado.' }
                    $firmaEsperada = $verificacion.Signature
                    if (@($verificacion.Versiones | Where-Object {$_.VersionId -eq $version.VersionId}).Count) { throw 'SharePoint no confirma la retirada de la version.' }
                    $confirmadas.Add([int]$version.VersionId)
                    $incierto = $false
                    Write-Host "Versiones: pendientes $($solicitadas.Count-$procesadas), procesadas $procesadas, recicladas $($confirmadas.Count), fallidas $fallidas, no procesadas $($solicitadas.Count-$procesadas)"
                }
            }
        } catch { $errorOperacion = registrar_error_papelera $_; if ($incierto) { $fallidas++ } }
        if (-not $eliminado) {
            try { $estadoNuevo = (obtener_estado_papelera $entrada.Ruta $entrada.FileId).Estado }
            catch { $errorEstado = registrar_error_papelera $_; if (-not $errorOperacion) {$errorOperacion=$errorEstado} }
        }
        $salida.Add([pscustomobject]@{Ruta=$entrada.Ruta;FileId=$entrada.FileId;Eliminado=$eliminado;
            VersionesRecicladas=@($confirmadas.ToArray());EstadoActual=$estadoNuevo;ResultadoIncierto=$incierto;
            RechazadoSinCambios=[bool]($errorOperacion -and -not $incierto -and -not $eliminado -and $confirmadas.Count -eq 0 -and $procesadas -eq 0);
            Error=$errorOperacion;PapeleraId=$idReciclado;HistorialCambiado=$historialCambiado;Cancelada=$cancelada;
            Procesadas=$procesadas;Fallidas=$fallidas;NoProcesadas=(@($entrada.Versiones).Count-$procesadas)})
    }
    escribir_resultado_json -Datos @($salida.ToArray())
}

function ejecutar_accion_sharepoint {
    $contexto.Load($contexto.Web.CurrentUser)
    consultar_contexto_papelera 'Verificar usuario autenticado' 'Web.CurrentUser / ExecuteQuery'
    $identidadActual = $contexto.Web.CurrentUser.LoginName
    Write-Host ('Identidad de sesión: ' + (ocultar_secretos_papelera $identidadActual))
    if ($p.Action -in @('PrepararPapelera','EjecutarPapelera') -and -not $p.ExpectedIdentity) { throw 'Falta la identidad verificada de la sesión actual.' }
    if ($p.ExpectedIdentity -and $p.ExpectedIdentity -ne $identidadActual) { throw 'La cuenta autenticada no coincide con la sesión verificada actual. Vuelve a comprobar la conexión.' }
    $Action = $p.Action
    if ($Action -in @('PrepararPapelera','EjecutarPapelera')) {
        if ($p.Operation -notin @('archivo','rango_versiones','versiones_anteriores')) {throw 'Operacion de papelera no valida.'}
        if ($Action -eq 'PrepararPapelera') { preparar_papelera_actual } else { ejecutar_papelera_actual }
        return
    }
    if ($Action -eq 'FechasModificacion') {
        $fechas = [System.Collections.Generic.List[object]]::new()
        $rutas = @($p.Paths)
        foreach ($ruta in $rutas) {
            if (Get-Command comprobar_cancelacion_sesion -ErrorAction SilentlyContinue) { comprobar_cancelacion_sesion }
            try {
                $item = Get-PnPFile -Url $ruta -AsListItem -Connection $connection -ErrorAction Stop
                if (Get-Command comprobar_cancelacion_sesion -ErrorAction SilentlyContinue) { comprobar_cancelacion_sesion }
                if ($null -eq $item['Modified']) { throw 'El archivo no devuelve el campo Modified.' }
                $fechaUtc = [datetime]$item['Modified']
                # Modified procede de SharePoint en UTC; algunas versiones CSOM no marcan Kind.
                if ($fechaUtc.Kind -eq [DateTimeKind]::Unspecified) { $fechaUtc = [datetime]::SpecifyKind($fechaUtc, [DateTimeKind]::Utc) }
                $fecha = $fechaUtc.ToUniversalTime().ToString('o')
                $fechas.Add([pscustomobject]@{ Ruta = $ruta; Modificado = $fecha; Error = $null })
            } catch {
                if ((Get-Command es_cancelacion_lectura -ErrorAction SilentlyContinue) -and (es_cancelacion_lectura $_)) { throw }
                $mensaje = registrar_error_papelera $_
                if (Get-Command comprobar_cancelacion_sesion -ErrorAction SilentlyContinue) { comprobar_cancelacion_sesion }
                $fechas.Add([pscustomobject]@{ Ruta = $ruta; Modificado = $null; Error = $mensaje })
            }
            if (($fechas.Count % 100) -eq 0) { Write-Host "Fechas consultadas: $($fechas.Count) / $($rutas.Count)" }
        }
        escribir_resultado_json -Datos @($fechas.ToArray())
        return
    }
    if ($Action -eq 'Bibliotecas') {
        # Metadatos de navegación con la conexión existente; no verifican acceso a las páginas de papelera.
        $sitioEfectivo = [string]$contexto.Url
        $raizColeccion = ''
        try {
            $webNavegacion = Get-PnPWeb -Includes Url -Connection $connection -ErrorAction Stop
            $sitioEfectivo = [string]$webNavegacion.Url
            $coleccionNavegacion = Get-PnPSite -Includes RootWeb -Connection $connection -ErrorAction Stop
            $raizColeccion = [string](Get-PnPProperty -ClientObject $coleccionNavegacion.RootWeb -Property Url -Connection $connection -ErrorAction Stop)
        } catch {
            establecer_fase_papelera 'Obtener sitio y raíz para enlaces de papelera' 'Get-PnPWeb / Get-PnPSite.RootWeb.Url'
            $null = registrar_error_papelera $_
            Write-Host 'No se pudo identificar la raíz de la colección. No se deduce de la ruta del sitio.'
        }
        $datos = @(Get-PnPList -Connection $connection | Where-Object { $_.BaseTemplate -eq 101 -and -not $_.Hidden } |
            ForEach-Object { [pscustomobject]@{ Titulo = $_.Title; Id = $_.Id.ToString(); UserIdentity = $identidadActual; SiteUrl = $sitioEfectivo; SiteCollectionUrl = $raizColeccion } })
        escribir_resultado_json -Datos @($datos)
        return
    }

    throw 'Accion de papelera desconocida.'
}

$connection = $null
try {
    $connection = conectar_archivos_pesados -SiteUrl $p.SiteUrl -ClientId $p.ClientId -Tenant $p.Tenant -Authentication $p.Authentication
    $contexto = $connection.Context
    Write-Host (ocultar_secretos_papelera "Sitio solicitado: $($p.SiteUrl) | Contexto CSOM: $($contexto.Url)")
    if ($contexto.Url -and -not [string]::Equals(([uri]$p.SiteUrl).GetLeftPart([UriPartial]::Path).TrimEnd('/'), ([uri]$contexto.Url).GetLeftPart([UriPartial]::Path).TrimEnd('/'), [StringComparison]::OrdinalIgnoreCase)) {
        throw 'El contexto recibido no corresponde al sitio solicitado. No se reutilizara otro sitio.'
    }
    ejecutar_accion_sharepoint
} catch {
    $mensaje = registrar_error_papelera $_
    [Console]::Error.WriteLine("ERROR: $mensaje")
    exit 1
}
finally {
    if ($null -ne $connection -and $null -ne $connection.Context -and $connection.Context.PSObject.Methods['Dispose']) {
        try { $connection.Context.Dispose() } catch { Write-Warning 'No se pudo liberar el contexto CSOM; el proceso termina.' }
    }
}
'''


# Solo definiciones propias; el servidor no ejecuta el cierre/exit independiente.
PS_FUNCIONES_SESION = PS_PAPELERA[:PS_PAPELERA.index('\n$connection = $null\ntry {')]


PS_CONSULTA = r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
try {
    $rutaScript = (Resolve-Path -LiteralPath $p.ScriptPath -ErrorAction Stop).ProviderPath
    # Get-Command inspecciona los parametros, tipos y Alias del propio script.
    $comando = Get-Command -Name $rutaScript -CommandType ExternalScript -ErrorAction Stop
    $disponibles = @($comando.Parameters.Keys | Sort-Object)
    Write-Host "Script seleccionado: $rutaScript"
    Write-Host ("Parametros declarados: " + ($disponibles -join ', '))
    function resolver_parametro([string[]]$candidatos, [bool]$obligatorio) {
        foreach ($nombre in $candidatos) {
            foreach ($parametro in $comando.Parameters.Values) {
                if ($parametro.Name -eq $nombre -or $parametro.Aliases -contains $nombre) {
                    return $parametro.Name
                }
            }
        }
        if ($obligatorio) {
            throw ("El script no declara un parametro compatible con '{0}'. Parametros disponibles: {1}. No se ha ejecutado la consulta." -f
                ($candidatos -join ' / '), ($disponibles -join ', '))
        }
        return $null
    }
    $argumentos = @{}
    $campos = @(
        @{ Nombres = @('SiteUrl'); Valor = $p.SiteUrl },
        @{ Nombres = @('ListName', 'LibraryName'); Valor = $p.Library },
        @{ Nombres = @('CsvPath', 'OutputPath', 'ReportPath'); Valor = $p.CsvPath },
        @{ Nombres = @('MinVersionSizeMB'); Valor = [double]$p.MinVersionSizeMB },
        @{ Nombres = @('OutputType'); Valor = $p.OutputType }
    )
    foreach ($campo in $campos) {
        $nombre = resolver_parametro $campo.Nombres $true
        $argumentos[$nombre] = $campo.Valor
    }
    foreach ($nombreOpcional in @('ClientId', 'Tenant', 'Authentication', 'MetadataPath', 'IncludeInternalData', 'CancellationPath')) {
        $nombre = resolver_parametro @($nombreOpcional) $false
        if ($nombre) { $argumentos[$nombre] = $p.$nombreOpcional }
    }

    # Evitar que un parametro obligatorio adicional provoque una espera de teclado
    foreach ($parametro in $comando.Parameters.Values) {
        $esObligatorio = @($parametro.Attributes | Where-Object {
            $_ -is [System.Management.Automation.ParameterAttribute] -and $_.Mandatory
        }).Count -gt 0
        if ($esObligatorio -and -not $argumentos.ContainsKey($parametro.Name)) {
            throw "El script requiere el parametro adicional '$($parametro.Name)', que no se configura en esta GUI. No se ha ejecutado la consulta."
        }
    }
    Write-Host ("Parametro de biblioteca utilizado: " + (resolver_parametro @('ListName', 'LibraryName') $true))
    # Splatting usa los nombres declarados; los valores se mantienen como datos
    & $rutaScript @argumentos
} catch {
    [Console]::Error.WriteLine("ERROR de consulta: $($_.Exception.Message)")
    if ($_.InvocationInfo.PositionMessage) { [Console]::Error.WriteLine($_.InvocationInfo.PositionMessage) }
    if ($_.ScriptStackTrace) { [Console]::Error.WriteLine($_.ScriptStackTrace) }
    exit 1
}
'''

