# OsteriaFlow

Documentación técnica y funcional completa del proyecto final de Aplicaciones Distribuidas.

**Autor:** Juan Diego Cadena  
**Código:** 329220  
**Asignatura:** CMP5001 - Aplicaciones Distribuidas  
**Fecha de entrega:** 28 de noviembre de 2026

## 1. Qué es OsteriaFlow

OsteriaFlow es un sistema distribuido de comandas e inventario para un restaurante italiano. El proyecto reproduce el flujo operativo observado en Osteria Sierra: el mánager publica la disponibilidad limitada del turno, los meseros registran comandas desde varias terminales y cocina recibe cada preparación en el momento adecuado.

El sistema se concentra en cuatro problemas:

1. Evitar que dos terminales vendan la última unidad del mismo producto.
2. Mantener una comanda coherente aunque una réplica o el líder se caigan.
3. Liberar bebidas, entradas, platos fuertes y postres en el orden real del servicio.
4. Mostrar durante la defensa qué ocurre dentro del sistema distribuido, paso a paso.

OsteriaFlow no implementa pagos, facturación, reservas, división de cuentas, propinas, perfiles de clientes ni autenticación. Esas funciones quedaron fuera del alcance de forma intencional.

## 2. Estado final del proyecto

El proyecto cumple los requisitos funcionales y distribuidos de la consigna:

- Tiene tres réplicas independientes.
- Implementa una máquina de estados replicada con un algoritmo Raft propio.
- Incluye operaciones con dos garantías distintas: escrituras linearizables y lecturas eventuales locales.
- Recupera una réplica que vuelve con su disco o sin estado.
- Elige un nuevo líder cuando cae el anterior.
- Conserva las escrituras confirmadas después del cambio de líder.
- Evita efectos duplicados durante reintentos mediante `request_id`.
- Define y demuestra el comportamiento durante una partición.
- Incluye los cinco escenarios obligatorios.
- Guarda historiales y salidas de `check.py`.
- Mide latencia y periodos sin respuesta.
- Proporciona interfaces reales para Manager, tres Meseros, Cocina y Espectador.
- Incluye pruebas unitarias del dominio y del veredicto visual.

La validación final aprobó 15 de 15 pruebas unitarias y 5 de 5 escenarios distribuidos. La evidencia reproducible se encuentra en [`historiales/validacion-final/`](historiales/validacion-final/).

## 3. Arquitectura general

El despliegue completo tiene nueve servicios:

| Servicio | Cantidad | Puerto de host | Responsabilidad |
| --- | ---: | --- | --- |
| Réplica | 3 | 8001, 8002 y 8003 | Consenso, persistencia y estado del restaurante |
| Manager | 1 | 9000 | Publicación de inventario y supervisión |
| Mesero | 3 | 9001, 9002 y 9003 | Creación de comandas y liberación de tiempos |
| Cocina | 1 | 9004 | Preparación y avance de tickets |
| Espectador | 1 | 9005 | Ejecución y narración de pruebas distribuidas |

```mermaid
flowchart TB
    M[Manager :9000]
    W1[Mesero 1 :9001]
    W2[Mesero 2 :9002]
    W3[Mesero 3 :9003]
    K[Cocina :9004]
    S[Espectador :9005]

    M --> C[Cliente HTTP con redirección y reintentos]
    W1 --> C
    W2 --> C
    W3 --> C
    K --> C
    S --> C

    C --> N1[N1 seguidor :8001]
    C --> N2[N2 líder :8002]
    C --> N3[N3 seguidor :8003]

    N1 <-->|RequestVote y AppendEntries| N2
    N2 <-->|RequestVote y AppendEntries| N3
    N1 <-->|RequestVote y AppendEntries| N3
```

Las interfaces no guardan el estado autoritativo. Todas consultan o modifican el estado de las réplicas mediante HTTP. Si una escritura llega a un seguidor, este devuelve la dirección lógica del líder y el cliente reintenta con el mismo identificador.

## 4. Flujo completo de una jornada

### 4.1 Apertura del turno

