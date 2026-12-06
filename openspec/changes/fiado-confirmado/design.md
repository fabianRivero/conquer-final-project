# Design: `fiado confirmado` — the charge that exists only after the PERSON confirms it

> **Language contract.** Prose in English; every domain identifier, entity, field, API field and diagram label stays in the project's Spanish vocabulary (`fiado`, `cargo`, `pago`, `propuesta`, `linea`, `desglose`, `caja`, `dependiente`, `dueño`, `libreta`, `posición real`, `confirmación`, `existencias_registradas`, `codigo`, `posicion_real`, `confirmado_en`, `precio_unitario`, `confirmado_por`, `credit_limit`, `antiguedad_max_dias`, `suspended_reason`, `vigente`/`envejecido`/`viejo`/`cronico`, `pendiente`/`confirmado`/`cancelado`, `techo_no_conteo`).

## 1. Technical Approach

One Django 5.2 + DRF service on Render, one Neon PostgreSQL, one Vite/React bundle served by WhiteNoise from the same origin: no second host, no CORS, no worker, no Redis. The `cargo` — an obligation with a counterparty who has seen its `desglose` and said yes — is the unit of record; the catalogue is a vocabulary that prices it; the shop's screen is where the confirmation is given.

This supersedes the abandoned `tienda-barrio` design (its folder stays untouched) and reuses its spine: append-only ledger, FIFO, ageing, `credit_limit`, automatic suspension, the `dependiente` 403 boundary, session+CSRF staff surface, same-origin mount, additive `posicion_real`, `Decimal`-on-the-wire, the 422 contract, the `seed_demo` plan. It adds a catalogue, `CargoLinea`, a client credential, a proposal/confirmation state machine, a third React surface and a movement-derived stock ceiling.

