"""The person's account - the routes of design §9.1, the person side.

**The person owns her account.** She creates it, she chose the username
and the password, and she is the only one who changes them. The shop
neither issues them nor knows them.

**Two mechanisms, and they never meet.** The staff signs in at
`/login/` with the credentials the shop gave them; the person signs in
here, with her own. The two sessions are of different kinds:

* the STAFF session carries the `shop_id` - it is the scope of the shop;
* the PERSON session carries no shop, because a person is not in a shop.
  She has profiles, and the profiles are hers.

That is why the person session reaches no staff route: `current_shop`
reads the session's `shop_id`, and there is none. And the staff session
reaches no client's route: the credential's routes are GONE, and the only
staff session, even a valid one.

**The refusals say nothing about WHICH part was wrong.** "No such user"
is an oracle, and an oracle is a way to enumerate accounts.
"""

from __future__ import annotations

from django.contrib.auth import authenticate
from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.contrib.auth.models import User
from django.db.models import Q
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from tienda.api.exceptions import DomainValidationError
from tienda.models import Customer, MiembroDeTienda, PerfilCliente, PerfilTienda, Shop
from tienda import services

#: The shortest password the owner accepted: **more than** five
#: characters. The rule lives here, next to the refusal that carries it.
CONTRASEÑA_MINIMA = 5


class SesionDePersona(BasePermission):
    """The request carries a PERSON's session.

    It is the person's own session - the one she opened with her
    username and her password - and it is not a staff session. A staff
    session names a shop; this one names a person, and the person is
    not in a shop.
    """

    def has_permission(self, request, view) -> bool:
        return es_sesion_de_persona(request)


def es_sesion_de_persona(request) -> bool:
    """Whether the request carries a PERSON's session.

    **One definition, and every surface uses it.** The API's permission
    class and the pages of the service ask the same question, and two
    answers to one question is how a person ends up on a page that the
    API refuses - or the other way round.

    The session is a person's when it is **authenticated** and it
    **names no shop**. A staff session names a shop, and the absence of
    the `shop_id` is what keeps the two apart.
    """
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return not request.session.get("shop_id")


class _ApiViewBase(APIView):
    """The base of the account's views.

    DRF's `APIView` accepts `put`, `patch` and `delete` by default, and
    an account route that would answer a `DELETE` if one were ever added
    is a route waiting for the accident. The base refuses them.
    """

    http_method_names = ["get", "post"]


class _RutaSinSesion(_ApiViewBase):
    """The base of the routes that AUTHENTICATE.

    They declare **no authentication class**, and they are **CSRF-exempt**
    - and both are the same decision.

    **Why no authentication class.** `SessionAuthentication` is what
    enforces the CSRF check, and it only runs when the session is what
    authenticated the request. A route whose whole job is to
    AUTHENTICATE has no session yet, so the check has nothing to
    protect.

    **Why CSRF-exempt.** The Django middleware checks every unsafe
    method, and it would refuse these routes before the view ever runs.
    That is correct for a **cookie**-based login - the staff's
    `login_view` carries `@csrf_protect` for exactly that reason, because
    a third-party page must not be able to sign a member of staff in.

    These routes are **not** cookie-based: the person sends her username
    and her password in the BODY, and the browser's cookies say nothing
    about who she is. A CSRF token would protect against a third-party
    page that makes the browser send a request **with her cookies** -
    and here there is nothing in the cookies to protect. The
    credentials in the body are the only thing that authenticates, and a
    third-party page cannot read them.

    The routes that act **with** a session - the profiles - use
    `SesionDePersona` and go through `SessionAuthentication`, so they
    carry the CSRF contract of every other mutation.
    """

    authentication_classes = []
    #: The route that AUTHENTICATES cannot demand an authenticated
    #: request: that is what it is for. The default permission of the API
    #: is `IsAuthenticated`, and this route is the one place where it
    #: cannot apply.
    permission_classes = []


