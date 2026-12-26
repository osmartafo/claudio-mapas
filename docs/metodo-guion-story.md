# Método Eslabón

El método propio de guion de STORY

naked · agencia creativa

---

## Por qué un método propio

Hasta ahora el guionista de STORY se apoyaba en estructuras sacadas de shorts de referencia y en lecciones de reels de otros canales. Funcionaba para retener, pero tenía dos problemas. El primero es que los guiones terminaban sonando igual que los videos que imitaban, con las mismas frases de transición y los mismos ganchos. El segundo es que nada en el proceso garantizaba que cada dato del video tuviera una fuente real.

El Método Eslabón cambia la pregunta de fondo. Un video de STORY no existe para contar algo curioso. Existe para explicar por qué algo es como es. Esa explicación siempre es una cadena de causas, y cada eslabón de la cadena es un hecho que se puede comprobar con una fuente.

La idea se resume en una línea que sirve para decidir si un tema vale la pena.

> Pasó A, eso obligó a B, y por eso hoy vemos C.

Si un tema no cabe en esa línea, todavía no tiene ángulo.

---

## Las siete reglas del método

### 1. Ángulo con mecanismo

De todo lo que se sabe de un tema se elige el eslabón escondido. Es la causa que casi nadie conoce y que, una vez dicha, ordena todo lo demás.

Prueba rápida para saber si el ángulo sirve
- Se puede contar con un porque en medio.
- Tiene al menos tres hechos encadenados.
- El eslabón escondido sorprende a alguien que ya sabía algo del tema.

Ángulos que se descartan
- La anécdota suelta, aunque sea graciosa, si no explica nada.
- El dato récord sin causa (el más grande, el más viejo) si no lleva a un porque.
- El ángulo obvio que sale en la primera búsqueda y que el público ya vio diez veces.

### 2. Pregunta de arranque

La primera frase pone frente al espectador algo concreto y comprobable que no cuadra, y deja abierta una sola pregunta que el video va a contestar.

Cómo se escribe
- Es una afirmación precisa, con un dato que se puede mostrar en pantalla desde el segundo cero (una zona del mapa, una pieza del objeto, una cifra).
- No es una pregunta retórica ni una fórmula. Nunca empieza con sabías que ni con no vas a creer.
- No copia la redacción del tema que se pidió. El tema es el asunto, el arranque se escribe de nuevo.
- No repite el gancho ni el molde de gancho de un video anterior del canal. El código lo revisa.

### 3. Escalera de revelaciones

Entre el arranque y la respuesta hay tres o cuatro peldaños.

Cada peldaño cumple tres condiciones
- Contesta lo que dejó abierto el peldaño anterior.
- Trae un dato nuevo (año, cifra, nombre, lugar o medida) que viene de la lista de hechos.
- Pesa más que el anterior. Se sube de lo pequeño a lo grande, de una decisión a sus consecuencias.

No se usan frases fijas de transición. Cada peldaño se conecta con el anterior por lo que dice, no por una muletilla.

### 4. Dato con fuente

Solo se dice lo que está en la lista de hechos verificados. Cada hecho tiene la dirección exacta de la página donde se leyó y una cita corta de esa página.

Cómo se comprueba
- En la investigación la IA tiene que dar la URL exacta de cada hecho.
- El código revisa que esa URL esté entre los resultados que de verdad devolvió la búsqueda web. Si la IA cita una página que su búsqueda nunca le mostró, el hecho se tira.
- Si quedan menos de tres hechos con fuente comprobada, no hay video. El bot avisa que el tema necesita otro enfoque.
- Cada cifra grande del guion (de once para arriba) se compara contra las cifras de los hechos. Si una no tiene respaldo, queda anotada en la revisión.
- Si un dato es discutido, el guion dice quién lo afirma.

### 5. Respuesta y regreso

La respuesta cierra la pregunta de arranque con el mecanismo completo. Va en el penúltimo momento del video, no al final.

La última frase regresa a la imagen o a la palabra clave de la primera, ya con su significado nuevo. Así, cuando el video vuelve a empezar, el arranque se lee distinto. El código revisa que la última frase comparta al menos una palabra con contenido con la primera.

### 6. Ritmo visual por escena

Una idea por toma. Cada toma muestra la evidencia de lo que dice la voz.

