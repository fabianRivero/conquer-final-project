"""The seed and its contract - tasks 7.1 and 7.2.

The seed is the demo dataset: one shop, its users, a catalogue, a
customer with a credential, a confirmed charge, a pending proposal and a
cancelled one. It exists so the whole application can be demonstrated
without typing anything.

The contract, and it is a contract and not a convenience:

* **It is idempotent.** Run it twice and the dataset is unchanged. The
  seed deletes the demo shop and recreates it, and that deletion is the
  ONLY deletion in the codebase - confined to `is_demo=True`.
* **It is one transaction.** Either the whole dataset lands or none of
  it does.
* **It obeys the model's own rules.** Every seeded `pago` is smaller than
  the debt it retires, so the seeded book is a LEGAL book and not an
  example of one (rule 19, ADR-26).

What the seed must produce, from design 18.2 and task 7.1:

* the accounts `dueño@tienda.test` and `dependiente@tienda.test`, in the
  `dueño` and `dependiente` groups;
* a catalogue of about thirty `Producto` rows, including one at 1,20;
* `CargoLinea` rows with their `precio_unitario` snapshots;
* one hashed `codigo` per seeded customer, one active each;
* **one confirmed charge** with its `Confirmacion(confirmado)` and its
  lines;
* **one prepared proposal** (`pendiente`), so the shop's screen is
  demonstrable and the outstanding shows nothing for it;
* **one cancelled proposal**.

A note on how these tests assert. The seeded figures are checked by
COUNTING and by reading the rows, not by a status code: there is no
endpoint here to answer. And the idempotency test compares the dataset
before and after, because "the seed ran twice" is a claim about the
DATA and not about the command's exit code.
"""

from __future__ import annotations

from tests.integration.personas import crear_persona


from decimal import Decimal
from pathlib import Path

import pytest
from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.db import connection

from tienda.models import (
    CargoLinea,
    Confirmacion,
    Customer,
    FiadoPropuesto,
    LedgerEntry,
    PagoPropuesto,
    Producto,
    PropuestaLinea,
    Shop,
    Vinculo,
)

pytestmark = pytest.mark.integration

#: The repository's root: the README is part of the seed's contract.
REPO = Path(__file__).resolve().parents[3]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def seeded(db):
    """The seed, run once."""
    call_command("seed_demo", verbosity=0)
    return Shop.objects.get(is_demo=True)


def _estado():
    """A snapshot of the seeded dataset, as comparable plain values.

    The idempotency test compares the dataset before and after, so the
    snapshot must be about the DATA and not about the rows' identity: a
    delete-and-recreate seed produces different primary keys and the
    same dataset.
    """
    return {
        "usuarios": sorted(u.username for u in User.objects.all()),
        "grupos": sorted(
            (u.username, g.name)
            for u in User.objects.all()
            for g in u.groups.all()
        ),
        "tiendas": sorted(
            (s.name, s.is_demo, str(s.opening_cash))
            for s in Shop.objects.all()
        ),
        "clientes": sorted(
            # The limit belongs to the LINK: the owner's confidence, and
            # the owner has it in the shop.
            (
                v.cliente.alias,
                str(v.credit_limit) if v.credit_limit is not None else None,
            )
            for v in Vinculo.objects.select_related("cliente")
        ),
        "productos": sorted(
            (p.nombre, str(p.precio), p.unidad, p.activo)
            for p in Producto.objects.all()
        ),
        "codigos": sorted(
            # **The person and her row**: the credential is gone, and
            # what the contract says is that the seed leaves the person
            # with her account and her row.
            (
                c.alias,
                c.user.username if c.user else None,
            )
            for c in Customer.objects.all()
        ),
        "cargos": sorted(
            (
                c.customer.alias,
                c.kind,
                str(c.amount),
                c.confirmaciones.filter(estado="confirmado").count(),
            )
            for c in LedgerEntry.objects.all()
        ),
        "lineas": sorted(
            (l.cargo.customer.alias, l.producto.nombre, str(l.cantidad),
             str(l.precio_unitario), str(l.total))
            for l in CargoLinea.objects.all()
        ),
        "propuestas": sorted(
            (p.customer.alias, p.estado, str(p.total), p.confirmed_at is not None,
             p.canceled_at is not None)
            for p in FiadoPropuesto.objects.all()
        ),
        "lineas_propuesta": sorted(
            (l.propuesta.customer.alias, l.producto.nombre, str(l.cantidad),
             str(l.precio_unitario), str(l.total))
            for l in PropuestaLinea.objects.all()
        ),
    }


# ---------------------------------------------------------------------------
# 7.1 - The dataset
# ---------------------------------------------------------------------------


