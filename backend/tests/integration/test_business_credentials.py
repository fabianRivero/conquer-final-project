"""Business credentials are independent from the central account password."""

from decimal import Decimal

import pytest
from django.contrib.auth.models import User

from tienda.models import MiembroDeTienda, PerfilTienda, Shop


@pytest.fixture
def membership(db):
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
    return MiembroDeTienda.objects.create(
        perfil_tienda=perfil,
        user=user,
        rol="dueño",
    )


def test_business_credential_is_not_the_personal_password(membership):
    membership.establecer_credencial("maria-negocio", "business-secret")
    membership.save(update_fields=["credencial_usuario", "credencial_clave"])

    assert membership.comprobar_credencial("maria-negocio", "business-secret")
    assert not membership.comprobar_credencial("maria-negocio", "personal-secret")
    assert not membership.comprobar_credencial("maria", "business-secret")
    assert membership.credencial_clave != "business-secret"
