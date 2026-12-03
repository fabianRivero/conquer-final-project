# La interfaz de negocio

Objective: the business interface — the surface a `dueño` or a `dependiente` sees when they enter a business from their personal account — with its reusable modal, its reusable notices, and its dashboard with the four blocks and the five managers.
Branch: feat/interfaz-de-negocio
Delivery: three work units, in the order the user gave them — the modal, the notices, the business interface — each one a reviewable slice; tests with PostgreSQL 16; frontend built through Vite and served by Django.

## Specs

### S1 — Un solo componente de modal para toda la aplicación

User requirement: "Tambien quiero diseñar un componente de modal para toda la aplicacion y que, cada vez que se use un modal, se reutilice este sistema."

The application SHALL have **one** modal component, and every modal of the business interface SHALL be that component — never a second implementation, and never an inline conditional block dressed as one.

Acceptance: the modal renders in a portal over the page, closes on `Escape` and on a click on the backdrop, traps the focus while it is open and gives it back to the trigger when it closes, labels itself with `role="dialog"` and `aria-modal="true"`, and locks the scroll of the page while it is open.

Checks: the frontend source tests for the component's contract, and the browser walk of the logout modal.

### S2 — Un solo componente de avisos para toda la aplicación

User requirement: "Tambien un compoente que sea un aviso para las acciones que se hacen. Por ejemplo, si te deslogueas, que salga un mensaje que diga que se realizo correctamente o que hubo un error que aparezca por un 10 segundos en la parte superior izquierda en la vista de desktop y luego desaparezca."

The application SHALL have **one** notices component, and every action of the business interface SHALL report itself through it: a success and an error, and never a bare `<p role="alert">` of its own.

Acceptance: the notice appears at the **top left** of the desktop view, it **stays ten seconds** and then disappears by itself; several notices stack without covering one another; a notice that has to survive a navigation — the sign-out — is shown on the page the navigation lands on.

Checks: the frontend source tests for the component's contract, and the browser walk of the sign-out.

### S3 — La interfaz de negocio es la que aparece al entrar al negocio

User requirement: "Quiero crear la interfaz de negocio. Es la interfaz que aparece al loguearse como dueño o dependiente en un negocio de una cuenta de una persona."

The surface `/app/negocio/` SHALL be the business interface, and entering a business SHALL land there. It SHALL be a **staff** surface: it needs a business session and answers 302 to `/login/` without one, exactly like `/app/posicion/`.

Acceptance: the sign-in of the business lands on `/app/negocio/`; without a business session the route answers 302; the surface reads its own data from the API of the business, scoped to the session's shop.

Checks: the integration test of the redirect, the frontend source tests for the route and the surface, and the browser walk.

### S4 — El menú del perfil del negocio, arriba a la derecha

User requirement: "Quiero que arriba a la derecha haya un menú del perfil del negocio que, al clickarlo, se abra el gestor de opciones del negocio."

The header of the business interface SHALL carry, at its **top right**, the menu of the business's profile. Clicking it SHALL open the manager of the business's options.

Acceptance: the menu is at the top right of the header; it opens the options manager; it carries the way out of the business; it closes with `Escape` and with a click outside it.

Checks: the frontend source tests for the menu, and the browser walk.

### S5 — El dueño tiene los cinco gestores; el dependiente, los que le tocan

User requirement: "Si se loguea un dueño la interfaz debe tener acceso a un gestor de dependientes, de productos, de las opciones del negocio (nombre, dirección, cambiar contraseña del acceso de negocio (del dueño)), gestor de los fiados del negocio, gestor de clientes."

User requirement: "Si el dueño es el que se loguea, se debe tener permiso de crear, editar y eliminar a dependientes, productos y clientes."

User requirement: "Si se loguea el dependiente se debe tener el menú de perfil de negocio, pero sin la opcion de cambiar contraseña y con el nombre y dirección en solo lectura. La lista de dependientes no debe estar presente, la lista de clientes si, pero que no pueda eliminar ni editar los datos de un cliente, solo que pueda agregar nuevos fiados."

