"""The shop's login, and the staff the shop gives a user.

**The login has three steps, and they are three questions:**

1. **Which shop?** The owner's list of the shops he owns. A
   `dependiente` has exactly one, so his list has one entry and the step
   disappears.
2. **Which role?** The owner, or one of the staff members the shop gave
   a user. The owner may act as a `dependiente` - and then he writes
   **that member's own credentials**, so the row that records the act
   says **the member acted** and not "the owner was at the counter".
3. **The credentials.** A username and a password.

**A username is globally unique.** A `dependiente` who works in two
shops has **two** users - one per shop - because each shop gives its
own. That is what makes the login unambiguous: the username already says
which shop he belongs to, and the login asks for no shop name.

**The refusal is byte-identical** for an unknown user and for a wrong
password: *"no such user" is an oracle*, and an oracle is a way to
enumerate accounts.

**The role is the MEMBERSHIP's.** The `MiembroDeTienda` names the shop,
and the role check filters by both - so a `dependiente` of one shop
holds no role in another.
"""

from __future__ import annotations

from django.contrib.auth import authenticate
from django.contrib.auth import login as django_login
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from tienda.api.exceptions import DomainValidationError
from tienda.api.cuenta import SesionDePersona
from tienda.api.permissions import SesionDeNegocio, current_shop
from tienda.models import MiembroDeTienda, PerfilTienda
from tienda import services

#: The keys of the **business scope** in the session.
#:
#: `shop_id` IS the scope - `current_shop` reads it and every staff
#: queryset is filtered through it - and the other two say WHICH
#: business and WHICH membership opened it.
#:
#: They live together and they leave together: the sign-out that closes
#: a business removes the three of them, and the sign-out that closes
#: the central account removes the session itself.
CLAVES_DE_NEGOCIO = ("shop_id", "perfil_tienda_id", "miembro_tienda_id")


class _RutaSinSesion(APIView):
    """The base of the routes that AUTHENTICATE.

    They declare **no authentication class** and **no permission**, and
    that is the same decision twice over: `SessionAuthentication` is what
    enforces the CSRF check and it only runs when the session is what
    authenticated the request, and a route whose whole job is to
    AUTHENTICATE has no session yet and cannot demand one.

    They are **CSRF-exempt** because their authority is the BODY: the
    username and the password travel in the request, and a cookie says
    nothing about who the person is.
    """

    authentication_classes = []
    permission_classes = []
    http_method_names = ["get", "post"]


class _ApiViewBase(APIView):
    """The base of the routes that act WITH a session."""

    http_method_names = ["get", "post"]


class _ApiViewConBorrado(APIView):
    """The base of the routes that may also remove a row.

    **Only the membership is removed.** The `DELETE` takes the staff
    member OFF the shop - the user and every row the member wrote in the
    book stay exactly where they are. It is a removal from the shop, not
    a deletion of a person.
    """

    http_method_names = ["get", "post", "patch", "delete"]


class EsDueñoDelNegocio(BasePermission):
    """The acting user is the OWNER of the session's business.

    **Only the owner gives staff.** Administrating the staff is the
    shop's POLICY - the same policy as the `credit_limit` and the
    catalogue - and the N5 gate did not open it.
    """

    def has_permission(self, request, view) -> bool:
        from tienda.api.permissions import current_shop, es_dueño

        user = getattr(request, "user", None)
        if user is None or not getattr(user, "is_authenticated", False):
            return False
        return es_dueño(user, current_shop(request))

    def has_object_permission(self, request, view, obj) -> bool:
        return True


