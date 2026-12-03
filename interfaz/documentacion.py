"""Texto completo de Ayuda → Documentación, mantenido en un único archivo.

El manual TXT es independiente y se edita por separado; no se genera desde aquí.
"""

DOCUMENTACION_CONEXION = r"""ARCHIVOS CON HISTORIAL PESADO — SHAREPOINT ONLINE

Esta aplicación sirve para localizar archivos que ocupan mucho espacio en SharePoint y revisar cuánto pesan sus versiones anteriores. Puedes consultar una biblioteca directamente o trabajar con un CSV guardado, incluso si lo ha preparado otra persona.

Para moverte por esta ayuda, pulsa una sección del índice. El botón Volver al índice te lleva al principio. Si necesitas saber qué hace un campo o una columna sin abrir esta ventana, deja el ratón sobre él para ver su explicación.

REQUISITOS E INSTALACIÓN

Para ejecutar el código fuente necesitas Python 3.8 o posterior con Tkinter. Copia archivos_pesados_gui.py, la carpeta aplicacion completa y script.ps1 en la misma carpeta. El lanzador Python por sí solo no contiene todo el programa.

Abre la aplicación con:

python archivos_pesados_gui.py

Para conectarte a SharePoint también necesitas PowerShell 7 y una versión de PnP.PowerShell compatible con él. Usa los que tenga autorizados tu empresa. Si TI permite instalar el módulo para tu usuario, el comando de PowerShell es:

Install-Module PnP.PowerShell -Scope CurrentUser

Las consultas de caché local no necesitan PowerShell, PnP.PowerShell ni Internet.

La bandeja del sistema es opcional y utiliza pystray y Pillow. Si está disponible, la X de la ventana puede dejar la aplicación en la bandeja. Para cerrarla del todo, usa Archivo → Salir. Si has actualizado el código, sal de esta forma y vuelve a abrirlo para cargar los cambios.

PRIMEROS PASOS

Si quieres consultar SharePoint:

1. Rellena los datos de Conexión segura y comprueba las rutas de Script y PowerShell.
2. Pulsa Iniciar conexión y cargar bibliotecas.
3. Selecciona una biblioteca de la lista.
4. Elige los filtros y el destino de los resultados.
5. Pulsa Ejecutar búsqueda.

Si tienes un CSV y solo quieres consultar sus datos:

1. Abre Archivo → Importar CSV como caché local…
2. Selecciona el archivo, revisa el resumen y confirma la importación. Puedes dejar la procedencia sin rellenar.
3. En Origen de los datos, elige Caché local y selecciona el inventario importado.
4. Indica los filtros que necesites y pulsa Ejecutar búsqueda.

Importar un CSV no cambia automáticamente el origen seleccionado. Si el origen sigue siendo SharePoint, la aplicación intentará una consulta remota.

CAMPOS DE CONEXIÓN

Introduce las rutas sin comillas. En el campo PowerShell escribe solo el ejecutable, sin añadir parámetros.

- Script: ruta de script.ps1. Conviene actualizarlo junto con la carpeta aplicacion para disponer del progreso y la cancelación actuales.
- PowerShell: escribe pwsh si está en la ruta del sistema. También puedes indicar la ruta completa, por ejemplo C:/Program Files/PowerShell/7/pwsh.exe.
- URL del sitio: dirección del sitio que contiene la biblioteca, por ejemplo https://empresa.sharepoint.com/sites/Equipo. No uses un enlace de uso compartido ni la dirección de una vista de archivos.
- Client ID: identificador de la aplicación registrada en Entra ID. Tiene formato UUID. No es el identificador de tu cuenta ni el Object ID.
- Tenant: dominio de la organización, como empresa.onmicrosoft.com, o su Directory ID. Es obligatorio al usar DeviceLogin.
- Inicio de sesión: elige el método que haya preparado TI para esa aplicación.

Interactive abre el navegador y permite completar el inicio de sesión y MFA. La aplicación de Entra debe tener configurada la redirección de escritorio http://localhost.

DeviceLogin muestra una dirección y un código en Registro. Sigue sus instrucciones si tu organización permite este método.

OSLogin utiliza el inicio de sesión de Windows mediante WAM. Requiere la redirección ms-appx-web://microsoft.aad.brokerplugin/{client_id} en la aplicación de Entra.

PERMISOS PARA USAR SHAREPOINT

El Client ID identifica la aplicación con la que se conecta el programa. Tu cuenta es la que inicia sesión y necesita permisos sobre los archivos.

Pide a TI que revise la aplicación utilizada por el script del trabajo. Los métodos de inicio de sesión de este programa usan permisos delegados de SharePoint y el consentimiento que exija la organización. Los permisos de Microsoft Graph no sustituyen por sí solos a los que utiliza esta herramienta. Los permisos de aplicación, sin un usuario conectado, son otro tipo de acceso y no corresponden a estos métodos.

Que una cuenta pueda borrar desde el navegador no basta para asegurar que la aplicación tenga el mismo acceso. Tampoco ser propietario del sitio permite necesariamente conceder permisos en Entra ID. Si aparece una solicitud de aprobación o acceso denegado, TI tendrá que revisar ambos aspectos.

CONECTAR, DESCONECTAR Y VOLVER A CONECTAR

Al abrir el programa puedes encontrar los campos de conexión ya rellenados. Eso no significa que haya una conexión activa. Primero debes pulsar Iniciar conexión y cargar bibliotecas.

Ejecutar búsqueda se habilita para SharePoint cuando la comprobación termina bien y has seleccionado una biblioteca válida. Si falla, se cancela o no devuelve bibliotecas utilizables, la búsqueda remota seguirá deshabilitada.

Cambiar la URL, el Client ID, el Tenant, el método de inicio de sesión, el script o el ejecutable obliga a comprobar la conexión otra vez. Cambiar los filtros no desconecta.

Las operaciones compatibles reutilizan la sesión de PowerShell y la conexión PnP, por lo que no deberías tener que autenticarte en cada búsqueda. Un script antiguo que no admita esa conexión puede ejecutarse aparte y pedir otro inicio de sesión; el programa avisa en Registro.

Desconectar cierra la conexión del programa y deshabilita las operaciones remotas. Las cachés locales se conservan. Puedes conectar de nuevo cuando lo necesites. Esta opción no cierra tu sesión de Microsoft en el navegador.

ORIGEN DE LOS DATOS Y DESTINO DE LOS RESULTADOS

Origen de los datos indica dónde se busca:

- SharePoint: consulta la biblioteca seleccionada con tu conexión.
- Caché local: consulta el inventario elegido en Caché local seleccionada. No accede a SharePoint.

El selector de cachés solo se habilita al elegir el origen local y tener algún inventario válido. Su resumen muestra el nombre, la fecha, los registros, la procedencia y la cobertura conocidos.

Destino de los resultados indica si quieres guardar un informe:

- Pantalla: consulta los resultados sin crear un CSV de salida.
- Archivo CSV: guarda el informe en Archivo CSV de salida.
- Ambos: guarda el informe y permite consultarlo en la pantalla.

Los destinos que generan CSV también conservan los resultados en la tabla. Elige su ubicación con Guardar como…

Origen y destino son independientes: puedes generar un CSV tanto desde una búsqueda remota como desde una caché local. Cambiar el destino no selecciona otra caché ni cambia la conexión. La ruta de salida se habilita cuando eliges Archivo CSV o Ambos.

El informe contiene los resultados después de aplicar filtros, orden y máximo. Para conservar un inventario completo, haz una consulta remota completa sin filtros ni límite. La aplicación impide que el destino sobrescriba el CSV importado que estás consultando o los archivos internos de la caché.

FILTROS ADICIONALES DEL INFORME

Puedes usar un solo filtro o combinar varios. No tienes que rellenarlos todos. Los filtros se aplican juntos: un archivo debe cumplir cada condición que hayas indicado. Los límites incluyen el valor que escribas.

- Historial mínimo (MB): deja 0.0 o el campo vacío para no imponer un mínimo. Así se incluyen también archivos sin versiones anteriores. Al abrir el programa comienza en 0.0, aunque antes hubieras guardado otro umbral. El tamaño utilizado depende de la preferencia de incluir o no la versión actual en el historial.
- Nombre contiene: escribe una parte del nombre. No distingue mayúsculas de minúsculas ni busca en los nombres de las carpetas.
- Extensiones: escribe las que necesites, separadas por coma, punto y coma o espacios. Por ejemplo: pdf; docx; dwg. Se admiten pdf, .pdf y *.pdf, y también extensiones como tar.gz. Basta con que el archivo coincida con una de las extensiones indicadas.
- Número de versiones: usa el mínimo, el máximo o los dos. Se cuenta la versión actual. Un archivo con una sola versión no tiene versiones anteriores. Si quieres un número exacto, escribe el mismo valor en ambos campos.
- Diferencia mínima y máxima: filtran el espacio ocupado por las versiones anteriores, en MB. Puedes usar punto o coma decimal. Los dos límites son independientes y no admiten números negativos.
- Última modificación (Desde/Hasta): escribe DD/MM/AAAA o AAAA-MM-DD. Puedes dejar uno de los extremos vacío. Se incluyen ambos días completos. Para buscar archivos sin cambios desde 2025, por ejemplo, deja Desde vacío y escribe 31/12/2024 en Hasta.

Un tamaño o una fecha desconocidos no cumplen un filtro que necesite ese dato. Dejar Historial mínimo en 0 o vacío permite incluir los tamaños desconocidos sin tratarlos como cero.

Las fechas se muestran según la zona horaria del equipo. Si el informe no indica una zona, se interpreta la fecha como local. En una consulta remota se pueden recuperar las fechas que falten para los candidatos. En una consulta local no se hace esa petición: si filtras por fecha, los archivos sin fecha conocida quedan fuera; si solo ordenas por fecha, aparecen al final.

MÁXIMO DE ARCHIVOS Y ORDENACIÓN

Máximo de archivos está en la misma fila que Ordenar por y Sentido, debajo de Biblioteca. Escribe un entero mayor que cero o déjalo vacío para mostrar todas las coincidencias.

Antes de aplicar el máximo se ordenan todas las coincidencias. Primero se filtra, después se ordena y, por último, se toma el número de archivos indicado.

Para ver los diez archivos más grandes, elige Tam. total (MB), sentido Mayor a menor / Z–A y Máximo de archivos 10. Si solo hay dos archivos que cumplen los filtros, verás esos dos.

Puedes ordenar por nombre, ruta, número de versiones, tamaños, Diferencia Total, fecha o el orden del informe. Los valores desconocidos aparecen al final. Los empates conservan su orden anterior.

Pulsa Ejecutar búsqueda para aplicar los campos del formulario. Después puedes pulsar una cabecera para ordenar las filas que ya están en pantalla; otro clic invierte el sentido. Si quieres elegir otro grupo de los diez primeros, cambia Ordenar por y repite la búsqueda.

QUÉ MUESTRA RESULTADOS

Cada fila corresponde a un archivo. La tabla muestra su nombre, versiones, tamaños, última modificación y ruta, además de las acciones de papelera. Puedes leer la explicación de cada columna dejando el ratón sobre su cabecera.

Al seleccionar una fila, Información del archivo seleccionado muestra sus datos. La selección no consulta otra vez SharePoint ni modifica el archivo. Si seleccionas varias filas con Ctrl o Mayús, el panel muestra la primera.

Limpiar resultados vacía la vista. No borra archivos de SharePoint ni elimina la caché.

El contador final de resultados sigue mostrando las coincidencias y los acumulados de la búsqueda. Es distinto de los contadores de avance: los filtros y el máximo pueden hacer que se muestren menos filas de las que se han examinado.

QUÉ SIGNIFICAN LOS TAMAÑOS Y LAS VERSIONES

El número total de versiones incluye la actual. Por ejemplo, diecinueve versiones anteriores y una actual son veinte versiones totales.

Tamaño actual es lo que ocupa la versión que se utiliza ahora. Tamaño historial completo es la suma de esa versión y todas las anteriores, contando cada una una sola vez. Tamaño total representa ese mismo espacio; no vuelve a sumar la versión actual.

Diferencia Total es el espacio de las versiones anteriores:

Diferencia Total = Tamaño historial completo − Tamaño actual

Un archivo con una sola versión tiene diferencia cero. Veinte versiones totales de 1 GB ocupan 20 GB y tienen una diferencia de 19 GB. Si aparece una diferencia negativa, hay datos incoherentes que deben revisarse; el programa no la convierte en positiva ni la oculta sustituyéndola por cero.

En Archivo → Preferencias… → Cálculo de tamaños puedes desmarcar Incluir la versión actual en el tamaño del historial. En ese caso, la columna pasa a mostrar solo el historial anterior. También cambia el tamaño utilizado para filtrar y ordenar por historial.

Con esa opción desactivada, el historial puede ocupar menos que el archivo actual o ser de 0 MB. Es normal si hay pocas versiones anteriores o ninguna. El tamaño total, Diferencia Total y el número de versiones no cambian. Pulsa Guardar preferencias para aplicar la elección. La ventana mantiene visible la nota que explica este comportamiento.

PRECISIÓN Y REDONDEO

En este programa, 1 MB equivale a 1.048.576 bytes. Siempre que el informe proporciona los bytes, se conservan como enteros y se usan para calcular, filtrar y ordenar. Las conversiones a MB mantienen su precisión con Decimal.

Los tamaños visibles usan coma y un máximo de dos decimales. Se quitan los ceros sobrantes: 150,00 se muestra como 150 y 150,20 como 150,2. Una celda vacía significa que el dato se desconoce, no que sea cero.

Los cálculos se hacen antes de redondear. Por eso una resta con los números que ves en pantalla puede diferir en una centésima del resultado mostrado: esos números ya están redondeados. Dos tamaños que se ven iguales también pueden ordenarse de forma distinta si sus valores originales son diferentes.

Los CSV actuales guardan esa precisión en columnas auxiliares para poder volver a importarlos. Si un informe antiguo solo contenía MB redondeados, no se puede recuperar la precisión que perdió ni inventar sus bytes originales.

CONTADORES Y AVANCE DE LA CONSULTA

Los indicadores están en la misma fila que Ejecutar búsqueda, Detener y Limpiar resultados, alineados a la derecha. Todos aparecen en una sola línea, visible desde cualquier pestaña. Si no caben, usa el control horizontal de su derecha para desplazarte.

- Encontrados aumenta al alcanzar cada archivo; no se rellena de golpe con el total.
- Procesados aumenta cuando se termina de examinar ese archivo. En SharePoint incluye la lectura de su historial; en caché local se examinan los datos guardados.
- Omitidos y Errores cuentan los archivos que se hayan saltado o hayan dado error. Las carpetas no se cuentan como archivos omitidos. Un reintento no vuelve a contar el mismo archivo.
- Tiempo transcurrido indica cuánto dura el intento actual.
- Último avance muestra la hora UTC del último avance real. Sin avance indica cuánto tiempo ha pasado desde entonces. Los mensajes de mantenimiento de conexión no reinician esa hora.
- Estado y Fase indican qué está haciendo la consulta, si espera una respuesta, si SharePoint ha pedido esperar o si ya ha terminado.

La pantalla se refresca cada 100 ms. Los contadores se incrementan por archivo, pero pueden verse saltos si se examinan varios entre dos refrescos. No se ralentiza la búsqueda para mostrar cada número por separado. Sin un total fiable no se inventan porcentajes ni tiempos restantes.

Al terminar, cancelar o fallar se conservan los últimos valores. Otra búsqueda empieza desde cero. Si reanudas una consulta interrumpida, se recuperan los archivos ya confirmados y se comprueban de nuevo sin contarlos dos veces.

Los contadores funcionan con Debug desactivado. En una consulta local no se necesita conexión para actualizarlos. Si un script remoto antiguo no envía eventos de progreso, se indica que el avance remoto no está disponible. Cuando llega el informe, se pueden contar sus registros mientras se preparan; la fase avisa de que son datos recibidos, no un seguimiento en vivo de SharePoint.

COPIAR Y PEGAR CON EL BOTÓN DERECHO

Pulsa el botón derecho sobre un campo de texto para abrir Cortar, Copiar, Pegar y Seleccionar todo. Selecciona primero el texto que quieras copiar o cortar. Pegar utiliza el contenido del portapapeles y sustituye la selección, si la hay.

El menú se cierra al elegir una opción, pulsar Escape o hacer clic fuera. Si lo abres desde una ventana secundaria, al cerrarlo puedes seguir trabajando en esa misma ventana.

El menú funciona en los campos de conexión y filtros, los detalles, el Registro, la documentación y las ventanas secundarias. En un campo de solo lectura puedes copiar o seleccionar el texto, pero no modificarlo. Las opciones que no se pueden usar aparecen deshabilitadas.

En las tablas, Copiar toma las filas seleccionadas y separa sus columnas con tabulaciones para poder pegarlas, por ejemplo, en una hoja de cálculo. No copia los botones de acción. El menú de edición no borra archivos ni realiza operaciones de SharePoint.

REGISTRO Y DEPURACIÓN

La pestaña Registro muestra lo que ocurre durante la conexión y las búsquedas: mensajes del script, avisos de caché, filtros, errores y resultado de las operaciones. No es el historial de versiones y no cambia al seleccionar una fila.

Antes de cada mensaje aparece solo la hora local del equipo, en formato HH:MM:SS, sin fecha ni las letras UTC. Los tres botones de la parte superior están uno al lado del otro:

- Copiar registro copia la selección o, si no hay ninguna, todo el texto de la pestaña.
- Abrir ubicación del registro abre la carpeta donde se guardan los archivos de diagnóstico.
- Copiar ruta del registro copia la dirección del archivo de registro.

En Archivo → Preferencias… → Depuración puedes activar Habilitar modo Debug para ver detalles de cada archivo. Guardar registro detallado en disco es independiente: puedes guardar esos detalles sin mostrarlos o mostrarlos sin guardarlos. Ambas opciones comienzan desactivadas. Los avisos y errores se mantienen disponibles aunque no uses Debug.

Puedes cambiar estas opciones durante una consulta. Se aplican a los mensajes siguientes, sin reiniciar la búsqueda, la conexión ni los contadores. Desactiva Desplazamiento automático del registro si quieres leer una entrada anterior sin que la vista salte al final.

La pestaña conserva hasta 4.000 líneas. El archivo de diagnóstico mantiene la fecha y hora completas en UTC y rota al llegar a 10 MiB, con ocho copias adicionales. Los registros pueden incluir nombres y rutas de la empresa; tenlo en cuenta antes de compartirlos. No se guardan contraseñas ni tokens.

CONSULTAS LARGAS Y CANCELACIÓN

Una consulta que informa de su avance puede durar más de cuatro horas: no tiene un límite total mientras siga avanzando. Un script compatible que no envía ese progreso tiene un límite de cuatro horas, 14.400 segundos.

Por separado se controla la falta de avance efectivo, con un plazo de treinta minutos, y la espera de cada petición. Una espera comunicada por SharePoint por exceso de peticiones, también llamada throttling, se distingue de una consulta bloqueada. Que no cambie un contador durante unos segundos no significa por sí solo que se haya colgado.

Pulsa Detener para cancelar. En las consultas remotas, el programa espera un punto en el que pueda parar y conservar la conexión. Una petición que ya está en curso puede tardar en responder. Cuando termina la cancelación, puedes volver a buscar sin iniciar sesión otra vez si la conexión sigue siendo válida.

Si pasan diez segundos sin poder detenerse, se ofrece seguir esperando o terminar PowerShell. Terminarlo pierde la sesión y obliga a conectar de nuevo. La respuesta inicial es No. Un fallo real de autenticación, del proceso o de tiempo de espera también puede dejar la sesión sin validez; se indicará en pantalla.

Cancelar una consulta local, importación o exportación no desconecta SharePoint. Desconectar y Archivo → Salir sí cierran los recursos propios del programa. Los datos anteriores y una caché completa no se sustituyen por una consulta cancelada.

RECUPERAR RESULTADOS PARCIALES

Durante una consulta remota con progreso, los registros se guardan por lotes en archivos de recuperación, llamados checkpoints. Si la consulta se interrumpe, Archivo → Recuperar resultados parciales… permite elegir uno de esos archivos .sqlite3 y guardar sus registros confirmados en un CSV.

Esta recuperación no necesita conexión ni autenticación. El CSV se identifica como parcial y puedes importarlo después como caché local. Puede que falten archivos: una interrupción brusca puede perder el último lote que aún no se había confirmado.

Recuperar resultados parciales no continúa la consulta ni restaura archivos de la papelera. Si empiezas otra consulta del mismo sitio, biblioteca y usuario y se encuentra un checkpoint pendiente, el programa ofrece reanudarlo, empezar otra consulta o cancelar. Al reanudar vuelve a comprobar los archivos, porque SharePoint puede haber cambiado desde el intento anterior.

IMPORTAR, ELEGIR Y GESTIONAR CACHÉS

Una caché es una copia local del inventario de una fecha concreta. Sirve para buscar, filtrar, ordenar, ver detalles y generar informes sin conectarte. Puede contener datos de otro compañero, sitio o biblioteca.

Archivo → Importar CSV como caché local… valida el archivo y muestra un resumen antes de incorporarlo. La URL, la biblioteca y los demás datos de procedencia son opcionales. Si no se conocen, puedes dejarlos vacíos y completarlos después. No necesitas un JSON junto al CSV, credenciales, Client ID ni Tenant. El archivo original no se modifica.

Archivo → Gestionar cachés locales… permite ver los inventarios guardados, cambiar su nombre, completar la procedencia, seleccionar uno y eliminarlo tras confirmar. Estado caché abre esa misma ventana. Borrar una caché no borra archivos de SharePoint ni otras cachés.

La cobertura indica cuánto se conoce del inventario:

- Completa: procede de una consulta completa acreditada por sus datos.
- Parcial: solo contiene una parte.
- Desconocida: no hay información suficiente para asegurar que contiene todos los archivos.

Puedes consultar las tres. Una lista muy larga no demuestra que la cobertura sea completa. Un CSV con cabeceras y sin filas puede ser válido; un archivo vacío de cero bytes no lo es. Si una caché está dañada o ha desaparecido, se deshabilita y se explica el motivo. El programa no inicia una consulta remota para reemplazarla.

Importar o seleccionar una caché no inicia sesión ni concede permisos. Sus metadatos describen de dónde salió, pero no autorizan a operar en SharePoint. Para abrir archivos o enviarlos a la papelera necesitas tu propia conexión al sitio correspondiente y las comprobaciones de identidad y permisos actuales. Una conexión a otro sitio no sirve para esos registros.

GUARDAR Y COMPARTIR UN CSV

Para compartir un inventario completo con otra persona:

1. Selecciona SharePoint y consulta la biblioteca sin filtros ni límite de archivos. Historial mínimo debe estar vacío o en 0.
2. Elige Archivo CSV o Ambos y una ruta de salida.
3. Espera a que termine correctamente.
4. Comparte el CSV. La otra persona podrá importarlo desde Archivo, elegir Caché local y buscar sin configurar SharePoint.

También puedes compartir un informe filtrado, pero solo incluirá las filas que cumplan los filtros y el máximo elegido. Ordenar las cabeceras o reciclar versiones después no reescribe los informes ya guardados.

El formato de salida está preparado para Excel en español: punto y coma, coma decimal y UTF-8 con BOM. Las columnas visibles de tamaños tienen hasta dos decimales. Las columnas auxiliares conservan bytes o MB originales, versiones, identificadores y la procedencia disponible. No las elimines si quieres volver a importar el archivo con su precisión.

Los textos que Excel podría interpretar como fórmulas se protegen al exportar. La importación recupera su texto sin ejecutarlo. Los informes antiguos se aceptan cuando su estructura es compatible; si no se puede comprobar el significado de sus tamaños o versiones, esos datos se mantienen como desconocidos en lugar de reinterpretarlos.

COPIAR Y ABRIR EL ARCHIVO

Copiar enlace construye la dirección completa con el dominio y la ruta del archivo, incluyendo espacios y acentos correctamente. Es una operación local y no concede acceso.

Abrir en navegador y el doble clic intentan mostrar el archivo con web=1. Necesitan una conexión propia verificada al sitio correspondiente. El navegador puede pedir que inicies sesión y algunos formatos o políticas pueden provocar una descarga en lugar de una vista previa.

ACCIONES DE PAPELERA

Cada fila ofrece Archivo completo y Rango de versiones. El botón Enviar archivos seleccionados a papelera permite actuar sobre varios archivos completos. Usa Ctrl o Mayús para seleccionarlos.

Archivo completo envía el archivo con todas sus versiones a la papelera. Rango de versiones permite elegir solo versiones anteriores, conservando la actual. Puedes abarcar todas las anteriores eligiendo el primer y el último extremo disponibles.

Antes de pedir confirmación, el programa consulta los archivos afectados en SharePoint, comprueba su identidad, biblioteca, permisos e historial actualizado. No vuelve a recorrer toda la biblioteca ni se basa únicamente en los tamaños guardados en la caché.

Para elegir un rango, usa Desde la versión y Hasta la versión. Los extremos están incluidos; para una sola versión selecciona la misma en ambos. Las versiones 4.2 y 4.10 se tratan como etiquetas distintas, no como números decimales. La versión actual no se puede seleccionar.

Cambiar el rango solo cambia la vista previa. Pulsa Revisar confirmación… para ver el nombre y la ruta, las versiones que se reciclarán y conservarán, el espacio potencialmente recuperable y el historial estimado después. La confirmación queda vinculada a las versiones exactas que se muestran.

Solo Confirmar reciclado autoriza la operación. Cancelar tiene el foco al abrir el diálogo. Escape, la X o Enter no confirman. Si cancelas antes de ejecutar, no se modifican el archivo, sus versiones, la tabla ni la caché.

Si el historial cambia después de la confirmación, la operación se detiene y tendrás que revisar los datos nuevos y confirmar otra vez. Si la cuenta no tiene permisos o la biblioteca instalada no permite reciclar esas versiones, se informa del problema. No se usa un borrado permanente como alternativa.

Detener durante un reciclado solicita parar las versiones pendientes. Una petición ya enviada puede terminar; cancelar no restaura lo que ya se haya reciclado. Las retenciones y el funcionamiento de la papelera pueden hacer que el espacio no se libere inmediatamente.

ACTUALIZACIÓN DESPUÉS DEL RECICLADO

Un archivo completo desaparece de los resultados cuando SharePoint confirma su reciclado. Si se reciclan versiones, se consulta de nuevo solo ese archivo para actualizar los recuentos, tamaños, fecha y versión actual con datos reales.

Se actualiza la caché correspondiente, se vuelven a aplicar los filtros, el orden y el máximo y se revisan los contadores finales. Si un archivo deja de cumplir los filtros, desaparece de la tabla. Si había un máximo, pueden entrar las siguientes coincidencias.

Los resultados parciales se tratan por archivo. Solo se cambian datos verificados. Si no se conoce el resultado, se avisa y se marca la información pendiente de actualizar o se invalida la caché afectada. No se repite el reciclado automáticamente.

El CSV que importaste y los informes guardados anteriormente no se reescriben. Las demás cachés siguen siendo inventarios de sus respectivas fechas.

ABRIR LA PAPELERA DE SHAREPOINT

Abrir papelera de reciclaje abre su página en el navegador. En Archivo → Preferencias… → Papelera de SharePoint puedes elegir la dirección automática o manual de cada nivel y restaurar la detección automática.

El primer nivel utiliza el sitio conectado. El segundo utiliza la raíz de la colección de sitios, que puede ser distinta si trabajas con un subsitio. Si no se conoce esa raíz, no se deduce a partir de un CSV.

Papelera que se abrirá por defecto permite elegir Primer nivel, Segundo nivel o Preguntar cada vez. Al preguntar puedes escoger uno o cancelar sin abrir el navegador.

El acceso al segundo nivel puede requerir permisos de administración de la colección de sitios. Configurar su dirección no concede esos permisos. Estas preferencias solo cambian la página que se abre: elegir el segundo nivel no envía los archivos directamente a él ni cambia las operaciones de reciclado.

Las direcciones manuales se guardan para su sitio o colección. Si usas un inventario local con sitio conocido, puedes abrir la página del primer nivel con la sesión del navegador. La importación no establece una conexión del programa ni demuestra que tengas acceso.

COMPROBAR LOS PERMISOS

En Archivo → Preferencias… → Diagnóstico de permisos puedes revisar la conexión, los permisos del sitio, la biblioteca y el archivo seleccionado, además del soporte de reciclado de versiones. Necesita una conexión propia ya establecida y utiliza esa sesión.

La comprobación es de lectura. Puedes cancelarla, copiar sus resultados y guardar el informe para revisarlo con TI. No concede permisos ni modifica archivos. Si no puede comprobar un dato, lo indica; una consulta fallida no demuestra por sí sola que el permiso esté denegado.

El informe puede incluir la versión de PowerShell y PnP, el método que falló, el código del servidor y el identificador de correlación. Puede ayudar a TI a localizar un error, pero no detecta necesariamente todas las políticas de retención o restricciones del sitio. No contiene el token ni las credenciales de la sesión.

DÓNDE SE GUARDAN LOS DATOS

La configuración se guarda en .archivos_pesados_gui.json junto al programa. Si no existe, se crea cuando se guarda la configuración, por ejemplo al buscar o salir. Recuerda los campos y las preferencias, pero no contiene contraseñas ni sustituye una conexión verificada. La carpeta debe permitir escritura.

Las cachés se guardan en el perfil del usuario:

- Windows: %LOCALAPPDATA%/ArchivosPesados/cache.
- Linux: $XDG_CACHE_HOME/ArchivosPesados/cache o ~/.cache/ArchivosPesados/cache.

En un ejecutable One File, PyInstaller extrae script.ps1 y los recursos incluidos a una carpeta temporal. Esa dirección puede cambiar en cada ejecución y se calcula al abrir el programa. No es una ruta fija del ordenador donde se creó el ejecutable. El script incluido se guarda en la configuración como script.ps1, sin conservar su antigua carpeta temporal.

Puedes escribir script.ps1 para usar el incluido. Los scripts externos y destinos CSV con ruta relativa se buscan junto al programa, aunque lo abras desde un acceso directo. Las rutas completas elegidas expresamente para archivos externos se respetan.

Los registros y checkpoints están en las carpetas registros y consultas_parciales, junto a la carpeta cache. Los datos persistentes no se guardan en la carpeta temporal de recursos de un ejecutable.

Las cachés tienen archivos internos CSV y JSON que el programa administra. No necesitas editarlos para importar o consultar un inventario. Una actualización fallida conserva la última caché válida cuando es posible; las consultas parciales se guardan aparte de las completas.

Para los checkpoints se utiliza SQLite, que viene incluido con Python y se incorpora al ejecutable. Es una base de datos local en archivos .sqlite3: no requiere SQL Server ni instalar un servidor. Guarda los lotes confirmados para poder recuperarlos; no acelera las peticiones a SharePoint. Las cachés de inventarios siguen utilizando sus CSV y metadatos JSON.

Estos archivos pueden contener nombres y rutas de la empresa. La aplicación no los cifra. Guárdalos y compártelos siguiendo las normas de tu organización. Los inventarios compartidos no llevan sesiones, contraseñas ni tokens.

RENDIMIENTO CON 500.000 REGISTROS

Consultar un inventario y mostrar todas sus filas son trabajos distintos. La caché activa se puede reutilizar en búsquedas consecutivas sin volver a leer y preparar todo el CSV. La primera consulta después de reiniciar o cambiar de inventario sigue necesitando cargarlo y validarlo.

Estas son las medidas de desarrollo conservadas, obtenidas con datos ficticios en Linux, Python 3.13 y Xvfb:

- Con 100.000 registros, la importación pasó de 22,87 a 9,86 segundos y una consulta local consecutiva de 13,39 a 0,41 segundos.
- Con 500.000 registros, la importación pasó de 115,67 a 49,67 segundos y una consulta local consecutiva de 67,99 a 2,54 segundos.

Esas consultas consecutivas partían de un inventario ya cargado y válido. Los tiempos no incluyen dibujar todas las filas.

Mostrar 500.000 filas en ttk.Treeview pasó de 176,28 a 128,46 segundos: seguía tardando unos dos minutos y ocho segundos. El programa conserva las filas completas; no utiliza una tabla virtual. Aunque las añade por lotes, con ese volumen puede haber pausas y un consumo alto de memoria.

El pico de memoria del proceso completo pasó de 3.747,54 a 2.910,98 MiB con 500.000 registros, unos 2,84 GiB. Con 100.000 pasó de 720,07 a 627,88 MiB. Son máximos del proceso completo, no solo del inventario.

Para trabajar con una biblioteca grande, usa filtros y Máximo de archivos. Por ejemplo, ordenar por tamaño total de mayor a menor y poner un máximo de 100 muestra hasta cien de los archivos más grandes que cumplan los filtros. Los demás registros siguen en el inventario y puedes consultarlos cambiando los criterios.

Estas cifras sirven como referencia, no como garantía para el equipo del trabajo o una consulta real a SharePoint. El disco, la memoria y la versión de Windows pueden cambiar los tiempos. Las pruebas simuladas tampoco confirman los permisos, MFA o el reciclado del sitio de la empresa.

SI ALGO NO FUNCIONA

Si no se habilita Ejecutar búsqueda, comprueba primero el origen. Con SharePoint necesitas conectar y seleccionar una biblioteca válida. Con Caché local necesitas seleccionar un inventario válido; no basta con haberlo importado.

Si los contadores no avanzan en una consulta remota, busca en Registro el resumen Progreso remoto verificado o La consulta no proporcionó progreso remoto. Revisa también que se estén utilizando el script y los módulos actualizados. Un informe recibido sin eventos solo permite contar sus registros al prepararlos.

Si aparece «No se encuentra un parámetro que coincida con -ListName», revisa qué script está seleccionado y copia el error completo de Registro. Puede haber diferencias entre sus parámetros y los que admite el adaptador.

Si aparece un error de PnP.PowerShell, abre el mismo ejecutable configurado en la GUI y comprueba con TI que el módulo esté instalado y sea compatible con esa versión y con tu cuenta. Instalarlo en otro PowerShell o con otro usuario puede no resolverlo.

Si aparece acceso denegado, usa el diagnóstico de permisos y entrega el informe a TI. El programa no puede concederlos ni eludir las restricciones de SharePoint.

Si un informe no se puede leer o una caché está dañada, conserva el archivo original y revisa el motivo en Registro. Puedes elegir otro inventario o hacer una nueva consulta remota cuando tengas conexión. Una celda vacía no debe rellenarse con cero para evitar el aviso.

Si no se puede guardar, comprueba los permisos de la carpeta de destino. Copiar registro permite llevarte el mensaje para revisarlo.

ARCHIVOS DEL PROGRAMA

El lanzador es archivos_pesados_gui.py y la consulta incluida es script.ps1. La carpeta aplicacion contiene el resto del código, organizado en español:

- interfaz: ventanas, controles, ayudas y documentación integrada.
- servicios: conexión y sesión de PowerShell, consultas, progreso, cachés y papelera.
- nucleo: cálculos de tamaños, filtros, ordenación, estados y rangos de versiones.
- almacenamiento: lectura y escritura de CSV, JSON y configuración.
- utilidades: formato, fechas y enlaces.

La carpeta tests contiene las pruebas y docs los informes de desarrollo. Los datos ficticios están en datos_prueba y no forman parte del uso normal. La carpeta distribucion corresponde al paquete preparado para entregar; editar el código fuente no actualiza automáticamente ese paquete ni un ejecutable que ya se hubiera creado.

Para trabajar con esta copia actualizada desde el código fuente, conserva juntos el lanzador, aplicacion y script.ps1. El texto de esta ayuda está incluido en el programa y no depende de abrir el README.

REFERENCIA DE LAS COLUMNAS Y LOS FILTROS

A continuación se recogen las mismas definiciones que aparecen al dejar el ratón sobre las cabeceras y los filtros. Sirven para consultar las fórmulas y los ejemplos sin volver a la pantalla de búsqueda.


BUSCAR EN ESTA AYUDA

Estas instrucciones se refieren a Ayuda → Documentación dentro del programa. En el manual HTML puedes usar también el buscador de tu navegador.

Escribe una palabra o una frase en Buscar en la ayuda y pulsa Enter o Buscar. Ctrl+F lleva el foco a ese campo. La búsqueda recorre el texto completo, no solo el índice, e ignora mayúsculas y tildes: depuracion encuentra depuración.

El selector muestra la sección y un fragmento de cada coincidencia. Elige un resultado o utiliza Anterior y Siguiente. Las coincidencias se resaltan en el texto; Ver sección te lleva al comienzo del apartado. Los resultados encontrados en títulos aparecen antes que los del resto del texto.

También se reconocen términos habituales equivalentes, como timeout y tiempo de espera, debug y depuración, throttling y limitación del servidor, o access denied y acceso denegado. Puedes buscar un mensaje de error completo.

Limpiar borra la búsqueda y el resaltado. Escape limpia si hay una búsqueda; si el campo está vacío, cierra la ayuda. El índice y su botón de regreso siguen funcionando. No necesitas conexión ni iniciar sesión.

En la raíz del proyecto está MANUAL_USUARIO.html, con los capítulos y las capturas. Puedes abrirlo en el navegador sin Internet e imprimirlo. Si solo tienes acceso a la vista de código de GitHub, utiliza MANUAL_USUARIO.txt: contiene el texto limpio para copiarlo y pegarlo en Word, sin etiquetas ni bloques de imágenes. Las capturas son de la interfaz real con datos ficticios; no demuestran una conexión al SharePoint de la empresa.

SITIOS Y BIBLIOTECAS

Un sitio es la dirección de trabajo de SharePoint y una biblioteca es uno de sus conjuntos de documentos. La URL del sitio se escribe en Conexión segura; la biblioteca se elige después de conectar. No pegues la URL de un archivo en el campo del sitio.

Si necesitas otro sitio, cambia la URL y vuelve a comprobar la conexión. Después selecciona una de las bibliotecas devueltas. Escribir un nombre que no está en la lista no habilita la búsqueda remota. Si falta una biblioteca, comprueba el sitio y consulta a su responsable si tu cuenta tiene acceso.

EJEMPLOS DE CONSULTAS REMOTAS

Todos los nombres y tamaños de estos ejemplos son ficticios. El sitio https://empresa-ejemplo.invalid/sites/Pruebas no es una dirección de trabajo: sustitúyelo por la que te facilite tu organización.

Para localizar los archivos más grandes, conecta a una biblioteca, deja Historial mínimo en 0.0, elige Tam. total (MB), Mayor a menor / Z–A y Máximo de archivos 10. Pulsa Ejecutar búsqueda. Verás hasta diez archivos, contando la versión actual y las anteriores en su tamaño total.

Para buscar documentos con muchas versiones, escribe 100 en el mínimo del número de versiones. Puedes añadir pdf en Extensiones y limitar a 25 resultados. Un archivo con 100 versiones totales tiene 99 anteriores y una actual.

Para estudiar historiales que ocupan más que la versión actual, empieza ordenando por Diferencia Total de mayor a menor. Por ejemplo, un actual de 100 MB con 500 MB de versiones anteriores tiene 600 MB de historial completo y 500 MB de diferencia. Compara los dos tamaños en el detalle. No hay un filtro automático que compare ambos campos entre sí: un mínimo de diferencia por sí solo no garantiza esa relación para todos los archivos.

Para una biblioteca de más de 100.000 archivos, puedes comenzar con Máximo de archivos 100 para no llenar la tabla. Ese máximo limita lo que se presenta, no acorta necesariamente el escaneo remoto: primero se obtiene el inventario, se filtra y se ordena. Si quieres compartir el inventario completo, deja todos los filtros y el máximo vacíos, o Historial mínimo en 0, y guarda el CSV al terminar.

CONSULTAS LOCALES SIN CONEXIÓN

Si un compañero te entrega un CSV compatible, impórtalo desde Archivo, elige Caché local en Origen de los datos y selecciona su nombre. Puedes buscar por nombre, extensión, tamaños, versiones y fechas, ordenar y exportar sin introducir datos de conexión.

Encontrados y Procesados se refieren a los registros examinados del inventario, no a archivos que se estén comprobando ahora en SharePoint. Si un CSV tiene 250 registros y solo 12 cumplen los filtros, el contador puede indicar 250 examinados y la tabla 12 resultados.

La cobertura parcial o desconocida no impide consultar. Sí debes tenerla en cuenta para interpretar la ausencia de un archivo: que no figure en ese inventario no demuestra que no exista en la biblioteca actual.

PREFERENCIAS DEL PROGRAMA

Abre Archivo → Preferencias… y elige una pestaña:

- Cálculo de tamaños: decide si la columna Historial incluye la versión actual. La nota de la ventana explica por qué el historial anterior puede ser cero o menor que el tamaño actual.
- Papelera de SharePoint: configura las direcciones de ambos niveles y cuál quieres abrir por defecto. No cambia dónde se envían los archivos al reciclarlos.
- Diagnóstico de permisos: comprueba los datos accesibles con tu sesión actual, sin modificar archivos.
- Depuración: permite activar Debug visible, el registro detallado en disco y el desplazamiento automático.

Guardar preferencias aplica los cambios; Cancelar, Escape y la X descartan lo que no hayas guardado. Durante una consulta puedes cambiar las opciones de Depuración; las demás pestañas quedan deshabilitadas hasta que termine. Las preferencias de tamaños se aplican al inventario disponible sin volver a consultar SharePoint.

DIAGNÓSTICO POR SÍNTOMAS

TIEMPO DE ESPERA AGOTADO O TIMEOUT

Puedes ver «La petición de sesión agotó su tiempo de espera», «Inactividad efectiva» o «Petición sin terminar». Son límites distintos: no indican por sí solos si el problema está en la red, en SharePoint o en una petición concreta.

Revisa la fase y la hora del último avance y copia el registro antes de cerrar. Si hay un checkpoint, puedes recuperar sus resultados parciales. Si la sesión quedó interrumpida, conecta de nuevo antes de repetir una consulta remota. Si ocurre siempre en la misma fase, entrega el diagnóstico a TI. No repitas automáticamente un reciclado cuyo resultado sea incierto.

EL CONTADOR NO CAMBIA

Comprueba Sin avance, Estado y Fase. Una espera de SharePoint o una operación sobre un historial grande puede detener temporalmente los números. En caché local, la carga y validación iniciales pueden terminar antes de que comience el recorrido de archivos.

Busca en Registro «Progreso remoto verificado» o «La consulta no proporcionó progreso remoto». Si se utiliza un script anterior sin eventos, no hay un recuento en vivo de SharePoint. Revisa las versiones del script y del programa; si el problema persiste, comparte ese resumen y la fase con quien mantenga la aplicación.

LA VENTANA PARECE BLOQUEADA

Una tabla con cientos de miles de filas puede tardar mucho en dibujarse aunque el inventario ya esté preparado. Espera a que termine el lote actual y usa Detener si necesitas cancelar. En la siguiente búsqueda, aplica filtros y un máximo menor. Si la ventana sigue sin responder, anota la fase y el volumen; no des por supuesto que una operación de papelera quedó sin ejecutar por cerrar la ventana.

ERROR DE AUTENTICACIÓN

Revisa URL, Client ID, Tenant y el método de inicio de sesión. DeviceLogin necesita Tenant y algunos métodos pueden estar restringidos por la empresa. Si aparece «Client ID obligatorio», introduce el identificador de la aplicación que te haya facilitado TI, no el de tu usuario. Si se solicita aprobación o MFA no termina, TI debe revisar el registro de la aplicación y las políticas de acceso. No desactives MFA ni otras medidas para evitar el error.

SESIÓN DE POWERSHELL INTERRUMPIDA

«El proceso PowerShell terminó inesperadamente» indica que se ha perdido el proceso de la sesión. Conserva Registro y comprueba la conexión de nuevo. Si hay un checkpoint puedes recuperar lo guardado. En una operación de papelera, comprueba el estado real de los archivos antes de decidir qué hacer: el cierre del proceso no demuestra que SharePoint no recibiera la petición.

PNP.POWERSHELL NO DISPONIBLE

Si aparece «The specified module 'PnP.PowerShell' was not loaded», comprueba el módulo desde el mismo PowerShell y la misma cuenta que usa la GUI. Puede faltar, estar instalado para otro usuario o ser incompatible con la versión elegida. Solicita a TI su instalación o revisión; no cambies políticas de ejecución ni copies DLL al azar. El ejecutable de Python no incorpora automáticamente PowerShell ni PnP.PowerShell.

POWERSHELL NO ENCONTRADO

El aviso «PowerShell no encontrado» pide revisar el campo PowerShell. Escribe pwsh o selecciona la ruta completa de pwsh.exe. Comprueba con TI dónde está instalado. Las consultas locales siguen disponibles sin él.

ACCESO DENEGADO O ACCESS DENIED

Un «Access denied», «E_ACCESSDENIED» o un rechazo de permisos puede deberse al usuario, a la aplicación autenticada o a una restricción del recurso. No son diagnósticos intercambiables.

Selecciona el archivo afectado y abre Preferencias → Diagnóstico de permisos. Comprueba y exporta el informe para TI. Indica si el error ocurre al leer, consultar versiones o reciclar. No intentes elevar permisos ni utilizar una eliminación permanente como alternativa.

BIBLIOTECA NO ENCONTRADA

Si la lista no contiene la biblioteca esperada o aparece «Biblioteca obligatoria», revisa primero la URL del sitio. Vuelve a cargar las bibliotecas y selecciona una devuelta por la conexión. Un sitio distinto o permisos insuficientes son posibles causas, no una confirmación de que la biblioteca se haya eliminado. Su responsable puede comprobar el nombre y tu acceso.

PROBLEMAS DE CONECTIVIDAD

Si la conexión o una petición fallan, comprueba la red y si tu empresa exige VPN o proxy. Revisa si puedes abrir el sitio autorizado desde el navegador. Que el navegador funcione no descarta diferencias en la conexión de PowerShell. Si el error persiste, entrega la hora, fase y diagnóstico a TI. Puedes continuar consultando un inventario local válido.

THROTTLING O LIMITACIÓN DEL SERVIDOR

SharePoint puede devolver 429 o 503 y pedir esperar antes de otra lectura. El progreso muestra la espera y los reintentos previstos. Deja que termine el plazo indicado; pulsar Ejecutar varias veces no acelera la consulta. Si se alcanza el límite de reintentos, conserva el checkpoint. Si ocurre con frecuencia, consulta a TI antes de volver a lanzar recorridos grandes. No se repiten automáticamente las operaciones de reciclado.

ERROR INDIVIDUAL AL LEER UN ARCHIVO

Copia el mensaje de Registro, la fase y la ruta afectada si puedes compartirla. El archivo puede haber cambiado, desaparecido o quedado inaccesible, pero hace falta el error concreto para saberlo. El recorrido progresivo puede interrumpirse ante un fallo de lectura y conservar un inventario parcial; no se garantiza que omita el archivo y siga con todos los demás. Revisa cobertura y resultado antes de considerar completo el informe.

CSV INCOMPLETO O NO VÁLIDO

Un archivo de cero bytes, una fila sin ruta o unas columnas incoherentes no forman un inventario válido. Conserva el original y solicita un CSV nuevo si procede. Un CSV parcial válido sí se puede importar; su cobertura debe seguir siendo parcial o desconocida. Un archivo con cabeceras y cero registros no es lo mismo que uno vacío. No añadas filas ni tamaños ficticios para que se acepte.

CONSULTA CANCELADA

Espera a que la aplicación confirme la cancelación. Si muestra que la conexión continúa activa, puedes buscar otra vez sin autenticarte. Los resultados parciales no sustituyen una caché completa. Recuperar resultados parciales permite exportar los lotes confirmados; una importación o exportación local cancelada no desconecta la sesión de SharePoint.

CACHÉ INEXISTENTE, DESACTUALIZADA O INCOMPATIBLE

Si aparece «Caché no disponible», selecciona otra válida o importa un CSV compatible. Si se detectan archivos internos dañados o datos pendientes tras una operación incierta, el programa puede bloquear ese inventario. No edites sus archivos internos para eludir la comprobación. Conserva el original importado y, si necesitas datos actuales, realiza una consulta remota cuando dispongas de conexión. Eliminar una caché del gestor no elimina archivos de SharePoint.

LA PAPELERA RECHAZA LA OPERACIÓN

Revisa el diagnóstico y la confirmación. Permisos insuficientes, soporte de reciclado de versiones no disponible o cambios en el historial requieren actuaciones distintas. Si la operación se rechazó antes de modificar nada, no se presenta como un reciclado parcial. Si hubo cambios verificados, solo se actualizan esos archivos. Ante un resultado incierto, consulta primero su estado; no repitas el reciclado a ciegas. TI deberá revisar las restricciones que la aplicación no pueda resolver.

LOS TAMAÑOS NO COINCIDEN CON SHAREPOINT

Comprueba qué se está comparando: versión actual, historial anterior o historial completo. Revisa la preferencia del historial, la fecha del inventario y la unidad usada: aquí 1 MB son 1.048.576 bytes. La pantalla redondea a dos decimales, pero calcula con valores originales. Retención y papelera también pueden afectar al espacio que SharePoint anuncia como liberado. Si falta un tamaño, queda vacío; no se supone que sea cero. Ante una diferencia negativa o un total incoherente, conserva los datos y revisa su origen con el responsable.

PREGUNTAS FRECUENTES

¿Necesito conectarme para consultar un CSV?

No. Impórtalo, selecciona Caché local y el inventario. Puedes buscar, ordenar y exportar sin configurar SharePoint.

¿Por qué Encontrados es mayor que los resultados de la tabla?

Los contadores siguen los archivos examinados. La tabla muestra los que cumplen los filtros y el máximo elegido. No tienen por qué coincidir.

¿El máximo de 100 evita consultar una biblioteca entera?

No necesariamente. El máximo se aplica después de obtener, filtrar y ordenar los datos. Sirve para elegir los resultados que se muestran y exportan.

¿Puedo filtrar solo por nombre?

Sí. Deja los demás campos vacíos o Historial mínimo en 0. No hace falta indicar un máximo porque hayas indicado un mínimo.

¿Diferencia Total cambia si excluyo la actual del historial?

No. Cambia la columna Historial y su filtro, pero Diferencia Total sigue representando las versiones anteriores. Total y recuentos tampoco cambian.

¿Puedo borrar todas las versiones?

Archivo completo recicla el archivo con todas sus versiones. Si eliges Rango de versiones puedes abarcar todas las anteriores, pero la actual siempre se conserva.

¿Un CSV de otra persona me permite borrar sus archivos?

No. Para modificar SharePoint debes conectarte con tu propia cuenta al sitio correcto y tener permisos. El inventario no los concede.

¿Recuperar resultados parciales recupera archivos de la papelera?

No. Exporta registros confirmados de una consulta interrumpida. Para restaurar un archivo debes usar la papelera de SharePoint con los permisos correspondientes.

¿Tengo que usar Debug para ver los contadores?

No. Los contadores y los checkpoints funcionan sin Debug. Actívalo solo si necesitas más detalle para investigar un problema.

¿Por qué 150,20 se ve como 150,2?

Se eliminan ceros decimales innecesarios. Es el mismo valor; los cálculos conservan su precisión original.

¿Puedo cerrar con la X después de actualizar el programa?

Si la bandeja está activa, la X puede limitarse a ocultar la ventana. Usa Archivo → Salir y abre de nuevo para cargar el código actualizado.

¿El manual corresponde al ejecutable que ya tenía?

Este manual describe la revisión del código fuente indicada en su portada. Un ejecutable anterior no se actualiza al cambiar los archivos Python. Debe compararse su versión antes de dar por disponibles estas funciones.

GLOSARIO

Biblioteca: conjunto de documentos de un sitio de SharePoint.
Caché o inventario local: copia de los datos de una consulta, correspondiente a una fecha.
Cobertura: indicación de si el inventario es completo, parcial o de alcance desconocido.
Client ID: identificador de la aplicación registrada, no de la persona que inicia sesión.
Tenant: organización de Microsoft 365 en la que se autentica la cuenta.
Versión actual: copia del archivo que se utiliza en este momento.
Versiones anteriores: copias históricas del archivo.
Historial completo: versión actual y todas las anteriores, sin duplicarlas.
Diferencia Total: espacio ocupado por las versiones anteriores.
MB: unidad de tamaño que este programa calcula como 1.048.576 bytes.
MFA: comprobación adicional de identidad durante el inicio de sesión.
Sesión: conexión de trabajo mantenida por el programa para las operaciones remotas.
Timeout: finalización de una espera por haber alcanzado su límite.
Throttling: petición del servidor de reducir el ritmo o esperar antes de seguir.
Debug: nivel de detalle utilizado para investigar cómo se ejecuta una operación.
Registro: mensajes de actividad y diagnóstico del programa.
Checkpoint: archivo de recuperación con los lotes confirmados de una consulta.
CSV: archivo de texto con filas y columnas, utilizado para compartir inventarios.
Papelera de segundo nivel: nivel de recuperación que puede requerir administración de la colección.


AYUDAS DE LAS CABECERAS DE RESULTADOS


ACCIONES DE PAPELERA
Acciones sobre el archivo: archivo completo, rango de versiones anteriores que puede abarcar todas las anteriores conservando la actual. Se comprueban datos actuales en SharePoint y se solicita confirmación; seleccionar una fila no ejecuta operaciones. Disponibles con resultados remotos o locales solo tras verificar la conexión propia al mismo sitio y biblioteca. Los metadatos importados son informativos; se comprueban identidad y permisos actuales en SharePoint.

NOMBRE DEL ARCHIVO
Nombre del archivo almacenado en SharePoint, incluida su extensión.
Pulsa para ordenar alfabéticamente; otro clic invierte el orden.

Origen: datos recuperados de SharePoint o de la instantánea CSV local, según el origen elegido. La caché es un inventario histórico (propio o importado) de su fecha original; no autentica al usuario ni concede acceso.
Una celda vacía representa un valor desconocido, no un valor igual a cero.

NÚMERO DE VERSIONES TOTALES
Número total de versiones del archivo, incluida la versión actual.

Número de versiones totales = Número de versiones anteriores + 1
Ejemplo: 19 anteriores + 1 actual = 20 versiones totales.
La actual se verifica y cuenta exactamente una vez. Pulsa para ordenar por cantidad.

Origen: datos recuperados de SharePoint o de la instantánea CSV local, según el origen elegido. La caché es un inventario histórico (propio o importado) de su fecha original; no autentica al usuario ni concede acceso.
Una celda vacía representa un valor desconocido, no un valor igual a cero.

TAMAÑO ACTUAL (MB)
Espacio ocupado exclusivamente por la versión actual del archivo.
No incluye el tamaño de las versiones anteriores. Pulsa para ordenar por tamaño actual.

Origen: datos recuperados de SharePoint o de la instantánea CSV local, según el origen elegido. La caché es un inventario histórico (propio o importado) de su fecha original; no autentica al usuario ni concede acceso.
1 MB equivale a 1.048.576 bytes.
Los cálculos, filtros y ordenaciones usan los valores originales antes de redondear.
Presentación: máximo dos decimales, sin ceros decimales innecesarios.
Una celda vacía representa un valor desconocido, no un valor igual a cero.

TAMAÑO HISTORIAL COMPLETO (MB)
Espacio del conjunto completo de versiones, incluida la actual.

Tamaño historial completo = Tamaño actual
    + Suma del tamaño de todas las versiones anteriores
Ejemplo: 1024 MB + 19456 MB = 20480 MB.
La versión actual se cuenta una sola vez. Pulsa para ordenar por historial completo.

Origen: datos recuperados de SharePoint o de la instantánea CSV local, según el origen elegido. La caché es un inventario histórico (propio o importado) de su fecha original; no autentica al usuario ni concede acceso.
1 MB equivale a 1.048.576 bytes.
Los cálculos, filtros y ordenaciones usan los valores originales antes de redondear.
Presentación: máximo dos decimales, sin ceros decimales innecesarios.
Una celda vacía representa un valor desconocido, no un valor igual a cero.

TAMAÑO TOTAL (MB)
Espacio total ocupado por el archivo y todas sus versiones.

Tamaño total = Tamaño historial completo
Ejemplo: historial completo 20480 MB = total 20480 MB.
Columna conservada por compatibilidad: no vuelve a sumar el tamaño de la actual. Pulsa para ordenar por tamaño total.

Origen: datos recuperados de SharePoint o de la instantánea CSV local, según el origen elegido. La caché es un inventario histórico (propio o importado) de su fecha original; no autentica al usuario ni concede acceso.
1 MB equivale a 1.048.576 bytes.
Los cálculos, filtros y ordenaciones usan los valores originales antes de redondear.
Presentación: máximo dos decimales, sin ceros decimales innecesarios.
Una celda vacía representa un valor desconocido, no un valor igual a cero.

DIFERENCIA TOTAL (MB)
Espacio ocupado exclusivamente por las versiones anteriores.

Diferencia Total = Tamaño del historial completo − Tamaño actual
Ejemplo: 20480 MB − 1024 MB = 19456 MB.
Permite localizar historiales pesados y estimar el espacio potencialmente recuperable. La liberación efectiva depende de las políticas de retención y de la papelera de SharePoint.
El resultado nunca debe ser negativo: una inconsistencia se informa, sin valor absoluto ni sustitución por cero. Pulsa para ordenar por esta diferencia.

Origen: datos recuperados de SharePoint o de la instantánea CSV local, según el origen elegido. La caché es un inventario histórico (propio o importado) de su fecha original; no autentica al usuario ni concede acceso.
1 MB equivale a 1.048.576 bytes.
Los cálculos, filtros y ordenaciones usan los valores originales antes de redondear.
Presentación: máximo dos decimales, sin ceros decimales innecesarios.
Una celda vacía representa un valor desconocido, no un valor igual a cero.
Independientemente de la preferencia: Diferencia Total = tamaño total − tamaño actual.

FECHA DE MODIFICACIÓN
Fecha y hora de la última modificación registrada para el archivo.
Se presenta en la zona horaria local configurada en el equipo. Las fechas con zona se convierten a ella; las fechas sin zona se interpretan como locales. Pulsa para ordenar por fecha; los desconocidos quedan al final.

Origen: datos recuperados de SharePoint o de la instantánea CSV local, según el origen elegido. La caché es un inventario histórico (propio o importado) de su fecha original; no autentica al usuario ni concede acceso.
Una celda vacía representa un valor desconocido, no un valor igual a cero.
La zona horaria es la configurada en el equipo y su desfase puede variar con los cambios estacionales.

RUTA SHAREPOINT
Ruta del archivo dentro de SharePoint.
Copiar enlace y Abrir en navegador construyen la dirección completa con la URL del sitio. Pulsa para ordenar por ruta.

Origen: datos recuperados de SharePoint o de la instantánea CSV local, según el origen elegido. La caché es un inventario histórico (propio o importado) de su fecha original; no autentica al usuario ni concede acceso.
Una celda vacía representa un valor desconocido, no un valor igual a cero.

AYUDA DE LOS FILTROS DE TAMAÑOS Y VERSIONES

Historial completo mínimo (MB): actual más todas las anteriores, sin duplicar la actual.
Tamaño historial completo = Tamaño actual
    + Suma del tamaño de todas las versiones anteriores
Ejemplo: 1024 MB + 19456 MB = 20480 MB.
Límite inclusivo y no negativo; vacío o 0 desactivan este mínimo, incluso para tamaños desconocidos. No se convierten los desconocidos en cero.
1 MB equivale a 1.048.576 bytes.
Los cálculos, filtros y ordenaciones usan los valores originales antes de redondear.
Presentación: máximo dos decimales, sin ceros decimales innecesarios.
Un tamaño desconocido no cumple un filtro numérico activo.

Número mínimo de versiones totales, incluida la actual.
Número de versiones totales = Número de versiones anteriores + 1
Ejemplo: 19 anteriores + 1 actual = 20 totales. Límite inclusivo: entero desde 0. Un archivo existente tiene al menos una versión total. Vacío: sin mínimo.

Número máximo de versiones totales, incluida la actual.
Número de versiones totales = Número de versiones anteriores + 1
Ejemplo: máximo 1 selecciona archivos sin versiones anteriores. Límite inclusivo: entero desde 0, igual o mayor que el mínimo si se indica. Vacío: sin máximo.

Diferencia mínima (MB): espacio exclusivo de versiones anteriores.
Diferencia Total = Tamaño del historial completo − Tamaño actual
Ejemplo: 20480 MB − 1024 MB = 19456 MB.
Límite inclusivo, admite punto o coma y no admite negativos. Vacío: sin mínimo.
1 MB equivale a 1.048.576 bytes.
Los cálculos, filtros y ordenaciones usan los valores originales antes de redondear.
Presentación: máximo dos decimales, sin ceros decimales innecesarios.
Un valor desconocido no cumple un filtro numérico activo.

Diferencia máxima (MB): espacio exclusivo de versiones anteriores.
Diferencia Total = Tamaño del historial completo − Tamaño actual
Ejemplo: máximo 0 selecciona diferencia cero.
Límite inclusivo, admite punto o coma y no admite negativos; debe ser igual o mayor que el mínimo si se indica. Vacío: sin máximo.
1 MB equivale a 1.048.576 bytes.
Los cálculos, filtros y ordenaciones usan los valores originales antes de redondear.
Presentación: máximo dos decimales, sin ceros decimales innecesarios.
Un valor desconocido no cumple un filtro numérico activo."""
