/** Spanish for every text of the interface, keyed by its English text. See i18n/index.ts. */
export const es: Record<string, string> = {
  // Header, theme, language
  'Weather-aware truck routing': 'Rutas de camión según el clima',
  'Dark theme': 'Tema oscuro',
  'Switch to the light theme': 'Cambiar al tema claro',
  'Switch to the dark theme': 'Cambiar al tema oscuro',
  'Switch to English': 'Cambiar a inglés',
  'Switch to Spanish': 'Cambiar a español',
  Map: 'Mapa',
  'Loading map…': 'Cargando el mapa…',
  'Enter a trip and Haulcast will compare three truck routes by weather risk and travel time.':
    'Ingresa un viaje y Haulcast comparará tres rutas de camión por riesgo del clima y tiempo de viaje.',

  // Form
  Origin: 'Origen',
  Destination: 'Destino',
  Departure: 'Salida',
  'Load (lb)': 'Carga (lb)',
  'Weather point every': 'Punto de clima cada',
  '{miles} miles': '{miles} millas',
  'Start typing a city (e.g. Dallas)': 'Escribe una ciudad (p. ej. Dallas)',
  'Start typing a city (e.g. Denver)': 'Escribe una ciudad (p. ej. Denver)',
  'Your time zone ({zone}). The forecast is read for the time the truck reaches each point.':
    'Tu zona horaria ({zone}). El pronóstico se lee para la hora en que el camión llega a cada punto.',
  'Gross weight {gross} is over the {limit} legal limit (max load {max}). The trip is still planned.':
    'El peso bruto de {gross} supera el límite legal de {limit} (carga máxima {max}). El viaje se planea igual.',
  'Gross weight {gross} with the empty truck ({empty}); legal limit {limit}.':
    'Peso bruto de {gross} con el camión vacío ({empty}); límite legal {limit}.',
  'Plan trip': 'Planear viaje',
  'Planning trip…': 'Planeando el viaje…',
  'Choose A and B on the map': 'Elegir A y B en el mapa',
  'Pick the origin on the map': 'Elegir el origen en el mapa',
  'Use my location as the origin': 'Usar mi ubicación como origen',
  'Finding your location…': 'Buscando tu ubicación…',
  'Location permission was denied. Allow it in your browser, or type the origin.':
    'Se denegó el permiso de ubicación. Permítelo en tu navegador, o escribe el origen.',
  'Finding your location took too long. Try again, or type the origin.':
    'Encontrar tu ubicación tardó demasiado. Inténtalo de nuevo, o escribe el origen.',
  'This browser cannot tell where you are. Type the origin instead.':
    'Este navegador no puede saber dónde estás. Escribe el origen.',
  'You are outside the US and Canada, where Haulcast plans routes. Type the origin instead.':
    'Estás fuera de Estados Unidos y Canadá, donde Haulcast planea rutas. Escribe el origen.',
  'Your location is not available right now. Try again, or type the origin.':
    'Tu ubicación no está disponible ahora. Inténtalo de nuevo, o escribe el origen.',
  'Pick the destination on the map': 'Elegir el destino en el mapa',
  'Suggested cities': 'Ciudades sugeridas',
  'Suggestions are not available now. You can type the whole place.':
    'Las sugerencias no están disponibles ahora. Puedes escribir el lugar completo.',
  'No cities found. Check the spelling.': 'No se encontraron ciudades. Revisa la ortografía.',
  'Searching…': 'Buscando…',
  'No cities found.': 'No se encontraron ciudades.',
  '1 suggestion available. Use the up and down arrows to choose.':
    'Hay 1 sugerencia. Usa las flechas arriba y abajo para elegir.',
  '{count} suggestions available. Use the up and down arrows to choose.':
    'Hay {count} sugerencias. Usa las flechas arriba y abajo para elegir.',

  // Gusts, the Now button and similar routes
  Now: 'Ahora',
  'Count wind gusts as wind': 'Contar las ráfagas como viento',
  'The risk table speaks of wind. By default it reads the wind speed; with this on, a gust stronger than the wind is read instead.':
    'La tabla de riesgo habla de viento. Por defecto lee la velocidad del viento; con esto activado, lee la ráfaga cuando es más fuerte.',
  'gusts {gust}': 'ráfagas {gust}',
  'The wind risk counts gusts: where a gust is stronger than the wind, the risk table reads the gust.':
    'El riesgo del viento cuenta las ráfagas: donde una ráfaga es más fuerte que el viento, la tabla de riesgo lee la ráfaga.',
  and: 'y',
  'Routes {ids} are nearly the same trip: they differ by at most {miles} and {time}, so their numbers are close.':
    'Las rutas {ids} son casi el mismo viaje: se diferencian como mucho en {miles} y {time}, por eso sus números se parecen.',

  // Validation
  'Enter where the trip starts.': 'Escribe dónde empieza el viaje.',
  'Enter where the trip ends.': 'Escribe dónde termina el viaje.',
  'Use at most 200 characters.': 'Usa 200 caracteres como máximo.',
  'Choose a departure date and time.': 'Elige la fecha y la hora de salida.',
  'Departure cannot be in the past.': 'La salida no puede estar en el pasado.',
  'Departure must be within the next 7 days.': 'La salida debe ser dentro de los próximos 7 días.',
  'Enter the load weight in pounds.': 'Escribe el peso de la carga en libras.',
  'The load must be between 1 and {max} lb.': 'La carga debe estar entre 1 y {max} lb.',

  // Picking on the map
  'Click the map to set the origin (A).': 'Haz clic en el mapa para fijar el origen (A).',
  'Click the map to set the destination (B).': 'Haz clic en el mapa para fijar el destino (B).',
  'Then you will pick the destination (B).': 'Después elegirás el destino (B).',
  'Finding the nearest town…': 'Buscando el pueblo más cercano…',
  'Pick a point in the US or Canada.': 'Elige un punto en Estados Unidos o Canadá.',
  Cancel: 'Cancelar',

  // Risk levels
  Low: 'Bajo',
  Moderate: 'Moderado',
  High: 'Alto',
  Severe: 'Severo',
  'No Travel': 'No viajar',
  'No forecast': 'Sin pronóstico',
  'Risk legend': 'Leyenda de riesgo',
  'Risk level': 'Nivel de riesgo',
  'Dots:': 'Puntos:',
  'risk when the truck arrives.': 'riesgo cuando llega el camión.',
  'Shaded area:': 'Área sombreada:',
  'risk at the time on the slider.': 'riesgo a la hora del deslizador.',

  // Recommendation and cards
  Recommended: 'Recomendada',
  'Route {id}': 'Ruta {id}',
  Detour: 'Desvío',
  Routes: 'Rutas',
  'No safe route': 'Sin ruta segura',
  'Do not travel at this time': 'No viajes en este momento',
  'Every route meets No Travel conditions for this departure and load. Try another departure time.':
    'Todas las rutas tienen condiciones de No viajar para esta salida y esta carga. Prueba otra hora de salida.',
  'Edit trip': 'Editar viaje',
  'Departs {time} · load {load}': 'Sale {time} · carga {load}',
  'Departs {time}': 'Sale {time}',
  'Arrives {time}': 'Llega {time}',
  '{driving} driving + {rest} rest': '{driving} de conducción + {rest} de descanso',
  'Miles by risk level: {description}': 'Millas por nivel de riesgo: {description}',
  'no forecast data': 'sin datos de pronóstico',
  'Average risk': 'Riesgo medio',
  unknown: 'desconocido',
  Worst: 'Peor',
  'View checkpoints on the map': 'Ver los puntos de control en el mapa',
  'Left out of the recommendation: it crosses No Travel conditions.':
    'Excluida de la recomendación: cruza condiciones de No viajar.',
  'Comparing with other routes…': 'Comparando con otras rutas…',
  '{time} faster': '{time} más rápida',
  '{time} slower': '{time} más lenta',
  '{n} fewer Severe miles': '{n} millas Severe menos',
  '{n} more Severe miles': '{n} millas Severe más',
  '{n} fewer High miles': '{n} millas High menos',
  '{n} more High miles': '{n} millas High más',
  'lower average risk': 'menor riesgo medio',
  'higher average risk': 'mayor riesgo medio',
  'crosses No Travel conditions': 'cruza condiciones de No viajar',
  '{pros}, but {cons}': '{pros}, pero {cons}',
  'Similar to the recommended route': 'Similar a la ruta recomendada',

  // Notices
  'Only 1 route was found for this trip.': 'Solo se encontró 1 ruta para este viaje.',
  'Only {count} routes were found for this trip.': 'Solo se encontraron {count} rutas para este viaje.',
  'Route {id} is a detour Haulcast built, because the routing service offered too few alternatives.':
    'La ruta {id} es un desvío que construyó Haulcast, porque el servicio de rutas ofreció muy pocas alternativas.',
  'Route {id} has about {miles} miles with no forecast: they are left out of its risk totals.':
    'La ruta {id} tiene unas {miles} millas sin pronóstico: no cuentan en sus totales de riesgo.',
  'a 30-minute break after 8 hours of driving and 10 hours off after 11 hours':
    'una pausa de 30 minutos tras 8 horas de conducción y 10 horas de descanso tras 11 horas',
  'Arrival times include the legal rests: {rules}.': 'Las horas de llegada incluyen los descansos legales: {rules}.',
  'Remove the rests': 'Quitar los descansos',
  'Route {id} takes {driving} of driving. US rules require {rules}: {rest} of rest on this route. The times shown assume no stops.':
    'La ruta {id} necesita {driving} de conducción. Las reglas de EE. UU. exigen {rules}: {rest} de descanso en esta ruta. Los tiempos mostrados suponen que no hay paradas.',
  'Add legal rest breaks': 'Añadir descansos legales',

  // Status
  'Waiting for the server to wake up. Free hosting puts it to sleep when it is idle, and waking it takes about a minute.':
    'Esperando a que el servidor despierte. El alojamiento gratuito lo duerme cuando está inactivo, y despertarlo tarda cerca de un minuto.',
  'Route A found: {miles}, {time}. Now comparing it with other routes and checking the forecast along each one.':
    'Ruta A encontrada: {miles}, {time}. Ahora la comparo con otras rutas y reviso el pronóstico en cada una.',
  'Planning your trip: finding routes and checking the forecast along each one.':
    'Planeando tu viaje: buscando rutas y revisando el pronóstico en cada una.',
  'Waking up the server. Free hosting puts it to sleep when it is idle, and waking it takes about a minute. You can fill in the trip meanwhile.':
    'Despertando el servidor. El alojamiento gratuito lo duerme cuando está inactivo, y despertarlo tarda cerca de un minuto. Mientras tanto puedes llenar el viaje.',
  'The server is not answering. Press Plan trip to try again.':
    'El servidor no responde. Pulsa Planear viaje para intentarlo de nuevo.',
  'long trips can take up to a minute': 'los viajes largos pueden tardar hasta un minuto',
  'The base map could not be loaded, so routes are drawn on a plain background.':
    'No se pudo cargar el mapa base, así que las rutas se dibujan sobre un fondo liso.',
  'The map could not be loaded. It needs WebGL, which this browser may not have, or the map code failed to download. The routes and their risk are still listed in the panel.':
    'No se pudo cargar el mapa. Necesita WebGL, que quizá este navegador no tiene, o falló la descarga del código del mapa. Las rutas y su riesgo siguen en el panel.',
  Reload: 'Recargar',
  'Loading the heatmap: {count}': 'Cargando el mapa de calor: {count}',
  '{loaded} of {total} points': '{loaded} de {total} puntos',
  '{count} loaded.': '{count} cargados.',
  'The weather service reached its limit. The heatmap continues by itself in about a minute ({count}).':
    'El servicio del clima llegó a su límite. El mapa de calor sigue solo en cerca de un minuto ({count}).',
  'The heatmap could not be loaded.': 'No se pudo cargar el mapa de calor.',
  Retry: 'Reintentar',

  // Slider and truck
  'Forecast time': 'Hora del pronóstico',
  'Pause the forecast': 'Pausar el pronóstico',
  'Play the forecast': 'Reproducir el pronóstico',
  'Hours from now': 'Horas desde ahora',
  now: 'ahora',
  'now + {hour} h': 'ahora + {hour} h',
  'At the truck': 'En el camión',
  'Loading the weather…': 'Cargando el clima…',
  'No forecast here': 'Sin pronóstico aquí',
  'The dark band on the slider is when route {id} is being driven.':
    'La franja oscura del deslizador es cuando se conduce la ruta {id}.',
  'The shading is the weather at this hour. Each route is rated with the weather at the hour the truck reaches each point, so a shaded patch can differ from its summary.':
    'El sombreado es el clima de esta hora. Cada ruta se evalúa con el clima de la hora en que el camión llega a cada punto, así que una mancha sombreada puede no coincidir con su resumen.',
  'This trip departs after the 48-hour forecast, so the slider starts at now.':
    'Este viaje sale después del pronóstico de 48 horas, así que el deslizador empieza en ahora.',
  'Truck on route {id}: not departed yet': 'Camión en la ruta {id}: aún no sale',
  'Truck on route {id}: arrived': 'Camión en la ruta {id}: llegó',
  'Truck on route {id}: {rest} at mile {mile} of {total}': 'Camión en la ruta {id}: {rest} en la milla {mile} de {total}',
  'Truck on route {id}: mile {mile} of {total}': 'Camión en la ruta {id}: milla {mile} de {total}',
  'Truck on route {id} at the time shown on the slider': 'Camión en la ruta {id} a la hora que marca el deslizador',
  '10-hour rest': 'descanso de 10 horas',
  '30-minute break': 'pausa de 30 minutos',
  '30 min': '30 min',
  'Route {id}: {rest} at mile {mile}, {start} to {end}': 'Ruta {id}: {rest} en la milla {mile}, de {start} a {end}',
  'Show route {id}': 'Mostrar la ruta {id}',

  // Weather and popups
  Wind: 'Viento',
  Rain: 'Lluvia',
  Snow: 'Nieve',
  'No forecast is available for this time.': 'No hay pronóstico para esta hora.',
  'No forecast for this time': 'Sin pronóstico para esta hora',
  'The wind level is raised by the rules for a {load} load.': 'El nivel de viento sube por las reglas para una carga de {load}.',
  'At {time} (slider)': 'A las {time} (deslizador)',
  'Loading the weather here…': 'Cargando el clima aquí…',
  'No forecast is available here.': 'No hay pronóstico aquí.',
  'Truck passes here {time}': 'El camión pasa por aquí {time}',
  'Click to open.': 'Haz clic para abrir.',
  Previous: 'Anterior',
  Next: 'Siguiente',
  '{position} of {count}': '{position} de {count}',

  // Errors from the client and the API
  'The server is not answering. Please try again in a minute.': 'El servidor no responde. Inténtalo de nuevo en un minuto.',
  'The server took too long to answer. Please try again.': 'El servidor tardó demasiado en responder. Inténtalo de nuevo.',
  'Could not reach the server. Check your connection and try again.':
    'No se pudo conectar con el servidor. Revisa tu conexión e inténtalo de nuevo.',
  'Something unexpected happened. Please try again.': 'Pasó algo inesperado. Inténtalo de nuevo.',
  'Something went wrong on the server. Please try again.': 'Algo salió mal en el servidor. Inténtalo de nuevo.',
  'Some fields are not valid.': 'Algunos campos no son válidos.',
  'Too many requests. Please wait a minute and try again.': 'Demasiadas solicitudes. Espera un minuto e inténtalo de nuevo.',
  'Enter a place name.': 'Escribe el nombre de un lugar.',
  'The point must be in North America as [latitude, longitude].':
    'El punto debe estar en Norteamérica, como [latitud, longitud].',
  'The start must be the current hour of the plan.': 'El inicio debe ser la hora actual del plan.',
  'The routing service is not configured.': 'El servicio de rutas no está configurado.',
  'The routing service is unavailable right now. Please try again later.':
    'El servicio de rutas no está disponible ahora. Inténtalo más tarde.',
  'No truck route was found between these places.': 'No se encontró una ruta de camión entre estos lugares.',
  'Origin and destination are the same place.': 'El origen y el destino son el mismo lugar.',
  'No town or city was found near this point. Pick a point in the US or Canada.':
    'No se encontró ningún pueblo ni ciudad cerca de este punto. Elige un punto en Estados Unidos o Canadá.',
  'The weather service has reached its request limit. It renews every minute: please try again in a minute.':
    'El servicio del clima llegó a su límite de solicitudes. Se renueva cada minuto: inténtalo de nuevo en un minuto.',
  'This field is required.': 'Este campo es obligatorio.',
  'This field may not be blank.': 'Este campo no puede estar vacío.',
  'A valid number is required.': 'Se requiere un número válido.',
  'Not a valid string.': 'No es un texto válido.',
}


