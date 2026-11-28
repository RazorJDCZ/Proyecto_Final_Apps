# Guía de exposición de OsteriaFlow

**Autor:** Juan Diego Cadena  
**Código:** 329220  
**Proyecto final:** Aplicaciones Distribuidas

Esta guía sirve para estudiar y conducir la demostración. No reemplaza la documentación técnica: resume qué mostrar, qué significa cada resultado y cómo responder las preguntas más probables.

## 1. La idea central en 30 segundos

OsteriaFlow es un sistema distribuido de comandas para un restaurante italiano. El Manager publica el inventario limitado del turno, tres terminales de Mesero crean comandas y liberan cada tiempo, y Cocina prepara bebidas, entradas, platos fuertes y postres en el orden correcto.

El problema distribuido principal es evitar conflictos entre terminales. Si queda una sola botella de Barolo y dos meseros intentan venderla al mismo tiempo, solamente una comanda puede ser aceptada. Para conseguirlo, tres réplicas mantienen una máquina de estados mediante Raft: las escrituras se ordenan en un log y se confirman con una mayoría de dos nodos.

Las escrituras que cambian inventario o comandas son **linearizables**. Las consultas de las pantallas son **eventuales y locales**. Esta diferencia conserva la seguridad de las decisiones irreversibles sin obligar a que cada actualización visual ejecute consenso.

## 2. Qué partes tiene el sistema

Docker levanta nueve contenedores:

- Tres réplicas: `n1`, `n2` y `n3`.
- Manager: `http://localhost:9000`.
- Mesero 1: `http://localhost:9001`.
- Mesero 2: `http://localhost:9002`.
- Mesero 3: `http://localhost:9003`.
- Cocina: `http://localhost:9004`.
- Espectador: `http://localhost:9005`.

Las interfaces no comparten memoria entre ellas. Todas se comunican por HTTP con las réplicas. Cada réplica tiene su propio proceso, log, estado y almacenamiento. Docker representa las distintas computadoras y la red interna que las conecta.

```mermaid
flowchart LR
    M[Manager]
    W1[Mesero 1]
    W2[Mesero 2]
    W3[Mesero 3]
    K[Cocina]
    S[Espectador]

    M --> R
    W1 --> R
    W2 --> R
    W3 --> R
    K --> R
    S --> R

    subgraph R[Clúster Raft]
        N1[N1]
        N2[N2]
        N3[N3]
        N1 <--> N2
        N2 <--> N3
        N1 <--> N3
    end
```

## 3. Vocabulario que debes dominar

### Réplica

Es una copia independiente del servicio. Cada réplica conserva el mismo log confirmado y aplica las operaciones en el mismo orden.

### Líder

Es la réplica que recibe y ordena las escrituras durante un periodo. Si una solicitud llega a un seguidor, el cliente es redirigido al líder.

### Periodo o term

Es el número de una elección de Raft. Un periodo mayor invalida la autoridad de líderes y mensajes antiguos. Nunca debe haber dos líderes válidos en el mismo periodo.

### Log

Es la secuencia ordenada de operaciones. Todas las réplicas aplican las entradas confirmadas en el mismo orden; por eso terminan con el mismo inventario y las mismas comandas.

### Quórum o mayoría

Con tres réplicas, la mayoría es dos. Una escritura se confirma cuando el líder y al menos un seguidor la almacenan. El sistema tolera una réplica caída, pero no dos.

### Commit

Una entrada está confirmada cuando ya tiene el respaldo de la mayoría y puede aplicarse de forma segura a la máquina de estados.

### Linearizability

Cada operación parece ocurrir en un único instante entre su inicio y su respuesta. Aunque existan clientes concurrentes, el resultado equivale a algún orden secuencial válido que respeta el tiempo real.

### Consistencia eventual

Una lectura local puede mostrar una revisión anterior durante una falla, pero después de sanar la red las réplicas convergen. OsteriaFlow la usa únicamente para consultas visuales como `dashboard` y `availability`.

### Idempotencia y deduplicación

Los reintentos conservan el mismo `request_id`. Si la operación ya se aplicó, el sistema devuelve el resultado guardado en lugar de descontar inventario otra vez.

