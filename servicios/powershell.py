"""Coordinador de sesión persistente y procesos independientes de compatibilidad. Los hilos solo escriben en la cola; los parámetros van por stdin, no por interpolación."""
from __future__ import annotations

import base64
import gzip
import json
import queue
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from aplicacion.configuracion import MARCA_INICIO, MARCA_FIN
from aplicacion.servicios.diagnostico_papelera import ocultar_secretos
from aplicacion.servicios.sesion_sharepoint import LECTURAS_CANCELABLES
from aplicacion.almacenamiento.repositorio_json import interpretar_json_resultados, _ANSI_CONSOLA

def detectar_powershell() -> str:
    """Devuelve el ejecutable de PowerShell a usar.

    Busca pwsh (PowerShell 7) en el PATH. Si no está instalado,permite indicar su ruta completa en el formulario.
    """
    return shutil.which("pwsh") or "pwsh"


class ComandoPowerShell(list):
    """Argumentos del proceso y datos UTF-8 separados de la línea de comandos"""
    def __init__(self, argumentos, entrada):
        super().__init__(argumentos)
        self.entrada = entrada
        self.operacion_sesion = None
        self.parametros_sesion = None


class EjecutorPowerShell:
    """Ejecuta PowerShell en un hilo aparte para que la ventana no se congele.

    POR QUÉ UN HILO Y UNA COLA
        Tkinter no es seguro entre hilos: ningún widget puede tocarse desde fuera del hilo principal. Por eso este hilo NO modifica la interfaz; 
        solo deposita mensajes en una cola que la ventana vacía periódicamente (Aplicacion._procesar_cola).

    MENSAJES QUE DEJA EN LA COLA
        ("log", texto)
            Una línea de salida del script -> se añade a la pestaña Registro.
        ("fin", tarea, codigo, datos, extra)
            La operación terminó; el proceso de sesión puede continuar activo.
            - tarea  : "buscar" o "eliminar" (lo que se pasó a ``ejecutar``).
            - codigo : código de salida del proceso (0 = OK).
            - datos  : el JSON ya decodificado, o None si no hubo / falló al parsear.
            - extra  : lo que se pasó a ``ejecutar`` (contexto para la ventana).
    """

    def __init__(self, cola: queue.Queue):
        self.cola = cola          # Cola compartida con Aplicacion.
        self.proceso = None
        self.cancelacion = threading.Event()
        self._revision = 0
        self._operacion_pendiente = None
        self._cerrando = threading.Event()
        self._hilo = None
        self._bloqueo = threading.Lock()
        from aplicacion.servicios.sesion_sharepoint import SesionSharePoint
        self.sesion = SesionSharePoint(cola)
        self.usar_sesion = True
        self.procesos_independientes = 0

    def ejecutar(self, comando, tarea, extra=None):
        """Lanza ``comando`` (lista de argumentos) en segundo plano.

        Argumentos:
            comando: lista tipo "["pwsh", "-File", "script.ps1", ...]"
            tarea:   identifica la operación ("buscar" o "eliminar") para que
                     "_procesar_cola" sepa a qué "_fin_*" llamar.
            extra:   cualquier dato que la ventana necesite recuperar al terminar
                     (p. ej. la ruta del fichero temporal o el modo de salida).
        """
        # Serializar revisiones y publicación del proceso: un Popen tardío de una
        # ejecución anterior nunca puede reemplazar el manejador de la nueva.
        with self._bloqueo:
            if self._cerrando.is_set():
                raise RuntimeError("El ejecutor se está cerrando.")
            self.cancelacion.set()
            anterior = self.proceso
            self.cancelacion = threading.Event()
            self._revision += 1
            self._operacion_pendiente = (self._revision,tarea)
            hilo = threading.Thread(target=self._trabajo,
                args=(comando, tarea, extra, self.cancelacion, self._revision), daemon=True)
            self._hilo = hilo
        if anterior is not None and anterior is not self.sesion.proceso and anterior.poll() is None:
            self._terminar_proceso(anterior)
        hilo.start()

    def cancelar_consulta(self):
        """Solicita un punto seguro de lectura; no desconecta la sesión persistente."""
        self.cancelacion.set()
        proceso=self.proceso
        if proceso is not None and proceso is not self.sesion.proceso and proceso.poll() is None:
            # Compatibilidad: el script externo corre aparte; no contiene la sesión PnP.
            self._terminar_proceso(proceso)

    def detener(self):
        """Cancela lecturas sin desconectar; mantiene la interrupción de las demás tareas.

        El recolector no es daemon: Python no abandona el proceso propio al salir.
        No cierra la sesión Microsoft ni elimina tokens administrados por el sistema.
        """
        self.cancelacion.set()
        proceso = self.proceso
        proceso_sesion = self.sesion.proceso
        pendiente=self.sesion._peticion_activa
        if self.sesion.ocupada and (pendiente is None or pendiente[2] not in LECTURAS_CANCELABLES):
            self.sesion.desconectar()
        if proceso is not None and proceso is not proceso_sesion and proceso.poll() is None:
            self._terminar_proceso(proceso)

    def _terminar_proceso(self, proceso):
        """Finalización acotada del proceso que creó la aplicación, sin espera en Tk."""
        try:
            proceso.terminate()
        except OSError:
            pass
        def recoger():
            try:
                proceso.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    proceso.kill()
                    proceso.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired) as error:
                    self.cola.put(("log", f"No se pudo finalizar el proceso propio: {error}. Revisa el Administrador de tareas.\n"))
            except OSError:
                pass
        threading.Thread(target=recoger, name="recoger-proceso", daemon=False).start()

    def cerrar(self):
        """Impide nuevas ejecuciones y elimina temporales cuando el proceso ya terminó."""
        self._cerrando.set()
        self.detener()
        self.sesion.cerrar()
        hilo = self._hilo
        if hilo is not None and hilo.is_alive():
            # Mantener Python vivo hasta que el lector cierre sus tuberías y temporales.
            threading.Thread(target=lambda: hilo.join(timeout=5), name="finalizar-lector", daemon=False).start()

    def _limpiar_temporales(self, extra):
        for clave in ("csv_temporal", "ruta_metadatos", "ruta_cancelacion"):
            ruta = (extra or {}).get(clave)
            if ruta:
                try:
                    Path(ruta).unlink()
                except FileNotFoundError:
                    pass
                except OSError as error:
                    self.cola.put(("log", f"No se pudo retirar el temporal: {error}\n"))

    def _avisar_fin(self, tarea, codigo, datos, extra, revision):
        """Descarta respuestas de una ejecución sustituida; evita mezclar reconexiones."""
        with self._bloqueo:
            if self._operacion_pendiente == (revision,tarea):self._operacion_pendiente=None
        if self._cerrando.is_set() or (revision is not None and revision != self._revision):
            self._limpiar_temporales(extra)
        if revision is None or revision == self._revision:
            contexto = dict(extra or {}, _revision_proceso=revision) if revision is not None else extra
            self.cola.put(("fin", tarea, codigo, datos, contexto))

    def _trabajo(self, comando, tarea, extra, cancelacion=None, revision=None):
        """Frontera del trabajador: un fallo de tubería también debe finalizar la operación."""
        try:
            if self.usar_sesion and getattr(comando, 'operacion_sesion', None):
                self._trabajo_sesion(comando,tarea,extra,cancelacion,revision)
            else:
                self._ejecutar_trabajo(comando, tarea, extra, cancelacion, revision)
        except Exception as error:
            # Esta captura es deliberada en la frontera del hilo, no oculta el fallo.
            self.cola.put(("log", f"Proceso · {type(error).__name__}: {error}. Puedes volver a intentarlo.\n"))
            proceso = self.proceso if revision is None or revision == self._revision else None
            if proceso is not None:
                if proceso.poll() is None:
                    self._terminar_proceso(proceso)
                for flujo in (proceso.stdout, proceso.stdin):
                    if flujo is not None:
                        try:
                            flujo.close()
                        except OSError as cierre:
                            self.cola.put(("log", f"Cierre de tubería: {cierre}\n"))
            self._avisar_fin(tarea, -1, None, extra, revision)

    def desconectar(self):
        """Finaliza la sesión propia sin cerrar la sesión Microsoft del navegador."""
        self.detener()
        self.sesion.desconectar()

    def _trabajo_sesion(self, comando, tarea, extra, cancelacion, revision):
        """Adapta el protocolo persistente al contrato de cola existente de Tkinter."""
        cancelacion=cancelacion or self.cancelacion
        try:
            codigo,datos=self.sesion.ejecutar(comando[0],comando.operacion_sesion,
                comando.parametros_sesion,cancelacion)
            self.proceso=self.sesion.proceso
            if codigo==42 and tarea=='buscar' and not cancelacion.is_set():
                self.cola.put(('log','Consulta mediante script externo incompatible con la sesión: se ejecutará una sola vez en proceso independiente. Puede pedir autenticación adicional.\n'))
                self._ejecutar_trabajo(comando,tarea,extra,cancelacion,revision)
                return
            contexto=dict(extra or {},_sesion_invalida=not self.sesion.verificada)
            self._avisar_fin(tarea,codigo,datos,contexto,revision)
        except Exception as error:
            self.cola.put(('log','Sesión SharePoint: '+ocultar_secretos(error)+'\n'))
            self._avisar_fin(tarea,-1,None,dict(extra or {},_sesion_invalida=not self.sesion.activa),revision)

    def _ejecutar_trabajo(self, comando, tarea, extra, cancelacion=None, revision=None):
        """Cuerpo del hilo: ejecuta el proceso, separa registro y JSON, y avisa al terminar

        NO TOCAR WIDGETS DESDE AQUÍ. Solo self.cola.put(...).
        """
        cancelacion = cancelacion if cancelacion is not None else self.cancelacion
        if cancelacion.is_set():
            self._avisar_fin(tarea, 130, None, extra, revision)
            return
        opciones = {}
        if sys.platform == "win32":
            # Evita que se abra una ventana negra de consola detrás de la GUI en Windows.
            opciones["creationflags"] = subprocess.CREATE_NO_WINDOW

        try:
            proceso = subprocess.Popen(
                comando,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,   # Errores mezclados con el registro (así se ven).
                stdin=subprocess.PIPE if hasattr(comando, "entrada") else subprocess.DEVNULL,
                text=True,
                encoding="utf-8",             # El script fuerza UTF-8 en su salida
                errors="replace",              # Caracteres raros ->  no excepción
                bufsize=1,                      # Línea a línea -> registro en directo
                **opciones,
            )
        except OSError as exc:
            # ej. el ejecutable no existe o no tiene permiso de ejecución
            self.cola.put(("log", f"No se pudo iniciar PowerShell: {exc}\n"))
            self._avisar_fin(tarea, -1, None, extra, revision)
            return

        with self._bloqueo:
            vigente = revision is None or revision == self._revision
            if vigente:
                self.proceso = proceso
                self.procesos_independientes += 1
        if (not vigente or self._cerrando.is_set() or cancelacion.is_set()) and proceso.poll() is None:
            self._terminar_proceso(proceso)
        # Escribir en paralelo al lector evita bloqueos entre las dos tuberías.
        escritor = None
        if hasattr(comando, "entrada"):
            def enviar_entrada():
                try:
                    proceso.stdin.write(comando.entrada)
                except (BrokenPipeError, OSError, ValueError):
                    pass  # El proceso terminó o fue cancelado; su salida informa del fallo
                finally:
                    try:
                        proceso.stdin.close()
                    except (OSError, ValueError):
                        pass
            escritor = threading.Thread(target=enviar_entrada, daemon=True)
            escritor.start()

        # Solo se interpretan bloques completos. Los mensajes normales quedan fuera
        bloque, dentro_json, datos = [], False, None
        for linea in proceso.stdout:
            if revision is not None and revision != self._revision:
                continue  # Drenar sin mezclar mensajes/JSON de otra conexión.
            marca = _ANSI_CONSOLA.sub("", linea).strip().lstrip("\ufeff").strip()
            if marca == MARCA_INICIO:
                if dentro_json:
                    self.cola.put(("log", "JSON incompleto: se reinicia el bloque de resultados.\n"))
                dentro_json, bloque, datos = True, [], None
            elif marca == MARCA_FIN and dentro_json:
                dentro_json = False
                try:
                    datos = interpretar_json_resultados("".join(bloque))
                except (ValueError, TypeError) as exc:
                    self.cola.put(("log", f"JSON de salida no válido: {exc}. Se intentará usar el CSV si es una búsqueda.\n"))
                bloque = []
            elif dentro_json:
                bloque.append(linea)
            else:
                self.cola.put(("log", ocultar_secretos(linea)))
        if dentro_json:
            datos = None
            self.cola.put(("log", "JSON de salida incompleto: falta el marcador final. Se comprobará el CSV si es una búsqueda.\n"))
        proceso.stdout.close()
        codigo = proceso.wait()
        if escritor is not None:
            escritor.join()
        if extra and extra.get('ruta_cancelacion'):
            try:
                Path(extra['ruta_cancelacion']).unlink(missing_ok=True)
            except OSError as error:
                self.cola.put(('log', f'No se pudo retirar la señal de cancelación: {error}\n'))
        self._avisar_fin(tarea, codigo, datos, extra, revision)



