"""Programa fijo del proceso persistente: JSON por línea y operaciones permitidas.

No acepta código PowerShell en las peticiones. Los scripts externos se seleccionan
como archivos de confianza, igual que en el contrato anterior de la aplicación.
"""
from aplicacion.servicios.sharepoint import PS_FUNCIONES_SESION, PS_CONSULTA

from aplicacion.servicios.diagnostico_permisos import PS_DIAGNOSTICO_PERMISOS
from aplicacion.servicios.consulta_masiva import PS_CONSULTA_MASIVA

MARCA_SESION = '@@ARCHIVOS_PESADOS_SESION@@'

# Reutiliza el adaptador de parámetros del script, sin su catch/exit independiente.
_INICIO_CONSULTA = PS_CONSULTA.index('    $rutaScript =')
_FIN_CONSULTA = PS_CONSULTA.index('\n} catch {', _INICIO_CONSULTA)
_CUERPO_CONSULTA = PS_CONSULTA[_INICIO_CONSULTA:_FIN_CONSULTA].replace(
    '    $argumentos = @{}', "    $argumentos = @{Connection=$script:conexionSesion}\n    if ($p.Progresiva -and $comando.Parameters.ContainsKey('ProcesadorProgresivo')) { $argumentos.ProcesadorProgresivo=(Get-Command ejecutar_consulta_masiva -CommandType Function).ScriptBlock } elseif($p.Progresiva) { emitir_progreso_consulta 'compatibilidad' }")

