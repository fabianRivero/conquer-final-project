"""El buscador y los filtros de las listas del negocio.

**La lógica se EJECUTA, y no se lee.** El filtro vive en el navegador
(`frontend/src/filtros.ts`), y Node corre un archivo TypeScript sin
compilarlo: asi la busqueda, el rango y la pagina se comprueban de
verdad, y no con una lectura del codigo.

**El contrato de la SUPERFICIE se lee, y se lee como codigo.** Los
cuatro gestores tienen buscador, filtros y paginacion, y la prueba lo
comprueba sobre el fuente - con los comentarios y las cadenas de
documentacion fuera, para que un comentario no pueda hacer pasar la
prueba por la razon equivocada.

**Los filtros son de la PAGINA y no de la API.** Las rutas siguen
respondiendo una lista desnuda - la forma que este proyecto usa en
todas partes - y el filtro es el trabajo de quien mira la lista. El
contrato de la API no se toca, y una prueba lo fija.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
FRONTEND = REPO / "frontend"
SRC = FRONTEND / "src"

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# The logic, EXECUTED
# ---------------------------------------------------------------------------


def _codigo(fichero: Path) -> str:
    """The file's CODE, with the comments and the docstrings removed.

    The contract is about the source that RUNS, not about the prose that
    explains it - and a check that can only pass is not a check.
    """
    texto = fichero.read_text(encoding="utf-8")
    texto = re.sub(r"/\*.*?\*/", "", texto, flags=re.S)
    texto = re.sub(r"^\s*//.*$", "", texto, flags=re.M)
    return texto


def _version_de_node(ejecutable: str) -> int:
    """The major version of the Node of this machine."""
    resultado = subprocess.run(
        [ejecutable, "--version"], capture_output=True, text=True, timeout=60
    )
    return int(resultado.stdout.strip().lstrip("v").split(".")[0])


@pytest.fixture
def node(tmp_path):
    """The Node of this machine, when it can run TypeScript directly.

    **Node 23 and later run a `.ts` file with no compiler at all.** An
    older Node cannot, and the tests of the logic SKIP - loudly - rather
    than fail for a reason that has nothing to do with the code.
    """
    ejecutable = shutil.which("node")
    if ejecutable is None:
        pytest.skip(
            "Node no esta instalado: la logica del filtro no se puede ejecutar."
        )
    version = _version_de_node(ejecutable)
    if version < 23:
        pytest.skip(
            f"Node {version} no puede correr TypeScript sin compilar: "
            "la logica del filtro no se puede ejecutar."
        )
    return ejecutable


#: The helper the scripts of Node use to say what went wrong.
PRELUDIO = """
function igual(obtenido, esperado, nombre) {
  const a = JSON.stringify(obtenido);
  const b = JSON.stringify(esperado);
  if (a !== b) {
    throw new Error(nombre + ": esperaba " + b + " y obtuvo " + a);
  }
}
"""


def _correr(node: str, tmp_path, cuerpo: str) -> subprocess.CompletedProcess:
    """Run a script of Node against the frontend's own filter module."""
    url = (SRC / "filtros.ts").as_uri()
    guion = tmp_path / "filtros.mjs"
    guion.write_text(
        'import { coincide, enRango, enRangoDeFechas, hayFiltros, normalizar, '
        'numero, paginar, POR_PAGINA } from "'
        + url
        + '";\n'
        + PRELUDIO
        + cuerpo,
        encoding="utf-8",
    )
    return subprocess.run(
        [node, str(guion)], capture_output=True, text=True, timeout=120
    )


def _afirmar(node: str, tmp_path, cuerpo: str) -> None:
    """Run the script and fail with what Node said when it does not pass."""
    resultado = _correr(node, tmp_path, cuerpo)
    assert resultado.returncode == 0, (
        "la logica del filtro fallo:\n"
        + (resultado.stdout or "")
        + (resultado.stderr or "")
    )


def test_la_busqueda_lee_el_nombre_el_apellido_y_el_alias_de_la_clienta(
    node, tmp_path
):
    """**One box, and the three fields are read TOGETHER.**

    The person at the counter knows the client by her name, by her
    surname or by the name the shop gives her - and the box finds her by
    any of the three.
    """
    _afirmar(
        node,
        tmp_path,
        """
        const campos = ["Ana Maria", "Ruiz", "Anita"];
        igual(coincide("Ana", campos), true, "por el nombre");
        igual(coincide("Ruiz", campos), true, "por el apellido");
        igual(coincide("Anita", campos), true, "por el alias");
        igual(coincide("Ana Ruiz", campos), true, "nombre y apellido juntos");
        igual(coincide("ruiz anita", campos), true, "apellido y alias juntos");
        igual(coincide("Perez", campos), false, "un apellido que no esta");
        igual(coincide("", campos), true, "una busqueda vacia");
        """,
    )


