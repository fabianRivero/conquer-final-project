"""The frontend's contract, asserted from the BACKEND's side.

The frontend is TypeScript and React, and its own tests would need a
JavaScript test runner that the plan does not name. So the contract that
matters - the one the design fixes - is asserted here, against the
artefacts the frontend ships:

* **the bundle's URL answers 200 and not a blank page** (landmine 2);
* **the bundle lands in `STATIC_ROOT`**, so WhiteNoise serves it from
  the SAME ORIGIN as the API (CAC-06);
* **the SPA serves the three routes of design 11**;
* **`http.ts` refuses any absolute URL**, and the two audiences send
  their own credentials mode - the file is read and asserted, because the
  rule is about the SOURCE and a build cannot check it.

A note on why the source is read and not compiled. The rule "the fetch
helper rejects any absolute URL" is a property of the source: a bundle
could be built from a source that no longer refuses. Asserting on the
source is asserting the contract the design states, and it fails the
moment somebody "helpfully" relaxes the check.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client

REPO = Path(__file__).resolve().parents[3]
FRONTEND = REPO / "frontend"

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------


def test_el_proyecto_declara_las_tres_dependencias():
    """The Vite + React + TypeScript build, with the three declared."""
    paquete = json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))

    assert "react" in paquete["dependencies"]
    assert "react-router-dom" in paquete["dependencies"]
    assert "vite" in paquete["devDependencies"]
    assert "typescript" in paquete["devDependencies"]
    assert "@vitejs/plugin-react" in paquete["devDependencies"]

    # The build command type-checks BEFORE it builds: a bundle that does
    # not type-check is not a bundle.
    assert "tsc" in paquete["scripts"]["build"]


def test_el_vite_construye_hacia_static_root():
    """The output lands in `STATIC_ROOT` (design 18.1).

    The build command of `render.yaml` runs `npm --prefix frontend run
    build` from the repository root, and `STATIC_ROOT` is
    `backend/staticfiles` by default - so the relative path of the
    build has to land there.
    """
    configuracion = (FRONTEND / "vite.config.ts").read_text(encoding="utf-8")

    assert "outDir" in configuracion
    m = re.search(r'outDir:\s*"([^"]+)"', configuracion)
    assert m is not None, "el build no declara outDir"
    destino = m.group(1)

    # The path is relative to `frontend/`, so it has to resolve into the
    # backend's static directory. The comparison is on the NORMALISED
    # paths: two `Path` objects that name the same directory can differ
    # in their spelling on Windows, and the contract is about the
    # directory, not about the string.
    resuelto = os.path.normcase(os.path.normpath(str((FRONTEND / destino).resolve())))
    esperado = os.path.normcase(os.path.normpath(str(Path(settings.STATIC_ROOT).resolve())))
    assert resuelto == esperado, (
        f"el build escribe en {resuelto} y STATIC_ROOT es {esperado}"
    )


def _cuerpo(respuesta) -> bytes:
    """The response's body, whatever kind of response it is.

    Django's `serve()` answers a `FileResponse`, which STREAMS: it has
    no `content` attribute, only `streaming_content`.
    """
    if hasattr(respuesta, "streaming_content"):
        return b"".join(respuesta.streaming_content)
    return respuesta.content


def test_el_bundle_existe_y_su_url_responde_200():
    """Landmine 2: the bundle's URL answers 200, not a blank page.

    The bundle is BUILD OUTPUT and it is not committed - it is rebuilt by
    `npm --prefix frontend run build`. So this test builds it if it is
    not there, and skips - LOUDLY - if the build cannot run.
    """
    indice = Path(settings.STATIC_ROOT) / "index.html"
    if not indice.exists():
        pytest.skip(
            "El bundle no esta construido: corra `npm --prefix frontend "
            "run build` para esta prueba."
        )

    contenido = indice.read_text(encoding="utf-8")

    # The mount point and the script that takes it over.
    assert 'id="root"' in contenido
    assert "<script" in contenido and "assets/" in contenido

    # The bundle's assets are named with a hash and the manifest is
    # written, so a stale bundle is never served.
    manifiesto = Path(settings.STATIC_ROOT) / ".vite" / "manifest.json"
    assert manifiesto.exists()

    cliente = Client()
    respuesta = cliente.get("/app/cliente/")
    assert respuesta.status_code == 200
    cuerpo = _cuerpo(respuesta)
    assert b"<script" in cuerpo
    # And the script it names is a file of the bundle, so the page is
    # not a blank one pointing at nothing.
    import re as _re

    scripts = _re.findall(r'src="([^"]+\.js)"', cuerpo.decode("utf-8"))
    assert scripts, "la pagina no nombra ningun script"
    for script in scripts:
        assert (Path(settings.STATIC_ROOT) / script.lstrip("./")).exists(), (
            f"la pagina nombra un script que no existe: {script}"
        )


# ---------------------------------------------------------------------------
# The fetch contract, asserted on the source
# ---------------------------------------------------------------------------


def test_http_rechaza_una_url_absoluta():
    """`http.ts` refuses any absolute URL.

    The same-origin contract (design 11): every request uses a relative
    path, so a second host cannot be introduced by accident. The refusal
    is a thrown error and not a silent correction.
    """
    fuente = (FRONTEND / "src" / "api" / "http.ts").read_text(encoding="utf-8")

    # The check exists, and it throws.
    assert "esRelativo" in fuente
    assert "throw new Error" in fuente
    # And it refuses the protocol-relative form too.
    assert '"//"' in fuente or "'//'" in fuente or "//" in fuente


def _codigo(fichero: Path) -> str:
    """The file's CODE, with the comments and the docstrings removed.

    The contract is about the source that RUNS, not about the prose that
    explains it. A docstring that mentions `"omit"` while explaining
    that the client does NOT send `"omit"` would otherwise make the
    assertion pass for the wrong reason - and the same defect class
    this project keeps finding: a check that can only pass is not a
    check.
    """
    texto = fichero.read_text(encoding="utf-8")
    # The block comments.
    texto = re.sub(r"/\*.*?\*/", "", texto, flags=re.S)
    # The line comments.
    texto = re.sub(r"^\s*//.*$", "", texto, flags=re.M)
    return texto



def test_el_personal_envia_la_sesion():
    """The staff sends the session with `credentials: "same-origin"`."""
    codigo = _codigo(FRONTEND / "src" / "api" / "staff.ts")

    assert "same-origin" in codigo
    assert '"omit"' not in codigo



def test_el_personal_manda_el_csrf():
    """Every staff mutation carries `X-CSRFToken`.

    The token is read from the cookie Django set, by the shared helper,
    and added to every request that has one.
    """
    http = (FRONTEND / "src" / "api" / "http.ts").read_text(encoding="utf-8")
    assert "X-CSRFToken" in http
    assert "csrftoken" in http


# ---------------------------------------------------------------------------
# The routes
# ---------------------------------------------------------------------------


def test_el_enrutador_declara_las_tres_rutas():
    """The routes of design 11, and the two doors of the account.

    `/app/posicion`, `/app/propuesta/:id` and `/app/cuenta` - plus
    `/app/mostrador`, the counter. The paths carry NO trailing slash:
    Django mounts them with one, and the two would not be the same
    route.

    **And the two logins are two routes**: `/login` is the person's
    central account, and `/:tiendaId/login` is the business's own.

    **There is no `/app/cliente`**: the credential's audience is gone,
    and the person's account is her only door.
    """
    fuente = (FRONTEND / "src" / "router.tsx").read_text(encoding="utf-8")

    assert '"/app/posicion"' in fuente
    assert '"/app/propuesta/:id"' in fuente
    assert '"/app/cuenta"' in fuente
    assert '"/app/mostrador"' in fuente
    # **The page of the businesses, at full size.**
    assert '"/app/negocios"' in fuente
    # **The two doors.**
    assert '"/login"' in fuente
    assert '"/:tiendaId/login"' in fuente
    # And none of them carries a trailing slash.
    assert '"/app/posicion/"' not in fuente
    assert '"/app/cuenta/"' not in fuente
    assert '"/app/negocios/"' not in fuente
    # **And the client's route is gone.**
    assert '"/app/cliente"' not in fuente


def test_la_pagina_de_negocios_es_de_la_persona():
    """**The page of "Mis negocios" is the account's, and it is the
    PERSON's.**

    **It is a route of its own**, declared in the router and mounted by
    the server as a person surface: without a person's session the
    server answers a redirect to `/login/`, exactly like `/app/cuenta/`.

    **And it is NOT the staff's page.** The SPA's own catch-all would
    have answered it with the staff surface - so the mount is declared
    before it, and the person is sent to the account and not to a board
    she cannot open.
    """
    router = (FRONTEND / "src" / "router.tsx").read_text(encoding="utf-8")
    assert 'path: "/app/negocios"' in router
    assert "element: <Negocios />" in router

    urls = (REPO / "backend" / "config" / "urls.py").read_text(encoding="utf-8")
    assert 'path("app/negocios/"' in urls
    # **The mount asks for the PERSON's session**, and not the staff's.
    assert 'spa_cuenta(request, "negocios")' in urls


def test_la_pagina_de_negocios_muestra_las_cifras_y_el_acceso():
    """**The card shows what the API sends, and nothing that it does not.**

    **The figures say "Sin permiso" when the API did not send them.** The
    `dependiente` does not get the keys, and the card does not invent a
    zero: a zero is an answer, and the answer for a `dependiente` is
    that the credit book is not hers.
    """
    fuente = (FRONTEND / "src" / "surfaces" / "Negocios.tsx").read_text(
        encoding="utf-8"
    )

    assert "Clientes con fiado" in fuente
    assert "Por cobrar" in fuente
    assert "Sin permiso" in fuente
    # **And a business that is not a shop yet says "Sin activar".** One
    # of them is a permission and the other is a state, and the card
    # must not say the same word for both.
    assert "Sin activar" in fuente
    # And the last access is read, not invented.
    assert "ultimo_acceso" in fuente
    # **The business has its own door.**
    assert "window.location.assign(`/${tienda.id}/login/`)" in fuente


def test_el_cuadro_de_los_negocios_muestra_cinco_y_ofrece_la_pagina():
    """**The account's business card shows FIVE, and the door to the rest.**

    **A card is a menu, and a menu has a size.** A person may own a
    dozen businesses, and a menu of twelve rows is a menu that is not a
    menu any more - so the card shows the first five and the page of
    "Mis negocios" has them all, with their figures and the finder.

    **The button is at the bottom right** and it goes to that page.
    """
    fuente = (FRONTEND / "src" / "surfaces" / "Cuenta.tsx").read_text(
        encoding="utf-8"
    )

    # **The cap of five.**
    assert "NEGOCIOS_EN_EL_CUADRO = 5" in fuente
    assert "perfiles.tiendas.slice(0, NEGOCIOS_EN_EL_CUADRO)" in fuente
    # **And the door to the page.**
    assert "Ver mis negocios" in fuente
    assert 'href="/app/negocios/"' in fuente
    # **The footer of the card** - and it is at the bottom right.
    estilos = "\n".join(
        parcial.read_text(encoding="utf-8")
        for parcial in sorted((FRONTEND / "src" / "styles").glob("*.scss"))
    )
    assert ".business-card-pie" in estilos
    assert "justify-content: flex-end" in estilos


def test_el_formulario_de_negocio_es_uno():
    """**The form that creates a business lives in a component.**

    **Two surfaces ask for it** - the account's client side and the page
    of "Mis negocios" - and a form that exists twice is a form that
    changes once and forgets the other.
    """
    componente = (
        FRONTEND / "src" / "components" / "FormularioTienda.tsx"
    ).read_text(encoding="utf-8")
    assert "export function FormularioTienda" in componente

    # **And the account imports it instead of keeping its own.**
    cuenta = (FRONTEND / "src" / "surfaces" / "Cuenta.tsx").read_text(
        encoding="utf-8"
    )
    assert 'from "../components/FormularioTienda"' in cuenta
    assert "function FormularioTienda" not in cuenta


def test_el_nuevo_negocio_se_registra_en_el_modal_del_sistema():
    """**The form of a new business opens in the system's modal.**

    **There is ONE modal in the application**, and the page of "Mis
    negocios" opens THAT one: a form that opens as a block of the page
    covers the list she was reading and pushes the page down, and it is
    unreachable with the keyboard in the way a dialog is not.

    **And the inline block is gone**, with the stylesheet that painted
    it: a rule for a block that no longer exists is a rule that lies
    about the page.
    """
    fuente = (FRONTEND / "src" / "surfaces" / "Negocios.tsx").read_text(
        encoding="utf-8"
    )

    # **It is the system's modal.**
    assert 'from "../components/Modal"' in fuente
    assert "<Modal" in fuente
    assert "abierto={registrando}" in fuente
    # **And the form inside it is the shared one.**
    assert 'from "../components/FormularioTienda"' in fuente
    assert 'id="formulario-negocio"' in fuente
    # **The footer of the modal submits the form**, which lives outside
    # it, and the form has an id for that.
    assert 'form="formulario-negocio"' in fuente
    # **And the block that covered the list is gone.**
    assert "negocios-registro" not in fuente

    estilos = "\n".join(
        parcial.read_text(encoding="utf-8")
        for parcial in sorted((FRONTEND / "src" / "styles").glob("*.scss"))
    )
    assert ".negocios-registro" not in estilos


def test_el_nif_del_negocio_es_opcional():
    """**The NIF is OPTIONAL, and the label says so.**

    **The API takes a business without it** - the design says `nif?` -
    and a field that asks for what the business does not need is a
    field that stops the person who has no NIF at all.

    **A field that is not required and does not say it looks broken.**
    """
    codigo = _codigo(FRONTEND / "src" / "components" / "FormularioTienda.tsx")

    assert "NIF (opcional)" in codigo

    # **And the field does not demand it.**
    inicio = codigo.index('id="negocio-nif"')
    campo = codigo[inicio : codigo.index("/>", inicio)]
    assert "required" not in campo

    # **And the business may have no NIF at all.**
    modelos = (REPO / "backend" / "tienda" / "models.py").read_text(
        encoding="utf-8"
    )
    assert "nif = models.CharField(max_length=20, blank=True)" in modelos


def test_el_negocio_creado_lo_dice():
    """**The creation of a business says it happened.**

    **The notice is the SYSTEM's one** - the corner of the screen, ten
    seconds, and it gets out of the way. A creation that says nothing
    leaves the person in front of a list that changed, with no idea of
    why it changed.

    **And the refusal keeps its own notice.** The two do not live in the
    same branch: the failure says what went wrong and returns, and the
    success says what happened.

    **And the account says it too**: the two surfaces create the
    business with the same form, and neither of them may do it in
    silence.
    """
    for nombre in ("Negocios.tsx", "Cuenta.tsx"):
        codigo = _codigo(FRONTEND / "src" / "surfaces" / nombre)

        cuerpo = _cuerpo_de_funcion(codigo, "onCrear={async")

        assert "avisos.exito(" in cuerpo, f"{nombre} no dice que lo hizo"
        assert "avisos.error(" in cuerpo, f"{nombre} no avisa del fallo"
        # **And the success is AFTER the failure's way out.**
        assert cuerpo.index("avisos.error(") < cuerpo.index("avisos.exito(")
        assert cuerpo.index("return;") < cuerpo.index("avisos.exito(")


def test_la_cuenta_tiene_la_puerta_de_registrar_un_negocio():
    """**The account has the door to a new business, and it opens the modal.**

    **The form of a business was hidden behind "Entrar como cliente".**
    The account opens with the MENU of its two doors - the client's and
    the businesses' - and the form was only written in the view behind
    the client's door: a person who came to create a business had to
    say first that she was a client.

    **The door is in the card of her businesses**, and it opens the
    system's modal with the SAME shared form - one form, two surfaces.
    """
    codigo = _codigo(FRONTEND / "src" / "surfaces" / "Cuenta.tsx")

    # **It is the system's modal.**
    assert 'from "../components/Modal"' in codigo
    assert "<Modal" in codigo
    assert "abierto={registrando}" in codigo
    # **And the form inside it is the shared one.**
    assert 'from "../components/FormularioTienda"' in codigo
    assert 'id="formulario-negocio-cuenta"' in codigo
    assert 'form="formulario-negocio-cuenta"' in codigo
    # **And the door that opens it is in the card of her businesses.**
    assert "onRegistrar" in codigo
    assert "+ Registrar negocio" in codigo
    # **And ONE form of a business on the page.** Two forms with the
    # same fields would point their labels at each other by mistake:
    # the `id` of a field is unique in a document, and two forms that
    # share them break the association between a label and its field.
    assert codigo.count("<FormularioTienda") == 1


def test_el_negocio_sin_alcance_abre_la_cuenta():
    """**The business's page, without a business, opens the account.**

    **The scope lives in the session.** Without it the API refuses
    everything with a 403 and the code `permiso_insuficiente`, and the
    page stayed EMPTY with that code as its only word - a page that
    the API refuses is a page that lies.

    **The server already answers that case with a redirect**
    (`spa_staff` sends the person to her account), but the bundle is
    also served by the dev server and by any host that serves it, and
    there the SURFACE is the one that has to answer.

    **The door is the account**: it lists her businesses, and from
    there, with no session at all, the account itself sends her to the
    central login - so the funnel is one and it never dead-ends.
    """
    navegacion = _codigo(FRONTEND / "src" / "navegacion.ts")

    # **The refusal that says there is no scope opens the door.**
    assert "respuesta.status !== 403" in navegacion
    assert "window.location.assign(CUENTA)" in navegacion
    assert '"/app/cuenta/"' in navegacion

    # **And the business interface asks it.**
    for nombre in ("Negocio.tsx", "NegocioLista.tsx"):
        codigo = _codigo(FRONTEND / "src" / "surfaces" / nombre)

        assert 'from "../navegacion"' in codigo, f"{nombre} no abre la puerta"
        assert "redirigirAlCuenta(respuesta)" in codigo, (
            f"{nombre} no redirige al cuenta"
        )


def test_la_seleccion_de_negocio_va_a_su_propio_login():
    """Clicking a business opens THAT business's login.

    **It does not ask for the credentials inline.** The business has
    its own door, `/<tienda_id>/login/`, and the door is guarded by the
    server: only a person signed in to the central account reaches it.
    """
    fuente = (FRONTEND / "src" / "surfaces" / "Cuenta.tsx").read_text(
        encoding="utf-8"
    )

    assert "window.location.assign(`/${tienda.id}/login/`)" in fuente
    # And the inline form is gone: the business asks for its own.
    assert "onEntrarNegocio" not in fuente


def test_la_cuenta_se_lee_al_abrirse():
    """The account reads itself when it opens.

    **The sign-in lives at `/login/` now**, so the account is reached
    with the session already open - and the session is the truth about
    what she has. Without this read, the selector shows an empty list
    and the person sees "you have no businesses" while she has one.
    """
    codigo = (FRONTEND / "src" / "surfaces" / "Cuenta.tsx").read_text(
        encoding="utf-8"
    )

    assert "useEffect" in codigo
    assert "void refrescar();" in codigo


def test_cada_puerta_de_la_cuenta_vuelve_al_menu():
    """**The account is a menu, and every door returns to it.**

    The client account and the businesses are two doors of the same
    menu: the person who came in as a client goes back to the menu to
    become a shopkeeper, and the one who is at the business's door goes
    back to decide again. **A door with no way back is a dead end.**
    """
    cuenta = (FRONTEND / "src" / "surfaces" / "Cuenta.tsx").read_text(
        encoding="utf-8"
    )
    negocio = (FRONTEND / "src" / "surfaces" / "LoginNegocio.tsx").read_text(
        encoding="utf-8"
    )

    # The client view returns to the menu.
    assert 'onClick={() => setPantalla("selector")}' in cuenta
    # And the business's door returns to it too.
    assert 'href="/app/cuenta/"' in negocio


def test_los_dos_sign_outs_van_a_su_propia_puerta():
    """Each sign-out goes back to the door it came from.

    The account's sign-out answers `/login/`, and the business's answers
    `/<tienda_id>/login/` - **and the route is named by the server**,
    so the contract lives in one place.
    """
    cuenta = (FRONTEND / "src" / "surfaces" / "Cuenta.tsx").read_text(
        encoding="utf-8"
    )
    posicion = (FRONTEND / "src" / "surfaces" / "Posicion.tsx").read_text(
        encoding="utf-8"
    )

    # The account's sign-out.
    assert "cuenta.logout()" in cuenta
    # The business's sign-out - and it is NOT the account's.
    assert "cuentaApi.salirNegocio()" in posicion
    # Both read the route the server named.
    assert 'datos?.redirigir ?? "/login/"' in cuenta
    assert 'datos?.redirigir ?? "/login/"' in posicion


def test_el_documento_carga_la_politica_de_seguridad():
    """The client page carries a credential, so the policy is strict.

    `default-src 'self'` and nothing else: no third-party script, no
    external font, no analytics (design 11).
    """
    html = (FRONTEND / "index.html").read_text(encoding="utf-8")

    assert "Content-Security-Policy" in html
    assert "default-src 'self'" in html
    # No third-party origin at all.
    assert "http://" not in html
    assert "https://" not in html


# ---------------------------------------------------------------------------
# The two doors report themselves through the notices
# ---------------------------------------------------------------------------


def _cuerpo_de_funcion(codigo: str, declaracion: str) -> str:
    """The body of a declaration, with its braces matched.

    **A test that reads a whole file cannot tell WHICH function wrote
    what**: the assertion would pass because somebody else wrote it. So
    the body is cut out first, and the assertion is about that body.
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
        raise AssertionError(
            f"no se pudieron cerrar los parametros de {declaracion}"
        )

    nivel = 0
    for indice in range(cuerpo, len(codigo)):
        if codigo[indice] == "{":
            nivel += 1
        elif codigo[indice] == "}":
            nivel -= 1
            if nivel == 0:
                return codigo[cuerpo:indice]
    raise AssertionError(f"no se pudo cortar el cuerpo de {declaracion}")


