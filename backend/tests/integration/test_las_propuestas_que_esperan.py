"""Las propuestas que ESPERAN, y la tienda que las ve.

**El agujero que este archivo tapa.** La tienda preparaba un fiado y
dejaba la propuesta `pendiente`: la clienta la contestaba desde su
cuenta, pero la TIENDA no la veia en ninguna parte. Una pregunta que
nadie ve es una pregunta que nadie contesta - y la tienda se quedaba
esperando sin saber de quien.

**Y las dos respuestas que la tienda tiene.** Abrir la pantalla del
mostrador - donde la clienta lee la figura y la contesta - o cancelar
la propuesta: la tienda la retira y no hay deuda.

**La propiedad es la misma de las escrituras.** Un `dependiente` ve y
cancela SOLO las propuestas que preparo, y el dueno ve las de su
tienda enteras.
"""

from __future__ import annotations

import pytest

from tienda.models import FiadoPropuesto, Producto

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def owner(db, negocio):
    """The owner of the business, with her membership."""
    from tests.conftest import membresia

    membresia(negocio, negocio.user, "dueño")
    return negocio.user


@pytest.fixture
def dependiente(db, negocio):
    """A `dependiente` of the business: she operates the counter."""
    from django.contrib.auth.models import User

    from tests.conftest import membresia

    usuario = User.objects.create_user(username="dependiente", password="secreta123")
    membresia(negocio, usuario, "dependiente")
    return usuario


def _api(usuario, shop_id):
    """A client whose session names the shop AND signs the user in."""
    from django.contrib.auth import (
        BACKEND_SESSION_KEY,
        HASH_SESSION_KEY,
        SESSION_KEY,
    )
    from django.contrib.sessions.backends.db import SessionStore
    from rest_framework.test import APIClient

    sesion = SessionStore()
    sesion["shop_id"] = shop_id
    sesion[SESSION_KEY] = str(usuario.pk)
    sesion[BACKEND_SESSION_KEY] = "django.contrib.auth.backends.ModelBackend"
    sesion[HASH_SESSION_KEY] = usuario.get_session_auth_hash()
    sesion.save()

    api = APIClient()
    api.cookies["sessionid"] = sesion.session_key
    return api


def _preparar(api, cliente, producto, cantidad="2"):
    """The shop ASKS: it prepares the proposal and leaves it pending."""
    from django.urls import reverse

    respuesta = api.post(
        reverse("api:propuestas"),
        {
            "cliente_id": cliente.id,
            "lineas": [{"producto_id": producto.id, "cantidad": cantidad}],
        },
    )
    assert respuesta.status_code == 201, respuesta.content
    return respuesta.json()["id"]


# ---------------------------------------------------------------------------
# The list
# ---------------------------------------------------------------------------


def test_la_tienda_ve_las_propuestas_que_esperan(
    owner, negocio, crear_persona, db
):
    """**The shop sees the question it asked.**

    The client, the figure, the products, the day it was made and who
    made it: the person at the counter has to know WHAT she is being
    asked about and by whom.
    """
    from django.urls import reverse

    _, cliente = crear_persona("ana", alias="Ana", shop=negocio.shop)
    pan = Producto.objects.create(
        shop=negocio.shop, nombre="Pan", precio="1.20", unidad="unidad"
    )

    api = _api(owner, negocio.shop_id)
    _preparar(api, cliente, pan)

    respuesta = api.get(reverse("api:propuestas"))

    assert respuesta.status_code == 200, respuesta.content
    cuerpo = respuesta.json()
    assert len(cuerpo) == 1
    la_propuesta = cuerpo[0]
    assert la_propuesta["cliente"] == "Ana"
    assert la_propuesta["total"] == "2.40"
    assert la_propuesta["productos"] == ["Pan"]
    assert la_propuesta["preparada_por"] == "dueño"