### Timeout

Significa que el cliente no recibió una respuesta a tiempo. No demuestra por sí solo que la operación fracasó: el resultado puede ser desconocido hasta consultar o reintentar.

## 4. Flujo funcional que conviene mostrar primero

Antes de las fallas distribuidas, demuestra que la aplicación resuelve el problema real del restaurante:

1. En Manager, carga las cantidades sugeridas, modifica alguna y publica la disponibilidad.
2. En un Mesero, crea una comanda con bebida, entrada, plato fuerte y postre.
3. Explica que el stock limitado se reserva de forma atómica al confirmar la comanda.
4. En Cocina, muestra que la bebida y la entrada aparecen inmediatamente.
5. En Mesero, libera el plato fuerte cuando la mesa está terminando la entrada.
6. Después libera el postre cuando termina el plato fuerte.
7. En Cocina, avanza cada ticket por `En cola`, `Preparando`, `Listo` y `Entregado`.

La relación con Osteria Sierra es directa: el mesero registra toda la comanda, pero cocina recibe los tiempos conforme la mesa avanza.

## 5. Cómo usar el Espectador

Abre `http://localhost:9005` y mantén activado **Modo guiado para exposición**. Cada escenario se detiene en puntos importantes. Lee primero el título, observa la topología y explica con tus palabras los bloques **Por qué importa** y **Qué ocurrirá después**. Pulsa **Continuar demostración** únicamente cuando hayas terminado la explicación.

El panel muestra:

- El líder actual y el número de periodo.
- Qué réplicas están disponibles o aisladas.
- Las solicitudes y respuestas de los clientes.
- Las fallas inyectadas y recuperaciones.
- El paso actual y el historial narrado.
- El veredicto de linearizability, convergencia, liderazgo y costos.

## 6. Escenario: operación normal

### Objetivo

Comprobar el flujo completo sin fallas: publicación atómica, comanda, liberación de tiempos, cocina, cancelación y devolución única del inventario.

### Pausa 1: inventario publicado de forma atómica

Qué ocurrió: el Manager publicó los límites de los once productos especiales en una sola operación y después ajustó Barolo a tres unidades. Las réplicas aplicaron la misma revisión.

Qué debes explicar: una publicación atómica impide que los meseros vean una combinación de cantidades viejas y nuevas. Todas las escrituras se ordenan en el log antes de modificar el estado.

Qué sigue: el Mesero creará una comanda completa. Bebida y entrada se liberarán de inmediato; plato fuerte y postre permanecerán retenidos.

### Pausa 2: orden completo del servicio

Qué ocurrió: Cocina recibió primero bebida y entrada. El Mesero liberó después el plato fuerte y finalmente el postre. Los tickets avanzaron de forma monótona hasta entregado.

Qué debes explicar: inventario, comandas, tiempos y estados de cocina están en la misma máquina de estados replicada. Ninguna terminal puede adelantar un tiempo o devolver un ticket a un estado anterior.

Qué sigue: se creará y cancelará una segunda comanda para demostrar que el stock vuelve exactamente una vez.

### Pausa final: convergencia

Qué ocurrió: las tres réplicas alcanzaron la misma revisión y el mismo índice confirmado.

Qué debes explicar: converger no basta para demostrar que todo estuvo bien; dos copias podrían coincidir en un resultado incorrecto. Por eso `check.py` también verifica el orden de las operaciones.

Resultado esperado: comanda principal completada, comanda secundaria cancelada, inventario restaurado una sola vez y ninguna violación.

## 7. Escenario: caída de una réplica

### Objetivo

Demostrar que el sistema sigue escribiendo con dos de tres réplicas y que el nodo caído recupera el log antes de volver a servir lecturas.

### Pausa 1: una réplica está caída, pero existe quórum

Qué ocurrió: un seguidor dejó de responder. El líder y el otro seguidor continúan comunicados.

Qué debes explicar: Raft necesita mayoría, no unanimidad. Dos nodos pueden confirmar una escritura sin esperar al tercero; la garantía sigue siendo linearizable.

Qué sigue: se enviará una comanda con la réplica todavía caída.