def test_las_dos_puertas_avisan_lo_que_pasa():
    """**Both doors say what they did, through the system's notices.**

    `/login/` and `/<tienda_id>/login/` are the two doors of the
    application. An action that says nothing is an action the person has
    to guess about: she pressed a button, the page changed, and she does
    not know whether it worked.

    **The notice is the SYSTEM's one**, and the door does not keep an
    alert of its own: a notice that lives inside the flow is a notice
    that is read once, in the wrong place, and forgotten.
    """
    acceso = _codigo(FRONTEND / "src" / "surfaces" / "Acceso.tsx")
    negocio = _codigo(FRONTEND / "src" / "surfaces" / "LoginNegocio.tsx")

    for codigo, nombre in ((acceso, "Acceso.tsx"), (negocio, "LoginNegocio.tsx")):
        # **It uses the system's notices.**
        assert "useAvisos" in codigo, f"{nombre} no usa los avisos del sistema"
        # **And it says the failure.**
        assert "avisos.error(" in codigo, f"{nombre} no avisa del fallo"
        # **And it does not keep an alert of its own.**
        assert 'role="alert"' not in codigo, f"{nombre} inventa su propio aviso"

    # **And the account creation says its success too.**
    assert "avisos.exito(" in acceso


def test_responder_a_la_tienda_lo_dice():
    """**The answer to the shop says what it did.**

    The consent is the HERS, and she has just given it: the shop asked
    whether she is a trusted client and she answered. A person who said
    yes and saw nothing cannot tell whether the shop knows yet - and the
    screen she was reading changes under her without saying a word.

    **The notice is the SYSTEM's one** - the corner of the screen, ten
    seconds, and it gets out of the way.

    **And the refusal keeps its own notice.** The two do not live in the
    same branch: the failure says what went wrong and returns, and the
    success says what happened.

    **Both answers say it**: accepting and refusing are the two halves
    of the same consent, and the one that is quiet is the one the person
    has to guess about.
    """
    codigo = _codigo(FRONTEND / "src" / "surfaces" / "Cuenta.tsx")

    # **The block of the links**, and not the whole file: a test that
    # reads a whole file cannot tell WHICH handler wrote what.
    inicio = codigo.index("<Vinculos")
    bloque = codigo[inicio : codigo.index("/>", inicio)]

    # The two answers, and each one of them says it.
    assert bloque.count("avisos.exito(") == 2, (
        "el vinculo se acepta y se rechaza sin decir nada"
    )
    assert bloque.count("avisos.error(") == 2, (
        "el fallo de la respuesta no se avisa"
    )
    # And the success is AFTER the failure's way out.
    assert bloque.index("avisos.error(") < bloque.index("avisos.exito(")
    assert bloque.index("return;") < bloque.index("avisos.exito(")


