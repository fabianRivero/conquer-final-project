"""The design system's contract, asserted from the BACKEND's side.

The frontend's styles are a Sass design system: a token layer that names
the palette, and components that read the tokens instead of the colours.

**The contract that matters is that a colour lives in ONE place.** A
colour written inside a component is a colour the Figma designs cannot
change, and a colour the token layer does not know is a colour nobody
can find. So the rule is asserted against the SOURCE: no partial of the
stylesheet may carry a literal colour, and the only one that may is the
token layer.

The dependency is a contract too: the build needs `sass`, and
`npm --prefix frontend ci` - the command `render.yaml` runs to DEPLOY -
reads the lockfile. A `package.json` with `sass` and a lockfile without
it is a deploy that falls on Render and not here.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
FRONTEND = REPO / "frontend"
ESTILOS = FRONTEND / "src" / "styles"

pytestmark = pytest.mark.integration

# A literal colour: a hex, or a functional colour.
COLOR = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|\bhsla?\(", re.IGNORECASE)


def _parciales() -> list[Path]:
    return sorted(ESTILOS.glob("*.scss"))


def test_la_capa_de_tokens_es_el_unico_lugar_de_un_color():
    """**No partial but the token layer carries a colour.**

    The components read `var(--color-...)` and never a literal: that is
    what makes a design of Figma a change of VALUES and not a change of
    components.
    """
    for parcial in _parciales():
        if parcial.name == "_tokens.scss":
            continue
        fuente = parcial.read_text(encoding="utf-8")
        encontrado = COLOR.search(fuente)
        assert encontrado is None, (
            f"{parcial.name} lleva el color {encontrado.group(0)}: "
            "un color vive en la capa de tokens, no en un componente."
        )


def test_la_capa_de_tokens_declara_los_tokens():
    """The token layer declares the custom properties in `:root`."""
    fuente = (ESTILOS / "_tokens.scss").read_text(encoding="utf-8")

    assert ":root" in fuente
    for token in (
        "--color-bg",
        "--color-surface",
        "--color-text",
        "--color-text-muted",
        "--color-border",
        "--color-brand",
        "--color-accent",
        "--color-danger",
    ):
        assert f"{token}:" in fuente, f"falta el token {token}"


def test_los_botones_se_declaran_con_los_tokens():
    """The three variants of the action declare their colours as tokens.

    A variant says what it looks like with `--btn-bg`, `--btn-fg` and
    `--btn-bg-hover`, and the shell reads them. That is why a variant
    keeps its own colours inside a shell that paints its own buttons.
    """
    fuente = (ESTILOS / "_buttons.scss").read_text(encoding="utf-8")

    for variante in (".action-primary", ".action-secondary", ".action-amber"):
        bloque = fuente[fuente.index(variante) :]
        bloque = bloque[: bloque.index("}")]
        assert "--btn-bg:" in bloque, f"{variante} no declara su --btn-bg"
        assert "--btn-fg:" in bloque, f"{variante} no declara su --btn-fg"
        assert "--btn-bg-hover:" in bloque, f"{variante} no declara su --btn-bg-hover"

    # And the shell paints the button with what the variant says.
    assert "var(--btn-bg," in fuente
    assert "var(--btn-fg," in fuente


def test_el_estilo_se_importa_desde_la_entrada():
    """`main.tsx` imports the entry of the styles, and nothing else."""
    fuente = (FRONTEND / "src" / "main.tsx").read_text(encoding="utf-8")

    assert 'import "./styles/index.scss"' in fuente
    assert "styles.css" not in fuente


def test_la_entrada_carga_todos_los_parciales():
    """**Every partial of the directory is loaded by the entry.**

    A partial that nobody loads is a partial that nobody maintains, and
    a partial that is loaded twice is a rule that is applied twice.
    """
    entrada = (ESTILOS / "index.scss").read_text(encoding="utf-8")
    cargados = re.findall(r'@use\s+"([^"]+)"', entrada)

    for parcial in _parciales():
        if parcial.name == "index.scss":
            continue
        # A partial is referenced WITHOUT its leading underscore: the
        # file `_base.scss` is loaded with `@use "base"`.
        nombre = parcial.stem.lstrip("_")
        assert nombre in cargados, f"{parcial.name} no lo carga la entrada"

    for nombre in cargados:
        # Sass resolves a partial WITH or WITHOUT its leading underscore.
        existe = (ESTILOS / f"{nombre}.scss").exists() or (
            ESTILOS / f"_{nombre}.scss"
        ).exists()
        assert existe, f"la entrada carga {nombre} y ese parcial no existe"


def test_el_estilo_plano_no_esta():
    """The flat stylesheet is gone: the stylesheet is split by concern."""
    assert not (FRONTEND / "src" / "styles.css").exists()


def test_la_dependencia_de_sass_esta_declarada_y_en_el_lockfile():
    """**The build needs `sass`, and the lockfile has to agree.**

    `npm --prefix frontend ci` - the command `render.yaml` runs - reads
    the lockfile and NOT the `package.json`: a dependency that is not in
    the lockfile is a dependency the deploy does not have.
    """
    paquete = json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))
    assert "sass" in paquete["devDependencies"], "el build de Vite necesita sass"

    lockfile = FRONTEND / "package-lock.json"
    assert lockfile.exists(), "el lockfile es lo que lee `npm ci`"

    contenido = json.loads(lockfile.read_text(encoding="utf-8"))
    paquetes = contenido.get("packages", {})
    assert "node_modules/sass" in paquetes, "el lockfile no instala sass"

    # And the lockfile and the package.json agree, or `npm ci` refuses.
    raiz = paquetes.get("", {})
    declarados = dict(paquete.get("dependencies", {}))
    declarados.update(paquete.get("devDependencies", {}))
    for nombre, version in declarados.items():
        en_el_lockfile = raiz.get("dependencies", {}).get(
            nombre
        ) or raiz.get("devDependencies", {}).get(nombre)
        assert en_el_lockfile == version, (
            f"{nombre} es {version} en el package.json y {en_el_lockfile} "
            "en el lockfile: `npm ci` fallaria."
        )