The `dueño` SHALL have the manager of the dependents, the manager of the products, the manager of the business's options — the name, the address and the password of the business's access — the manager of the shop's fiados and the manager of the clients, and SHALL be allowed to create, edit and remove dependents, products and clients.

The `dependiente` SHALL have the menu of the business's profile, **without** the option of changing the password and with the name and the address **read only**. The list of the dependents SHALL NOT be present. The list of the clients SHALL be present, but the `dependiente` SHALL NOT be allowed to remove a client or to edit a client's data: she SHALL only be allowed to add new fiados.

Acceptance: the owner sees the five managers and their three actions; the dependent sees neither the dependents' manager nor the three actions of the clients, and her options manager shows the name and the address without a way to write them and without the password; the dependent's client list answers her the debts and the names and nothing else.

Checks: the integration tests of each manager for both roles, and the browser walk of both.

### S6 — El cliente con deudas sigue en la lista

User requirement: "Tambien hay que tomar en cuenta que hay condiciones especiales para eliminar un cliente, ya que, si tiene deudas, todavia debe estar en la lista, recuerdo que hablamos de esto antes, recuerdamelo."

Removing a client from a shop SHALL **not** remove her debts: the book is append-only and a charge that was recorded stays recorded. A client who still owes something SHALL REMAIN in the client's list — marked as removed — until her balance is empty; a client with nothing pending SHALL leave the list.

Acceptance: removing a client with a pending balance answers that she remains and the list still shows her; removing a client with nothing pending takes her out of the list; her recorded charges are still in the shop's book in both cases; the state `eliminado` of the link is terminal.

Checks: the integration tests of the removal, of the list that keeps her and of the book that keeps her charges.

### S7 — Cerrar sesión, con su confirmación

User requirement: "Para dueños y dependientes debe haber un boton de Cerrar sesion en el menu de perfil del negocio, al clickar abre un modal preguntando si estas seguro de que quieres cerrar sesion. Si se clicka a no se cierra el modal y se sigue logueado, si se clicka si, se redirige al login de la tienda."

The menu of the business's profile SHALL carry a **"Cerrar sesión"** button, for the `dueño` and for the `dependiente` alike. Clicking it SHALL open the modal of S1, which asks whether the person is sure. Answering **no** SHALL close the modal and leave the person signed in; answering **yes** SHALL sign her out of the business and redirect her to the business's own login.

Acceptance: the modal asks; "No" closes it and the session survives; "Sí" empties the business scope of the session and lands on `/<perfil_tienda_id>/login/`; the notice of S2 tells her that the sign-out was done.

Checks: the integration test of the sign-out, the frontend source tests for the modal, and the browser walk.

### S8 — La cabecera dice quién es la tienda y dónde está

User requirement: "EN EL HEADER - Nombre de la tienda - Dirección de tienda"

The header of the business interface SHALL carry the **name of the shop** and the **address of the shop**.

Acceptance: both are the shop's own, and the `dependiente` reads them like the `dueño` — only the WRITING of them is the owner's.

Checks: the frontend source tests for the header, and the browser walk.

### S9 — El tablero: cuatro bloques, cinco filas y una puerta a la lista completa

User requirement: "EN EL DASHBOARD CON BLOQUES CON LISTAS DE LOS PRIMEROS 5 Y CON UN BOTON PARA IR A LA LISTA COMPLETA EN OTRA PAGINA."

The dashboard of the business interface SHALL carry **four blocks**, each one a list of the **first five**, each one with a button that leads to the complete list **on another page**.

* **Clientes de confianza**: Nombres, Apellidos, Cantidad de fiado maximo, Fiado disponible, Fiados del cliente.
* **Fiados**: Cliente, Monto total, Productos, Fecha de fiado, Fecha de pago, Estado.
* **Dependientes**: Nombres, Apellidos, Horario.
* **Productos**: Nombre, Precio, Unidad.