/** " Choosing it takes 2 h 00 min longer than route A, the fastest.": the sentence the server adds when another route is faster. */
function cost(extra: string | undefined, fastest: string | undefined): string {
  return extra && fastest ? ` Elegirla tarda ${extra} más que la ruta ${fastest}, la más rápida.` : ''
}

function severe(m: RegExpExecArray): string {
  return `Menos millas Severe: ${m[1]} frente a ${m[2]} en la ruta ${m[3]}, la siguiente mejor.${cost(m[4], m[5])}`
}

function high(m: RegExpExecArray): string {
  return `Mismas millas Severe, menos millas High: ${m[1]} frente a ${m[2]} en la ruta ${m[3]}, la siguiente mejor.${cost(m[4], m[5])}`
}

function average(m: RegExpExecArray): string {
  return `Mismas millas Severe y High, menor riesgo medio: ${m[1]} frente a ${m[2]} en la ruta ${m[3]}, la siguiente mejor.${cost(m[4], m[5])}`
}

function duration(m: RegExpExecArray): string {
  return `Riesgo de clima similar (riesgo medio a menos de ${m[1]}), menor tiempo de viaje: ${m[2]} frente a ${m[3]} en la ruta ${m[4]}, la siguiente mejor.${cost(m[5], m[6])}`
}

