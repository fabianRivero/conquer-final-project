"""The two logins and the two sign-outs - one door per audience.

The user asked for it, and the sentence is the contract:

> "/login deberia ser para que la persona se loguee a su cuenta, no para el
> logueo de personal. El logueo de personal deberia ser diferente."

So there are **two doors**, and each one belongs to one audience:

* `/login/` is the **person's** central account. It is public: the bundle
  is served before she has any session.
* `/<tienda_id>/login/` is the **business's** own staff login. It is
  reachable only by a person who is signed in to the central account and
  who holds a membership in that business.

And there are **two sign-outs**, and each one goes back to the door it
came from:

> "Si una cuenta se desloguea dela cuenta general, se redirige a /login;
> si se desloguea de una cuenta de negocio se redirige a /<tienda_id>/login"

**The business sign-out does not sign the person out.** The shop scope
leaves the session and the central account stays open - that is the only
reading under which the redirect the user asked for is reachable at all.

The `<tienda_id>` of the URL is the **business profile id**
(`PerfilTienda.id`): it is the id the selector already carries, and the
membership that holds the business credentials hangs off it.
"""

from __future__ import annotations

import json

import pytest
from django.contrib.auth.models import User
from django.contrib.sessions.backends.db import SessionStore
from django.test import Client
from django.urls import reverse
from rest_framework.test import APIClient

from tests.conftest import membresia
from tienda.models import PerfilTienda

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def persona(db):
    """A person with her own account - and with no shop at all."""
    return User.objects.create_user(username="ana", password="personal123")


@pytest.fixture
def negocio(db):
    """A business: a profile, its shop, and the owner as its member."""
    from tienda.models import Shop

    dueño = User.objects.create_user(username="dueño", password="personal123")
    shop = Shop.objects.create(name="Tienda de prueba")
    perfil = PerfilTienda.objects.create(
        user=dueño, nombre="Tienda de prueba", shop=shop
    )
    miembro = membresia(perfil, dueño, "dueño")
    miembro.establecer_credencial("caja-dueño", "negocio123")
    miembro.save(update_fields=["credencial_usuario", "credencial_clave"])
    return perfil


def _cliente_de_persona(usuario) -> Client:
    """A client carrying a PERSON's session: signed in, and no shop.

    `force_login` writes the session without a `shop_id`, and that
    absence is exactly what makes the session a person's.
    """
    cliente = Client()
    cliente.force_login(usuario)
    return cliente


def _cliente_de_negocio(usuario, perfil) -> Client:
    """A client carrying a BUSINESS session: signed in, and in a shop."""
    cliente = _cliente_de_persona(usuario)
    sesion = SessionStore(session_key=cliente.cookies["sessionid"].value)
    sesion["shop_id"] = perfil.shop_id
    sesion["perfil_tienda_id"] = perfil.id
    sesion.save()
    return cliente


def _sesion_de(cliente) -> SessionStore:
    return SessionStore(session_key=cliente.cookies["sessionid"].value)


def _cuerpo(respuesta) -> bytes:
    """The response's body, whatever kind of response it is.

    Django's `serve()` answers a `FileResponse`, which STREAMS: it has
    no `content` attribute, only `streaming_content`.
    """
    if hasattr(respuesta, "streaming_content"):
        return b"".join(respuesta.streaming_content)
    return respuesta.content


# ---------------------------------------------------------------------------
# A. The person's login
# ---------------------------------------------------------------------------


def test_el_login_es_la_puerta_de_la_persona():
    """`/login/` is the central account's own door.

    **It is public**: the bundle is served before she has any session,
    because a login page that asks for a session has no way to offer one.
    """
    assert reverse("login") == "/login/"

    cliente = Client()

    respuesta = cliente.get(reverse("login"))

    assert respuesta.status_code == 200
    assert b'<div id="root"' in _cuerpo(respuesta)


def test_el_login_de_la_persona_no_aborde_a_nadie():
    """The person's login and the legacy staff page are DIFFERENT routes.

    **One URL, one audience.** The legacy staff sign-in lives at
    `/tienda/login/`, and it says so: it is the migration path, for the
    staff who has no central account yet.
    """
    assert reverse("login_tienda") == "/tienda/login/"

    assert Client().get(reverse("login_tienda")).status_code == 200


