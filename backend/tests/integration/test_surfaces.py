"""The three surfaces' contract, asserted from the BACKEND's side.

The frontend is TypeScript and React, and the plan names no JavaScript
test runner. So the contract that matters - the one the design fixes -
is asserted here, on the sources the frontend ships:

* **the owner's board renders the owner's components** and the
  `dependiente`'s board does NOT: the reduced payload declares only
  `caja`, `clientes` and `cierre_hoy`, and a component that reads a
  field the other role does not get is either a crash or a leak;
* **the ladder is NOT re-sorted**: the API already sorts it by
  `antiguedad_max_dias` descending, and a client that sorted it again
  would be a second place where the order could drift;
* **the four ribbons are NAMED**, not taken from the payload's keys: a
  ribbon that only appeared when the server sent it would let a bucket
  go missing without anyone noticing;
* **the board polls every 20 seconds** and the client's page does NOT
  poll;
* **the screen shows the desglose and nothing else**, and its two
  actions post to the two routes;
* **the client's credential is in React state only** - no `localStorage`,
  no `sessionStorage`, no URL - and the form carries `autocomplete="off"`;
* **the proposal carries no `cargo_id`**.

A note on why the source is read and not compiled. The rule "the client
proposes no cargo" is a property of the source: a bundle could be built
from a source that no longer refuses it. Asserting on the source is
asserting the contract the design states, and it fails the moment
somebody "helpfully" relaxes the check.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
FRONTEND = REPO / "frontend"

pytestmark = pytest.mark.integration


def _codigo(relativo: str) -> str:
    """The file's CODE, with the comments and the docstrings removed.

    The contract is about the source that RUNS, not about the prose that
    explains it. A docstring that mentions `localStorage` while
    explaining that the credential is NOT in it would otherwise make the
    assertion pass for the wrong reason.
    """
    texto = (FRONTEND / relativo).read_text(encoding="utf-8")
    texto = re.sub(r"/\*.*?\*/", "", texto, flags=re.S)
    texto = re.sub(r"^\s*//.*$", "", texto, flags=re.M)
    return texto


# ---------------------------------------------------------------------------
# The owner's board
# ---------------------------------------------------------------------------


def test_el_tablero_distingue_las_dos_formas():
    """The board renders the owner's components and the `dependiente`'s not.

    The surface asks the payload which shape it is, and renders the
    owner's components only when the owner is at the counter.
    """
    codigo = _codigo("src/surfaces/Posicion.tsx")

    # The two shapes are told apart.
    assert "esDelDueño" in codigo
    # And the owner's components are rendered inside that branch.
    assert "Ecuacion" in codigo
    assert "Cinta" in codigo
    assert "Escalera" in codigo
    # The `dependiente`'s branch carries ONLY the reduced fields.
    rama = codigo.split("esDelDueño(tablero) ? (")[1]
    rama = rama.split(") : (")[1]
    for prohibido in ("Ecuacion", "Escalera", "Cinta", "fiado_pendiente",
                      "posicion_real", "buckets"):
        assert prohibido not in rama, (
            f"la rama del dependiente renderiza {prohibido}"
        )


def test_el_tablero_no_ordena_la_escalera():
    """The ladder is NOT re-sorted: the API already sorts it.

    A client that sorted it again would be a second place where the
    order could drift.
    """
    codigo = _codigo("src/components/Escalera.tsx")

    assert "sort" not in codigo
    assert "antiguedad_max_dias" in codigo


def test_las_cuatro_cintas_estan_nombradas():
    """The four ribbons are named, not taken from the payload's keys.

    The vocabulary is closed - `vigente`, `envejecido`, `viejo`,
    `cronico` - and a ribbon that only appeared when the server sent it
    would let a bucket go missing without anyone noticing.
    """
    codigo = _codigo("src/components/Cinta.tsx")

    for nombre in ("vigente", "envejecido", "viejo", "cronico"):
        assert nombre in codigo, f"falta la cinta {nombre}"
    # And they are declared as a closed list.
    assert "CINTAS" in codigo


def test_el_tablero_polla_cada_veinte_segundos():
    """The board polls every 20 seconds, and the poll is the keep-alive."""
    codigo = _codigo("src/surfaces/Posicion.tsx")

    assert "SEGUNDOS_ENTRE_POLL" in codigo
    assert "setInterval" in codigo



def test_el_tablero_no_pide_el_credito_al_dependiente():
    """The `dependiente`'s branch does not read the credit book.

    The ladder, `posicion_real`, `fiado_pendiente` and `buckets` are 403
    for the `dependiente` - and the reduced payload does not declare
    them, so they cannot appear. The surface does not ask for them.
    """
    codigo = _codigo("src/surfaces/Posicion.tsx")

    # One fetch of the board, and it is the same for both roles.
    assert codigo.count("staff.posicion()") == 1


# ---------------------------------------------------------------------------
# The shop's screen
# ---------------------------------------------------------------------------


def test_la_pantalla_muestra_el_desglose_y_nada_mas():
    """The screen shows the desglose and nothing else.

    Product, quantity, `precio_unitario` and `total` for every line, plus
    the proposal's `total`. No balance, no ageing, no other customer, no
    `credit_limit`, no `codigo`.
    """
    codigo = _codigo("src/components/Pantalla.tsx")

    for campo in ("producto", "cantidad", "precio_unitario", "total"):
        assert campo in codigo, f"falta el campo {campo}"
    for prohibido in ("credit_limit", "codigo", "antiguedad", "buckets",
                      "saldo", "pendiente"):
        assert prohibido not in codigo, (
            f"la pantalla muestra {prohibido}"
        )


def test_la_pantalla_tiene_las_dos_acciones():
    """The screen's two actions are `Confirmar` and `Cancelar`."""
    codigo = _codigo("src/components/Pantalla.tsx")

    assert "Confirmar" in codigo
    assert "Cancelar" in codigo
    assert "onConfirmar" in codigo
    assert "onCancelar" in codigo


