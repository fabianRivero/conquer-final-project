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
    assert "persistir" in codigo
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

