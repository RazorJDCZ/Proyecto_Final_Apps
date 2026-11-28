# Validación final de OsteriaFlow

Fecha: 28 de noviembre de 2026.

## Resultado global

La ejecución `python validate.py` terminó con código 0 sobre Docker Desktop y WSL 2.

- 15 de 15 pruebas unitarias aprobadas.
- 5 de 5 escenarios distribuidos aprobados por `check.py`.
- Linearizability: cumple en todos los historiales.
- Convergencia: las tres réplicas terminan iguales.
- Liderazgo: nunca se observan dos líderes en el mismo periodo.
- Sintaxis de Python y JavaScript: válida.
- Evidencia final: `historiales/validacion-final/`.
- El failover confirma entradas heredadas mediante el no-op estándar del nuevo periodo de Raft.

## Cobertura funcional

El catálogo contiene 28 productos en 7 categorías, 11 de ellos con disponibilidad limitada. Las comandas incluyen bebidas, entradas, platos fuertes y postres, distribuidos entre estaciones fría, caliente, pastelería y bar.

El escenario normal ejecutó todas las operaciones declaradas en `spec.py`:

- `reset_demo`
- `configure_daily_stock`
- `set_stock`
- `submit_order`
- `fire_course`
- `mark_item`
- `cancel_order`
- `dashboard`
- `availability`
- `get_order`
- `kitchen_queue`

La comanda principal terminó en estado `completed`, incluyendo la bebida. Una segunda comanda fue cancelada y devolvió el inventario exactamente una vez.

## Escenarios distribuidos

### Operación normal

Se registraron 25 operaciones correctas y tres lecturas finales. Las tres réplicas terminaron en revisión 20. El checker no encontró violaciones.

### Caída y recuperación de réplica

Una seguidora cayó, se confirmaron una comanda y un nuevo tiempo, y la réplica volvió sin estado. Recuperó el log completo antes de responder. Las tres terminaron en revisión 4.

### Caída del líder durante escrituras

Dos clientes iniciaron simultáneamente la compra de la última botella. Se retrasaron los mensajes del líder y se verificó que ambos hilos continuaban activos antes de apagarlo. Después del failover, exactamente una comanda fue aceptada y la otra fue rechazada por falta de stock. Las tres réplicas terminaron en revisión 4.

### Partición de red

La mayoría confirmó una comanda. La minoría continuó ofreciendo una lectura eventual local atrasada. Al sanar la red, las tres réplicas convergieron en revisión 3.

### Límite del modelo

Se apagaron dos réplicas. Sin mayoría, `submit_order` no recibió confirmación y el cliente quedó con resultado desconocido. En esta ejecución, la entrada pendiente no llegó a confirmarse y las tres réplicas convergieron en revisión 2. El desenlace opuesto también sería válido: una entrada sin respuesta puede confirmarse después de recuperar el quórum. Este es precisamente el límite demostrado: un timeout no permite afirmar si la operación finalmente se aplicará.

## Comparación de costos

En la ejecución normal, las lecturas eventuales locales fueron claramente más baratas:

| Operación | Garantía | Latencia observada |
| --- | --- | ---: |
| `dashboard` | Eventual local | 18 ms |
| `kitchen_queue` | Eventual local | 4 ms |
| `get_order` | Eventual local | 20 ms |
| `configure_daily_stock` | Linearizable | 30 ms |
| `set_stock` | Linearizable | 36 ms |
| `submit_order` | Linearizable | 34 ms |
| `fire_course` | Linearizable | 34 ms |
| `reset_demo` | Linearizable | 67 ms |

Durante la caída del líder, `submit_order` alcanzó una mediana de 511 ms, frente a 34 ms en operación normal. Este aumento corresponde a la elección, redirección y reintento requeridos para conservar la garantía.

En la partición, `availability` respondió en 3 ms desde una réplica local, mientras la escritura linearizable `submit_order` tomó 29 ms y solo pudo confirmarse en la mayoría.

## Verificación del frontend

- Manager: publicación atómica de disponibilidad y lectura de planificado/vendido/restante, sin controles del laboratorio.
- Meseros: búsqueda, siete filtros, carrito, mesa, comensales, notas y liberación de tiempos.
- Cocina: filtros por estación y transiciones monótonas de tickets.
- Espectador: cinco demostraciones independientes, modo guiado con pausas explicativas controladas por el expositor, progreso en vivo, topología animada, narración de eventos, metadatos por operación, estado final y veredicto visual.
- Los cinco botones del laboratorio existen únicamente en Espectador y usan operaciones y fallas reales contra las tres réplicas.
- Se ejecutaron desde la API visual los cinco recorridos: todos terminaron completos, generaron entre 21 y 91 eventos narrados y aprobaron linearizability, convergencia y liderazgo único.
- Los controles principales tienen tamaños táctiles, foco visible y adaptación para movimiento reducido.

## Entorno

La validación se ejecutó con Docker Desktop 4.100.1, Docker Engine 29.9.3 y WSL 2. El despliegue levantó nueve contenedores independientes: tres réplicas, Manager, tres terminales de mesero, Cocina y Espectador. Las réplicas se comunicaron por la red interna de Docker y expusieron únicamente sus puertos HTTP al host. El modo `--local` se conserva como alternativa de diagnóstico, pero no se usó para esta evidencia final.

## Evidencia conservada

`historiales/validacion-final/` contiene exclusivamente:

- cinco historiales `.jsonl`;
- cinco salidas de `check.py` sin violaciones;
- `roles.log` para las tres réplicas;
- `RESUMEN.txt` con `RESULTADO: SIN VIOLACIONES`.

Las ejecuciones antiguas o fallidas fueron retiradas para evitar evidencia contradictoria.