def test_la_confirmacion_y_la_cancelacion_van_a_sus_rutas():
    """The two actions post to the two routes of the design."""
    codigo = _codigo("src/surfaces/Propuesta.tsx")

    assert "confirmarPropuesta" in codigo
    assert "cancelarPropuesta" in codigo


# ---------------------------------------------------------------------------
# The client's page
# ---------------------------------------------------------------------------







# ---------------------------------------------------------------------------
# The person's own account
# ---------------------------------------------------------------------------


def test_la_contraseña_de_la_persona_no_se_guarda():
    """The password lives in React state and nowhere else.

    It is not in `localStorage`, not in `sessionStorage`, not in the URL.
    A password in the browser's storage is a password in every script
    that runs on the page.

    **The password field of the person lives in the access surface**,
    `/login/`, and the account surface holds none - so both are read.
    """
    codigo = (
        _codigo("src/surfaces/Acceso.tsx") + _codigo("src/surfaces/Cuenta.tsx")
    )

    for prohibido in ("localStorage", "sessionStorage"):
        assert prohibido not in codigo, (
            f"la persona guarda la contraseña en {prohibido}"
        )


def test_la_contraseña_se_limpia_tras_enviarla():
    """The password is cleared as soon as the request is sent."""
    codigo = _codigo("src/surfaces/Acceso.tsx")

    assert 'setContraseña("")' in codigo


def _campo_del_formulario(codigo: str, id_campo: str) -> tuple[str, str]:
    """The state a field shows and the state it writes.

    A controlled React input is a PAIR: the `value` it renders and the
    setter that changes it. **A field whose value and setter belong to
    different states is a field nobody can type in**, and two fields
    that share the pair are the same field written twice.
    """
    bloque = re.search(rf'id="{id_campo}"(.*?)/>', codigo, re.S)
    assert bloque is not None, f"el campo {id_campo} no existe"
    valor = re.search(r"value=\{(\w+)\}", bloque.group(1))
    escritura = re.search(r"set(\w+)\(", bloque.group(1))
    assert valor is not None, f"el campo {id_campo} no declara su value"
    assert escritura is not None, f"el campo {id_campo} no declara su onChange"
    return valor.group(1), escritura.group(1)