1. El mánager abre la terminal de Manager.
2. Selecciona Almuerzo, Cena o Brunch.
3. Define la cantidad disponible de los 11 productos limitados.
4. Publica todo el plan en una sola operación `configure_daily_stock`.
5. Raft replica la operación y la confirma con dos de tres nodos.
6. Solo después de la confirmación las demás terminales ven el plan publicado.

La publicación es atómica: no puede quedar medio inventario actualizado y medio inventario anterior.

### 4.2 Creación de una comanda

1. El mesero busca o filtra productos.
2. Selecciona mesa, número de comensales, cantidades y notas.
3. La terminal envía `submit_order` con un `request_id` único.
4. El líder valida todos los productos y todas las cantidades.
5. Si falta stock de un producto limitado, rechaza la comanda completa.
6. Si existe stock, descuenta todas las unidades limitadas en una sola transición.
7. Crea las líneas de la comanda y libera bebidas y el primer tiempo de comida.
8. La respuesta se entrega cuando la entrada está confirmada y aplicada por una mayoría.

No existe una reserva parcial. Si una comanda contiene cinco líneas y una no tiene stock, ninguna se vende.

### 4.3 Pase por tiempos

```mermaid
flowchart LR
    A[Comanda confirmada] --> B[Bebidas y primer tiempo en cola]
    B --> C[Mesero pulsa liberar siguiente tiempo]
    C --> D[Plato fuerte en cola]
    D --> E[Mesero pulsa liberar postre]
    E --> F[Postre en cola]
    F --> G[Todos los productos servidos]
    G --> H[Comanda completed]
```

Los productos comienzan con uno de dos estados:

- `queued`: bebida o primer tiempo liberado inmediatamente.
- `held`: producto retenido hasta que el mesero libere su tiempo.

`fire_course` solo permite liberar el siguiente tiempo válido. No se puede enviar el postre antes del plato fuerte ni liberar dos veces el mismo tiempo.

### 4.4 Trabajo de cocina

Cada ticket pertenece a una estación:

- `cold`: línea fría.
- `hot`: línea caliente.
- `pastry`: pastelería.
- `bar`: bebidas y vinos.

El avance es monótono:

```text
held -> queued -> preparing -> ready -> served
```

Cocina solo controla las tres transiciones visibles `queued -> preparing -> ready -> served`. No puede devolver un ticket a un estado anterior ni saltarse un paso. Cuando todas las líneas están `served`, la comanda pasa a `completed`.

### 4.5 Cancelación

Una comanda abierta puede cancelarse mientras ningún producto haya entrado en preparación. `cancel_order` devuelve el stock limitado exactamente una vez y cambia el estado a `cancelled`. Un segundo intento no vuelve a sumar inventario porque la comanda ya no está abierta y el `request_id` también está deduplicado.

## 5. Carta del restaurante

El catálogo contiene 28 productos, siete categorías, cuatro estaciones y cuatro tipos de tiempo. Once productos administran unidades limitadas.