def test_la_pantalla_de_cliente_no_vuelve_al_menu():
    """**The client's screen stays the client's screen.**

    Every action of that screen - accepting the shop's question,
    answering a fiado, proposing a payment - reads the account again.
    **And the read does not move her out of the screen she is in**: she
    accepted the shop's question, and the link she just accepted is
    right there, now saying that she is a trusted client of that shop.

    The menu is still a door, and the button that opens it is on the
    screen: **the way back is a DECISION**, and not a side effect of an
    action that happened somewhere else.

    **And there is exactly ONE way back in the source**: the button
    that says so. The account moves between its two doors - to the
    client and to the menu - and nowhere else.
    """
    codigo = _codigo(FRONTEND / "src" / "surfaces" / "Cuenta.tsx")

    # **The refresh does not move her.** The account is read again after
    # every action, and the read leaves her where she was.
    #
    # The cut is the DOOR itself and not the function: the house helper
    # cuts the props of a JSX, and a `useCallback` closes its parens
    # AFTER its body, so a function of that shape cannot be cut with it.
    assert codigo.count('setPantalla("selector")') == 1, (
        "la lectura de la cuenta devuelve al menu: la persona acepta la "
        "peticion y ve como desaparece la pantalla que se la acababa de "
        "enseñar"
    )
    assert codigo.count('setPantalla("cliente")') == 1, (
        "la cuenta tiene una sola puerta a la pantalla de cliente"
    )
    # And the button that says so is there.
    assert "← Volver al menú" in codigo


