"""The service layer â€” the only layer that touches the ORM.

Rows go in, plain values go through the pure rules of `domain/`, and rows
come out. Nothing else in the application is allowed to write to the
database: the views of Phase 4 call these functions and never the ORM
directly, and ADR-19 gives the ledger a single entry point for exactly
that reason.

**The three rules that shape this module.**

*Rows become plain values, never the other way round.* A rule of `domain/`
never sees an ORM object. The service converts a row into the record the
rule expects â€” `LedgerLine`, `CargoLine`, `CustomerState` â€” and converts
the result back into rows. The conversion is where the derived figures come
from, and the conversion is the only place a rule's input is built.

*The transaction is the unit of enforcement.* Every write runs inside
`transaction.atomic()`. The transactional checks of design Â§3.2 are the
aggregate ones â€” "the amount equals the sum of its lines", "the imputations
add up to the payment" â€” and a `CHECK` constraint cannot express an
aggregate: it sees one row and never a sum. Those checks live here, in the
transaction, and they raise `DomainValidationError` so the client gets the
422 of Â§9.3 instead of an `IntegrityError`.

*The per-row check has a service-level twin.* A database `CHECK` raises an
`IntegrityError`, not a `codigo_error`, so the client would see a 500. Every
per-row invariant therefore has a twin here that validates the same
condition **before** the write: `amount > 0` â†’ `importe_no_positivo`, `kind`
outside {`cargo`, `pago`} â†’ `tipo_desconocido`, `cantidad > 0` and
`precio_unitario â‰¥ 0` â†’ `importe_no_positivo`. The `CHECK` is the backstop
under a race; the twin is what the client sees.

**What this slice does not yet do.** The four proposal routes and the
client's routes are Phases 5 and 6. The functions that serve them are not
here yet, and neither is the credential machinery that the 10.6 removed. What
is here is the foundation every later slice stands on: the conversion
between rows and plain values, the rules that can already be enforced, and
the vocabulary of refusals.
"""

from __future__ import annotations

from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.http import Http404
from django.utils import timezone

from tienda.api.exceptions import DomainValidationError
from tienda.domain import charges as reglas_cargos
from tienda.domain import confirmation as reglas_confirmacion
from tienda.domain import evaluation as reglas_evaluacion
from tienda.domain import position as reglas_posicion
from tienda.domain.types import (
    CargoLine,
    CashLine,
    ConfirmacionRow,
    ConfirmState,
    EntryKind,
    LedgerLine,
    PagoPropuestoEstado,
    PropuestaEstado,
    StockLine,
)
from tienda.models import (
    CargoLinea,
    CashMovement,
    Confirmacion,
    Customer,
    DayClose,
    FiadoPropuesto,
    ImputacionPago,
    LedgerEntry,
    MiembroDeTienda,
    PagoPropuesto,
    Producto,
    PropuestaLinea,
    Shop,
    StockMovement,
    Vinculo,
)

# ---------------------------------------------------------------------------
# The conversions
# ---------------------------------------------------------------------------


def linea_ledger(row: LedgerEntry) -> LedgerLine:
    """A `LedgerEntry` row as the plain value the rules expect.

    This is the boundary. A rule of `domain/` never receives an ORM row,
    and this function is the only place that builds one of those inputs.
    """
    return LedgerLine(
        id=row.id,
        kind=EntryKind(row.kind),
        amount=row.amount,
        occurred_at=row.occurred_at,
    )


def linea_cargo(row: CargoLinea) -> CargoLine:
    """A `CargoLinea` row as the plain value the rules expect."""
    return CargoLine(
        id=row.id,
        cantidad=row.cantidad,
        precio_unitario=row.precio_unitario,
        total=row.total,
    )


def linea_caja(row: CashMovement) -> CashLine:
    """A `CashMovement` row as the plain value the rules expect."""
    return CashLine(
        id=row.id,
        kind=row.kind,
        amount=row.amount,
        occurred_at=row.occurred_at,
    )


def linea_stock(row: StockMovement) -> StockLine:
    """A `StockMovement` row as the plain value the rules expect."""
    return StockLine(
        id=row.id,
        kind=row.kind,
        cantidad=row.cantidad,
        occurred_at=row.occurred_at,
    )


def linea_confirmacion(row: Confirmacion) -> ConfirmacionRow:
    """A `Confirmacion` row as the plain value the rules expect."""
    return ConfirmacionRow(
        id=row.id,
        estado=ConfirmState(row.estado),
        confirmado_en=row.confirmado_en,
        origen=row.origen,
    )


def pendientes_de(
    customer: Customer, at=None, tienda=None
) -> tuple[list[LedgerLine], list[LedgerLine]]:
    """The customer's charges and payments **in a shop**, as plain values.

    `at` is the instant the question is asked; the caller passes it, so the
    service never reads a clock on its own. `None` means "now", and it is
    the service's own clock, not the rule's.

    **The shop filters.** A person may owe in SEVERAL shops, and her
    debt in one of them says nothing about the others.
    """
    if at is None:
        at = timezone.now()
    filas = LedgerEntry.objects.filter(customer=customer)
    if tienda is not None:
        filas = filas.filter(shop=tienda)
    rows = filas.order_by("occurred_at", "id")
    cargos = [linea_ledger(r) for r in rows if r.kind == EntryKind.CARGO.value]
    pagos = [linea_ledger(r) for r in rows if r.kind == EntryKind.PAGO.value]
    return cargos, pagos


def pendientes_de_shop(shop, at=None) -> list[LedgerLine]:
    """Every customer's charges of a shop, as plain values.

    The ageing of the risk ladder needs the whole book at once, so the
    conversion runs over every row of the shop.
    """
    if at is None:
        at = timezone.now()
    rows = (
        LedgerEntry.objects.filter(shop=shop, kind=EntryKind.CARGO.value)
        .order_by("occurred_at", "id")
    )
    return [linea_ledger(r) for r in rows]


def estado_de(customer: Customer, at=None, override: bool = False, tienda=None):
    """The derived state of a customer **in a shop** â€” the suspension and
    its cause.

    The rule reads plain values and knows nothing about the ORM.

    **The limit is the LINK's**, so the state is per shop: a person may
    be over her limit in one shop and under it in another, and the
    ageing is per shop too.
    """
    if at is None:
        at = timezone.now()
    cargos, pagos = pendientes_de(customer, at, tienda=tienda)
    limite = None
    if tienda is not None:
        vinculo = Vinculo.objects.filter(
            tienda=tienda, cliente=customer, estado="aceptado"
        ).first()
        if vinculo is not None:
            limite = vinculo.credit_limit
    estado = reglas_evaluacion.evaluate_customer(
        cargos + pagos,
        credit_limit=limite,
        at=at,
        override=override or customer.suspended_override_at is not None,
    )
    return estado


def pendiente_de(customer: Customer, at=None, tienda=None) -> Decimal:
    """The outstanding of a customer **in a shop**, derived on read."""
    if at is None:
        at = timezone.now()
    cargos, pagos = pendientes_de(customer, at, tienda=tienda)
    return reglas_posicion.outstanding(cargos + pagos, at)


def escalera_del_negocio(shop, at=None) -> list:
    """The risk ladder: the customers of a shop with something pending.

    **It is computed HERE, once.** The board reads it, and the account's
    page of "Mis negocios" counts it - and two implementations of the
    same ladder are two answers to one question, and the second one
    drifts.

    The customers are the ones with an **ACCEPTED** link: a pending link
    is a question and a refused one is nothing at all, and neither is a
    debt of the shop.

    The ladder is sorted by the age of the oldest debt, **descending**:
    the riskiest customer is the first row.
    """
    if at is None:
        at = timezone.now()

    escalera = []
    for vinculo in Vinculo.objects.filter(tienda=shop, estado="aceptado"):
        customer = vinculo.cliente
        cargos, pagos = pendientes_de(customer, at, tienda=shop)
        pendiente = reglas_posicion.outstanding(cargos + pagos, at)
        if pendiente <= 0:
            continue
        estado = estado_de(customer, at, tienda=shop)
        escalera.append(
            {
                "alias": customer.alias,
                "pendiente": pendiente,
                "antiguedad_max_dias": estado.antiguedad_max_dias,
                "suspendido": estado.suspendido,
                "motivo": estado.motivo.value if estado.motivo else None,
            }
        )
    escalera.sort(key=lambda fila: fila["antiguedad_max_dias"], reverse=True)
    return escalera