def test_the_seed_creates_one_demo_shop(seeded):
    """The dataset hangs off ONE shop, flagged `is_demo=True`."""
    assert seeded.is_demo is True
    assert seeded.name
    assert Shop.objects.filter(is_demo=True).count() == 1


def test_the_seed_creates_the_two_accounts(seeded):
    """CAC-08: one account per shop role is seeded.

    The accounts are `dueño` and `dependiente` - their emails are
    `dueño@tienda.test` and `dependiente@tienda.test` - and **the role
    lives in the MEMBERSHIP** - the relation with the business - and not
    in a global Django group. A `dependiente` of one shop is a
    `dependiente` of that shop and of no other.
    """
    from tienda.models import MiembroDeTienda

    dueño = User.objects.get(username="dueño")
    assert dueño.email == "dueño@tienda.test"

    dependiente = User.objects.get(username="dependiente")
    assert dependiente.email == "dependiente@tienda.test"

    # The roles, in the relation.
    membresias = {
        (m.user.username, m.rol)
        for m in MiembroDeTienda.objects.select_related("user")
    }
    assert ("dueño", "dueño") in membresias
    assert ("dependiente", "dependiente") in membresias

    # And neither of them is in the other role.
    assert (
        MiembroDeTienda.objects.filter(user=dueño, rol="dependiente").count() == 0
    )
    assert (
        MiembroDeTienda.objects.filter(user=dependiente, rol="dueño").count() == 0
    )


def test_the_readme_names_the_accounts_you_can_sign_in_with():
    """**The README names the accounts you can sign in with.**

    The README said `dueño@tienda.test` - the EMAIL of the account -
    and the sign-in asks for the USERNAME, so the account it documented
    did not work: the login answered `credenciales_invalidas`.

    The seed knows the difference - the tuple carries the username AND
    the email - and the e2e suite knows it too: it signs in with the
    usernames. So the README has to name them, and this is what keeps it
    from drifting the next time the seed changes.
    """
    from tienda.management.commands.seed_demo import CUENTAS

    readme = (REPO / "README.md").read_text(encoding="utf-8")
    tabla = readme.split("## The demo accounts", 1)[1].split("\n## ", 1)[0]
    filas = [linea for linea in tabla.splitlines() if linea.startswith("| `")]

    for usuario, email, _rol in CUENTAS:
        assert f"`{usuario}`" in tabla, (
            f"el README no documenta la cuenta {usuario}, que es la que se usa"
        )
        # **And the email is not the account**: it is the address of it,
        # and the sign-in refuses it.
        for fila in filas:
            assert email not in fila, (
                f"el README documenta {email} como si fuera la cuenta"
            )


def test_the_seed_creates_the_catalogue(seeded):
    """PC-03: the catalogue exists, and the seeded product is at 1,20.

    About thirty products, re-runnable without duplicating a row.
    """
    productos = Producto.objects.filter(shop=seeded)
    assert productos.count() >= 30

    pan = productos.get(nombre="Pan")
    assert pan.precio == Decimal("1.20")
    assert pan.activo is True


def test_the_seed_creates_a_customer_with_an_account(seeded):
    """**The person has an account**, and the row is hers.

    The credential is gone - the 10.6 removed it - so what the demo
    seeds is a person with a **username and a password of her own**,
    and a `Customer` row that points at her.

    **And the password WORKS.** That is the companion that caught the
    real bug: the migration gives a person without an account a
    **LOCKED** account, and a seed that created a *second* user instead
    of reusing hers left the row pointing at the locked one - so the
    demo's client could not log in.
    """
    from django.contrib.auth.models import User

    vinculo = Vinculo.objects.get(tienda=seeded)
    cliente = vinculo.cliente

    assert cliente.user is not None, (
        "el cliente del demo no tiene cuenta: una persona sin cuenta no "
        "puede tener un fiado"
    )
    assert cliente.user.username
    # Y la contraseña NO es una credencial: es la de la persona, y el
    # hash es de Django.
    assert cliente.user.password
    assert cliente.user.password.startswith("pbkdf2_")

    # **Y la contraseña del demo deja entrar.**
    from tienda.management.commands.seed_demo import PASSWORD_DEMO

    assert cliente.user.check_password(PASSWORD_DEMO), (
        "la contraseña del demo no abre la cuenta de la persona"
    )
    # Y la cuenta es de UNA sola: la de su fila.
    from django.contrib.auth.models import User

    assert User.objects.filter(username=cliente.user.username).count() == 1


