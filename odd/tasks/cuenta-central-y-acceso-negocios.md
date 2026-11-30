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

## Tasks

- T1 — S1-S2 — inline — map existing auth/session contracts, choose additive data model, and document compatibility — complete — migration/model/API tests green; commit: pending
- T2 — S1-S2 — inline — implement central/business authentication and session boundaries — complete — central-session business entry endpoint, membership credentials, migration compatibility, route contract, and tests; commit: d4a3307
- T3 — S1-S3 — inline — implement account-selection and business-login UI using the UX reference — complete — central selector, business credential forms, responsive account/dashboard/counter/proposal styling, and credential rotation UI implemented; commit: pending
- T4 — S1-S3 — inline — run focused checks, full suite, and update user-facing documentation — complete — 579 tests passed, 12 skipped, frontend build passed, route design updated; commit: pending

## Log

L1: "quiero cambiar también el flujo para crear una cuenta personal central que permita entrar a varias cuentas de negocio"

L2: "las credenciales de cada negocio separadp de la cuenta personal"

L3b: User clarification: "Propietaria y dependientes" — the business-entry flow applies to both roles; each business member keeps role-specific permissions and independent business credentials.

L3c: User decision: "Añadir y migrar gradualmente (Recommended)" — the new central flow becomes the primary interface while the existing `/login/` business login remains available temporarily for compatibility and migration.

L3: Existing evidence: `PerfilCliente` is one per Django user and `PerfilTienda` already supports several businesses per user. Current `/login/` authenticates staff directly and writes one `shop_id` into the session; `/api/v1/cuenta/login/` authenticates the person separately and explicitly has no `shop_id`. `MiembroDeTienda` currently models staff membership with a Django user and role, so the migration must preserve `dueño`/`dependiente` permissions and avoid silently conflating personal and business credentials.

L4: Route declaration: inline, because this is one coherent authentication behavior and no independent writer unit has been authorized or required. High-risk item 2 applies: authentication, authorization, and session boundaries.

L5: Verification evidence: the complete backend test suite passed with 579 tests and 12 intentional skips; `npm --prefix frontend run build` passed after the final visual pass; `git diff --check` reported no whitespace errors.