| ID | Producto | Categoría | Tiempo | Estación | Precio | Limitado |
| --- | --- | --- | --- | --- | ---: | :---: |
| `burrata` | Burrata al pomodoro | antipasti | entrada | fría | USD 16 | No |
| `calamari` | Calamari fritti | antipasti | entrada | caliente | USD 18 | No |
| `arancini` | Arancini al tartufo | antipasti | entrada | caliente | USD 17 | No |
| `carpaccio` | Carpaccio di manzo | antipasti | entrada | fría | USD 22 | Sí |
| `polpo` | Polpo alla griglia | antipasti | entrada | caliente | USD 24 | Sí |
| `tagliatelle` | Tagliatelle al ragù | pasta | fuerte | caliente | USD 31 | No |
| `ravioli_aragosta` | Ravioli d'aragosta | pasta | fuerte | caliente | USD 39 | Sí |
| `risotto_funghi` | Risotto ai funghi porcini | pasta | fuerte | caliente | USD 34 | Sí |
| `gnocchi` | Gnocchi alla sorrentina | pasta | fuerte | caliente | USD 28 | No |
| `osso_buco` | Osso buco alla milanese | secondi | fuerte | caliente | USD 42 | Sí |
| `branzino` | Branzino arrosto | secondi | fuerte | caliente | USD 38 | Sí |
| `bistecca` | Bistecca alla Fiorentina | secondi | fuerte | caliente | USD 68 | Sí |
| `pollo_marsala` | Pollo al Marsala | secondi | fuerte | caliente | USD 33 | No |
| `melanzane` | Melanzane alla parmigiana | secondi | fuerte | caliente | USD 29 | No |
| `tiramisu` | Tiramisù della casa | dolci | postre | pastelería | USD 14 | Sí |
| `panna_cotta` | Panna cotta alla vaniglia | dolci | postre | pastelería | USD 13 | No |
| `cannoli` | Cannoli siciliani | dolci | postre | pastelería | USD 13 | No |
| `affogato` | Affogato al caffè | dolci | postre | pastelería | USD 11 | No |
| `barolo` | Barolo Riserva | vinos | bebida | bar | USD 145 | Sí |
| `brunello` | Brunello di Montalcino | vinos | bebida | bar | USD 128 | Sí |
| `prosecco` | Prosecco Superiore | vinos | bebida | bar | USD 52 | Sí |
| `pinot_grigio` | Pinot Grigio | vinos | bebida | bar | USD 14 | No |
| `aperol` | Aperol Spritz | cocktails | bebida | bar | USD 16 | No |
| `negroni` | Negroni classico | cocktails | bebida | bar | USD 17 | No |
| `bellini` | Bellini alla pesca | cocktails | bebida | bar | USD 16 | No |
| `limonata` | Limonata della casa | sin alcohol | bebida | bar | USD 7 | No |
| `acqua` | Acqua frizzante | sin alcohol | bebida | bar | USD 6 | No |
| `espresso` | Espresso doppio | sin alcohol y café | bebida | bar | USD 5 | No |

## 6. Interfaces de usuario

### 6.1 Manager

La terminal de Manager permite:

- cargar cantidades sugeridas;
- aumentar, disminuir o escribir el stock de cada producto limitado;
- publicar el inventario completo para Almuerzo, Cena o Brunch;
- distinguir unidades planificadas, vendidas y restantes;
- observar comandas abiertas y sus tiempos liberados;
- ver el líder, el periodo, el `commit_index` y la revisión de cada réplica;
- revisar la actividad confirmada del restaurante;
- cancelar una comanda que todavía no entró en preparación;
- reiniciar la jornada de demostración.

Los botones de fallas y escenarios no están en Manager. Se movieron a Espectador para separar la operación del restaurante del laboratorio de defensa.

### 6.2 Meseros 1, 2 y 3

Cada terminal de mesero permite:

- buscar por nombre o descripción;
- filtrar por las siete categorías;
- ver precio, etiquetas, estación y disponibilidad;
- agregar y retirar unidades del carrito;
- indicar mesa, comensales y notas;
- confirmar una comanda real;
- observar solamente sus mesas abiertas;
- liberar el siguiente tiempo válido;
- conocer la revisión local y el estado de sincronización.

Las tres terminales usan el mismo código, pero reciben identificadores distintos (`Mesero-1`, `Mesero-2` y `Mesero-3`). Esto permite demostrar clientes concurrentes reales.

### 6.3 Cocina

La vista de Cocina muestra:

- tickets en cola, preparando y listos;
- mesa, comensales, mesero, comanda y cantidad;
- filtros para línea fría, caliente, pastelería y bar;
- botones para comenzar, marcar listo y entregar;
- contadores por etapa;
- actividad confirmada del sistema.

Los productos retenidos no aparecen hasta recibir `fire_course`. Los productos ya servidos desaparecen del pase.

### 6.4 Espectador

Espectador es la interfaz de defensa. Sus cinco botones ejecutan pruebas reales, no animaciones pregrabadas. Para cada escenario muestra:

- el cliente que invoca la operación;
- el `request_id` utilizado;
- redirecciones al líder;
- latencia y réplica que respondió;
- topología de tres nodos;
- rol, periodo y revisión de cada réplica;
- retrasos, pausas y particiones;
- cambio de líder;
- progreso temporal del escenario;
- estado final de comandas e inventario;
- linearizability, convergencia y liderazgo único;
- costos p50 y operaciones sin respuesta;
- salida técnica completa de `check.py` en un panel desplegable.