Reglas de ritmo
- Un corte fuerte cada dos y medio a tres y medio segundos en mapas (de dieciséis a veintidós escenas) y cada dos y medio a cuatro segundos en curiosidades (de doce a dieciocho escenas).
- En mapas la primera y la última escena son de mapa. Nunca dos dibujos seguidos.
- En curiosidades la primera escena es 3D con el objeto del arranque. Nunca dos ilustraciones seguidas.
- Los textos en pantalla son cortos. Título de cinco palabras como máximo, cifra de cuatro, etiquetas y pines de tres.
- La imagen agrega, no repite. Si la voz dice el año, la pantalla muestra la zona o la ruta de ese año.

### 7. Voz

Español de México, claro, sin solemnidad y sin exagerar.

Reglas de voz
- Frases de cuatro a catorce palabras, una idea por frase.
- Verbos concretos. Firmaron, reclamó, rompes, se vuelve.
- Cifras, años y medidas siempre con letra. Mil ochocientos cincuenta y nueve, doce mil kilómetros cuadrados.
- Entre ciento veinticinco y ciento cincuenta palabras por guion, unos cincuenta a cincuenta y ocho segundos de voz.

Lo que el canal no dice nunca
- sabías que
- en este video, hoy te voy a contar
- no vas a creer, quédate hasta el final
- pedir like, seguir, comentar o compartir
- increíble, fascinante, no manches, spoiler, plot twist
- la razón es más extraña de lo que crees, no está de adorno, y eso no fue lo peor, pero aquí viene lo bueno
- adjetivos que no traen dato

La lista completa vive en story/revisor.py (MULETILLAS) y el código la revisa en cada guion.

---

## Cómo trabaja el guionista por dentro

Antes el video de mapas salía de una sola llamada enorme que investigaba, escribía y dirigía todo junto. Si se cortaba, se repetía completa. Ahora son pasos separados y baratos, y el código revisa entre paso y paso.

| Paso | Qué hace | Busca en internet | Costo |
|---|---|---|---|
| Investigación | Junta de seis a diez hechos con URL y cita, y propone el mecanismo y el eslabón escondido | Sí | una llamada |
| Guion | Escribe el guion solo con esos hechos y anota qué hecho respalda cada frase | No | una llamada |
| Revisión del guion | Código. Palabras, cifras con letra, muletillas, copia, gancho repetido, regreso al arranque, cifras sin fuente | No | gratis |
| Reparación del guion | Solo si queda algo que el código no puede arreglar | No | una llamada, solo si hace falta |
| Dirección | Escenas del video a partir del guion final | No | una llamada |
| Revisión de escenas | Código. Cada desde existe en orden, textos cortos, coordenadas, zonas, dibujos, primera y última de mapa | No | gratis |
| Reparación de escenas | Solo si después del código quedan muy pocas escenas útiles | No | una llamada, solo si hace falta |

Tope duro de reparaciones
- Nunca más de dos llamadas de reparación por tema, sumando las del guion, las de escenas y las de repetir una respuesta con JSON roto.
- Si un video de mapas falla y la fábrica lo rehace como curiosidad, la curiosidad reusa la misma investigación (no vuelve a pagar la búsqueda) y comparte el mismo tope de reparaciones.

Llamadas por video

| Caso | Antes (mapas) | Antes (curiosidad) | Ahora |
|---|---|---|---|
| Mejor caso | una llamada grande con búsqueda | tres llamadas, una con búsqueda | cuatro llamadas (una es de los auditores de contenido), solo una con búsqueda |
| Peor caso de un tipo | dos llamadas grandes con búsqueda | seis llamadas | seis llamadas, solo una con búsqueda |
| Mapas que falla y pasa a curiosidad | hasta ocho llamadas, varias con búsqueda | no aplica | hasta nueve llamadas, solo una con búsqueda |

El modelo se sigue eligiendo con la variable STORY_MODELO.

Lo que el código repara solo, sin gastar
- Cifras escritas con número pasan a letra (también siglos en romano, reyes, porcentajes, kilómetros y kilos).
- Rayas y comillas angulares se quitan.
- Un desde que no aparece tal cual se ajusta a la ventana más parecida del guion, y si no existe la escena se quita.
- Un desde que el motor encontraría antes de tiempo (porque la frase se repite) se alarga hasta que caiga justo donde debe.
- Dos escenas a menos de tres palabras de distancia se juntan, porque el motor las fundiría de todos modos.
- Zonas con formato raro se corrigen (el código de país en minúsculas pasa a mayúsculas) y las que el mapa no conoce se quitan.
- Coordenadas fuera de rango se descartan y la latitud y longitud volteadas se enderezan.
- Títulos, cifras, etiquetas y pines largos se recortan.
- Dos dibujos seguidos pierden el segundo y la última escena de mapas vuelve a ser mapa.
- La revelación se ancla a palabras que sí están en el guion.

