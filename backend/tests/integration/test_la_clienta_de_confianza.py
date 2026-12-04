"""The trusted client: who can get a new fiado, and who cannot.

**The shop asks; the client answers.** A client who is not a TRUSTED
client of the shop does not get new credit, and the domain says it
with a scoped 404 - `cliente_de_la_tienda` only finds a client whose
link is `aceptado`. And "quitar" is not the end of the story: the
owner may ask again, and the link goes back to the question.

The frontend is TypeScript and React, and its own tests would need a
JavaScript test runner that the plan does not name - so the contract
that matters is asserted here, against the sources the frontend ships,
exactly like `test_interfaz_de_negocio.py` asserts the modal and the
notices. **The rules are read as CODE**: the comments and the docstrings
are removed first, so a docstring that mentions a rule cannot make the
assertion pass for the wrong reason.

* **the list does not offer the credit the book refuses** (S1);
* **the form asks for the USERNAME** of the person, and says the
  refusal in words (S2);
* **a removed client is NOT FOUND** by the proposal route, and **she
  stays on the list with her debts** (S3, S6);
* **the owner may ask again**, and the link goes back to `pendiente` -
  the consent does not come back by itself (S4).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
FRONTEND = REPO / "frontend"
SRC = FRONTEND / "src"

pytestmark = pytest.mark.integration


def _codigo(fichero: Path) -> str:
    """The file's CODE, with the comments and the docstrings removed.

    The contract is about the source that RUNS, not about the prose that
    explains it - and a check that can only pass is not a check.
    """
    texto = fichero.read_text(encoding="utf-8")
    texto = re.sub(r"/\*.*?\*/", "", texto, flags=re.S)
    texto = re.sub(r"^\s*//.*$", "", texto, flags=re.M)
    return texto


def _cuerpo(codigo: str, declaracion: str) -> str:
    """The body of a declaration, with its braces matched.

    **A test that reads a whole file cannot tell WHICH function wrote
    what**: the assertion would pass because somebody else wrote it. So
    the body is cut out first, and the assertion is about that body.

    **The parameters are not the body**: the first brace of a
    declaration with destructured parameters is the one of the
    parameters, and the body of such a declaration is the brace that
    comes after them.
    """
    inicio = codigo.index(declaracion)
    parametros = codigo.index("(", inicio)
    nivel = 0
    cuerpo = -1
    for indice in range(parametros, len(codigo)):
        if codigo[indice] == "(":
            nivel += 1
        elif codigo[indice] == ")":
            nivel -= 1
            if nivel == 0:
                cuerpo = codigo.index("{", indice)
                break
    if cuerpo < 0:
        raise AssertionError(f"no se pudo cerrar los parametros de {declaracion}")

    nivel = 0
    for indice in range(cuerpo, len(codigo)):
        if codigo[indice] == "{":
            nivel += 1
        elif codigo[indice] == "}":
            nivel -= 1
            if nivel == 0:
                return codigo[cuerpo:indice]
    raise AssertionError(f"no se pudo cortar el cuerpo de {declaracion}")


def _modal() -> str:
    """The CODE of the manager of the clients, where the modal lives."""
    return _codigo(SRC / "surfaces" / "NegocioLista.tsx")


# ---------------------------------------------------------------------------
# S1 - the list does not offer the credit the book refuses
# ---------------------------------------------------------------------------


def test_el_fiado_nuevo_es_solo_para_las_clientas_de_confianza():
    """**A client who is not trusted gets NO new credit - and the list
    does not offer it.**

    "Quitar" takes the confidence away: the modal of the removal says
    it ("Se le quitan los fiados futuros"), and the domain says it
    with a scoped 404 - `cliente_de_la_tienda` only finds a client
    whose link is `aceptado`. So the list does not draw the door to a
    fiado that cannot exist.

    **And she stays on the list with her debts** (S6): the client who
    still owes is not taken off the list, and not with the door to a
    credit she cannot have.

    **The button is drawn ONCE, inside the guard.** A test that only
    looked for the word would pass against a button that is drawn
    twice - once for everybody and once for the trusted ones - and
    that is exactly the defect this is about.
    """
    codigo = _modal()

    gestor = _cuerpo(codigo, "function GestorClientes")
    # **The guard is the state of the link.**
    guard = 'cliente.estado === "aceptado"'
    assert guard in gestor
    # **The button is drawn ONCE.**
    assert gestor.count("Nuevo fiado") == 1
    # **And it is drawn INSIDE the guard, not next to it.**
    assert gestor.index(guard) < gestor.index("Nuevo fiado")


# ---------------------------------------------------------------------------
# S2 - the form asks for the USERNAME, and says the refusal in words
# ---------------------------------------------------------------------------


def test_el_registro_de_la_clienta_pide_el_usuario():
    """**The form asks for the USERNAME of the person**, and not for the
    alias the shop calls her: the person is ONE row, and two shops may
    call her differently.

    **And the refusal is said in the words of a person**: the server
    sends the fixed human message of the code, and the interface shows
    it instead of the code itself.
    """
    codigo = _modal()

    registrar = _cuerpo(codigo, "function RegistrarCliente")
    assert "Usuario de la clienta" in registrar
    assert "detail" in registrar


def test_una_clienta_que_no_existe_no_se_registra(owner, negocio, db):
    """**A person the shop does not know cannot be registered.**

    The form asks for the USERNAME of the person, and the refusal says
    so in words: the code is `cliente_no_existe` and the message names
    the USERNAME, because the alias is the shop's name for her and two
    shops may call the same person differently.
    """
    from django.urls import reverse

    from tienda.api import exceptions

    api = _api(owner, negocio.shop_id)
    respuesta = api.post(reverse("api:negocio_clientes"), {"usuario": "ana"})
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo_error"] == "cliente_no_existe"

    # **And the message names the USER, not the alias.**
    assert "usuario" in exceptions.CODIGOS_ERROR["cliente_no_existe"]
    assert "alias" not in exceptions.CODIGOS_ERROR["cliente_no_existe"]


# ---------------------------------------------------------------------------
# S3 and S4 - the domain of the link
# ---------------------------------------------------------------------------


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


@pytest.fixture
def owner(db, negocio):
    """The owner of the business, with her membership."""
    from tests.conftest import membresia

    membresia(negocio, negocio.user, "dueño")
    return negocio.user


def _deuda(cliente, usuario, tienda, importe="10.00"):
    """One charge, so the client owes something and stays on the list."""
    from decimal import Decimal

    from django.utils import timezone

    from tienda.models import LedgerEntry

    return LedgerEntry.objects.create(
        shop=tienda,
        customer=cliente,
        user=usuario,
        kind="cargo",
        amount=Decimal(importe),
        occurred_at=timezone.now(),
    )


def test_una_clienta_quitada_no_puede_tener_un_fiado_nuevo(
    owner, negocio, crear_persona, db
):
    """**A removed client is NOT FOUND by the proposal route.**

    The confidence is gone: the link is `eliminado`, and a client the
    shop does not trust any more does not get new credit. The refusal
    is a **scoped 404** - the same answer a client of another shop
    gets, so the request cannot learn that she exists.

    **And she stays on the list with her debts** (S6): she is not
    taken off it, and she does not get credit either.
    """
    from django.urls import reverse

    from tienda.models import Producto

    _, cliente = crear_persona("ana", alias="Ana", shop=negocio.shop)
    _deuda(cliente, owner, negocio.shop)

    api = _api(owner, negocio.shop_id)
    quitar = api.delete(reverse("api:negocio_cliente", args=[cliente.id]))
    assert quitar.status_code == 200
    assert quitar.json()["estado"] == "eliminado"
    # **She is still on the list - with her debt.**
    lista = api.get(reverse("api:negocio_clientes")).json()
    assert [fila["id"] for fila in lista] == [cliente.id]

    pan = Producto.objects.create(
        shop=negocio.shop, nombre="Pan", precio="1.20", unidad="unidad"
    )
    respuesta = api.post(
        reverse("api:propuestas"),
        {
            "cliente_id": cliente.id,
            "lineas": [{"producto_id": pan.id, "cantidad": "1"}],
        },
    )

    assert respuesta.status_code == 404


def test_una_clienta_quitada_puede_volver_a_ser_de_confianza(
    owner, negocio, crear_persona, db
):
    """**The owner may ask again, and the link goes back to the QUESTION.**

    "Quitar" takes the confidence away, and it is not the end of the
    story: the owner can ask again, and the link is born `pendiente`
    once more. **The consent does not come back by itself** - the
    client has to answer again, from her own account, and only then is
    she a trusted client of the shop again.

    **And her debts never moved**: the book is append-only, and the
    removal took the trust away and not the debt.
    """
    from django.urls import reverse

    from tienda.models import Vinculo

    _, cliente = crear_persona("ana", alias="Ana", shop=negocio.shop)
    _deuda(cliente, owner, negocio.shop)

    api = _api(owner, negocio.shop_id)
    quitar = api.delete(reverse("api:negocio_cliente", args=[cliente.id]))
    assert quitar.json()["estado"] == "eliminado"

    # **The owner asks again - by the USERNAME of the person.**
    pedir = api.post(reverse("api:negocio_clientes"), {"usuario": "ana"})
    assert pedir.status_code == 201
    assert pedir.json()["estado"] == "pendiente"

    vinculo = Vinculo.objects.get(cliente=cliente, tienda=negocio.shop)
    assert vinculo.estado == "pendiente"
    # **And the removal's marks are gone.**
    assert vinculo.eliminado_at is None

    # **The client answers from her own account.**
    from django.contrib.auth import (
        BACKEND_SESSION_KEY,
        HASH_SESSION_KEY,
        SESSION_KEY,
    )
    from django.contrib.sessions.backends.db import SessionStore
    from rest_framework.test import APIClient

    sesion = SessionStore()
    sesion[SESSION_KEY] = str(cliente.user.pk)
    sesion[BACKEND_SESSION_KEY] = "django.contrib.auth.backends.ModelBackend"
    sesion[HASH_SESSION_KEY] = cliente.user.get_session_auth_hash()
    sesion.save()

    suya = APIClient()
    suya.cookies["sessionid"] = sesion.session_key
    aceptar = suya.post(
        reverse("api:cuenta_vinculo_aceptar"), {"vinculo_id": vinculo.id}
    )
    assert aceptar.status_code == 200
    assert aceptar.json()["estado"] == "aceptado"

    vinculo.refresh_from_db()
    assert vinculo.estado == "aceptado"