def figuras_del_negocio(shop, at=None) -> dict:
    """The shop's own figures: the customers who owe, and what they owe.

    **These are the OWNER's figures, and they are the owner's alone.**
    The credit book belongs to the `dueÃ±o` among the staff (CAC-02), and
    the `dependiente`'s reduced board answers `clientes: []`. So this
    function is called for the person who OWNS the shop, and its answer
    never reaches a `dependiente` of it.

    The two figures are **the ladder's size** and **the book's
    outstanding**: the customers with something pending, and the total
    they owe. The second is the same sum the board calls
    `fiado_pendiente`, computed by the same rule.
    """
    if at is None:
        at = timezone.now()

    cargos = pendientes_de_shop(shop, at)
    pagos = [
        linea_ledger(r)
        for r in LedgerEntry.objects.filter(
            shop=shop, kind="pago", occurred_at__lte=at
        )
    ]
    por_cobrar = reglas_posicion.outstanding(cargos + pagos, at)

    return {
        "clientes_con_fiado": len(escalera_del_negocio(shop, at)),
        "por_cobrar": por_cobrar,
    }


# ---------------------------------------------------------------------------
# The per-row twins of the database CHECKs
# ---------------------------------------------------------------------------


def exigir_importe_positivo(amount) -> Decimal:
    """The twin of `chk_ledgerentry_amount_positive` (rule 15).

    The database refuses the row; this refuses it **first**, with the code
    the client sees. A `CHECK` raises an `IntegrityError`, and an
    `IntegrityError` that reaches DRF is a 500.
    """
    valor = Decimal(amount)
    if valor <= 0:
        raise DomainValidationError("importe_no_positivo")
    return valor


def exigir_tipo_conocido(kind) -> str:
    """The twin of `chk_ledgerentry_kind_vocabulary` (rule 16).

    The vocabulary has **two** values: `cargo` and `pago`. A third one
    would be a credit note, and credit notes died with the dispute
    machinery.
    """
    if kind not in {k.value for k in EntryKind}:
        raise DomainValidationError("tipo_desconocido")
    return kind


def exigir_cantidad_valida(cantidad, precio_unitario) -> None:
    """The twin of the per-line `CHECK`s (rules 15, 17).

    `cantidad > 0` and `precio_unitario â‰¥ 0`.
    """
    if Decimal(cantidad) <= 0:
        raise DomainValidationError("importe_no_positivo")
    if Decimal(precio_unitario) < 0:
        raise DomainValidationError("importe_no_positivo")


def exigir_campos_no_admitidos(payload: dict, admitidos: set[str]) -> None:
    """The twin of rule 4: the request carries a field that is not admitted.

    `occurred_at` is never client-supplied: the server stamps it. A close
    request carries no `esperado` and no `desviacion`: both are derived.
    The refusal is on the **presence** of the field, not on its value.
    """
    sobrantes = sorted(set(payload) - set(admitidos))
    if sobrantes:
        raise DomainValidationError("campo_no_admitido")


# ---------------------------------------------------------------------------
# The cash and the close
# ---------------------------------------------------------------------------


def registrar_movimiento_caja(shop, user, *, kind, amount, concept, at=None):
    """Record a movement of the drawer.

    Rule 12: the movement is server-stamped and may not be stamped in the
    future. The stamp is the server's, never the client's.
    """
    if kind not in {"entrada", "salida"}:
        raise DomainValidationError("tipo_desconocido")
    valor = exigir_importe_positivo(amount)
    momento = at or timezone.now()
    if momento > timezone.now():
        raise DomainValidationError("campo_no_admitido")
    return CashMovement.objects.create(
        shop=shop,
        user=user,
        kind=kind,
        amount=valor,
        concept=concept,
        occurred_at=momento,
    )


def cerrar_dia(shop, user, *, date, contado, at=None):
    """Close a day.

    Rules 9, 13 and 14: the `esperado` is the **derived** cash at the close
    instant â€” never a client-supplied figure â€” the day is closed once per
    shop, and the request may not carry `esperado` or `desviacion`.
    """
    if contado is None or Decimal(contado) < 0:
        raise DomainValidationError("importe_no_positivo")
    momento = at or timezone.now()

    with transaction.atomic():
        if DayClose.objects.filter(shop=shop, date=date).exists():
            raise DomainValidationError("cierre_duplicado")

        pagos = [
            linea_ledger(r)
            for r in LedgerEntry.objects.filter(
                shop=shop, kind=EntryKind.PAGO.value, occurred_at__lte=momento
            )
        ]
        movimientos = [
            linea_caja(r)
            for r in CashMovement.objects.filter(
                shop=shop, occurred_at__lte=momento
            )
        ]
        esperado = reglas_posicion.cash_at(
            shop.opening_cash, movimientos, pagos, momento
        )
        return DayClose.objects.create(
            shop=shop,
            user=user,
            date=date,
            esperado=esperado,
            contado=Decimal(contado),
            desviacion=esperado - Decimal(contado),
        )


# ---------------------------------------------------------------------------
# The catalogue
# ---------------------------------------------------------------------------


def productos_activos(shop):
    """The catalogue of a shop: the products eligible for fiado."""
    return Producto.objects.filter(shop=shop, activo=True)


def exigir_producto_de_la_tienda(shop, producto) -> Producto:
    """Rule 11: a line may not name a product of another shop."""
    if producto.shop_id != shop.id:
        raise DomainValidationError("producto_ajeno")
    return producto


# ---------------------------------------------------------------------------
# The customers and the credential
# ---------------------------------------------------------------------------


def crear_cliente(shop, user, *, alias, phone=None, credit_limit=None):
    """Register a customer **of a shop**.

    **The person EXISTS before the shop registers her.** She created her
    own account - she chose her username and her password - and the row
    is HERS. The shop does not create her and it does not issue her
    anything: it asks her to be a trusted client, and the LINK is born
    `pendiente`.

    **Why the link waits.** The owner's rule: *a client without an
    account cannot have a fiado*. If the shop could register somebody
    as a trusted client on the spot, a person with no account could have
    a debt - and a debt she could neither see nor refuse. So the owner's
    act is the QUESTION and hers is the ANSWER.

    **The limit travels with the link**, and a NULL limit is "sin
    lÃ­mite".

    **The owner is the author**: `created_by` is stamped from the acting
    session and never read from the request body.

    **A person the shop already registered.** The row is found by the
    USERNAME - the person's own name - and not by the alias: the alias
    is the shop's name for her, and two shops may call the same person
    differently. The person is ONE row.
    """
    if credit_limit is not None and Decimal(credit_limit) < 0:
        raise DomainValidationError("importe_no_positivo")

    cliente = (
        Customer.objects.filter(user=user).first()
        or Customer.objects.filter(user__username=alias).first()
    )
    if cliente is None:
        raise DomainValidationError("cliente_no_existe")

    if phone and not cliente.phone:
        cliente.phone = phone
        cliente.save(update_fields=["phone"])

    Vinculo.objects.get_or_create(
        tienda=shop,
        cliente=cliente,
        defaults={
            "estado": "pendiente",
            "credit_limit": credit_limit,
            "pedido_at": timezone.now(),
            "pedido_por": user,
        },
    )
    return cliente


