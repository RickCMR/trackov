# Trackov

Compañero de escritorio para Escape from Tarkov en **PvE**: a qué mapa ir, misiones, refugio, qué guardar, mercado, armas y equipo,
comerciantes y diario de raids. Sigue tus raids y misiones solo, leyendo los logs del juego. Interfaz y datos en inglés.

![El muro, la portada de Trackov](setup/wall.png)

## Instalar

Hace falta Windows 10 u 11 de 64 bits y 1 GB libre. No hace falta saber programar, ni tener Python, ni permisos de administrador.

1. En la página del repositorio, **Code → Download ZIP**.
2. Clic derecho en el ZIP → Propiedades → marca **Desbloquear**, si aparece. Así Windows no se queja de que viene de internet.
3. Extrae el ZIP entero en una carpeta donde se vaya a quedar, fuera de OneDrive: por ejemplo, `C:\Trackov`. No lo abras desde dentro del ZIP.
4. Doble clic en **`Install.cmd`**. Si Windows avisa de todos modos, «Más información» y «Ejecutar de todas formas».

Tarda unos minutos la primera vez: prepara Python y las librerías en la propia carpeta, crea el acceso directo **Trackov** (en la carpeta y en
el escritorio) y lo abre. Trackov descarga entonces los datos del juego y te pregunta bando, edición, nivel, prestigio y mapas.

**Los mapas con detalle** (plantas, habitaciones, vista desde arriba) se dibujan en tu PC a partir de tu juego instalado. En Raid, pulsa «Draw the
maps from your game», o abre `Draw maps.cmd`. Son 20 minutos o más, según el PC, y unos 360 MB, una sola vez, mejor con el juego cerrado. Hasta entonces
verás un plano de relieve con los mismos marcadores.

Si ya llevabas tiempo jugando, Trackov lee los logs que el juego conserve y apunta lo que encuentra de tu personaje actual. Lo que falte se marca a
mano: al terminar una misión en Quests, se dan por hechas las que iban antes.

Si no encuentra el juego (lo busca donde lo dejan el launcher oficial y Steam), pulsa «Show me the game folder» en Profile y elige su carpeta.

**Actualizar:** cierra Trackov, descarga el ZIP otra vez y extráelo aparte. Copia lo que hay dentro de su carpeta (`Install.cmd`, `trackov`,
`setup`…) encima de la tuya, reemplazando todo, y vuelve a abrir `Install.cmd`. Tu progreso está en `data` y no se toca.

**Si algo falla:** `Install.cmd` también repara, y volver a abrirlo no borra nada. Si Trackov no arranca, dice por qué, y el detalle queda en
`data\trackov.log`. Si tu antivirus le quita archivos, permite la carpeta.

**Quitar:** borra la carpeta y el acceso directo del escritorio.

## Qué lee y qué no

- Lee los **logs** del juego, sus **ficheros instalados** (para dibujar los mapas) y las **capturas** que haces con Impr Pant. Solo lectura.
- No toca el proceso del juego, ni su memoria, ni su red, ni pone nada encima de la pantalla. No dice dónde está nadie en tu raid.
- Todo se queda en tu PC, en la carpeta `data`. No hay cuentas ni estadísticas. A internet solo sale para descargar datos e imágenes de tarkov.dev.
  Los enlaces a la wiki se abren en tu navegador. `Install.cmd` descarga Python y las librerías de GitHub y PyPI, y la ventana usa el motor
  de Microsoft Edge que trae Windows, que hace sus propias conexiones.
