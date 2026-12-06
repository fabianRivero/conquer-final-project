"""La pregunta de la tienda LLEGA a la cuenta de quien se registró.

**El defecto que este archivo fija.** La tienda preguntó, el vinculo
nació `pendiente`, y la cuenta de la persona respondió 403 y le mostró
nada: «No hay ninguna tienda que te haya preguntado todavia.» - una frase
**FALSA**, porque sí la habían preguntado.

**La causa.** El registro creaba la cuenta y la ficha (`Customer`), pero
no el `PerfilCliente` - y las rutas del vinculo son de la clienta, así
que le negaban la puerta a una sesión sin perfil. La tienda podía dejar
a una persona en un estado en el que su pregunta no tenía respuesta: el
dueño preguntaba, y la única puerta que había para contestar le decía
que nadie la había preguntado.

**La regla que vuelve.** La pregunta de la tienda **siempre tiene
respuesta**: el perfil de cliente llega con la cuenta, como llega la
ficha. Y la puerta se queda donde estaba - una cuenta sin perfil sigue
sin ver las tiendas - porque el arreglo es que la cuenta nazca
completa, no que la puerta se abra de par en par.
"""

from __future__ import annotations

import importlib
from decimal import Decimal

import pytest
from django.apps import apps as django_apps
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APIClient

from tienda.models import Customer, PerfilCliente, PerfilTienda, Shop, Vinculo

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def negocio(db):
    """The business, its owner and its shop."""
    dueño = User.objects.create_user(username="dueño", password="secreta123")
    tienda = Shop.objects.create(
        name="Tienda de prueba", opening_cash=Decimal("150.00")
    )
    return PerfilTienda.objects.create(
        user=dueño, nombre=tienda.name, direccion="", nif="", shop=tienda
    )


@pytest.fixture
def api_dueño(negocio):
    """A client whose session names the shop, and who is the owner."""
    from django.contrib.sessions.backends.db import SessionStore

    from tests.conftest import membresia

    membresia(negocio, negocio.user, "dueño")

    api = APIClient()
    api.force_authenticate(negocio.user)
    sesion = SessionStore()
    sesion["shop_id"] = negocio.shop.id
    sesion.save()
    api.cookies["sessionid"] = sesion.session_key
    return api


@pytest.fixture
def api_persona(db):
    """A client whose session is the PERSON's - the person's own.

    **The session names no shop**: a person is not in a shop, and that
    absence is what keeps her away from the staff routes.
    """
    from django.contrib.sessions.backends.db import SessionStore

    api = APIClient()
    sesion = SessionStore()
    sesion.save()
    api.cookies["sessionid"] = sesion.session_key
    return api


def _registrar(username="ana.nueva", password="secreta123"):
    """The person creates her account - the way of the real route."""
    api = APIClient()
    respuesta = api.post(
        reverse("api:cuenta_registro"),
        {"username": username, "password": password},
        format="json",
    )
    assert respuesta.status_code == 201, respuesta.content
    return api


# ---------------------------------------------------------------------------
# The registration
# ---------------------------------------------------------------------------


def test_el_registro_crea_el_perfil_de_cliente(db):
    """**The profile arrives with the account**, like the row does.

    The account, the `Customer` row and the client profile are three
    faces of the same act: the person declares herself a client of the
    world of credit when she creates her account, and the routes of the
    link are the client's - so an account without a profile is an
    account that cannot answer a shop.
    """
    _registrar()

    usuario = User.objects.get(username="ana.nueva")

    assert Customer.objects.filter(user=usuario).exists(), (
        "la cuenta se registro sin ficha"
    )
    assert PerfilCliente.objects.filter(user=usuario).exists(), (
        "la cuenta se registro sin perfil de cliente: las rutas del "
        "vinculo le negaran la puerta"
    )


# ---------------------------------------------------------------------------
# The question arrives
# ---------------------------------------------------------------------------