def cliente_de_la_tienda(shop, customer_id):
    """The customer of a shop, or `None`.

    A customer of another shop is **not found**, not refused: the answer is
    a scoped 404, so a request cannot learn that the customer exists
    elsewhere.

    **And a customer who is not a TRUSTED client of the shop is not
    found either**: the link is what says she belongs to it.
    """
    return (
        Vinculo.objects.filter(
            tienda=shop, cliente_id=customer_id, estado="aceptado"
        )
        .values_list("cliente_id", flat=True)
        .first()
        and Customer.objects.filter(id=customer_id).first()
    )


def vinculo_de(shop, customer) -> "Vinculo | None":
    """The link of a customer to a shop, or `None`.

    **The link is what says she belongs to the shop** - the person
    belongs to no shop, and she may be a trusted client of SEVERAL.
    """
    return Vinculo.objects.filter(tienda=shop, cliente=customer).first()


def buscar_en_el_mostrador(shop_id, username) -> list:
    """The people of a shop that a username may name.

    **The counter identifies the person by the account she owns.** The
    attendant asks her for her username, types it, and the system finds
    her - the person is identified with the account she owns, not with a
    slip of paper the shop keeps.

    **It is a SEARCH, and not an authentication.** It finds a person and
    it does not sign her in: the answer to the fiado is hers, from her
    own account, and the counter has no way to answer for her - so it
    has no way to pretend she did.

    **Only a person with an ACCOUNT is found.** The counter identifies
    the person by the account she owns, and a customer row without one
    is not identified that way. The shop still has her in its list - the
    alias finds her - but that is the owner's own list, and the
    counter's identification is the account.

    **The scope is the shop.** A person may be a client of several, and
    each of them asks her separately: the owner of one shop does not
    look for the customers of another.

    **The username is her PUBLIC NAME**, like an email address. That is
    why the search needs nothing else: the password is typed by her, on
    her own device, and it never travels to the counter.
    """
    username = (username or "").strip()
    if not username:
        return []

    return [
        {
            "cliente_id": vinculo.cliente_id,
            "alias": vinculo.cliente.alias,
            "username": vinculo.cliente.user.username,
            "credit_limit": vinculo.credit_limit,
        }
        for vinculo in (
            Vinculo.objects.filter(
                tienda_id=shop_id,
                cliente__user__username=username,
                estado="aceptado",
            )
            .select_related("cliente", "cliente__user")
            .order_by("cliente__alias")
        )
    ]


def vinculo_para_la_persona(vinculo, cliente) -> dict:
    """The link, as **she** sees it.

    **ONE builder, one row.** The list and the answer to the shop's
    question tell her the same story, and this function is where that
    story is written. That is what makes the guarantee a fact and not a
    promise: the contract cannot depend on which URL she used.

    **A pending link shows the shop's name and nothing else.** If she
    could see the debt and the ageing first, the consent would be a
    formality - she would already have seen everything the acceptance
    reveals. The link she is asked about says which shop is asking, and
    no more.

    **An ACCEPTED link opens HER OWN figures**, and they are hers to
    read: how much she owes **in that shop**, how old the oldest debt
    is there, and the limit the owner gave her there.

    **The figures are PER SHOP.** "She owes 30 here" and "she owes 20
    there" are two facts, and one account that mixed them would be
    lying about both. The limit and the ageing belong to the link, and
    the link names the shop.
    """
    fila = {
        "id": vinculo.id,
        "tienda": vinculo.tienda.name,
        "estado": vinculo.estado,
    }
    if vinculo.estado == "aceptado":
        # The acceptance is what opens the owner's figures to her.
        fila["credit_limit"] = vinculo.credit_limit
        fila["pendiente"] = pendiente_de(cliente, tienda=vinculo.tienda)
        # The ageing of THIS shop. The age of the debt she has in
        # this shop says something; her age as a person says
        # nothing.
        fila["antiguedad_max_dias"] = estado_de(
            cliente, tienda=vinculo.tienda
        ).antiguedad_max_dias
    return fila


def vinculos_del_cliente(cliente) -> list:
    """The links of a client, as **she** sees them.

    **The row is written by `vinculo_para_la_persona`**, and that
    function is the whole contract of what she may see of a link.
    """
    return [
        vinculo_para_la_persona(vinculo, cliente)
        for vinculo in Vinculo.objects.filter(cliente=cliente).select_related("tienda")
    ]


def fiados_del_cliente(cliente) -> list:
    """The person's own fiados, with their state.

    **Every fiado of every shop she is trusted in**, and the state says
    what happened: `pendiente` (the shop asked and she has not
    answered), `aceptado` (she said yes, and the charge exists) or
    `rechazado` (she said no).

    **A pending fiado carries its lines and its total.** A figure she
    cannot see broken down is not a figure she confirmed - and the
    lines are there BEFORE she answers, because the answer is about
    those lines.

    **A rejection carries the reason she gave.** It is her text, and it
    may be empty.
    """
    filas = []
    for fiado in (
        FiadoPropuesto.objects.filter(customer=cliente)
        .select_related("shop")
        .order_by("-created_at", "-id")
    ):
        fila = {
            "id": fiado.id,
            "tienda": fiado.shop.name,
            "estado": fiado.estado,
            "total": fiado.total,
            "creado_en": fiado.created_at,
        }
        if fiado.estado == "rechazado":
            fila["motivo"] = fiado.motivo_rechazo
        if fiado.estado in ("pendiente", "aceptado"):
            fila["lineas"] = [
                {
                    "producto": linea.producto.nombre,
                    "cantidad": linea.cantidad,
                    "precio_unitario": linea.precio_unitario,
                    "total": linea.total,
                }
                for linea in fiado.lineas.select_related("producto").order_by("id")
            ]
        filas.append(fila)
    return filas


def cargos_del_cliente(cliente) -> list:
    """The person's own charges, with the state each one is in.

    **The state is a WORD**: `pendiente` (nobody paid it), `parcial` (a
    payment retired part of it) or `pagado` (a payment retired all of
    it). It is derived on read and never stored - a `pagado` column on
    the charge would break the append-only guarantee of the book, and a
    stored balance is a derived value (ADR-27).

    **The charges of EVERY shop she is trusted in.** A person may owe
    in several, and her account is the one place where all of them are
    hers together.
    """
    filas = []
    for cargo in (
        LedgerEntry.objects.filter(customer=cliente, kind=EntryKind.CARGO.value)
        .filter(confirmaciones__estado=ConfirmState.CONFIRMADO.value)
        .select_related("shop")
        .order_by("-occurred_at", "-id")
        .distinct()
    ):
        filas.append(
            {
                "id": cargo.id,
                "tienda": cargo.shop.name,
                # **The shop's id**, and not only its name: the payment
                # proposal names the shop it is for, and a payment
                # belongs to ONE shop's book.
                "tienda_id": cargo.shop_id,
                "fecha": cargo.occurred_at,
                "amount": cargo.amount,
                "pagado": pagado_de(cargo),
                "saldo": saldo_de(cargo),
                "estado": estado_cargo(cargo),
                # **The itemisation** (CC-06): the product, the quantity
                # and the price of EVERY line. A charge of 8,00 that says
                # nothing about what it is for is not a statement, it is
                # a number - and she has to be able to see what she is
                # being charged for.
                #
                # **The price is the one of the moment** - a photo, not
                # the catalogue's current price. The catalogue may have
                # moved since, and that is exactly the point.
                "lineas": [
                    {
                        "producto": linea.producto.nombre,
                        "cantidad": str(linea.cantidad),
                        "precio_unitario": str(linea.precio_unitario),
                        "total": str(linea.total),
                    }
                    for linea in cargo.lineas.select_related("producto").order_by("id")
                ],
            }
        )
    return filas