Solo una demostración puede ejecutarse a la vez. El navegador consulta el trabajo en segundo plano cada 420 ms y agrega eventos nuevos sin recargar la página.

## 7. Estado replicado

Cada réplica persiste en su propio `run/NODO/disk.json`:

| Estructura | Contenido | Costo |
| --- | --- | --- |
| `term` | Periodo actual | O(1) |
| `voted_for` | Candidato votado en el periodo | O(1) |
| `log` | Entradas ordenadas de Raft | O(n) |
| `commit_index` | Última entrada confirmada | O(1) |
| `last_applied` | Última entrada aplicada | O(1) |
| `state.stock` | Inventario restante de 11 productos | O(p) |
| `state.stock_initial` | Inventario publicado al inicio | O(p) |
| `state.daily_plan` | Servicio y revisión de publicación | O(1) |
| `state.orders` | Comandas, líneas y estados | O(o + l) |
| `state.events` | Últimos 100 eventos del dominio | O(1) acotado |
| `dedup` | Resultado por `request_id` | O(r) |

El líder mantiene además estructuras volátiles:

- `next_index`: siguiente entrada que debe enviar a cada seguidor;
- `match_index`: última entrada conocida en cada seguidor;
- `pending`: solicitudes de clientes que esperan confirmación;
- `votes`: votos recibidos durante una elección.

## 8. Máquina de estados del restaurante

[`osteria_domain.py`](osteria_domain.py) contiene una función pura y determinista. Recibe un estado, una operación y sus argumentos; devuelve un nuevo estado y un resultado. No usa red, reloj, archivos ni variables aleatorias. Esta propiedad garantiza que todas las réplicas obtengan el mismo resultado al aplicar el mismo log.

Cada modificación crea un evento y aumenta `revision`. El historial visual conserva solamente los últimos 100 eventos para que el panel no crezca sin límite, aunque las comandas y el log sí se conservan completos durante la ejecución.

Las validaciones principales son:

- cantidades de stock entre 0 y 999;
- cantidades por línea entre 1 y 20;
- productos existentes;
- mesa, mesero y `order_id` obligatorios;
- `order_id` único;
- notas limitadas a 240 caracteres;
- reserva atómica de todo el stock;
- tiempos liberados en orden;
- estados de cocina monótonos;
- cancelación únicamente antes de preparar;
- restauración de inventario sin superar el valor inicial.

## 9. Operaciones y garantías

Todas las operaciones pertenecen al objeto lógico `osteriaflow`. Esta decisión permite que `check.py` compruebe el orden global de las escrituras que afectan inventario, comandas y cocina.

| Operación | Tipo | Garantía | Efecto |
| --- | --- | --- | --- |
| `reset_demo` | Escritura | Linearizable | Crea una jornada vacía y revisión 1 |
| `configure_daily_stock` | Escritura | Linearizable y atómica | Publica servicio e inventario limitado |
| `set_stock` | Escritura | Linearizable | Ajusta un producto limitado |
| `submit_order` | Escritura | Linearizable y efecto único | Valida, reserva stock y crea comanda |
| `fire_course` | Escritura | Linearizable | Libera el siguiente tiempo |
| `mark_item` | Escritura | Linearizable | Avanza un ticket de cocina |
| `cancel_order` | Escritura | Linearizable e idempotente | Cancela y devuelve stock una vez |
| `dashboard` | Lectura | Eventual local | Devuelve todo el estado aplicado |
| `availability` | Lectura | Eventual local | Devuelve inventario y plan diario |
| `get_order` | Lectura | Eventual local | Devuelve una comanda |
| `kitchen_queue` | Lectura | Eventual local | Devuelve tickets visibles de cocina |

### 9.1 Por qué las escrituras son linearizables

Vender inventario físico exige una única decisión global. Si `submit_order` fuera eventual, dos particiones podrían aceptar la última botella de Barolo. La convergencia posterior no podría cumplir ambas ventas sin inventar una unidad.

### 9.2 Por qué las lecturas son eventuales