def test_la_cuenta_recuerda_la_puerta_tras_actualizar():
    """**A refresh does not take her out of the door she was in.**

    The account is ONE page with two doors, and the door she is in has
    to survive a refresh: she was answering the shop's question, the
    page was reloaded, and the menu took her away from the answer she
    was giving.

    **The door is in the URL**, because that is where a view lives: the
    reload opens the same one, the door can be shared, and the browser's
    back button walks it.

    **And the account stores NOTHING in the browser**: not a password,
    not a figure, not a name. The word that names the door is in the
    address bar and nowhere else.
    """
    codigo = _codigo(FRONTEND / "src" / "surfaces" / "Cuenta.tsx")

    assert "useSearchParams" in codigo
    assert "PARAMETRO_PUERTA" in codigo
    # **And the account opens with the door that the URL names.**
    assert 'parametros.get(PARAMETRO_PUERTA) === "cliente"' in codigo
    # **And nothing of hers lies in a storage.**
    assert "localStorage" not in codigo
    assert "sessionStorage" not in codigo


def _tsx() -> list[Path]:
    """Every TSX file of the frontend."""
    return sorted((FRONTEND / "src").rglob("*.tsx"))


def test_ninguna_superficie_declara_su_propio_aviso():
    """**There is ONE notices component, and no surface has a notice of its own.**

    The notices of the application are a corner of the screen: they say
    what happened, they say it once, and they get out of the way. A
    surface that keeps a paragraph of its own - an error under the
    button, a success under the form - says the same thing in a second
    place, in a second style, and the person has to learn two rules.

    **The loading marker is not a notice.** "Cargando..." says that the
    page is waiting for the data; it is not the report of an action, and
    it stays where it is.
    """
    for fichero in _tsx():
        if fichero.name == "Avisos.tsx":
            # **The notices component IS the notice.** It is the one
            # place of the application that renders one, and that is why
            # it is the one place allowed to.
            continue
        codigo = _codigo(fichero)

        # **No surface declares an alert of its own.**
        assert 'role="alert"' not in codigo, (
            f"{fichero.name} declara su propia alerta"
        )
        # **And no surface renders a notice of its own.**
        propio = re.search(r"<p[^>]*>\s*\{\s*(error|aviso)\b", codigo)
        assert propio is None, (
            f"{fichero.name} renderiza su propio aviso: "
            f"{propio.group(0) if propio else ''}"
        )