def test_la_busqueda_necesita_todas_sus_palabras(node, tmp_path):
    """**Every word of the search has to be in the row.**

    A word that is nowhere in the row rules the row out: a search that
    matched with ONE of its words would bring back a crowd.
    """
    _afirmar(
        node,
        tmp_path,
        """
        const campos = ["Ana Maria", "Ruiz", "Anita"];
        igual(coincide("Ana Ruiz", campos), true, "las dos palabras estan");
        igual(coincide("Ana Perez", campos), false, "una palabra no esta");
        igual(coincide("Ana Maria Ruiz Anita", campos), true, "las tres estan");
        """,
    )


def test_la_busqueda_no_distingue_acentos_ni_mayusculas(node, tmp_path):
    """**A person who types without the accents is looking for the person
    who has them.**

    And the case is not a thing either: "ana" and "Ana" are the same
    name.
    """
    _afirmar(
        node,
        tmp_path,
        """
        igual(normalizar("Beyoncé"), "beyonce", "los acentos se quitan");
        igual(coincide("ana", ["Ana Maria"]), true, "la mayuscula no cuenta");
        igual(coincide("ruiz", ["RUIZ"]), true, "la mayuscula del apellido");
        igual(coincide("belen", ["Bélén"]), true, "la palabra sin acento");
        """,
    )


def test_el_rango_de_figuras_admite_un_solo_extremo(node, tmp_path):
    """**A range with one end is a range.**

    "from 100" is not "from 100 to 100", and "until 50" is not "from 0
    to 50" that only shows the zeroes.
    """
    _afirmar(
        node,
        tmp_path,
        """
        igual(enRango("120.00", "100", ""), true, "desde 100");
        igual(enRango("80.00", "100", ""), false, "por debajo del minimo");
        igual(enRango("120.00", "", "200"), true, "hasta 200");
        igual(enRango("220.00", "", "200"), false, "por encima del maximo");
        igual(enRango("120.00", "", ""), true, "un rango sin extremos");
        igual(enRango("120.00", "100", "200"), true, "dentro del rango");
        igual(enRango("250.00", "100", "200"), false, "fuera del rango");
        igual(numero("12,50"), 12.5, "la coma es un separador decimal");
        igual(numero(""), null, "una cifra vacia no es una cifra");
        igual(numero("abc"), null, "unas letras no son una cifra");
        """,
    )


def test_una_figura_que_no_existe_no_esta_dentro_de_un_rango(node, tmp_path):
    """**A client with no limit has no available credit.**

    And a range of available credit does not find her: a figure that is
    not there cannot be inside a range, and a filter that says otherwise
    would show her where she does not belong.
    """
    _afirmar(
        node,
        tmp_path,
        """
        igual(enRango(null, "100", "200"), false, "sin limite no hay disponible");
        igual(enRango(undefined, "100", "200"), false, "sin figura no hay disponible");
        igual(enRango("0.00", "0", "10"), true, "un saldo de cero es un saldo");
        """,
    )


def test_el_rango_de_fechas_compara_dias(node, tmp_path):
    """**The book holds instants and the reader writes days.**

    The comparison is between the DAY of the instant and the day that
    was written.
    """
    _afirmar(
        node,
        tmp_path,
        """
        const instante = "2026-12-04T10:30:00+00:00";
        igual(enRangoDeFechas(instante, "2026-12-01", "2026-12-31"), true, "dentro");
        igual(enRangoDeFechas(instante, "2026-12-05", ""), false, "antes del desde");
        igual(enRangoDeFechas(instante, "", "2026-12-03"), false, "despues del hasta");
        igual(enRangoDeFechas(instante, "", ""), true, "un rango sin extremos");
        igual(enRangoDeFechas(instante, "2026-12-04", "2026-12-04"), true, "el mismo dia");
        """,
    )


def test_un_fiado_sin_fecha_de_pago_no_esta_en_un_rango_de_pagos(node, tmp_path):
    """**A fiado that was never paid has no payment date.**

    And it does not show up among the fiados paid in October.
    """
    _afirmar(
        node,
        tmp_path,
        """
        igual(enRangoDeFechas(null, "2026-10-01", "2026-10-31"), false, "sin pago");
        igual(enRangoDeFechas(undefined, "2026-10-01", "2026-10-31"), false, "sin fecha");
        igual(
          enRangoDeFechas("2026-10-15T08:00:00+00:00", "2026-10-01", "2026-10-31"),
          true,
          "pagado en octubre"
        );
        """,
    )