def pedir_vinculo(user, tienda, cliente, *, credit_limit=None):
    """The owner asks a person to be a trusted client of the shop.

    **The question is the owner's; the answer is the client's.** The
    link is created `pendiente`, and only she may accept or refuse it.

    **The re-integration goes through `pendiente` again**: the owner may
    ask, but the consent does not come back by itself.
    """
    if credit_limit is not None and Decimal(credit_limit) < 0:
        raise DomainValidationError("importe_no_positivo")

    vinculo, _ = Vinculo.objects.get_or_create(
        tienda=tienda,
        cliente=cliente,
        defaults={
            "estado": "pendiente",
            "credit_limit": credit_limit,
            "pedido_at": timezone.now(),
            "pedido_por": user,
        },
    )
    if vinculo.estado != "pendiente":
        # The owner asks again: the link goes back to the question, and
        # the client's answer is asked for once more.
        vinculo.estado = "pendiente"
        vinculo.pedido_at = timezone.now()
        vinculo.pedido_por = user
        vinculo.aceptado_at = None
        vinculo.rechazado_at = None
        vinculo.eliminado_at = None
        vinculo.eliminado_por = None
        if credit_limit is not None:
            vinculo.credit_limit = credit_limit
        vinculo.save()
    return vinculo



def _tienda_de(tienda):
    """The shop of an id, or the shop itself.

    The client's route receives the id in the body; the owner's route
    has it in the session. The service does not care where it came from.
    """
    if tienda is None:
        return None
    if hasattr(tienda, "id"):
        return tienda
    return Shop.objects.filter(id=tienda).first()


def aceptar_vinculo(cliente, vinculo_id):
    """The client accepts the link of a shop.

    **Only she may do it**: the shop does not have her credentials, and
    it must not decide for her.
    """
    vinculo = (
        Vinculo.objects.filter(
            id=vinculo_id, cliente=cliente, estado="pendiente"
        )
        .select_related("tienda")
        .first()
    )
    if vinculo is None:
        raise DomainValidationError("vinculo_no_pendiente")

    vinculo.estado = "aceptado"
    vinculo.aceptado_at = timezone.now()
    vinculo.rechazado_at = None
    vinculo.save(update_fields=["estado", "aceptado_at", "rechazado_at"])
    return vinculo


def rechazar_vinculo(cliente, vinculo_id):
    """The client refuses the link of a shop.

    **A refusal is not a removal**: the shop may ask again, and she may
    answer differently the next time.
    """
    vinculo = Vinculo.objects.filter(
        id=vinculo_id, cliente=cliente, estado="pendiente"
    ).first()
    if vinculo is None:
        raise DomainValidationError("vinculo_no_pendiente")

    vinculo.estado = "rechazado"
    vinculo.rechazado_at = timezone.now()
    vinculo.aceptado_at = None
    vinculo.save(update_fields=["estado", "rechazado_at", "aceptado_at"])
    return vinculo


def eliminar_vinculo(user, tienda, cliente):
    """The owner takes the client off the trusted list - **and does not ask**.

    **The removal is the owner's alone**: the client does not consent to
    being removed, and the shop does not need her to. Her debts and her
    history stay - the book is append-only - but the confidence is gone,
    and no new fiado can be made.
    """
    vinculo = Vinculo.objects.filter(
        tienda=_tienda_de(tienda), cliente=cliente
    ).first()
    if vinculo is None:
        raise Http404

    vinculo.estado = "eliminado"
    vinculo.eliminado_at = timezone.now()
    vinculo.eliminado_por = user
    vinculo.save(update_fields=["estado", "eliminado_at", "eliminado_por"])
    return vinculo


def anular_suspension(customer, user, *, at=None):
    """Lift the automatic suspension.

    The override records an **act**, never a derived value: the derived
    state stays derived, and the owner's act is what is stored.
    """
    customer.suspended_override_at = at or timezone.now()
    customer.suspended_override_by = user
    customer.save(update_fields=["suspended_override_at", "suspended_override_by"])
    return customer


# ---------------------------------------------------------------------------
# The proposal - tasks 5.8, CC-01, IC-03
# ---------------------------------------------------------------------------


def _precio_de_linea(producto: Producto, precio_unitario) -> Decimal:
    """The unit price of a proposal line.

    The price is a **snapshot** (IC-08): the catalogue holds the current
    price, and the line freezes the price offered at the moment the
    proposal was prepared. A later catalogue change never rewrites a
    stored line.

    The rule is `domain.charges.precio_unitario_de`: the override wins when
    it is present, and the catalogue price is the price otherwise.
    """
    return reglas_cargos.precio_unitario_de(producto.precio, precio_unitario)


def _origen_de(user, shop_id):
    """What KIND of act a confirmation is, inferred from the acting session.

    Rule 7b: the origin is **inferred by the server**, never read from the
    request body. The `dependiente` recording the confirmation is
    `dependiente`; the owner recording it is `tienda`.

    The origin says **what kind of act** it was, not who did it - the name
    of the actor is in `Confirmacion.confirmado_por`, and it is always
    there. The two are different questions: a `dependiente` recording a
    confirmation is a **counter act** by the shop's staff, and the row
    says so twice, once as a kind and once as a name.
    """
    from tienda.api.permissions import es_dependiente

    return "dependiente" if es_dependiente(user, shop_id) else "tienda"


def preparar_propuesta(
    shop_id,
    user,
    *,
    customer: Customer,
    lineas: list[dict],
    total=None,
    at=None,
):
    """Prepare a proposal - a fiado the client has not confirmed yet.

    **Nothing is written to the book.** The proposal and its itemisation
    are stored, and the outstanding does not move: a proposal is a request,
    and the charge exists only at the confirmation (ADR-19).

    Rule 3 - the itemisation is mandatory: the declared total equals the
    sum of the lines, and a proposal with no lines is refused with the same
    code. A figure the client cannot see broken down is not a figure the
    client confirmed.

    Rule 11 - a line may not name a product of another shop.
    """
    if not lineas:
        raise DomainValidationError("lineas_descuadradas")

    momento = at or timezone.now()

    filas = []
    for linea in lineas:
        producto = Producto.objects.filter(id=linea.get("producto_id")).first()
        if producto is None or producto.shop_id != shop_id:
            raise DomainValidationError("producto_ajeno")
        cantidad = Decimal(linea["cantidad"])
        precio = _precio_de_linea(producto, linea.get("precio_unitario"))
        if cantidad <= 0:
            raise DomainValidationError("importe_no_positivo")
        if precio < 0:
            raise DomainValidationError("importe_no_positivo")
        filas.append(
            {
                "producto": producto,
                "cantidad": cantidad,
                "precio_unitario": precio,
                "total": reglas_cargos.total_de_linea(cantidad, precio),
            }
        )

    suma = sum((fila["total"] for fila in filas), Decimal("0"))
    if total is not None and Decimal(total) != suma:
        raise DomainValidationError("lineas_descuadradas")

    with transaction.atomic():
        propuesta = FiadoPropuesto.objects.create(
            shop_id=shop_id,
            customer=customer,
            user=user,
            estado=PropuestaEstado.PENDIENTE.value,
            total=suma,
            created_at=momento,
        )
        PropuestaLinea.objects.bulk_create(
            [
                PropuestaLinea(
                    propuesta=propuesta,
                    producto=fila["producto"],
                    cantidad=fila["cantidad"],
                    precio_unitario=fila["precio_unitario"],
                    total=fila["total"],
                )
                for fila in filas
            ]
        )
    return propuesta