def test_la_pregunta_de_la_tienda_llega_a_su_cuenta(
    api_dueño, api_persona, negocio
):
    """**The shop asks, and the question is in her account.**

    The whole way through, with the real routes: she registers, the
    owner asks for her, she signs in and reads her links. Before the
    fix the last step answered 403 and the account showed her an empty
    list - as if nobody had asked her anything.
    """
    _registrar()

    # The shop asks.
    respuesta = api_dueño.post(
        reverse("api:negocio_clientes"),
        {"usuario": "ana.nueva", "limite": "50.00"},
        format="json",
    )
    assert respuesta.status_code == 201, respuesta.content
    vinculo = Vinculo.objects.get()
    assert vinculo.estado == "pendiente"

    # She signs in with her own credentials.
    login = api_persona.post(
        reverse("api:cuenta_login"),
        {"username": "ana.nueva", "password": "secreta123"},
        format="json",
    )
    assert login.status_code == 200, login.content

    # And the question is there.
    lectura = api_persona.get(reverse("api:cuenta_vinculos"))

    assert lectura.status_code == 200, lectura.content
    cuerpo = lectura.json()
    assert len(cuerpo) == 1, cuerpo
    assert cuerpo[0]["tienda"] == negocio.shop.name
    assert cuerpo[0]["estado"] == "pendiente"


def test_ella_responde_desde_su_cuenta(api_dueño, api_persona):
    """**And she answers it** - from her own account, as always.

    The consent is hers, and it is only hers if the question reaches
    her: a question she cannot see is a question she cannot answer, and
    the shop's wait would be forever.
    """
    _registrar()
    api_dueño.post(
        reverse("api:negocio_clientes"),
        {"usuario": "ana.nueva", "limite": "50.00"},
        format="json",
    )
    vinculo = Vinculo.objects.get()

    api_persona.post(
        reverse("api:cuenta_login"),
        {"username": "ana.nueva", "password": "secreta123"},
        format="json",
    )

    respuesta = api_persona.post(
        reverse("api:cuenta_vinculo_aceptar"),
        {"vinculo_id": vinculo.id},
        format="json",
    )

    assert respuesta.status_code == 200, respuesta.content
    vinculo.refresh_from_db()
    assert vinculo.estado == "aceptado"
    assert vinculo.aceptado_at is not None


# ---------------------------------------------------------------------------
# The door stays where it was
# ---------------------------------------------------------------------------


def test_una_cuenta_sin_perfil_no_ve_las_tiendas(api_persona, db):
    """**The gate does not move.**

    An account that was made outside the registration route - and has no
    client profile - still reaches no link: the routes of the link are
    the client's. The fix is that the account is born complete, not that
    the door opens to everybody.
    """
    usuario = User.objects.create_user(username="sin.perfil", password="secreta123")
    Customer.objects.create(user=usuario, alias="sin.perfil", created_by=usuario)
    api_persona.force_authenticate(usuario)

    respuesta = api_persona.get(reverse("api:cuenta_vinculos"))

    assert respuesta.status_code == 403, respuesta.content


# ---------------------------------------------------------------------------
# The accounts that already exist
# ---------------------------------------------------------------------------


def test_la_migracion_le_da_el_perfil_a_las_cuentas_que_lo_deben(db):
    """**The accounts that already exist get the profile they were owed.**

    The migration creates the rows and touches nothing else: no row is
    changed and no row is deleted.
    """
    mod = importlib.import_module(
        "tienda.migrations.0014_el_perfil_de_cliente_llega_con_la_cuenta"
    )

    usuario = User.objects.create_user(username="ana.existente", password="secreta123")
    Customer.objects.create(user=usuario, alias="ana.existente", created_by=usuario)
    assert not PerfilCliente.objects.filter(user=usuario).exists()

    mod.crear_los_perfiles_que_faltan(django_apps, None)

    assert PerfilCliente.objects.filter(user=usuario).exists(), (
        "la migracion no le dio el perfil a una cuenta que ya era clienta"
    )


def test_la_migracion_no_toca_a_las_cuentas_que_no_son_clientas(db):
    """**And the accounts that are NOT clients stay without a profile.**

    The staff of a shop are not clients: a row that says "she is a
    client" would be a lie about them.
    """
    mod = importlib.import_module(
        "tienda.migrations.0014_el_perfil_de_cliente_llega_con_la_cuenta"
    )

    User.objects.create_user(username="solo.personal", password="secreta123")

    mod.crear_los_perfiles_que_faltan(django_apps, None)

    assert not PerfilCliente.objects.filter(user__username="solo.personal").exists()