def test_la_pagina_muestra_quince_filas(node, tmp_path):
    """**A page is FIFTEEN rows.**

    It is a constant and not a number written where it is used: a list
    of fifteen in one manager and a list of twenty in another are two
    sizes for the same thing.
    """
    _afirmar(
        node,
        tmp_path,
        """
        igual(POR_PAGINA, 15, "el tamaño de la pagina");
        const filas = Array.from({ length: 40 }, (_, i) => i);
        igual(paginar(filas, 1).filas.length, 15, "la primera pagina");
        igual(paginar(filas, 2).filas.length, 15, "la segunda pagina");
        igual(paginar(filas, 3).filas.length, 10, "la ultima pagina");
        igual(paginar(filas, 1).total, 40, "el total de la lista");
        igual(paginar(filas, 1).paginas, 3, "las paginas de la lista");
        igual(paginar(filas, 2).filas[0], 15, "la segunda pagina sigue a la primera");
        """,
    )


def test_la_pagina_esta_siempre_dentro_del_rango(node, tmp_path):
    """**A filter that narrows the list does not leave the person on a
    page that does not exist.**

    And a list with no rows still has ONE page: a pager that divides by
    nothing is a pager that says nothing.
    """
    _afirmar(
        node,
        tmp_path,
        """
        const filas = Array.from({ length: 40 }, (_, i) => i);
        igual(paginar(filas, 9).pagina, 3, "una pagina de mas se corrige");
        igual(paginar(filas, 9).filas.length, 10, "y trae lo que hay");
        igual(paginar([], 1).paginas, 1, "una lista vacia tiene una pagina");
        igual(paginar([], 1).filas.length, 0, "y no trae filas");
        igual(paginar(filas, 0).pagina, 1, "la pagina cero es la primera");
        """,
    )


def test_los_filtros_saben_si_uno_esta_puesto(node, tmp_path):
    """**The way out of the filters is offered when there is something to
    undo.**

    And the page is not a filter: the person was already there before
    she touched a filter.
    """
    _afirmar(
        node,
        tmp_path,
        """
        igual(hayFiltros({ busqueda: "", pagina: 3 }), false, "nada puesto");
        igual(hayFiltros({ busqueda: "ana", pagina: 1 }), true, "una busqueda");
        igual(hayFiltros({ busqueda: "", estado: "aceptado", pagina: 1 }), true, "un estado");
        igual(hayFiltros({ busqueda: "", pagina: 1 }), false, "solo la pagina");
        """,
    )


# ---------------------------------------------------------------------------
# The contract of the surface
# ---------------------------------------------------------------------------


def test_las_cuatro_listas_tienen_su_buscador_y_su_paginacion():
    """**The four managers have the finder and the pager.**

    One piece of each in the four: a list that searches with one box and
    another that searches with three are two ways of doing the same
    thing, and the person has to learn both.
    """
    codigo = _codigo(SRC / "surfaces" / "NegocioLista.tsx")

    assert codigo.count("<BarraFiltros") == 4
    assert codigo.count("<BuscadorLista") == 4
    assert codigo.count("<PaginacionLista") == 4
    # And each of the four paginates its own list.
    assert codigo.count("paginar(") == 4


def test_los_cuatro_gestores_usan_las_mismas_piezas():
    """**The finder and the filters are ONE set of pieces.**

    The components live in a module of their own, and the four managers
    import them from there - a copy of the search box in four files is
    a search box that changes once and forgets three.
    """
    codigo = _codigo(SRC / "surfaces" / "NegocioLista.tsx")

    assert 'from "../components/FiltrosLista"' in codigo
    for pieza in (
        "BarraFiltros",
        "BuscadorLista",
        "EstadoFiltro",
        "FechasFiltro",
        "PaginacionLista",
        "RangoFiltro",
        "useFiltros",
    ):
        assert pieza in codigo, f"la pieza {pieza} no llega a los gestores"