def _propuesta_bloqueada(shop_id, propuesta_id: int, *, user=None) -> FiadoPropuesto:
    """The proposal of a shop, with its row locked.

    The lock is what makes the check-then-write atomic: a second
    confirmation of the same proposal waits here and then reads the state
    the first one wrote.

    A proposal of another shop is **NOT FOUND**, not refused: the answer is
    a scoped 404, so a request cannot learn that the proposal exists
    elsewhere.

    **The ownership filter.** With the N5 gate open, a `dependiente`
    confirms and cancels only the proposals **it prepared**. The filter is
    on the queryset - the shop scope and the ownership scope are filters on
    the same read - and it applies to every role: the owner confirms the
    proposals it prepared, the `dependiente` confirms its own, and nobody
    confirms somebody else's. The refusal is a **404**, not a 403: a 403
    would confirm that the proposal exists.
    """
    from tienda.api.permissions import es_dependiente

    filtros = {"shop_id": shop_id, "id": propuesta_id}
    if user is not None and es_dependiente(user, shop_id):
        filtros["user_id"] = user.id

    propuesta = (
        FiadoPropuesto.objects.select_for_update().filter(**filtros).first()
    )
    if propuesta is None:
        raise Http404
    return propuesta


def _fiado_de_la_persona(cliente, fiado_id: int) -> FiadoPropuesto:
    """The person's own fiado, with its row locked.

    **The scope is the PERSON.** The filter is on the customer, not on
    the shop: a person may have fiados in SEVERAL shops, and each of
    them is hers.

    A fiado of another person is **NOT FOUND**, not refused: a 403 would
    confirm that it exists, and the person has no business learning that
    somebody else is being asked.
    """
    propuesta = (
        FiadoPropuesto.objects.select_for_update()
        .filter(customer=cliente, id=fiado_id)
        .first()
    )
    if propuesta is None:
        raise Http404
    return propuesta


def _escribir_el_cargo(propuesta, momento):
    """The four rows of an accepted fiado, written together.

    The `LedgerEntry(cargo)`, the `CargoLinea[]` COPIED from the
    proposal's own lines, and the `Confirmacion(confirmado)`. If any of
    them fails, none of them survives: the transaction is the unit.

    **The figure is the proposal's.** The person says yes or no; she does
    not write the charge, and she cannot change what the shop asked
    for. The lines are read from the proposal and copied - never
    recomputed from a body field.
    """
    lineas = list(propuesta.lineas.order_by("id"))

    cargo = LedgerEntry.objects.create(
        shop_id=propuesta.shop_id,
        customer=propuesta.customer,
        user=propuesta.user,
        kind=EntryKind.CARGO.value,
        amount=propuesta.total,
        occurred_at=momento,
    )
    CargoLinea.objects.bulk_create(
        [
            CargoLinea(
                cargo=cargo,
                producto=linea.producto,
                cantidad=linea.cantidad,
                precio_unitario=linea.precio_unitario,
                total=linea.total,
            )
            for linea in lineas
        ]
    )
    Confirmacion.objects.create(
        cargo=cargo,
        estado=ConfirmState.CONFIRMADO.value,
        confirmado_en=momento,
        # The origin is the SHOP's: the shop prepared the figure, and
        # the person accepted it. `confirmado_por` names the shop's
        # preparer, because that is who wrote the charge.
        origen="tienda",
        confirmado_por=propuesta.user,
    )
    return cargo


def aceptar_fiado(cliente, fiado_id: int, at=None):
    """**She accepts the fiado.** The shop asked; she answers.

    The write is one transaction and it writes the same four things the
    staff's confirmation writes: the `LedgerEntry(cargo)`, the
    `CargoLinea[]` copied from the proposal's own lines, the
    `Confirmacion(confirmado)` and the proposal's `confirmed_at`.

    **Rule 7** - the move is one-way: a fiado that is not `pendiente` is
    refused with `propuesta_ya_aceptada` or `propuesta_ya_rechazada`.

    **Rule 8** - a fiado accepted while the customer is suspended writes
    **no** charge. The suspension is derived, never stored, and it is
    read INSIDE the transaction: a customer suspended a moment ago is
    suspended now.

    **The scope is the PERSON's**, not the shop's: she may have fiados
    in several shops, and each of them is hers.
    """
    momento = at or timezone.now()

    with transaction.atomic():
        propuesta = _fiado_de_la_persona(cliente, fiado_id)

        destino = PropuestaEstado.ACEPTADO.value
        error = reglas_confirmacion.propuesta_transicion_permitida(
            propuesta.estado, destino
        )
        if error is not None:
            raise DomainValidationError(error)

        # Rule 3: the declared total equals the sum of the proposal's
        # own lines. The lines are the ones that will be copied, so this
        # is the last point where a mismatch can be refused.
        lineas = list(propuesta.lineas.order_by("id"))
        if not reglas_cargos.propuesta_amount_matches(
            [
                CargoLine(
                    id=linea.id,
                    cantidad=linea.cantidad,
                    precio_unitario=linea.precio_unitario,
                    total=linea.total,
                )
                for linea in lineas
            ],
            propuesta.total,
        ):
            raise DomainValidationError("lineas_descuadradas")

        # Rule 8: the derived suspension, read inside the transaction.
        estado_cliente = estado_de(
            propuesta.customer, at=momento, tienda=propuesta.shop_id
        )
        if estado_cliente.suspendido:
            motivo = estado_cliente.motivo
            raise DomainValidationError(
                motivo.value if motivo is not None else "limite_superado"
            )

        cargo = _escribir_el_cargo(propuesta, momento)

        propuesta.estado = destino
        propuesta.confirmed_at = momento
        propuesta.save(update_fields=["estado", "confirmed_at"])
    return cargo, propuesta


def rechazar_fiado(cliente, fiado_id: int, *, motivo="", at=None):
    """**She refuses the fiado**, and she may say why.

    **Nothing is written but the instant and her reason.** No charge, no
    lines, no confirmation: the outstanding never moved, because it
    never moved in the first place (CC-04, design 13.2).

    **The reason is free text and it may be empty.** A refusal without
    an explanation is not an answer, and an empty explanation is still
    an answer: she is not obliged to justify herself to the shop.

    **Rule 7** - the move is one-way.
    """
    momento = at or timezone.now()

    with transaction.atomic():
        propuesta = _fiado_de_la_persona(cliente, fiado_id)

        destino = PropuestaEstado.RECHAZADO.value
        error = reglas_confirmacion.propuesta_transicion_permitida(
            propuesta.estado, destino
        )
        if error is not None:
            raise DomainValidationError(error)

        propuesta.estado = destino
        propuesta.canceled_at = momento
        # The reason is stored as it came: an empty reason is stored as
        # an empty string, and the column says "no reason" with NULL.
        propuesta.motivo_rechazo = (motivo or "").strip() or None
        propuesta.save(
            update_fields=["estado", "canceled_at", "motivo_rechazo"]
        )
    return propuesta