Los paneles operativos pueden tolerar una revisión anterior durante una partición. Una lectura local no inicia una ronda de consenso, tiene menor latencia y puede seguir funcionando en la minoría. Convertir `dashboard` o `availability` en lecturas linearizables aumentaría el costo y las haría indisponibles fuera de la mayoría.

## 10. Implementación de Raft

[`app.py`](app.py) implementa elección, replicación, commit, aplicación y recuperación sin utilizar bibliotecas de consenso.

### 10.1 Elección

- Cada seguidor usa un timeout aleatorio entre 450 y 850 ms.
- Al vencer el timeout incrementa su periodo, vota por sí mismo y solicita votos.
- Una réplica vota solo una vez por periodo.
- El candidato debe tener un log al menos tan actualizado como el votante.
- Con dos votos de tres, el candidato se convierte en líder.
- Un mensaje con periodo superior obliga a volver al estado de seguidor.

### 10.2 Heartbeats y replicación

El líder envía `AppendEntries` aproximadamente cada 120 ms. Cada mensaje incluye:

- periodo y líder;
- índice y periodo de la entrada previa;
- entradas que faltan al seguidor;
- `leader_commit`.

El seguidor rechaza un prefijo incompatible. El líder reduce `next_index` y vuelve a intentar hasta encontrar el último prefijo común. Después reemplaza entradas conflictivas y copia el sufijo correcto.

### 10.3 Confirmación

Una entrada queda confirmada cuando está almacenada en una mayoría. El líder solo avanza directamente el commit usando una entrada de su periodo actual, como exige Raft.

Cada nuevo líder agrega una entrada `__raft_noop__`. Al confirmar ese no-op también arrastra de forma segura las entradas heredadas de periodos anteriores. Esto evita perder una escritura que el líder anterior alcanzó a replicar antes de caer.

### 10.4 Aplicación y deduplicación

Las entradas confirmadas se aplican en orden. Antes de ejecutar una operación se consulta `dedup`:

- si el `request_id` ya existe, se devuelve el resultado guardado;
- si no existe, se ejecuta la máquina de estados y se conserva el resultado.

El cliente reutiliza el mismo identificador al cambiar de réplica o seguir una redirección. Por eso un timeout o un failover no descuentan inventario dos veces.

### 10.5 Recuperación

Una réplica que vuelve carga `disk.json`. Si vuelve con `--empty`, comienza sin log ni estado útil. Permanece con `ready = false` hasta recibir un `AppendEntries` válido. El líder usa `next_index` y `match_index` para reenviar desde el prefijo necesario. La réplica aplica las entradas comprometidas y solo después responde lecturas locales.

## 11. Modelo de fallas

El proyecto supone:

- red asíncrona;
- mensajes retrasados, perdidos o reordenados;
- nodos crash-stop con recuperación;
- almacenamiento estable mientras el disco no se elimine de forma explícita;
- relojes locales útiles solo para timeouts;
- ausencia de reloj global;
- máximo una réplica caída para conservar disponibilidad de escritura;
- ausencia de comportamiento bizantino.

Con tres nodos, la mayoría es dos. Una caída conserva quórum; dos caídas eliminan disponibilidad de escritura.

[`chaos.py`](chaos.py) inyecta:

- `kill`: detiene una réplica;
- `start`: recupera una réplica con disco;
- `start --empty`: recupera una réplica sin estado;
- `pause`: congela procesamiento;
- `partition`: bloquea mensajes entre grupos;
- `delay`: retrasa mensajes salientes;
- `heal`: elimina todas las fallas de red y pausas.

## 12. Comunicación HTTP

### 12.1 Rutas de cada réplica

| Método y ruta | Uso |
| --- | --- |
| `POST /msg` | Mensajes Raft entre réplicas |
| `POST /client` | Operaciones de clientes |
| `GET /status` | Rol, periodo, líder, commit y revisión |

El runtime de [`node.py`](node.py) coloca mensajes, ticks y solicitudes en una sola cola. La lógica de `app.py` se ejecuta en un solo hilo y no necesita locks internos.

### 12.2 Rutas de cada terminal web