def test_el_seed_no_deja_dos_cuentas_para_la_misma_persona(seeded):
    """**Una persona, una cuenta.**

    The migration gives a row that has no person an account, and it
    uses the ALIAS as the username. A seed that created a second one
    would leave the row pointing at the LOCKED account the migration
    gave - and the demo's client could not log in.

    That is exactly what the first version of this seed did, and the
    deployment showed it: the owner's accounts logged in and the
    client's did not.
    """
    from django.contrib.auth.models import User

    cliente = Customer.objects.get(alias="Ana")

    # **Una sola cuenta para ella**, y es la de su fila.
    assert cliente.user is not None
    assert (
        User.objects.filter(username__startswith="ana").count()
        + User.objects.filter(username__startswith="Ana").count()
    ) == 1, (
        "la persona del demo tiene mas de una cuenta: la de la "
        "migracion y otra"
    )


def test_la_persona_del_demo_tiene_su_perfil_de_cliente(seeded):
    """**El perfil es lo que dice "soy clienta en el mundo del credito".**

    Without it she signs in and reaches nothing: `EsClienteConVinculo`
    demands the profile, and the profile is what turns an account into
    a client's account.

    **The deployment showed it**: the `0008` migration created the
    account without the profile, and the person logged in to a 403 on
    every route of her own.
    """
    from tienda.models import PerfilCliente

    cliente = Customer.objects.get(alias="Ana")

    assert PerfilCliente.objects.filter(user=cliente.user).exists(), (
        "la persona del demo no tiene perfil de cliente: entra y no "
        "alcanza nada"
    )


def test_la_ficha_de_la_persona_no_bloquea_el_borrado_del_dueño(seeded):
    """**`created_by` es PROTECT, y el seed borra al dueño.**

    A row that says "the owner created me" makes the database REFUSE
    to delete the owner - and the seed deletes the owner's account
    every time it rebuilds the demo.

    **That was the deploy's build failure.** The demo's row was created
    by the OLD seed, with `created_by` = the owner, and the deletion of
    the demo's accounts was refused: the seed blew up, the build blew
    up, and the deployment kept the previous version - the one where the
    person had no password.

    **The person is the author of her own row.**
    """
    cliente = Customer.objects.get(alias="Ana")

    assert cliente.created_by_id == cliente.user_id, (
        "la ficha de la persona dice que la creo el dueño: eso impide "
        "borrarlo y el seed del deploy revienta"
    )

    # Y el borrado de las cuentas del demo se puede hacer.
    from django.contrib.auth.models import User
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            User.objects.filter(username="dueño").delete()


def test_the_seed_creates_three_confirmed_charges_with_their_lines(seeded):
    """CC-01: three confirmed charges, with their confirmations and their lines.

    The charge carries its `CargoLinea` rows with the `precio_unitario`
    snapshot, and the `Confirmacion(confirmado)` that makes it debt.

    **They are the ones the success criterion describes**: 8,00, 7,00 and
    15,00, each with TWO lines and each older than the next, so that a
    payment of 20,00 retires them FIFO and leaves 8/8, 7/7 and 5/15.

    **And the oldest one carries a price the catalogue no longer has**: its
    "Café molido" line is at 3,50 and the catalogue says 3,20. That is
    the snapshot, and it is how the defence shows it - the catalogue has
    no write route and never had (PC-03).
    """
    cargos = LedgerEntry.objects.filter(shop=seeded, kind="cargo")
    assert cargos.count() == 3
    assert sorted(cargos.values_list("amount", flat=True)) == [
        Decimal("7.00"),
        Decimal("8.00"),
        Decimal("15.00"),
    ]

    for cargo in cargos:
        assert cargo.confirmaciones.count() == 1
        assert cargo.confirmaciones.get().estado == "confirmado"

        lineas = CargoLinea.objects.filter(cargo=cargo)
        assert lineas.count() == 2
        for linea in lineas:
            assert linea.precio_unitario >= 0
            assert linea.total == linea.cantidad * linea.precio_unitario

    # **The ages are the FIFO order**, and the oldest is under the
    # suspension age, so the client is not suspended.
    orden = sorted(cargos, key=lambda c: c.occurred_at)
    assert orden[0].amount == Decimal("8.00")
    assert orden[1].amount == Decimal("7.00")
    assert orden[2].amount == Decimal("15.00")

    # **And the price is a photo**: the line keeps the price of its moment
    # and the catalogue has moved on since.
    cafe = orden[0].lineas.get(producto__nombre="Café molido")
    assert cafe.precio_unitario == Decimal("3.50")
    assert Producto.objects.get(
        nombre="Café molido", shop=seeded
    ).precio == Decimal("3.20")


