"""The DATA migration that puts the role's rows in the vocabulary.

**The rename left the data behind.** The code says `dueño`; a database
that existed before the rename says `dueno`, and the CHECK constraint
that guarded it forbade the new spelling. The symptom is a silent
lockout: the owner signs in, the shop opens, and every staff route
answers 403.

The test builds the OLD state - the old constraint and a row with the
old spelling - runs the migration's own function, and asserts what it
produced.
"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import User
from django.db import connection

from tienda.models import MiembroDeTienda, PerfilTienda, Shop

pytestmark = pytest.mark.integration

#: The constraint's name, and the two vocabularies.
CONSTRAINT = "chk_miembrodetienda_rol_vocabulary"
ROL_ANTIGUO = "dueno"
ROL_NUEVO = "dueño"


def _migrar():
    """The migration's own data function, against the current database."""
    import importlib

    from django.apps import apps

    mod = importlib.import_module("tienda.migrations.0011_el_rol_es_el_nombre_de_verdad")
    mod.rol_al_vocabulario_nuevo(apps, connection)


def _dejar_el_vocabulario_viejo():
    """The database in the state the rename left it.

    **The constraint is part of the state**: it is what forbids the new
    spelling, and a row with the old one cannot be written without it.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            f"ALTER TABLE tienda_miembrodetienda "
            f"DROP CONSTRAINT IF EXISTS {CONSTRAINT}"
        )
        cursor.execute(
            f"ALTER TABLE tienda_miembrodetienda ADD CONSTRAINT {CONSTRAINT} "
            f"CHECK (rol IN ('{ROL_ANTIGUO}', 'dependiente'))"
        )


def _definicion_del_constraint() -> str:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT pg_get_constraintdef(oid) FROM pg_constraint
            WHERE conname = %s
            """,
            [CONSTRAINT],
        )
        fila = cursor.fetchone()
    return fila[0] if fila else ""


def test_la_migracion_reescribe_los_roles(db):
    """A member with the old spelling ends up with the new one.

    **And the constraint comes back with the new vocabulary**, so the
    old spelling can never be written again.
    """
    dueño = User.objects.create_user(username="dueño", password="x")
    tienda = Shop.objects.create(name="Tienda de prueba")
    perfil = PerfilTienda.objects.create(user=dueño, nombre="Tienda", shop=tienda)

    _dejar_el_vocabulario_viejo()
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO tienda_miembrodetienda "
            "(perfil_tienda_id, user_id, rol, credencial_usuario, "
            "credencial_clave, creado_en) "
            "VALUES (%s, %s, %s, '', '', now())",
            [perfil.id, dueño.id, ROL_ANTIGUO],
        )
        # **The deferred checks of the INSERT are fired now**, so the
        # migration's ALTER TABLE does not find pending trigger events on
        # the table - the same thing the migration does after its own
        # UPDATE.
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")

    _migrar()

    assert MiembroDeTienda.objects.get(perfil_tienda=perfil).rol == ROL_NUEVO
    definicion = _definicion_del_constraint()
    assert ROL_NUEVO in definicion
    assert ROL_ANTIGUO not in definicion


def test_el_vocabulario_del_modelo_y_el_de_la_base_dicen_lo_mismo(db):
    """**The code and the database speak the same vocabulary.**

    They drifted once: the code was renamed and the database was not,
    and the difference was a 403 on every route of the business.

    **Both directions.** A constraint that admitted the old spelling
    AND the new one would pass a test that only looks for what the model
    declares - and the old spelling is exactly the one that has to be
    gone.
    """
    from tienda.models import MIEMBRO_ROLES

    definicion = _definicion_del_constraint()

    for rol in MIEMBRO_ROLES:
        assert rol in definicion, (
            f"la base no admite el rol {rol!r} que el modelo declara"
        )
    assert ROL_ANTIGUO not in definicion, (
        "la base todavia admite el rol antiguo"
    )