def test_la_busqueda_de_clientes_lee_el_nombre_el_apellido_y_el_alias():
    """**The three fields of the client are read TOGETHER.**

    That is what makes ONE box enough for the name, the surname and the
    alias.
    """
    codigo = _codigo(SRC / "surfaces" / "NegocioLista.tsx")

    assert re.search(
        r"coincide\(\s*filtros\.busqueda,\s*\[\s*cliente\.nombres,\s*"
        r"cliente\.apellidos,\s*cliente\.alias,?\s*\]\s*\)",
        codigo,
    ), "la busqueda de la clienta no lee los tres campos"


def test_el_fiado_disponible_no_llega_a_la_dependiente():
    """**The available credit is the OWNER's policy.**

    The limit is not the `dependiente`'s, and the available credit is
    the limit read another way - so she does not even receive the
    figure, and the filter of it is not drawn for her.
    """
    codigo = _codigo(SRC / "surfaces" / "NegocioLista.tsx")

    assert re.search(
        r"\{esDueño \? \(\s*<RangoFiltro\s*id=\"clientes-disponible\"",
        codigo,
    ), "el filtro del fiado disponible no es solo del dueño"
    # And the filter does not even read the figure for her.
    assert re.search(
        r"esDueño\s*&&\s*!enRango\(\s*cliente\.disponible",
        codigo,
    ), "el filtro del fiado disponible se aplica a la dependiente"


def test_los_filtros_de_los_fiados_cubren_el_saldo_las_fechas_y_el_estado():
    """**The fiados are filtered by what the owner asks about them.**

    The client, the balance, the two dates and the state.
    """
    codigo = _codigo(SRC / "surfaces" / "NegocioLista.tsx")

    assert 'id="fiados-busqueda"' in codigo
    assert 'id="fiados-saldo"' in codigo
    assert 'id="fiados-fecha-fiado"' in codigo
    assert 'id="fiados-fecha-pago"' in codigo
    assert 'id="fiados-estado"' in codigo
    # And the search is by the client.
    assert "coincide(filtros.busqueda, [fiado.cliente])" in codigo


def test_los_filtros_de_los_productos_cubren_el_precio_y_el_estado():
    """**The catalogue is filtered by its name, its price and its state.**

    A retired product stays in what was already sold, so the state has
    two values and not one.
    """
    codigo = _codigo(SRC / "surfaces" / "NegocioLista.tsx")

    assert 'id="productos-busqueda"' in codigo
    assert 'id="productos-precio"' in codigo
    assert 'id="productos-estado"' in codigo
    assert "coincide(filtros.busqueda, [producto.nombre])" in codigo
    # The two states of a product.
    assert 'valor: "activo"' in codigo
    assert 'valor: "retirado"' in codigo


def test_los_dependientes_se_buscan_por_nombre_y_apellido():
    """**The staff is searched by the name and the surname.**

    The person at the counter knows the person by one name or by the
    other.
    """
    codigo = _codigo(SRC / "surfaces" / "NegocioLista.tsx")

    assert 'id="dependientes-busqueda"' in codigo
    assert "coincide(filtros.busqueda, [miembro.nombres, miembro.apellidos])" in codigo


def test_cualquier_filtro_nuevo_devuelve_la_lista_a_su_primera_pagina():
    """**A filter that narrows the list takes it back to its first page.**

    A filter that leaves the person on the third page of a list that now
    has one page hides the rows she is looking for.
    """
    codigo = _codigo(SRC / "components" / "FiltrosLista.tsx")

    assert "pagina: 1" in codigo
    # The change of a filter and the way back to zero both start again.
    assert codigo.count("pagina: 1") >= 2


def test_los_filtros_son_de_la_pagina_y_no_de_la_api():
    """**The routes answer the same list they answered before.**

    The filter is the work of the page, and the contract of the API is
    not touched: a bare list, as everywhere else in this project.
    """
    api = (SRC / "api" / "negocio.ts").read_text(encoding="utf-8")
    personal = (SRC / "api" / "personal.ts").read_text(encoding="utf-8")

    assert 'clientes: () => peticion("/negocio/clientes/")' in api
    assert 'fiados: () => peticion("/negocio/fiados/")' in api
    assert 'productos: () => peticion("/negocio/productos/")' in api
    assert 'listar: () => peticion("/tienda/personal/"' in personal
    # And no route grew a query string.
    assert "URLSearchParams" not in api
    assert "URLSearchParams" not in personal


def test_la_pagina_muestra_quince_y_no_otra_cosa():
    """**The size of the page is a constant of the frontend.**

    It is written once, in the module that owns the lists, and not four
    times in four managers.
    """
    codigo = _codigo(SRC / "filtros.ts")

    assert re.search(r"export const POR_PAGINA = 15;", codigo)