- Es un proyecto personal, sin relación con Battlestate Games. Escape from Tarkov es suyo. Los datos de misiones, objetos y precios son de
  [tarkov.dev](https://tarkov.dev).

## Atajos

| Tecla | Hace |
| --- | --- |
| `0` | Vuelve al muro, la portada con todas las pantallas |
| `1`–`8` | Cambia de pantalla |
| `/` | Busca misiones, objetos, armas, mapas y jefes |
| `L` | Apaga o enciende las luces |
| `M` | En el mapa, pasa de una vista a otra |
| `H` | En el mapa, oculta o enseña los marcadores |
| `Re Pág` / `Av Pág` o Mayús + rueda | En el mapa, sube o baja una planta |
| `Ctrl+Z` | Deshace el último cambio |
| Clic en la foto de un objeto | Abre su ficha |
| `Esc` | Cierra la ficha o el panel, o recentra el mapa |
| Mayús + clic en `+` / `−` | De diez en diez |

## Prestigio

Cuando prestigies, abre Profile y pulsa «I reached prestige 1» (dos veces, para confirmar). Vacía misiones, objetos, refugio, nivel,
comerciantes y mapas, como hace el juego; el bando, la edición y el diario de raids se quedan. El momento exacto sale de los logs, así que
da igual pulsarlo más tarde: lo que hayas hecho desde entonces se vuelve a apuntar. Se deshace con `Ctrl+Z`. Lo que pasaste al personaje
nuevo no consta en ningún sitio: cuéntalo en Stash.

## Luces

La lámpara de la columna (o la tecla `L`) apaga la app para tenerla al lado del juego: papel negro, la banda roja como una
brasa y las fotos atenuadas. Se recuerda al cerrar y no cuenta como un cambio que deshacer.

## Datos

- Tu progreso está en `data/progress.db`. Copia ese archivo, con Trackov cerrado, para tener una copia de seguridad. Para volver a ella, cierra
  Trackov, borra los archivos de `data` que empiecen por `progress.db` y pon la copia en su sitio.
- Misiones, objetos y precios vienen de la API de tarkov.dev y se guardan en `data/raw`, así que también abre sin conexión.
- Las capturas que haces con Impr Pant (`Documentos\Escape from Tarkov\Screenshots`) también se leen: para contar lo que tienes
  y, si las haces en raid, para situarte en el mapa. Para esto basta el nombre del archivo, donde el juego escribe tu posición.

## Mapas

Cada mapa tiene tres vistas:

- **Plan**: el plano de cada planta.
- **From above**: tal como se ve desde el aire, con los tejados.
- **Inside**: lo mismo pero sin techos, para ver el interior de los edificios planta a planta. Lo que queda por encima de la planta
  elegida desaparece, y en los sótanos se atenúa la superficie. Si estás en From above y cambias de planta, los edificios se abren solos.

Los mapas interiores (Factory, The Lab, Icebreaker…) no tienen cielo, así que solo salen Plan e Inside. Con «Hide markers» (`H`) quedan
solo tus objetivos, las salidas y los nombres. Lo que busques en Map key o en Doors se sigue viendo.

Las vistas se dibujan en tu PC a partir del juego instalado y se guardan en `data/maps`.
Son para uso personal: contienen arte del juego, así que no los publiques.

Tras un parche que cambie algún mapa, vuelve a abrir `Draw maps.cmd` (si el juego no ha cambiado, no hace nada). Desde una consola, para uno solo,
añade su nombre (`customs`, `streets-of-tarkov`…); con `--again` se redibuja aunque no haya cambios.
El mismo programa lee del juego dónde está cada contenedor y cuáles no salen siempre, y qué se abre con llave: puertas,
vehículos, cajas fuertes y cajas registradoras. Los precios y los nombres de las llaves vienen de tarkov.dev.
También lee las zonas de las misiones, y con ellas marca los objetivos que tarkov.dev deja sin sitio (Scope the Clearing, Ease the Move,
Wiring the Vessel y el paso a The Lab de Beneath The Streets). La lista de misiones no está en el juego: la manda el servidor.
Lo que contienen se cuenta en las 72 raids de práctica que trae el juego (diciembre de 2023 a marzo de 2024): son
tiradas reales, pero antiguas. Las probabilidades actuales no están en los ficheros del juego. El loot suelto viene de tarkov.dev.

Los números de las habitaciones (dormitorios de Customs, hotel de Shoreline, pisos de Streets…) salen de las placas que hay
junto a cada puerta en el juego y se ven en el suelo al acercarte. Donde no hay placas, se usa el nombre de la llave.

**Dónde estás.** En raid, haz una captura con la tecla del juego (Impr Pant) y el mapa se abre en tu planta con un punto donde estás y un
cono hacia donde miras. Se queda ahí hasta la siguiente captura o el final de la raid. El ancho y el largo del cono son orientativos.

Cada familia de marcadores tiene su color, el mismo en el mapa y en la pestaña Map key: amarillo lo que necesitas, verde las
salidas, azul claro los tránsitos, rojo los enemigos, naranja armas y munición, turquesa lo médico, azul herramientas, cajas
y ordenadores, violeta cajas fuertes y registradoras, rosa bolsas y cajones, marrón escondites y cuerpos. El azul sobre crema
es de la ONU, y los teclados van en negro, con la pared del código en amarillo.

El mismo comando lee del juego tres capas más, que se encienden y apagan en Map key:

- **Where bosses stop**: los puntos donde se para cada jefe en su ronda y los puestos de los suyos. La línea solo une los más
  cercanos entre sí: el orden en que los recorre no está en los ficheros. Hay datos de Reshala, Shturman, Killa, Kollontay y Glukhar.
- **UN zones** y sus controles: qué zonas vigila la ONU, a cuáles acude una patrulla y cuáles tienen la puerta bloqueada. Están en los
  ficheros, pero desde la 1.4 solo existen en la temporada PvP, así que no salen. Aparecerán solas cuando los datos de PvE las traigan.
- **Keypads**: al señalar un teclado, una línea lleva a la pared donde está escrito su código, y al revés (Icebreaker, End of the Line y
  The Lab a oscuras). El código no está en los ficheros: hay que leerlo allí.

Todo eso es fijo, igual en cada raid. Nada dice dónde está alguien en la tuya.

Los nombres de los sitios y de las plantas están en `trackov/places.py`. Si un mapa no está dibujado, se muestra el
plano de relieve.

## Qué hacer en cada sitio

Junto al mapa, Raid enumera qué llevar, los objetivos de ese mapa y, debajo, lo que cuenta en cualquiera, las misiones que ya puedes
entregar («Ready to hand in») y las que no necesitan raid («No raid needed»).

Entregar una misión o construir un nivel del refugio descuenta lo que gasta de tus recuentos, sin contar las misiones anteriores que se den por
hechas con ella. Si fue un error, «Reopen» o «One level back»
lo devuelven.

Quests cuenta como abiertas las seguras. Las que dependen de contadores que el juego no enseña están detrás de «more may be open»,
en cada comerciante. En el diario se puede quitar una raid con la cruz que sale al pasar por su fila.

## Mapas y comerciantes bloqueados

Con la cuenta recién reiniciada solo están abiertos algunos mapas y comerciantes, y el resto se abre con la historia (Tour). Trackov deja
aparte lo que aún no tienes: en Raid, los mapas cerrados van en «Locked» con lo que hay que hacer para abrir los siguientes, y en Quests las
misiones de quien no conoces esperan en «Later».

Se abren solos: un comerciante cuando lo visitas en el juego o te da una misión, y un mapa cuando el comerciante que lo abre te habla de él
(los logs dicen qué frase suena, por ejemplo `customs_unlock_done`) o cuando juegas en él como PMC. Abrir un mapa o conocer a un comerciante
abre también lo que va antes; Streets va aparte, porque la pagas cuando quieres. Si algo no cuadra, «It is open for me» y «I cannot go here yet» están junto al mapa,
«We have met» en Traders, y todo a la vez en Profile. El orden sale de guías de jugadores y está en `trackov/tour.py`: el juego no lo publica.

Los logs dicen qué misiones aceptas. Las que podrían estar disponibles pero no has aceptado salen con el círculo vacío y «Not accepted yet», y no
cuentan como abiertas.

## Diario

Cada raid lleva su bando (PMC o Scav) y cómo acabó, y arriba se filtra por bando. Las dos cosas se deducen de los logs y se corrigen con un clic; lo que
tú digas manda. «Ran» no se puede saber por los logs. Si el juego se cierra a mitad de una raid local no guarda nada de ella: sale como
«Cut short» y no cuenta en los totales. En raid como Scav, el mapa enseña las salidas de Scav.

Lo que un comerciante te da al aceptar una misión (por ejemplo, unas balizas) se suma solo a tus recuentos.

## Ficha de objeto

Sale al pulsar la foto de cualquier objeto o al elegirlo en el buscador: quién lo pide, si te conviene guardarlo, cuánto
vale por casilla, dónde se consigue más barato, en qué se convierte y en qué mapas aparece. Desde ahí se marca lo que ya tienes.

La primera línea dice cuántos guardar, para qué misión de qué comerciante y a qué nivel se abre. La misma línea sale en el
buscador, en Market, en Stash y en los mapas. Si pone «about», el nivel es el mínimo que exige la cadena de misiones anteriores.
Lo que va dentro de un módulo del refugio, como las gráficas de la granja de Bitcoin, cuenta como algo que guardar.

## Contar lo que tienes

En Stash, «Count from screenshots»:

- **The whole stash**: abre el alijo en el juego, haz una captura, baja dejando a la vista unas tres filas de la anterior y
  repite hasta el final. Las capturas entran solas y las filas repetidas cuentan una vez. Al aceptar, esos pasan a ser tus recuentos.
- **Back from a raid**: una captura de lo que traes encima; se suma a lo que ya tenías. Cuenta solo lo encontrado en raid, salvo
  que elijas «Everything I carry». Trackov lo ofrece al terminar cada raid.

También puedes pegar capturas, arrastrarlas o elegir archivos. Si algo sale mal leído, «Not this» (al pasar por su fila) deja decir qué es,
y tus correcciones siguen ahí aunque cierres la ventana a medias. Antes de guardar pregunta por lo que no ve claro y dice qué guardar,
para quién, y qué puedes vender. Se deshace con `Ctrl+Z`. Las compras y ventas se apuntan a mano. Cada captura tarda unos 5 segundos.
Los objetos se reconocen por su imagen y el nombre corto que sale en la casilla, en inglés o en español.

## Comerciantes

La pantalla Traders dice qué falta para la siguiente lealtad de cada uno, qué misiones dan esa reputación y qué abre.
La reputación se suma a partir de las misiones terminadas; si el juego enseña otra cifra, escríbela y contará desde ahí.
El gasto que exige el juego no viene en los datos, así que ese requisito no aparece.
Fence tiene su propia página: cuánto karma te falta, qué cambia en cada nivel y qué misiones lo suben o lo bajan.

Hay misiones que se excluyen entre sí: terminar una hace fallar la otra. Quests y Raid lo avisan antes de que elijas.

## Armas

La pantalla Arms tiene cuatro pestañas:

- **Ammo**: daño y penetración de cada bala, qué clases de armadura atraviesa y quién la tiene: emblema y nombre del comerciante,
  lealtad, precio y misión que pide. El emblema hueco es lo que aún no tienes abierto. Pulsa Caliber, Damage o Penetration para ordenar. La
  probabilidad de atravesar es una estimación para una placa nueva: la fórmula es de la comunidad, el juego no publica la suya.
  En cada calibre salen sus armas con foto; pulsa una para ver solo las balas que admite, según la lista del propio juego.
  A un arma también se llega desde el buscador, desde Gunsmith («Rounds it fires») y desde las fichas de jefes.
- **Gunsmith**: el montaje más barato que cumple cada pedido. «With what you can buy now» evita lo que aún no tienes
  desbloqueado; lo que no se pueda evitar sale en rojo. Comprueba los primeros en el juego antes de comprar todo.
- **Gear**: chalecos, cascos, máscaras, placas, chalecos de carga y mochilas, por clase y por lo que te frenan. «Stops most
  shots of» es una estimación con armadura nueva y la misma fórmula que las balas.
- **Bosses**: vida, armadura, equipo, mapas, escoltas, qué bala llevar y qué ponerse. También se abre desde el mapa, pulsando un jefe.
  «Sees and hears» dibuja a escala hasta dónde ve cada uno, con un Scav como referencia, y cuánto oye. Son los valores de PvE en
  dificultad normal que trae el juego instalado; el servidor podría usar otros.

El mercadillo abre por niveles: cada objeto tiene el suyo (de 15 a 40) y Trackov no cuenta con los que aún no puedes comprar.
Los precios del mercadillo son la media del día.

## Código

- `trackov/`: Python. `source` descarga, `catalog` ordena los datos, `progress` calcula qué puedes hacer,
  `gamelogs` lee los logs, `tour` sabe en qué orden se abren mapas y comerciantes, `atlas` prepara los mapas, `market` hace las cuentas,
  `arms` compara balas y jefes, `gear` el equipo, `gunsmith` busca los montajes, `ladder` lleva las lealtades,
  `lookup` hace la ficha de cada objeto, `reader` reconoce los objetos de una captura, `stock` vigila la carpeta de capturas
  y hace el recuento, `server` y `window` lo muestran.
- `trackov/cartography/`: dibuja los mapas. `scenes` lee las escenas, `kinds` decide qué es cada objeto, `survey`
  encuentra las plantas, `camera` e `ink` lo pintan en la gráfica, `loot` lee los contenedores y las cerraduras, `rooms`
  los números de las habitaciones y `scout` las paradas de los jefes, las zonas de la ONU, los teclados y lo que ve y oye cada enemigo.
- `trackov/ui/`: la interfaz, en HTML, CSS y JavaScript sin dependencias. `wall` es el muro de carteles, `menu` la columna
  de la izquierda y `sweep` la cuña que cambia de página. Los colores están al principio de `css/base.css`, y lo propio de las luces apagadas en `css/dark.css`.
- El arte está dibujado en código, a tres tintas (negro, crema y rojo): `people` (jefes y escoltas, montados con cabezas,
  armas, manos y sitios propios), `faces` (sus carteles y sus caras pequeñas), `letters` (el alfabeto de bloque), `icons`
  (secciones), `marks` (mapas y comerciantes), `cartridge` (calibres) y `mural` (las fábricas del fondo). Las armas de las
  listas son la foto del objeto impresa con las tintas de la app.
- `setup/install.ps1` es lo que hace `Install.cmd`: consigue [uv](https://docs.astral.sh/uv/), que trae Python y las librerías, y crea el acceso directo.
- Sin instalador: `uv sync` y `uv run python -m trackov`. Pruebas: `uv run --group maps pytest`; las que usan datos del juego se saltan hasta que
  Trackov los haya descargado una vez.

Si mueves la carpeta, vuelve a abrir `Install.cmd`.