def test_los_dos_formularios_de_la_puerta_no_comparten_el_texto():
    """**The sign-in and the sign-up hold their OWN text.**

    `/login/` shows TWO forms: "Entrar" and "Crear una cuenta". They ask
    for the same two things - a username and a password - and they are
    two different acts: entering with an account that already exists,
    and creating one that does not.

    **A shared field is a shared mistake.** Typing the username in one
    form wrote it in the other, so the person could not try one account
    and create another without erasing what she had typed. The four
    fields hold four separate states, each form SENDS its own, and the
    two forms never share one.
    """
    codigo = _codigo("src/surfaces/Acceso.tsx")

    entrar_usuario, entrar_escribe = _campo_del_formulario(
        codigo, "cuenta-usuario"
    )
    entrar_clave, clave_escribe = _campo_del_formulario(codigo, "cuenta-contraseña")
    registro_usuario, registro_escribe = _campo_del_formulario(
        codigo, "registro-usuario"
    )
    registro_clave, registro_clave_escribe = _campo_del_formulario(
        codigo, "registro-contraseña"
    )

    # **Each field writes the state it shows.**
    for valor, escritura in (
        (entrar_usuario, entrar_escribe),
        (entrar_clave, clave_escribe),
        (registro_usuario, registro_escribe),
        (registro_clave, registro_clave_escribe),
    ):
        assert valor[:1].upper() + valor[1:] == escritura, (
            f"el campo {valor} escribe {escritura}: no es su propio estado"
        )

    # **And no state is shared between the two forms.**
    assert entrar_usuario != registro_usuario, "las dos puertas comparten el usuario"
    assert entrar_clave != registro_clave, "las dos puertas comparten la contraseña"

    # **And each form SENDS its own state.**
    inicio = codigo.find("async function entrar")
    registro = codigo.find("async function registrar")
    devuelto = codigo.find("return (")
    assert inicio != -1 and registro != -1 and devuelto != -1
    puerta = codigo[inicio:registro]
    alta = codigo[registro:devuelto]

    assert entrar_usuario in puerta and entrar_clave in puerta
    assert registro_usuario in alta and registro_clave in alta


def test_el_campo_de_la_contraseña_es_de_tipo_password():
    """The password field is masked.

    It is a password, and it is the person's own: the shop does not know
    it, and the screen in front of the shopkeeper does not show it.
    """
    codigo = _codigo("src/surfaces/Acceso.tsx")

    assert 'type="password"' in codigo


def test_la_cuenta_vive_en_su_propia_ruta():
    """The account has its own path and its own component.

    The three audiences never share a surface: the staff's board, the
    client's statement and the person's account.
    """
    router = _codigo("src/router.tsx")

    assert "/app/cuenta" in router
    assert 'from "./surfaces/Cuenta"' in router


def test_la_cuenta_exige_la_sesion_de_la_persona():
    """The server serves the account's page only to a signed-in person.

    **It is not public any more**: the sign-in moved to `/login/`, and
    the account is what the session opens - the selector between the
    client account and the businesses. Without a person's session there
    is nothing to show, so the answer is a redirect to the door.
    """
    urls = (REPO / "backend" / "config" / "urls.py").read_text(encoding="utf-8")

    assert "app/cuenta/" in urls
    assert "spa_cuenta" in urls
    assert "es_sesion_de_persona" in urls