| Método y ruta | Uso |
| --- | --- |
| `GET /` | Interfaz HTML común |
| `GET /styles.css` | Estilos responsivos |
| `GET /app.js` | Lógica de las cuatro vistas |
| `GET /api/config` | Rol, estación, carta y terminales |
| `GET /api/state` | Estado local, clúster y fallas |
| `POST /api/command` | Operación autorizada para el rol |
| `POST /api/scenario/start` | Inicia una demostración en Espectador |
| `GET /api/scenario/status` | Consulta eventos y resultado de la demostración |
| `POST /api/scenario/continue` | Reanuda exactamente la pausa guiada activa |

La API aplica autorización funcional por rol, aunque no autenticación de identidad:

- Manager: inventario, cancelación y reinicio.
- Mesero: comanda, liberación y cancelación.
- Cocina: avance de tickets.
- Espectador: escenarios.

## 13. Cliente y manejo de reintentos

[`client.py`](client.py) registra para cada operación:

- identificador;
- cliente;
- operación y argumentos;
- hora de invocación;
- hora de finalización;
- respuesta o error;
- réplica que atendió.

Cuando una réplica devuelve `redirect`, el cliente cambia al líder. Ante falta de respuesta prueba otra réplica mientras no venza el timeout. Todos los intentos conservan el mismo `request_id`.

`final()` consulta cada réplica por separado. Esas tres lecturas finales permiten demostrar convergencia después de sanar la red.

## 14. Verificador

[`check.py`](check.py) realiza cuatro verificaciones:

1. **Linearizability.** Busca un orden secuencial compatible con los intervalos reales y con `spec.apply`.
2. **Convergencia.** Comprueba que las lecturas finales de las tres réplicas sean iguales y que el valor pueda producirse a partir del historial.
3. **Liderazgo.** Lee `roles.log` y comprueba que un periodo no tenga dos líderes diferentes.
4. **Costo.** Calcula latencia p50, p95, respuestas faltantes y mayor intervalo sin respuestas correctas.

Una solicitud sin respuesta se considera incierta: pudo aplicarse o no. El verificador prueba ambas posibilidades cuando reconstruye un historial.

[`spec.py`](spec.py) declara las garantías, las lecturas, el estado inicial, la clave lógica y la función secuencial usada por el checker.

## 15. Escenarios de prueba

### 15.1 Normal

Ejecuta las 11 operaciones declaradas. Publica stock, ajusta Barolo, crea una comanda, libera todos los tiempos, mueve todas las líneas por cocina, completa el servicio, crea otra comanda y la cancela.

Resultado esperado: todas las respuestas son correctas, la comanda principal termina `completed`, la cancelada devuelve su inventario y las tres réplicas convergen.

### 15.2 Caída de réplica

Detiene un seguidor, confirma una comanda y libera un tiempo con las dos réplicas restantes. Después reinicia el seguidor con `--empty`.

Resultado esperado: la mayoría sigue escribiendo y la réplica vacía recupera el log completo antes de responder.

### 15.3 Caída del líder

Publica una sola botella de Barolo. Dos clientes comienzan escrituras simultáneas y el líder cae mientras ambas están activas.

Resultado esperado: se elige otro líder, exactamente una comanda compra la botella, la otra recibe rechazo por stock y el líder anterior vuelve como seguidor.

### 15.4 Partición

Separa líder más un seguidor de la tercera réplica. La mayoría confirma una comanda; la minoría responde una lectura local atrasada. Luego la red sana.

Resultado esperado: la minoría no confirma escrituras, puede leer su estado anterior y finalmente converge con la mayoría.

### 15.5 Límite del modelo

Apaga dos réplicas y deja al líder sin quórum durante `submit_order`.

Resultado esperado: el cliente no recibe confirmación. Al recuperar la mayoría, la entrada puede confirmarse o descartarse; el cliente no puede inferir el resultado a partir del timeout. En cualquier caso, las réplicas terminan iguales y el efecto no se duplica.

## 16. Pruebas automatizadas

[`tests/test_domain.py`](tests/test_domain.py) comprueba:

- reserva atómica de inventario;
- cobertura de alimentos y bebidas;
- publicación atómica del plan diario;
- liberación inmediata de bebidas;
- orden de los tiempos;
- cancelación y devolución única;
- cálculo de planificado, vendido y restante;
- transiciones monótonas de cocina;
- cierre automático del servicio.

[`tests/test_web.py`](tests/test_web.py) comprueba:

- conversión de `check.py` a veredicto estructurado;
- rechazo visual de una salida fallida;
- aislamiento correcto de los veredictos por sección;
- exposición segura de una pausa guiada sin filtrar objetos internos;
- continuación de la pausa activa correcta;
- rechazo de identificadores de pausa antiguos o repetidos.

Comandos:

```sh
python -m unittest discover -s tests -v
python validate.py
```

La última inspección ejecutó además compilación de todos los archivos Python y validación sintáctica de `static/app.js`.

## 17. Despliegue

### 17.1 Docker

```sh
python cluster.py up
```

No se necesita mantener un `compose.yaml` manual. [`cluster.py`](cluster.py) genera `run/compose.yaml` con la imagen `python:3.12-slim`, tres réplicas y seis terminales web. El repositorio se monta en `/app`, y cada réplica usa su propio subdirectorio de disco.

Comandos útiles:

```sh
python cluster.py status
python chaos.py leader
python cluster.py down
```

### 17.2 Procesos locales

```sh
python cluster.py up --local
```

Este modo ejecuta el mismo `node.py`, `app.py`, protocolo HTTP, persistencia y fallas. Se conserva como alternativa de diagnóstico; la evidencia final se generó con los nueve servicios en Docker Desktop y WSL 2.

Para iniciar manualmente una terminal web local:

```powershell
$env:ROLE="manager"
$env:STATION_ID="Manager"
$env:WEB_PORT="9000"
python web.py
```

Cambie los valores para `waiter`, `kitchen` o `spectator` y para el puerto correspondiente.

## 18. Ejecución manual de escenarios

Con el clúster levantado:

```sh
python scenarios/normal.py
python check.py run/normal.jsonl --run run

python scenarios/replica.py
python check.py run/replica.jsonl --run run

python scenarios/lider.py
python check.py run/lider.jsonl --run run

python scenarios/particion.py
python check.py run/particion.jsonl --run run

python scenarios/limite.py
python check.py run/limite.jsonl --run run
```

La alternativa recomendada para la exposición es abrir Espectador en `http://localhost:9005`, conservar activo el modo guiado y utilizar sus cinco botones. Cada demostración se detiene en checkpoints que explican el estado observable, la propiedad distribuida demostrada y el siguiente paso. El guion completo para estudiar está en [`GUIA_EXPOSICION.md`](GUIA_EXPOSICION.md).

## 19. Evidencia y artefactos

| Ruta | Contenido |
| --- | --- |
| `historiales/validacion-final/*.jsonl` | Operaciones, tiempos y respuestas de cada escenario |
| `historiales/validacion-final/*-check.txt` | Veredicto completo de `check.py` |
| `historiales/validacion-final/n*/roles.log` | Cambios de rol y periodo |
| `historiales/validacion-final/RESUMEN.txt` | Resultado global |
| `output/pdf/proyecto.pdf` | Informe final |
| `output/docx/proyecto.docx` | Versión editable del informe |
| `VALIDACION.md` | Resumen de la corrida final conservada |

Las latencias son mediciones de una ejecución concreta y pueden variar entre computadoras. La propiedad importante es la relación observada: las lecturas locales evitan consenso, las escrituras esperan mayoría y el failover añade el tiempo de detección, elección y reintento.

## 20. Estructura del repositorio

| Archivo o carpeta | Responsabilidad |
| --- | --- |
| `app.py` | Implementación de Raft y conexión con el dominio |
| `osteria_domain.py` | Carta y máquina de estados determinista |
| `spec.py` | Especificación secuencial y garantías |
| `node.py` | Runtime HTTP y cola de una réplica |
| `client.py` | Cliente, reintentos e historial |
| `cluster.py` | Despliegue Docker o local |
| `chaos.py` | Inyección de fallas |
| `check.py` | Linearizability, convergencia, líderes y costos |
| `web.py` | Servidor de terminales y motor de demostraciones |
| `static/index.html` | Contenedor HTML común |
| `static/app.js` | Interfaces y comportamiento del navegador |
| `static/styles.css` | Diseño visual, animaciones y adaptación responsiva |
| `scenarios/` | Cinco escenarios obligatorios |
| `tests/` | Pruebas unitarias |
| `validate.py` | Validación integral y generación de evidencia |
| `historiales/` | Evidencia distribuida conservada |
| `report/` | Scripts y capturas usadas para generar el informe |
| `output/` | Entregables Word y PDF |