Acceptance: each block shows five rows when there are five or more and a button to the complete list; the button leads to a page of its own, and not to a scroll of the same one; the block of the dependents is not present for the `dependiente`; the columns of the credit limit and of the available credit are the owner's alone and do not reach the `dependiente`.

Checks: the integration tests of the panel's payload for both roles, the frontend source tests for the four blocks, and the browser walk.

### S10 — Tres pedidos, tres entregas

User requirement: "Quiero separar las peticiones que hice en 3. Primero el componente general de modal, luego el componente general de mensajes, luego la interfaz de negocio"

The three requests SHALL be delivered as **three** separate work units: the general modal, the general notices, and the business interface.

Acceptance: each one is its own commit, in that order, and each one builds and passes its own checks on its own.

Checks: the commit history of the branch, and the build at each commit.

## Tasks

- T1 — S1 — inline — the general modal: the component, its portal, its focus, its styles and its tokens — complete — commit 2ebc3d6
- T2 — S2 — inline — the general notices: the provider, the hook, the ten seconds, the top left and its styles — complete — commit 0643c5a
- T3 — S5-S7 — inline — the staff manager of the business's options, the menu of the profile, the sign-out with its confirmation and its notice — complete — commit 9ca283e
- T4 — S3, S8, S9 — inline — the panel of the business: the header, the four blocks and the API that feeds them — complete — commits 47ac0ac (the API) and 9ca283e (the panel)
- T5 — S5, S6, S9 — inline — the five managers and their pages, the client's removal and the client who stays — complete — commits 47ac0ac and 9ca283e
- T6 — S10 — inline — the three units, one commit each — complete — commits 2ebc3d6, 0643c5a and 9ca283e (the API of the third one is its own commit, 47ac0ac)

## Log

L1: "Quiero crear la interfaz de negocio. Es la interfaz que aparece al loguearse como dueño o dependiente en un negocio de una cuenta de una persona.

INTERFAZ DE NEGOCIO:
La interfaz debe ser diferente si se loguea un dueño o un dependiente, si se loguea un dueño la interfaz debe tener acceso a un gestor de dependientes, de productos, de las opciones del negocio (nombre, dirección, cambiar contraseña del acceso de negocio (del dueño)), gestor de los fiados del negocio, gestor de clientes. Quiero que arriba a la derecha haya un menú del perfil del negocio que, al clickarlo, se abra el gestor de opciones del negocio. Si el dueño es el que se loguea, se debe tener permiso de crear, editar y eliminar a dependientes, productos y clientes. Si se loguea el dependiente se debe tener el menú de perfil de negocio, pero sin la opcion de cambiar contraseña y con el nombre y dirección en solo lectura. La lista de dependientes no debe estar presente, la lista de clientes si, pero que no pueda eliminar ni editar los datos de un cliente, solo que pueda agregar nuevos fiados. Tambien hay que tomar en cuenta que hay condiciones especiales para eliminar un cliente, ya que, si tiene deudas, todavia debe estar en la lista, recuerdo que hablamos de esto antes, recuerdamelo.

Para dueños y dependientes debe haber un boton de Cerrar sesion en el menu de perfil del negocio, al clickar abre un modal preguntando si estas seguro de que quieres cerrar sesion. Si se clicka a no se cierra el modal y se sigue logueado, si se clicka si, se redirige al login de la tienda.

Tambien quiero diseñar un componente de modal para toda la aplicacion y que, cada vez que se use un modal, se reutilice este sistema. Tambien un compoente que sea un aviso para las acciones que se hacen. Por ejemplo, si te deslogueas, que salga un mensaje que diga que se realizo correctamente o que hubo un error que aparezca por un 10 segundos en la parte superior izquierda en la vista de desktop y luego desaparezca.

