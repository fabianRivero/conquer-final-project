"""The login - the piece the plan does not have.

The design's route table says the staff surfaces answer "302 to login",
and the staff scope is "the `shop_id` written at login" - but no task of
the plan creates the route that writes it. The staff surface cannot work
without it, so it lives here, with the shell it enables.

Four properties, and they are the ones the design already assumes:

**It writes exactly ONE shop into the session.** A `User` may belong to
several `Shop` rows through `Shop.usuarios`, but a session names exactly
one, and `current_shop(request)` reads that one and nothing else. The
session's `shop_id` IS the staff scope.

**It authenticates the user with Django's own machinery.**
`django.contrib.auth.authenticate` checks the password against the
hashed one; the seed's accounts go through `set_password` like any
other.

**It needs the CSRF token.** It is a session-writing POST, and the same
origin contract that protects the API's mutations protects it: a
third-party page must not be able to sign a member of staff in and then
act as them.

**It refuses a user with no shop.** A user who belongs to no shop has
no staff scope, and a session with no shop names nothing: every staff
route answers 403. The login does not create a session for such a user,
because a session that carries no scope would look like a login and
behave like a refusal.
"""

from __future__ import annotations

from django.contrib.auth import authenticate
from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect


def _tienda_del_usuario(usuario):
    """The shop the session will name, or `None`.

    A `User` may belong to several shops, and a session names exactly
    one. The first of them is chosen - the shop's own order, which is
    the one the owner registered the staff member in - and the session
    carries that one id.

    The shop is looked up through the MEMBERSHIP, NOT through a field
    of the user: the role lives in the relation, and the relation names
    the business, and the business names its shop.
    """
    if usuario is None:
        return None
    return (
        usuario.miembros_de_tienda.order_by("perfil_tienda__id")
        .values_list("perfil_tienda__shop_id", flat=True)
        .first()
    )


@csrf_protect
def login_view(
    request: HttpRequest, template_name: str = "tienda/login.html"
) -> HttpResponse:
    """`GET`/`POST /tienda/login/` - the **legacy** staff sign-in.

    **It is the migration path, and it says so.** The staff who has no
    central account yet signs in here, with the credentials the shop
    gave them. The route moved from `/login/` when `/login/` became the
    person's own door: one URL, one audience, and the legacy one keeps
    its own.

    On a successful sign-in it writes `session["shop_id"]` and redirects
    to the owner's board. On a refusal it re-renders the form and writes
    NO session.
    """
    if request.method == "POST":
        usuario = authenticate(
            request,
            username=request.POST.get("username", ""),
            password=request.POST.get("password", ""),
        )
        tienda = _tienda_del_usuario(usuario)

        if usuario is None or tienda is None:
            # The refusal says nothing about WHICH part was wrong: a
            # message that says "no such user" is an oracle.
            return render(
                request,
                template_name,
                {"error": "Usuario o contraseña incorrectos."},
                status=401,
            )

        django_login(request, usuario)
        request.session["shop_id"] = tienda
        # **The whole scope, written together.** The session may be
        # coming from another business - the one the person entered
        # through its own door - and a scope that keeps the keys of that
        # other business is a lie: the sign-out would send her back to a
        # business she is not in.
        request.session.pop("perfil_tienda_id", None)
        request.session.pop("miembro_tienda_id", None)

        # **The access is the entry, whichever door it came through.**
        # This door opens the same business as the central account's
        # own, and the page of "Mis negocios" says when she last entered
        # it - so the answer must not depend on which door was used.
        _registrar_el_acceso(usuario, tienda)

        return redirect(reverse("app_posicion"))

    return render(request, template_name)


def _registrar_el_acceso(usuario, tienda_id) -> None:
    """Write the membership's last access: the person entered the shop.

    **It is the MEMBERSHIP's access, and not the shop's.** The page of
    "Mis negocios" says when SHE entered each of her businesses, and the
    membership is the relation that says both the person and the
    business.

    **A door that names no membership writes none.** The legacy door
    resolves the shop and not the profile, so the membership is found
    through the shop it belongs to - and a member of two shops of the
    same name would be ambiguous, so the first one wins, exactly as the
    shop's own resolution does.
    """
    from tienda.models import MiembroDeTienda

    miembro = (
        MiembroDeTienda.objects.filter(
            user=usuario, perfil_tienda__shop_id=tienda_id
        )
        .order_by("perfil_tienda__id")
        .first()
    )
    if miembro is None:
        return
    miembro.ultimo_acceso = timezone.now()
    miembro.save(update_fields=["ultimo_acceso"])


@login_required
def logout_view(request: HttpRequest) -> HttpResponse:
    """`POST /logout/` - the sign-out of the **whole session**.

    The person and every scope she held in it - the shop she was
    working in included - are gone, and the answer is the central
    login, `/login/`.

    **The business's own sign-out is a DIFFERENT route.** Closing a
    business is not closing the account: it is
    `POST /api/v1/negocios/salir/`, it takes the shop scope away and
    leaves the person signed in, and it answers with that business's
    own login, `/<tienda_id>/login/`.

    Two acts, two doors, and the route is what tells them apart: a
    session can hold both the account and the business, and only the
    act says which one is being closed.
    """
    django_logout(request)
    return redirect(reverse("login"))
