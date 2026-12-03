from django.db import migrations, models


class Migration(migrations.Migration):
    """The schedule of the members.

    **It is additive and it is NULLABLE.** The column is added without a
    default, so every membership that existed before this migration reads
    `NULL` - and an `INSERT` written before the column existed still
    works: a column that refuses a null would break the writes of the
    past.

    The constraint of the roles and the rows of the roles are not
    touched - the migration only adds a column.
    """

    dependencies = [
        ("tienda", "0012_el_ultimo_acceso_del_miembro"),
    ]

    operations = [
        migrations.AddField(
            model_name="miembrodetienda",
            name="horario",
            field=models.CharField(blank=True, max_length=200, null=True),
        ),
    ]
