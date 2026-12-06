"""The fiado of a client: several products, a summary and its two buttons.

The modal of the business interface is the ONE modal of the application,
and it reports through the ONE notices component. What is asserted here
is the contract of the act that is NEW: **the fiado of a client with
more than one product**, read back to the person before it is written.

The frontend is TypeScript and React, and its own tests would need a
JavaScript test runner that the plan does not name - so the contract
that matters is asserted here, against the sources the frontend ships,
exactly like `test_interfaz_de_negocio.py` asserts the modal and the
notices. **The rules are read as CODE**: the comments and the docstrings
are removed first, so a docstring that mentions a rule cannot make the
assertion pass for the wrong reason.

* **the fiado takes SEVERAL products**, and they can be taken out while
  it is written (S1);
* **"Guardar" shows the summary** in the SAME modal, with the two
  buttons - propose and go back to edit - and writes NOTHING (S2);
* **going back to the editing keeps the products** that were chosen (S3);
* **a cancelled fiado leaves NOTHING in memory** about it (S4);
* **the proposal reports itself** through the notices (S5);
* **the money of the summary is the money of the book**: the server
  takes the several lines of one proposal and adds them up the way the
  summary shows them (S6).

**And the shop ASKS: the CLIENT confirms.** The flow of the business
interface prepares the proposal and leaves it `pendiente` - it does not
confirm it. The charge is born at HER answer, in her own account, and a
shop that confirmed on its own would write a debt the client never saw.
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
# S1 - the fiado takes SEVERAL products, and they can be taken out
# ---------------------------------------------------------------------------


def test_el_fiado_toma_varios_productos():
    """**The lines of the fiado are a LIST.**

    The modal used to hold ONE product and ONE quantity: a fiado is a
    list of lines, and a form that can hold one line is a form that
    cannot hold a fiado.
    """
    codigo = _modal()

    assert "interface LineaFiado" in codigo
    assert "useState<LineaFiado[]>" in codigo
    # **A product and a quantity per line.**
    assert "producto_id" in codigo
    assert "cantidad" in codigo


def test_los_productos_se_agregan_y_se_quitan():
    """**A line is added, and a line is taken out.**

    A list that can only grow is not a list: the person at the counter
    adds what the client took and takes out what she did not.
    """
    codigo = _modal()

    # **A line is added.**
    assert "function agregarLinea" in codigo
    assert "Agregar producto" in codigo
    # **And a line is taken out.**
    assert "function quitarLinea" in codigo
    assert "Quitar" in codigo


def test_el_fiado_manda_todas_sus_lineas_al_servidor():
    """**Every line of the fiado reaches the proposal.**

    The endpoint takes a LIST of lines and always has: the modal is the
    one that used to send a single one.
    """
    codigo = _modal()

    proponer = _cuerpo(codigo, "async function proponer")
    assert "staff.prepararPropuesta" in proponer
    assert "lineas.map(" in proponer
    assert "producto_id: linea.producto_id" in proponer
    assert "cantidad: linea.cantidad" in proponer


# ---------------------------------------------------------------------------
# S2 - "Guardar" shows the summary, in the same modal, with two buttons
# ---------------------------------------------------------------------------


def test_el_guardar_muestra_el_resumen_en_el_mismo_modal():
    """**The modal has TWO views, and "Guardar" opens the second one.**

    The summary is in the SAME modal and not in a page of its own: the
    person is deciding about one fiado, and a decision that changes the
    screen is a decision that loses the thread.
    """
    codigo = _modal()

    # **The two views.**
    assert '"edicion"' in codigo
    assert '"resumen"' in codigo
    # **And "Guardar" is the one that opens the summary.**
    assert 'setVista("resumen")' in codigo


def test_el_resumen_tiene_los_dos_botones():
    """**Propose, and go back to edit.**

    They are the two answers to the same question - "is this the fiado?"
    - and a summary with one button is a question with no way of
    answering it.
    """
    codigo = _modal()

    assert "Proponer a la clienta" in codigo
    assert "Volver a editar" in codigo
    # **And they are two DIFFERENT acts**: one proposes and one goes
    # back, and not both of them at once.
    assert "volverAEditar" in codigo


def test_el_resumen_dice_como_queda_el_fiado():
    """**The summary shows the lines and the total of the fiado.**

    A figure nobody can see broken down is not a figure anybody
    confirmed.
    """
    codigo = _modal()

    assert "fiado-resumen" in codigo
    assert "Total del fiado" in codigo
    # **Every line of the fiado is in the summary.**
    assert "resumen.filas.map(" in codigo


def test_el_guardar_no_escribe_nada_en_el_libro():
    """**The draft is not a charge.**

    A charge is born at the CONFIRMATION of a proposal (ADR-19), and
    the summary is the figure that is asked to be confirmed: so the
    draft is READ BACK first and the write happens after. A "Guardar"
    that wrote would be the shop writing the debt on its own, and the
    client would find it already owed.
    """
    codigo = _modal()

    guardar = _cuerpo(codigo, "function prepararResumen")
    assert 'setVista("resumen")' in guardar
    assert "prepararPropuesta" not in guardar
    assert "confirmarPropuesta" not in guardar


def test_la_tienda_pregunta_y_la_clienta_contesta():
    """**The shop prepares, and the CLIENT confirms it.**

    The flow of the business interface prepares the proposal and leaves
    it `pendiente`: it does NOT confirm it. The charge is born at her
    answer, in her own account - and a shop that confirmed on its own
    would write a debt the client never saw, and would find it already
    owed in her account instead of a question she can answer.
    """
    codigo = _modal()

    proponer = _cuerpo(codigo, "async function proponer")
    assert "staff.prepararPropuesta" in proponer
    # **And it does not confirm it.**
    assert "staff.confirmarPropuesta" not in proponer
    # **And the notice says that the answer is hers.**
    assert "La clienta lo confirma en su cuenta." in proponer


# ---------------------------------------------------------------------------
# S3 - going back to the editing keeps the products
# ---------------------------------------------------------------------------


def test_volver_a_editar_conserva_los_productos():
    """**Going back is a change of VIEW and not of the fiado.**

    The fiado is not written yet, so the lines that were chosen are
    still there: a person who reads the summary and changes her mind
    comes back to the lines she had, and not to an empty form.
    """
    codigo = _modal()

    volver = _cuerpo(codigo, "function volverAEditar")
    assert 'setVista("edicion")' in volver
    # **The lines are NOT touched.**
    assert "setLineas" not in volver
    assert "setProductos" not in volver


# ---------------------------------------------------------------------------
# S4 - a cancelled fiado leaves nothing in memory
# ---------------------------------------------------------------------------


def test_el_fiado_cancelado_no_deja_rastro():
    """**A cancelled fiado leaves NOTHING about itself.**

    The products that were chosen for a fiado that was not made are
    emptied, and the modal is unmounted when it closes - so not even
    React keeps a trace of them.
    """
    codigo = _modal()

    cancelar = _cuerpo(codigo, "function cancelar")
    # **The lines are emptied.**
    assert "setLineas([])" in cancelar
    # **And the view goes back to the beginning.**
    assert 'setVista("edicion")' in cancelar
    # **And the modal closes.**
    assert "onCerrar()" in cancelar


def test_el_modal_del_fiado_se_desmonta_al_cerrarse():
    """**The modal of the fiado is NOT kept mounted with its state.**

    A modal that stays mounted is a modal that keeps its lines, and the
    next client of the shop would open a fiado with somebody else's
    products in it.
    """
    codigo = _modal()

    gestor = _cuerpo(codigo, "function GestorClientes")
    assert "fiadoPara ? (" in gestor
    assert "setFiadoPara(null)" in gestor


# ---------------------------------------------------------------------------
# S5 - the proposal reports itself through the notices
# ---------------------------------------------------------------------------


def test_la_propuesta_avisa_por_los_avisos_del_sistema():
    """**The action says what it did - and it says it through the
    system's notices.**

    The success and the failure, and not a line of text inside the
    flow (S2).
    """
    codigo = _modal()

    proponer = _cuerpo(codigo, "async function proponer")
    assert "avisos.exito(" in proponer
    assert "avisos.error(" in proponer
    # **And they are the SYSTEM's notices.**
    assert "useAvisos" in codigo


# ---------------------------------------------------------------------------
# S6 - the money of the summary is the money of the book
# ---------------------------------------------------------------------------


def test_el_refuso_del_servidor_se_explica():
    """**A 404 is explained, and not left as a mystery.**

    The proposal route answers a scoped 404 when the client is not a
    trusted client of the shop, and the person is told what it means -
    the usual reason is that the owner removed her while the modal was
    open.
    """
    codigo = _modal()

    proponer = _cuerpo(codigo, "async function proponer")
    assert "404" in proponer
    assert "no es de confianza" in proponer


def test_el_dinero_del_resumen_se_calcula_con_numeros_enteros():
    """**The figure of the summary is computed with INTEGERS.**

    The server adds the lines up with `Decimal`, and a float in the
    browser is not the same arithmetic as a `Decimal` in the server: 3
    x 1.15 is 3.4499999999999997 in JavaScript and 3.45 in Python. So
    the browser multiplies integers and rounds by itself, with the
    server's own rule.
    """
    codigo = _codigo(SRC / "formato.ts")

    assert "BigInt" in codigo
    # **And never with a float.**
    assert "parseFloat" not in codigo
    # **The helper is the one the modal uses.**
    assert "export function totalDeLinea" in codigo
    assert "export function totalDeLineas" in codigo
    assert "totalDeLinea" in _modal()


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


def test_el_servidor_toma_varias_lineas_de_un_fiado(
    owner, negocio, crear_persona, db
):
    """**The proposal takes SEVERAL lines, and its total is the sum of
    the ROUNDED line totals.**

    That is the arithmetic the summary shows: 3 x 1.15 is 3.45 and 2 x
    0.90 is 1.80, and the fiado is 5.25 - the sum of what the summary
    shows line by line, and not the sum of the products.
    """
    from django.urls import reverse

    from tienda.models import Producto

    _, cliente = crear_persona("ana", alias="Ana", shop=negocio.shop)
    pan = Producto.objects.create(
        shop=negocio.shop, nombre="Pan", precio="1.15", unidad="unidad"
    )
    leche = Producto.objects.create(
        shop=negocio.shop, nombre="Leche", precio="0.90", unidad="unidad"
    )

    api = _api(owner, negocio.shop_id)
    respuesta = api.post(
        reverse("api:propuestas"),
        {
            "cliente_id": cliente.id,
            "lineas": [
                {"producto_id": pan.id, "cantidad": "3"},
                {"producto_id": leche.id, "cantidad": "2"},
            ],
        },
    )

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert len(cuerpo["lineas"]) == 2
    assert [linea["total"] for linea in cuerpo["lineas"]] == ["3.45", "1.80"]
    assert cuerpo["total"] == "5.25"


def test_el_servidor_redondea_cada_linea_antes_de_sumarla(
    owner, negocio, crear_persona, db
):
    """**The rounding is of the LINE, and it is half up.**

    3 x 1.15 is 3.45 and not 3.4499999999999997: the rounding is the
    one the domain applies to each line (`domain/charges.py`), and the
    total is the sum of the ROUNDED lines.
    """
    from django.urls import reverse

    from tienda.models import Producto

    _, cliente = crear_persona("ana", alias="Ana", shop=negocio.shop)
    pan = Producto.objects.create(
        shop=negocio.shop, nombre="Pan", precio="1.15", unidad="unidad"
    )
    leche = Producto.objects.create(
        shop=negocio.shop, nombre="Leche", precio="0.10", unidad="unidad"
    )

    api = _api(owner, negocio.shop_id)
    respuesta = api.post(
        reverse("api:propuestas"),
        {
            "cliente_id": cliente.id,
            "lineas": [
                {"producto_id": pan.id, "cantidad": "3"},
                {"producto_id": leche.id, "cantidad": "1"},
            ],
        },
    )

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert [linea["total"] for linea in cuerpo["lineas"]] == ["3.45", "0.10"]
    assert cuerpo["total"] == "3.55"


def test_el_servidor_refusa_una_linea_sin_cantidad(owner, negocio, crear_persona, db):
    """**A quantity of zero is not a line.**

    The browser refuses it before the request leaves, and the server
    refuses it too: `importe_no_positivo`.
    """
    from django.urls import reverse

    from tienda.models import Producto

    _, cliente = crear_persona("ana", alias="Ana", shop=negocio.shop)
    pan = Producto.objects.create(
        shop=negocio.shop, nombre="Pan", precio="1.15", unidad="unidad"
    )

    api = _api(owner, negocio.shop_id)
    respuesta = api.post(
        reverse("api:propuestas"),
        {
            "cliente_id": cliente.id,
            "lineas": [{"producto_id": pan.id, "cantidad": "0"}],
        },
    )

    assert respuesta.status_code == 422
    assert respuesta.json()["codigo_error"] == "importe_no_positivo"