En la interfaz del negocio se debe tener esto en el dashboard principal:
EN EL HEADER
-	Nombre de la tienda
-	Dirección de tienda
EN EL DASHBOARD CON BLOQUES CON LISTAS DE LOS PRIMEROS 5 Y CON UN BOTON PARA IR A LA LISTA COMPLETA EN OTRA PAGINA.
-	Clientes de confianza:
o	Nombres
o	Apellidos
o	Cantidad de fiado maximo
o	Fiado disponible
o	Fiados del cliente
-	Fiados:
o	Cliente
o	Monto total
o	Productos
o	Fecha de fiado
o	Fecha de pago
o	Estado
-	Dependientes:
o	Nombres
o	Apellidos
o	Horario
-	Productos:
o	Nombre
o	Precio
o	Unidad

Quiero separar las peticiones que hice en 3. Primero el componente general de modal, luego el componente general de mensajes, luego la interfaz de negocio"

L2: **The rule of S6 was already in the code — and it is a rule of the BOOK, not of the list.** `LedgerEntry.customer` is `on_delete=PROTECT` (`models.py:579-581`): a client with a ledger cannot be deleted, and `openspec/changes/tienda-barrio/design.md:465` says so in words: "a customer with a ledger cannot be deleted". And the shop's removal is the removal of the **LINK**, not of the person: `services.eliminar_vinculo` (`services.py:811-829`) writes `estado="eliminado"`, stamps `eliminado_at` and `eliminado_por`, and says that her debts and her history stay - the book is append-only - but the confidence is gone. `eliminado` is **terminal** (`openspec/changes/fiado-confirmado/state.yaml:923-925`). So "si tiene deudas, todavia debe estar en la lista" is the reading of a rule that already exists: the removal takes the **trust** away, and the **debt** stays on the list until it is paid.

L3: **The removal of a client was already an endpoint, and it was the OWNER's alone**: `DELETE /api/v1/tienda/vinculos/{cliente_id}/` (`api/vinculos.py:391-421`, `EsDueñoDelNegocio`). What was missing is the LIST that keeps her: `GET /api/v1/clientes/` answers only the links in `estado="aceptado"` (`api/views.py:569-573`). The new manager's list is the one that keeps a removed client while she owes something.

L4: **The owner does not create the person.** `Customer.user` is **NOT NULL** and its docstring says why (`models.py:203-219`): "a client without an account cannot have a fiado... So the owner registers her and the LINK waits: she accepts it from her own account." `services.crear_cliente` (`services.py:430-480`) says the same and looks the person up by her **username**. So the owner's "crear cliente" is the shop's **question** — the link is born `pendiente` — and the client answers it from her own account. The manager asks for her username and for the alias the shop calls her by. **A walk-in client without an account is not a client this domain can have**, and the migration that would allow it is NOT part of this feature.

L5: **"Eliminar un producto" is a baja, not a deletion.** `CargoLinea.producto` is `on_delete=PROTECT` (`models.py:629-631`) and PC-01 says that a `Producto` that is not `activo` MUST NOT be offered as the default price of a new charge, while a product that was charged stays readable in what was recorded. So the manager's "eliminar" sets `activo=False` and the product leaves the list of what may be sold.

L6: **The schedule of the dependents did not exist.** `MiembroDeTienda` (`models.py:990-1074`) carries the role, the business credential and the last access, and no schedule. The dashboard's "Horario" needs a column: a migration adds `horario` to the membership, nullable and blank, and every row before it stays `NULL`.

L7: **The name and the surname of a person are Django's.** `Customer` and `MiembroDeTienda` both point at a `User`, and `User.first_name` and `User.last_name` are where a name lives. The dashboard's "Nombres" and "Apellidos" read those, and `Customer.alias` stays the name the SHOP calls her by.

L8: **The credit limit and the available credit are the OWNER's.** `SoloDueño` (`api/permissions.py:179-192`) says the credit book's POLICY is the owner's alone — the `credit_limit`, the suspension, the catalogue and the credential answer 403 to the `dependiente`, "with no partial data in any field". The "available credit" is the limit minus the balance, so it is the limit read another way, and it does not reach the `dependiente` either: her block of the clients shows the names and the debts and nothing else.