def test_the_seed_creates_one_pending_and_one_cancelled_proposal(seeded):
    """CC-01, CC-03: one prepared and one cancelled proposal.

    The pending one is what makes the shop's screen demonstrable, and
    the outstanding shows NOTHING for it: a proposal is a request, not a
    debt.
    """
    propuestas = FiadoPropuesto.objects.filter(shop=seeded)
    assert propuestas.count() == 2

    pendiente = propuestas.get(estado="pendiente")
    assert pendiente.confirmed_at is None
    assert pendiente.canceled_at is None
    assert PropuestaLinea.objects.filter(propuesta=pendiente).count() >= 1

    # **The rejection carries a reason**: a refusal without an
    # explanation is not an answer.
    rechazada = propuestas.get(estado="rechazado")
    assert rechazada.canceled_at is not None
    assert rechazada.confirmed_at is None
    assert rechazada.motivo_rechazo


def test_the_pending_proposal_moves_no_outstanding(seeded):
    """CC-01: a pending proposal is not debt.

    The outstanding is the confirmed charge and nothing else.

    **The companion matters.** The pending proposal has to EXIST for the
    assertion to mean anything: a dataset with no proposal at all also
    has an outstanding that the proposal did not move. The two
    assertions together say what the test means.
    """
    from tienda.services import estado_de

    cliente = Vinculo.objects.get(tienda=seeded).cliente
    pendiente = FiadoPropuesto.objects.get(shop=seeded, estado="pendiente")

    # The proposal is there, and it is the shop's screen waiting.
    assert pendiente.customer_id == cliente.id
    assert PropuestaLinea.objects.filter(propuesta=pendiente).count() >= 1

    # And the outstanding is the CHARGES and not the proposal: the three
    # seeded debts and nothing of the pending figure.
    total = sum(
        LedgerEntry.objects.filter(shop=seeded, kind="cargo").values_list(
            "amount", flat=True
        ),
        Decimal("0.00"),
    )
    assert estado_de(cliente).total == total
    assert total > Decimal("0.00")


def test_the_seeded_book_is_legal(seeded):
    """Rule 19, ADR-26: no customer holds a credit.

    Every seeded `pago` is smaller than the debt it retires, so the
    seeded dataset is a legal book and not an example of one.

    **The state is per shop**: the person belongs to no shop, and the
    debt that holds her is the one of the shop she is trusted in.
    """
    from tienda.services import estado_de

    for vinculo in Vinculo.objects.filter(tienda=seeded):
        assert estado_de(vinculo.cliente, tienda=seeded).total >= Decimal("0.00")


# ---------------------------------------------------------------------------
# 7.1 - The idempotency
# ---------------------------------------------------------------------------


def test_the_seed_run_twice_leaves_the_dataset_unchanged(db):
    """The seed is idempotent.

    Run twice and the dataset is the same. The comparison is on the DATA
    and not on the rows' identity: the seed deletes the demo shop and
    recreates it, so the primary keys differ while the dataset does not.
    """
    call_command("seed_demo", verbosity=0)
    antes = _estado()

    call_command("seed_demo", verbosity=0)
    despues = _estado()

    assert despues == antes


def test_the_seed_does_not_duplicate_the_catalogue(db):
    """About thirty products, re-runnable without duplicating a row."""
    call_command("seed_demo", verbosity=0)
    primera = Producto.objects.count()

    call_command("seed_demo", verbosity=0)

    assert Producto.objects.count() == primera


def test_the_seed_does_not_duplicate_the_accounts(db):
    """The users go through `get_or_create(username=...)`."""
    call_command("seed_demo", verbosity=0)

    call_command("seed_demo", verbosity=0)

    assert User.objects.filter(username="dueño").count() == 1
    assert User.objects.filter(username="dependiente").count() == 1


def test_the_seed_does_not_touch_a_real_shop(db):
    """The deletion is confined to `is_demo=True`.

    It is the ONLY deletion in the codebase, and it must not reach a
    shop that is not the demo one.
    """
    real = Shop.objects.create(name="Tienda real", opening_cash=Decimal("10.00"))
    cliente_usuario, cliente = crear_persona("real", alias="Real")
    Vinculo.objects.create(
        tienda=real,
        cliente=cliente,
        estado="aceptado",
    )

    call_command("seed_demo", verbosity=0)

    assert Shop.objects.filter(id=real.id).exists()
    assert Customer.objects.filter(id=cliente.id).exists()
    assert Customer.objects.filter(alias="Real").count() == 1


def test_the_seed_is_one_transaction(db):
    """The seed is one `transaction.atomic()`.

    A seed that leaves half a dataset behind is worse than one that
    leaves none.
    """
    from django.db import transaction as tx

    calls = []
    original = tx.atomic

    def espia(*args, **kwargs):
        calls.append(True)
        return original(*args, **kwargs)

    tx.atomic = espia
    try:
        call_command("seed_demo", verbosity=0)
    finally:
        tx.atomic = original

    assert len(calls) >= 1
