# Cuenta personal central y acceso independiente a negocios

Objective: introduce a central personal account that can enter the client account or one of several businesses, with business credentials kept separate from the personal password.
Branch: feature/cuenta-central-negocios
Delivery: reviewable work units; tests with PostgreSQL 16; frontend built through Vite and served by Django.

## Specs

### S1 — Central personal account

User requirement: "quiero cambiar también el flujo para crear una cuenta personal central que permita entrar a varias cuentas de negocio"

The application SHALL authenticate the person once through a central personal account and SHALL expose an account-selection surface with the client account and the businesses available to that person.

Acceptance: registration and personal login work; the selector distinguishes client access from business access; existing client flows remain available through the central session.

Checks: focused backend integration tests, frontend tests, and the complete unit/integration suite.

### S2 — Independent business credentials

User requirement: "las credenciales de cada negocio separadp de la cuenta personal"

Each business SHALL have credentials independent from the personal account. Both owners and dependents SHALL use the central personal account to select a business and then authenticate with their own credentials for that business before entering its context.

Acceptance: changing the personal password does not change business access; a business credential cannot authenticate the central personal account; the session records the selected business scope and preserves role permissions.

Checks: authentication/session integration tests, permission-boundary tests, and frontend flow tests.

### S3 — UX direction

User-provided reference: the UX Pilot screens use a warm ivory background, dark green primary surfaces, amber actions, rounded cards, spacious forms, and a central account-selection screen with "Cuenta de cliente" and "Mis negocios".

The new screens SHALL follow that visual direction while keeping the project's Spanish domain vocabulary and actual capabilities.

Acceptance: registration, personal login, account selection, business selection, and business credential entry are coherent and responsive; no screen promises unsupported operations.

Checks: frontend build and focused UI tests.

### S4 — One login per audience

User requirement: "/login deberia ser para que la persona se loguee a su cuenta, no para el logueo de personal. El logueo de personal deberia ser diferente."

`/login/` SHALL be the **person's** central account login. The business's staff login SHALL be a DIFFERENT route: `/<tienda_id>/login/`, reachable only by a person who is signed in to the central account and who holds a membership in that business. The legacy staff sign-in SHALL survive at `/tienda/login/` during the migration, and the old `/api/v1/tienda/login/` API route stays.

Acceptance: `/login/` renders the central account sign-in; `/app/cuenta/` renders the account selector and refuses a request without a person session; `/<tienda_id>/login/` renders the business credential form, redirects to `/login/` without a person session and to `/app/cuenta/` without a membership; the selector's business entries navigate to `/<tienda_id>/login/` instead of asking for the credentials inline.

Checks: integration tests for every redirect, the frontend source tests, and the frontend build.

### S5 — The logout returns where it belongs

User requirement: "Si una cuenta se desloguea dela cuenta general, se redirige a /login; si se desloguea de una cuenta de negocio se redirige a /<tienda_id>/login>"

Signing out of the **central account** SHALL redirect to `/login/`. Signing out of a **business** SHALL close the business scope, keep the central account open, and redirect to `/<tienda_id>/login/`.

Acceptance: the person logout leaves no session; the business logout leaves the person session alive and removes the shop scope; each redirect is the route the user asked for.

Checks: integration tests over the session contents after each logout, and the redirect targets.

## Tasks

- T1 — S1-S2 — inline — map existing auth/session contracts, choose additive data model, and document compatibility — complete — migration/model/API tests green; commit: pending
- T2 — S1-S2 — inline — implement central/business authentication and session boundaries — complete — central-session business entry endpoint, membership credentials, migration compatibility, route contract, and tests; commit: d4a3307
- T3 — S1-S3 — inline — implement account-selection and business-login UI using the UX reference — complete — central selector, business credential forms, responsive account/dashboard/counter/proposal styling, and credential rotation UI implemented; commit: pending
- T4 — S1-S3 — inline — run focused checks, full suite, and update user-facing documentation — complete — 579 tests passed, 12 skipped, frontend build passed, route design updated; commit: f06e7f3
- T5 — S4-S5 — inline — move the root routes: `/login/` for the person, `/<tienda_id>/login/` for the business, `/tienda/login/` for the legacy staff page, and the branching logout — complete — the two doors, their guards, `POST /api/v1/negocios/salir/`, the design table and the integration tests; commit: 71e7707, 6716889
- T6 — S4-S5 — inline — split the frontend surfaces: the access screen at `/login`, the business screen at `/<tienda_id>/login`, the selector navigating to them, and the logout buttons — complete — `Acceso.tsx`, `LoginNegocio.tsx`, the selector, the two sign-out buttons, the source tests; commit: 71e7707, 6716889

