"""The contract of the business interface, asserted from the BACKEND's side.

The frontend is TypeScript and React, and its own tests would need a
JavaScript test runner that the plan does not name - so the contract
that matters is asserted here, against the sources the frontend ships.
The rules are read as **code**: the comments and the docstrings are
removed first, so a docstring that mentions a rule cannot make the
assertion pass for the wrong reason.

What is asserted here is the CONTRACT the design fixes, and not the
pixels:

* **there is ONE modal** for the whole application, and it is a real
  dialog (S1);
* **there is ONE notices component**, and it keeps the notice ten
  seconds at the top left (S2);
* the business interface has its route, its header and its four blocks
  (S3, S8, S9);
* the menu of the business's profile opens the options manager and the
  sign-out's confirmation (S4, S7).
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


def _tsx() -> list[Path]:
    """Every TSX file of the frontend."""
    return sorted(SRC.rglob("*.tsx"))


# ---------------------------------------------------------------------------
# S1 - one modal for the whole application
# ---------------------------------------------------------------------------


def test_hay_un_solo_modal_en_la_aplicacion():
    """**There is ONE modal, and it is `Modal.tsx`.**

    A modal that exists twice is a modal that changes once and forgets
    the other. The rule is not "the modal exists" - it is "no second
    dialog was invented": so the assertion counts the files that
    DECLARE a dialog, and it reads the code and not the prose, because a
    docstring that says `role="dialog"` is not a dialog.
    """
    declaradores = [
        fichero for fichero in _tsx() if 'role="dialog"' in _codigo(fichero)
    ]

    assert len(declaradores) == 1, (
        "la aplicacion declara mas de un modal: "
        + ", ".join(fichero.name for fichero in declaradores)
    )
    assert declaradores[0].name == "Modal.tsx"


def test_el_modal_se_ofrece_en_el_barril():
    """The modal is exported by the barrel of the components.

    A component that exists and is not exported is a component nobody
    can use, and the rule "one modal for the whole application" is only
    true if the ONE is reachable.
    """
    barril = (SRC / "components" / "index.ts").read_text(encoding="utf-8")
    assert 'export { Modal } from "./Modal";' in barril


def test_el_modal_es_un_dialogo_real():
    """**It announces itself as a dialog, and it is labelled.**

    `role="dialog"` and `aria-modal="true"` are what tell the reader
    that the thing over the page is a dialog and not a decoration, and
    `aria-labelledby` is what gives it its name - the title, and not
    the file it came from.
    """
    codigo = _codigo(SRC / "components" / "Modal.tsx")

    assert 'role="dialog"' in codigo
    assert 'aria-modal="true"' in codigo
    assert "aria-labelledby" in codigo
    assert "aria-describedby" in codigo
    # The title is what labels it, and the title is a prop.
    assert "titulo: string" in codigo


def test_el_modal_se_cierra_con_el_teclado_y_con_el_fondo():
    """**`Escape` closes it, and a click on the backdrop closes it.**

    The two ways out that do not need the mouse are the two that a
    person who does not use the mouse needs. The backdrop is a SIBLING
    of the box and not its parent, so a click on the modal does not
    close it.
    """
    codigo = _codigo(SRC / "components" / "Modal.tsx")

    assert '"Escape"' in codigo
    assert "modal-fondo" in codigo
    assert "onClick={onCerrar}" in codigo
    # The backdrop is not the parent of the box.
    assert 'className="modal-fondo" onClick={onCerrar}' in codigo


def test_el_modal_va_en_un_portal_y_toma_el_foco():
    """**It is over the page, and the focus belongs to it while it is.**

    A modal that is a child of the thing it covers inherits its
    clipping and its stacking context. And a dialog that leaves the
    focus on the page behind is a dialog the keyboard walks out of.
    """
    codigo = _codigo(SRC / "components" / "Modal.tsx")

    assert "createPortal" in codigo
    assert "document.body" in codigo
    # The focus goes in, and it comes back to the button that opened it.
    assert "disparoRef" in codigo
    assert 'evento.key !== "Tab"' in codigo


def test_el_modal_bloquea_el_desplazamiento_de_la_pagina():
    """The page behind does not scroll while the modal is over it.

    The lock is a CLASS, so the stylesheet owns it and the component
    only says when it is on.
    """
    codigo = _codigo(SRC / "components" / "Modal.tsx")
    assert "modal-abierto" in codigo

    estilos = (FRONTEND / "src" / "styles" / "_modal.scss").read_text(
        encoding="utf-8"
    )
    assert "body.modal-abierto" in estilos


def test_el_modal_tiene_su_propia_hoja_de_estilos():
    """**The modal is in a portal, so it declares its own shell.**

    Without a shell of its own its buttons would be unstyled and its
    fields would be square - the page's shells are the page's, and the
    modal is outside them.
    """
    estilos = FRONTEND / "src" / "styles" / "_modal.scss"
    assert estilos.exists()

    indice = (FRONTEND / "src" / "styles" / "index.scss").read_text(encoding="utf-8")
    assert '@use "modal";' in indice

    codigo = estilos.read_text(encoding="utf-8")
    assert ".modal-caja button" in codigo
    assert ".modal-caja input" in codigo


# ---------------------------------------------------------------------------
# S2 - one notices component for the whole application
# ---------------------------------------------------------------------------


def test_los_avisos_duran_diez_segundos_y_se_van_solos():
    """**Ten seconds, and then they go by themselves.**

    The clock is a constant and not a number written where it is used:
    a notice that lives eight seconds in one place and twelve in
    another is not a notice with a duration, it is two notices.
    """
    codigo = _codigo(SRC / "components" / "Avisos.tsx")

    assert "SEGUNDOS_DEL_AVISO" in codigo
    assert re.search(r"SEGUNDOS_DEL_AVISO\s*=\s*10\b", codigo)
    # And it leaves WITHOUT being asked to.
    assert "setTimeout" in codigo


def test_el_reloj_del_aviso_no_muere_con_el_montaje():
    """**The clock of a notice is the ONLY thing that removes it.**

    React's StrictMode MOUNTS, UNMOUNTS and MOUNTS again, and a cleanup
    that cleared every clock when the page went would leave the notice
    that the page had just shown on the screen FOR EVER: the clock that
    had to remove it is the one that was cleared.

    **And it is the dev server where it shows.** The production bundle
    does not mount twice, so the notice there always left by itself -
    and the person who works with the dev server is the one who says
    that the notices do not go.

    So the clocks are not cleared in bulk, and a page that is gone does
    not write its state.
    """
    codigo = _codigo(SRC / "components" / "Avisos.tsx")

    # **A notice leaves with its own clock.**
    assert "setTimeout" in codigo
    # **And the × button cancels the clock of THAT notice.**
    assert "clearTimeout" in codigo
    # **And no cleanup takes the clocks away in bulk.**
    assert "Object.keys(" not in codigo, (
        "los relojes se limpian en bloque al montar la pagina: "
        "el aviso se queda en pantalla"
    )
    # **And the clock only writes if the page is still there.**
    assert re.search(r"if \(!vivo\.current\)", codigo), (
        "el reloj escribe el estado de una pagina que ya no esta"
    )


def test_los_avisos_estan_en_la_esquina_superior_izquierda():
    """**Top left.** The top right is where the menu of the business's
    profile is, and a notice under it would cover the way out."""
    estilos = (FRONTEND / "src" / "styles" / "_avisos.scss").read_text(
        encoding="utf-8"
    )

    bloque = estilos.split(".avisos {", 1)[1].split("}", 1)[0]
    assert "top:" in bloque
    assert "left:" in bloque
    assert "right:" not in bloque


def test_un_aviso_puede_sobrevivir_a_la_navegacion():
    """**The sign-out navigates, and its notice has to arrive with it.**

    A notice that only lived in React's memory would die with the page
    that raised it. So the pending notice is written to the session's
    storage, read by the next page and forgotten there.
    """
    codigo = _codigo(SRC / "components" / "Avisos.tsx")

    assert "sessionStorage" in codigo
    assert "paraLaSiguientePagina" in codigo
    assert "CLAVE_PENDIENTE" in codigo


def test_los_avisos_rodean_toda_la_aplicacion():
    """**The provider wraps EVERY surface.**

    A notice that needed a provider of its own would be a notice that
    some surfaces do not have - and the rule "one notices component"
    is only true if the ONE reaches everything.
    """
    montador = (SRC / "main.tsx").read_text(encoding="utf-8")

    assert "ProveedorAvisos" in montador
    assert "<ProveedorAvisos>" in montador
    # The router is INSIDE the provider.
    assert montador.index("<ProveedorAvisos>") < montador.index(
        "<RouterProvider"
    )

    barril = (SRC / "components" / "index.ts").read_text(encoding="utf-8")
    assert 'export { ProveedorAvisos, useAvisos } from "./Avisos";' in barril


def test_los_avisos_tienen_su_propia_hoja_de_estilos():
    """The notices have their own stylesheet, and it is loaded."""
    estilos = FRONTEND / "src" / "styles" / "_avisos.scss"
    assert estilos.exists()

    indice = (FRONTEND / "src" / "styles" / "index.scss").read_text(encoding="utf-8")
    assert '@use "avisos";' in indice


# ---------------------------------------------------------------------------
# The API of the business interface
# ---------------------------------------------------------------------------


def _api(usuario, shop_id):
    """A client whose session names the shop AND signs the user in.

    **The session is a REAL one** and not `force_authenticate`: the
    request is authenticated by the session, which is what the staff
    routes answer to.
    """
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


@pytest.fixture
def dependiente(db, negocio):
    """A staff member of the business, with her membership."""
    from django.contrib.auth.models import User

    from tests.conftest import membresia

    user = User.objects.create_user(username="dependiente", password="secreta123")
    membresia(negocio, user, "dependiente")
    return user


def _deuda(cliente, usuario, tienda, importe="10.00"):
    """One confirmed charge, so the client owes something."""
    from decimal import Decimal

    from django.utils import timezone

    from tienda.models import CargoLinea, Confirmacion, LedgerEntry, Producto

    cargo = LedgerEntry.objects.create(
        shop=tienda,
        customer=cliente,
        user=usuario,
        kind="cargo",
        amount=Decimal(importe),
        occurred_at=timezone.now(),
    )
    producto = Producto.objects.create(
        shop=tienda, nombre="Pan", precio=Decimal(importe), unidad="unidad"
    )
    CargoLinea.objects.create(
        cargo=cargo,
        producto=producto,
        cantidad=Decimal("1"),
        precio_unitario=Decimal(importe),
        total=Decimal(importe),
    )
    Confirmacion.objects.create(
        cargo=cargo,
        estado="confirmado",
        confirmado_en=timezone.now(),
        origen="tienda",
        confirmado_por=usuario,
    )
    return cargo


def test_el_panel_responde_el_negocio_y_sus_cuatro_bloques(owner, negocio, db):
    """**The panel is ONE answer for the whole dashboard.**

    The owner used to need six requests to compose it, and a dashboard
    drawn from six answers is a dashboard whose blocks do not agree with
    one another.
    """
    from django.urls import reverse

    api = _api(owner, negocio.shop_id)
    respuesta = api.get(reverse("api:negocio_panel"))

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    # **The panel is still FOUR blocks**: the proposals that wait are
    # part of the block of the fiados - a proposal is not a debt, but it
    # is something the shop is waiting for.
    assert set(cuerpo) == {
        "negocio",
        "clientes",
        "fiados",
        "dependientes",
        "productos",
        "propuestas",
    }
    assert cuerpo["negocio"]["nombre"] == negocio.nombre
    assert cuerpo["negocio"]["rol"] == "dueño"
    assert cuerpo["negocio"]["id"] == negocio.id


def test_el_panel_muestra_los_cinco_primeros(owner, negocio, crear_persona, db):
    """**Each block shows five rows, and no more.**

    The rest of the list is on its own page, and the button of the block
    is the way there.
    """
    from django.urls import reverse

    from tienda.models import Producto

    for indice in range(7):
        crear_persona(f"ana{indice}", alias=f"Ana {indice}", shop=negocio.shop)
    for indice in range(7):
        Producto.objects.create(
            shop=negocio.shop, nombre=f"Producto {indice}", precio="1.00"
        )

    api = _api(owner, negocio.shop_id)
    cuerpo = api.get(reverse("api:negocio_panel")).json()

    assert len(cuerpo["clientes"]) == 5
    assert len(cuerpo["productos"]) == 5


def test_el_dependiente_no_recibe_el_limite_ni_los_dependientes(
    dependiente, negocio, crear_persona, db
):
    """**The limit is the owner's policy, and it does not reach her.**

    The available credit is the limit read another way, so it does not
    reach her either. And the block of the dependents is not sent at
    all: she does not administer the staff.
    """
    from django.urls import reverse

    crear_persona("ana", alias="Ana", shop=negocio.shop, limite="100.00")

    api = _api(dependiente, negocio.shop_id)
    cuerpo = api.get(reverse("api:negocio_panel")).json()

    assert cuerpo["negocio"]["rol"] == "dependiente"
    assert cuerpo["dependientes"] == []
    assert len(cuerpo["clientes"]) == 1
    cliente = cuerpo["clientes"][0]
    assert "limite" not in cliente
    assert "disponible" not in cliente
    assert cliente["pendiente"] == "0.00"


def test_el_cliente_que_debe_sigue_en_la_lista_despues_de_sacar(
    owner, negocio, crear_persona, db
):
    """**S6: a client who was removed and still owes STAYS on the list.**

    The removal takes the confidence away and not the debt: the book is
    append-only, and a charge that was recorded stays recorded.
    """
    from django.urls import reverse

    _, cliente = crear_persona("ana", alias="Ana", shop=negocio.shop)
    _deuda(cliente, owner, negocio.shop)

    api = _api(owner, negocio.shop_id)

    respuesta = api.delete(reverse("api:negocio_cliente", args=[cliente.id]))
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "eliminado"
    assert cuerpo["permanece"] is True

    lista = api.get(reverse("api:negocio_clientes")).json()
    assert [fila["id"] for fila in lista] == [cliente.id]
    assert lista[0]["estado"] == "eliminado"
    # **And her debt is still in the book.**
    assert lista[0]["pendiente"] == "10.00"


def test_el_cliente_sin_deuda_sale_de_la_lista(owner, negocio, crear_persona, db):
    """**A removed client with nothing pending leaves the list.**

    There is nothing left of her: no debt, no charge, and no confidence.
    """
    from django.urls import reverse

    _, cliente = crear_persona("ana", alias="Ana", shop=negocio.shop)

    api = _api(owner, negocio.shop_id)
    respuesta = api.delete(reverse("api:negocio_cliente", args=[cliente.id]))

    assert respuesta.status_code == 200
    assert respuesta.json()["permanece"] is False
    assert api.get(reverse("api:negocio_clientes")).json() == []


def test_el_dependiente_no_escribe_nada_de_la_interfaz(
    dependiente, negocio, crear_persona, db
):
    """**She reads the clients and writes nothing.**

    The three actions of the owner - create, edit and remove - are
    refused to her, and the refusal is a 403 and not a partial answer.
    """
    from django.urls import reverse

    _, cliente = crear_persona("ana", alias="Ana", shop=negocio.shop)

    api = _api(dependiente, negocio.shop_id)

    assert api.get(reverse("api:negocio_clientes")).status_code == 200
    assert api.post(reverse("api:negocio_clientes"), {"usuario": "ana"}).status_code == 403
    assert (
        api.patch(
            reverse("api:negocio_cliente", args=[cliente.id]), {"limite": "5.00"}
        ).status_code
        == 403
    )
    assert (
        api.delete(reverse("api:negocio_cliente", args=[cliente.id])).status_code == 403
    )


def test_el_dueno_registra_a_un_cliente_que_ya_tiene_cuenta(
    owner, negocio, crear_persona, db
):
    """**The owner ASKS for a client, and the link waits for her answer.**

    A client without an account cannot have a fiado, so the shop does
    not create the person: the owner's act is the question.
    """
    from django.urls import reverse

    from tienda.models import Vinculo

    crear_persona("ana", alias="Ana")

    api = _api(owner, negocio.shop_id)
    respuesta = api.post(
        reverse("api:negocio_clientes"), {"usuario": "ana", "limite": "50.00"}
    )

    assert respuesta.status_code == 201
    assert respuesta.json()["estado"] == "pendiente"
    vinculo = Vinculo.objects.get(cliente__user__username="ana")
    assert vinculo.estado == "pendiente"
    assert str(vinculo.credit_limit) == "50.00"


def test_el_dueno_no_puede_registrar_a_alguien_que_no_existe(owner, negocio, db):
    """**A person with no account is not a client this domain can have.**"""
    from django.urls import reverse

    api = _api(owner, negocio.shop_id)
    respuesta = api.post(reverse("api:negocio_clientes"), {"usuario": "fantasma"})

    assert respuesta.status_code == 422
    assert respuesta.json()["codigo_error"] == "cliente_no_existe"


def test_el_dueno_escribe_el_catalogo_y_lo_retira(owner, negocio, db):
    """**"Eliminar" is a BAJA: the product leaves what the shop sells.**

    And it stays in what was already sold.
    """
    from django.urls import reverse

    api = _api(owner, negocio.shop_id)

    respuesta = api.post(
        reverse("api:negocio_productos"),
        {"nombre": "Pan", "precio": "1.20", "unidad": "unidad"},
    )
    assert respuesta.status_code == 201
    producto_id = respuesta.json()["id"]

    # The same name twice is a refusal and not a crash.
    repetido = api.post(
        reverse("api:negocio_productos"), {"nombre": "Pan", "precio": "1.20"}
    )
    assert repetido.status_code == 422
    assert repetido.json()["codigo_error"] == "producto_duplicado"

    baja = api.delete(reverse("api:negocio_producto", args=[producto_id]))
    assert baja.status_code == 200
    assert baja.json()["activo"] is False

    catalogo = api.get(reverse("api:negocio_productos")).json()
    assert [fila["activo"] for fila in catalogo] == [False]


def test_el_dependiente_no_escribe_el_catalogo(dependiente, negocio, db):
    """The catalogue's policy is the owner's."""
    from django.urls import reverse

    api = _api(dependiente, negocio.shop_id)

    assert api.get(reverse("api:negocio_productos")).status_code == 200
    assert (
        api.post(reverse("api:negocio_productos"), {"nombre": "Pan"}).status_code == 403
    )


def test_el_dueno_escribe_el_nombre_y_la_direccion_de_su_negocio(
    owner, negocio, db
):
    """**The name and the address of the business are the owner's.**

    The `dependiente` reads them and does not write them.
    """
    from django.urls import reverse

    api = _api(owner, negocio.shop_id)
    respuesta = api.patch(
        reverse("api:negocio_opciones"),
        {"nombre": "Tienda Don Pepe", "direccion": "Calle Mayor 1"},
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["nombre"] == "Tienda Don Pepe"
    negocio.refresh_from_db()
    assert negocio.direccion == "Calle Mayor 1"


def test_el_dependiente_no_escribe_las_opciones_del_negocio(
    dependiente, negocio, db
):
    """The name and the address are read-only for her."""
    from django.urls import reverse

    api = _api(dependiente, negocio.shop_id)
    respuesta = api.patch(reverse("api:negocio_opciones"), {"nombre": "Otra"})

    assert respuesta.status_code == 403
    negocio.refresh_from_db()
    assert negocio.nombre != "Otra"


def test_el_horario_del_dependiente_se_escribe_y_se_lee(owner, negocio, db):
    """**The schedule is a column of the membership.**

    It did not exist before this feature, and the dashboard's "Horario"
    needed it.
    """
    from django.contrib.auth.models import User
    from django.urls import reverse

    api = _api(owner, negocio.shop_id)
    usuario = User.objects.create_user(username="ayudante", password="secreta123")

    alta = api.post(
        reverse("api:personal"),
        {
            "usuario_personal": "ayudante",
            "usuario_negocio": "ayudante",
            "clave_negocio": "secreta123",
            "nombres": "Ana",
            "apellidos": "Ruiz",
            "horario": "De lunes a sabado por la manana",
        },
    )
    assert alta.status_code == 201
    assert alta.json()["horario"] == "De lunes a sabado por la manana"

    lista = api.get(reverse("api:personal")).json()
    assert len(lista) == 1
    assert lista[0]["nombres"] == "Ana"
    assert lista[0]["apellidos"] == "Ruiz"
    assert lista[0]["horario"] == "De lunes a sabado por la manana"
    # **And the id of the PERSON**, so that the removal names the right
    # one: the membership and the person are not the same row.
    assert lista[0]["user_id"] == usuario.id


def test_la_interfaz_del_negocio_es_del_personal_y_no_de_la_persona(db):
    """**The pages of the business need a BUSINESS session.**

    Without one they answer 302 to the central login, exactly like the
    board.
    """
    from django.test import Client

    cliente = Client()
    for ruta in (
        "/app/negocio/",
        "/app/negocio/clientes/",
        "/app/negocio/fiados/",
        "/app/negocio/productos/",
        "/app/negocio/dependientes/",
    ):
        respuesta = cliente.get(ruta)
        assert respuesta.status_code == 302, f"{ruta} answered {respuesta.status_code}"
        assert respuesta["Location"] == "/login/"


# ---------------------------------------------------------------------------
# The surface of the business
# ---------------------------------------------------------------------------


def test_el_enrutador_declara_el_negocio_y_sus_gestores():
    """**The panel and the five managers are routes of their own.**

    The server's catch-all accepts ONE segment, so a manager that is
    not declared in the router is a manager that answers 404 to the
    person who opens it.
    """
    router = (SRC / "router.tsx").read_text(encoding="utf-8")

    assert 'path: "/app/negocio"' in router
    assert "element: <Negocio />" in router
    for ruta in (
        "/app/negocio/clientes",
        "/app/negocio/fiados",
        "/app/negocio/productos",
        "/app/negocio/dependientes",
    ):
        assert f'path: "{ruta}"' in router

    urls = (REPO / "backend" / "config" / "urls.py").read_text(encoding="utf-8")
    for ruta in (
        "app/negocio/",
        "app/negocio/clientes/",
        "app/negocio/fiados/",
        "app/negocio/productos/",
        "app/negocio/dependientes/",
    ):
        assert f'"{ruta}"' in urls


def test_la_cabecera_dice_el_nombre_y_la_direccion_de_la_tienda():
    """**S8: the header says who the shop is.**"""
    codigo = _codigo(SRC / "components" / "CabeceraNegocio.tsx")

    assert "negocio.nombre" in codigo
    assert "negocio.direccion" in codigo


def test_el_menu_del_perfil_del_negocio_abre_el_gestor_de_opciones():
    """**S4: the menu of the business's profile opens the options.**

    And it is the way to the managers and to the way out.
    """
    codigo = _codigo(SRC / "components" / "CabeceraNegocio.tsx")

    assert "Opciones del negocio" in codigo
    assert "setOpcionesAbiertas(true)" in codigo
    assert "Cerrar sesion" in codigo
    # **And it is at the top right of the header.**
    estilos = (FRONTEND / "src" / "styles" / "_negocio.scss").read_text(
        encoding="utf-8"
    )
    bloque = estilos.split(".negocio-cabecera {", 1)[1].split("}", 1)[0]
    assert "justify-content: space-between" in bloque


def test_el_dependiente_no_ve_el_bloque_de_los_dependientes():
    """**S5: the block of the dependents is not drawn for her.**

    The API does not even send it - and the surface draws the block
    only for the owner.
    """
    codigo = _codigo(SRC / "surfaces" / "Negocio.tsx")

    assert "esDueño" in codigo
    assert "Dependientes" in codigo
    # **And the limit is the owner's.** The two columns of the policy
    # are drawn only for her.
    assert "Fiado maximo" in codigo
    assert "Fiado disponible" in codigo


def test_el_panel_muestra_los_cinco_y_abre_la_lista_completa():
    """**S9: five rows per block, and a door to the complete list.**

    The complete list is a PAGE of its own, and not a scroll of the
    panel.
    """
    codigo = _codigo(SRC / "surfaces" / "Negocio.tsx")

    assert "Ver todos" in codigo
    assert "negocio-bloque-enlace" in codigo
    for bloque in ("clientes", "fiados", "dependientes", "productos"):
        assert f'enlace="/app/negocio/{bloque}"' in codigo


def test_los_gestores_tienen_puerta_de_vuelta_al_panel():
    """**The four managers have a door back to the panel they came from.**

    The menu of the header reaches the other managers, but not the panel:
    a person reading the list of the clients had no way back to the board
    of her shop.
    """
    codigo = _codigo(SRC / "surfaces" / "NegocioLista.tsx")

    assert "negocio-enlace" in codigo
    assert 'to="/app/negocio"' in codigo
    assert "Volver al negocio" in codigo
    # **And it is on the page while it loads too**: a person who opens
    # a manager and finds it empty has to be able to leave it.
    assert codigo.count("<VolverAlNegocio />") == 2

    # **And it is on the FOUR pages, because the four are one component.**
    router = _codigo(SRC / "router.tsx")
    for gestor in ("clientes", "fiados", "productos", "dependientes"):
        bloque = router.split(f'path: "/app/negocio/{gestor}"', 1)[1].split("}", 1)[0]
        assert "<NegocioLista />" in bloque, (
            f"la puerta de vuelta no llega a /app/negocio/{gestor}"
        )


def test_un_gestor_abierto_por_su_direccion_se_dibuja():
    """**A manager opened by its OWN address is drawn.**

    The server mounts the four managers WITH a final slash
    (`/app/negocio/clientes/`) and the router declares them without it,
    so the path of a manager opened by its own address arrives with the
    slash. A surface that compares the path as it arrives draws NO
    manager at all - and a manager that is not drawn is a manager that
    is not there.
    """
    codigo = _codigo(SRC / "surfaces" / "NegocioLista.tsx")

    # The path is read WITHOUT its final slash.
    assert "replace(/\\/+$/, \"\")" in codigo
    # And the four managers are chosen with that path.
    for gestor in ("clientes", "fiados", "productos", "dependientes"):
        assert f'ruta.endsWith("/{gestor}")' in codigo, (
            f"el gestor de {gestor} no se dibuja con la ruta normalizada"
        )

    # **And the server really does mount them with the slash.**
    urls = (REPO / "backend" / "config" / "urls.py").read_text(encoding="utf-8")
    for gestor in ("clientes", "fiados", "productos", "dependientes"):
        assert f'app/negocio/{gestor}/"' in urls


def test_el_panel_usa_el_modal_y_los_avisos_del_sistema():
    """**The business interface reuses the two components of the system.**

    A modal that exists twice is a modal that changes once and forgets
    the other, and a notice of its own is a notice that some surfaces
    do not have.
    """
    # **The files that own a modal use THE modal.**
    for fichero in (
        SRC / "components" / "CabeceraNegocio.tsx",
        SRC / "components" / "GestorOpciones.tsx",
        SRC / "surfaces" / "NegocioLista.tsx",
    ):
        codigo = _codigo(fichero)
        assert "from \"./Modal\"" in codigo or "from \"../components/Modal\"" in codigo, (
            f"{fichero.name} does not use the system's modal"
        )

    # **And every file of the interface reports through the notices.**
    for fichero in (
        SRC / "components" / "CabeceraNegocio.tsx",
        SRC / "components" / "GestorOpciones.tsx",
        SRC / "surfaces" / "Negocio.tsx",
        SRC / "surfaces" / "NegocioLista.tsx",
    ):
        codigo = _codigo(fichero)
        assert "useAvisos" in codigo, (
            f"{fichero.name} does not use the system's notices"
        )

    # **And the panel's own modals live in its header**, so the panel
    # does not carry a second one.
    panel = _codigo(SRC / "surfaces" / "Negocio.tsx")
    assert "CabeceraNegocio" in panel
    assert "Modal" not in panel


def test_el_cierre_de_sesion_pregunta_antes_de_actuar():
    """**S7: the sign-out asks, and "No" leaves the person signed in.**

    And "Si" empties the business scope and lands on the business's own
    door.
    """
    codigo = _codigo(SRC / "components" / "CabeceraNegocio.tsx")

    assert "Estas seguro de que quieres cerrar sesion" in codigo
    assert "No" in codigo
    assert "Si" in codigo
    assert "salirNegocio" in codigo
    # **And the notice survives the navigation.**
    assert "paraLaSiguientePagina" in codigo
    assert "window.location.assign" in codigo


def test_entrar_al_negocio_abre_el_panel():
    """**The door of the business opens the panel of the business.**"""
    fuente = (SRC / "surfaces" / "LoginNegocio.tsx").read_text(encoding="utf-8")
    assert '"/app/negocio/"' in fuente


# ---------------------------------------------------------------------------
# The questions that WAIT
# ---------------------------------------------------------------------------


def test_el_gestor_de_fiados_muestra_las_propuestas_que_esperan():
    """**The shop sees the questions it asked.**

    A proposal is not a debt - the charge exists only at the
    confirmation - so it is not a row of the fiados. But it is something
    the shop is waiting for, and a question nobody can see is a
    question nobody answers.
    """
    codigo = _codigo(SRC / "surfaces" / "NegocioLista.tsx")

    assert "staff.propuestasPendientes()" in codigo
    assert "Esperando tu respuesta" in codigo
    # **And the panel says that there are some.**
    panel = _codigo(SRC / "surfaces" / "Negocio.tsx")
    assert "panel.propuestas" in panel


def test_la_propuesta_espera_tiene_el_mostrador_y_el_cancelar():
    """**The two answers the shop has.**

    **The counter's screen**: the client reads the figure there and
    answers it - and that screen existed and nothing opened it. **And the
    cancellation**: the shop takes the question back, and nothing is
    written but the instant.
    """
    codigo = _codigo(SRC / "surfaces" / "NegocioLista.tsx")

    assert "MOSTRADOR(propuesta.id)" in codigo
    assert "staff.cancelarPropuesta(" in codigo
    # **And the cancellation says what it did.**
    assert "avisos.exito(" in codigo
    assert "avisos.error(" in codigo


def test_el_mostrador_es_una_puerta_y_no_una_direccion():
    """**The counter's screen is named in ONE place.**

    The path is a door: the router mounts it and the manager links to
    it, and neither of them writes it out.
    """
    navegacion = _codigo(SRC / "navegacion.ts")
    router = _codigo(SRC / "router.tsx")
    gestor = _codigo(SRC / "surfaces" / "NegocioLista.tsx")

    assert "MOSTRADOR" in navegacion
    assert "/app/propuesta/" in navegacion
    # **The router uses the door, and the manager links to it.**
    assert "propuesta: MOSTRADOR" in router
    assert "MOSTRADOR(propuesta.id)" in gestor
    # **And nobody writes the path out.**
    assert '"/app/propuesta/' not in gestor