---

## Filtro anti copia

El código compara cada guion contra dos fuentes.

1. Textos de referencia de otros canales. Viven en la carpeta que diga STORY_REFERENCIAS, o en assets/referencias si existe. Acepta archivos txt, md, json, srt y vtt (transcripciones de videos, por ejemplo).
2. Los guiones que el canal ya produjo. Se leen de cada spec.json en la carpeta de videos (STORY_SALIDA, en Railway es /data/videos) y de los videos anotados en hechos.json.

Cómo compara
- Normaliza todo (sin acentos, sin signos, cifras con letra) y busca secuencias iguales de cinco palabras.
- Una secuencia solo cuenta si tiene al menos dos palabras con contenido. No cuentan artículos, números ni nombres propios, así que repetir Corte Internacional de Justicia o Estados Unidos no es copiar.
- Con un texto de otro canal basta una secuencia compartida para marcar copia. Con un guion propio del canal hacen falta dos.
- Además compara frase contra frase. Si una frase del guion se parece en ochenta por ciento o más a una de referencia, también es copia (atrapa frases copiadas con una palabra cambiada).
- Revisa que el gancho no repita el gancho de los últimos cuarenta videos, ni su molde. El molde es la frase sin su contenido. Esa tapita en la cabeza de tu guitarra no está de adorno y Ese hoyito en la tapa de tu pluma no está de adorno tienen el mismo molde, y el filtro las detecta.

Qué pasa si hay copia
- Se pide una reparación que reescribe esas frases con palabras propias.
- Si después de las reparaciones sigue copiando, el guion se rechaza y no se hace el video. Se puede bajar a solo aviso con STORY_ANTICOPIA=aviso.
- Rehacer el mismo tema no cuenta como copiarse a sí mismo.
- Los cortos de terror y amor también pasan por el filtro, sin gastar llamadas, y el resultado queda anotado en su spec.json.

---

## Formato de salida

El spec que reciben motor.Short y fabrica.py es el mismo de siempre, con los mismos campos y tipos (titulo, descripcion, fuentes, guion, revelacion, latitud_media, territorios, escenas, formato, modo). Solo se agregan campos opcionales que el motor ignora.

| Campo nuevo | Qué guarda |
|---|---|
| hechos | Cada hecho con id, dato, fuente, cita y si la búsqueda confirmó la URL |
| metodo | Pregunta de arranque, mecanismo, peldaños y respuesta |
| esqueleto | Las mismas claves que ya muestra el bot (premisa, gancho, promesa, pasos, remate, cierre) |
| auditoria | Calificación del revisor, problemas, lo que funciona y lo que se reparó en código |
| revision | El reporte completo del revisor del guion y de las escenas |
| llamadas | Cuántas llamadas al modelo costó el video |

Los comandos del bot siguen igual. /esqueleto ahora investiga, escribe y revisa en dos llamadas y ya no paga una tercera para auditar. /auditar revisa primero en código (gratis) y luego hace una llamada que diagnostica y reescribe.

---

## Ejemplo de mapas

Tema pedido. Por qué Guatemala reclama Belice

Mecanismo. En mil ochocientos cincuenta y nueve Guatemala aceptó los límites de la colonia británica en un tratado que también pedía un camino hacia el Atlántico. El camino nunca se hizo, Guatemala dio el tratado por caducado y desde entonces reclama el sur de Belice.

Eslabón escondido. El artículo siete y su camino que nunca existió.

Ángulos descartados. La lista de fechas de independencia sin causa, y el pleito por las islas de la costa (otro caso distinto en la misma corte).

### Guion (150 palabras)