L9: **The catalogue had to become readable by the `dependiente`, and it was not.** `GET /api/v1/catalogo/` is `SoloDueño` (`api/views.py:514`), and the `dependiente`'s branch of the board calls it (`Posicion.tsx:192-211`) — so she gets a 403 and her form of the proposal has no products. The new read of the catalogue answers both roles, because the catalogue is the **vocabulary** of the book and the dependent writes in that book; the WRITING of the catalogue stays the owner's. **The 403 of the old board is a pre-existing defect and this feature does not repair it**: the old board stays as it was, and the new panel carries its own read.

L10: **The pages of the managers are pages of their own.** The server's catch-all (`config/urls.py:295-298`) accepts ONE segment — `^app/(?P<view_name>[a-z\-]+)(?:/(?P<row_id>\d+))?/$` — so `/app/negocio/clientes/` cannot reach it. Each page of the business interface is declared EXPLICITLY before it, with the staff guard, exactly as `/app/negocios/` is declared for the person (`config/urls.py:291`).

L11: **The business interface does not replace the board.** `/app/posicion/` is the working board — the cash, the ladder, the proposal — and it stays. The new `/app/negocio/` is the **management** surface: the header, the four blocks and the five managers. Entering a business lands on the new one, and the new one carries the way to the old one.

L12: **The sign-out's notice has to survive the navigation.** The notice lives ten seconds and the sign-out navigates away, so a notice that is only in React's memory would die with the page. The notices component writes the pending notice to the session's storage and the next page shows it and forgets it. The failure of the sign-out does NOT navigate, so its error is shown at once.

L13: **The client is created by the person, so the manager asks for her username.** The form of the manager takes the username of the person, the alias the shop calls her by, her phone and the limit; the answer is that the link is `pendiente` and that she accepts it from her account. The state `pendiente` is shown in the list so the owner knows that she was asked and has not answered.

L14: Route declaration: inline. The six tasks are six units of behaviour and each one is a single understood change with its tests; there is no parallelism (each unit is read by the next one) and the context backstop does not apply at this size.

