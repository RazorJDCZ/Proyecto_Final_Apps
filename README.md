# OsteriaFlow

OsteriaFlow es un sistema distribuido de comandas inspirado en el servicio de un restaurante italiano. El manager publica el inventario limitado de cada turno, tres terminales de sala crean comandas y liberan sus tiempos, y cocina coordina las estaciones fría, caliente, pastelería y bar.

El alcance excluye pagos, facturación, división de cuentas, reservas y cuentas de usuario. El proyecto usa Python 3.11 o superior y solamente la biblioteca estándar.

## Inicio rápido

Con Docker Desktop:

```sh
python cluster.py up
```

Sin Docker:

```sh
python cluster.py up --local
```

El modo Docker levanta nueve servicios:

| Componente | Dirección |
| --- | --- |
| Manager | http://localhost:9000 |
| Mesero 1 | http://localhost:9001 |
| Mesero 2 | http://localhost:9002 |
| Mesero 3 | http://localhost:9003 |
| Cocina | http://localhost:9004 |
| Espectador y laboratorio visual | http://localhost:9005 |
| Réplicas | http://localhost:8001, 8002 y 8003 |

Para consultar el clúster y apagarlo:

```sh
python cluster.py status
python cluster.py down
```

En modo local, las terminales web se pueden iniciar en consolas separadas:

```powershell
$env:ROLE="manager"       # manager, waiter, kitchen o spectator
$env:STATION_ID="Manager"
$env:WEB_PORT="9000"
python web.py
```

## Recorrido manual

1. En **Manager**, pulsa `Cargar sugeridos`, ajusta las unidades con los controles táctiles, elige Almuerzo, Cena o Brunch y pulsa `Publicar disponibilidad`.
2. En **Mesero**, filtra los 28 productos entre antipasti, pasta, secondi, dolci, vinos, cocktails y bebidas sin alcohol. Selecciona mesa, comensales, cantidades y notas.
3. Al confirmar, el clúster reserva de forma atómica el stock limitado. Dos meseros no pueden vender la misma última botella.
4. Bebidas y primer tiempo llegan inmediatamente a sus estaciones. Los platos fuertes y postres permanecen retenidos hasta que el mesero los libera.
5. En **Cocina**, cada ticket avanza únicamente por `En cola`, `Preparando`, `Listo` y `Entregado`.
6. En **Espectador**, cada escenario distribuido se ejecuta con un botón y se narra en vivo mediante la topología, el flujo de operaciones, los cambios de líder, las fallas y el veredicto estructurado de `check.py`.

## Operaciones y garantías

| Operación | Garantía | Mecanismo | Si cae líder o réplica | Durante una partición | Costo esperado |
| --- | --- | --- | --- | --- | --- |
| `configure_daily_stock` | Linearizability; publicación atómica | Una entrada en el log Raft | Espera la elección si cae el líder; tolera una réplica caída | Solo la mayoría publica; nunca queda un plan parcial | Una ronda a la mayoría y persistencia en disco |
| `set_stock` | Linearizability | Máquina de estados replicada | Igual que la publicación diaria | La minoría rechaza | Una ronda a la mayoría |
| `submit_order` | Linearizability y efecto único por `request_id` | Log Raft, validación condicional y tabla de deduplicación | El cliente reintenta con el nuevo líder sin duplicar la comanda | Solo la mayoría acepta; evita sobreventa | Una ronda a la mayoría, más reintentos durante failover |
| `fire_course` | Linearizability | Transición condicional en el log | Una confirmación no se pierde | Solo la mayoría libera tiempos | Una ronda a la mayoría |
| `mark_item` | Linearizability | Transición monótona en el log | Continúa con dos réplicas | Solo la mayoría cambia cocina | Una ronda a la mayoría |
| `cancel_order` | Linearizability e idempotencia | Log y devolución única del inventario | Continúa después de elegir líder | Solo la mayoría cancela | Una ronda a la mayoría |
| `dashboard`, `availability`, `get_order`, `kitchen_queue` | Consistencia eventual | Lectura del estado local aplicado | Cualquier réplica sincronizada responde | Ambos lados pueden leer; la minoría puede estar atrasada | Sin mensajes entre réplicas y menor latencia |

La diferencia de garantías es intencional. Las escrituras condicionales necesitan un orden global; las pantallas toleran ver una revisión anterior durante unos segundos y por eso leen localmente.

### Qué se rompería al cambiar una garantía

Si `submit_order` fuera eventual, dos lados de una partición podrían aceptar simultáneamente la última botella de Barolo. Al unir los estados no existiría una solución que preserve ambas ventas y el límite físico del inventario.

Si `dashboard` fuera linearizable, cada actualización visual tendría que contactar al líder y esperar una mayoría. La pantalla sería más reciente, pero aumentaría la latencia y dejaría de estar disponible en la minoría. Esa garantía es más costosa de lo que necesita un panel operativo.

## Modelo del sistema

