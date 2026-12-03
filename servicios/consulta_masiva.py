"""Lectura progresiva CSOM, secuencial, con reintentos limitados solo de lectura.

No cambia el modelo de tamaños ni utiliza cmdlets de modificación o papelera.
"""
PS_CONSULTA_MASIVA = r'''
function comprobar_cancelacion_masiva {
    if($global:rutaCancelacionConsulta -and [IO.File]::Exists($global:rutaCancelacionConsulta)) {
        $errorCancelado=[OperationCanceledException]::new('Consulta progresiva cancelada.')
        $errorCancelado.Data['CancelacionConsultaCooperativa']=$true;throw $errorCancelado
    }
}

function es_cancelacion_masiva($registro) {
    $excepcion=$registro.Exception
    while($null -ne $excepcion){if($excepcion.Data.Contains('CancelacionConsultaCooperativa')){return $true};$excepcion=$excepcion.InnerException}
    return $false
}

function emitir_progreso_consulta([string]$tipo,[hashtable]$valores=@{}) {
    $valores.Tipo=$tipo;$valores.Hora=[DateTime]::UtcNow.ToString('o')
    $global:secuenciaConsulta++
    $valores.Secuencia=$global:secuenciaConsulta
    enviar_marco_sesion @{Version=1;Canal='progreso';Id=$global:idOperacionConsulta;Evento=$valores}
}

function consultar_csom_masivo([string]$fase) {
    $envoltorio=$null
    
    for($intento=0;$intento -le 5;$intento++) {
        comprobar_cancelacion_masiva
        emitir_progreso_consulta 'peticion' @{Fase=$fase}
        
        try {
            
            if($intento -gt 0 -and $null -ne $envoltorio -and $null -ne $envoltorio.Value -and $contexto.PSObject.Methods['RetryQuery']) {
                $contexto.RetryQuery($envoltorio.Value)
            } else {
                if($intento -gt 0 -and $contexto.PSObject.Properties['HasPendingRequest'] -and -not $contexto.HasPendingRequest) { throw 'No hay una petición CSOM recuperable para reintentar; conserva el checkpoint y reanuda.' }
                $contexto.ExecuteQuery()
            }
            
            emitir_progreso_consulta 'respuesta' @{Fase=$fase}
            
            return
        
        } catch {
            
            $registro=$_;$excepcion=$_.Exception;$codigo=0;$espera=0
            
            while($null -ne $excepcion) {
                
                if($excepcion.Data.Contains('ClientRequest')){$envoltorio=$excepcion.Data['ClientRequest']}
                
                try {
                    
                    if($excepcion.PSObject.Properties['Response'] -and $excepcion.Response) {
                        
                        $codigo=[int]$excepcion.Response.StatusCode
                        $cabeceras=$excepcion.Response.Headers
                        $valor=if($cabeceras.PSObject.Methods['GetValues']){@($cabeceras.GetValues('Retry-After'))[0]}else{$cabeceras['Retry-After']}
                        $segundos=0
                        
                        if([int]::TryParse([string]$valor,[ref]$segundos)){$espera=$segundos}
                        else { $fecha=[datetimeoffset]::MinValue;if([datetimeoffset]::TryParse([string]$valor,[Globalization.CultureInfo]::InvariantCulture,[Globalization.DateTimeStyles]::AllowWhiteSpaces,[ref]$fecha)){$espera=[int][Math]::Ceiling(($fecha-[datetimeoffset]::UtcNow).TotalSeconds)} }
                    
                    } elseif($excepcion.PSObject.Properties['StatusCode']){$codigo=[int]$excepcion.StatusCode}
                
                } catch { }
                
                $excepcion=$excepcion.InnerException
            }
            
            if($codigo -notin @(429,503) -or $intento -eq 5){throw $registro}
            
            if($espera -le 0){$espera=[int][Math]::Min(120,[Math]::Pow(2,$intento+1))}
            
            if($espera -gt 3600){throw 'Retry-After supera una hora; se conserva el checkpoint para continuar más tarde.'}
            
            emitir_progreso_consulta 'throttling' @{Espera=$espera;Intento=($intento+1);CodigoHTTP=$codigo;Fase=$fase}
            
            $fin=[datetime]::UtcNow.AddSeconds($espera)
            
            while([datetime]::UtcNow -lt $fin){comprobar_cancelacion_masiva;Start-Sleep -Milliseconds 200}
            
            emitir_progreso_consulta 'reintento' @{Intento=($intento+1);Fase=$fase}
        }
    }
}

function guardar_lote_consulta {
    
    if($global:loteConsulta.Count) {
        
        emitir_progreso_consulta 'lote' @{Filas=@($global:loteConsulta.ToArray())}
        
        $global:loteConsulta.Clear()
    }
}



function enumerar_paginas_consulta($lista,$conexionConsulta) {
    
    if($lista.PSObject.Methods['GetItems']) {
        

        $consulta=[Microsoft.SharePoint.Client.CamlQuery]::new()
        $consulta.ViewXml="<View Scope='RecursiveAll'><ViewFields><FieldRef Name='FileRef'/><FieldRef Name='FileLeafRef'/><FieldRef Name='FSObjType'/><FieldRef Name='File_x0020_Size'/><FieldRef Name='Modified'/><FieldRef Name='UniqueId'/></ViewFields><RowLimit Paged='TRUE'>500</RowLimit></View>"
        $tokens=[System.Collections.Generic.HashSet[string]]::new()
        
        do {
            
            comprobar_cancelacion_masiva
            $items=$lista.GetItems($consulta);$contexto.Load($items)
            
            consultar_csom_masivo 'Enumeración paginada'
            emitir_progreso_consulta 'pagina' @{Elementos=$items.Count}
            
            foreach($item in $items){Write-Output $item}
            
            $consulta.ListItemCollectionPosition=$items.ListItemCollectionPosition
            
            if($null -ne $consulta.ListItemCollectionPosition -and -not $tokens.Add([string]$consulta.ListItemCollectionPosition.PagingInfo)){throw 'Token de paginación repetido; no se certifica una enumeración completa.'}
        
        } while($null -ne $consulta.ListItemCollectionPosition)
    
    } else {
        
        # Compatibilidad de proveedores sin GetItems. PnP controla aquí sus reintentos internos
        $parametrosPagina=@{List=$lista.Id;PageSize=500;Fields=@('FileRef','FileLeafRef','File_x0020_Size','Modified','UniqueId');Connection=$conexionConsulta;ErrorAction='Stop'}
        
        if((Get-Command Get-PnPListItem).Parameters.ContainsKey('ScriptBlock')) {
            
            $parametrosPagina.ScriptBlock={param($elementosPagina) comprobar_cancelacion_masiva;emitir_progreso_consulta 'pagina'}
        }
        
        emitir_progreso_consulta 'peticion' @{Fase='Enumeración PnP'}
        Get-PnPListItem @parametrosPagina
    }
}

function ejecutar_consulta_masiva($conexionConsulta,[string]$nombreBiblioteca) {
    
    $script:contexto=$conexionConsulta.Context
    
    # Un límite finito por HTTP/CSOM, no es la duración máxima del inventario
    $timeoutAnterior=$contexto.RequestTimeout
    $contexto.RequestTimeout=180000
    $global:loteConsulta=[System.Collections.Generic.List[object]]::new()
    $correctos=0;$errores=0;$encontrados=0;$paginas=0
    
    try {
        
        comprobar_cancelacion_masiva
        
        if($contexto.Web.PSObject.Properties['Lists']) {
            
            $guidLista=[guid]::Empty
            $lista=if([guid]::TryParse($nombreBiblioteca,[ref]$guidLista)){$contexto.Web.Lists.GetById($guidLista)}else{$contexto.Web.Lists.GetByTitle($nombreBiblioteca)}
            $lista.Retrieve('Id','Title');consultar_csom_masivo 'Localizar biblioteca'
        
        } else { $lista=Get-PnPList -Identity $nombreBiblioteca -Connection $conexionConsulta -ErrorAction Stop }
        
        emitir_progreso_consulta 'inicio' @{LibraryId=[string]$lista.Id;Identidad=$global:identidadConsulta;Biblioteca=$nombreBiblioteca;Sitio=[string]$contexto.Url}
        
        emitir_progreso_consulta 'enumeracion'
        
        enumerar_paginas_consulta $lista $conexionConsulta | ForEach-Object {
            
            comprobar_cancelacion_masiva
            $elemento=$_
            
            if($elemento.FileSystemObjectType -ne 'File'){emitir_progreso_consulta 'omitido' @{Unidad='carpeta';Ruta=[string]$elemento['FileRef'];Mensaje='No es un archivo'};return}
            
            $ruta=[string]$elemento['FileRef'];$idEsperado=[string]$elemento['UniqueId']
            
            $encontrados++
            
            emitir_progreso_consulta 'encontrado' @{Ruta=$ruta;FileId=$idEsperado}
            emitir_progreso_consulta 'procesando' @{Ruta=$ruta;FileId=$idEsperado}
            
            $reloj=[Diagnostics.Stopwatch]::StartNew()
            
            try {
                # Localiza el archivo sin el viaje redundante de Get-PnPFile
                $archivo=$contexto.Web.GetFileByServerRelativePath([Microsoft.SharePoint.Client.ResourcePath]::FromDecodedUrl($ruta))
                $contexto.Load($archivo);$contexto.Load($archivo.Versions)
                $archivo.Retrieve('Exists','Length','UIVersionLabel','UniqueId','TimeLastModified','Name','ETag')
                
                consultar_csom_masivo 'Archivo e historial'
                comprobar_cancelacion_masiva
                
                if(-not $archivo.Exists){throw 'El archivo desapareció durante la lectura.'}
                
                if($idEsperado -and [string]$archivo.UniqueId -ne $idEsperado){throw 'La identidad del archivo ha cambiado.'}
                
                $resumen=resumir_historial_archivo ([long]$archivo.Length) @($archivo.Versions) ([string]$archivo.UIVersionLabel)
                $fecha=[datetime]$archivo.TimeLastModified
                
                if($fecha.Kind -eq [DateTimeKind]::Unspecified){$fecha=[datetime]::SpecifyKind($fecha,[DateTimeKind]::Utc)}
                
                $fila=[ordered]@{Nombre=[string]$archivo.Name;Ruta=$ruta;FileId=[string]$archivo.UniqueId;
                    VersionModeloDatos=2;NumVersiones=$resumen.NumVersiones;NumVersionesAnteriores=$resumen.NumVersionesAnteriores;
                    TamanoActualBytes=$resumen.TamanoActualBytes;TamanoVersionesBytes=$resumen.TamanoVersionesBytes;
                    TamanoTotalBytes=$resumen.TamanoTotalBytes;TamanoAnterioresBytes=$resumen.TamanoAnterioresBytes;
                    VersionActual=[string]$archivo.UIVersionLabel;Modificado=$fecha.ToUniversalTime().ToString('o');ETag=[string]$archivo.ETag}
                
                $global:loteConsulta.Add([pscustomobject]$fila);$correctos++
                
                emitir_progreso_consulta 'procesado' @{Ruta=$ruta;FileId=[string]$archivo.UniqueId;Versiones=$resumen.NumVersiones;TamanoActualBytes=$resumen.TamanoActualBytes;TamanoVersionesBytes=$resumen.TamanoVersionesBytes;DuracionMS=$reloj.ElapsedMilliseconds}
                
                if($global:loteConsulta.Count -ge 128){guardar_lote_consulta}
            
            } catch {
                
                if(es_cancelacion_masiva $_){throw}
                
                $detalle=error_diagnostico_permisos $_ 'Lectura masiva de archivo' 'CSOM ExecuteQuery / resumir_historial_archivo'
                $errores++
                
                emitir_progreso_consulta 'error' @{Ruta=$ruta;FileId=$idEsperado;Mensaje=$detalle}
                
                if($script:sesionAutenticacionCaducada){throw}
                
                # Tras un fallo de una petición CSOM no reutilizar la cola pendiente. detener el recorrido y conservar lo confirmado, sin inventar el resto
                throw
            }
        }
        
        guardar_lote_consulta
        
        emitir_progreso_consulta 'completada' @{Encontrados=$encontrados;Procesados=$correctos;Errores=$errores}
        
        escribir_resultado_json -Datos @()
    
    } catch {
        # Incluye el último lote confirmado, también al cancelar entre archivos
        guardar_lote_consulta
        
        $tipo=if(es_cancelacion_masiva $_){'cancelada'}else{'interrumpida'}
        
        emitir_progreso_consulta $tipo @{Encontrados=$encontrados;Procesados=$correctos;Errores=$errores}
        
        throw
    
    } finally { $contexto.RequestTimeout=$timeoutAnterior;$global:loteConsulta=$null }
}
'''