def test_una_propuesta_respondida_no_espera(owner, negocio, crear_persona, db):
    """**A question that was answered is not a question anymore.**

    Only the `pendiente` ones wait: the client accepted it or refused
    it, and the shop already has the answer.
    """
    from django.urls import reverse

    from django.utils import timezone

    _, cliente = crear_persona("ana", alias="Ana", shop=negocio.shop)
    pan = Producto.objects.create(
        shop=negocio.shop, nombre="Pan", precio="1.20", unidad="unidad"
    )

    api = _api(owner, negocio.shop_id)
    la_id = _preparar(api, cliente, pan)

    # **El estado y su sello van juntos**: el modelo exige que una
    # propuesta aceptada tenga la hora de la confirmacion.
    FiadoPropuesto.objects.filter(id=la_id).update(
        estado="aceptado", confirmed_at=timezone.now()
    )

    respuesta = api.get(reverse("api:propuestas"))

    assert respuesta.status_code == 200
    assert respuesta.json() == []


def test_otro_negocio_no_aparece(owner, negocio, crear_persona, db):
    """**The list is of THIS shop.**

    A proposal of another shop is not found here - and it says nothing
    about it.
    """
    from django.urls import reverse

    from tienda import services
    from tienda.models import Shop

    otro = Shop.objects.create(name="Otra tienda")
    _, cliente = crear_persona("beto", alias="Beto", shop=otro)
    pan = Producto.objects.create(
        shop=otro, nombre="Pan", precio="1.20", unidad="unidad"
    )

    services.preparar_propuesta(
        otro.id,
        owner,
        customer=cliente,
        lineas=[{"producto_id": pan.id, "cantidad": "2"}],
    )

    api = _api(owner, negocio.shop_id)
    respuesta = api.get(reverse("api:propuestas"))

    assert respuesta.status_code == 200
    assert respuesta.json() == []


# ---------------------------------------------------------------------------
# The ownership
# ---------------------------------------------------------------------------


def test_el_dependiente_solo_ve_las_suyas(
    owner, dependiente, negocio, crear_persona, db
):
    """**The dependent reads the proposals IT prepared, and no other.**

    The ownership filter is the same one of the writes: the gate opens
    the route and the ownership guards the object.
    """
    from django.urls import reverse

    _, cliente = crear_persona("ana", alias="Ana", shop=negocio.shop)
    pan = Producto.objects.create(
        shop=negocio.shop, nombre="Pan", precio="1.20", unidad="unidad"
    )

    # La del dueño.
    _preparar(_api(owner, negocio.shop_id), cliente, pan)
    # Y la del dependiente.
    _preparar(_api(dependiente, negocio.shop_id), cliente, pan)

    respuesta = _api(dependiente, negocio.shop_id).get(reverse("api:propuestas"))

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert len(cuerpo) == 1
    assert cuerpo[0]["preparada_por"] == "dependiente"


def test_el_dependiente_no_ve_las_del_dueno(
    owner, dependiente, negocio, crear_persona, db
):
    """**And it does not see the owner's either.**

    The ownership filter is on the READ as well as on the writes: the
    dependent reads the proposals it prepared, and the owner's questions
    are not in its list - a list of questions it could not answer.

    **And the route refuses the cancelar of the owner's**: a 404 that
    does not confirm that the proposal exists.
    """
    from django.urls import reverse

    _, cliente = crear_persona("ana", alias="Ana", shop=negocio.shop)
    pan = Producto.objects.create(
        shop=negocio.shop, nombre="Pan", precio="1.20", unidad="unidad"
    )

    la_id = _preparar(_api(owner, negocio.shop_id), cliente, pan)

    api = _api(dependiente, negocio.shop_id)

    listado = api.get(reverse("api:propuestas"))
    assert listado.status_code == 200
    assert listado.json() == []

    cancelacion = api.post(
        reverse("api:propuesta_cancelar", args=[la_id]), {}, format="json"
    )
    assert cancelacion.status_code == 404


# ---------------------------------------------------------------------------
# The boundary
# ---------------------------------------------------------------------------


def test_la_persona_no_alcanza_las_propuestas(db, negocio, crear_persona):
    """**The staff's routes are the staff's.**

    A person's session carries no shop, and a route that needs one
    refuses it.
    """
    from django.urls import reverse

    from rest_framework.test import APIClient

    usuario, _ = crear_persona("ana", alias="Ana")

    api = APIClient()
    api.force_authenticate(usuario)

    respuesta = api.get(reverse("api:propuestas"))

    assert respuesta.status_code == 403