Guatemala reclama más de la mitad del país de al lado. Doce mil doscientos setenta y dos kilómetros cuadrados de Belice. ¿De dónde sale ese reclamo? De un camino que nunca existió. En mil ochocientos cincuenta y nueve, Guatemala y Gran Bretaña firmaron un tratado. Guatemala reconocía los límites de la colonia británica. Y el artículo siete pedía abrir un camino de Guatemala a la costa del Atlántico. Ese camino nunca se hizo. Ambos gobiernos discutieron quién debía pagarlo. En mil novecientos treinta y nueve, Guatemala sostuvo que el tratado había caducado. En mil novecientos cuarenta y cinco, su Constitución declaró a Belice parte de Guatemala. Belice nació independiente en mil novecientos ochenta y uno. En dos mil diecinueve, el pleito llegó a la Corte Internacional de Justicia. Para Guatemala, un tratado cambió territorio por un camino. Como el camino nunca llegó, Guatemala sigue pidiendo medio país de al lado.

### Cómo se lee con el método

| Función | Frases |
|---|---|
| Pregunta de arranque | Guatemala reclama más de la mitad del país de al lado, con la cifra exacta |
| Pregunta abierta | De dónde sale ese reclamo, y la pista de un camino que nunca existió |
| Peldaño uno | El tratado de mil ochocientos cincuenta y nueve y los límites reconocidos |
| Peldaño dos | El artículo siete y el camino que nunca se hizo |
| Peldaño tres | Guatemala da el tratado por caducado y su Constitución reclama Belice |
| Peldaño cuatro | Belice independiente y el caso en la Corte Internacional de Justicia |
| Respuesta | Para Guatemala, un tratado cambió territorio por un camino |
| Regreso | Medio país de al lado, la misma imagen del arranque con su porqué |

### Hechos y fuentes

| Frase del guion | Hecho | Fuente |
|---|---|---|
| Más de la mitad, doce mil doscientos setenta y dos kilómetros cuadrados | El reclamo es de 12,272 km², cerca del 53 por ciento de Belice, del río Sibún al Sarstún | https://en.wikipedia.org/wiki/Guatemalan_claim_to_Belizean_territory |
| El tratado de mil ochocientos cincuenta y nueve | El tratado Wyke Aycinena de 1859 fijó los límites del río Hondo al Sarstún y Guatemala reconoció la soberanía británica | https://en.wikipedia.org/wiki/Guatemalan_claim_to_Belizean_territory y https://www.belizereferendum.gov.bz/dispute/about |
| El artículo siete y el camino | Ambas partes harían sus mejores esfuerzos para establecer una vía de comunicación de la Ciudad de Guatemala a la costa del Atlántico | https://www.belizereferendum.gov.bz/dispute/about |
| Nunca se hizo y discutieron quién pagaba | El camino nunca se construyó y las partes disputaron quién lo pagaría | https://en.wikipedia.org/wiki/Guatemalan_claim_to_Belizean_territory |
| Mil novecientos treinta y nueve | La cancillería de Guatemala sostuvo en 1939 que el tratado había caducado | https://en.wikipedia.org/wiki/Guatemalan_claim_to_Belizean_territory |
| Mil novecientos cuarenta y cinco | La Constitución de 1945 declaró a la Honduras Británica parte de Guatemala | https://en.wikipedia.org/wiki/Guatemalan_claim_to_Belizean_territory |
| Mil novecientos ochenta y uno | Belice se independizó el 21 de septiembre de 1981 | https://en.wikipedia.org/wiki/Guatemalan_claim_to_Belizean_territory |
| Dos mil diecinueve | La Corte Internacional de Justicia anunció el 12 de junio de 2019 que recibió el caso Guatemala contra Belice | https://icj-cij.org/case/177/press-releases |

Notas de verificación
- El gobierno de Belice fecha en 1946 el intento formal de Guatemala de declarar nulo el tratado. El guion usa 1939 con el verbo sostuvo, porque ese año la cancillería ya argumentaba la caducidad. Si se quiere evitar la discusión, se cambia por mil novecientos cuarenta y seis y declaró nulo.
- El texto del artículo siete habla de mejores esfuerzos de las dos partes, no de una obligación solo británica. Por eso el guion dice pedía y la respuesta va atribuida, para Guatemala.
- En la revisión que se hizo para este documento, la página de la Corte no mostraba audiencias ni fallo en este caso. El guion no dice que esté pendiente, solo que llegó a la Corte en dos mil diecinueve, así no se vence si sale la sentencia.

### Dirección propuesta (dieciséis tomas)