def test_la_cuenta_redirige_al_login_sin_sesion_de_persona():
    """`/app/cuenta/` needs a person's session, and says where to get one.

    Without it there is nothing to show: the selector lists her
    businesses and the client page lists her debts.
    """
    respuesta = Client().get(reverse("app_cuenta"))

    assert respuesta.status_code == 302
    assert respuesta["Location"] == reverse("login")


def test_la_cuenta_sirve_el_bundle_con_sesion_de_persona(persona):
    """With a person's session, the account is served."""
    cliente = _cliente_de_persona(persona)

    respuesta = cliente.get(reverse("app_cuenta"))

    assert respuesta.status_code == 200


def test_la_pagina_de_negocios_redirige_al_login_sin_sesion_de_persona():
    """`/app/negocios/` needs a person's session, and says where to get one.

    **It is the account's audience**: the page lists HER businesses, and
    without her session there is nobody to list them for.
    """
    respuesta = Client().get(reverse("app_negocios"))

    assert respuesta.status_code == 302
    assert respuesta["Location"] == reverse("login")


def test_la_pagina_de_negocios_sirve_el_bundle_con_sesion_de_persona(persona):
    """With a person's session, the page is served."""
    cliente = _cliente_de_persona(persona)

    respuesta = cliente.get(reverse("app_negocios"))

    assert respuesta.status_code == 200
    # **And the cookie of the CSRF**, like every page with a session: the
    # page creates a business, and a mutation without the token is a
    # mutation the middleware refuses.
    assert "csrftoken" in respuesta.cookies


# ---------------------------------------------------------------------------
# B. The business's own login
# ---------------------------------------------------------------------------


def test_el_login_del_negocio_redirige_al_login_de_la_persona(negocio):
    """Without a person's session, the business's login is not reachable.

    **The business is entered from the central account**, and the route
    says so: the answer is the central login.
    """
    respuesta = Client().get(f"/{negocio.id}/login/")

    assert respuesta.status_code == 302
    assert respuesta["Location"] == reverse("login")


def test_el_login_del_negocio_redirige_a_la_cuenta_sin_membresia(
    negocio, persona
):
    """A person with no membership in that business cannot enter it.

    The credentials the form asks for belong to a membership of that
    business - the owner's and the dependent's alike - and to no other.
    """
    cliente = _cliente_de_persona(persona)

    respuesta = cliente.get(f"/{negocio.id}/login/")

    assert respuesta.status_code == 302
    assert respuesta["Location"] == reverse("app_cuenta")


def test_el_login_del_negocio_sirve_el_bundle_con_membresia(negocio):
    """The owner, who holds the membership, reaches the business's login."""
    cliente = _cliente_de_persona(negocio.user)

    respuesta = cliente.get(f"/{negocio.id}/login/")

    assert respuesta.status_code == 200


def test_el_dependiente_alcanza_el_login_del_negocio(negocio, db):
    """**The dependent too.**

    The business's credentials are per membership, and the dependent has
    his own: the guard asks for a membership, not for the owner's role.
    """
    dependiente = User.objects.create_user(
        username="ayudante", password="personal123"
    )
    membresia(negocio, dependiente, "dependiente")
    cliente = _cliente_de_persona(dependiente)

    respuesta = cliente.get(f"/{negocio.id}/login/")

    assert respuesta.status_code == 200


# ---------------------------------------------------------------------------
# C. The business sign-out
# ---------------------------------------------------------------------------


def test_salir_del_negocio_cierra_el_negocio_y_deja_la_cuenta(negocio):
    """`POST /api/v1/negocios/salir/` closes the BUSINESS.

    The shop scope leaves the session and the central account stays: the
    person is still signed in, and she can pick another business or read
    her client account.
    """
    cliente = APIClient()
    cliente.force_login(negocio.user)
    sesion = SessionStore(session_key=cliente.cookies["sessionid"].value)
    sesion["shop_id"] = negocio.shop_id
    sesion["perfil_tienda_id"] = negocio.id
    sesion.save()

    respuesta = cliente.post(reverse("api:negocio_salir"))

    assert respuesta.status_code == 200, respuesta.content
    assert respuesta.json()["redirigir"] == f"/{negocio.id}/login/"

    sesion = _sesion_de(cliente)
    assert sesion.get("shop_id") is None
    assert sesion.get("perfil_tienda_id") is None
    # The person is still signed in.
    assert sesion.get("_auth_user_id") == str(negocio.user_id)


