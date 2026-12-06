# La pregunta de la tienda

Objective: the shop's pending proposal reaches the client, she answers it from her own account, and the shop sees the questions that wait and can take them back.
Branch: main
Delivery: four work units, in the order of the behaviour they repair — the profile that answers, the account that tells the truth, the shop that asks, and the shop that sees the waiting ones — each one a reviewable slice; tests with PostgreSQL 16; frontend built through Vite and served by Django.

## Specs

### S1 - La clienta nace con su perfil, y la pregunta la encuentra

User requirement: "soluciona los 3" (the first of the three holes was that the shop's pending request never reached the client's account).

The registration SHALL create the account, the `Customer` row and the `PerfilCliente` profile together, and the accounts that already existed SHALL receive the profile they were owed.

Acceptance: a fresh registration answers with an account that can read `GET /api/v1/cuenta/vinculos/` (the gate `EsClienteConVinculo` asks for the profile and refuses a session without it); a shop's pending proposal appears in the client's account; the migration creates the profile of the client accounts only and leaves the others untouched.

Checks: the integration tests of `test_la_pregunta_llega.py` (the registration, the question's arrival, her answer, the gate that does not move, the migration and its limits), and the migration applied to the local database.

### S2 - La cuenta dice la verdad: la lista vacia no es la lista que no se leyo

User requirement: the client's account must keep her on the client screen, after the actions and after a page reload, and every action must report through the ONE notices component.

The account SHALL distinguish the empty list from the list that could not be read, SHALL announce the failed read through the system's notices, and SHALL keep the client on the client screen.

Acceptance: a failed read of the links announces the failure and does not paint "nobody asked you anything"; the claim form is drawn only when the read succeeded; accepting or rejecting a request leaves the client on her screen; a reload returns her to the client screen. The remembered door lives in the URL (`/app/cuenta/?puerta=cliente`) and not in the browser's storage, which the house does not use for this.

Checks: the frontend source tests of `test_frontend.py` and `test_surfaces.py`.

### S3 - La tienda pregunta y la clienta contesta: la propuesta ya no se confirma sola

User requirement: the shop ASKS and the CLIENT CONFIRMS — no shop-side auto-confirm.

The business interface's fiado flow SHALL prepare the proposal and leave it `pendiente`, and the notice SHALL say that the answer is the client's.

Acceptance: the summary's button is "Proponer a la clienta"; the flow calls the preparation and never the confirmation; the notice says "Fiado propuesto. La clienta lo confirma en su cuenta."; the charge is born at her answer, in her own account.

Checks: the frontend source tests of `test_el_fiado_de_la_clienta.py`, and the browser walk (the proposal waits with its lines, and her acceptance creates the charge).

### S4 - La tienda ve las preguntas que esperan, y tiene las dos respuestas

User requirement: "soluciona los 3" (the second and the third holes were that the shop could not see the pending proposal and could not cancel it, and that `/app/propuesta/:id` was linked from nowhere).

`GET /api/v1/propuestas/` SHALL list the pending proposals of the shop, the panel SHALL carry them, and the manager SHALL draw them with the two answers the shop has.

Acceptance: the list carries the client, the figure, the products, the date and who prepared it; the `dependiente` reads and cancels only the proposals it prepared (the same ownership filter of the writes); the manager's section "Esperando tu respuesta" offers "Abrir en el mostrador" and "Cancelar"; the cancellation says "Propuesta cancelada. No hay deuda."; the counter's path is named once, in `navegacion.ts`, and the router and the manager use it from there.

Checks: the integration tests of `test_las_propuestas_que_esperan.py`, the frontend contract tests of `test_interfaz_de_negocio.py`, the route table of the design (`test_diseno_rutas.py` compares the document with the API map in both directions), and the browser walk.

## Tasks

- T1 - S1 - inline - the registration that creates the profile, and the migration that gives it to the accounts that already existed - complete - commit ae71f39
- T2 - S2 - inline - the account that tells the truth: the state of the links list, the notices, and the client screen that stays - complete - commit 87e2223
- T3 - S3 - inline - the business flow that proposes instead of confirming, and the notice that says who answers - complete - commit 59ca3c0
- T4 - S4 - inline - the list of the pending proposals, the panel that carries them, the section of the manager and the two answers - complete - commit 275b34d

## Log

L1: "soluciona los 3"

The three holes were reported by the assistant and accepted by the user: the pending proposal was invisible to the shop; the business panel could not cancel it; and the counter's screen `/app/propuesta/:id` was linked from nowhere.

L2: **The root cause of the original bug was the missing profile.** `GET /api/v1/cuenta/vinculos/` answered 403 because `EsClienteConVinculo` asks for the `PerfilCliente` and the registration never created one - and the frontend swallowed the 403 (`if (respuesta.ok)`) and painted "No hay ninguna tienda que te haya preguntado todavia." The registration creates the three together now, and the migration `0014` gives the profile to the accounts that already existed.

L3: **The client's screen is remembered in the URL, and NOT in the browser's storage.** The house forbids `localStorage` and `sessionStorage` in `Acceso.tsx` and `Cuenta.tsx` (`test_surfaces.py::test_la_contraseña_de_la_persona_no_se_guarda`), so the door that survives the reload is the `puerta` parameter of `/app/cuenta/`.

L4: **The ownership filter is on the READ as well as on the writes.** With the N5 gate open, the `dependiente` confirms and cancels only the proposals it prepared, so it reads only those - and the field `puede_cancelar` became redundant and left the contract instead of staying a field that was always true.

L5: **A proposal's state and its stamp go together.** The model's CHECK requires `confirmed_at` with `estado='aceptado'`, so an `update()` of the state alone breaks the constraint: the test that answers a proposal writes both.

L6: **The counter's screen is a door, and it is named once.** The path lives in `navegacion.ts` (`MOSTRADOR`) and the router mounts it (`RUTAS.propuesta = MOSTRADOR`); the manager links to it and neither of them writes the path out.

L7: Verification evidence: `735 passed` (the unit and integration suites) and `npm --prefix frontend run build` clean (`tsc --noEmit` and the bundle). **And the walk in a real browser**, against a local server with a scratch database: the panel says "2 fiados esperan la respuesta de la clienta. Ver los pendientes"; the manager's section "Esperando tu respuesta" shows the table with "Abrir en el mostrador" and "Cancelar"; the counter's screen shows "Pan 2.000 x 1.20 = 2.40 - Total 2.40" with its two actions; and the cancellation says "Propuesta cancelada. No hay deuda." and the row disappears.

L8: **Two holes of the report were left open on purpose, and they are said.** The board (`/app/posicion/`) leaves the proposal just as invisible for the shop, and the board stays silent when it prepares one (it only announces the failure), while the business panel no longer does that.

L9: Risk: T1 touches item 1 (a migration that writes rows on the existing accounts) and item 3 (the registration's contract); T2 touches item 3 (the account's contract and the screen that stays); T3 touches item 3 (the business flow's contract); T4 touches item 3 (the route table of the design, the API's contract and the frontend's). None of them changes the schema, the existing routes' names or their permissions.
