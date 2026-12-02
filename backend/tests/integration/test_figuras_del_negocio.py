"""Las cifras del negocio en la cuenta de la persona.

**La página de "Mis negocios" muestra dos cifras del negocio** — los
clientes que le deben y lo que le deben — y el **último acceso**. Esta
prueba es la garantía de las tres.

**Las cifras son del dueño, y solo del dueño.** El libro de crédito es
del `dueño` entre el personal (CAC-02), y la respuesta del `dependiente`
**no lleva las claves**: la frontera es la ausencia del campo, y no un
filtro aplicado después.

**El último acceso lo escribe la ENTRADA al negocio**, y no el inicio
de sesión central: entrar en Confía no es entrar en un negocio.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from tests.integration.personas import crear_persona

from tienda.models import LedgerEntry, MiembroDeTienda, PerfilTienda, Shop

pytestmark = pytest.mark.integration


@pytest.fixture
def duena(db):
    """Una persona que es la DUEÑA de un negocio, con dos deudores.

    **Los deudores tienen vinculo ACEPTADO**: un vinculo pendiente es una
    pregunta y no una deuda, y la escalera solo cuenta deudas.
    """
    usuario, _cliente = crear_persona(username="duena")
    shop = Shop.objects.create(
        name="Tienda de la duena", opening_cash=Decimal("150.00")
    )
    perfil = PerfilTienda.objects.create(
        user=usuario,
        nombre=shop.name,
        direccion="Cra. 12 #45-08",
        nif="",
        shop=shop,
    )
    MiembroDeTienda.objects.create(
        perfil_tienda=perfil, user=usuario, rol="dueño"
    )

    for alias, monto in (("Ana", Decimal("30.00")), ("Beto", Decimal("12.50"))):
        _u, cliente = crear_persona(
            username=alias.lower(), alias=alias, shop=shop, dueño=usuario
        )
        LedgerEntry.objects.create(
            shop=shop,
            customer=cliente,
            user=usuario,
            kind="cargo",
            amount=monto,
            occurred_at=timezone.now(),
        )

    return usuario, perfil, shop


@pytest.fixture
def dependiente(db):
    """Una persona que es DEPENDIENTE de un negocio."""
    usuario, _cliente = crear_persona(username="cajero")
    shop = Shop.objects.create(
        name="Tienda del cajero", opening_cash=Decimal("150.00")
    )
    perfil = PerfilTienda.objects.create(
        user=shop.usuarios.first() or usuario,
        nombre=shop.name,
        direccion="",
        nif="",
        shop=shop,
    )
    MiembroDeTienda.objects.create(
        perfil_tienda=perfil, user=usuario, rol="dependiente"
    )
    return usuario, perfil, shop


def _api(usuario):
    api = APIClient()
    api.force_authenticate(usuario)
    return api


def test_la_duena_ve_las_cifras_de_su_negocio(duena):
    """Los clientes que le deben y lo que le deben: los de SU negocio.

    **La cuenta las cuenta con la MISMA escalera que el tablero.** Dos
    implementaciones de la escalera serian dos respuestas a una pregunta,
    y la segunda se separaria de la primera sin que nada lo notara.
    """
    usuario, _perfil, _shop = duena

    respuesta = _api(usuario).get(reverse("api:perfiles"))

    assert respuesta.status_code == 200
    tienda = respuesta.json()["tiendas"][0]
    assert tienda["clientes_con_fiado"] == 2
    assert Decimal(tienda["por_cobrar"]) == Decimal("42.50")


def test_el_dependiente_no_ve_las_cifras(dependiente):
    """El `dependiente` no recibe las claves, y no un cero.

    **La frontera es la AUSENCIA del campo.** Un cero seria un numero -
    y un numero que dice "no debe nada" es una respuesta que el sistema
    no dio. La tarjeta dice "Sin permiso" en su lugar.
    """
    usuario, _perfil, _shop = dependiente

    respuesta = _api(usuario).get(reverse("api:perfiles"))

    assert respuesta.status_code == 200
    tienda = respuesta.json()["tiendas"][0]
    assert "clientes_con_fiado" not in tienda
    assert "por_cobrar" not in tienda


def test_el_ultimo_acceso_lo_escribe_la_entrada_al_negocio(duena):
    """La entrada al negocio escribe el acceso, y la cuenta lo lee.

    **Y antes de entrar no hay acceso**: la columna es `None` y la
    tarjeta dice que nunca entro. Un acceso que se inventa al leer seria
    una mentira con fecha.
    """
    usuario, perfil, _shop = duena
    miembro = MiembroDeTienda.objects.get(perfil_tienda=perfil, user=usuario)
    miembro.credencial_usuario = "duena"
    miembro.credencial_clave = ""
    miembro.establecer_credencial("duena", "secreta123")
    miembro.save(update_fields=["credencial_usuario", "credencial_clave"])

    antes = _api(usuario).get(reverse("api:perfiles")).json()["tiendas"][0]
    assert antes["ultimo_acceso"] is None

    entrada = _api(usuario).post(
        reverse("api:negocio_entrar"),
        {"perfil_tienda": perfil.id, "usuario": "duena", "clave": "secreta123"},
        format="json",
    )
    assert entrada.status_code == 200, entrada.content

    despues = _api(usuario).get(reverse("api:perfiles")).json()["tiendas"][0]
    assert despues["ultimo_acceso"] is not None
    # Y es una INSTANTE, no una cadena cualquiera: el que la pagina
    # muestra es "hace 3 dias", y eso sale de un ISO-8601.
    assert despues["ultimo_acceso"].startswith("20")


def test_la_entrada_fallida_no_escribe_el_acceso(duena):
    """Una credencial que no es no es una entrada, y no deja acceso.

    **La escritura va DESPUES del refusal.** Si el acceso se escribiera
    al principio, un intento fallido pondria "hoy" en la tarjeta de una
    persona que nunca entro.
    """
    usuario, perfil, _shop = duena
    miembro = MiembroDeTienda.objects.get(perfil_tienda=perfil, user=usuario)
    miembro.establecer_credencial("duena", "secreta123")
    miembro.save(update_fields=["credencial_usuario", "credencial_clave"])

    entrada = _api(usuario).post(
        reverse("api:negocio_entrar"),
        {"perfil_tienda": perfil.id, "usuario": "duena", "clave": "incorrecta"},
        format="json",
    )
    assert entrada.status_code == 401

    miembro.refresh_from_db()
    assert miembro.ultimo_acceso is None


def test_un_negocio_sin_tienda_no_tiene_cifras(db):
    """Un negocio que todavia no es tienda es un nombre, y no una cifra.

    **No hay libro que contar.** El perfil sin `shop` no tiene ni
    clientes ni debt, y la respuesta no inventa las claves.
    """
    usuario, _cliente = crear_persona(username="sin-tienda")
    PerfilTienda.objects.create(
        user=usuario,
        nombre="Negocio sin tienda",
        direccion="",
        nif="",
        shop=None,
    )

    respuesta = _api(usuario).get(reverse("api:perfiles"))

    assert respuesta.status_code == 200
    tienda = respuesta.json()["tiendas"][0]
    assert tienda["rol"] == "dueño"
    assert "clientes_con_fiado" not in tienda
    assert "por_cobrar" not in tienda


def test_la_puerta_legada_tambien_escribe_el_acceso(duena):
    """La puerta legacy `/tienda/login/` abre el negocio: y ES una entrada.

    **El acceso es la entrada, por la puerta que venga.** La puerta
    legacy es la que el personal sin cuenta central usa, y si abre el
    negocio, entonces la persona entro - y la pagina de "Mis negocios"
    tiene que decir "hoy".

    **Sin la membresia no hay nada que escribir**, y la entrada sigue
    funcionando: la puerta del negocio es de SU personal.
    """
    usuario, perfil, _shop = duena
    miembro = MiembroDeTienda.objects.get(perfil_tienda=perfil, user=usuario)
    miembro.establecer_credencial("duena", "secreta123")
    miembro.save(update_fields=["credencial_usuario", "credencial_clave"])

    cliente = Client()
    respuesta = cliente.post(
        reverse("login_tienda"),
        {"username": "duena", "password": "secreta123"},
    )

    assert respuesta.status_code == 302, respuesta.status_code
    miembro.refresh_from_db()
    assert miembro.ultimo_acceso is not None