| Toma | Empieza en | Qué se ve |
|---|---|---|
| 1 | inicio | Guatemala en oro y Belice en rojo, cámara a ocho grados, título Medio país en disputa |
| 2 | Doce mil doscientos | Acercamiento al sur de Belice pintado en rojo, cifra 12,272 km² |
| 3 | De dónde sale | Dibujo de brújula, título De dónde sale |
| 4 | De un camino | Mapa del interior de Guatemala, título Un camino |
| 5 | En mil ochocientos | Mapa abierto del Atlántico, el año corre a 1859 |
| 6 | Guatemala y Gran | Dibujo de tratado, título El tratado |
| 7 | Guatemala reconocía los | Belice en contorno, cámara a cinco grados |
| 8 | el artículo siete | Flecha de la Ciudad de Guatemala a la costa del Caribe |
| 9 | Ese camino nunca | Dibujo de reloj, título Nunca se hizo |
| 10 | Ambos gobiernos discutieron | Mapa de los dos países, cifra Quién paga |
| 11 | En mil novecientos | Dibujo de libro, año 1939 |
| 12 | En mil novecientos cuarenta | Guatemala en oro, año 1945 |
| 13 | Belice nació independiente | Dibujo de bandera, año 1981 |
| 14 | En dos mil | Pin en La Haya, año 2019 |
| 15 | Para Guatemala un | Dibujo de tratado, título Tierra por camino |
| 16 | Como el camino | El sur de Belice en rojo y se queda hasta el final |

---

## Ejemplo de curiosidad

Tema pedido. Por qué las cebollas te hacen llorar

Mecanismo. Al cortar la cebolla se rompen sus células, una enzima arma un ácido de azufre y otra enzima lo convierte en un gas que llega al ojo y dispara las lágrimas.

Eslabón escondido. La segunda enzima. Durante años se pensó que el gas se formaba solo, y la enzima que lo fabrica se descubrió hasta dos mil dos.

Ángulos descartados. La lista de trucos de cocina sin explicación, y el mito de que llorar por la cebolla limpia los ojos.

### Guion (147 palabras)

Cortas una cebolla y te arden los ojos sin tocarla. Lo que te hace llorar viaja por el aire. Al cortarla rompes sus células. Una enzima convierte sus compuestos de azufre en un ácido inestable. Ese ácido se reacomoda y se vuelve un gas irritante. El gas toca la parte húmeda de tu ojo y forma un ácido. Tus nervios reaccionan y tus lagrimales sueltan agua para lavarlo. Pero la pieza clave se descubrió hasta dos mil dos. Un equipo japonés de House Foods encontró la enzima que fabrica el gas. Antes se creía que el gas aparecía solo. En dos mil trece, ese hallazgo ganó un premio Ig Nobel de química. Se cree que la planta usa el gas para que no se la coman. Enfriarla o usar un cuchillo bien afilado ayuda, porque sueltas menos gas. Tus lágrimas no son tristeza. Son la cebolla defendiéndose.

### Cómo se lee con el método

| Función | Frases |
|---|---|
| Pregunta de arranque | Te arden los ojos sin tocar la cebolla |
| Pregunta abierta | Lo que te hace llorar viaja por el aire |
| Peldaño uno | Al cortar rompes las células y una enzima arma un ácido de azufre |
| Peldaño dos | Ese ácido se vuelve gas y el gas forma un ácido en tu ojo |
| Peldaño tres | Los nervios reaccionan y los lagrimales lavan el ojo |
| Respuesta | La enzima que fabrica el gas, descubierta en dos mil dos |
| Peldaño de cierre | Por qué existe el gas y cómo soltar menos |
| Regreso | Tus lágrimas son la cebolla defendiéndose, vuelve al llanto del arranque |

### Hechos y fuentes