L15: Risk: T1 touches item 3 (a new public component that every modal of the app will use); T2 touches item 3 (the same); T3 touches item 2 (the business's own credential and the sign-out) and item 3; T4 touches item 3 (a new public route) and item 2 (the owner's columns); T5 touches item 1 (a migration for the schedule), item 2 (the owner's actions) and item 3; T6 touches nothing.

L16: **The ALIAS of a client is not editable, and that is the domain's answer.** `Customer.alias` is `UNIQUE` and it identifies the PERSON, not a row of a shop's list ("she is one person in every shop", `models.py:182`). The shop calls her by an alias, but the alias is HERS: the owner's edit of a client is the phone and the limit. The manager says so in its own description.

L17: **The catalogue is READ by the `dependiente`, and that took an argument.** The design §7.1 puts the catalogue with the owner's policy, and `GET /api/v1/catalogo/` answers 403 to her - and it still does. But a charge is born at the CONFIRMATION of a proposal (ADR-19) whose itemisation is MANDATORY (rule 3) and names products of this shop (rule 11): a `dependiente` who cannot read the vocabulary cannot write an itemised charge, and an unitemised charge is not a charge this domain admits. So the NEW read of the catalogue (`GET /api/v1/negocio/productos/`) answers both roles and the WRITE stays the owner's. **The old route is untouched**, and the 403 of the old board is a pre-existing defect that this feature does not repair (L9).

L18: **The migration of the schedule is NULLABLE, and it had to be.** The first version was `blank=True, default=""` and the migration's `AddField` drops the database default afterwards - so an `INSERT` written before the column existed (the one of `test_migracion_rol.py`, which simulates the past) raised `null value in column "horario"`. **A column that refuses a null breaks the writes of the past**, and the column is nullable now: the memberships that existed before it read `NULL` and the API sends them as an empty string.

L19: **The removal of a dependent named the wrong id, and it had to be fixed.** The route is `/tienda/personal/{user_id}/` and it looks the member up by `user_id`; the list sent the MEMBERSHIP's id, and the two are not the same number - so "quitar" answered 404 for the wrong member. The list now carries the `user_id` next to the membership's id, and the frontend sends the id the route names. **The old board's "quitar" was broken by this and is fixed by it.**

L20: **The vocabulary of the 422 grew by ONE code, and the test that pins it grew with it.** `producto_duplicado` is the refusal for a name that is already in the catalogue: the unique constraint would answer a 500, and a 500 is not a refusal. The vocabulary is CLOSED (design §9.3) and `test_excepciones_api.py` pins it exactly, so the code and the test that pins it were changed together.

L21: **The route table of the design grew by seven rows, and the map with it.** `test_diseno_rutas.py` reads the DOCUMENT (§9.1 of `openspec/changes/fiado-confirmado/design.md`) and compares it with the map in both directions. The seven routes of the business interface are in the table, and the mutating routes of the design are the ones the table names.

L22: **The three units of the user are THREE commits, and the third one is two.** `2ebc3d6` is the modal, `0643c5a` is the notices, and the business interface is `47ac0ac` (its API) and `9ca283e` (the surface). The API went first because the surface reads it: the panel is ONE request (`GET /api/v1/negocio/panel/`) where the owner used to need six.

L23: **The notice of the sign-out had to be written DOWN, not shown.** The sign-out navigates to the business's own door, and a notice that only lived in React's memory dies with the page that raised it. So the notices component has a second door - `paraLaSiguientePagina` - that writes the notice to the session's storage, and the next page shows it and forgets it. **And the ten seconds are the notice's own clock**: every notice has its own timer, and a new notice does not restart the clock of the old one.

L24: Verification evidence: `658 passed` (the unit and integration suites), including the sixteen new ones of `test_interfaz_de_negocio.py`; `npm --prefix frontend run build` passed (`tsc --noEmit` and the bundle); `git diff --check` clean. **And el recorrido en un navegador real**, contra un servidor local con los datos de muestra: `/login/` (la cuenta central) → `/1/login/` (la puerta del negocio, con sus propias credenciales) → **`/app/negocio/`**: la cabecera con **"Tienda Don Pepe"** y **"Cra. 12 #45-08, Chapinero"**, los cuatro bloques ("Clientes de confianza", "Fiados", "Dependientes", "Productos"), cada uno con su **"Ver todos"**; el menu del perfil **arriba a la derecha**, con "Opciones del negocio", "Clientes", "Fiados", "Productos", "Dependientes" y "Cerrar sesion"; el modal de las opciones con el nombre, la direccion y el **acceso de negocio**; el modal del cierre con la pregunta, y **"No"** lo cierra y el panel sigue ahi, y **"Si"** cierra el negocio y lleva a **`/1/login/`** con el aviso **"Sesion cerrada correctamente"** en la pagina de destino; y `/app/negocio/clientes/` como pagina propia, con su "Registrar cliente".

L25: **El recorrido NECESITO un ajuste del entorno, y no del codigo.** La cookie de la sesion es `Secure` cuando `DEBUG` es False (`settings.py:311`), y un navegador sobre http:// no la guarda: la sesion desaparecia y cada ruta de personal contestaba 403. El recorrido se hizo con un modulo de ajustes **fuera del repositorio** que baja esa bandera - el codigo del proyecto no se toco para la prueba. **Y los datos de muestra tampoco servian**: la cuenta central del dueno es "maria" y sus credenciales de negocio no tienen la contrasena de la demo, asi que se pusieron a mano en la base local. Ninguna de las dos cosas es un defecto de esta feature.

