"""The client profile arrives with the account.

**The accounts that already exist are owed the profile.** The
registration creates the client profile with the account and the
`Customer` row - the link's routes are the CLIENT's, and a session
without a profile is refused by them. The accounts that were created
before that rule have the row and NO profile, so the shop's question
reached them and their own account answered 403: the person saw «No hay
ninguna tienda que te haya preguntado todavia.» while a shop was
waiting for her answer.

**The rows are CREATED, and nothing else is touched.** No row is
changed and no row is deleted: the migration gives the profile to every
account that has a `Customer` row - the accounts that ARE clients - and
it stops there. The staff of a shop are not clients, so they keep their
answer.

**It is ATOMIC, and there is nothing after it.** The `0004` failed a
deploy because its `RunPython` wrote rows and a schema operation
created an index afterwards: PostgreSQL refuses the index while the
writes have pending trigger events. This migration writes rows and
**nothing comes after** - the table and its indexes are already there -
so the writes and the commit share one transaction and there is no index
to refuse.

**The reverse does nothing, and it says why.** The migration cannot
tell its own rows from the ones a person created by hand: both are the
profile of a person with a `Customer` row. So the reverse leaves them
all, and leaving a profile behind breaks nothing - it says the person
is a client, and the person is one.
"""

from django.conf import settings
from django.db import migrations


def crear_los_perfiles_que_faltan(apps, schema_editor):
    """**The profile of every account that is a client.**

    An account with a `Customer` row IS a client: the row is the person
    in the world of credit, and the registration creates it together
    with the account. The profile says the same thing to the routes of
    the link, and this is the step that makes the two agree for the
    accounts that were created before the rule.
    """
    Customer = apps.get_model("tienda", "Customer")
    PerfilCliente = apps.get_model("tienda", "PerfilCliente")

    ya_lo_tienen = set(PerfilCliente.objects.values_list("user_id", flat=True))

    for cliente in Customer.objects.filter(user__isnull=False):
        if cliente.user_id in ya_lo_tienen:
            continue
        PerfilCliente.objects.create(user_id=cliente.user_id)
        ya_lo_tienen.add(cliente.user_id)


class Migration(migrations.Migration):
    dependencies = [
        ("tienda", "0013_el_horario_del_miembro"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(
            crear_los_perfiles_que_faltan,
            migrations.RunPython.noop,
        ),
    ]