## 21. Decisiones de diseño

### Raft en lugar de CRDT

Un contador CRDT con gossip sería más disponible, pero permitiría que dos particiones gasten la misma unidad antes de converger. Para inventario físico limitado, converger después no repara la sobreventa.

### Raft en lugar de ABD

ABD funciona bien para un registro individual. Una comanda modifica varios productos, crea un objeto y cambia el flujo de cocina en una sola transición condicional. Un log global representa mejor esa atomicidad.

### Lecturas locales en lugar de quórums de lectura

Las pantallas se actualizan con frecuencia y no toman por sí solas decisiones irreversibles. Aceptar una revisión anterior permite menor latencia y disponibilidad durante una partición.

### Biblioteca estándar

El backend no necesita paquetes externos. HTTP, threads, persistencia JSON y procesos se implementan con la biblioteca estándar de Python, conforme al proyecto base.

## 22. Límites conocidos

- Sin dos réplicas no hay escritura disponible.
- Un timeout representa resultado desconocido, no un fracaso definitivo.
- El log crece O(n) porque no hay snapshots ni compactación.
- La tabla de deduplicación crece O(r).
- Una lectura eventual puede quedar atrasada durante una partición.
- La pérdida permanente de los discos de dos réplicas está fuera del modelo.
- No se toleran fallas bizantinas ni corrupción deliberada.
- No existen autenticación, autorización criptográfica ni TLS.
- El archivo de fallas es un mecanismo del laboratorio, no una solución de producción.
- La persistencia JSON reescribe el archivo completo y está pensada para la escala académica.
- Los trabajos de Espectador se conservan en memoria y desaparecen al reiniciar la terminal.
- No se implementaron pagos, reservas ni procesos financieros.

## 23. Guion breve para la defensa

La versión ampliada, con las pausas exactas de cada escenario, conceptos y preguntas probables, está en [`GUIA_EXPOSICION.md`](GUIA_EXPOSICION.md).

1. Levantar el clúster y abrir Manager, un Mesero, Cocina y Espectador.
2. Publicar cantidades desde Manager.
3. Crear una comanda con bebida, entrada, fuerte y postre.
4. Mostrar que Cocina recibe bebida y entrada, pero no los siguientes tiempos.
5. Liberar el fuerte y el postre desde Mesero.
6. Ejecutar en Espectador caída del líder o partición.
7. Explicar la topología, el cambio de periodo y el veredicto.
8. Comparar una lectura local con una escritura linearizable.
9. Ejecutar el límite del modelo y explicar por qué un timeout es incierto.
10. Cerrar con las fronteras del diseño: mayoría, compactación, autenticación y fallas bizantinas.

## 24. Lista final de entrega

- [x] Aplicación elegida y alcance definidos.
- [x] Tabla de operaciones y garantías.
- [x] Cambio de garantía y consecuencia explicados.
- [x] Modelo del sistema declarado.
- [x] Estado de cada réplica y costos descritos.
- [x] Alternativas descartadas justificadas.
- [x] Tres réplicas funcionales.
- [x] Recuperación con y sin estado.
- [x] Failover del líder con escrituras concurrentes.
- [x] Partición y recuperación.
- [x] Escenario en el límite del modelo.
- [x] Historiales y salidas de `check.py`.
- [x] Comparación de costos.
- [x] Interfaces de Manager, tres Meseros, Cocina y Espectador.
- [x] Pruebas unitarias y validación integral aprobadas.
- [x] Informe PDF final revisado visualmente.
- [ ] Crear `proyecto.zip` cuando se autorice la entrega empaquetada.