### Pausa 2: la mayoría confirmó trabajo nuevo

Qué ocurrió: la comanda y la liberación de un tiempo se almacenaron en los dos nodos disponibles. El nodo caído aún no conoce esas entradas.

Qué debes explicar: el nodo ausente no puede construir una historia alternativa porque no tiene mayoría. Cuando regrese, el líder usará `next_index` y `match_index` para localizar y reenviar lo que falta.

Qué sigue: la réplica volverá sin estado útil y permanecerá no disponible hasta ponerse al día.

### Pausa final: convergencia

Resultado esperado: el servicio nunca pierde disponibilidad de escritura, la réplica recuperada alcanza el mismo log y las tres lecturas finales coinciden.

## 8. Escenario: caída del líder

### Objetivo

Demostrar failover durante dos escrituras concurrentes sobre la última botella, sin sobreventa ni efectos duplicados.

### Pausa 1: dos clientes disputan una unidad

Qué ocurrió: Barolo quedó con una unidad y dos Meseros están listos para enviar comandas distintas.

Qué debes explicar: las solicitudes pueden ser concurrentes, pero el log debe imponer un único orden. Solo la primera operación válida puede consumir la botella.

Qué sigue: se retrasarán los mensajes, las dos solicitudes comenzarán y el líder caerá con ambas en curso.

### Pausa 2: elección de un nuevo líder

Qué ocurrió: el líder anterior quedó aislado y otro nodo obtuvo mayoría en un periodo superior.

Qué debes explicar: el periodo superior invalida la autoridad anterior. Raft exige que el ganador tenga un log suficientemente actualizado, evitando que una entrada ya confirmada desaparezca.

Qué sigue: la red sanará, el líder antiguo volverá como seguidor y los clientes reintentarán con sus mismos `request_id`.

### Pausa 3: una sola venta

Qué ocurrió: una comanda fue aceptada y la otra fue rechazada por stock insuficiente.

Qué debes explicar: el failover cambió quién ordenaba las escrituras, pero no cambió el orden global ni volvió a ejecutar los efectos. El log resuelve la concurrencia y la deduplicación resuelve los reintentos.

### Pausa final: convergencia y liderazgo

Resultado esperado: exactamente una venta, inventario final en cero, las tres réplicas iguales y ningún periodo con dos líderes distintos.

## 9. Escenario: partición de red

### Objetivo

Mostrar la diferencia intencional entre escrituras linearizables y lecturas eventuales durante una partición.

### Pausa 1: mayoría y minoría

Qué ocurrió: el líder y un seguidor forman el lado mayoritario; la tercera réplica quedó aislada con su estado anterior.

Qué debes explicar: OsteriaFlow prioriza consistencia para las escrituras. La mayoría puede confirmar; la minoría no puede modificar inventario.

Qué sigue: una comanda se enviará al lado mayoritario.

### Pausa 2: la mayoría confirma

Qué ocurrió: dos nodos almacenaron la comanda y descontaron el inventario sin esperar al aislado.

Qué debes explicar: impedir escrituras en la minoría evita que ambos lados vendan la misma unidad. Esta es la decisión de seguridad asociada con CAP.

Qué sigue: se consultará directamente `availability` en el nodo aislado.

### Pausa 3: lectura local atrasada

Qué ocurrió: la minoría respondió rápido, pero todavía no conoce la comanda confirmada por la mayoría.

Qué debes explicar: una lectura eventual puede estar atrasada porque no ejecuta consenso. No es una segunda venta ni modifica el estado; solo muestra una copia anterior.

Qué sigue: al sanar la red, AppendEntries llevará al nodo aislado al mismo `commit_index`.

### Pausa final: convergencia

Resultado esperado: la escritura existe una sola vez, la minoría nunca escribe y las tres réplicas terminan iguales.

## 10. Escenario: límite del modelo

### Objetivo

Demostrar qué ocurre al perder la mayoría y por qué dejar de responder es el comportamiento seguro.

### Pausa 1: se eliminará la mayoría

Qué ocurrió: el clúster está sano, pero se desconectarán dos de las tres réplicas.

