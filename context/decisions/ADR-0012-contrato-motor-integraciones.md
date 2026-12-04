# ADR-0012 — Contrato del motor de integraciones: métodos plantilla y controles del motor

- **Estado:** Aceptado (por el dueño, 2026-12-04)
- **Fecha:** 2026-12-04
- **Specs afectadas:** SPEC-03 (motor), SPEC-04 (consume el contrato, `design.md §3.6`), SPEC-05/13/14 (adaptadores),
  SPEC-06/07 (llaman operaciones)

## Contexto
SPEC-03 exige que **el motor**, no cada adaptador, haga ciertos controles antes de cualquier llamada externa:
capacidad por operación (RN-ENG-02/13, AC-ENG-16: "sin invocar al adaptador"), monedas declaradas y rango de
vencimiento (RN-ENG-14/15), monto explícito en `refund` (RN-ENG-16), envoltura de excepciones fuera de la taxonomía en
las operaciones mutantes (RN-ENG-05) y comportamiento uniforme de `cancel_charge` (RN-ENG-19) y de `test_connection`
(RF-ENG-07). SPEC-04 ya consume `BaseAdapter(context)` y llama los métodos sobre la instancia
(`provider_session` entrega "el adaptador ya construido"). RN-ENG-21 pide que el contrato evolucione sin número de
versión: operación nueva = capacidad nueva. ADR-0011 prohíbe abstracciones sin caso real.

## Opciones
1. **Métodos plantilla en `BaseAdapter`**: los métodos públicos del contrato son del motor y llaman ganchos
   protegidos (`_create_charge`…) que implementa el adaptador; `__init_subclass__` prohíbe redefinir los públicos y el
   registry verifica que estén los ganchos de cada capacidad declarada.
   - Pros: un solo objeto (la firma que ya usa 04); imposible saltear los controles llamando al adaptador; la tabla
     capacidad → operación → gancho es un dato verificable; el `FakeAdapter` pasa por los mismos controles que un real.
   - Contras: herencia obligatoria; `BaseAdapter` concentra lógica (se parte en `adapter.py` + `operations.py`).
2. **Envoltorio aparte** (`GuardedAdapter(adapter)` que el motor entrega a los consumidores).
   - Pros: el adaptador queda como clase simple.
   - Contras: dos objetos con la misma interfaz; un consumidor que obtiene el adaptador crudo (tests, 04 en
     `provider_session`) saltea los controles; cambia la firma que 04 ya consume.
3. **Cada adaptador controla** (con utilidades del motor) y un test de contrato lo verifica.
   - Contras: contradice RN-ENG-13 ("el control lo hace el motor") y deja la seguridad a la disciplina de cada
     adaptador.
4. **`typing.Protocol` por capacidad** (`SupportsRefund`, `SupportsPosManagement`…) además de la opción 1.
   - Contras: segunda representación de la misma tabla sin un consumidor que tipe contra los protocolos (04/06/07
     reciben `BaseAdapter`); ADR-0011.

## Decisión
Opción **1**. `BaseAdapter` declara atributos de clase inmutables (`provider_code`, `display_name`, `environments`,
`capabilities`, `field_schema`, `supported_currencies`, `charge_expiration`, `list_limit`, `webhook_max_age`,
`http_timeouts`) y doce métodos plantilla que, en orden: chequean la capacidad, validan argumentos, registran la
operación, llaman al gancho, comprueban el resultado y envuelven excepciones según la operación sea mutante o de
lectura (`design.md §3.4`). La segregación por capacidad (la "I" de SOLID) se expresa con `HOOKS_BY_CAPABILITY`: un
adaptador implementa solo los ganchos de lo que declara y el registry rechaza al iniciar uno al que le falta alguno.
No se crean `Protocol` por capacidad.

## Consecuencias
- Se gana: controles uniformes e imposibles de saltear; el contrato observable (Liskov) es el mismo para el Fake y
  para cada real; la suite de contrato prueba ganchos, no reimplementaciones de controles.
- Se paga: herencia obligatoria y un `__init_subclass__` que rechaza redefinir métodos públicos; un error de
  declaración se ve al iniciar la app, no al primer uso (deseable).
- Evolución (RN-ENG-21): una operación nueva agrega un método plantilla, un gancho y una capacidad en
  `HOOKS_BY_CAPABILITY`; los adaptadores que no la declaran no cambian. Un campo nuevo de DTO lleva valor por defecto.
  Todo cambio del contrato va por un ADR que extiende este y por el Historial de SPEC-03.
- Pendiente: si SPEC-12 (Point) necesita estados intermedios, se agregan con historial (Q-321).