@method_decorator(csrf_exempt, name="dispatch")
class CuentaRegistroView(_RutaSinSesion):
    """`POST /api/v1/cuenta/registro/` - the person creates her account.

    The account is hers: she chose the username and the password, and
    the row holds the **digest**, never the text.

    **And the row is hers too.** The body is `{username, password,
    alias?}` and the registration creates BOTH: the account and the
    `Customer` row that is her in the world of credit. The owner's rule
    is that a client without an account cannot have a fiado, so the two
    arrive together - a row without a person behind it is not a person,
    it is a row the owner wrote and nobody can answer.

    **And the client profile arrives with them.** The link's routes are
    the CLIENT's - `EsClienteConVinculo` asks for the profile and
    refuses a session without it - so an account without a profile is an
    account that cannot answer a shop. The shop's question would wait
    for her forever, and her own account would say that nobody had asked
    her anything.

    So the registration creates the THREE: the account, the row and the
    profile. The profile is still HERS - she creates it, in the act of
    creating her account, and nobody else may create one for her - and
    it says only that she is a client at all.

    The `alias` is the name she answers to, and it defaults to the
    username: the shop calls her by whatever name it knows her by, and
    the username is the one she chose.

    The username is unique, and the refusal says it is taken - which
    reveals nothing about the other person's account beyond that. It is
    a public name, like an email address, and it is not a secret: the
    secret is the password, and the password is hers alone.
    """

    def post(self, request):
        username = (request.data.get("username") or "").strip()
        password = request.data.get("password") or ""
        alias = (request.data.get("alias") or "").strip()

        if not username:
            return Response(
                {"codigo_error": "usuario_requerido", "detail": "El usuario es obligatorio."},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        if len(password) <= CONTRASEÑA_MINIMA:
            return Response(
                {
                    "codigo_error": "contraseña_corta",
                    "detail": "La contraseña debe tener mas de cinco caracteres.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        try:
            with transaction.atomic():
                usuario = User.objects.create_user(
                    username=username, password=password
                )
                # **The profile is hers, and she creates it.** The link's
                # routes are the client's, so an account without a
                # profile cannot answer a shop - and the question would
                # wait for her with nobody to answer it.
                PerfilCliente.objects.create(user=usuario)
                # **The row is hers, and she creates it.** The shop does
                # not create her and it does not issue her anything: the
                # row is the person in the world of credit, and the alias
                # is the name she answers to. The owner's rule is that a
                # client without an account cannot have a fiado, so the
                # account and the row arrive together.
                Customer.objects.create(
                    user=usuario,
                    alias=alias or username,
                    created_by=usuario,
                )
        except IntegrityError:
            # The username is taken. The refusal says WHICH it was and
            # nothing else: "that user exists" is an oracle.
            return Response(
                {
                    "codigo_error": "usuario_duplicado",
                    "detail": "Ese nombre de usuario ya esta en uso.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        return Response(
            {"id": usuario.id, "username": usuario.username},
            status=status.HTTP_201_CREATED,
        )


@method_decorator(csrf_exempt, name="dispatch")
class CuentaLoginView(_RutaSinSesion):
    """`POST /api/v1/cuenta/login/` - the person signs in.

    The refusal is **byte-identical** for an unknown user and for a
    wrong password: a message that says "no such user" is an oracle, and
    an oracle is a way to enumerate accounts.

    The session is written WITHOUT a `shop_id`: a person is not in a
    shop, and the absence is what keeps this session away from the
    staff routes.
    """

    def post(self, request):
        username = (request.data.get("username") or "").strip()
        password = request.data.get("password") or ""

        usuario = authenticate(request, username=username, password=password)

        if usuario is None:
            return Response(
                {
                    "codigo_error": "credenciales_invalidas",
                    "detail": "Usuario o contraseña incorrectos.",
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        django_login(request, usuario)
        # No `shop_id`: this session is a person's, not a shop's.
        request.session.pop("shop_id", None)

        return Response({"id": usuario.id, "username": usuario.username})


class CuentaLogoutView(_ApiViewBase):
    """`POST /api/v1/cuenta/logout/` - the person signs out.

    **It closes the CENTRAL account, and nothing else.** The session
    is flushed, so the person and every scope she held in it - the shop
    she was working in included - are gone.

    The refusal is not a thing here: signing out is always possible,
    and a signed-out person is a signed-out person.

    The response carries the **route the person goes to next**: the
    central login, `/login/`. The route is named by the server, not by
    the client, so the contract lives in one place.

    **It is NOT a route that authenticates, and it says so.** The
    authentication routes are CSRF-exempt because their authority is
    the BODY - a username and a password travel in it, and a cookie
    says nothing about who the person is. **This one carries no
    credentials at all**: its authority is the session, and the session
    is a cookie, so the CSRF check applies. A third-party page must not
    be able to close the account of the person who is reading.
    """

    permission_classes = []

    def post(self, request):
        django_logout(request)
        return Response({"ok": True, "redirigir": "/login/"})


class PerfilesView(_ApiViewBase):
    """`GET /api/v1/perfiles/` - the person's own profiles.

    The client profile is **one** - she is one client, wherever she buys
    on credit - and the shop profiles are **several**, the businesses she
    owns.

    **Each business carries the figures its OWNER may see.** The
    `dueño` of a business reads the customers that owe it and the total
    they owe it; the `dependiente` of that same business reads **neither**
    - the keys are not in her answer at all, and the card says "Sin
    permiso" in their place. The credit book is the owner's alone among
    the staff (CAC-02), and the boundary is the absence of the field and
    not a filter applied afterwards.

    **The last access is the entry, and not the sign-in.** It is the
    instant she last entered that business, and it is `None` until she
    does.
    """

    permission_classes = [SesionDePersona]

    def get(self, request):
        cliente = PerfilCliente.objects.filter(user=request.user).first()

        tiendas = []
        perfiles = (
            PerfilTienda.objects.filter(
                Q(user=request.user) | Q(miembros__user=request.user)
            )
            .distinct()
            .order_by("id")
        )
        ahora = timezone.now()
        for perfil in perfiles:
            miembro = (
                MiembroDeTienda.objects.filter(
                    perfil_tienda=perfil, user=request.user
                )
                .order_by("id")
                .first()
            )
            rol = miembro.rol if miembro is not None else "dueño"
            fila = {
                "id": perfil.id,
                "nombre": perfil.nombre,
                "direccion": perfil.direccion,
                "nif": perfil.nif,
                "rol": rol,
                "puede_entrar": miembro is not None and perfil.shop_id is not None,
                # **La moneda es del negocio, y no es una cifra.** La
                # tarjeta dice cuanto se le debe, y una cantidad sin su
                # moneda es una cantidad que miente.
                "moneda": (
                    perfil.shop.currency if perfil.shop_id is not None else None
                ),
                "ultimo_acceso": (
                    miembro.ultimo_acceso.isoformat()
                    if miembro is not None and miembro.ultimo_acceso is not None
                    else None
                ),
            }
            # **The figures are the OWNER's.** They are built only for
            # the `dueño` of the business, and only when the business
            # has a shop to read: a business without one is a name and
            # an address, and there is nothing to count.
            if rol == "dueño" and perfil.shop_id is not None:
                figuras = services.figuras_del_negocio(perfil.shop, ahora)
                fila.update(
                    {
                        "clientes_con_fiado": figuras["clientes_con_fiado"],
                        # **El Decimal cruza como cadena**, como en el
                        # resto de la API: un `float` no es un dinero.
                        # Y con **dos decimales**, porque es una cifra
                        # de dinero y no una cuenta.
                        "por_cobrar": f"{figuras['por_cobrar']:.2f}",
                    }
                )
            tiendas.append(fila)

        return Response(
            {
                "cliente": (
                    {"id": cliente.id} if cliente is not None else None
                ),
                "tiendas": tiendas,
            }
        )


class PerfilClienteView(_ApiViewBase):
    """`POST /api/v1/perfiles/cliente/` - the person creates her client
    profile.

    **One per person.** The uniqueness is a constraint, not a
    convention: two rows would be two clients, and she is one.
    """

    permission_classes = [SesionDePersona]

    def post(self, request):
        if PerfilCliente.objects.filter(user=request.user).exists():
            return Response(
                {
                    "codigo_error": "perfil_ya_existe",
                    "detail": "Ya tenes un perfil de cliente.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        perfil = PerfilCliente.objects.create(user=request.user)

        return Response(
            {"id": perfil.id}, status=status.HTTP_201_CREATED
        )


class PerfilTiendaView(_ApiViewBase):
    """`POST /api/v1/perfiles/tienda/` - the person creates a business.

    **Several**: a person may own more than one business, and each one
    carries its own name and its own data.
    """

    permission_classes = [SesionDePersona]

    def post(self, request):
        nombre = (request.data.get("nombre") or "").strip()
        if not nombre:
            return Response(
                {
                    "codigo_error": "nombre_requerido",
                    "detail": "El nombre del negocio es obligatorio.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        usuario_negocio = (request.data.get("usuario_negocio") or "").strip()
        clave_negocio = request.data.get("clave_negocio") or ""

        with transaction.atomic():
            shop = None
            if usuario_negocio or clave_negocio:
                if not usuario_negocio or len(clave_negocio) <= 5:
                    return Response(
                        {
                            "codigo_error": "credencial_invalida",
                            "detail": "El usuario y la contraseña del negocio son obligatorios.",
                        },
                        status=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )
                shop = Shop.objects.create(name=nombre)

            perfil = PerfilTienda.objects.create(
                user=request.user,
                nombre=nombre,
                direccion=(request.data.get("direccion") or "").strip(),
                nif=(request.data.get("nif") or "").strip(),
                shop=shop,
            )

            if shop is not None:
                miembro = MiembroDeTienda.objects.create(
                    perfil_tienda=perfil,
                    user=request.user,
                    rol="dueño",
                )
                miembro.establecer_credencial(usuario_negocio, clave_negocio)
                miembro.save(update_fields=["credencial_usuario", "credencial_clave"])

        return Response(
            {
                "id": perfil.id,
                "nombre": perfil.nombre,
                "direccion": perfil.direccion,
                "nif": perfil.nif,
                "puede_entrar": shop is not None,
            },
            status=status.HTTP_201_CREATED,
        )