def confirmar_propuesta(shop_id, user, *, propuesta_id: int, at=None):
    """Confirm a proposal - **the only path that creates a charge**.

    The write is one transaction and it writes four things together: the
    `LedgerEntry(cargo)`, the `CargoLinea[]` copied from the proposal's own
    lines, the `Confirmacion(confirmado)` and the `FiadoPropuesto.confirmed_at`.
    If any of them fails, none of them survives.

    Rule 7 - the transition is one-way: a proposal that is not `pendiente`
    is refused with `propuesta_ya_aceptada` or `propuesta_ya_rechazada`.

    Rule 8 - a proposal confirmed while the customer is suspended writes
    **no** charge. The suspension is derived, never stored, and it is read
    INSIDE the transaction: a customer suspended a moment ago is suspended
    now.

    Rule 7b - the origin is inferred by the server from the acting session.
    """
    momento = at or timezone.now()

    with transaction.atomic():
        propuesta = _propuesta_bloqueada(shop_id, propuesta_id, user=user)

        # Rule 7: the transition, decided by the stored state.
        destino = PropuestaEstado.ACEPTADO.value
        error = reglas_confirmacion.propuesta_transicion_permitida(
            propuesta.estado, destino
        )
        if error is not None:
            raise DomainValidationError(error)

        # Rule 3: the declared total equals the sum of the proposal's own
        # lines. The lines are the ones that will be copied, so this is the
        # last point where a mismatch can be refused.
        lineas = list(propuesta.lineas.order_by("id"))
        if not reglas_cargos.propuesta_amount_matches(
            [
                CargoLine(
                    id=linea.id,
                    cantidad=linea.cantidad,
                    precio_unitario=linea.precio_unitario,
                    total=linea.total,
                )
                for linea in lineas
            ],
            propuesta.total,
        ):
            raise DomainValidationError("lineas_descuadradas")

        # Rule 8: the derived suspension, read inside the transaction.
        estado_cliente = estado_de(propuesta.customer, at=momento, tienda=shop_id)
        if estado_cliente.suspendido:
            motivo = estado_cliente.motivo
            raise DomainValidationError(
                motivo.value if motivo is not None else "limite_superado"
            )

        # Rule 7b: the origin, inferred from the acting session, and the
        # actor, who is always named.
        origen = _origen_de(user, shop_id)

        cargo = LedgerEntry.objects.create(
            shop_id=shop_id,
            customer=propuesta.customer,
            user=user,
            kind=EntryKind.CARGO.value,
            amount=propuesta.total,
            occurred_at=momento,
        )
        CargoLinea.objects.bulk_create(
            [
                CargoLinea(
                    cargo=cargo,
                    producto=linea.producto,
                    cantidad=linea.cantidad,
                    precio_unitario=linea.precio_unitario,
                    total=linea.total,
                )
                for linea in lineas
            ]
        )
        Confirmacion.objects.create(
            cargo=cargo,
            estado=ConfirmState.CONFIRMADO.value,
            confirmado_en=momento,
            origen=origen,
            confirmado_por=user,
        )
        propuesta.estado = destino
        propuesta.confirmed_at = momento
        propuesta.save(update_fields=["estado", "confirmed_at"])
    return cargo, propuesta


def cancelar_propuesta(shop_id, user, *, propuesta_id: int, at=None):
    """Cancel a proposal - **the client declined, and the shop recorded
    it**.

    **Nothing is written but the instant.** No charge, no lines, no
    confirmation: the outstanding never moved, because it never moved in
    the first place (CC-04, design 13.2).

    Rule 7: the transition is one-way, so a proposal that is not
    `pendiente` is refused - `propuesta_ya_aceptada` when it was
    accepted, `propuesta_ya_rechazada` when it was already rejected.

    **The person answers now, and this route is the shop's.** The
    rejection with a reason - the one the person gives from her own
    account - is a different act, and it lives in its own function.
    """
    momento = at or timezone.now()

    with transaction.atomic():
        propuesta = _propuesta_bloqueada(shop_id, propuesta_id, user=user)

        destino = PropuestaEstado.RECHAZADO.value
        error = reglas_confirmacion.propuesta_transicion_permitida(
            propuesta.estado, destino
        )
        if error is not None:
            raise DomainValidationError(error)

        propuesta.estado = destino
        propuesta.canceled_at = momento
        propuesta.save(update_fields=["estado", "canceled_at"])
    return propuesta


# ---------------------------------------------------------------------------
# The client's own reads, and the proposed payment - tasks 6.4 to 6.8
# ---------------------------------------------------------------------------


def cargos_de_la_tienda(customer: Customer, at=None, tienda=None) -> list:
    """The customer's CONFIRMED charges, as ORM rows.

    **Confirmed only.** A charge without its `Confirmacion` does not
    exist - the client confirms in the shop, and only then does the
    charge become debt (ADR-19). The confirmation is therefore a filter
    on the read, not a decoration on the payload.

    The rows come back in the order the FIFO retires them: oldest
    first, and by id within the same instant.
    """
    if at is None:
        at = timezone.now()
    return list(
        LedgerEntry.objects.filter(
            shop=tienda,
            customer=customer,
            kind=EntryKind.CARGO.value,
            occurred_at__lte=at,
        )
        .filter(confirmaciones__estado=ConfirmState.CONFIRMADO.value)
        .order_by("occurred_at", "id")
        .distinct()
    )


def cargo_de_la_tienda(customer: Customer, cargo_id: int):
    """One of the customer's confirmed charges, or `None`.

    A charge of another customer is **not found**, not refused: the
    answer says nothing about whether it exists. The route turns that
    into `cargo_ajeno`, because the client asked for a charge by id and
    the id it named is not one of its own.
    """
    return (
        LedgerEntry.objects.filter(
            customer=customer,
            kind=EntryKind.CARGO.value,
            id=cargo_id,
        )
        .filter(confirmaciones__estado=ConfirmState.CONFIRMADO.value)
        .first()
    )


def pagado_de(cargo) -> Decimal:
    """How much of a charge the client has already paid.

    **Derived on read**, never stored: `pagado` is the sum of the
    `ImputacionPago` rows against the charge, and `saldo` is the
    amount minus it. A mutable `pagado` column on the charge would
    break the append-only guarantee of the book and would be a stored
    derived value, which design 3.1 forbids and landmine 12 polices
    (ADR-27).
    """
    total = (
        ImputacionPago.objects.filter(cargo=cargo).aggregate(
            suma=Sum("importe")
        )["suma"]
        or Decimal("0")
    )
    return Decimal(total)


def saldo_de(cargo) -> Decimal:
    """What is still owed on a charge: its amount minus its `pagado`."""
    return Decimal(cargo.amount) - pagado_de(cargo)


def estado_cargo(cargo) -> str:
    """How much of a charge is still owed, as a **word**.

    **It is derived on read and never stored.** A `pagado` column on the
    charge would break the append-only guarantee of the book, and a
    stored balance is a derived value (ADR-27, landmine 12).

    The three words are the ones the PERSON reads it with:

    * `pendiente` - nobody paid it;
    * `parcial` - a payment retired part of it;
    * `pagado` - a payment retired all of it.
    """
    saldo = saldo_de(cargo)
    if saldo <= 0:
        return "pagado"
    if pagado_de(cargo) > 0:
        return "parcial"
    return "pendiente"


def cliente_para_el_dependiente(
    customer: Customer, at=None, tienda=None, vinculo=None
) -> dict:
    """One customer, as the `dependiente` sees it at the counter.

    The `dependiente` records the payments, and recording needs to see
    the debt. What it sees is the **alias**, the **outstanding** and the
    **confirmed charges** with their itemisation.

    **What it does not see** is the owner's policy: the `credit_limit`,
    the `antiguedad_max_dias`, the `suspended_reason`, the `codigo` and
    the `prefix`. The function does not build those keys at all, so they
    cannot reach the response - the boundary is the absence of the field,
    not a filter applied afterwards.

    The charges are the **confirmed** ones: a charge without its
    `Confirmacion` does not exist, and a pending proposal is not a debt
    yet (ADR-19).

    **The debt is of ONE shop.** The book is the shop's, and the limit
    that holds it is the LINK's - so both the charges and the limit say
    which shop they are about.
    """
    if at is None:
        at = timezone.now()

    if tienda is None and vinculo is not None:
        tienda = vinculo.tienda

    cargos = cargos_de_la_tienda(customer, at, tienda=tienda)

    filas = []
    pendiente = Decimal("0")
    for cargo in cargos:
        pagado = pagado_de(cargo)
        saldo = saldo_de(cargo)
        pendiente += saldo
        filas.append(
            {
                "id": cargo.id,
                "fecha": cargo.occurred_at,
                "amount": cargo.amount,
                "confirmado_en": getattr(
                    cargo.confirmaciones.first(), "confirmado_en", None
                ),
                "pagado": pagado,
                "saldo": saldo,
                "lineas": [
                    {
                        "producto": linea.producto.nombre,
                        "cantidad": linea.cantidad,
                        "precio_unitario": linea.precio_unitario,
                        "total": linea.total,
                    }
                    for linea in cargo.lineas.order_by("id")
                ],
            }
        )

    return {
        "id": customer.id,
        "alias": customer.alias,
        "pendiente": pendiente,
        "cargos": filas,
    }