| # | Idea | |
|---|---|---|
| 1 | **Nothing derived is stored.** | Balances, buckets, `antiguedad_max_dias`, the suspension status and its `suspended_reason`, the effective confirmation state and `existencias_registradas` are computed on every read. The one persisted exception is the `suspended_override_at` act: an override is an *event*, not a derived value. |
| 2 | **Two scopes, two mechanisms, never mixed.** | Staff scope = the session (`session["shop_id"]` plus the **membership** — the role is the relation's, and the relation names the business, and the business names the shop). Client scope = a per-request `codigo` resolved to one `Customer`. No client `User`, group or session, and no upgrade path either way. |
| 3 | **A `cargo` is debt from the instant the PERSON confirms it; the proposal before it is nothing.** | The `FiadoPropuesto` is a prepared figure, not an obligation: while it is `pendiente` it moves no balance, ages nothing and triggers nothing. The confirmation is the **gate**, not the attestation — the `cargo` and its `CargoLinea` rows are written in the same transaction that records the `Confirmacion`, so a charge without a confirmation cannot exist. A client who never comes to the shop leaves **no debt at all**, and the owner cancels the proposal. |
| 4 | **The client never writes to the book.** | The `codigo` grants **read** over the client's own statement and the right to **propose** a payment. It grants no write: no `LedgerEntry`, no `CargoLinea`, no `Confirmacion`, no `FiadoPropuesto`. The owner records every payment after validating the client's proposal. Less write surface is less attack surface (§8, §12). |
| 5 | **The `desglose` is mandatory.** | A `cargo` carries one or more `CargoLinea` rows. A proposal with no lines cannot be confirmed. The person confirms a figure she can see broken down; a figure she cannot see broken down is not a figure she can confirm. |

### 1.1 The lifecycle

```
dueño / dependiente           Tienda                        Libro
      | prepare FiadoPropuesto                              |   -- no row, no debt
      | (customer + lineas + total)                         |
      |----------------------------->|                      |
      |                              | GET .../pantalla/   |
      |                              |-------------------->|
      |                              |  lineas[] + total   |
      |<-----------------------------|                     |
      |                              | the client answers  |
      |                              |  -- FROM HER OWN ACCOUNT:
      |                              |  POST /api/v1/cuenta/fiados/aceptar/ {fiado_id}
      |                              |     or .../rechazar/ {fiado_id, motivo?}
      |                              |----------------------------->|
      |                              | atomic: the proposal is 'pendiente'
      |                              |   else 422 propuesta_ya_aceptada;
      |                              |  the customer is not suspendido;
      |                              |  total == sum(lineas);
      |                              |  the body may carry nothing but 'fiado_id'
      |                              |  INSERT LedgerEntry(cargo) + CargoLinea[]
      |                              |  INSERT Confirmacion(confirmado, confirmado_en=now,
      |                              |     origen=<server-inferred>, confirmado_por_id=<acting user>)
      |                              |  UPDATE FiadoPropuesto(aceptado)
      |<-----------------------------|  -- NOW it is debt
      |                              |
      |                              | atomic: FiadoPropuesto(rechazado)
      |                              |  UPDATE FiadoPropuesto(motivo_rechazo)  -- HER reason
      |                              |                       -- no cargo, no debt
```

## 2. The Decisions

| # | Decision | Choice | Consequence |
|---|---|---|---|
| D1 | `Customer.status` | **Derived on read**; only `suspended_override_at`/`_by` persist (an act). | A derived state cannot desynchronise. A stored `status` drifts on the next `pago`. |
| D2 | Credential **storage** | Hashed one-way (PBKDF2-SHA256, per-credential salt) + a 6-symbol `prefix`; the plaintext lives only in the issuing response. | The DB is not a credential store. The slip prints **once**; a lost slip is **rotated**. |
| D3 | Credential **transport** | The `X-Codigo` header, every client request, memory only — never a query parameter (history, `Referer`, logs, cache keys), never a cookie (a cookie *is* a session). | **CSRF without a session:** a non-simple header a cross-origin form cannot set, and no CORS policy grants it. **Its scope has dropped:** read + propose, no write (§7). |
| D4 | Entropy and throttle | 20 symbols of a 32-symbol unambiguous alphabet = **100 bits**; a `CodigoIntento` ledger throttles at 10/IP, 20/prefix and 500/shop per 15 min, always with the byte-identical `codigo_invalido` payload. | Entropy a spoken code cannot carry; no new dependency; the throttle is never an oracle for which credentials exist. |
| D5 | **Stock movement model** | A separate `StockMovement` table; `existencias_registradas = Σ entradas − Σ salidas`; `CargoLinea` quantities are **not** stock movements. | The ceiling **drifts downward**, so the **owner bears the drift**. It carries a machine-readable qualifier; `stock` is a banned field name; no rule may depend on it and no endpoint may refuse a `cargo` for lack of stock. |
| D6 | The `dependiente`'s leak boundary | The `dependiente` sees **exactly one proposal, in full**: the customer, the `lineas` and its `total`. No list, balance, ageing, `credit_limit`, `codigo` or other proposal. | One bounded erosion of the 403 boundary: «the notebook stays in the drawer, except for the one page the client is looking at right now». |
| D7 | One charge per confirmed proposal | **A proposal yields at most one `cargo`, and that charge comes only from that proposal.** The confirmation copies the `lineas` into `CargoLinea` rows in the same transaction; a proposal may be confirmed **once**. | The amount shown and the amount recorded cannot drift apart. |
| D8 | `precio` deviation rule | The catalogue price is a default the server fills in; an explicit per-line `precio_unitario` wins; `total` is always server-computed. | The common case types nothing, the uncommon case edits one field, and a later catalogue change rewrites no stored line. |
| D9 | The client's write scope | **The `codigo` grants read + propose.** No `LedgerEntry`, `CargoLinea`, `Confirmacion` or `FiadoPropuesto` is written by the client. | The invariant «a client never writes to the ledger directly» survives intact. The shop's screen is the only place a confirmation is given. |
| D10 | The payment proof *(planned extension)* | **Not implemented.** The client may later attach a `comprobante` to a `PagoPropuesto`. | A bank receipt is personal data and binary storage is a whole capability, not a field. A planned extension with its own cut line (§12.2). |
| D11 | Client sees own `credit_limit`? | **Yes** — her own, per shop, and only on an accepted link. | The owner's decision of '2026-11-25': the implementation wins. She sees her own `credit_limit` and her own `antiguedad_max_dias` in that shop; the other seven staff-only figures never reach her. CAC-10 is positional, not structural. |

### 2.1 The decisions that are gone, and why

| Gone | Was | Why it is gone |
|---|---|---|
| The double-confirmation / double-reconciliation machinery | Partial unique indexes per confirmation state plus one per reconciliation. | There is one confirmation state and no reconciliation concept. The uniqueness that survives is one confirmation per **charge** (§3.2, rule 6) and one live proposal per **customer** (§3's partial unique index). A proposal is confirmed once by the one-way transition of §3.2, rule 7. |
| The 7-day escalation flag | `revisar` derived on read from `sin_confirmar` and `age > 7 d`. | A charge without a confirmation cannot exist, so there is nothing to escalate. |
| The dispute machinery | `en_disputa`, `importe_reclamado`, the `nota de crédito`, the arbitration. | The disagreement is prevented instead of resolved: the client sees the `desglose` before the charge exists. |
| `escalado_sin_confirmar`, `transicion_permitida` | Domain functions in `domain/confirmation.py`. | No transition has an object any more: the proposal has exactly two one-way transitions (§6). |

## 3. Data Model

All tables live in `backend/tienda/models.py`. Money `Decimal(12,2)`, quantities `Decimal(10,3)`, instants in UTC, converted to shop-local days in the service layer.

| Entity | Fields · relations |
|---|---|
| `Shop` | `name` (unique), `opening_cash` (≥ 0), `currency`, `is_demo`, `usuarios` M2M → `User` |
| `User` | Django `auth.User`, **unmodified**; groups `dueño`, `dependiente` |
| `Customer` | → `User` **ONE-TO-ONE** PROTECT (`user_id`, **the person behind the row** — NOT NULL, because a row without a person behind it is not a person), `User`? PROTECT (`created_by_id?`, the staff member who registered the customer; NULL when the customer predates the register), `User`? SET_NULL (`suspended_override_by_id?`, the user who lifted the suspension): `alias`, `phone?`, `suspended_override_at?`; UNIQUE `(alias)` and UNIQUE `(user_id)` — she is ONE person in every shop at once |
| `Vinculo` | → `Shop` CASCADE, `Customer` CASCADE, `User`? SET_NULL (`pedido_por_id?`, the staff member who asked), `User`? SET_NULL (`eliminado_por_id?`, the staff member who took her off the list): `estado` ∈ {`pendiente`, `aceptado`, `rechazado`, `eliminado`}, `credit_limit?` (NULL = «sin límite»— **the limit is the LINK's**, so it is per shop), `pedido_at`, `aceptado_at?`, `rechazado_at?`, `eliminado_at?` |
| `FiadoPropuesto` | → `Shop` CASCADE, `Customer` CASCADE, `User` PROTECT (`user`, the preparer — and the **ownership**: a `dependiente` confirms only what it prepared): `estado` ∈ {`pendiente`,`confirmado`,`cancelado`}, `total` (≥ 0), `created_at`, `confirmed_at?`, `canceled_at?` |
| `PropuestaLinea` | → `FiadoPropuesto` CASCADE, `Producto` PROTECT: `producto`, `cantidad` (> 0), `precio_unitario` (≥ 0), `total` = `round(cantidad × precio_unitario, 2)` |
| `LedgerEntry` | → `Shop` CASCADE, `Customer` PROTECT, `User` PROTECT (`user_id`, the author who recorded the entry — PA-10 requires an author on every entry): `kind` ∈ {`cargo`,`pago`}, `amount` (> 0), `occurred_at` (≤ `created_at`), `created_at`; **no `cargo_id`** |
| `CargoLinea` | → `LedgerEntry` CASCADE, `Producto` PROTECT: `producto`, `cantidad` (> 0), `precio_unitario` (≥ 0), `total` = `round(cantidad × precio_unitario, 2)` |
| `CashMovement` | → `Shop` CASCADE, `User` PROTECT (`user_id`, the author who recorded it — CP-01 requires a recorded author): `kind` ∈ {`entrada`,`salida`}, `amount` (> 0), `concept`, `occurred_at` — **server-stamped** |
| `StockMovement` \* | → `Producto` PROTECT: `kind` ∈ {`entrada`,`salida`}, `cantidad` (> 0), `concept`, `occurred_at` — **server-stamped** |
| `DayClose` | → `Shop` CASCADE, `User` PROTECT (`user_id`, the user who closed the day): `date`, `esperado` (≥ 0) — **the server-computed `caja` at close time**, `contado` (≥ 0), `desviacion` = `esperado − contado`; UNIQUE `(shop_id, date)` |
| `Producto` | → `Shop` CASCADE: `nombre`, `precio` (≥ 0), `unidad`, `activo`; UNIQUE `(shop_id, nombre)` |
| `Confirmacion` | → `LedgerEntry` PROTECT (`cargo`), `User` PROTECT (`confirmado_por_id`, **NOT NULL**, the actor who recorded it): `estado` ∈ {`confirmado`} — **one state only**, `confirmado_en` (NOT NULL), `origen` ∈ {`tienda`,`dependiente`} (NOT NULL) |
| `PagoPropuesto` | → `Shop` CASCADE, `Customer` CASCADE, `User`? PROTECT (`resolved_by_id?`, the owner who validated or rejected it): `importe` (> 0), `referencia` (text), `estado` ∈ {`pendiente`,`validado`,`rechazado`}, `created_at`, `resolved_at?`; it writes **nothing** to the book and **names no `cargo`** — the payment imputes FIFO against the customer's open charges |
| `ImputacionPago` | → `LedgerEntry` PROTECT (`pago`, the payment that brought the money), `LedgerEntry` PROTECT (`cargo`, the charge it retires): `importe` (> 0). **One row per (payment, charge) pair that the payment touches.** A payment that retires three charges writes three rows |
| `PerfilCliente` | → `User` CASCADE (`user`, the person — **one profile per person**, UNIQUE): `creado_en`; it says only that she is a client at all — the debts, the limits and the ageing belong to the LINK, not to the person |
| `PerfilTienda` | → `User` CASCADE (`user`, the person who owns the business), `Shop`? SET_NULL (`shop`, the credit book the business owns — NULL while it has none): `nombre`, `direccion?`, `nif?`, `creado_en`; **several per person**, one per business |
| `MiembroDeTienda` | → `PerfilTienda` CASCADE, `User` CASCADE (`user`, the staff member): `rol` ∈ {`dueño`,`dependiente`}, `creado_en`; UNIQUE `(perfil_tienda_id, user_id)`. **The role is the relation's** — the relation names the business, and the business names the shop |

\* **Regla 6 is CUT** (the owner's decision of '2026-11-26'). `StockMovement` stays in the schema and **nothing writes to it**: there is no route that records a movement, and the ceiling `existencias_registradas` is declared not-built. The table is empty and stays empty, and dropping it would be a destructive migration for nothing. `StockMovement` → `Producto` is a PROTECT foreign key, so Regla 6 could only be cut together with Regla 5.

**Per-row constraints.** `amount > 0` and `kind ∈ {cargo,pago}` on `LedgerEntry` · `cantidad > 0`, `precio_unitario ≥ 0`, `total = round(cantidad × precio_unitario, 2)` on `CargoLinea` and `PropuestaLinea` · `estado ∈ {confirmado}`, `confirmado_en NOT NULL` and `confirmado_por_id NOT NULL` on `Confirmacion` · `credit_limit ≥ 0` or NULL on `Vinculo` · CHECK `confirmado ⇒ confirmed_at NOT NULL` and `cancelado ⇒ canceled_at NOT NULL` on `FiadoPropuesto` · CHECK `validado ⇒ resolved_at NOT NULL ∧ resolved_by_id NOT NULL` and `rechazado ⇒ resolved_at NOT NULL ∧ resolved_by_id NOT NULL` on `PagoPropuesto`.

**Unique and partial-unique constraints.** **partial UNIQUE `(cargo_id) WHERE estado='confirmado'`** on `Confirmacion` — at most one confirmation per charge · UNIQUE `(alias)` and UNIQUE `(user_id)` on `Customer` — she is ONE person in every shop at once — `(shop_id, nombre)` on `Producto`, `(shop_id, date)` on `DayClose`.

**Seventeen entities** (twelve before, plus `FiadoPropuesto`, `PropuestaLinea`, `PagoPropuesto` and `ImputacionPago` from the v2 model, and `Vinculo` from the account rewrite; the 10.6 removed `CustomerCodigo` and `CodigoIntento`). `LEDGER_ENTRY_KINDS` has **two** values: `cargo`, `pago`. The five constraints that are gone - `uniq_confirmacion_one_disputa_per_cargo`, `uniq_ledgerentry_one_reconciliation_per_cargo`, `chk_ledgerentry_cargo_only_on_credit_note`, `chk_confirmacion_state_fields`, `chk_confirmacion_importe_non_negative` - and the two partial indexes that went with them. `LedgerEntry.cargo_id` and `Confirmacion.importe_reclamado` are gone.

**The N5 decision removed two more.** The gate is open (design §18.3, §7), and the decision changed the model in three ways: `Confirmacion.facilitado_por_id` is replaced by `Confirmacion.confirmado_por_id` (**NOT NULL** — the row always names its actor); `Confirmacion.origen` carries `tienda`/`dependiente` instead of `tienda`/`facilitado`, because the third actor it named does not exist in this model; and `FiadoPropuesto.facilitado_por_id` is gone, because `FiadoPropuesto.user_id` already says who prepared it — and who prepared it is the ownership. The partial UNIQUE `(customer_id) WHERE estado='pendiente'` on `FiadoPropuesto` is gone too: **a customer may have several pending fiados at once**, because the client buys on credit more than once and each proposal is its own purchase.

### 3.1 Immutability and what is NOT stored

`LedgerEntry`, `CargoLinea`, `Confirmacion`, `PropuestaLinea` and `ImputacionPago` are append-only: `update()`/`delete()` raise `LedgerImmutableError` and no `PUT`/`PATCH`/`DELETE` route exists for them. There are exactly **two** mutable rows in the credit book. Each mutates only its own lifecycle — its state, the instant that state changed, and the act that caused it — and never anything else:

- `FiadoPropuesto` — `estado`, `confirmed_at`, `canceled_at` and `motivo_rechazo`. It moves from `pendiente` to exactly one of `aceptado` or `rechazado`, never back - **the states are the PERSON's answer**, and the reason is her free text. `user_id` is written **at INSERT** and never afterwards: it is the preparer, and with the N5 gate open it is also the **ownership** — a `dependiente` confirms and cancels only the proposals it prepared.
- `PagoPropuesto` — `estado`, `resolved_at` and `resolved_by_id`. It moves from `pendiente` to exactly one of `validado` or `rechazado`, never back. The owner's validation is an **act**, recorded on the row, exactly like the suspension override and the credential revocation.

The other mutable columns are `Customer.alias`/`phone` and `Customer.created_by_id` (the owner's own records and policy, through `PATCH /api/v1/clientes/{cliente_id}/` and the create route), `Customer.suspended_override_at`/`_by` — the last two record an **act**, never a derived value. The `*_by_id` columns are written by the server from the acting session, never from a request body: the suspension override is stamped when the owner lifts it (`POST /api/v1/clientes/{cliente_id}/suspension/anular/`).

A `PagoPropuesto` that reaches `validado` is a record of the owner's decision, not a ledger row: the `pago` itself is a separate `LedgerEntry` appended by the owner, so the credit book stays append-only even though the request that preceded it is not.

**`ImputacionPago` is where the repartition lives.** A `pago` of 20,00 € that retires a cargo of 8,00 €, one of 7,00 € and 5,00 € of a third is **one** `LedgerEntry` and **three** `ImputacionPago` rows. The row for each charge is what says how much of that charge the payment settled, and it is the reason the owner can read "8/8 · 7/7 · 5/15" on the client's charges. The alternatives were both rejected: a mutable `pagado` column on the cargo would break the append-only guarantee of the book and would be a stored derived value — exactly what landmine 12 forbids — and recomputing the repartition on read would make the numbers move if the FIFO rule ever changed, which a credit book cannot do. The repartition is therefore **recorded**, and the remaining balance of a charge is derived on read as `cargo.amount − Σ ImputacionPago.importe` for that charge.

The grain is the **charge**, not the line. A charge of 15,00 € made of three `CargoLinea` rows is one debt of 15,00 €, and a payment that settles 5,00 € of it writes one `ImputacionPago` of 5,00 € against the charge. The design does not define how a partial payment splits across the lines of a single charge, and it does not need to: the `desglose` says what was bought, the debt says what is owed, and the repayment says what was paid against the debt.

Never stored: `saldo`/balance/`outstanding` · `antiguedad_max_dias` · ageing buckets · `status`/`suspended_reason`/`suspended_at` · any confirmation state on a `cargo` or `Customer` · `caja`/`posicion_real`/`fiado_pendiente`/`serie_caja` · `existencias_registradas` and any field named `stock` · `precio_origen` · a `reconciled` flag · a `revisar` flag · an `importe_reclamado` · a `nota de crédito` · a client `User`, group, session or plaintext `codigo` · a `venta`/`Sale` table, till, drawer balance, receipt, barcode, tender, supplier, purchase order, cost or reorder model · a `comprobante` attachment · **a customer credit** — a balance in the client's favour, a `credit_a_favor` state or any stored surplus. Rule 19 makes it structurally impossible rather than merely discouraged: a `pago` that would create one is refused (ADR-26).

### 3.2 Transactional cross-row checks

Server-side, inside `transaction.atomic()`; a `CHECK` sees one row, never an aggregate. Each raises `DomainValidationError` → 422, rolls back, and creates no row and no line.

**The cardinality of the `desglose` is enforced by the write path, not by a `CHECK`.** A `CHECK` cannot express "at least one row per charge" — that is a cardinality across rows, and PostgreSQL has no declarative constraint for it. Rule 3 and rule 5 therefore carry it, and the write transaction is the only path that creates a charge: the `LedgerEntry(cargo)` and its `CargoLinea` rows are written together, in one transaction, and the transaction refuses to commit without at least one line. A direct ORM write that bypassed the service would break the invariant — which is exactly why ADR-19 gives the ledger a single entry point and rule 5 states that a `cargo` written without a `Confirmacion` "is not reachable through the API".

| # | Refused when | `codigo_error` |
|---|---|---|
| 1 | The derived state is `suspendido` → a new `cargo` is refused | `limite_superado` / `antiguedad_superada` |
| 2 | The derived outstanding exceeds `credit_limit` | `limite_superado` |
| 3 | A `cargo` has `amount ≠ Σ CargoLinea.total`. **The itemisation is mandatory**: a proposal with no lines is refused with the same code — a figure the client cannot see broken down is not a figure the client confirmed | `lineas_descuadradas` |
| 4 | The request carries `occurred_at` | `campo_no_admitido` |
| 5 | A `cargo` is written without a `Confirmacion` in the same transaction. Not reachable through the API; it exists so no other write path can create a charge without a confirmation | — |
| 6 | A `Confirmacion` targets a charge that already carries one | `cargo_ya_confirmado` |
| 7 | A `FiadoPropuesto` is accepted or rejected twice. The first is the code the API contract names (CC-01); the second guards the one-way transition | `propuesta_ya_aceptada` / `propuesta_ya_rechazada` |
| 7b | **The confirmation records who acted, and the kind of act it was.** `origen` is **inferred by the server** from the acting session, never taken from the request body: the acting user belongs to the `dependiente` group → `origen='dependiente'`; otherwise `origen='tienda'`. `confirmado_por_id` is that user, **always** — the row names its actor without a condition on the origin. The two are different questions: the origin says **what kind of act** it was (a counter act by the shop's staff, or the owner's own), and `confirmado_por_id` says **who** did it. `FiadoPropuesto.user_id` is written at INSERT and is the **ownership**: a `dependiente` confirms and cancels only the proposals it prepared | — |
| 8 | A `FiadoPropuesto` is confirmed while its customer is `suspendido` — **no charge exists** afterwards (PA-07) | `limite_superado` / `antiguedad_superada` |
| 9–10 | A `DayClose` repeats `(shop_id, date)` — a line or movement names a `Producto` outside the shop | `cierre_duplicado` — `producto_ajeno` |
| 12–14 | A `CashMovement` would be stamped in the future · a `DayClose` would store an `esperado` that is not the derived `caja` at close time · a close request carries `esperado` or `desviacion` (the previous rule rejects a wrong value; this one rejects the **presence** of the field) | — · — · `campo_no_admitido` |
| 15–18 | A ledger entry declares `amount ≤ 0` · a ledger entry declares a `kind` outside {`cargo`, `pago`} · a `PagoPropuesto` declares an amount ≤ 0 · a `PagoPropuesto` is validated or rejected twice | `importe_no_positivo` · `tipo_desconocido` · `importe_no_positivo` · `pago_ya_resuelto` |
| 19 | **A `pago` exceeds the outstanding it retires.** The shop returns the excess as change; it never enters the book, so no credit can exist and the outstanding can never be negative. The owner records only the amount that settles the debt — a client who hands over 35,00 € against a 20,00 € debt produces a `pago` of 20,00 €. **The outstanding is the customer's total**, not one charge's: the payment imputes FIFO against the customer's open charges, so the bound is the sum of what the customer owes | `pago_excede_deuda` |
| 20 | **An `ImputacionPago` names something that is not a charge.** The `cargo` side of the pair must be a `LedgerEntry` with `kind='cargo'`; the `pago` side must have `kind='pago'`. A pair that names a `pago` on the charge side, or a `cargo` on the payment side, is refused | `tipo_desconocido` |
| 21 | **The imputations of a payment do not add up to the payment.** The sum of `ImputacionPago.importe` over the rows of one `pago` MUST equal that `pago`'s `amount`, and no charge may be over-imputed: the sum of the imputations of one charge MUST NOT exceed that charge's `amount`. Both are checked in the same transaction that writes the rows | `lineas_descuadradas` |

**Rule 19 is what makes the absence of a credit structural.** The alternative — allowing a `pago` larger than the debt and holding the difference as a balance in the customer's favour — was rejected: a shop returns change, it does not run a credit ledger, and a stored credit is a derived value that would need its own ageing, its own limit and its own reconciliation. Refusing the overpayment at the transaction keeps three properties that would otherwise be lost: the outstanding is never negative, `allocate_payments` never leaves a residual, and the ageing buckets always sum exactly to the outstanding (PA-01, PA-02, PA-03). The excess never becomes a row; it leaves the counter as change.

**Rules 20 and 21 are what keep the repartition honest.** A repartition is only worth recording if it is arithmetically closed: every cent of the payment is placed in exactly one charge, and no charge is credited with more than it owes. Rule 21 is the transaction-level twin of the two `UNIQUE`/`CHECK` constraints that the `ImputacionPago` table carries — `UNIQUE (pago_id, cargo_id)` so one payment cannot touch the same charge twice, and `CHECK (importe > 0)` so a row always places something. The sums cannot be a `CHECK`, because a `CHECK` sees one row and never an aggregate; they are the aggregate checks of §3.2 and they run inside the same `transaction.atomic()` that writes the `LedgerEntry(pago)` and its imputations.

**Per-row checks and their codes.** The per-row invariants are DB `CHECK` constraints, but a `CHECK` raises an `IntegrityError`, not a `codigo_error`. Each one therefore has a service-level twin that validates the same condition **before** the write: `amount > 0` → `importe_no_positivo` · `kind ∈ {cargo, pago}` → `tipo_desconocido` · `cantidad > 0` and `precio_unitario ≥ 0` → `importe_no_positivo`. The `CHECK` is the backstop under a race; the service check is what the client sees.

## 4. Architecture Decision Records

Context → choice → trade-off → consequence. ADR-1…15 keep the shape of the abandoned `tienda-barrio` design; ADR-16…25 are new to this change.

| # | Context | Choice | Trade-off | Consequence |
|---|---|---|---|---|
| ADR-1 | One service, one origin | React in `STATIC_ROOT`, WhiteNoise | One build step | Three routes, no CORS |
| ADR-2 | Balances must not drift | Every balance is computed from the ledger | Every read pays | All figures are read-time derivations |
| ADR-3 | Testable without a database | `domain/` imports no Django | Plain-value signatures | Unit tests need no DB; an AST test enforces it |
| ADR-4 | Two audiences, one deployable | Session + CSRF for staff, **no** session for the client | Two auth mechanisms | The client is credential-per-request |
| ADR-5 | The permission model | Two groups + `RoleRequired`; the client is **not** a group | The matrix is not one table | The 2×8 shop matrix holds |
| ADR-6 | A leak is a data-protection failure | Serializer allowlist; `fields` is exhaustive | A schema class per audience | The client schema carries no staff-only field: no `caja`, `posicion_real`, `credit_limit`, ageing, `codigo` or `prefix`, and no other customer's data |
| ADR-7 | Fair debt retirement | FIFO by `(occurred_at, id)` | The oldest ages first | The oldest reaches `cronico` before a newer one leaves `vigente` |
| ADR-8 | Deadlines without infrastructure | No Celery, no Redis, no cron; derive on read | No persisted "due" state | The buckets and the suspension are read-time; there is no escalation flag to derive |
| ADR-9 | The business equation | `posicion_real = caja + Σ outstanding` | A `pago` moves money, not position | `caja` and `fiado_pendiente` move together |
| ADR-10 | Live figures | Poll `/api/v1/posicion/` every 20 s | Load doubles | No WebSockets; the poll is the keep-alive |
| ADR-11 | Secrets | Demo accounts public; real secrets env-only; the `codigo` is a third class | One more lifecycle | No real secret in the repository |
| ADR-12 | The chart | Hand-rolled SVG, fixed `viewBox` | No interactivity | Small bundle, explainable line by line |
| ADR-13 | Money and quantities | `Decimal`; JSON strings on the wire | The UI parses strings | No float drift |
| ADR-14 | Where a rule lives | Per-row `CHECK`/`UNIQUE`; aggregates in the transaction | Two places to look | The DB backstops rows; the server owns the aggregates |
| ADR-15 | One source of scope — now two | Staff = session; client = the `codigo` | The old rule no longer holds | No client session, no upgrade path |
| ADR-16 | **The `codigo` and its new scope** | Hashed at rest, `X-Codigo` in transit, throttled in PostgreSQL. It grants **read of the statement + propose a payment** and **no write** | The slip prints once; the client cannot confirm from the portal | Rotation is the re-print path; refusals indistinguishable. The invariant «a client never writes to the ledger directly» survives intact |
| ADR-17 | The client is a third actor | A credential scoped to one `Customer` | Every auth check needs a split | The 403 boundary survives |
| ADR-18 | **The confirmation state** | **One state only: `confirmado`.** The effective state of a `cargo` is computed on read from its `Confirmacion` rows; a charge with no row reads `sin_confirmar`, unreachable in normal operation. | No `en_disputa`, no second state, no transition table | The state machine of §6 collapses to one transition. The effective state is a read-time projection, never a write guard — the write guards use row presence |
| ADR-19 | **The charge exists only at the confirmation** | The `LedgerEntry(cargo)`, its `CargoLinea` rows and the `Confirmacion(confirmado)` are written **in one transaction**, and the `FiadoPropuesto` becomes `confirmado` in the same transaction. A prepared proposal writes nothing. | The owner cannot record a `cargo` directly any more; the ledger has one entry point | The disagreement the old design arbitrated is prevented instead of resolved: the client has already seen the `desglose`. A proposal is not debt at all |
| ADR-20 | **One charge per confirmed proposal** | A `FiadoPropuesto` carries its `lineas`; the confirmation copies them into `CargoLinea` rows. A proposal may be confirmed **once**: the one-way transition of §3.2, rule 7 — the transactional pre-check on the stored proposal `estado` returns `propuesta_ya_aceptada`, and the race test of §15.2 proves the transaction holds under concurrency. The charge therefore comes from that one proposal: the `CargoLinea` rows are copied from the proposal's own `lineas`, and the `Confirmacion` points at that `cargo`. A reverse link from the charge to its proposal is deliberately **not** stored — it would be a derived value, and nothing reads it. | The two write paths are coupled: the confirmation endpoint must create the lines too | The amount shown and the amount recorded cannot drift. The old double-confirmation machinery collapses to one index and one code |
| ADR-21 | Stock without a count | A separate `StockMovement` table | A second movement ledger | The ceiling drifts down and no rule depends on it |
| ADR-22 | The catalogue's job | A vocabulary with a default price; `precio_unitario` is a snapshot | A snapshot that can differ forever | Later price changes rewrite nothing |
| ADR-23 | **Adoption friction** | The confirmation **gates** the charge. A `fiado` that is not confirmed is not recorded; the owner cancels the proposal instead. | The shop must show the client the screen, and an unconfirmed proposal leaves no debt | The product delivers *confirmed* debt, not merely itemised debt. There is no fallback to plain `fiado` — that is the `fiado desglosado` cut |
| ADR-24 | The client's view of the limit | `credit_limit` on her own accepted link, per shop | She can self-diagnose her ceiling in that shop, and only there | CAC-10 is positional: the field is hers in one place and nowhere else |
| ADR-25 | **The payment proof** | The `comprobante` is a **planned extension, not implemented**. A `PagoPropuesto` carries an `importe` and a text `referencia`; no file, no upload, no attachment model. | The client cannot show the owner a receipt image | Binary storage on an ephemeral server is a whole capability, and a bank receipt is personal data. When it lands it will need file storage, multipart upload, type and size validation, an attachment model and a retention rule |
| ADR-26 | **No customer credit** | **A `pago` never exceeds the debt it retires.** The shop returns the excess as change; it never enters the book. Rule 19 refuses the overpayment at the transaction | The owner must record the amount that settles the debt, not the cash handed over | The outstanding is never negative, `allocate_payments` never leaves a residual, the ageing buckets always sum exactly to the outstanding, and there is no credit to age, limit, reconcile or explain. A stored credit would have been a derived value with its own lifecycle — the thing §3.1 forbids |
| ADR-27 | **Where the repartition of a payment is recorded** | **A separate `ImputacionPago` table, one row per (payment, charge) pair.** The grain is the **charge**. | One more table, and a payment that retires three charges writes three rows | The book stays append-only: `LedgerEntry(pago)` plus the rows that say what it settled. The owner reads "8/8 · 7/7 · 5/15" off the client's charges. A mutable `pagado` column was rejected — it breaks the append-only guarantee and is a stored derived value; recomputing on read was rejected — a credit book's numbers must not move when a rule changes. The rejected alternative of naming the target charge on the `PagoPropuesto` was also rejected: the client does not choose which charge it pays, the FIFO does |

## 5. The Client Credential (`codigo`) — RETIRED

> **This section is the credential's HISTORY, and the credential is GONE.** The 10.6 retired it: a client without an account cannot have a fiado, and without a fiado there is no debt to pay, so the third audience went with the fourth. **The mechanism described below is what was decided (D2—D4, D9, CAC-09) and what was built, not what the system does.** The routes are gone (§9.1), the model is gone (§2), and the person's account is the only door there is.

**Its scope has dropped.** The `codigo` opens **read** over the client's own statement and the right to **propose** a payment. It opens **no write**: no `LedgerEntry`, no `CargoLinea`, no `Confirmacion`, no `FiadoPropuesto`, no `PagoPropuesto` resolution. The confirmation is given on the shop's screen and recorded by the staff session; the payment is recorded by the owner.

| Property | Value |
|---|---|
| Alphabet | `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` — 32 symbols, no `0/O`, no `1/I/L` |
| Length | 20 symbols = **100 bits** (`32^20 ≈ 1.27 × 10^30`), blocked in fours for legibility |
| Presented as | The `X-Codigo` header, every client request, memory only |
| Stored as | PBKDF2-SHA256 hash with a per-credential salt, plus a 6-symbol `prefix` |
| Grants | `GET /api/v1/cliente/estado/`, `GET /api/v1/cliente/cargos/{cargo_id}/`, `POST /api/v1/cliente/pagos/proponer/` |
| Does **not** grant | confirming, cancelling, disputing, recording a payment, reading the credit book |

The `prefix` is the first 6 symbols, not independent entropy: a stolen hash plus the prefix leaves 70 bits — still infeasible. It is shown only on the owner's screen, never to a `dependiente` or a client.

**At rest** — only the digest; the plaintext exists solely in the issuing response. **In transit** — header only: never a query parameter, cookie, body field or URL fragment; client responses send `Cache-Control: no-store` and `Referrer-Policy: no-referrer` and set no `Set-Cookie`. **Verification** — `check_password` against the shop's candidate rows, found by `prefix`; every candidate is compared, so the work does not depend on which one matches. **Throttle** — a `CodigoIntento` ledger: 10 failures per IP / 15 min, 20 per prefix / 15 min, 500 per shop → refused with the **byte-identical** `422 / codigo_invalido` payload of an unknown code, so it is never an oracle.

### 5.1 Lifecycle

    issue ─► plaintext once ─► print the slip ─► the client presents it per request
    rotate ─► a new plaintext; the previous revoked at the same instant
    revoke ─► it stops resolving; the row survives only as a revoked fingerprint

Rotation is the re-print path: the slip is a consumable, not a re-printable document. A revoked value never authenticates; it is retained only so the **owner's** screen says «código rotado».

### 5.2 Leak surface

| Surface | Control |
|---|---|
| Staff payloads | The plaintext is never a serializer field; the owner sees the `prefix` only; the `dependiente` sees neither — CAC-02 |
| Client payloads | The seven staff-only figures never reach the person; her own `credit_limit` and `antiguedad_max_dias` appear only on her own accepted link — CAC-10 |
| Logs and error reports | The `X-Codigo` header is stripped from request logging; the value never reaches a log line, a serializer or an error body |
| URLs and history | Header-only: never in a path, query string or fragment, so never a history entry, a `Referer` or a cache key |
| Browser storage | React state only; no `localStorage`/`sessionStorage`, `autocomplete="off"`, cleared on navigation |
| Error bodies | A fixed 422 vocabulary; no submitted value is echoed |
| Clipboard and slip | Inherent to a printed slip; mitigated by rotation, the throttle and handing the slip over at the counter |

### 5.3 RED tests

| # | Test | Assertion |
|---|---|---|
| R1 | `test_codigo_ausente_de_todo_arbol_staff` | The plaintext and the `prefix` are absent from **every** JSON path of every owner and `dependiente` response — a whole-tree walk, not a key check |
| R2 | `test_codigo_ausente_de_todo_arbol_cliente` | The plaintext is absent from every JSON path of every client response |
| R3 | `test_codigo_ausente_de_los_logs` | `caplog` over a client request cycle holds no occurrence |
| R4 | `test_codigo_ausente_de_la_url` | `path` and `get_full_path()` never contain it; a credential as a query parameter is refused |
| R5 | `test_codigo_ausente_del_cuerpo_de_error` | A forced 422 and a forced 500 carry no part of it |
| R6 | `test_codigo_en_claro_no_se_persiste` | No field of any model row holds the plaintext — and the only row a client request can create is the `PagoPropuesto` it proposed, whose `importe` and `referencia` are the client's own words, never the credential |
| R7 | `test_dependiente_ve_cero_credenciales` | Every credit-book endpoint answers 403; every 200 staff response holds neither `codigo` nor `prefix` |
| R8 | `test_throttle_no_es_oraculo` | Unknown, revoked and throttled credentials return byte-identical payloads |
| R9 | `test_credential_unicity` | Unique in the shop; one active credential per customer; a rotated value refuses the old one |

## 6. The Confirmation State Machine

The machine is now **one-way and has two branches**, and it starts on the **proposal**, not on the charge. There is no dispute, no reconciliation and no path back to a previous state.

    FiadoPropuesto.pendiente ──accept──► FiadoPropuesto.aceptado
          │                                        │
          │                                        └──► LedgerEntry(cargo) + CargoLinea[]
          │                                             + Confirmacion(confirmado)   [same transaction]
          │
          └──reject──► FiadoPropuesto.rechazado
                           └──► nothing is written; no cargo, no debt
                               (only the instant and HER reason)

**The `Confirmacion` has one state.** `estado ∈ {confirmado}` — no `en_disputa`, no `importe_reclamado`, no second row per charge. A `cargo` with no `Confirmacion` row reads `sin_confirmar`, but that state is **unreachable in normal operation**: rule 5 of §3.2 forbids a charge without a confirmation in the same transaction.

| From | To | Driver | Appended / written | Guard / refusal |
|---|---|---|---|---|
| `pendiente` | `aceptado` | **the PERSON**, from her own account — `POST /api/v1/cuenta/fiados/aceptar/` | `Confirmacion(confirmado, confirmado_en=now, origen=<server-inferred>, confirmado_por_id=<the preparer>)` + `LedgerEntry(cargo)` + `CargoLinea[]`; `FiadoPropuesto.confirmed_at` | The proposal must be `pendiente` (else `propuesta_ya_aceptada`); the `desglose` must balance (else `lineas_descuadradas`); the customer must not be `suspendido` (else `limite_superado` / `antiguedad_superada`); the body may carry **nothing but** `fiado_id` (else `campo_no_admitido`) |
| `pendiente` | `rechazado` | **the PERSON**, from her own account — `POST /api/v1/cuenta/fiados/rechazar/` | nothing but `FiadoPropuesto.canceled_at` and **her reason** — free text, and it may be empty | The proposal must be `pendiente` (else `propuesta_ya_rechazada`); the fiado must be HERS (else **404**) |
| `aceptado` | — | — | — | **Refused** — `propuesta_ya_aceptada`; no second `Confirmacion`, no second `cargo` |
| `rechazado` | — | — | — | **Refused** — `propuesta_ya_rechazada`; a rejected proposal never becomes a charge |

**The words say what the PERSON did.** The shop ASKS; she ANSWERS. The old vocabulary - `confirmado` and `cancelado` - was the SHOP's, and the client never wrote to the book. The `Confirmacion.estado` does **not** move: it is the state of the CHARGE and it has one value only, `confirmado`. The charge that exists because she accepted is `confirmado`; the proposal she accepted is `aceptado`. Two rows, two vocabularies, two questions.

**The shop may not answer for her.** The owner still has `POST /api/v1/propuestas/{propuesta_id}/confirmar/` - the owner may record a confirmation on the shop's device - but **her** answer is the one that carries the consent, and a shop that could accept for her would be a shop that could decide for her.

**Who drives what.** The `cliente` — the bearer credential — still drives **no transition**. But **the PERSON does now**: she accepts or refuses the fiado from her own account, and the answer is hers. The `dueño` prepares proposals and records the payments. The `dependiente` prepares **one** proposal and records its confirmation, and nothing else (§7, CF-01) — and only when the N5 gate is open, which on the current decision it is.

**Where the confirmation is given.** In her **own account**, and that is the whole point: the client identifies at the counter by her username, the shop prepares the figure, and **she accepts it from her account** (§7.1). The client's bearer credential has no confirmation action — `POST /api/v1/cliente/confirmar/` does not exist - and the `codigo` is not involved in the confirmation at all (CF-02).

**The client may decline**, and **she does it herself**: `POST /api/v1/cuenta/fiados/rechazar/` writes the instant and **her reason** - free text, and it may be empty. The proposal is then `rechazado` and the outstanding never moved, because it never moved in the first place (CC-04). A refusal without an explanation is not an answer, and an empty explanation is still an answer: she is not obliged to justify herself to the shop.

## 7. The Permission Matrix

Three principals: the two shop **roles** — the `dueño` and the `dependiente`, which live in the **membership** with the business and not in a global group — and the **client** (a bearer credential scoped to one `Customer`). The client is not a role: no `User`, no group, no session.

**The account rewrite adds a fourth column: the PERSON.** The person is the human behind the client — she creates her own account, she chose her username and her password, and she is the only one who may change them. The shop neither issues them nor knows them. Her session is a **person's session**: it carries no `shop_id`, because a person is not in a shop, and that absence is what keeps it away from the staff routes. The three audiences never share a mechanism and never share a route.

| Capability | Endpoints | `dueño` | `dependiente` | `cliente` | the **person** |
|---|---|:---:|:---:|:---:|:---:|
| Cash movements and the day close | `POST /api/v1/caja/`, `/cierre/` | Yes | Yes | No | No |
| The credit book: the customers, their debts and their balances | `GET /api/v1/clientes/…` | Yes | **Yes — through the REDUCED schema**: the alias and the debts, and none of the owner's policy | No | No |
| The owner's credit POLICY: the `credit_limit`, the ageing, the suspension | `PATCH /api/v1/clientes/{cliente_id}/`, `…/suspension/anular/` | Yes | **No → 403** | No | **No** — she never writes the policy; she reads her own `credit_limit` and ageing through her links |
| Create a customer | `POST /api/v1/clientes/` | Yes | **No → 403** | No | No |
| Prepare a `FiadoPropuesto` | `POST /api/v1/propuestas/` | Yes | **Yes — its own** | No | No |
| Record the confirmation of a proposal | `POST /api/v1/propuestas/{propuesta_id}/confirmar/` | Yes | **Yes — only the proposal IT prepared** | No | No |
| Cancel a proposal | `POST /api/v1/propuestas/{propuesta_id}/cancelar/` | Yes | **Yes — only the proposal IT prepared** | No | No |
| Record a `pago` | `POST …/libreta/` | Yes | **Yes — on ANY debt of the shop** | No | No |
| Validate a proposed payment and record the `pago` | `POST /api/v1/pagos-propuestos/{pago_id}/validar/` | Yes | **No → 403** | No | No |
| Reject a proposed payment | `POST /api/v1/pagos-propuestos/{pago_id}/rechazar/` | Yes | **No → 403** | No | No |
| Show the proposal's screen at the counter | `GET /api/v1/propuestas/{propuesta_id}/pantalla/` | Yes | **Yes — only the proposal IT prepared** | No | No |
| The risk ladder and the `posicion_real` | `GET /api/v1/posicion/` | Yes | **No** — the ladder, `posicion_real`, `fiado_pendiente` and `buckets` are 403 for the `dependiente`; the same route still answers it a **reduced** payload with `caja`, `clientes` and `cierre_hoy` only | No | No |
| Users and roles | staff administration | Yes | **No → 403** | No | No |
| The catalogue (`Producto`) | `GET /api/v1/catalogo/` | Yes | No | No | No |
| ~~A `StockMovement`~~ | ~~`POST /api/v1/existencias/`~~ — **CUT** (Regla 6, the owner's decision of '2026-11-26') | ~~Yes~~ | No | No | No |
| The person's own statement | `GET /api/v1/cuenta/cargos/` | No | No | No | **Yes — her own charges, with their state** |
| Her own links: the shops that trust her, and her figures in each | `GET /api/v1/cuenta/vinculos/`, `POST /api/v1/cuenta/vinculos/aceptar/`, `…/rechazar/` | No | No | No | **Yes — a pending link shows the shop's name and nothing else; an accepted one shows her own `credit_limit` and `antiguedad_max_dias`, per shop; a refused one shows neither** |
| Propose a payment | `POST /api/v1/cuenta/pagos/proponer/` | No | No | No | **Yes — her own charges; writes no ledger row** |
| Identify the client at the counter | `GET /api/v1/mostrador/buscar/` | Yes | **Yes** | No | No |
| Accept or refuse a fiado | `POST /api/v1/cuenta/fiados/aceptar/`, `…/rechazar/` | No | No | **No — the client never writes** | **Yes — it is HER answer, from her own account** |
| Confirm a proposal on the shop's device | `POST /api/v1/propuestas/{propuesta_id}/confirmar/` | Yes | **Yes — only the proposal IT prepared** | No | No |
| Her own account: the registration, the login, the profiles | `POST /api/v1/cuenta/…`, `GET /api/v1/perfiles/` | No | No | No | **Yes — she owns them** |

**The three rows that changed when the N5 gate opened.** The client lost `Confirmar` and `Disputar`: neither exists any more, on any route. The `dependiente` moved from "presents one charge and receives the confirmation" to "prepares one proposal and records its confirmation" — the same bounded erosion of the 403 boundary, now expressed over a proposal rather than over a charge (§2 D6, CF-01). And the **credit book** moved with it: the `dependiente` now READS the debts and RECORDS the payments, because collecting is a counter act and collecting needs to see the debt.

**The two kinds of act.** A proposal is a **personal** act: who prepared it is who closes it, and `FiadoPropuesto.user_id` is the ownership that says so. A payment is a **shop** act: anybody at the counter collects, on any debt, whoever originated it. The two rules are different because the two acts are different.

**And the third kind: the ANSWER.** The account rewrite added one: **the person answers**, and the answer is hers. The proposal's `estado` is her answer — `aceptado` or `rechazado` — and the reason of a rejection is her text. The shop's act is the QUESTION; hers is the ANSWER; and the two never mix: the shop may not answer for her, and she may not write the figure.

**What the gate did NOT open.** The owner's **policy** is untouched: the `credit_limit`, the ageing, the suspension, the credential and the catalogue stay the owner's. The `dependiente` reads the credit book through a **reduced schema** — `ClienteDependienteSerializer` declares the alias, the outstanding and the charges, and it does **not** declare `credit_limit`, `antiguedad_max_dias`, `suspended_reason`, `codigo` or `prefix`. The reduced payload is not the owner's payload with fields removed: it is a different schema, so a field that is not declared cannot appear whatever the query returns.

**The fourth audience: the PERSON.** The account rewrite gives the human behind the client her own account, and she is the only one who owns it. **The shop neither issues her credentials nor knows them** — she chose the username and the password, and she is the only one who may change them.

Her session is a **person's session**, and it carries **no `shop_id`**: a person is not in a shop. That absence is the whole mechanism, and it is why the three audiences never meet:

| | Staff | Client | Person |
|---|---|---|---|
| **The login** | the shop's credentials, at `/login/` | a bearer credential | her own, at `/api/v1/cuenta/login/` |
| **The session** | carries the `shop_id` | none | **carries no `shop_id`** |
| **The CSRF contract** | the cookie is the authority — `@csrf_protect` | nothing to protect | the body is the authority — `csrf_exempt` |

The two logins differ in their CSRF contract **because their authorities differ**: the staff's login is cookie-based, so a third-party page must not be able to sign a member of staff in; the person's credentials travel in the body, and a cookie says nothing about who she is.

The refusal is **byte-identical** for an unknown user and for a wrong password: *"no such user" is an oracle*, and an oracle is a way to enumerate accounts.

### 7.1 The counter's identification

**The attendant asks her who she is, and types her USERNAME.** The system finds her, *if* she really is on that shop's list of trusted clients, the attendant makes the fiado, and **she confirms it from her own account**. That is the whole flow, and it has three steps:

1. **Identify** — `GET /api/v1/mostrador/buscar/?username=…`. The search finds a person **on that shop's list of trusted clients**: the filter is `estado="aceptado"` on the `Vinculo`, the same filter the owner's own customer list uses. A person who is not trusted there is not found, and neither is a customer row with no account.
2. **Prepare** — `POST /api/v1/propuestas/`, whose `cliente_de_la_tienda` demands the same `aceptado` link.
3. **Answer** — `POST /api/v1/cuenta/fiados/aceptar/` or `…/rechazar/`, **from her own account**. The answer is hers, and the shop may not answer for her.

**It is a SEARCH and not an authentication.** It finds a person and it does not sign her in: the answer to the fiado is hers, and the counter has no way to answer for her — so it has no way to pretend she did. **The username is her PUBLIC NAME**, like an email address, and the search asks for nothing else: the password is typed by her, on her own device, and it never travels to the counter. A body that carries one is **refused** with `campo_no_admitido`, not ignored.

**That the owner does not see what she types is a SUPPOSITION OF THE PROCESS, not a technical guarantee.** The attendant is behind the counter and she is in front of it; what the code guarantees is the other half — the counter's search never asks for a password and never authenticates anybody.

**The QR identification is CLOSED.** It was never implemented: it only ever appeared in the decisions digest as an alternative that was rejected (*"Native mobile app, QR/barcode scanning | The credential is typed"*). The owner confirmed the closing: **neither the QR nor the identification by username as it was originally posed are needed** — the latter was the version where she typed her PASSWORD at the counter, and the flow above is that version corrected.

**The `codigo` credential is not the counter's mechanism any more.** The route that would issue it (`/api/v1/clientes/{cliente_id}/codigo/`) is still a stub, and the only reader of a credential is the **client's own statement** — a third audience, and not the shop's counter. The counter and the credential do not meet.

**What the account rewrite changes in the model — and it is not small.** The `Customer` loses its `shop_id`: a person belongs to no shop, and the **link** between her and a shop carries the `credit_limit`, the ageing and the state. The `CustomerCodigo` goes with it — the shop no longer issues a credential, because there is nothing for it to issue. **The rewrite is five slices**, and the first one — the person's account — is **additive**: it touches neither the book, nor the `Customer`, nor the staff login.

### 7.2 The `dependiente`'s 403 boundary

Every denied capability answers **403 with no partial data in any field**: no alias, no customer identifier, no `codigo`, no prefix, no count. The refusal is total and server-side — hiding a control is not enforcement. Three structural properties: (1) **scope** — every queryset is filtered by `current_shop(request)`; (2) **allowlist** — `PosicionDependienteSerializer` declares exactly `caja`, `clientes` and `cierre_hoy`, and `clientes` returns `[]` **without executing the customer query**, while `ClienteDependienteSerializer` declares the debts and none of the owner's policy; (3) **route shape** — no `PUT`/`PATCH`/`DELETE` exists for a ledger row, and the owner's policy routes answer 403 to the `dependiente`.

**The gate is open.** The `dependiente` reaches the four proposal routes, and each of them filters by **ownership**: it confirms and cancels only the proposals **it prepared**. The refusal for somebody else's is a **404**, not a 403, because a 403 would confirm that the proposal exists. The gate opens the **route**; the ownership filter guards the **object**. They are two different questions, and they are answered in two different places.

**The role is the membership's.** The `MiembroDeTienda` names the business, and the business names the shop — and the permission filters by **both** the person and the shop. **A global Django group could not say that**: a group says nothing about which shop it belongs to, so one shop's `dependiente` was a `dependiente` in every shop. A request whose session names no shop is refused outright: there is no default shop and no fallback.

### 7.3 The two scopes, and the one that is left

**There is ONE scope left.** The staff scope comes from the session, and the PERSON's scope comes from **her own account** — `SesionDePersona`, the same mechanism the staff use, without a `shop_id` in it, because a person belongs to no shop. **The credential scope is GONE**: the `codigo` that resolved to exactly one `Customer` was retired in the 10.6, and the route that issued it answers 404 because it does not exist. What the credential taught the design still stands where it is about DATA and not about the mechanism: the client payload carries nothing but that customer's own data, no shop-wide figure and none of the seven staff-only figures that are never hers — and the person sees two of the nine, her own `credit_limit` and `antiguedad_max_dias`, per shop, on an accepted link, by the owner's decision of '2026-11-25'. **That is where CAC-10 lives now**: `test_cifras_de_la_persona.py` asserts it, over the routes that run.

**Invariants:** (1) no client endpoint reads `request.session` for scope, and a request carrying a staff session cookie is refused with 403; (2) no staff endpoint accepts a `codigo` — there is no route where the two meet any more, because the confirmation no longer needs the client's credential; (3) no upgrade in either direction; (4) no response mixes two schema classes; (5) **no client endpoint writes to the credit book** — the only row a client request may create is its own `PagoPropuesto`, which is not a ledger row.

## 8. The Scope Mechanisms

Each principal class has **exactly one source of scope**, and the scope is a property of the **route**, never of the request.

> **The client column below is the credential's HISTORY.** The `codigo` scope was
> retired in the 10.6 and **there is one scope left**: the session. The staff
> session carries a `shop_id`; **the person's session carries none**, because a
> person belongs to no shop, and that absence is what keeps her away from the
> staff routes. The right-hand column is what was decided and built, and the
> mechanism that replaced it is `SesionDePersona` (§7.3).

| | Staff scope | Client scope (`codigo`) " + EM + " RETIRED |
|---|---|---|
| Mechanism | Server-side Django session | A per-request bearer credential in `X-Codigo` |
| Single source | `request.session["shop_id"]`, read only through `current_shop(request)` | The `X-Codigo` header, read only through `resolver_credencial(request)` |
| Identity | `auth.User` + the group `dueño` or `dependiente` | The `Customer` resolved from the credential |
| Shop | The `shop_id` written at login; a `User` may belong to several `Shop` rows through `Shop.usuarios`, but a session names exactly one | The `shop_id` carried by the matching `CustomerCodigo` — the credential itself names the shop |
| Lifetime | Until logout or expiry | The life of the request; nothing is stored server-side |
| When absent | 403 on every staff endpoint | 422 `codigo_invalido` on every client endpoint, with no customer data |
| Mutability | Not changeable by any request parameter or body field | Rotated only by the `dueño` |
| Writes | The only principal that writes to the credit book | **None** — read + propose only |

**The invariant that keeps them apart:** *a request resolves to exactly one **acting** scope, and the route decides which.* Staff routes read the session and ignore any `X-Codigo`; client routes read the header and refuse a request that carries a staff session cookie. There is **no route that accepts both**. The old documented exception — the facilitation route, where a session and a `codigo` met — **no longer exists**: the client confirms without presenting a credential, so the confirmation route is a pure staff route.

Two consequences: **the client never gets a cookie** — client responses set no `Set-Cookie`, so the browser holds no ambient client authority, which is also why the client surface has nothing for CSRF to protect (ADR-4). And **the staff session never names a customer** — the `shop_id` is the whole staff scope.

**A proposal is not a scope.** The `FiadoPropuesto` is a **prepared figure**, not an acting principal: no session, no credential, no scope of its own. The staff session that prepares it is its scope, and the staff session that confirms it is again the acting scope. It carries a `customer` because it *is about* a customer — the reference, not the authority.

**A proposed payment is a request, not a scope.** A `PagoPropuesto` is the client's *request* for the owner to record a payment. It creates no `LedgerEntry`, it moves no balance, and it grants the client nothing beyond the acknowledgement that it was received. The `pago` is written by the owner, in the owner's session, after validating it (PA-09, CC-07). **It names no charge**: the client proposes an amount and the FIFO decides which charges it retires, so the client cannot direct money at a particular debt and cannot learn anything about the order from the proposal's shape (ADR-27).

Enforcement is by test, not by discipline: a test asserts that `current_shop` and `resolver_credencial` are the only readers of their source, that no view calls both, that a request presenting both a session and a `codigo` is refused by the client routes and ignored by the staff routes, and that a client-authenticated request writes no `LedgerEntry`, no `CargoLinea` and no `Confirmacion`.
## 9. API Contracts

All routes live under `/api/v1/`. Outside it: `GET /health/` (liveness, touching no database), the bundle's assets `GET /assets/{name}`, and the HTML mounts `/login/`, `/app/cuenta/`, `/app/negocios/`, `/<tienda_id>/login/`, `/app/posicion/`, `/app/propuesta/{id}/`, `/app/mostrador/` and `/app/cliente/`. **No pagination anywhere** — bare JSON lists. `Decimal` crosses the wire as a **string**, instants as ISO-8601.

### 9.1 Routes

| Method | Path | Who | Body | Result |
|---|---|---|---|---|
| GET | `/health/` | public | — | 200 `{"status":"ok"}` |
| GET | `/assets/{name}` | public | — | 200 the bundle's file; 404 for anything that is not a plain name inside the bundle |
| GET | `/login/` | public | — | 200 HTML + mount — **the PERSON's central login**. It is public: the bundle is served before she has any session |
| GET | `/app/cuenta/` | person | — | 200 HTML + mount; **302 to `/login/`** without a person's session |
| GET | `/app/negocios/` | person | — | 200 HTML + mount; **302 to `/login/`** without a person's session — **the account's business list, at full size**: the account's menu shows the first five and the door to this one |
| GET | `/<tienda_id>/login/` | person + membership | — | 200 HTML + mount; **302 to `/login/`** without a person's session; **302 to `/app/cuenta/`** without a membership in that business |
| GET / POST | `/tienda/login/` | public | — | the **legacy** staff sign-in, kept during the migration: 200 the form; 401 the refusal; 302 the board |
| POST | `/logout/` | any session | — | **it closes the WHOLE session** — the person and every scope she held in it — and answers 302 `/login/`. **The business's own sign-out is a different route**: `POST /api/v1/negocios/salir/`, which closes the shop scope, leaves the person signed in, and answers `/<tienda_id>/login/` |
| GET | `/app/posicion/`, `/app/propuesta/{id}/` | staff | — | 200 HTML + mount + CSRF token; 302 to login |
| GET | `/app/mostrador/` | staff | — | 200 HTML + mount; 302 to login |
| GET | `/app/cliente/` | public \* | — | 200 HTML + mount |
| GET | `/api/v1/posicion/` | staff | — | 200 the owner payload, or the **reduced** `dependiente` payload (`caja`, `clientes`, `cierre_hoy` only — no ladder, no `posicion_real`, no `fiado_pendiente`, no `buckets`); 403 |
| POST | `/api/v1/caja/` | staff | `{kind, concept, amount}` | 201; 422; 403 |
| GET | `/api/v1/cierre/` | staff | — | 200 `{date, esperado, contado, desviacion}` (`dueño`); 200 `{esperado, contado, desviacion}` (`dependiente`); 403 |
| POST | `/api/v1/cierre/` | staff | `{date, contado}` — `esperado`/`desviacion` refused (rule 14) | 201; 422 `cierre_duplicado`, `campo_no_admitido`; 403 |
| GET | `/api/v1/catalogo/` | `dueño` | — | 200 `Producto[]`, `activo` only; 403 |
| GET / POST | `/api/v1/clientes/` | `dueño` | `{alias, phone?, credit_limit?}` — the server stamps `created_by_id` with the acting user | 200/201; 422; 403 |
| GET / PATCH | `/api/v1/clientes/{cliente_id}/` | `dueño` | `{credit_limit}` | 200; 422; 403; 404 |
| POST | `/api/v1/clientes/{cliente_id}/libreta/` | `dueño` | `{kind, amount}` - `kind` ∈ {`pago`} **only**: a `cargo` is written by the confirmation of a proposal, never directly. `amount` MUST NOT exceed the outstanding it retires — the excess is returned as change and never enters the book. A `pago` also writes its `ImputacionPago` rows, one per charge it retires | 201; 422 `pago_excede_deuda`; 403; 404 |
| POST | `/api/v1/clientes/{cliente_id}/suspension/anular/` | `dueño` | `{}` | 200; 403; 404 |
| GET \| POST | `/api/v1/propuestas/` | staff \* | the `POST` takes `{cliente_id, lineas[{producto_id, cantidad, precio_unitario?}], total?}` | the `GET` answers 200 the proposals that **wait for the client's answer** - `id`, `cliente_id`, `cliente`, `total`, `productos[]`, `fecha`, `preparada_por` and `puede_cancelar` - and the `POST` answers 201 `FiadoPropuesto` + `lineas`; 422 `lineas_descuadradas`, `producto_ajeno`; 403; 404 |
| GET | `/api/v1/propuestas/{propuesta_id}/pantalla/` | staff \* | — | 200 the screen: `lineas[]` with `producto`, `cantidad`, `precio_unitario`, `total`, plus `total`; 403; 404 |
| POST | `/api/v1/propuestas/{propuesta_id}/confirmar/` | staff \* | `{}` | 201 `Confirmacion(confirmado)` + the `cargo`; 422 `propuesta_ya_aceptada`, `lineas_descuadradas`, `limite_superado`, `antiguedad_superada`; 403; 404 — **the owner may record a confirmation on the shop's device, but the PERSON's answer is the one that carries the consent** |
| POST | `/api/v1/propuestas/{propuesta_id}/cancelar/` | staff \* | `{}` | 200; 422 `propuesta_ya_rechazada`; 403; 404 |
| GET | `/api/v1/pagos-propuestos/` | `dueño` | — | 200 `PagoPropuesto[]` pending; 403 |
| POST | `/api/v1/pagos-propuestos/{pago_id}/validar/` | `dueño` | `{}` | 201 the `pago`, whose `amount` is **exactly** the `PagoPropuesto.importe`, plus its `ImputacionPago` rows; 422 `pago_ya_resuelto`; 422 `pago_excede_deuda` — a proposed amount larger than the customer's outstanding is refused at validation; 403; 404 |
| POST | `/api/v1/pagos-propuestos/{pago_id}/rechazar/` | `dueño` | `{}` | 200; 422 `pago_ya_resuelto`; 403; 404 |
| GET / POST | `/api/v1/mostrador/buscar/` | staff | `{username}` — **the username alone**: a body carrying a password is refused with `campo_no_admitido` | 200 the trusted clients of THIS shop whose username matches — `[]` when there are none; 422 `campo_no_admitido`; 403 |
| POST | `/api/v1/cuenta/registro/` | public | `{username, password}` | 201; 422 `usuario_duplicado`, `usuario_requerido`, `contraseña_corta` |
| POST | `/api/v1/cuenta/login/` | public | `{username, password}` | 200 — the refusal is **byte-identical** for an unknown user and a wrong password; 422 `credenciales_invalidas` |
| POST | `/api/v1/cuenta/logout/` | person | `{}` | 200 |
| GET | `/api/v1/perfiles/` | person | — | 200 the client profile (one) and the business profiles (several) — **each business carries its `rol`, its `ultimo_acceso`, and, for the `dueño`, the two figures `clientes_con_fiado` and `por_cobrar`**; the `dependiente` of that business gets **neither figure** — the keys are absent, and the card says "Sin permiso" in their place |
| POST | `/api/v1/perfiles/cliente/` | person | `{}` | 201; 422 `perfil_ya_existe` |
| POST | `/api/v1/perfiles/tienda/` | person | `{nombre, direccion?, nif?}` | 201; 422 `nombre_requerido` |
| POST | `/api/v1/negocios/entrar/` | person session | `{perfil_tienda, usuario, clave}` | 200 with the selected role and shop scope; 401 `credenciales_invalidas`; 422 `negocio_sin_tienda` |
| POST | `/api/v1/negocios/salir/` | business session | `{}` | 200 with the **route the person goes to next** — `/<perfil_tienda_id>/login/`. **It closes the business, not the account**: the shop scope leaves the session and the person stays signed in |
| GET | `/api/v1/cuenta/vinculos/` | person | — | 200 the links — **a pending link shows the shop's name and nothing else** |
| POST | `/api/v1/cuenta/vinculos/aceptar/` | person | `{vinculo_id}` | 200; 422 `vinculo_no_pendiente`, `vinculo_requerido` |
| POST | `/api/v1/cuenta/vinculos/rechazar/` | person | `{vinculo_id}` | 200; 422 `vinculo_no_pendiente`, `vinculo_requerido` |
| GET | `/api/v1/cuenta/fiados/` | person | — | 200 the fiados with their state, and their lines while they wait |
| POST | `/api/v1/cuenta/fiados/aceptar/` | person | `{fiado_id}` — **nothing else**: the figure is the shop's | 200 the `cargo`; 422 `campo_no_admitido`, `propuesta_ya_aceptada`, `lineas_descuadradas`, `limite_superado`, `antiguedad_superada` |
| POST | `/api/v1/cuenta/fiados/rechazar/` | person | `{fiado_id, motivo?}` — the reason is free text and **may be empty** | 200; 422 `campo_no_admitido`, `propuesta_ya_rechazada` |
| GET | `/api/v1/cuenta/cargos/` | person | — | 200 the charges with their state — `pendiente`, `parcial` or `pagado` — **and each one's `desglose`**: the product, the quantity and the price of every line (CC-06) |
| POST | `/api/v1/cuenta/pagos/proponer/` | person | `{importe, referencia?, tienda_id?}` — **names no charge**: the FIFO decides which debt it retires | 201 `PagoPropuesto(pendiente)` — **writes no ledger row**; 422 `importe_no_positivo`, `tienda_requerida`; 403 |
| POST | `/api/v1/tienda/login/` | public | `{username, password}` | 200 — **three questions**: which shop, which role, which credentials; 422 `credenciales_invalidas` |
| GET / POST | `/api/v1/tienda/personal/` | `dueño` | `{username, email?, rol}` | 200/201 the staff; 422; 403 |
| DELETE | `/api/v1/tienda/personal/{user_id}/` | `dueño` | — | 200 — the membership is removed, the user and the rows it wrote stay; 403; 404 |
| POST | `/api/v1/tienda/personal/{miembro_id}/credenciales/` | `dueño` | `{usuario_negocio, clave_negocio}` | 200 with the rotated business credential; 422; 403; 404 |
| GET / POST | `/api/v1/tienda/vinculos/` | `dueño` | `{alias, credit_limit?}` | 200 the shop's links; 201 — the `POST` is the shop ASKING; 422 `cliente_no_existe`; 403 |
| GET | `/app/negocio/` | staff | - | 200 HTML + mount + CSRF token; 302 to login - **the business interface**: the panel of the business, and the header that carries the name and the address of the shop |
| GET | `/app/negocio/clientes/`, `/app/negocio/fiados/`, `/app/negocio/productos/`, `/app/negocio/dependientes/` | staff | - | 200 HTML + mount; 302 to login - **the five managers, each one a page of its own** |
| GET | `/api/v1/negocio/panel/` | staff | - | 200 the whole dashboard in ONE answer: the business, the first five rows of each of its four blocks, and the proposals that wait for the client's answer; 403 |
| GET / POST | `/api/v1/negocio/clientes/` | staff | `{usuario, telefono?, limite?}` - the `POST` is the `dueño`'s | 200 the clients - a removed client who still owes stays on the list; 201 - the `POST` is the shop ASKING and the link is born `pendiente`; 422 `cliente_no_existe`, `usuario_requerido`, `importe_no_positivo`; 403 |
| PATCH / DELETE | `/api/v1/negocio/clientes/{cliente_id}/` | `dueño` | `{telefono?, limite?}` - the alias is not editable, for it identifies the person | 200; 200 - the `DELETE` removes the LINK and the answer says whether she stays on the list; 422; 403; 404 |
| GET | `/api/v1/negocio/fiados/` | staff | - | 200 the shop's charges with their itemisation, their state and the date of their last payment; 403 |
| GET / POST | `/api/v1/negocio/productos/` | staff | `{nombre, precio, unidad}` - the `POST` is the `dueño`'s | 200 the catalogue, active or not; 201; 422 `producto_duplicado`, `nombre_requerido`, `importe_no_positivo`; 403 |
| PATCH / DELETE | `/api/v1/negocio/productos/{producto_id}/` | `dueño` | `{nombre?, precio?, unidad?}` | 200; 200 - the `DELETE` is a BAJA: the product leaves what the shop sells and stays in what was already sold; 422; 403; 404 |
| PATCH | `/api/v1/negocio/opciones/` | `dueño` | `{nombre?, direccion?}` | 200; 422 `nombre_requerido`; 403 |
| DELETE | `/api/v1/tienda/vinculos/{cliente_id}/` | `dueño` | — | 200 — the owner removes WITHOUT asking; 404 |

**The CSRF token of the SPA is a COOKIE, and the pages with a session hand it out.** The bundle's own HTML carries no token - the SPA reads the cookie and sends it as `X-CSRFToken` - so every page that carries a session (`/app/cuenta/`, `/app/negocios/`, `/<tienda_id>/login/`, `/app/posicion/`) asks Django for the cookie. The pages without a session do not: the person's login is CSRF-exempt, and the client's page has no session for CSRF to protect (ADR-4). **Without the cookie, the SPA cannot write anything** - the middleware refuses an unsafe request with no token, and a page that never asks for one never gets it.

**And the business scope is ONE business.** A session names one shop, one profile and one membership, and the three are written together: the sign-in that opens a business clears the keys of the previous one, so the sign-out answers with the business that was actually closed and not with the one the session used to name.

\* conditional. `POST /api/v1/existencias/` was gated by **Regla 6**, which the owner CUT on '2026-11-26': the route is gone and CP-07 is declared not-built. The four proposal routes were gated by **N5** — which on the current decision is open.

**The credential's routes are GONE.** There is no `cliente/` prefix any more: the person has an account, and her account is her only door. The `codigo` that opened a third audience was removed in the 10.6 — *a client without an account cannot have a fiado*, and without a fiado there is no debt to pay.

**The routes that are gone.** `POST /api/v1/cliente/confirmar/`, `POST /api/v1/cliente/disputar/` and `POST /api/v1/facilitar/{cargo_id}/` no longer exist. The client cannot reach a write, so the confirmation is a **staff** route over a proposal and the payment a staff route over a proposed payment.

**And the three the account rewrite added.** The person's account (`cuenta/…`), her links (`cuenta/vinculos/…`) and the counter's search (`mostrador/buscar/`) are the audience rewrite's own surface, and **the person's answer to a fiado** is one of them: `cuenta/fiados/aceptar/` writes the charge, and it is the ONLY route that does. The staff's `propuestas/{id}/confirmar/` still exists — the owner may record a confirmation on the shop's device — but the person's answer is the one that carries the consent.

**The client's statement still reads through the credential.** The `codigo` is not the counter's mechanism any more: the counter identifies by the username (§7.1), and the `codigo`'s only reader is the client's own statement, which is a third audience.

### 9.2 The serializer allowlist per audience

Six schema classes; DRF's `fields` is exhaustive, so "no alias in ANY JSON path" is a schema property, not a promise. They are **not** pairwise disjoint: the two staff position classes share `caja`, `clientes` and `cierre_hoy`, and the two close classes share `esperado`, `contado` and `desviacion` — the `dependiente` is a shop role, not an outsider, and CP-05 requires it to read the close. The client class shares harmless names with the staff ones too (`total`, `lineas[]`, `producto`, `cantidad`, `precio_unitario`), because the client is entitled to see the `desglose` of the charges it confirmed. The property that carries the leak guarantee is therefore about **data, not names**, and it is the one tested: **the client class declares none of the staff-only fields** — no `caja`, `fiado_pendiente`, `posicion_real`, `buckets`, `credit_limit`, `antiguedad_max_dias`, `suspended_reason`, `codigo` or `prefix` — and never carries another customer's data (CAC-10).

| Class | Declared | Absent |
|---|---|---|
| `PosicionDueñoSerializer` | `caja`, `fiado_pendiente`, `posicion_real`, `buckets`, `clientes[]`, `serie_caja[]`, `cierre_hoy` | — |
| `PosicionDependienteSerializer` | `caja`, `clientes` (a `SerializerMethodField` returning `[]` **without executing the customer query**), `cierre_hoy` | `fiado_pendiente`, `posicion_real`, `buckets`, `alias`, `credit_limit`, `antiguedad_max_dias`, `codigo`, `prefix` |
| `EstadoClienteSerializer` | `alias`, `total`, `cargos[]` - each: `id`, `fecha`, `amount`, `confirmado_en`, `pagado`, `saldo`, `lineas[]` - each line: `producto`, `cantidad`, `precio_unitario`, `total` | `credit_limit`, `caja`, `posicion_real`, `buckets`, `antiguedad_max_dias`, `suspended_reason`, `codigo`, `prefix`, any other customer's data, any pagination metadata |
| `PropuestaPantallaSerializer` | `total`, `lineas[]` — each: `producto`, `cantidad`, `precio_unitario`, `total` | `credit_limit`, `codigo`, `prefix`, the customer's ageing, any other proposal |
| `CierreDueñoSerializer` | `date`, `esperado`, `contado`, `desviacion` | — |
| `CierreDependienteSerializer` | `esperado`, `contado`, `desviacion` | `date` |

The **staff-only fields** — the nine the owner's own policy is made of — are `caja`, `fiado_pendiente`, `posicion_real`, `buckets`, `credit_limit`, `antiguedad_max_dias`, `suspended_reason`, `codigo` and `prefix`. **The client class declares none of them**; the other five staff classes declare some of them by design. **And the PERSON is the exception the owner decided on '2026-11-25': she sees TWO of them — `credit_limit` and `antiguedad_max_dias` — and only as her own per-shop figures on an accepted link.** The other seven never reach her, on any route of hers. `PropuestaPantallaSerializer` shares the client's `total`/`lineas[]` names on purpose: it shows one proposal's `desglose` at the counter, and the client is entitled to see the `desglose` of the charges it confirmed. This list is the **same nine** wherever it is enumerated — §7.2, §9.2's opening prose, §9.2's field list and the test of §15.2. §12.1 names the same property without repeating the list — so a reader or a test author never has to reconstruct it.

**The person's own account is not a serializer.** Her link rows are built by
`vinculo_para_la_persona` (`backend/tienda/services.py`), and the guarantee
is asserted on the **routes that run**
(`backend/tests/integration/test_cifras_de_la_persona.py`) — not on a
schema that no live route renders. The `EstadoClienteSerializer` row above
describes the retired credential surface, and it stays as it is: a
belt-and-braces guard for a surface that may come back.

**The itemisation is always present.** Every charge in the statement carries its `lineas[]`, because every charge in the statement is a confirmed charge with a mandatory `desglose` (IC-07, CC-06). There is no "unconfirmed-charge rule" any more: a charge without a confirmation does not exist, so it cannot appear and its lines cannot leak. `PropuestaPantallaSerializer` is a **staff** schema holding the `desglose` of the one proposal presented.

**`pagado` and `saldo` on each charge.** The statement says how much of each charge the client has already paid and how much of it is still owed. `pagado` is `Σ ImputacionPago.importe` over the imputations of that charge; `saldo` is `amount − pagado`. A charge of 15,00 € settled by 5,00 € reads `pagado: 5,00, saldo: 10,00` — the client sees "5/15" — and a charge of 8,00 € fully settled reads `pagado: 8,00, saldo: 0,00`. Both are **derived on read** and neither is stored: the imputations are the record, and these two figures are read from them. The client is entitled to see them — it is the client's own debt, and the whole point of the confirmation is that the client knows exactly what it owes and what it has paid.

### 9.3 Error codes

Every validation failure is **HTTP 422** with the fixed shape `{"codigo_error": "<code>", "detail": "<Spanish message>"}`. The vocabulary: `limite_superado` · `antiguedad_superada` · `importe_no_positivo` · `campo_no_admitido` · `tipo_desconocido` · `cierre_duplicado` · `lineas_descuadradas` · `cargo_ya_confirmado` · `propuesta_ya_aceptada` · `propuesta_ya_rechazada` · `pago_ya_resuelto` · `pago_excede_deuda` · `codigo_invalido` · `codigo_duplicado` · `cargo_ajeno` · `producto_ajeno`.

**The codes that are gone:** `disputa_abierta` and `importe_reclamado`. `cargo_ya_confirmado` survives as the DB-level twin of `propuesta_ya_aceptada` — the API contract names the proposal-level code (CC-01). `cargo_no_indicado` is gone with the client's ability to name a charge (ADR-27); `cargo_ajeno` survives, because the client still reads its own charges one at a time and must be refused on another's.

Every code is produced by a named rule of §3.2: `limite_superado` → rules 1–2 · `importe_no_positivo` → rules 15, 17 · `campo_no_admitido` → rules 4, 14 · `tipo_desconocido` → rules 16, 20 · `cierre_duplicado` → rule 9 · `lineas_descuadradas` → rules 3, 21 · `cargo_ya_confirmado` → rule 6 · `propuesta_ya_aceptada`/`propuesta_ya_rechazada` → rule 7 · `pago_ya_resuelto` → rule 18 · `pago_excede_deuda` → rule 19 · `codigo_duplicado` → rule 10 · `producto_ajeno` → rule 11 · `antiguedad_superada` → rule 1 · `cargo_ajeno` → §7.2's client scope · `codigo_invalido` → §5's credential resolution.

**The N5 decision removed one code.** `facilitador_invalido` guarded a `facilitado_por` that named a user outside the shop or outside the `dependiente` group. With `confirmado_por` the actor is the acting session itself — the server stamps it — so there is no value to validate and no code to refuse with.

**403 responses carry no request data:** a fixed `{"codigo_error": "permiso_insuficiente", "detail": "…"}` and nothing else.

## 10. The Pure Rules Module

`backend/tienda/domain/` imports **no Django, no DRF and no app module** — enforced by `backend/tests/unit/test_domain_is_orm_free.py`, which AST-parses every file in the package and fails on a forbidden import. Plain values in, plain values out: no ORM objects, no database, no request, and **no implicit clock** — the caller passes `at`. The service layer is the only place that converts UTC to shop-local calendar days.

**Types** (`domain/types.py`): `EntryKind` (`cargo`/`pago`), `Bucket` (`vigente`/`envejecido`/`viejo`/`cronico`), `SuspensionReason` (`limite_superado`/`antiguedad_superada`), `ConfirmState` (`sin_confirmar`/`confirmado`), `PropuestaEstado` (`pendiente`/`confirmado`/`cancelado`), `PagoPropuestoEstado` (`pendiente`/`validado`/`rechazado`), `StockQualifier` (`techo_no_conteo`), and the plain records `LedgerLine`, `CargoLine`, `PropuestaLine`, `CashLine`, `StockLine`, `Allocation`, `Imputacion`, `CustomerState`, `ConfirmacionRow`, `ChargeState`.

**`Imputacion`** is the plain record of one (payment, charge) pair: `pago_id`, `cargo_id` and `importe`. It mirrors the `ImputacionPago` row and is what `imputations_of` returns. **`ChargeState`** carries the derived view of a charge: its `saldo` — what is still owed on it — which is `cargo.amount − Σ Imputacion.importe` over the imputations of that charge, and it is **never stored**.

| Module | Function · signature | Guarantee |
|---|---|---|
| `allocation.py` | `allocate_payments(charges, payments) -> Allocation` | FIFO by `(occurred_at, id)`. **No residual is possible**: rule 19 refuses a `pago` larger than the debt it retires, so every cent is always placed. The `residual` field stays on the record and is always `0` — it is kept so a caller that reads it has one shape to read, not because a surplus is a legal state |
| `allocation.py` | `imputations_of(allocation, payment_id) -> tuple[Imputacion, ...]` | The rows to persist for one payment: one per charge the payment touched, in the order the allocation made them. **The grain is the charge**: a payment that retires 8,00 € of one charge, 7,00 € of a second and 5,00 € of a third produces three rows, and a charge of 15,00 € made of three `CargoLinea` rows produces **one** row of 5,00 € against the charge, not three rows against the lines |

| `ageing.py` | `bucket_of(age_days: int) -> Bucket` | `vigente` ≤ 7 d, `envejecido` 8–30, `viejo` 31–90, `cronico` > 90. Each unpaid charge is bucketed by **its own** age, and the four bucket totals **sum exactly to the outstanding** |
| `ageing.py` | `age_in_days(occurred_at, at) -> int` | The calendar-day difference; the values arrive shop-local |
| `evaluation.py` | `evaluate_customer(lines, *, credit_limit, at, suspension_age_days=30, override=False) -> CustomerState` | The derived state; `credit_limit=None` means «sin límite» and never fires `limite_superado`; `override=True` lifts the automatic suspension |
| `evaluation.py` | `antiguedad_max_dias(charges, payments, at) -> int` | The age of the oldest unpaid charge; drives the suspension and the ladder order |
| `position.py` | `real_position(caja, outstanding_total) -> Decimal` | `posicion_real = caja + Σ pending balances`, additive only |
| `position.py` | `outstanding(lines, at) -> Decimal` | `Σ cargos − Σ pagos` over `occurred_at ≤ at`. **The result is never negative**: rule 19 refuses a `pago` larger than the debt it retires, so there is no credit to hold and no `credit_a_favor` state. No third term: no `nota de crédito` exists |
| `position.py` | `cash_at(opening_cash, movements, pagos, at) -> Decimal` | `caja = inicial + Σ(entradas) − Σ(salidas) + Σ(pagos)` over `occurred_at ≤ at` |
| `charges.py` | `total_de_linea(cantidad, precio_unitario) -> Decimal` | `round(cantidad × precio_unitario, 2)` — the rounding rule the DB `CHECK` mirrors |
| `charges.py` | `precio_unitario_de(precio_catalogo, precio_solicitado) -> Decimal` | The override wins when present, otherwise the catalogue price |
| `charges.py` | `charge_amount_matches(lines, declared_amount) -> bool` | Whether the declared amount equals `Σ lineas.total` — the source of `lineas_descuadradas`. **An empty `lines` sequence never matches**: the `desglose` is mandatory (IC-07) |
| `charges.py` | `propuesta_amount_matches(lines, declared_total) -> bool` | The same rule for a `FiadoPropuesto`: the `total` must equal the sum of its `lineas`; no lines never matches |
| `confirmation.py` | `confirmacion_efectiva(rows) -> ConfirmacionRow \| None` | The latest row, or `None` |
| `confirmation.py` | `estado_cargo(rows) -> ChargeState` | `confirmado` when a confirmation row exists, otherwise `sin_confirmar`. **Two values only** — `en_disputa` is gone. A read-time projection only; never the guard for a write |
| `confirmation.py` | `propuesta_transicion_permitida(estado_actual, destino) -> str \| None` | `None` when allowed, otherwise the refusal `codigo_error`: `propuesta_ya_aceptada`, `propuesta_ya_rechazada`. The guard is the **stored proposal state**, not a projection of the ledger |
| `confirmation.py` | `confirmacion_requerida(charge_exists, confirmation_rows) -> bool` | Whether a charge may be written at all: a `cargo` requires its `Confirmacion` in the same transaction (rule 5) |
| `stock.py` | `existencias_registradas(movements) -> tuple[Decimal, StockQualifier]` | `Σ entradas − Σ salidas` and the qualifier `techo_no_conteo`; no rule is attached to it |
| `cash.py` | `desviacion_cierre(esperado, contado) -> Decimal` | `esperado − contado`, the value stored in the `DayClose` |
| `cash.py` | `caja_al_cierre(opening_cash, movements, pagos, at) -> Decimal` | The derived `caja` at the close instant — the value stored as `DayClose.esperado`. The same computation as `cash_at` with `at` = the close instant, so `esperado` cannot be client-supplied |

**The functions that are gone.** `transicion_permitida` (the old two-state transition table) and `escalado_sin_confirmar` (the 7-day flag on a charge that cannot exist) have no object and are removed. `allocate_payments` loses its `credit_notes` parameter, `outstanding` loses its third term, and `evaluate_customer` loses the dispute case.

**The guarantee.** Every rule above is a total function over plain values. A unit test may call any of them with a hand-computed fixture and no database at all — pytest-django raises `RuntimeError: Database access not allowed` for any ORM call in a test without the `django_db` marker, so the layer is DB-free **by construction**, not by convention.

## 11. The Three React Surfaces

One Vite bundle, one origin, three routes, two credential modes. No CORS, no second host, no second URL, no hard-coded figure, no charting library.

```
frontend/src/
├── main.tsx, router.tsx        the mount and the three routes
├── api/http.ts                 the ONLY place a URL is built; asserts a relative path
├── api/staff.ts                session + X-CSRFToken
├── surfaces/Posicion.tsx       /app/posicion
├── surfaces/Propuesta.tsx      /app/propuesta/{id}   the shop's screen
└── components/                 Ecuacion, Escalera, Cinta, Cierre, PropuestaForm,
                                Pantalla, ProponerPago, Acceso, Estado,
```

**The same-origin contract.** Every request uses a **relative path** (`/api/v1/…`); the single fetch helper rejects any absolute URL, so a second host cannot be introduced by accident. Staff requests send `credentials: 'same-origin'` and `X-CSRFToken` on every mutation; client requests send `credentials: 'omit'` — the client has no cookie to send, and sending one would blur the two scopes. No third-party script, no external font, no analytics: the client page carries a credential, so a strict CSP (`default-src 'self'`) is set on its mount. The API is served by the same deployable service, over HTTPS.

**`/app/posicion` — the owner board.** `Ecuacion`: `caja + fiado_pendiente = posicion_real` with the bucket breakdown. `Escalera`: the risk ladder, customers with `pendiente > 0`, sorted by `antiguedad_max_dias` **descending**, each row with `alias`, `pendiente`, `antiguedad_max_dias`, the derived state and the `suspended_reason`. `Cinta`: the four ageing ribbons. `Cierre`: `esperado`, `contado`, `desviacion` and the close form. `Credenciales`: issue or rotate a `codigo`, show the `prefix` and the rotation date, the plaintext only in the issuing response. Two more **board sections** (not components): *Propuestas* — prepare a proposal and watch the pending ones, served by `PropuestaForm` and the proposal routes — and *PagosPropuestos* — the client's proposed payments, to validate or reject, served by the payment-proposal routes. `Serie`: the 30-day `serie_caja` chart — **declared cut-line 1**, droppable without touching a capability. The board polls `/api/v1/posicion/` every 20 s; the poll doubles as the keep-alive.

**`/app/propuesta/{id}` — the shop's screen.** The third surface, and the place the confirmation is given. `Pantalla` shows the full `desglose`: product, quantity and `precio_unitario` for every line, plus the `total` — nothing else, no balance, no ageing, no other customer. The screen's two actions are `Confirmar` and `Cancelar`: they post to `/api/v1/propuestas/{propuesta_id}/confirmar/` and `…/cancelar/` respectively, and they are the two buttons of `Pantalla` rather than separate components. The client reads it from the counter; the client does **not** authenticate to it and holds no credential while doing so.

**`/app/cliente` — the client statement.** `Acceso`: one credential field, `autocomplete="off"`, React state only, cleared on navigation. `Estado`: the total owed, then one row per charge — date, amount, confirmation date, and its `desglose`. `ProponerPago`: an `importe` and a `referencia`; it proposes, and says plainly that the owner still records the payment. It names **no** charge: the proposal is an amount, not a debt, and the FIFO decides which charges the payment retires (ADR-27). The client's own statement shows the charges and their `saldo`, so it knows what it owes and how much of it to offer - but it does not choose. The client page does **not** poll — a poll would multiply the credential's exposure for no benefit.

## 12. Security Architecture

**Three independent layers.** A leak must fail all three; none relies on the others. (1) **View level** — `RoleRequired`/`IsDueño`/`EsCliente` on every view; a denied principal gets **403 with no partial data**; every queryset is scoped by `current_shop(request)` and every client queryset is built from the customer resolved from the credential. (2) **Serializer allowlist** — the client schema declares none of the staff-only fields, so "no alias in ANY JSON path" is a schema property, not a promise. (3) **Scope resolution** — two different helpers, and no view calls both, so a principal can never hold two scopes.

**Sessions and CSRF.** Django session + `SessionAuthentication` on the staff surface; every staff mutation carries `X-CSRFToken`, and a missing or invalid token is refused with 403 and creates no row. The client surface has no session, so there is nothing for CSRF to forge: `X-Codigo` is a non-simple header a cross-origin request cannot set, and no CORS policy grants it (§2 D3).

**Passwords and secrets.** Django's default `PBKDF2PasswordHasher` (`pbkdf2_sha256`, 1 000 000 iterations) is not overridden. `SECRET_KEY` and `DATABASE_URL` are environment-only; `DEBUG=False` in production; `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` come from the environment; every dependency is pinned to an exact version. The demo accounts are public by design.

### 12.1 Data-protection failure modes

| Failure mode | Control |
|---|---|
| Nested-aggregate leak | Allowlists that reach no related customer object; the client class declares none of the staff-only fields |
| Metadata leak — pagination counts, `total`, `next` | No pagination anywhere; bare JSON lists |
| Error-body echo | The 422 vocabulary is fixed; no submitted value is ever echoed |
| The silent query — clean payload, query still ran | The `dependiente` `clientes` field returns `[]` **without executing the customer query** |
| The hand-maintained contract | A test asserts the client field set declares none of the staff-only fields |
| The unvalidated `alias` | Validated and unique per shop; never in another customer's context |
| **A `codigo` leaking through a staff payload** | **A data-protection failure, not a cosmetic bug.** `codigo` is not a field of any staff schema; the owner sees the `prefix` only; the plaintext exists only in the issuing response. The whole-tree walk (R1, R2, R7) asserts it on every response |

### 12.2 The landmine list

1. Render's filesystem is ephemeral and its free Postgres expires after 30 days → the database vanishes mid-project → **PostgreSQL from day one (Neon)**.
2. A `collectstatic` misconfiguration gives a blank page, not an error → smoke check: the bundle URL returns 200.
3. The free tier sleeps after 15 minutes → a loading page during the defence → keep-alive under 10 minutes.
4. `ALLOWED_HOSTS` or `CSRF_TRUSTED_ORIGINS` missing → every POST returns 403 → both from the environment, set on the first deploy.
5. `seed_demo` not idempotent → duplicated data or a stale board → the seed runs in the build command, with an idempotency test.
6. A `dependiente` leaking a customer field → data-protection failure → the allowlist plus a whole-tree walk.
7. The integration suite on SQLite → `select_for_update`, partial unique indexes and `CHECK` semantics are not exercised → CI runs PostgreSQL.
8. **A `codigo` leaking through a staff payload → a data-protection failure, not a cosmetic bug** → it is not a serializer field; the whole-tree walk asserts it on every response of both staff audiences.
9. **The shared shop screen** → the client reads the owner's screen, in the shop, with the owner present. What is guaranteed: the screen carries **only** the one proposal's `desglose` and `total` — no balance, no ageing, no `credit_limit`, no other customer — and it is served by the staff session, so the client needs no credential to see it. What is **not** guaranteed: that the person at the counter is the customer the proposal names. That is a shop-floor protocol, stated here rather than implied away (§19, question 4).
10. **The `comprobante` (not implemented)** → if it lands without file storage, multipart upload, type and size validation, an attachment model and a retention rule, the shop accumulates personal data with no lifecycle. It stays cut until the extension declares all five (ADR-25).
11. **The two scopes bleeding into one request** → there is no route where a session and a `codigo` meet any more: the confirmation no longer needs the client's credential.
12. **A stored derived value creeping back** (`saldo`, `status`, `stock`, a confirmation state, a `sin_confirmar` charge) → the ORM-free AST test plus a test asserting the absence of every forbidden field name.
13. **A `CargoLinea` being detached or edited** → the model refuses updates and deletes, and no route exposes either.
14. **The throttle becoming an oracle** → unknown, revoked and throttled credentials return byte-identical payloads (§5.3 R8).
15. **A customer credit creeping back** → the temptation is to let a `pago` exceed the debt and hold the difference as a balance in the client's favour. That would resurrect a whole capability: a credit to age, to limit, to reconcile and to explain — a derived value stored in a place that forbids it. Rule 19 refuses the overpayment instead, and the excess leaves the counter as change (ADR-26).

## 13. Data Flow

### 13.1 The proposal and confirmation flow

```
dueño/dep.   Tienda            API (staff)                     DB
  | POST /api/v1/propuestas/ {cliente_id, lineas[]}            |
  |---------------------------------------------------------->|
  |                           | atomic: INSERT FiadoPropuesto(pendiente)
  |                           |        INSERT PropuestaLinea[]  -- no cargo, no debt
  |                           | GET .../pantalla/              |
  |                           |------------------------------>|
  |                           |  lineas[] + total              |
  |                           |<------------------------------|
  |                           | the person confirms (or refuses)
  |                           |  -- FROM HER OWN ACCOUNT:
  |                           |  POST /api/v1/cuenta/fiados/aceptar/ {fiado_id}
  |---------------------------------------------------------->|
  |                           | atomic: the proposal is 'pendiente'
  |                           |   else 422 propuesta_ya_aceptada;
  |                           |  the customer is not suspendido;
  |                           |  total == sum(lineas);
  |                           |  the body may carry nothing but 'fiado_id'
  |                           |  INSERT LedgerEntry(cargo) + CargoLinea[]
  |                           |  INSERT Confirmacion(confirmado, confirmado_en=now,
  |                           |     origen=<server-inferred>, confirmado_por_id=<acting user>)
  |                           |  UPDATE FiadoPropuesto(aceptado)
  |<----------------------------------------------------------|  -- NOW it is debt
```

The client's `codigo` is **not** involved: the client's bearer credential has no confirmation action, and the PERSON's account is what answers. The outstanding moves at the end of the same transaction, and the client's own statement - the one that reads through the credential - sees it only after the charge exists.

### 13.2 The rejection flow

```
persona          API (the person's own)              DB
  | she refuses                                            |
  | POST /api/v1/cuenta/fiados/rechazar/ {fiado_id, motivo?}|
  |---------------------------------------------------------->|
  |                           | atomic: the proposal is 'pendiente'
  |                           |  else 422 propuesta_ya_rechazada;
  |                           |  UPDATE FiadoPropuesto(rechazado)
  |                           |  UPDATE FiadoPropuesto(motivo_rechazo)
  |<----------------------------------------------------------|  -- no cargo, no debt
```

The outstanding never moved, because it never moved in the first place. **And the reason is HERS**: free text, and it may be empty - a refusal without an explanation is not an answer, and an empty explanation is still an answer.

### 13.3 The payment flow

```
Cliente            API (cliente)         API (dueño)          DB
 | POST .../pagos/proponer/ {importe, referencia}          |
 |---------------------------->|                              |
 |                             | atomic: INSERT PagoPropuesto(pendiente)
 |                             |   -- NO LedgerEntry, NO pago yet
 |<----------------------------| 201 {estado: pendiente}        |
 |                             | POST .../pagos-propuestos/{id}/validar/
 |                             |------------------------------>|
  |                             |                 atomic: the proposal is 'pendiente'
  |                             |                  else 422 pago_ya_resuelto;
  |                             |                  the amount <= the customer's outstanding
  |                             |                  else 422 pago_excede_deuda;
  |                             |                  INSERT LedgerEntry(pago,
  |                             |                    amount = PagoPropuesto.importe,
  |                             |                    customer = the proposal's customer)
  |                             |                  INSERT ImputacionPago[] -- one per charge
  |                             |                    the payment retires, FIFO, by charge
  |                             |                  UPDATE PagoPropuesto(validado,
  |                             |                    resolved_at=now, resolved_by_id=<acting user>)
  |                             |                   -- the outstanding drops by exactly that amount
  | GET .../estado/ -> the new total                            |
```

The `pago` is written by the owner, in the owner's session, after validating the client's proposal. Its `amount` is **exactly** the `PagoPropuesto.importe` the client proposed — never a recomputed or rounded figure — and it is charged to the proposal's own customer, so the payment can only retire that customer's debt. The client's proposal never becomes a `pago` on its own (PA-09, CC-07).

**The client does not choose the charge.** The proposal names an amount, not a charge: the imputations are decided by the FIFO rule over the customer's open charges, and they are recorded as `ImputacionPago` rows in the same transaction as the `pago`. A client who owes 8,00 € of bread, 7,00 € of soda and 15,00 € of biscuits, and proposes 20,00 €, produces three imputations — 8,00 €, 7,00 € and 5,00 € — and the client's charges read 8/8, 7/7 and 5/15.

### 13.4 The client reading the statement

```
Cliente            API (cliente)                              DB
 | GET /api/v1/cliente/estado/  X-Codigo                     |
 |---------------------------->|                              |
 |                             | resolver_credencial -> check_password -> 1 Customer
 |                             | the queryset is built from THAT customer only
 |                             | only CONFIRMED charges exist, so only they appear
 |                             | each with its lineas[]
 |<----------------------------| 200 {alias, total, cargos[]}
```

### 13.5 The flows that are gone

The dispute flow, the reconciliation flow and the client-confirmation flow are deleted. What replaces the dispute is the prevention in §13.1: the client sees the `desglose` before the charge exists, so there is nothing to disagree about afterwards.

## 14. File Changes

The repository holds no implementation yet — this change creates the whole application. Every path below is **created**; nothing is modified and nothing is deleted.

| Path | What |
|---|---|
| `requirements.txt`, `.gitignore`, `render.yaml` | Pinned dependencies; the ignores; the Render blueprint (build and run commands, env vars, `sync: false`) |
| `.github/workflows/ci.yml` | A `postgres:16` service running the unit and integration suites |
| `.github/workflows/keepalive.yml` | `curl -fsS "$PUBLIC_URL/health/"` every 8 minutes, plus `workflow_dispatch` |
| `backend/manage.py`, `backend/pytest.ini` | The entry point; the pytest configuration with the `unit`/`integration`/`e2e` markers |
| `backend/config/{settings,urls,wsgi}.py` | `INSTALLED_APPS`, `REST_FRAMEWORK` with the 422 handler, `STATIC_ROOT`, env-only secrets, `DEBUG=False`, the strict CSP; the mounts; the WSGI app |
| `backend/tienda/models.py`, `backend/tienda/migrations/0001_initial.py` | The sixteen entities of §3 - `FiadoPropuesto`, `PropuestaLinea`, `PagoPropuesto` and `ImputacionPago` among them; every `CHECK`, `UNIQUE` and partial index |
| `backend/tienda/domain/{types,position,allocation,ageing,evaluation,charges,confirmation,stock,cash}.py` | The pure rules of §10 — **no Django import anywhere in the package** |
| `backend/tienda/services.py` | The only ORM-touching layer: rows → plain values → `domain/` → writes inside `transaction.atomic()` |
| `backend/tienda/api/{exceptions,permissions,client_auth,throttle}.py` | The 422/403 handler; `RoleRequired`/`IsDueño`/`EsCliente`; `resolver_credencial`; the throttle ledger |
| `backend/tienda/api/serializers/{staff,cliente}.py` | The staff allowlists, the close allowlists, the proposal-screen schema and the client schema, which declares none of the staff-only fields |
| `backend/tienda/api/{views,urls}.py` | The routes of §9.1 and their URL map |
| `backend/tienda/management/commands/seed_demo.py` | The idempotent demo dataset of §18.2 |
| `backend/tests/unit/test_*.py` | `test_domain_is_orm_free` plus one file per pure rule, with no database |
| `backend/tests/integration/test_*.py` | The cash, ledger, catalogue, permissions, no-leak, client, proposal-screen, payment-proposal, constraints and seed suites |
| `backend/tests/e2e/test_public_url.py` | The deployed URL: HTTPS, `DEBUG=False`, login, the same-origin fetch, the seeded accounts |
| `frontend/{package.json,vite.config.ts,tsconfig.json,index.html}` | The Vite + React + TypeScript build; the output lands in `STATIC_ROOT` |
| `frontend/src/{main.tsx,router.tsx,api/{http,staff,cliente}.ts,surfaces/{Posicion,Propuesta,Cliente}.tsx,components/}` | The mount, the three routes, the three fetch layers, the three surfaces and the components `Ecuacion`, `Escalera`, `Cinta`, `Cierre`, `PropuestaForm`, `Pantalla`, `ProponerPago`, `Acceso`, `Estado`, `Credenciales` |

Package markers (`__init__.py`) are implied. `openspec/changes/tienda-barrio/` and `openspec/explorations/` are not touched, and nothing is written under `openspec/specs/`.

## 15. Testing Strategy

The specs declare three verification levels; the suite has one layer per level, and every one of the 48 requirements is covered by the layer its index declares.

| Level | Where | Database |
|---|---|---|
| `unit` | `backend/tests/unit/` — the pure functions of §10 | **none**, by construction |
| `integration` | `backend/tests/integration/` | **PostgreSQL 16** |
| `e2e` | `backend/tests/e2e/` | the deployed public URL |

**15.1 Unit.** The pure functions of §10 run against hand-computed fixtures with **no database at all**: pytest-django raises `RuntimeError: Database access not allowed` for any ORM call in a test without the `django_db` marker, so the DB-free property is enforced, not asserted. The bucket boundaries, the FIFO order, the partial payment, **the absence of an overpayment residual**, the derived suspension and its lifting, the `precio` override, the `lineas_descuadradas` decision, the proposal transition table, the one-state `estado_cargo` and the stock ceiling are checked here; `test_domain_is_orm_free.py` AST-parses every file of `domain/`.

**15.2 Integration.** The Django test client against **PostgreSQL**, never SQLite — landmine 7. It proves: the 422 payload and every `codigo_error`, with a refused write creating no row and no line; the 2×8 matrix, the credit-book 403, the 403 for a staff session on a client route and the scoped 404; a recursive JSON walk searching **every key and every value** of every response of every audience for a forbidden token (another customer's `alias`, the `codigo` plaintext, the `prefix`, `caja`, `posicion_real`; and for the **person's** own responses the seven that are never hers — `caja`, `fiado_pendiente`, `posicion_real`, `buckets`, `suspended_reason`, `codigo`, `prefix` — while `credit_limit` and `antiguedad_max_dias` are hers on an accepted link, by the owner's decision of '2026-11-25'); **the field-set assertion** — `test_the_client_schema_declares_no_staff_only_field`, which reads the `EstadoClienteSerializer`'s declared `fields` and fails if it names any of the nine staff-only fields (`caja`, `fiado_pendiente`, `posicion_real`, `buckets`, `credit_limit`, `antiguedad_max_dias`, `suspended_reason`, `codigo`, `prefix`) — **and the guarantee that now lives on the routes that run**: `test_cifras_de_la_persona.py` walks the person's own responses and asserts that the seven never reach her and that the two of hers are hers, per shop, on an accepted link; **the credential RED suite of §5.3, all nine** — `test_codigo_ausente_de_todo_arbol_staff` (R1, the plaintext and the `prefix` are absent from every JSON path of every owner and `dependiente` response), `test_codigo_ausente_de_todo_arbol_cliente` (R2, the plaintext is absent from every JSON path of every client response), `test_codigo_ausente_de_los_logs` (R3, `caplog` over a client request cycle holds no occurrence), `test_codigo_ausente_de_la_url` (R4, `path` and `get_full_path()` never contain the credential and a credential as a query parameter is refused), `test_codigo_ausente_del_cuerpo_de_error` (R5, a forced 422 and a forced 500 carry no part of the credential), `test_codigo_en_claro_no_se_persiste` (R6, no field of any model row holds the plaintext — the only row a client request can create is its own `PagoPropuesto`, whose `importe` and `referencia` are the client's own words), `test_dependiente_ve_cero_credenciales` (R7, every credit-book endpoint answers 403 and **every 200 staff response holds neither `codigo` nor `prefix`**), `test_throttle_no_es_oraculo` (R8, an unknown, a revoked and a throttled credential answer byte-identical payloads) and `test_credential_unicity` (R9, the credential is unique in the shop, one active credential exists per customer and a rotated value refuses the previous one); **plus** `test_cliente_no_crea_cookie`, which asserts the client surface sets no `Set-Cookie` on any response — the client holds no ambient authority; the real `CHECK`, `UNIQUE` and partial unique indexes raising, with the transaction rolling back and leaving no partial row; **the new invariants** — a proposal alone creates no charge and moves no outstanding; the confirmation creates the charge, the lines and the `Confirmacion` in one transaction; a second confirmation appends nothing and answers `propuesta_ya_aceptada`; a cancelled proposal never becomes a charge; a proposal with no lines is refused; a client request writes **no** `LedgerEntry`, `CargoLinea` or `Confirmacion`; a proposed payment writes no `pago`; the races — two concurrent confirmations append exactly **one** `Confirmacion` and one `cargo`; the scopes — a request with both a session and a `codigo` is refused by the client routes and ignored by the staff routes; and the seed, unchanged when run twice.

**15.3 End to end.** Against the **deployed public URL**: HTTPS; one service serving both the pages and the API; `DEBUG=False` and no debug information; the seeded `dueño@tienda.test` and `dependiente@tienda.test` both signing in and landing in their own capability set; the owner's board fetching `/api/v1/posicion/` on the same origin with no cross-origin request; the client page fetching the client API on the same origin; a 403 on the credit book for the `dependiente`; no alias and no `codigo` in any response; and the seeded figures matching.

**15.4 Ordering.** Tests are written **RED first**: the domain unit tests → the model constraints and partial indexes → the API contract → the leak walk → the concurrency tests → the e2e suite.

## 16. Requirement → Design Traceability Matrix

Every row of `requirement-index.md` appears exactly once. `C` marks a conditional requirement; the design element names the section, function, model or contract that satisfies it.

| ID | Requirement | | Design element |
|---|---|---|---|
| CP-01 | Cash movements are recorded and validated | | §3 `CashMovement`; §3.2 rule 12; §9.1 |
| CP-02 | `caja` is recorded cash movements | | §10 `cash_at` |
| CP-03 | `posicion_real` is additive | | §10 `real_position`; ADR-9 |
| CP-04 | The day close is the anchor of `caja` | | §3 `DayClose`; §3.2 rule 13; §10 `caja_al_cierre` |
| CP-05 | The day close is available to both shop roles | | §7 rows 1–2; §9.1 `GET /api/v1/cierre/`; §9.2 close serializers |
| CP-06 | The position rule is pure and ORM-free | | §10 `real_position`; ADR-3 |
| CP-07 | `existencias_registradas` is a ceiling, never a count | C | §2 D5; §10 `existencias_registradas` |
| PA-01 | `outstanding` is derived, never stored | | §10 `outstanding`; §3.1 not-stored; §3.2 rule 19 |
| PA-02 | Payments are allocated FIFO | | §10 `allocate_payments`, `imputations_of`; ADR-7; ADR-26; ADR-27 |
| PA-03 | Ageing buckets are derived per charge | | §10 `bucket_of`, `age_in_days` |
| PA-05 | The credit limit is an explicit state | | §3 `Customer.credit_limit` |
| PA-06 | Suspension is automatic and evaluated on read | | §10 `evaluate_customer`; §2 D1 |
| PA-07 | A suspended customer cannot receive a new charge | | §3.2 rules 1–2, 8; §9.3 |
| PA-08 | The owner can lift a suspension explicitly | | §3 `suspended_override_at`; §9.1 |
| PA-09 | A payment is recorded only by the owner | | §7 `pago` row; §8 (a proposal is a request); §13.3 |
| PA-10 | The ledger write API is validated | | §9.1; §9.3; §3.2 rules 4, 16, 17 |
| PA-11 | The credit rules are pure and ORM-free | | §10; ADR-3 |
| IC-01 | The ledger is append-only | | §3.1 immutability; §9.1 |
| IC-02 | The amount of a `cargo` equals its itemisation total | | §10 `charge_amount_matches`; §3.2 rule 3 |
| IC-03 | A charge exists only after the PERSON confirms it | | §1 idea 3; §6; ADR-19; §3.2 rule 5 |
| IC-04 | The effective confirmation state is derived | | §10 `estado_cargo`; ADR-18 |
| IC-05 | The `cargo` write API is validated | | §9.1; §9.3 |
| IC-06 | The charge rules are pure and ORM-free | | §10 `charges.py`; ADR-3 |
| IC-07 | A `cargo` carries `CargoLinea` rows | C | §3 `CargoLinea`; §3.2 rule 3; §10 |
| IC-08 | `precio_unitario` is a snapshot | C | §3 `CargoLinea`; §2 D8 |
| IC-09 | Charge lines are immutable with their charge | C | §3.1 immutability |
| CAC-01 | Two shop roles exist and are enforced on the server | | §7; ADR-5 |
| CAC-02 | The credit book is owner-only among the staff | | §7.1; §9.2 |
| CAC-03 | No staff session reaches the client surface or gains a client scope | | §8; §7.2 |
| CAC-04 | Sessions and CSRF protect every staff mutation | | §12; §9.1 |
| CAC-05 | The customer record minimises personal data | | §3 `Customer`; §3.1 not-stored |
| CAC-06 | The views consume the application's own API at the public URL | | §11 same-origin; §15.3 |
| CAC-07 | Production is locked and secrets stay out of the repository | | §12; §18.1 |
| CAC-08 | One account per shop role is seeded | | §18.2; §15.3 |
| CAC-09 | The `codigo` is a scoped, per-shop credential | C | §5; §2 D2–D4 |
| CAC-10 | The client payload carries nothing but that customer's own data | C | §9.2 `EstadoClienteSerializer`; §12.1 |
| PC-01 | The catalogue holds only the goods eligible for fiado | | §3 `Producto.activo` |
| PC-02 | `precio` is a default, not a constraint | | §2 D8; §10 `precio_unitario_de` |
| PC-03 | The catalogue is readable and seeded | | §3 `Producto`; §18.2 |
| CC-01 | A charge exists only once the client has confirmed it | C | §6; §9.1 `…/confirmar/`; §13.1; ADR-19, ADR-20 |
| CC-02 | The statement shows every confirmed charge of that client | C | §9.2 `EstadoClienteSerializer` (`pagado`, `saldo`); §13.4; ADR-27 |
| CC-03 | The prepared proposal is shown on the shop's screen | C | §11 `/app/propuesta/{id}`; §9.1 `…/pantalla/`; §9.2 `PropuestaPantallaSerializer` |
| CC-04 | The client may cancel a proposal | C | §6; §9.1 `…/cancelar/`; §13.2 |
| CC-05 | The client view consumes the application's own API | C | §11 same-origin; §15.3 |
| CC-06 | A confirmed charge shows its full itemisation | C | §9.2 `EstadoClienteSerializer` (`lineas[]`); §13.4 |
| CC-07 | The client may propose a payment and the owner records it | C | §7 propose/validate rows; §8; §13.3; §3 `PagoPropuesto`, `ImputacionPago`; ADR-27 |
| CF-01 | The `dependiente` prepares one proposal and records its confirmation | C | §2 D6; §7 proposal rows; §6; §13.1 |
| CF-02 | The actor is recorded and holds no client scope | C | §3 `confirmado_por_id`; §8; §13.1 |

**Coverage: 48 of 48.** 15 rows carry the `C` marker, matching the index.

## 17. Threat Matrix

The reference matrix covers shell, subprocess, VCS/PR automation and executable-file classification. This change introduces none of those, so every reference row is an explicit N/A. The boundary it *does* introduce — HTTP routing carrying a bearer credential, and a screen the client reads without a credential — is stated in its place, with the same discipline.

| Reference boundary | Applicability | Reason |
|---|---|---|
| Documentation-like paths | **N/A** | No file, documentation or executable classification exists. `Producto.nombre` is a display string in a table; it is never resolved as a path, never fetched and never executed. |
| Git repository selection | **N/A** | The application invokes no git command and selects no repository; the deploy pipeline is a fixed Render build command. |
| Commit state | **N/A** | No commit, staging or index operation is performed by the application. |
| Push state | **N/A** | The application performs no push; the platform triggers the deployment, not the code. |
| PR commands | **N/A** | The application composes no PR arguments and opens no pull request. |

| Boundary | Expected safe behaviour | Expected failure behaviour | Planned RED tests |
|---|---|---|---|
| The client routes | The scope comes from `X-Codigo` alone; the queryset is built from the resolved customer; the response is built by the client allowlist; **no client route writes to the credit book**. | A missing, unknown, revoked or throttled credential → 422 `codigo_invalido` with no customer data and an identical body in all three cases. | R2, R8, `test_scopes_no_se_mezclan`, `test_cliente_no_escribe_en_la_libreta` |
| The staff routes | The scope comes from the session; `current_shop(request)` filters every queryset. | No session → 403; a `codigo` presented to a staff route is ignored; a customer id outside the shop → a scoped 404. | `test_staff_scope_ignores_codigo`, `test_credit_book_403` |
| A staff session reaching a client route | Refused before any customer data is read. | 403, and the session carries no customer scope. | `test_staff_session_reaches_no_client_endpoint` |
| The shop's screen | The acting scope is the staff session; the payload holds only the one proposal's `desglose` and `total`; the client needs no credential to read it. | A proposal of another shop → 404; a `dependiente` requesting a proposal it did not prepare → 403; a client session → 403. | `test_pantalla_solo_la_propuesta`, `test_pantalla_no_filtra_la_libreta` |
| The proposed payment | A `PagoPropuesto` writes no ledger row; only the owner's validation creates the `pago` and its `ImputacionPago` rows. The proposal names no charge — the FIFO decides. | A proposed amount larger than the customer's outstanding → 422 `pago_excede_deuda`; a double validation → 422 `pago_ya_resuelto` and no second `pago`; imputations that do not add up to the payment → 422 `lineas_descuadradas` and no row written | `test_propuesta_de_pago_no_escribe`, `test_pago_solo_del_dueño`, `test_las_imputaciones_cuadran_con_el_pago` |
| The credential in transit | Header-only; never a URL, a cookie or a body field. | A credential presented any other way is refused; a client response sets no `Set-Cookie`. | R4, `test_cliente_no_crea_cookie` |

## 18. Migration / Rollout

**No migration and no data migration.** The repository contains no application and no database: every table, model and route is created by this change. `migrate` runs the initial migration on an empty database and `seed_demo` populates the demo shop.

### 18.1 The deployment spine (carried from the inherited design)

    GitHub (public) --push--> Render Web Service (free, managed TLS)
       build: pip install -r requirements.txt && npm --prefix frontend ci && npm --prefix frontend run build
              python backend/manage.py collectstatic --noinput && python backend/manage.py migrate --noinput && python backend/manage.py seed_demo
       run:   gunicorn config.wsgi:application --chdir backend --workers 1 --threads 2
       -->   Neon PostgreSQL (free, permanent)   [DATABASE_URL]
    frontend/dist --> STATIC_ROOT --> WhiteNoise --> SAME ORIGIN

- **Neon, not Render's Postgres:** Render's free PostgreSQL expires 30 days after creation; Neon free is permanent — a hard requirement.
- **Env vars:** `DATABASE_URL` (Neon, `sync: false`, mandatory in production), `SECRET_KEY` (generated), `DEBUG=False`, `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` (comma separated, the latter **with scheme**), `PYTHON_VERSION`, `NODE_VERSION`. **No new environment variable is introduced.**
- **Availability:** `.github/workflows/keepalive.yml` curls `$PUBLIC_URL/health/` every 8 minutes, under the 10-minute requirement. `/health/` touches **no database**, so a ping never exhausts the pool.

### 18.2 The seed plan extension

`seed_demo` keeps its idempotency contract — one `transaction.atomic()`; users through `get_or_create(username=…)`; the dataset hanging off one `Shop` flagged `is_demo=True`, which the seed deletes and recreates. That deletion is the **only** deletion in the codebase, confined to `is_demo=True`. The extension adds: the catalogue (~30 `Producto` rows, including the seeded product at **1,20 €**, re-runnable without duplicating a row); `CargoLinea` rows with `precio_unitario` snapshots; one `codigo` per seeded customer (hashed, one active each); **one confirmed charge** with its `Confirmacion(confirmado)` and its lines; **one prepared proposal** (`pendiente`) so the shop's screen is demonstrable and the outstanding shows nothing for it; **one cancelled proposal**; and one client with a `codigo`. The facilitation case is seeded only if N5 is confirmed — **and N5 is confirmed**: the seed creates one proposal prepared by the `dependiente`, so the counter's own flow is demonstrable. **Every seeded `pago` is smaller than the debt it retires**, so the seeded dataset obeys rule 19 and no customer holds a credit — the seed is a legal book, not an example of one.

### 18.3 Rollout order

1. The data model and its constraints, with the initial migration.
2. The domain module and its unit tests.
3. The staff surface: shop roles, cash, the ledger, the catalogue.
4. The proposal, the shop's screen and the confirmation.
5. The client credential and the client surface.
6. The proposed payment.
7. The e2e suite against the deployed URL.
8. The N5 decision: the `dependiente` operates the counter.

Each step is independently deployable. **No feature flag is needed:** the conditional capabilities are absent from the code until their evidence gate closes, so their absence is the flag.

### 18.4 Rollback

Rollback is a redeployment of the previous image. Because the ledger rows — `LedgerEntry`, `CargoLinea`, `Confirmacion`, `PropuestaLinea` — are append-only and never edited, a rollback cannot corrupt a record; and because there are no pre-existing tables, the schema is forward-only with no destructive migration to reverse. `seed_demo` re-seeds the demo shop on the next build.

## 19. Questions, and How They Stand

None of these blocks the design. **The validation round with shop owners is CLOSED** — the owner closed it on '2026-11-25' as not necessary — so the questions below are not waiting for it. Each one now names **who** owns it and **what** was decided.

**The four Regla gates are decided.** `proposal.md` takes them as **design decisions under a declared hypothesis**: the confirmation is built (Regla 4), the catalogue and `CargoLinea` are built (Regla 5), `existencias_registradas` is included as an optional ceiling (Regla 6), and the conditional facilitation is **not** added (N5) — that is the proposal's baseline, and the owner overrode it afterwards, as the next paragraph says. The cut mechanism stays **documented** — it is the answer to "what would this look like without the client surface" — and it will not be triggered, because no gate will be contradicted by field evidence.

**N5 was opened by the owner, and it stays under the hypothesis.** The owner has decided that the `dependiente` prepares, confirms and collects: the gate is open, the `dependiente` reaches the four proposal routes and reads the credit book through the reduced schema. `knowledge_basis` stays `design-hypothesis`, and **nothing is waiting for the round** — the decision is the owner's, and it does not pretend to be field evidence. What the decision changes is the capability, not the base: Regla 4, Regla 5 and Regla 6 keep the base they had, and the cut mechanism above stays documented for all four.

**The account rewrite was decided by the owner too, and it stays under the hypothesis.** The person creates her own account and owns her credentials; a person can hold debt in several shops; the shop asks and she accepts; and the `dependiente` gets a user from the shop, besides any personal account of his own. `knowledge_basis` stays `design-hypothesis`. What the decision changes is the **shape of the model** — the `Customer` loses its `shop_id` and the `CustomerCodigo` goes — and the rewrite is delivered as **five slices** so that every one of them leaves the system green.

**What the closed round leaves unmeasured.** The owner's rule that a client without an account cannot have a fiado is not tested against real shops. If a shop grants credit to customers who have no account, that rule breaks their day — and with the round closed, nothing will ever say so. This is recorded, not argued: the decision is the owner's and it stands.

| # | Question | What settles it |
|---|---|---|
| 1 | Does the confirmation survive? **DECIDED: it does.** The gates are decided under hypothesis: Regla 4 builds the client surface, Regla 5 builds the catalogue and `CargoLinea`, Regla 6 keeps `existencias_registradas` as an optional ceiling, and N5 — **opened by the owner** — lets the `dependiente` prepare, confirm and collect. | **The owner's decision, and the scope stays.** The round is closed, so the cut is documented and will not be triggered. If Regla 4 were ever emptied by some future evidence, the scope becomes `fiado desglosado`: §5, §7.2, §9.1's client routes, §11 client statement, §13.4 and the **10 Regla-4 requirements** (CAC-09, CAC-10, CC-01, CC-02, CC-03, CC-04, CC-05, CC-07, CF-01, CF-02) are cut with it. If Regla 5 empties, `Producto` and `CargoLinea` leave the data model, the `specs/product-catalogue/` directory is deleted in full and the **4 Regla-5 requirements** (CC-06, IC-07, IC-08, IC-09) are cut with it — and the `desglose` becomes a single amount. If Regla 6 empties, `StockMovement` and `existencias_registradas` leave the data model with CP-07 — and because `StockMovement` → `Producto` is a PROTECT foreign key, **Regla 6 cannot be cut while Regla 5 survives**. |
| 2 | Is the counter's flow workable? **ANSWERED: it is, as delivered.** | **ANSWERED by the delivered slices (10.5 and 10.6).** The flow is: the person identifies by her username, the shop prepares the figure, and she accepts **or refuses** it from her own account. The screen is one route and one component; if the shop prefers a paper slip, the confirmation route stays the same and the UI changes. |
| 3 | Should the client be able to cancel the proposal themselves? **ANSWERED: she does** — `cuenta/fiados/rechazar/` writes the instant and her reason. | **ANSWERED by the 10.6.** She does cancel from her own account: `cuenta/fiados/rechazar/` writes the instant and **her reason**, and the proposal becomes `rechazado`. What the question above said — that she holds no write scope — was true of the credential client, and the credential is retired; the person is a different principal with her own account. |
| 4 | The counter's human step: the server cannot verify that the person at the counter is the customer the proposal names. | The shop-floor protocol (§12.2, landmine 9) plus rotation. A stronger guarantee would need the client to scan the slip, which is out of scope. |
| 5 | Is rotation an acceptable substitute for re-printing a slip? **MOOT: there is no slip.** | **MOOT.** The credential is gone: the 10.6 retired it, and there is no slip to re-issue and no prefix to re-issue it with. |
| 6 | Is the `prefix` worth its 30 bits of residual exposure? **MOOT: the prefix died with the credential.** | **MOOT.** The prefix died with the credential, and the throttle went with it. |
| 7 | Should the client ever see their own `credit_limit`? **ANSWERED: yes — her own, per shop.** | **ANSWERED by the OWNER on '2026-11-25': the implementation wins.** The person sees her own `credit_limit` and her own `antiguedad_max_dias` on an accepted link, per shop, and nowhere else; the other seven staff-only figures never reach her. D11, ADR-24 and the §7.2 and §9.2 lists were amended to say so, and the guarantee now runs on the routes that run. The round would never have answered it: it is the owner's view of a commercial figure shown to a debtor, not a shop owner's account of the practice. |
| 8 | When does the `comprobante` land? It is a declared extension, not built (§2 D10, ADR-25). | The owner's need to see a receipt image before validating a payment. When it lands, it must declare file storage, multipart upload, type and size validation, an attachment model and a retention rule (§12.2, landmine 10). |
| 9 | Is the 30-day `serie_caja` chart wanted? Declared cut-line 1 (§11 owner board). | The owner's preference for the chart against the risk ladder. Dropping it removes a React element and no capability. |