class LoginTiendaView(_RutaSinSesion):
    """`POST /api/v1/tienda/login/` - the shop's sign-in.

    The body carries the credentials and, for the owner, the business.
    The **username alone resolves the shop** for a `dependiente`, because
    each shop gives its own users and the username is globally unique.

    The session that comes out carries the `shop_id` - the staff scope -
    and the role comes from the membership, never from a group.
    """

    def post(self, request):
        username = (request.data.get("username") or "").strip()
        password = request.data.get("password") or ""
        perfil_id = request.data.get("perfil_tienda")

        usuario = authenticate(request, username=username, password=password)
        if usuario is None:
            return Response(
                {
                    "codigo_error": "credenciales_invalidas",
                    "detail": "Usuario o contraseña incorrectos.",
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # The shop: the one the owner named, or the one the username
        # belongs to.
        #
        # **The profile is the SHOP's, and not the owner's.** The owner
        # may enter as one of his staff members - and that member does
        # not own the profile. So the profile is resolved by the
        # MEMBERSHIP of the acting user, and the membership names the
        # profile.
        membresias = list(
            MiembroDeTienda.objects.filter(user=usuario).select_related(
                "perfil_tienda"
            )
        )
        if perfil_id is not None:
            perfil = next(
                (
                    m.perfil_tienda
                    for m in membresias
                    if m.perfil_tienda_id == perfil_id
                ),
                None,
            )
        elif len(membresias) == 1:
            perfil = membresias[0].perfil_tienda
        else:
            # No membership, or more than one: the username alone does
            # not resolve the shop.
            perfil = None

        if perfil is None or perfil.shop_id is None:
            return Response(
                {
                    "codigo_error": "credenciales_invalidas",
                    "detail": "Usuario o contraseña incorrectos.",
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        django_login(request, usuario)
        request.session["shop_id"] = perfil.shop_id
        # **The whole scope, written together.** The two keys say WHICH
        # business and WHICH membership opened it, and a scope that keeps
        # the keys of another business is a lie: the sign-out would send
        # the person back to a business she is not in.
        request.session.pop("perfil_tienda_id", None)
        request.session.pop("miembro_tienda_id", None)

        # **The access is the entry, whichever door it came through.**
        # The legacy door opens the same business, and the page of "Mis
        # negocios" says when she last entered it - so the answer must
        # not depend on which door was used.
        miembro = MiembroDeTienda.objects.filter(
            user=usuario, perfil_tienda=perfil
        ).first()
        if miembro is not None:
            miembro.ultimo_acceso = timezone.now()
            miembro.save(update_fields=["ultimo_acceso"])

        return Response(
            {
                "usuario": usuario.username,
                "rol": (miembro.rol if miembro is not None else None),
                "perfil_tienda": perfil.id,
                "shop": perfil.shop_id,
            }
        )


class EntrarNegocioView(_ApiViewBase):
    """`POST /api/v1/negocios/entrar/` - enter one business context.

    The central personal session identifies which businesses the person may
    enter. The submitted credential belongs to the selected membership, not
    to the personal account. The legacy `/api/v1/tienda/login/` route remains
    available during migration.
    """

    permission_classes = [SesionDePersona]

    def post(self, request):
        perfil_id = request.data.get("perfil_tienda")
        usuario = (request.data.get("usuario") or "").strip()
        clave = request.data.get("clave") or ""

        miembro = (
            MiembroDeTienda.objects.select_related("perfil_tienda")
            .filter(user=request.user, perfil_tienda_id=perfil_id)
            .first()
        )
        if miembro is None or not miembro.comprobar_credencial(usuario, clave):
            return Response(
                {
                    "codigo_error": "credenciales_invalidas",
                    "detail": "Usuario o contraseña incorrectos.",
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        perfil = miembro.perfil_tienda
        if perfil.shop_id is None:
            return Response(
                {
                    "codigo_error": "negocio_sin_tienda",
                    "detail": "Este negocio todavia no esta habilitado.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        request.session["shop_id"] = perfil.shop_id
        request.session["perfil_tienda_id"] = perfil.id
        request.session["miembro_tienda_id"] = miembro.id

        # **The access is the entry, and it is written here.** The
        # account's page of "Mis negocios" says when she last entered
        # this business, and this is the act that answers it - the
        # central sign-in does not, because signing in to Confía is not
        # entering a business.
        miembro.ultimo_acceso = timezone.now()
        miembro.save(update_fields=["ultimo_acceso"])

        return Response(
            {
                "usuario": miembro.credencial_usuario,
                "rol": miembro.rol,
                "perfil_tienda": perfil.id,
                "shop": perfil.shop_id,
            }
        )


def _perfil_de_la_sesion(request) -> int | None:
    """The business profile the session is in, or `None`.

    The session names it directly when it was opened through
    `POST /api/v1/negocios/entrar/`. The legacy staff sign-in writes
    only the shop, and the profile is found through it.

    **The two must agree.** A scope whose profile names another shop is
    inconsistent - and an inconsistent scope sends the person back to
    the wrong business. So the profile is only trusted when it names the
    session's own shop, and otherwise the business is found through the
    membership the person holds in it.
    """
    from tienda.models import MiembroDeTienda

    shop_id = current_shop(request)
    if shop_id is None:
        return None

    perfil_id = request.session.get("perfil_tienda_id")
    if perfil_id is not None:
        perfil = PerfilTienda.objects.filter(
            id=perfil_id, shop_id=shop_id
        ).first()
        if perfil is not None:
            return perfil.id

    # The session names only the shop: the business is the one the
    # person is a member of.
    return (
        MiembroDeTienda.objects.filter(
            perfil_tienda__shop_id=shop_id, user=request.user
        )
        .order_by("id")
        .values_list("perfil_tienda_id", flat=True)
        .first()
    )


class SalirNegocioView(_ApiViewBase):
    """`POST /api/v1/negocios/salir/` - the person closes the business.

    **It closes the BUSINESS, not the person.** The shop scope leaves
    the session - the shop, the profile and the membership - and the
    central account stays open: the person is still signed in, and she
    can pick another business or read her client account.

    That is the whole point of the split the user asked for: signing
    out of a shop is not signing out of the account. The session is
    **not** flushed, because the flush would take the person with it.

    The response names the route she goes to next: **that business's
    own login**, `/<perfil_tienda_id>/login/`. The route is named by
    the server, so the contract lives in one place.
    """

    permission_classes = [SesionDeNegocio]

    def post(self, request):
        perfil_id = _perfil_de_la_sesion(request)
        for clave in CLAVES_DE_NEGOCIO:
            request.session.pop(clave, None)

        return Response(
            {
                "ok": True,
                "redirigir": (
                    f"/{perfil_id}/login/" if perfil_id is not None else "/login/"
                ),
            }
        )


class PersonalView(_ApiViewBase):
    """`GET` and `POST /api/v1/tienda/personal/` - the shop's staff.

    `POST` gives a staff member a user: the owner creates the `User` and
    the membership that says the role and the shop. `GET` lists them.
    """

    permission_classes = [EsDueñoDelNegocio]

    def _perfil(self, request):
        from tienda.api.permissions import current_shop

        shop_id = current_shop(request)
        if shop_id is None:
            return None
        return PerfilTienda.objects.filter(shop_id=shop_id).first()

    def get(self, request):
        perfil = self._perfil(request)
        if perfil is None:
            return Response([])
        return Response(
            [
                {
                    "id": miembro.id,
                    "username": miembro.user.username,
                    "usuario_personal": miembro.user.username,
                    # **The id of the USER, and not only the id of the
                    # membership.** The removal route names the person,
                    # and a list that only carries the membership's id
                    # cannot ask for the removal of the right one.
                    "user_id": miembro.user_id,
                    "usuario_negocio": miembro.credencial_usuario,
                    "rol": miembro.rol,
                    "creado_en": miembro.creado_en,
                    # **The name and the schedule of the member.** The
                    # dashboard of the business shows them, and a shop
                    # that does not say who works when cannot answer the
                    # phone.
                    "nombres": miembro.user.first_name,
                    "apellidos": miembro.user.last_name,
                    "horario": miembro.horario or "",
                }
                for miembro in MiembroDeTienda.objects.filter(
                    perfil_tienda=perfil, rol="dependiente"
                ).select_related("user").order_by("id")
            ]
        )

    def post(self, request):
        perfil = self._perfil(request)
        if perfil is None:
            return Response(status=status.HTTP_403_FORBIDDEN)

        # New flow: the person must already own a central account, and the
        # business credential is a separate username/password pair. The old
        # fields remain accepted for gradual migration.
        legacy = not request.data.get("usuario_personal")
        usuario_personal = (request.data.get("usuario_personal") or "").strip()
        usuario_negocio = (
            request.data.get("usuario_negocio") or request.data.get("username") or ""
        ).strip()
        clave_negocio = (
            request.data.get("clave_negocio") or request.data.get("password") or ""
        )
        rol = request.data.get("rol") or "dependiente"
        # **The name and the schedule of the member.** The shop gives
        # the access and it says who the person is and when she works -
        # that is the owner's own record of her staff.
        nombres = (request.data.get("nombres") or "").strip()
        apellidos = (request.data.get("apellidos") or "").strip()
        horario = (request.data.get("horario") or "").strip()

        if not usuario_personal:
            usuario_personal = usuario_negocio
        if not usuario_negocio:
            return Response(
                {
                    "codigo_error": "usuario_requerido",
                    "detail": "El nombre de usuario es obligatorio.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if len(clave_negocio) <= 5:
            return Response(
                {
                    "codigo_error": "contraseña_corta",
                    "detail": "La contraseña debe tener mas de cinco caracteres.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if rol not in MiembroDeTienda.MIEMBRO_ROLES:
            return Response(
                {
                    "codigo_error": "rol_desconocido",
                    "detail": "El rol no es valido.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        usuario = User.objects.filter(username=usuario_personal).first()
        if usuario is None:
            if legacy:
                usuario = User.objects.create_user(
                    username=usuario_personal,
                    password=clave_negocio,
                )
            else:
                return Response(
                    {
                        "codigo_error": "cuenta_personal_no_existe",
                        "detail": "La cuenta personal no existe.",
                    },
                    status=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
        if usuario is None:
            return Response(
                {
                    "codigo_error": "cuenta_personal_no_existe",
                    "detail": "La cuenta personal no existe.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        if MiembroDeTienda.objects.filter(
            perfil_tienda=perfil, user=usuario
        ).exists() or MiembroDeTienda.objects.filter(
            perfil_tienda=perfil, credencial_usuario=usuario_negocio
        ).exists():
            return Response(
                {
                    "codigo_error": "personal_ya_existe",
                    "detail": "Ese usuario ya esta en el personal de la tienda.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        try:
            with transaction.atomic():
                # **The shop gives the access, and it says who the person
                # is.** The names are Django's own - `first_name` and
                # `last_name` - and the schedule is the membership's.
                campos_usuario = []
                if nombres:
                    usuario.first_name = nombres
                    campos_usuario.append("first_name")
                if apellidos:
                    usuario.last_name = apellidos
                    campos_usuario.append("last_name")
                if campos_usuario:
                    usuario.save(update_fields=campos_usuario)

                miembro = MiembroDeTienda.objects.create(
                    perfil_tienda=perfil, user=usuario, rol=rol, horario=horario
                )
                miembro.establecer_credencial(usuario_negocio, clave_negocio)
                miembro.save(update_fields=["credencial_usuario", "credencial_clave"])
        except IntegrityError:
            return Response(
                {
                    "codigo_error": "personal_ya_existe",
                    "detail": "Ese usuario ya esta en el personal de la tienda.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        return Response(
            {
                "id": miembro.id,
                "username": usuario.username,
                "usuario_personal": usuario.username,
                "usuario_negocio": miembro.credencial_usuario,
                "rol": miembro.rol,
                "nombres": usuario.first_name,
                "apellidos": usuario.last_name,
                "horario": miembro.horario,
            },
            status=status.HTTP_201_CREATED,
        )

class PersonalMiembroView(_ApiViewConBorrado):
    """`PATCH` and `DELETE /api/v1/tienda/personal/{user_id}/` - the owner
    writes a staff member's record and takes them off the shop.

    It is a **removal from the shop**, not a deletion: the user and its
    rows stay, and the person keeps whatever account of her own she had.

    **The id of the route is the id of the PERSON**, and the list of the
    staff carries it for that reason. The membership has an id of its
    own and the two are not the same number - a route that took one and
    looked for the other would remove the wrong member.
    """

    permission_classes = [EsDueñoDelNegocio]

    def _miembro(self, request, user_id):
        from tienda.api.permissions import current_shop

        shop_id = current_shop(request)
        if shop_id is None:
            return None

        perfil = PerfilTienda.objects.filter(shop_id=shop_id).first()
        if perfil is None:
            return None

        return MiembroDeTienda.objects.filter(
            perfil_tienda=perfil, user_id=user_id
        ).select_related("user").first()

    def patch(self, request, user_id):
        """The owner writes the name and the schedule of a staff member.

        **The credential is NOT here.** It is rotated by its own route,
        and the two acts are not the same: a name is the shop's record
        of the person, and a password is the way in.
        """
        miembro = self._miembro(request, user_id)
        if miembro is None:
            return Response(status=status.HTTP_404_NOT_FOUND)

        try:
            services.exigir_campos_no_admitidos(
                request.data, {"nombres", "apellidos", "horario"}
            )

            with transaction.atomic():
                campos_usuario = []
                if "nombres" in request.data:
                    miembro.user.first_name = (
                        request.data.get("nombres") or ""
                    ).strip()
                    campos_usuario.append("first_name")
                if "apellidos" in request.data:
                    miembro.user.last_name = (
                        request.data.get("apellidos") or ""
                    ).strip()
                    campos_usuario.append("last_name")
                if campos_usuario:
                    miembro.user.save(update_fields=campos_usuario)

                if "horario" in request.data:
                    miembro.horario = (request.data.get("horario") or "").strip()
                    miembro.save(update_fields=["horario"])
        except DomainValidationError as exc:
            return Response(
                {"codigo_error": exc.codigo_error, "detail": exc.detail},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        return Response(
            {
                "id": miembro.id,
                "user_id": miembro.user_id,
                "username": miembro.user.username,
                "usuario_personal": miembro.user.username,
                "usuario_negocio": miembro.credencial_usuario,
                "rol": miembro.rol,
                "nombres": miembro.user.first_name,
                "apellidos": miembro.user.last_name,
                "horario": miembro.horario,
            }
        )

    def delete(self, request, user_id):
        from tienda.api.permissions import current_shop

        shop_id = current_shop(request)
        if shop_id is None:
            return Response(status=status.HTTP_403_FORBIDDEN)

        perfil = PerfilTienda.objects.filter(shop_id=shop_id).first()
        if perfil is None:
            return Response(status=status.HTTP_404_NOT_FOUND)

        miembro = MiembroDeTienda.objects.filter(
            perfil_tienda=perfil, user_id=user_id
        ).first()
        if miembro is None:
            return Response(status=status.HTTP_404_NOT_FOUND)

        miembro.delete()
        return Response({"ok": True})


class CredencialesNegocioView(_ApiViewBase):
    """`POST /api/v1/tienda/personal/{id}/credenciales/`.

    Only the business owner may rotate a member's business credential. The
    central personal password is never read or changed by this route.
    """

    permission_classes = [EsDueñoDelNegocio]

    def post(self, request, miembro_id):
        from tienda.api.permissions import current_shop

        miembro = (
            MiembroDeTienda.objects.select_related("perfil_tienda", "user")
            .filter(
                id=miembro_id,
                perfil_tienda__shop_id=current_shop(request),
            )
            .first()
        )
        if miembro is None:
            return Response(status=status.HTTP_404_NOT_FOUND)

        usuario_negocio = (request.data.get("usuario_negocio") or "").strip()
        clave_negocio = request.data.get("clave_negocio") or ""
        if not usuario_negocio or len(clave_negocio) <= 5:
            return Response(
                {
                    "codigo_error": "credencial_invalida",
                    "detail": "El usuario y la contraseña del negocio son obligatorios.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if MiembroDeTienda.objects.filter(
            perfil_tienda=miembro.perfil_tienda,
            credencial_usuario=usuario_negocio,
        ).exclude(id=miembro.id).exists():
            return Response(
                {
                    "codigo_error": "credencial_duplicada",
                    "detail": "Ese usuario ya existe en este negocio.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        miembro.establecer_credencial(usuario_negocio, clave_negocio)
        miembro.save(update_fields=["credencial_usuario", "credencial_clave"])
        return Response(
            {
                "id": miembro.id,
                "usuario_personal": miembro.user.username,
                "usuario_negocio": miembro.credencial_usuario,
                "rol": miembro.rol,
            }
        )
