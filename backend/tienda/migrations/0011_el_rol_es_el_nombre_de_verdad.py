"""The role's name is the name the code uses - and the DATA follows it.

**The vocabulary changed and the data did not.** The commit that renamed
the role from `dueno` to `dueño` changed the code, the seed AND the
migration `0004` - and `0004` was already applied. Django does not re-run
an applied migration, so **every database that existed before the
rename kept the old CHECK constraint and the old rows**:

    CHECK (rol IN ('dueno', 'dependiente'))

while the code only knows one role:

    GRUPO_DUEÑO = "dueño"

**And the symptom is a silent lockout.** The owner signs in, the shop
opens, and every staff route answers 403 - `rol_en_la_tienda` returns
`dueno`, and `dueno` is not a role the code recognises. The person is in
the business and the business refuses to answer.

**This migration is the DATA half of that rename.** It drops the
constraint, rewrites the rows, and puts the constraint back with the
vocabulary the code speaks.

**It is safe on a database that is already correct**: the drop and the
add are the same constraint, and the rewrite touches no row.
"""

from django.db import migrations

#: The constraint's name. It did not change - what changed is the set of
#: values it allows, and the name is what lets the migration find it.
CONSTRAINT = "chk_miembrodetienda_rol_vocabulary"

#: The role's name before the rename, and the one after it.
ROL_ANTIGUO = "dueno"
ROL_NUEVO = "dueño"

#: The other role, which the rename did not touch.
ROL_DEPENDIENTE = "dependiente"


def rol_al_vocabulario_nuevo(apps, schema_editor):
    """Rewrite the roles, and the constraint that guards them.

    **The order is the whole point.** The constraint is dropped FIRST,
    because it is the constraint that forbids the new spelling; then the
    rows are rewritten; and only then is it put back, with the values
    the code speaks. The other order cannot run at all.

    **The table's name is a literal and not a quoted one**: it is the
    project's own table, with no character that needs quoting, and the
    function is also called from the tests with the connection itself
    as the second argument.
    """
    tabla = "tienda_miembrodetienda"

    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            f"ALTER TABLE {tabla} DROP CONSTRAINT IF EXISTS {CONSTRAINT}"
        )

    Miembro = apps.get_model("tienda", "MiembroDeTienda")
    Miembro.objects.filter(rol=ROL_ANTIGUO).update(rol=ROL_NUEVO)

    with schema_editor.connection.cursor() as cursor:
        # **The deferred checks are fired NOW.** The foreign keys of the
        # table are DEFERRABLE INITIALLY DEFERRED, so the UPDATE left
        # their trigger events pending - and PostgreSQL refuses an
        # ALTER TABLE on a table with pending events. Firing them
        # immediately is what lets the constraint come back in the same
        # transaction.
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")

    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            f"ALTER TABLE {tabla} ADD CONSTRAINT {CONSTRAINT} "
            f"CHECK (rol IN (%s, %s))",
            [ROL_NUEVO, ROL_DEPENDIENTE],
        )


class Migration(migrations.Migration):
    dependencies = [
        ("tienda", "0010_miembrodetienda_credencial_clave_and_more"),
    ]

    operations = [
        migrations.RunPython(rol_al_vocabulario_nuevo, migrations.RunPython.noop),
    ]