def test_salir_del_negocio_exige_una_sesion_de_negocio(persona):
    """A person who is not in a shop has nothing to close."""
    cliente = APIClient()
    cliente.force_login(persona)

    respuesta = cliente.post(reverse("api:negocio_salir"))

    assert respuesta.status_code == 403


# ---------------------------------------------------------------------------
# D. The two sign-outs of the page route
# ---------------------------------------------------------------------------


def test_el_logout_de_la_pagina_cierra_la_sesion_entera(negocio):
    """The page route closes the WHOLE session.

    **The business's own sign-out is a different route** - the API's -
    and it is the one that leaves the person signed in. Two acts, two
    doors, and the route is what tells them apart: a session can hold
    the account and the business at the same time, and only the act
    says which one is being closed.
    """
    cliente = _cliente_de_negocio(negocio.user, negocio)

    respuesta = cliente.post(reverse("logout"))

    assert respuesta.status_code == 302
    assert respuesta["Location"] == reverse("login")

    sesion = _sesion_de(cliente)
    assert sesion.get("_auth_user_id") is None
    assert sesion.get("shop_id") is None


def test_el_logout_de_la_cuenta_vuelve_al_login_de_la_persona(persona):
    """Signing out of the central account goes back to `/login/`."""
    cliente = _cliente_de_persona(persona)

    respuesta = cliente.post(reverse("logout"))

    assert respuesta.status_code == 302
    assert respuesta["Location"] == reverse("login")

    sesion = _sesion_de(cliente)
    assert sesion.get("_auth_user_id") is None


def test_el_logout_de_la_cuenta_cierra_tambien_el_negocio(negocio):
    """The central sign-out closes everything: the person and the shop.

    **It is the whole session**, because the person is what was signed
    out of.
    """
    cliente = _cliente_de_negocio(negocio.user, negocio)

    respuesta = cliente.post(reverse("logout"))

    assert respuesta.status_code == 302
    assert respuesta["Location"] == reverse("login")

    sesion = _sesion_de(cliente)
    assert sesion.get("_auth_user_id") is None
    assert sesion.get("shop_id") is None


# ---------------------------------------------------------------------------
# E. The CSRF cookie the SPA's writes need
# ---------------------------------------------------------------------------


def test_la_superficie_con_sesion_entrega_la_cookie_csrf(persona, negocio):
    """**Without this cookie the SPA cannot write anything.**

    The middleware refuses an unsafe request with no CSRF cookie, and a
    page that never asks for the token never gets it: the sign-in of a
    business, the close of the day, the staff's high - every mutation
    was unreachable from the browser.
    """
    cliente = _cliente_de_persona(persona)

    assert "csrftoken" in cliente.get(reverse("app_cuenta")).cookies

    del_negocio = _cliente_de_persona(negocio.user)
    assert "csrftoken" in del_negocio.get(f"/{negocio.id}/login/").cookies


def test_la_superficie_del_cliente_no_entrega_la_cookie_csrf():
    """The client's page has no session, so it has nothing to protect.

    **The token is a cookie, and the cookie is the session's business.**
    """
    respuesta = Client().get(reverse("app_cliente"))

    assert "csrftoken" not in respuesta.cookies