Qué debes explicar: con tres nodos se tolera una caída, no dos. Esto es una frontera declarada del modelo y no un error inesperado.

Qué sigue: el líder quedará solo con un voto.

### Pausa 2: líder vivo sin capacidad de commit

Qué ocurrió: el líder puede recibir solicitudes, pero no puede avanzar el `commit_index` porque no tiene quórum.

Qué debes explicar: responder éxito sería inseguro, ya que una mayoría futura podría escoger otra historia. El sistema sacrifica disponibilidad de escritura para preservar seguridad.

Qué sigue: un Mesero enviará una comanda y agotará su tiempo de espera.

### Pausa 3: timeout con resultado desconocido

Qué ocurrió: el cliente no recibió confirmación antes del timeout.

Qué debes explicar: timeout no significa fracaso. La operación pudo no almacenarse, quedar provisional en un log o confirmarse después. El cliente debe consultar o reintentar con el mismo `request_id`.

Qué sigue: las réplicas volverán y el clúster decidirá una única historia válida sin duplicar el efecto.

### Pausa final: convergencia

Resultado esperado: mientras no existe mayoría no hay escritura disponible; después de recuperar el quórum las réplicas convergen y el checker acepta cualquiera de los desenlaces permitidos para la operación incierta.

## 11. Qué verifica `check.py`

El resultado visual final no es un texto decorativo. Se construye a partir del historial real del escenario.

1. **Linearizability:** busca un orden secuencial válido que respete los intervalos reales de las operaciones.
2. **Convergencia:** comprueba que las tres lecturas finales sean iguales y compatibles con el historial.
3. **Liderazgo:** revisa `roles.log` y comprueba que no existan dos líderes diferentes en un mismo periodo.
4. **Costo:** calcula latencias p50 y p95, operaciones sin respuesta y el mayor periodo sin respuestas correctas.

La diferencia importante es esta: convergencia pregunta si las copias terminaron iguales; linearizability pregunta si llegaron allí mediante un orden permitido.

## 12. Por qué se eligió este diseño

### ¿Por qué Raft?

Porque las operaciones modifican varias partes relacionadas del estado: una comanda reserva productos, crea líneas y libera tiempos. Un log replicado permite ordenar toda la transición de forma atómica y comprensible.

### ¿Por qué no un CRDT?

Un CRDT puede hacer que las copias converjan después, pero no evita que dos particiones vendan simultáneamente la última unidad. Para inventario físico limitado, corregir el conflicto después es demasiado tarde.

### ¿Por qué no hacer todas las lecturas linearizables?

Porque las pantallas se actualizan con frecuencia y una revisión ligeramente atrasada no ejecuta una decisión irreversible. Una lectura local es más rápida y puede seguir disponible en una minoría. Las ventas sí necesitan consenso.

### ¿Por qué tres réplicas?

Es la cantidad mínima que permite perder una réplica y conservar mayoría. Con dos nodos, perder uno deja un empate; con tres, dos todavía pueden avanzar.

## 13. Preguntas probables y respuestas breves

### ¿Docker hace que el sistema sea realmente distribuido?

Docker no demuestra por sí solo distribución, pero aquí cada réplica y cada terminal corre en un contenedor independiente, con procesos, puertos, almacenamiento y comunicación HTTP separados. La lógica no usa memoria compartida para coordinar las réplicas.

### ¿Qué pasa si una escritura llega a un seguidor?

El seguidor devuelve una redirección al líder. El cliente reintenta conservando el mismo `request_id`.

### ¿Puede haber dos líderes?

Durante una partición pueden existir nodos que todavía se crean líderes por instantes, pero solo uno puede disponer de mayoría en un periodo. Los mensajes de un periodo superior obligan al líder antiguo a convertirse en seguidor. El checker verifica que nunca se hayan observado dos líderes distintos en el mismo periodo.

### ¿Por qué una mayoría confirma una escritura?

Porque dos mayorías de tres siempre se intersectan en al menos un nodo. Esa intersección impide confirmar dos historias incompatibles sin que una elección posterior detecte el log más actualizado.

### ¿Qué evita vender dos veces la última botella?