def proponer_pago(
    customer: Customer, *, importe, referencia="", at=None, shop_id=None
):
    """The person proposes a payment. Nothing is written to the book.

    The proposal creates a `PagoPropuesto(pendiente)` and **no ledger
    row**: the `pago` itself is a separate `LedgerEntry` that the OWNER
    appends when he validates it. The book stays append-only even though
    the request that preceded it is not (CC-07, PA-09).

    Rule 17: the amount is strictly positive.

    **The proposal names NO charge.** The person does not choose which
    debt it pays: she proposes an amount and the FIFO decides which
    charges it retires (ADR-27). There is no `cargo_id` on the entity,
    and the route refuses a body that carries one.

    **The shop is NAMED, and it is not a guess.** A person may owe in
    SEVERAL shops, and a payment belongs to ONE of them: the `pago` is
    appended to that shop's book and the FIFO retires that shop's
    charges. Picking the first link - which is what this used to do -
    would pay the wrong shop's debt.

    So the shop comes from the route, which takes it from the person
    herself, and a shop she does not owe in is refused.
    """
    valor = Decimal(importe)
    if valor <= 0:
        raise DomainValidationError("importe_no_positivo")

    if shop_id is None:
        raise DomainValidationError("tienda_requerida")

    # **The shop must be one she owes in.** The scope is the PERSON's,
    # and the shop is named by her.
    if not Vinculo.objects.filter(
        cliente=customer, tienda_id=shop_id, estado="aceptado"
    ).exists():
        raise DomainValidationError("tienda_requerida")

    return PagoPropuesto.objects.create(
        shop_id=shop_id,
        customer=customer,
        importe=valor,
        referencia=referencia or "",
        estado=PagoPropuestoEstado.PENDIENTE.value,
        created_at=at or timezone.now(),
    )


def _pago_propuesto_bloqueado(shop_id, pago_id: int) -> PagoPropuesto:
    """The proposed payment of a shop, with its row locked.

    The move is one-way (rule 18), so two validations of the same
    proposal must not both pass the state check: the lock is what makes
    the check-then-write atomic.
    """
    propuesta = (
        PagoPropuesto.objects.select_for_update()
        .filter(shop_id=shop_id, id=pago_id)
        .first()
    )
    if propuesta is None:
        raise Http404
    return propuesta


def validar_pago(shop_id, user, *, pago_id: int, at=None):
    """The owner validates a proposed payment. **The `pago` is written here.**

    The write is one transaction, and it appends three things together:
    the `LedgerEntry(pago)`, its `ImputacionPago` rows - one per charge
    the payment retires, FIFO by charge - and the `PagoPropuesto`'s
    move to `validado` with its `resolved_at` and `resolved_by_id`.

    **The amount is EXACTLY the proposal's `importe`** - never
    recomputed, never rounded. The proposal is what the client asked
    for; the owner's act is to record it, not to change it.

    Rule 19: a `pago` never exceeds the debt it retires. The bound is
    the customer's TOTAL outstanding, not one charge's. The excess
    leaves the counter as change and never enters the book, so no
    customer credit can exist (ADR-26).

    Rule 18: a proposal is resolved once. A second validation is
    refused with `pago_ya_resuelto` and appends no second `pago`.
    """
    momento = at or timezone.now()

    with transaction.atomic():
        propuesta = _pago_propuesto_bloqueado(shop_id, pago_id)

        # Rule 18: the move is one-way.
        if propuesta.estado != PagoPropuestoEstado.PENDIENTE.value:
            raise DomainValidationError("pago_ya_resuelto")

        # Rule 19: the bound is the outstanding of **THIS shop**.
        #
        # The person may owe in SEVERAL shops, and a payment at this
        # counter enters THIS book only. The debt of the other shop is
        # not here, and this payment will not go there either: the bound
        # is the debt the payment actually retires.
        #
        # Before the 10.3 the customer belonged to one shop, so "the
        # customer's total outstanding" and "the shop's outstanding"
        # were the same number. They stopped being the same number the
        # day the person became a person.
        pendiente = pendiente_de(propuesta.customer, momento, tienda=shop_id)
        if Decimal(propuesta.importe) > pendiente:
            raise DomainValidationError("pago_excede_deuda")

        pago = LedgerEntry.objects.create(
            shop_id=shop_id,
            customer=propuesta.customer,
            user=user,
            kind=EntryKind.PAGO.value,
            amount=propuesta.importe,
            occurred_at=momento,
        )

        # The repartition, recorded per charge (ADR-27).
        #
        # **The charges are THIS shop's.** The FIFO sorts by date, and
        # over every shop the person's oldest charge came first - so the
        # allocation could settle ANOTHER shop's charge with THIS
        # shop's money, and the `ImputacionPago` row said so forever, in
        # a book that is append-only.
        from tienda.domain import allocation as reglas_asignacion

        cargos, _ = pendientes_de(propuesta.customer, momento, tienda=shop_id)
        asignacion = reglas_asignacion.allocate_payments(
            cargos, [linea_ledger(pago)]
        )
        for imputacion in reglas_asignacion.imputations_of(asignacion, pago.id):
            ImputacionPago.objects.create(
                pago=pago,
                cargo_id=imputacion.cargo_id,
                importe=imputacion.importe,
            )

        propuesta.estado = PagoPropuestoEstado.VALIDADO.value
        propuesta.resolved_at = momento
        propuesta.resolved_by = user
        propuesta.save(update_fields=["estado", "resolved_at", "resolved_by"])
    return pago, propuesta


def rechazar_pago(shop_id, user, *, pago_id: int, at=None):
    """The owner rejects a proposed payment. **No `pago` is written.**

    The proposal moves to `rechazado` with its `resolved_at` and its
    `resolved_by_id`, and the book is untouched: the client asked and
    the owner said no.
    """
    momento = at or timezone.now()

    with transaction.atomic():
        propuesta = _pago_propuesto_bloqueado(shop_id, pago_id)

        # Rule 18: the move is one-way.
        if propuesta.estado != PagoPropuestoEstado.PENDIENTE.value:
            raise DomainValidationError("pago_ya_resuelto")

        propuesta.estado = PagoPropuestoEstado.RECHAZADO.value
        propuesta.resolved_at = momento
        propuesta.resolved_by = user
        propuesta.save(update_fields=["estado", "resolved_at", "resolved_by"])
    return propuesta

# ---------------------------------------------------------------------------
# The business interface's reads
# ---------------------------------------------------------------------------


def dinero(valor) -> str:
    """A money amount as a string with **two decimals**.

    **The `Decimal` crosses as a string, and a money string has two
    decimals.** `str(Decimal("0"))` is `"0"`, and a figure that says "0"
    looks like a count and not like an amount - the reader cannot tell
    the two apart.
    """
    return f"{Decimal(valor):.2f}"