| Frase del guion | Hecho | Fuente |
|---|---|---|
| Viaja por el aire, glándulas que sueltan agua | El gas syn propanetial S óxido viaja por el aire, llega al ojo y estimula las glándulas lagrimales | https://www.loc.gov/everyday-mysteries/food-and-nutrition/item/why-does-chopping-an-onion-make-you-cry/ |
| Una enzima convierte sus compuestos de azufre en un ácido inestable | Los sulfóxidos de la cebolla pasan a ácido sulfénico, un intermediario inestable | https://www.loc.gov/everyday-mysteries/food-and-nutrition/item/why-does-chopping-an-onion-make-you-cry/ |
| Toca la parte húmeda del ojo y forma un ácido, los nervios reaccionan | Al tocar la superficie del ojo reacciona con el agua, forma un ácido y provoca una respuesta nerviosa | https://edu.rsc.org/magnificent-molecules/propanethial-s-oxide/3010038.article |
| Antes se creía que el gas aparecía solo, la enzima que fabrica el gas | Se suponía que el factor lacrimógeno se formaba solo tras la acción de la aliinasa, y el equipo encontró una enzima antes desconocida que lo sintetiza | https://www.nature.com/articles/419685a |
| Dos mil dos y House Foods | Shinsuke Imai, de House Foods en Chiba, Japón, publicó el hallazgo en Nature en octubre de 2002 | https://www.sciencenews.org/article/less-crying-kitchen-tasty-tearfree-onions-horizon |
| Dos mil trece, Ig Nobel de química | El Ig Nobel de Química 2013 fue para Imai y su equipo por ese artículo | https://www.scientificamerican.com/blog/scicurious-brain/ignobels-2013-the-tearless-onion/ |
| La planta usa el gas para que no se la coman | Se cree que es una defensa natural contra los animales que se la comerían | https://edu.rsc.org/magnificent-molecules/propanethial-s-oxide/3010038.article |
| Enfriarla o usar un cuchillo afilado ayuda | Enfriar la cebolla podría bajar la volatilidad del gas y un cuchillo afilado daña menos células | https://edu.rsc.org/magnificent-molecules/propanethial-s-oxide/3010038.article |

Notas de verificación
- La página de la Biblioteca del Congreso atribuye el primer paso a la enzima lacrimógena. El artículo de Nature dice que el primer paso es de la aliinasa y el segundo de la enzima nueva. El guion no nombra la primera enzima para no meterse en esa diferencia.
- El guion dice se cree que en la defensa contra animales porque la fuente lo presenta como hipótesis.
- No se usa ninguna cifra de segundos ni de cantidad de lágrimas, porque ninguna fuente revisada la da.

### Dirección propuesta (doce tomas)

| Toma | Empieza en | Qué se ve |
|---|---|---|
| 1 | inicio | Cebolla en 3D sobre una tabla, la cámara se acerca |
| 2 | Lo que te | Ojo en 3D con una nube que sube desde la tabla |
| 3 | Al cortarla rompes | Cuchillo que entra en la cebolla, acercamiento al corte |
| 4 | Una enzima convierte | Ilustración, título Azufre |
| 5 | Ese ácido se | Matraz que suelta vapor |
| 6 | El gas toca | El vapor llega al ojo |
| 7 | Tus nervios reaccionan | Ojo con gota que aparece |
| 8 | Pero la pieza | Ilustración de libro, título Dos mil dos |
| 9 | Un equipo japonés | Microscopio |
| 10 | En dos mil | Trofeo |
| 11 | Se cree que | Cebolla entera que gira |
| 12 | Tus lágrimas no | Cebolla cortada, la cámara se aleja |

---

## Cómo se prueba sin gastar

Las pruebas viven en pruebas/test_guionista.py y no llaman a ninguna API.

```
python3 -m unittest pruebas.test_guionista -v
```

Simulan a la IA con respuestas buenas y malas (JSON roto, desde que no existe, guion de doscientas palabras, dos dibujos seguidos, cifras con número, texto copiado, gancho repetido) y cuentan cada llamada para comprobar que nunca pase el tope. Los dos ejemplos de este documento son los datos de prueba, así que si alguien cambia el revisor y rompe estos guiones, las pruebas lo avisan.

---

## Variables nuevas o que cambian

| Variable | Para qué | Valor por defecto |
|---|---|---|
| STORY_MODELO | Modelo del guionista | claude-haiku-5-5 |
| STORY_BUSQUEDAS | Búsquedas máximas en la investigación de mapas | 3 |
| STORY_BUSQUEDAS_CURIOSIDAD | Búsquedas máximas en la investigación de curiosidades | 2 |
| STORY_HECHOS_MIN | Hechos con fuente comprobada que hacen falta para escribir | 3 |
| STORY_REFERENCIAS | Carpeta con textos de otros canales para el filtro anti copia | assets/referencias si existe |
| STORY_ANTICOPIA | estricto rechaza el guion si sigue copiando, aviso solo lo anota | estricto |
| STORY_ANTICOPIA_EXTERNA | Secuencias compartidas con otro canal que bastan para marcar copia | 1 |
| STORY_ANTICOPIA_PROPIA | Secuencias compartidas con un guion propio que bastan para marcar copia | 2 |
| STORY_VALIDAR_ZONAS | 0 apaga la revisión de zonas contra el mapa | 1 |

naked · agencia creativa
