"""The last access of a membership - and the page that reads it.

**Why this column exists.** The account's page of "Mis negocios" shows
when the person last entered each of her businesses, and there was
nowhere to keep that fact: the membership knew when it was CREATED, and
the central account knew when the person signed in, and neither of those
is the access.

**It is `NULL` until she enters the business**, and the entry writes it.
The central sign-in does not: signing in to Confía is not entering a
business, and a column that claimed otherwise would be a lie about the
one thing the page exists to show.

**It is additive.** The column is nullable and has no default, so the
migration touches no existing row: the memberships that existed before it
keep saying "never entered", which is the truth about them - they had no
column to say otherwise.
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("tienda", "0011_el_rol_es_el_nombre_de_verdad"),
    ]

    operations = [
        migrations.AddField(
            model_name="miembrodetienda",
            name="ultimo_acceso",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