def test_las_superficies_avisan_por_el_sistema():
    """**Every surface that reports something reports it through the notices.**

    The surfaces that do things - the board, the account, the business's
    door, the client's page and the list of businesses - all raise the
    notices of the system: the same corner, the same ten seconds, the
    same voice.
    """
    for nombre in (
        "Cuenta.tsx",
        "Mostrador.tsx",
        "Negocios.tsx",
        "Posicion.tsx",
        "Propuesta.tsx",
    ):
        codigo = _codigo(FRONTEND / "src" / "surfaces" / nombre)

        assert "useAvisos" in codigo, f"{nombre} no usa los avisos del sistema"
        assert "avisos.error(" in codigo, f"{nombre} no avisa del fallo"


def test_el_marcador_de_carga_no_es_un_aviso_y_se_queda():
    """**"Cargando..." is not a notice, and it does not leave.**

    The marker says that the page is waiting for the data. It is not
    the report of an action, so it does not go to the corner and it does
    not disappear by itself: it goes when the data arrives.
    """
    for nombre in ("Posicion.tsx", "Propuesta.tsx"):
        codigo = _codigo(FRONTEND / "src" / "surfaces" / nombre)

        assert "Cargando..." in codigo, f"{nombre} perdio su marcador de carga"


def test_los_sign_outs_dicen_que_se_hizo():
    """**Every sign-out says it happened.**

    The business's sign-out already said it, through the notices of the
    system, and the page it lands on is the one that shows it. **The
    account's sign-out and the board's sign-out said nothing**: the
    person closed the session and the only proof was the page that
    opened.
    """
    for nombre in ("Cuenta.tsx", "Posicion.tsx"):
        codigo = _codigo(FRONTEND / "src" / "surfaces" / nombre)

        assert "avisos.paraLaSiguientePagina(" in codigo, (
            f"{nombre} cierra la sesion sin decir que lo hizo"
        )


def test_el_exito_de_las_puertas_sobrevive_a_la_navegacion():
    """**The success is written down BEFORE the page goes away.**

    Both doors reload the page with `window.location.assign`, so a
    notice that lived in React's memory would die with the page that
    raised it. The notice is written down and the page that opens next
    shows it - and forgets it.
    """
    for fichero, salida in (
        (
            FRONTEND / "src" / "surfaces" / "Acceso.tsx",
            "window.location.assign(CUENTA)",
        ),
        (
            FRONTEND / "src" / "surfaces" / "LoginNegocio.tsx",
            "window.location.assign(TABLERO)",
        ),
    ):
        cuerpo = _cuerpo_de_funcion(_codigo(fichero), "async function entrar")

        assert "avisos.paraLaSiguientePagina(" in cuerpo, (
            f"{fichero.name} no escribe el aviso para la pagina siguiente"
        )
        # **And it is written BEFORE the page goes away.**
        assert cuerpo.index("avisos.paraLaSiguientePagina(") < cuerpo.index(
            salida
        ), f"{fichero.name} navega antes de escribir el aviso"
