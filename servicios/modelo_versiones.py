"""Modelo PowerShell compartido por consulta y papelera.

El bloque marcado en script.ps1 es una copia autónoma de este código para poder usar el script sin Python. Una prueba exige que ambas copias sean idénticas.
Get-PnPFileVersion documenta una colección de anteriores; nunca se confunde su Count con el total ni se añade otra vez una actual que ya venga identificada.
"""
PS_MODELO_VERSIONES = r'''
function resumir_historial_archivo([long]$actualBytes, [object[]]$coleccion, [string]$etiquetaActual) {
    
    if ($actualBytes -lt 0) { throw 'El tamano actual no puede ser negativo.' }
    
    $anteriores = [System.Collections.Generic.List[object]]::new()
    $vistos = @{}
    $actualesObservadas = 0
    $bytesAnteriores = [long]0
    
    foreach ($version in @($coleccion)) {
        
        if ($null -eq $version -or $null -eq $version.Size) { throw 'Version sin tamano verificable.' }
        
        $tamano = [long]$version.Size
        
        if ($tamano -lt 0 -or [decimal]$version.Size -ne $tamano) { throw 'Tamano de version no valido.' }
        
        $etiqueta = [string]$version.VersionLabel
        $propiedad = $version.PSObject.Properties['IsCurrentVersion']
        $esActual = ($null -ne $propiedad -and $propiedad.Value -eq $true)
        
        if ($etiquetaActual -and $etiqueta -eq $etiquetaActual) { $esActual = $true }
        
        if ($esActual) {
            $actualesObservadas++
            if ($actualesObservadas -gt 1 -or $tamano -ne $actualBytes) { throw 'Version actual duplicada o incoherente con el archivo.' }
            continue
        }
        
        if ($null -eq $version.ID) { throw 'Version anterior sin identificador verificable.' }
        
        $id = [string]$version.ID
        
        if ($vistos.ContainsKey($id)) { throw 'Identificador de version anterior duplicado.' }
        
        $vistos[$id] = $true
        $bytesAnteriores = [long]($bytesAnteriores + $tamano)
        $anteriores.Add($version)
    }

    # El archivo actual se ha recuperado por separado. Solo sus anteriores formanlos candidatos de reciclaje; se incorpora la actual exactamente una vez.
    $completo = [long]($actualBytes + $bytesAnteriores)
    $diferencia = [long]($completo - $actualBytes)
    
    if ($diferencia -lt 0) { throw 'Historial completo menor que actual: datos incoherentes.' }
    
    return [pscustomobject]@{
        VersionModeloDatos=2;NumVersiones=($anteriores.Count+1);NumVersionesAnteriores=$anteriores.Count
        TamanoActualBytes=$actualBytes;TamanoVersionesBytes=$completo;TamanoTotalBytes=$completo
        TamanoAnterioresBytes=$bytesAnteriores;DiferenciaBytes=$diferencia
        Anteriores=@($anteriores.ToArray())
    }
}
'''