PS_SERVIDOR_SESION = PS_FUNCIONES_SESION + PS_DIAGNOSTICO_PERMISOS + PS_CONSULTA_MASIVA + r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$script:conexionSesion = $null
$script:configuracionSesion = $null
$script:usuarioSesion = $null
$script:cuentaConexiones = 0
$script:moduloImportado = $false
function comprobar_cancelacion_sesion {
    # Canal fuera de stdin: puede cambiar mientras este runspace ejecuta una lectura.
    if ($script:cancelacionLecturaActiva -and $p.CancellationPath -and [IO.File]::Exists([string]$p.CancellationPath)) {
        $cancelada=[System.OperationCanceledException]::new('Consulta cancelada cooperativamente; conexión conservada.')
        $cancelada.Data['CancelacionConsultaCooperativa']=$true
        throw $cancelada
    }
}
function es_cancelacion_lectura($registro) {
    if (-not $script:cancelacionLecturaActiva) { return $false }
    $excepcion=$registro.Exception
    while ($null -ne $excepcion) {
        if ($excepcion -is [System.OperationCanceledException] -and $excepcion.Data.Contains('CancelacionConsultaCooperativa') -and $excepcion.Data['CancelacionConsultaCooperativa'] -eq $true) { return $true }
        $excepcion=$excepcion.InnerException
    }
    return $false
}
function enviar_marco_sesion($marco) {
    if($marco.Canal -eq 'registro'){$marco.Hora=[DateTime]::UtcNow.ToString('o')}
    [Console]::Out.WriteLine('@@ARCHIVOS_PESADOS_SESION@@' + (ConvertTo-Json -InputObject $marco -Depth 12 -Compress -ErrorAction Stop))
    [Console]::Out.Flush()
}
function escribir_resultado_json {
    param([object[]]$Datos)
    $script:respuestaPeticion = @($Datos)
}
function liberar_conexion_sesion {
    if ($null -ne $script:conexionSesion) {
        try { $script:conexionSesion.Context.Dispose() } catch { $null = registrar_error_papelera $_ }
    }
    $script:conexionSesion = $null
    $script:configuracionSesion = $null
    $script:usuarioSesion = $null
    $script:contexto = $null
    $script:connection = $null
}
function comprobar_contexto_sesion {
    if ($null -eq $script:conexionSesion) { throw 'No existe una sesión autenticada; inicia conexión.' }
    $script:connection = $script:conexionSesion
    $script:contexto = $script:conexionSesion.Context
    $solicitado = ([uri]$p.SiteUrl).GetLeftPart([UriPartial]::Path).TrimEnd('/')
    $observado = ([uri]$contexto.Url).GetLeftPart([UriPartial]::Path).TrimEnd('/')
    if (-not [string]::Equals($solicitado,$observado,[StringComparison]::OrdinalIgnoreCase)) {
        throw 'La sesión no corresponde al sitio solicitado.'
    }
    comprobar_cancelacion_sesion
    $contexto.Load($contexto.Web.CurrentUser)
    consultar_contexto_papelera 'Verificar sesión reutilizada' 'Web.CurrentUser / ExecuteQuery'
    comprobar_cancelacion_sesion
    $usuario = [string]$contexto.Web.CurrentUser.LoginName
    if ([string]::IsNullOrWhiteSpace($usuario)) { throw 'La sesión no devuelve una identidad verificable.' }
    if ($script:usuarioSesion -and $script:usuarioSesion -ne $usuario) { throw 'La identidad de la sesión cambió; vuelve a conectar.' }
    if ($p.ExpectedIdentity -and $p.ExpectedIdentity -ne $usuario) { throw 'La sesión no corresponde al usuario verificado.' }
    $script:usuarioSesion = $usuario
}
function asegurar_conexion_sesion {
    $nueva = @([string]$p.SiteUrl,[string]$p.ClientId,[string]$p.Tenant,[string]$p.Authentication)
    $anterior = $script:configuracionSesion
    if ($null -ne $anterior -and ($nueva[1] -ne $anterior[1] -or $nueva[2] -ne $anterior[2] -or $nueva[3] -ne $anterior[3])) {
        liberar_conexion_sesion
    }
    if (-not $script:moduloImportado) {
        Import-Module PnP.PowerShell -ErrorAction Stop
        $script:moduloImportado = $true
    }
    if ($null -eq $script:conexionSesion) {
        # El conector conocido mantiene MFA y valida Client ID y modo de autenticación.
        $script:conexionSesion = conectar_archivos_pesados -SiteUrl $p.SiteUrl -ClientId $p.ClientId -Tenant $p.Tenant -Authentication $p.Authentication
    } elseif ($nueva[0].TrimEnd('/') -ne $anterior[0].TrimEnd('/')) {
        # Solo el mismo host y contexto de aplicación pueden reutilizar la autenticación.
        if (([uri]$nueva[0]).Host -ne ([uri]$anterior[0]).Host) { throw 'El cambio de host requiere una nueva sesión.' }
        $comando = Get-Command Connect-PnPOnline -Module PnP.PowerShell -ErrorAction Stop
        if (-not $comando.Parameters.ContainsKey('Connection')) { throw 'Esta versión de PnP no permite cambiar de sitio con Connection; desconecta y conecta al nuevo sitio.' }
        $previa = $script:conexionSesion
        $argumentosSitio = @{Url=$p.SiteUrl;Connection=$previa;ReturnConnection=$true;ErrorAction='Stop'}
        if ($p.Tenant) { $argumentosSitio.Tenant = $p.Tenant }
        switch ($p.Authentication) {
            'Interactive' { $argumentosSitio.Interactive = $true }
            'DeviceLogin' { $argumentosSitio.DeviceLogin = $true }
            'OSLogin' { $argumentosSitio.OSLogin = $true }
            default { throw 'Método de autenticación de sesión no válido.' }
        }
        $script:cuentaConexiones++
        $script:conexionSesion = Connect-PnPOnline @argumentosSitio
        if (-not [object]::ReferenceEquals($previa.Context,$script:conexionSesion.Context)) { $previa.Context.Dispose() }
    }
    $script:configuracionSesion = $nueva
    comprobar_contexto_sesion
}
function ejecutar_consulta_sesion {
    $global:idOperacionConsulta=$id
    $global:rutaCancelacionConsulta=$p.CancellationPath
    $global:identidadConsulta=$script:usuarioSesion
    $global:secuenciaConsulta=0
''' + _CUERPO_CONSULTA + r'''
}
try {
    while ($null -ne ($linea = [Console]::In.ReadLine())) {
        $id = $null
        $codigo = 0
        $errorPeticion = $null
        $script:respuestaPeticion = $null
        $script:sesionContextoIncierto = $false
        $script:sesionAutenticacionCaducada = $false
        $script:cancelacionLecturaActiva = $false
        try {
            $peticion = ConvertFrom-Json -InputObject $linea -ErrorAction Stop
            if (($peticion.Version -isnot [int] -and $peticion.Version -isnot [long]) -or $peticion.Version -ne 1 -or $peticion.Id -isnot [string] -or $peticion.Id -notmatch '^[a-f0-9]{32}$' -or $peticion.Parametros -isnot [pscustomobject]) { throw 'Petición de sesión no válida.' }
            $id = $peticion.Id
            $operacion = [string]$peticion.Operacion
            if ($operacion -notin @('bibliotecas','consulta','metadatos','preparar_papelera','ejecutar_papelera','diagnostico_permisos','desconectar')) { throw 'Operación de sesión no permitida.' }
            if ($operacion -eq 'desconectar') { liberar_conexion_sesion; break }
            $script:p = $peticion.Parametros
            $script:cancelacionLecturaActiva = $operacion -in @('consulta','metadatos','diagnostico_permisos')
            $urlPeticion = [uri]$p.SiteUrl
            if (-not $urlPeticion.IsAbsoluteUri -or $urlPeticion.Scheme -ne 'https' -or $urlPeticion.UserInfo -or $urlPeticion.Query -or $urlPeticion.Fragment) { throw 'URL de sitio no válida para la sesión.' }
            & {
                comprobar_cancelacion_sesion
                if ($operacion -eq 'bibliotecas') { asegurar_conexion_sesion }
                else {
                    if ($null -eq $script:configuracionSesion) { throw 'Inicia la conexión antes de solicitar una operación remota.' }
                    $valores = @([string]$p.SiteUrl,[string]$p.ClientId,[string]$p.Tenant,[string]$p.Authentication)
                    for ($i=0;$i -lt 4;$i++) {
                        if ($valores[$i].TrimEnd('/') -ne $script:configuracionSesion[$i].TrimEnd('/')) { throw 'Los parámetros no corresponden a la sesión verificada.' }
                    }
                    comprobar_contexto_sesion
                }
                if ($operacion -eq 'diagnostico_permisos') {
                    ejecutar_diagnostico_permisos
                } elseif ($operacion -eq 'consulta') {
                    $ruta = (Resolve-Path -LiteralPath $p.ScriptPath -ErrorAction Stop).ProviderPath
                    $comandoScript = Get-Command -Name $ruta -CommandType ExternalScript -ErrorAction Stop
                    if (-not $comandoScript.Parameters.ContainsKey('Connection')) {
                        $script:codigoPeticion = 42
                        Write-Host 'Script externo sin parámetro Connection: requiere ejecución independiente y puede pedir autenticación adicional.'
                    } else {
                        if (-not $comandoScript.Parameters.ContainsKey('CancellationPath')) {
                            Write-Host 'Script externo sin CancellationPath: la cancelación esperará a su retorno; no se termina la sesión automáticamente.'
                        }
                        ejecutar_consulta_sesion
                    }
                } else {
                    $acciones = @{bibliotecas='Bibliotecas';metadatos='FechasModificacion';preparar_papelera='PrepararPapelera';ejecutar_papelera='EjecutarPapelera'}
                    if ($p.Action -ne $acciones[$operacion]) { throw 'La acción no corresponde a la operación solicitada.' }
                    ejecutar_accion_sharepoint
                }
            } *>&1 | ForEach-Object {
                if ($_ -is [System.Management.Automation.ErrorRecord]) { throw $_ }
                enviar_marco_sesion @{Version=1;Canal='registro';Id=$id;Texto=(ocultar_secretos_papelera ([string]$_))}
            }
            comprobar_cancelacion_sesion
            if ($script:codigoPeticion -eq 42) { $codigo = 42 }
        } catch {
            if (es_cancelacion_lectura $_) {
                $codigo=130
                $script:respuestaPeticion=$null
                $errorPeticion='Consulta cancelada; conexión conservada.'
            } else {
                $codigo = 1
                $errorPeticion = registrar_error_papelera $_
                if ($operacion -eq 'diagnostico_permisos') {
                $script:respuestaPeticion = @(@{Error=(error_diagnostico_permisos $_ $script:fasePapelera $script:metodoPapelera);
                    Conexion=@{Sitio=[string]$p.SiteUrl;Identidad=[string]$script:usuarioSesion;Fecha=[DateTime]::UtcNow.ToString('o')};
                    Ambitos=@{};Token=@{Estado='No disponible'};Soporte=@{Estado='No comprobado'}})
                }
            }
        }
        $script:codigoPeticion = 0
        $incierto = @($script:respuestaPeticion | Where-Object {$_.ResultadoIncierto -eq $true}).Count -gt 0
        $valida = ($codigo -in @(0,42,130)) -and -not $script:sesionContextoIncierto -and -not $script:sesionAutenticacionCaducada -and -not $incierto -and $null -ne $script:conexionSesion
        enviar_marco_sesion @{Version=1;Canal='respuesta';Id=$id;Codigo=$codigo;Datos=$script:respuestaPeticion;
            Error=$errorPeticion;SesionValida=$valida;Caducada=$script:sesionAutenticacionCaducada;
            Sitio=if($script:configuracionSesion){$script:configuracionSesion[0]}else{''};Usuario=$script:usuarioSesion;Conexiones=$script:cuentaConexiones}
        if (-not $valida) { liberar_conexion_sesion }
    }
} finally { liberar_conexion_sesion }
'''
