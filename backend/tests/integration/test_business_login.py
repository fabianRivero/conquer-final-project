"""The central session enters a business with membership credentials."""

from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from tienda.models import MiembroDeTienda, PerfilTienda, Shop


@pytest.fixture
def business_context(db):
    user = User.objects.create_user(
        username="maria",
        password="personal-secret",
    )
    shop = Shop.objects.create(
        name="Tienda de María",
        opening_cash=Decimal("0.00"),
        currency="EUR",
    )
    perfil = PerfilTienda.objects.create(
        user=user,
        nombre="Tienda de María",
        shop=shop,
    )
    miembro = MiembroDeTienda.objects.create(
        perfil_tienda=perfil,
        user=user,
        rol="dueño",
    )
    miembro.establecer_credencial("maria-negocio", "business-secret")
    miembro.save(update_fields=["credencial_usuario", "credencial_clave"])
    return user, perfil, shop


def test_central_session_enters_selected_business_with_business_credential(
    business_context,
):
    user, perfil, shop = business_context
    api = APIClient()
    api.force_authenticate(user)

    response = api.post(
        "/api/v1/negocios/entrar/",
        {
            "perfil_tienda": perfil.id,
            "usuario": "maria-negocio",
            "clave": "business-secret",
        },
        format="json",
    )

    assert response.status_code == 200, response.content
    assert response.json()["rol"] == "dueño"
    assert response.json()["shop"] == shop.id
    assert api.session["shop_id"] == shop.id


def test_central_account_lists_business_memberships(business_context):
    """**The answer's shape, exactly.**

    **The shape grew and the test grew with it.** The account's page of
    "Mis negocios" shows the figures of the business and when she last
    entered it, so the answer carries them - and the assertion is still
    an EQUALITY, so any field that appears or disappears without a
    decision fails here.

    The figures are there because this person is the `dueño`: a
    `dependiente` does not get them, and the absence of the field is the
    boundary.
    """
    user, perfil, _ = business_context
    api = APIClient()
    api.force_authenticate(user)

    response = api.get("/api/v1/perfiles/")

    assert response.status_code == 200, response.content
    assert response.json()["tiendas"] == [
        {
            "id": perfil.id,
            "nombre": perfil.nombre,
            "direccion": "",
            "nif": "",
            "rol": "dueño",
            "puede_entrar": True,
            "moneda": "EUR",
            "ultimo_acceso": None,
            "clientes_con_fiado": 0,
            "por_cobrar": "0.00",
        }
    ]


def test_personal_password_cannot_enter_business_context(business_context):
    user, perfil, _ = business_context
    api = APIClient()
    api.force_authenticate(user)

    response = api.post(
        "/api/v1/negocios/entrar/",
        {
            "perfil_tienda": perfil.id,
            "usuario": "maria-negocio",
            "clave": "personal-secret",
        },
        format="json",
    )

    assert response.status_code == 401
    assert "shop_id" not in api.session