- Tres réplicas independientes, sin memoria ni base de datos compartida por la lógica de la aplicación.
- Red asíncrona: los mensajes pueden retrasarse, perderse o llegar fuera de orden.
- Fallas crash-stop con recuperación; no se consideran nodos bizantinos.
- Los relojes locales solo se usan para timeouts y no determinan el orden de las operaciones.
- Una mayoría de dos réplicas confirma las escrituras. El sistema tolera la caída de una réplica a la vez.
- Una réplica puede volver con su disco o sin estado. Antes de responder lecturas, recupera el log comprometido.
- Los votos, periodos y entradas del log se guardan en disco. Una réplica ignora mensajes de periodos anteriores.
- Al ser elegido, cada líder añade un no-op de su periodo. Esto permite confirmar de forma segura entradas heredadas del líder anterior antes de responder reintentos.
- La pérdida simultánea de la mayoría elimina disponibilidad de escritura. La pérdida permanente de los discos de una mayoría está fuera del modelo.

## Estado de cada réplica

Cada réplica persiste:

- `term` y `voted_for`: periodo actual y voto estable, costo constante.
- `log`: secuencia de operaciones ordenadas, costo de memoria y disco O(n).
- `commit_index` y `last_applied`: límites de confirmación y aplicación, costo constante.
- Estado de OsteriaFlow: plan diario, inventario inicial/restante, comandas, líneas, tiempos, estados de cocina y eventos.
- Tabla `dedup`: resultado por `request_id`, costo O(r) para conservar el efecto único de todos los reintentos.

El líder mantiene además `next_index`, `match_index` y solicitudes pendientes, con costo O(N) respecto al número de réplicas. Una escritura normal envía AppendEntries a las otras réplicas y espera una confirmación adicional.

Una alternativa sería mantener inventario con contadores CRDT y gossip. Se descartó porque un contador que converge después no impide que dos particiones vendan la misma unidad. ABD serviría para registros independientes, pero las comandas modifican inventario, orden y tiempos en una sola transición condicional; el log replicado representa mejor esa atomicidad.

## Escenarios requeridos

La forma recomendada de exponerlos es abrir **Espectador** en http://localhost:9005. Sus cinco botones ejecutan pruebas reales contra las tres réplicas y muestran paso a paso cada solicitud, redirección, confirmación, falla inyectada, elección, recuperación y lectura final. El modo guiado se detiene en los puntos conceptualmente importantes y explica qué ocurrió, por qué importa y qué sucederá al continuar. El resultado presenta por separado linearizability, convergencia, liderazgo y costos; la salida técnica completa queda disponible como evidencia desplegable.

El guion de estudio y las explicaciones de cada pausa se encuentran en [`GUIA_EXPOSICION.md`](GUIA_EXPOSICION.md).

Los mismos escenarios también pueden ejecutarse por consola con el clúster levantado:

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

- **Normal:** ejecuta todas las operaciones, completa una comanda con bebida y tres tiempos, y cancela otra.
- **Réplica:** una seguidora cae, se realizan escrituras y vuelve sin disco; recupera el log antes de las lecturas finales.
- **Líder:** dos clientes comienzan escrituras concurrentes; el líder cae con ambas todavía pendientes; el nuevo líder acepta exactamente una venta de la última botella.
- **Partición:** la mayoría confirma una comanda mientras la minoría ofrece una lectura local atrasada; al sanar, las tres convergen.
- **Límite:** se pierde la mayoría. La escritura no recibe confirmación y su resultado queda desconocido para el cliente. Al recuperar el quórum puede confirmarse o descartarse, pero las réplicas convergen y un reintento con el mismo `request_id` no duplica el efecto.

La validación integral ejecuta las pruebas, escenarios y `check.py`, y reemplaza una única carpeta de evidencia final:

```sh
python validate.py          # Docker
python validate.py --local  # procesos locales
```

Las salidas quedan en `historiales/validacion-final/`.

## Comparación de costos

`check.py` presenta latencia p50, p95 y tiempo sin respuestas para cada operación. En el escenario normal se compara `get_order`/otras lecturas locales eventuales con las escrituras linearizables. Las lecturas no envían mensajes de consenso; las escrituras esperan una mayoría. En el escenario de líder, el tiempo sin respuesta muestra el costo adicional de la elección y los reintentos.

Los valores exactos de la última ejecución están en `historiales/validacion-final/*-check.txt` y se resumen en `VALIDACION.md`.

## Límites conocidos

- Sin mayoría no hay disponibilidad de escritura. Una solicitud que termina en timeout puede confirmarse después de recuperar el quórum, por lo que el cliente no puede asumir ni éxito ni fracaso; es el límite demostrado por `limite.py`.
- El log y la tabla de deduplicación crecen con el número de solicitudes. No se implementaron snapshots ni compactación porque no son necesarios para la escala del proyecto.
- Una lectura eventual puede estar atrasada durante una partición, aunque nunca inventa una operación no comprometida.
- La pérdida permanente de los discos de dos réplicas puede perder datos y está fuera del modelo.
- No se modelan fallas bizantinas, corrupción deliberada del disco ni autenticación de usuarios.

## Archivos principales

- `app.py`: Raft, persistencia, recuperación y deduplicación.
- `osteria_domain.py`: catálogo y máquina de estados determinista.
- `spec.py`: especificación secuencial y garantías.
- `web.py` y `static/`: terminales interactivas, API de demostraciones y vista Espectador animada.
- `scenarios/`: cinco demostraciones requeridas.
- `tests/`: pruebas del dominio y flujo completo.
- `validate.py`: validación integral y evidencia reproducible.

