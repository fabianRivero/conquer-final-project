# La página de "Mis negocios"

Objective: the account's business card shows at most five businesses and a "Ver mis negocios" button, and that button leads to a new page that lists every business with the reference interface.
Branch: feature/pagina-de-negocios
Delivery: reviewable work units; the backend data first, then the page, then the card; tests with PostgreSQL 16; frontend built through Vite and served by Django.

## Specs

### S1 — El cuadro de los negocios se acota y ofrece la página

User requirement: "en app/cuenta/ estan 2 cuadros: uno para entrar a cuenta de cliente y otro con una lista de los negocios. Quiero que el cuador de los negocios muestre una lista de maximo 5 negocios y que abajo a la derecha tenga un boton de "Ver mis negocios""

The account's business card SHALL list **at most five** businesses, and SHALL carry a **"Ver mis negocios"** button at its bottom right that leads to the page of S2.

Acceptance: with six businesses the card shows five and the button; with fewer than six it shows all of them and the button is still there; the button's target is the page of S2, and it works when the person has no business at all.

Checks: the frontend source tests for the cap and the button, and the browser walk of the account.

### S2 — La página nueva: la lista completa con la interfaz de referencia

User requirement: "y que lleve a una pagina nueva con una intefaz parecida a la que adjunto."

The page `/app/negocios/` SHALL list **every** business of the person with the interface of the reference: a "← Volver al menú" link, the title "Mis negocios" with its explanation, a "Registrar negocio" action, a search box over the business name, a filter by role, one card per business (icon, role badge, name, address, the two figures, the last access and an "Ingresar →" button), a "Registrar un nuevo negocio" card, and the security note that says the business asks for its own credentials even with the central session open.

Acceptance: the search narrows the list by name; the filter narrows it by role; "Ingresar →" opens that business's own door, `/<tienda_id>/login/`; the page keeps the project's Spanish vocabulary and the real roles, `dueño` and `dependiente`.

Checks: the frontend source tests for the route, the surface and the controls, the frontend build, and the browser walk of the page.

### S3 — Las cifras del negocio, y quién puede verlas

The two figures of the card — "Clientes con fiado" and "Por cobrar" — are **the owner's own business's** figures: the customers of that shop with something pending, and the total they owe it. They SHALL reach the `dueño` of that business, and they SHALL NOT reach the `dependiente` of it: the card says **"Sin permiso"** in their place. "Último acceso" SHALL be the instant the person last entered that business, and it SHALL be recorded when she enters it.

Acceptance: the owner of a business sees the two figures and they are the real ones; a `dependiente` sees neither of them; the last access is written by the entry into the business and read back by the page.

Checks: the integration tests of the figures, of the owner's and the `dependiente`'s answers, and of the last access.

### S4 — La página es de la persona, y vuelve al menú

The page `/app/negocios/` SHALL be a **person's** surface: it needs a person's session and answers 302 to `/login/` without one, exactly like `/app/cuenta/`. Its "← Volver al menú" SHALL lead back to `/app/cuenta/`.

Acceptance: without a person's session the route answers 302 to `/login/`; with one it serves the bundle and the CSRF cookie; the back link returns to the account's menu.

Checks: the integration test of the redirect, and the browser walk.

## Tasks

- T1 — S3 — inline — the data the page needs: the last access of the membership, the two figures of a shop in a shared service, and the account's answer carrying them — complete — `0012_el_ultimo_acceso_del_miembro`, `services.figuras_del_negocio`, `services.escalera_del_negocio` (the board's ladder now reads the same one), `PerfilesView` carries the figures for the `dueño` only; 609 passed
- T2 — S2-S4 — inline — the page: the mount, the route, the surface, the styles, the design's row and the source tests — pending
- T3 — S1 — inline — the account's business card: the cap of five and the "Ver mis negocios" button — pending

## Log

L1: "en app/cuenta/ estan 2 cuadros: uno para entrar a cuenta de cliente y otro con una lista de los negocios. Quiero que el cuador de los negocios muestre una lista de maximo 5 negocios y que abajo a la derecha tenga un boton de "Ver mis negocios" y que lleve a una pagina nueva con una intefaz parecida a la que adjunto."

L2: The reference is the UX Pilot screen of "Mis negocios": the back link, the title with its explanation, the "Registrar negocio" action, the search with the role filters, the business cards (icon, role badge, name, address, "Clientes con fiado", "Por cobrar", "Último acceso", "Ingresar →"), the dashed "Registrar un nuevo negocio" card, and the amber security note.

L3: **The mockup's roles are not this project's roles.** It shows "Propietaria", "Administradora" and "Cajera"; the code knows two - `dueño` and `dependiente` - and the commit `0741860` moved the DATA to the vocabulary the CODE speaks. So the badge and the filter say `dueño` and `dependiente`, and there are two filters and not four: a third role would be a role the system does not have.

L4: **The figures of the `dependiente` say "Sin permiso" in BOTH tiles.** The mockup gives the count to the "Cajera" and hides only the amount, but CAC-02 says the credit book is the owner's alone among the staff, and the `dependiente`'s reduced board answers `clientes: []`. The project's contract wins over the mockup: the count is the size of the credit book, and a person who may not read the book may not read its size.

L5: Route declaration: inline. The three tasks are three units of behaviour - the data, the page, and the card - and each one is a single understood change with its tests. No writer trigger fires: there is no parallelism (the card depends on the page), and the context backstop does not apply at this size.

L6: Risk: T1 touches item 1 (a migration) and item 2 (authorization - the figures are the owner's); T2 touches item 3 (a new public route); T3 touches nothing beyond the surface it renders.

L7: **La escalera se calcula UNA vez.** El tablero ya tenia `_escalera_de` en `api/views.py`, y la cuenta necesita el TAMANO de esa escalera para contar los clientes que deben. Dos implementaciones de la escalera son dos respuestas a una pregunta - y la segunda se separa de la primera sin que nada lo note. Asi que `_escalera_de` **pregunta** a `services.escalera_del_negocio` y no la calcula, y las figuras se apoyan en ella.

L8: **El `Decimal` cruza como cadena con dos decimales.** La API lo hace desde los serializers (`COERCE_DECIMAL_TO_STRING`), pero `/perfiles/` arma sus filas a mano, y un `Decimal` a mano lo serializa DRF como `float`. Un `float` no es un dinero: la cifra sale como `"0.00"`, y la prueba del shape la fija.

L9: **El shape de `/perfiles/` crecio, y la prueba que lo fijaba crecio con el.** `test_central_account_lists_business_memberships` comparaba la lista ENTERA, y fallo - que es lo que hacia: el campo nuevo es el que la pagina necesita, y la igualdad exacta sigue viendo cualquier campo que aparezca o desaparezca sin decision.

L10: Verification evidence of T1: `609 passed` (the unit and integration suites), including the five new ones of `test_figuras_del_negocio.py`.