/** Server messages that carry a name or a number: English pattern, then Spanish with $1, $2... */
export const PATTERNS: readonly (readonly [RegExp, string | ((match: RegExpExecArray) => string)])[] = [
  [/^No place found for "(.*)"\. Try a city and state, e\.g\. "Dallas, TX"\.$/, 'No se encontró ningún lugar para "$1". Prueba con una ciudad y un estado, p. ej. "Dallas, TX".'],
  [/^(.+) took too long to answer\. Please try again in a minute\.$/, '$1 tardó demasiado en responder. Inténtalo de nuevo en un minuto.'],
  [/^(.+) could not be reached\. Please try again in a minute\.$/, 'No se pudo conectar con $1. Inténtalo de nuevo en un minuto.'],
  [/^(.+) is unavailable right now\. Please try again in a minute\.$/, '$1 no está disponible ahora. Inténtalo de nuevo en un minuto.'],
  [/^(.+) returned an error \(HTTP (\d+)\)\.$/, '$1 devolvió un error (HTTP $2).'],
  [/^(.+) returned an invalid response\.$/, '$1 devolvió una respuesta no válida.'],
  [/^(.+) rejected the API key\.$/, '$1 rechazó la clave de la API.'],
  [/^Ensure this value is less than or equal to (.+)\.$/, 'Asegúrate de que el valor sea menor o igual que $1.'],
  [/^Ensure this value is greater than or equal to (.+)\.$/, 'Asegúrate de que el valor sea mayor o igual que $1.'],
  [/^Ensure this field has no more than (\d+) characters\.$/, 'Asegúrate de que este campo no tenga más de $1 caracteres.'],

  // The recommendation's reason (server/trips/domain/recommendation.py)
  [/^Fewest Severe miles: (.+) vs (.+) on route (\w+), the next best\.(?: It takes (.+) longer than route (\w+), the fastest\.)?$/, severe],
  [/^Same Severe miles, fewest High miles: (.+) vs (.+) on route (\w+), the next best\.(?: It takes (.+) longer than route (\w+), the fastest\.)?$/, high],
  [/^Same Severe and High miles, lowest average risk: (.+) vs (.+) on route (\w+), the next best\.(?: It takes (.+) longer than route (\w+), the fastest\.)?$/, average],
  [/^Similar weather risk \(average risk within (.+)\), shortest travel time: (.+) vs (.+) on route (\w+), the next best\.(?: It takes (.+) longer than route (\w+), the fastest\.)?$/, duration],
  [/^All routes tie on every criterion; this is the provider's first choice\.$/, 'Las rutas empatan en todos los criterios; es la primera opción del proveedor.'],
  [/^The only route without No Travel conditions\.$/, 'La única ruta sin condiciones de No viajar.'],
  [/^The only route available\.$/, 'La única ruta disponible.'],
  [/^Every route crosses No Travel conditions\. Do not travel on this schedule; try a later departure\.$/, 'Todas las rutas cruzan condiciones de No viajar. No viajes con este horario; prueba una salida más tarde.'],
]