def test_el_ambito_obsoleto_no_engaña_al_cierre(db):
    """The sign-out answers with the business that was REALLY closed.

    **The scope is ONE business**, and the legacy sign-in can open
    another one: the keys of the previous business must not survive it.
    A scope that says "shop B" while it still names the profile of shop
    A is a lie, and the sign-out would send the person back to a
    business she is not in.
    """
    from tienda.models import Shop

    dueño = User.objects.create_user(username="dos", password="personal123")

    # The business the LEGACY sign-in picks: the first membership, the
    # one with the lowest profile id.
    shop_b = Shop.objects.create(name="Negocio B")
    perfil_b = PerfilTienda.objects.create(
        user=dueño, nombre="Negocio B", shop=shop_b
    )
    miembro_b = membresia(perfil_b, dueño, "dueño")
    miembro_b.establecer_credencial("caja-b", "negocio123")
    miembro_b.save(update_fields=["credencial_usuario", "credencial_clave"])

    # The business the NEW door opens.
    shop_a = Shop.objects.create(name="Negocio A")
    perfil_a = PerfilTienda.objects.create(
        user=dueño, nombre="Negocio A", shop=shop_a
    )
    miembro_a = membresia(perfil_a, dueño, "dueño")
    miembro_a.establecer_credencial("caja-a", "negocio123")
    miembro_a.save(update_fields=["credencial_usuario", "credencial_clave"])

    cliente = Client()
    cliente.post(
        reverse("api:cuenta_login"),
        json.dumps({"username": "dos", "password": "personal123"}),
        content_type="application/json",
    )

    # The new door opens A.
    respuesta = cliente.post(
        reverse("api:negocio_entrar"),
        json.dumps(
            {
                "perfil_tienda": perfil_a.id,
                "usuario": "caja-a",
                "clave": "negocio123",
            }
        ),
        content_type="application/json",
    )
    assert respuesta.status_code == 200, respuesta.content

    # The legacy sign-in opens B - the first membership's shop.
    respuesta = cliente.post(
        reverse("login_tienda"),
        {"username": "dos", "password": "personal123"},
    )
    assert respuesta.status_code in (302, 303), respuesta.content

    sesion = _sesion_de(cliente)
    assert sesion.get("shop_id") == shop_b.id
    # **And the keys of A are gone.**
    assert sesion.get("perfil_tienda_id") is None
    assert sesion.get("miembro_tienda_id") is None

    # The sign-out answers with B - the business that was closed.
    respuesta = cliente.post(
        reverse("api:negocio_salir"),
        "{}",
        content_type="application/json",
    )
    assert respuesta.status_code == 200, respuesta.content
    assert respuesta.json()["redirigir"] == f"/{perfil_b.id}/login/"


# ---------------------------------------------------------------------------
# F. The whole flow, with the CSRF checks ON
# ---------------------------------------------------------------------------


def test_el_flujo_completo_funciona_con_el_csrf_de_verdad(negocio):
    """The whole path, with the CSRF checks **ON**.

    **The browser enforces them, and the test client can too**
    (`enforce_csrf_checks=True`). A flow that works with the checks off
    and fails with them on is a flow that does not work - and that is
    exactly how the SPA's writes were unreachable until the pages with
    a session began to hand out the cookie.
    """
    cliente = Client(enforce_csrf_checks=True)

    # 1. The person's door.
    assert cliente.get("/login/").status_code == 200

    # 2. She signs in. The route declares no authentication class, so
    #    there is no session to protect and no token to send.
    respuesta = cliente.post(
        reverse("api:cuenta_login"),
        json.dumps(
            {"username": negocio.user.username, "password": "personal123"}
        ),
        content_type="application/json",
    )
    assert respuesta.status_code == 200, respuesta.content

    # 3. The account is served, and it brings the CSRF cookie with it.
    assert cliente.get(reverse("app_cuenta")).status_code == 200
    assert "csrftoken" in cliente.cookies
    token = cliente.cookies["csrftoken"].value

    # 4. The business's own door.
    assert cliente.get(f"/{negocio.id}/login/").status_code == 200

    # 5. The business's credentials, **with the token**.
    respuesta = cliente.post(
        reverse("api:negocio_entrar"),
        json.dumps(
            {
                "perfil_tienda": negocio.id,
                "usuario": "caja-dueño",
                "clave": "negocio123",
            }
        ),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert respuesta.status_code == 200, respuesta.content

    # 6. The board.
    assert cliente.get(reverse("app_posicion")).status_code == 200

    # 7. Leaving the business closes the shop and keeps the person.
    respuesta = cliente.post(
        reverse("api:negocio_salir"),
        "{}",
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert respuesta.status_code == 200, respuesta.content
    assert respuesta.json()["redirigir"] == f"/{negocio.id}/login/"

    sesion = _sesion_de(cliente)
    assert sesion.get("shop_id") is None
    assert sesion.get("_auth_user_id") is not None