La operación `submit_order` se ordena en el log y valida el stock dentro de la máquina de estados. La primera comanda lo consume; cuando se aplica la segunda, el stock ya es cero y se rechaza.

### ¿Qué evita descontar dos veces por un reintento?

La tabla de deduplicación guarda el resultado por `request_id`. Un reintento devuelve el resultado anterior sin volver a ejecutar la operación.

### ¿Un timeout significa que la comanda falló?

No. Significa que el cliente no conoce el resultado. Debe consultar o reintentar idempotentemente.

### ¿Qué pasa cuando vuelve una réplica vacía?

No responde lecturas como si estuviera actualizada. Recibe el log del líder, aplica las entradas confirmadas y solo entonces se marca lista.

### ¿Qué significa el no-op del nuevo líder?

Es una entrada sin efecto de negocio añadida en el nuevo periodo. Al confirmarla, el líder puede confirmar de forma segura entradas heredadas de periodos anteriores.

### ¿Cuál es la relación con CAP?

Durante una partición se elige consistencia para las escrituras: solo la mayoría modifica inventario. Las lecturas locales pueden seguir disponibles en la minoría, aceptando datos temporalmente atrasados.

### ¿Cuáles son los límites conocidos?

Sin mayoría no hay escritura; el log y la deduplicación no se compactan; no hay autenticación ni TLS; no se toleran fallas bizantinas ni pérdida permanente del disco de una mayoría.

## 14. Pruebas y evidencia

El proyecto incluye 15 pruebas automatizadas:

- Nueve pruebas del dominio: inventario, carta, plan diario, bebidas, tiempos, cancelación, disponibilidad, estados de cocina y cierre del servicio.
- Tres pruebas del veredicto visual de `check.py`.
- Tres pruebas del control guiado: exposición segura de la pausa, continuación exacta y rechazo de una pausa antigua.

Los cinco escenarios distribuidos también se ejecutan contra las tres réplicas reales. La evidencia queda en `historiales/validacion-final/` y contiene historiales, salidas de `check.py` y registros de liderazgo.

## 15. Orden recomendado para una defensa corta

Si tienes entre ocho y diez minutos:

1. Explica el problema del restaurante y el alcance en un minuto.
2. Muestra los nueve contenedores y la arquitectura en un minuto.
3. Publica stock y crea una comanda manual en dos minutos.
4. Muestra la liberación progresiva hacia Cocina en un minuto.
5. Ejecuta **Caída del líder** en modo guiado durante dos minutos.
6. Ejecuta **Partición** o **Límite del modelo** durante dos minutos.
7. Cierra con el veredicto de `check.py` y los límites conocidos.

Si solo puedes ejecutar un escenario, usa **Caída del líder** porque combina concurrencia, elección, reintentos, deduplicación e inventario limitado.

## 16. Lista previa a exponer

- Docker Desktop está iniciado.
- Los nueve contenedores aparecen activos.
- `http://localhost:9000` y `http://localhost:9005` responden.
- El navegador tiene abiertas las vistas necesarias.
- El modo guiado del Espectador está activado.
- No existe una demostración anterior esperando en pausa.
- Sabes identificar líder, seguidores, periodo, revisión y `commit_index`.
- Recuerdas que timeout significa resultado desconocido.
- Recuerdas que convergencia y linearizability no son lo mismo.

## 17. Cierre sugerido

OsteriaFlow demuestra que una aplicación distribuida no consiste solamente en ejecutar varias copias. El reto real es definir qué operaciones necesitan un orden fuerte, qué lecturas pueden tolerar retraso y qué debe ocurrir cuando la red deja de ser confiable. En este proyecto, las decisiones irreversibles —reservar inventario, crear comandas y liberar tiempos— pasan por consenso, mientras las pantallas usan lecturas locales para responder con menor costo.

Los escenarios muestran tanto las fortalezas como los límites del diseño. El sistema conserva efectos únicos ante una réplica caída, un cambio de líder y una partición; cuando pierde la mayoría, deja de confirmar escrituras en lugar de arriesgar una sobreventa. Después de sanar cada falla, las réplicas convergen y un verificador independiente comprueba que el historial respeta la especificación.