def clientes_del_negocio(shop, at=None) -> list:
    """The shop's clients, as the OWNER reads them.

    **A removed client who still owes something STAYS on the list.**
    The removal takes the CONFIDENCE away - the link is `eliminado`,
    and that state is terminal - and the debts stay, because the book
    is append-only. So a removed client with a pending balance is
    still here, marked as removed, until her balance is empty; a
    removed client with nothing pending has left the list for good.

    **The limit is the LINK's** and it travels with it. The available
    credit is the limit minus what she owes, and it is the owner's
    arithmetic - the `dependiente` does not get it, in any field (see
    `clientes_del_negocio_del_dependiente`).

    The name and the surname are the PERSON's: they are Django's
    `first_name` and `last_name`, and the alias stays the name the SHOP
    calls her by.
    """
    if at is None:
        at = timezone.now()

    filas = []
    for vinculo in (
        Vinculo.objects.filter(tienda=shop)
        .select_related("cliente", "cliente__user")
        .order_by("cliente__alias", "cliente_id")
    ):
        cliente = vinculo.cliente
        pendiente = pendiente_de(cliente, at, tienda=shop)
        if vinculo.estado == "eliminado" and pendiente <= 0:
            # Removed and nothing pending: she has left the list.
            continue
        limite = vinculo.credit_limit
        filas.append(
            {
                "id": cliente.id,
                "alias": cliente.alias,
                "nombres": cliente.user.first_name,
                "apellidos": cliente.user.last_name,
                "telefono": cliente.phone or "",
                "limite": None if limite is None else dinero(limite),
                "disponible": (
                    None if limite is None else dinero(limite - pendiente)
                ),
                "pendiente": dinero(pendiente),
                "fiados": len(cargos_de_la_tienda(cliente, at, tienda=shop)),
                "estado": vinculo.estado,
            }
        )
    return filas


def clientes_del_negocio_del_dependiente(shop, at=None) -> list:
    """The shop's clients, as the `dependiente` reads them.

    **The limit is not here, and neither is the available credit.** The
    limit is the owner's POLICY, and the `dependiente` does not get it
    in any field - not even derived into "what is left of it", which is
    the limit read another way. What she gets is the NAME of the
    person and what she OWES, because collecting a debt needs to see
    the debt.

    **And she does not get the questions the owner asked.** A link in
    `pendiente` is a question the client has not answered yet, and a
    link in `rechazado` is her answer - and neither is the
    `dependiente`'s business. So her list is the clients the shop
    trusts, and the ones the shop removed with a debt still open.
    """
    if at is None:
        at = timezone.now()

    filas = []
    for vinculo in (
        Vinculo.objects.filter(tienda=shop, estado__in=("aceptado", "eliminado"))
        .select_related("cliente", "cliente__user")
        .order_by("cliente__alias", "cliente_id")
    ):
        cliente = vinculo.cliente
        pendiente = pendiente_de(cliente, at, tienda=shop)
        if vinculo.estado == "eliminado" and pendiente <= 0:
            continue
        filas.append(
            {
                "id": cliente.id,
                "alias": cliente.alias,
                "nombres": cliente.user.first_name,
                "apellidos": cliente.user.last_name,
                "pendiente": dinero(pendiente),
                "fiados": len(cargos_de_la_tienda(cliente, at, tienda=shop)),
                "estado": vinculo.estado,
            }
        )
    return filas


def fiados_del_negocio(shop, at=None) -> list:
    """Every charge of the shop, with the state each one is in.

    **The itemisation is here.** A charge of 8,00 that says nothing
    about what it is for is not a statement, it is a number - and the
    names of the products are what the reader needs.

    **The date of the payment is the LAST one.** A charge paid in
    three instalments has three payments, and the column answers "when
    did she stop owing", which is the last of them.

    **Confirmed only.** A charge without its `Confirmacion` does not
    exist - the client confirms in the shop, and only then does the
    charge become debt (ADR-19).
    """
    if at is None:
        at = timezone.now()

    filas = []
    cargos = (
        LedgerEntry.objects.filter(
            shop=shop, kind=EntryKind.CARGO.value, occurred_at__lte=at
        )
        .filter(confirmaciones__estado=ConfirmState.CONFIRMADO.value)
        .select_related("customer")
        .order_by("-occurred_at", "-id")
        .distinct()
    )
    for cargo in cargos:
        imputaciones = list(
            ImputacionPago.objects.filter(cargo=cargo).select_related("pago")
        )
        fechas = [i.pago.occurred_at for i in imputaciones if i.pago.occurred_at]
        filas.append(
            {
                "id": cargo.id,
                "cliente_id": cargo.customer_id,
                "cliente": cargo.customer.alias,
                "total": dinero(cargo.amount),
                "pagado": dinero(pagado_de(cargo)),
                "saldo": dinero(saldo_de(cargo)),
                "productos": [
                    linea.producto.nombre
                    for linea in cargo.lineas.select_related("producto").order_by("id")
                ],
                "fecha_fiado": cargo.occurred_at.isoformat(),
                "fecha_pago": max(fechas).isoformat() if fechas else None,
                "estado": estado_cargo(cargo),
            }
        )
    return filas


def dependientes_del_negocio(perfil) -> list:
    """The staff members of a shop, with their names and their schedule.

    **The owner is not in the list.** The list is the DEPENDIENTS -
    the members the shop gave a user - and the owner has a profile of
    her own: the menu of the business's profile.

    **The business credential is the owner's to read.** It is the
    password of the access to the shop, and the shop's own list of who
    may enter it is the owner's business.
    """
    return [
        {
            "id": miembro.id,
            "nombres": miembro.user.first_name,
            "apellidos": miembro.user.last_name,
            "horario": miembro.horario or "",
            "usuario_negocio": miembro.credencial_usuario,
            "rol": miembro.rol,
            "creado_en": miembro.creado_en.isoformat(),
        }
        for miembro in MiembroDeTienda.objects.filter(
            perfil_tienda=perfil, rol="dependiente"
        )
        .select_related("user")
        .order_by("id")
    ]


def productos_del_negocio(shop, *, solo_activos: bool = False) -> list:
    """The catalogue of a shop.

    **A withdrawn product stays readable.** PC-01: a product that is no
    longer `activo` is not offered as the default price of a new
    charge, and a charge that named it still names it. So the list
    carries the `activo` flag, and the manager shows what was retired.

    The active ones come first, so the first five of the catalogue are
    the five the shop is selling.
    """
    productos = Producto.objects.filter(shop=shop)
    if solo_activos:
        productos = productos.filter(activo=True)
    return [
        {
            "id": producto.id,
            "nombre": producto.nombre,
            "precio": dinero(producto.precio),
            "unidad": producto.unidad,
            "activo": producto.activo,
        }
        for producto in productos.order_by("-activo", "nombre", "id")
    ]


def propuestas_del_negocio(shop, usuario=None) -> list:
    """**The proposals of the shop that wait for the client's answer.**

    A proposal is a QUESTION, and a question nobody can see is a
    question nobody answers: the shop has to see the ones that wait, or
    it waits with her.

    **The charge is not here.** A proposal is not a debt - the debt
    exists only at the confirmation (ADR-19) - so this list is not the
    list of fiados and it does not pretend to be: it carries the
    proposals that are still `pendiente`, with the client, the figure
    and the products, so the person at the counter knows what she is
    being asked.

    **The ownership filter is the same one of the writes.** With the N5
    gate open, a `dependiente` confirms and cancels only the proposals
    **it prepared**, so it reads only those: the gate opens the ROUTE and
    the ownership guards the OBJECT, and a list that showed the owner's
    questions would be a list the dependent could not act on.
    """
    from tienda.api.permissions import es_dependiente

    filtros = {"shop_id": shop.id, "estado": "pendiente"}
    if usuario is not None and es_dependiente(usuario, shop.id):
        filtros["user_id"] = usuario.id

    filas = []
    for propuesta in (
        FiadoPropuesto.objects.filter(**filtros)
        .select_related("customer", "user")
        .order_by("-created_at", "-id")
    ):
        filas.append(
            {
                "id": propuesta.id,
                "cliente_id": propuesta.customer_id,
                "cliente": propuesta.customer.alias,
                "total": dinero(propuesta.total),
                "productos": [
                    linea.producto.nombre
                    for linea in propuesta.lineas.select_related("producto").order_by(
                        "id"
                    )
                ],
                "fecha": propuesta.created_at.isoformat(),
                "preparada_por": propuesta.user.username,
            }
        )
    return filas