## Log

L1: "quiero cambiar también el flujo para crear una cuenta personal central que permita entrar a varias cuentas de negocio"

L2: "las credenciales de cada negocio separadp de la cuenta personal"

L3b: User clarification: "Propietaria y dependientes" — the business-entry flow applies to both roles; each business member keeps role-specific permissions and independent business credentials.

L3c: User decision: "Añadir y migrar gradualmente (Recommended)" — the new central flow becomes the primary interface while the existing `/login/` business login remains available temporarily for compatibility and migration.

L3: Existing evidence: `PerfilCliente` is one per Django user and `PerfilTienda` already supports several businesses per user. Current `/login/` authenticates staff directly and writes one `shop_id` into the session; `/api/v1/cuenta/login/` authenticates the person separately and explicitly has no `shop_id`. `MiembroDeTienda` currently models staff membership with a Django user and role, so the migration must preserve `dueño`/`dependiente` permissions and avoid silently conflating personal and business credentials.

L4: Route declaration: inline, because this is one coherent authentication behavior and no independent writer unit has been authorized or required. High-risk item 2 applies: authentication, authorization, and session boundaries.

L5: Verification evidence: the complete backend test suite passed with 579 tests and 12 intentional skips; `npm --prefix frontend run build` passed after the final visual pass; `git diff --check` reported no whitespace errors.

L6: " /login deberia ser para que la persona se loguee a su cuenta, no para el logueo de personal. El logueo de personal deberia ser diferente. Cuando se hace logout de la cuenta de una persona se deberia redirigir al login de la persona, cuando se hace logout de una cuenta de personal, deberia redigirse al login del personal."

L7: "/login para el logueo a la cuenta general. Lo que es app/cuenta/ ahora. Una ves dentro de la cuenta se puede escoger entre la cuenta de cliente y la o las cuentas de negocio. Para entrar a una cuenta de negocio se clicka al negocio y se entra en otro login para el personal del negocio. Puede ser /<tienda_id>/login que solo pueda ser accesible para la persona logueada con las credenciales del dueño del negocio"

L8: "Si una cuenta se desloguea dela cuenta general, se redirige a /login; si se desloguea de una cuenta de negocio se redirige a /<tienda_id>/login"

L9: Route declaration: inline, because this is one coherent authentication behavior and no independent writer unit has been authorized or required. High-risk item 2 applies: authentication, authorization, and session boundaries. The `<tienda_id>` of the URL is the **business profile id** (`PerfilTienda.id`): it is the id the selector already carries, and the membership that holds the business credentials hangs off it. The guard on `/<tienda_id>/login/` is **a person session plus a membership** — the owner's and the dependent's alike — because S2 gives both roles their own business credentials. The business logout keeps the central account open: the redirect the user asked for (`/<tienda_id>/login/`) is only reachable while that account is still signed in.

L10: **Two sign-outs, and the ROUTE is what tells them apart.** A session can hold the central account and the business at the same time, so the session's own state cannot say which one is being closed: the account's sign-out is `POST /api/v1/cuenta/logout/` (it flushes the session and answers `/login/`), and the business's is `POST /api/v1/negocios/salir/` (it takes the shop scope away, leaves the person signed in, and answers `/<perfil_tienda_id>/login/`). The page route `POST /logout/` closes the whole session.