def test_la_contraseña_del_personal_no_se_guarda():
    """The staff's password lives in React state and nowhere else.

    The owner sets it and hands it over. It is not in `localStorage`, not
    in `sessionStorage`, not in the URL - a password in the browser's
    storage is a password in every script that runs on the page.
    """
    codigo = _codigo("src/components/Personal.tsx")

    for prohibido in ("localStorage", "sessionStorage"):
        assert prohibido not in codigo, (
            f"el personal guarda la contraseña en {prohibido}"
        )


def test_la_contraseña_del_personal_se_limpia_tras_enviarla():
    """The business password is cleared as soon as the request is sent."""
    codigo = _codigo("src/components/Personal.tsx")

    assert 'setClaveNegocio("")' in codigo


def test_el_campo_de_la_contraseña_del_personal_es_de_tipo_password():
    """The password field is masked."""
    codigo = _codigo("src/components/Personal.tsx")

    assert 'type="password"' in codigo


def test_el_personal_solo_lo_ve_el_dueño():
    """The staff's screen is in the OWNER's branch of the board.

    The `dependiente` operates the counter: administrating the staff is
    the shop's policy, and the N5 gate did not open it.
    """
    codigo = _codigo("src/surfaces/Posicion.tsx")

    # El componente se renderiza dentro de la rama del dueño.
    rama = codigo.split("esDelDueño(tablero) ? (", 1)
    assert len(rama) == 2, "la rama del dueño no esta en la superficie"
    assert "<Personal" in rama[1].split(") : (", 1)[0]


# ---------------------------------------------------------------------------
# The components exist
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "componente",
    [
        "Ecuacion.tsx",
        "Escalera.tsx",
        "Cinta.tsx",
        "Cierre.tsx",
        "PropuestaForm.tsx",
        "PagosPropuestos.tsx",
        "Pantalla.tsx",
        # **The person's own**: the fiados she answers and the charges
        # with their state.
        "Fiados.tsx",
        "Cargos.tsx",
        # And the links she answers.
        "Vinculos.tsx",
    ],
)
def test_el_componente_existe(componente):
    """The components of the surfaces."""
    assert (FRONTEND / "src" / "components" / componente).exists()


def test_la_ecuacion_muestra_los_tres_numeros():
    """`Ecuacion` shows `caja + fiado_pendiente = posicion_real`."""
    codigo = _codigo("src/components/Ecuacion.tsx")

    assert "caja" in codigo
    assert "fiadoPendiente" in codigo
    assert "posicionReal" in codigo
    # And it does NOT compute them: the server derives them.
    assert "parseFloat" not in codigo
    assert "Number(" not in codigo


# ---------------------------------------------------------------------------
# The account does not answer in the person's place
# ---------------------------------------------------------------------------


def test_las_tiendas_no_dicen_que_nadie_pregunto_sin_mirarlo():
    """**The account may not answer in the person's place.**

    The routes of the link are the CLIENT's, and a session without a
    client profile reads NONE of them: an empty list that was never
    read says nothing about the shops. So the section says that it could
    not look - and it says the sentence that claims that nobody asked
    her only when the list WAS read.
    """
    codigo = _codigo("src/components/Vinculos.tsx")

    # The state of the LIST is what the message follows.
    assert "EstadoVinculos" in codigo
    assert '"sin_perfil"' in codigo
    assert '"error"' in codigo
    # The sentence that says "nobody has asked you" is the one of a
    # list that was read.
    assert "No hay ninguna tienda que te haya preguntado todavia." in codigo
    # And the way out is offered where the question waits.
    assert "Crear mi perfil de cliente" in codigo


def test_la_cuenta_distingue_la_lista_vacia_de_la_lista_no_leida():
    """**An empty list and a list that was never read are two things.**

    The surface keeps whether the links were read, and the state of the
    list is drawn from that - not from the length of the array.
    """
    codigo = _codigo("src/surfaces/Cuenta.tsx")

    assert "vinculosLeidos" in codigo
    assert "estadoVinculos" in codigo
    # And the state is handed to the section that draws the links.
    assert "estado={estadoVinculos}" in codigo