def construir_comando_integrado(ejecutable: str, programa: str, datos: dict) -> ComandoPowerShell:
    """Código constante por argumentos y JSON UTF-8 estricto por entrada estándar."""
    # Programa fijo en argumentos; los valores, incluidas las rutas, van por stdin
    prefijo = r'''
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
try {
$entradaGui = [Console]::In.ReadToEnd().Trim().TrimStart([char]0xFEFF)
if ([string]::IsNullOrWhiteSpace($entradaGui)) { throw 'No se han recibido parametros.' }
$p = ConvertFrom-Json -InputObject $entradaGui -ErrorAction Stop
if ($null -eq $p -or $p -isnot [pscustomobject]) { throw 'Se esperaba un objeto de parametros.' }
} catch {
[Console]::Error.WriteLine("ERROR en JSON de entrada de la GUI: $($_.Exception.Message)")
exit 1
}
'''
    # Comprimir solo el código constante evita superar el límite Windows de 32 KiB.
    # Los parámetros continúan separados por stdin: nunca se evalúan como código.
    comprimido = base64.b64encode(gzip.compress((prefijo + programa).encode("utf-8"), mtime=0)).decode("ascii")
    cargador = """
$memoria=[IO.MemoryStream]::new([Convert]::FromBase64String('%s'))
$flujo=[IO.Compression.GZipStream]::new($memoria,[IO.Compression.CompressionMode]::Decompress)
$lector=[IO.StreamReader]::new($flujo,[Text.Encoding]::UTF8)
try{$codigo=$lector.ReadToEnd()}finally{$lector.Dispose();$flujo.Dispose();$memoria.Dispose()}
&([scriptblock]::Create($codigo))
""" % comprimido
    codigo = base64.b64encode(cargador.encode("utf-16-le")).decode("ascii")
    return ComandoPowerShell(
        [ejecutable, "-NoLogo", "-NoProfile", "-InputFormat", "Text",
         "-OutputFormat", "Text", "-EncodedCommand", codigo],
        json.dumps(datos, ensure_ascii=False, allow_nan=False))