L11: **Defecto previo encontrado y corregido: la SPA no tenía cookie CSRF.** Ninguna superficie pedía el token, así que Django no lo fijaba, y el middleware rechazaba con 403 toda mutación con sesión: el cierre del día, el alta de personal y el propio ingreso a un negocio eran inalcanzables desde el navegador. Las páginas **con sesión** (la cuenta, el login del negocio y el tablero) piden ahora el token con `get_token`, y las **sin sesión** (el login de la persona, que es CSRF-exempt, y la página del cliente) siguen sin él. La cookie es el token: el SPA la lee y la manda en `X-CSRFToken`.

L12: **Defecto encontrado en el navegador: la cuenta dejó de leer los perfiles al abrirse.** El login pasó a `/login/`, así que la cuenta ya no se alcanza con un POST que recarga: el `useEffect` que la leía faltaba, y el selector mostraba "aún no tienes negocios" con la API devolviendo el negocio. Ninguna prueba lo veía —el frontend no tiene runner—; lo vio el navegador. La prueba de fuente `test_la_cuenta_se_lee_al_abrirse` lo fija ahora.

L13: **The two layers are ONE unit, and they could not be split.** The backend's `/login/` serves the SPA and the frontend's router has to declare it; the selector navigates to `/<tienda_id>/login/` and the server has to serve it. A commit with only one of the two leaves the application with a door that opens on nothing. **One commit, and it exceeds the 400-line heuristic** (1225 insertions, 259 deletions): the heuristic is a planning aid, not a cap, and slicing by layer would produce a broken intermediate state rather than a smaller review.

L14: Verification evidence: `598 passed, 12 skipped` (the 12 are the e2e layer, which needs `PUBLIC_URL`); `npm --prefix frontend run build` passed; `git diff --check` clean. **And the flow was walked in a real browser** against a local server with the demo seed: `/login/` → sign in → `/app/cuenta/` (the selector with "Tienda de demostración — dueño") → click the business → `/1/login/` → the business's credentials → `/app/posicion/` (Caja 150.00, Fiado pendiente 30.00, Posicion real 180.00) → "Salir del negocio" → `/1/login/` → `/app/cuenta/` still signed in → "Cerrar sesión" → `/login/`.

L15: **Verificación independiente** (el cambio nombra el ítem de alto riesgo 2: autenticación, autorización y límites de sesión). La revisión nativa no pudo ejecutarse en este runtime —`immutable_review_transport_unsupported`—, así que fue un verificador independiente, con sus propias sondas y un diferencial contra el baseline `f06e7f3`. **Bloqueantes encontrados y corregidos en un lote** (`6716889`): (1) el login legado escribía `shop_id` sin limpiar las claves del negocio anterior, y el cierre respondía con el negocio equivocado; (2) la fila de `POST /logout/` en §9.1 describía una bifurcación que el código no tiene; (3) el párrafo del CSRF estaba en mitad de la tabla y la partía en dos. **Re-verificación acotada a esos tres: APROBADO**, con las 16 sondas originales reejecutadas sin cambios. Advertencia que queda abierta y documentada: con la cuenta y un negocio a la vez, las rutas de la persona están cerradas —la sesión nombra un solo ámbito— y el camino de vuelta es "Salir del negocio" → "Volver al menú".

L16: User request: "En cuenta de cliente quiero que se pueda volver al menu para decidir entre cuenta de cliente y negocios. Tambien del login de negocio se pueda volver al menu para decidir entre cuenta de cliente y negocios." — **La cuenta es un MENÚ, y cada puerta vuelve a él.** La cuenta de cliente y los negocios son dos puertas del mismo menú: quien entró como cliente vuelve al menú para ser tendera, y quien está en la puerta de un negocio vuelve al menú para decidir otra vez. En la cuenta de cliente el botón es "← Volver al menú" (`setPantalla("selector")`); en la puerta del negocio, el enlace es el mismo y lleva a `/app/cuenta/`, que abre en el menú. Verificado en el navegador: cliente → menú ("¿Con qué cuenta quieres entrar?") → negocio (`/1/login/`) → "← Volver al menú" → menú.
