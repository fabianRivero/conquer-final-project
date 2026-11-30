"""The permission model of design §7 — two scopes, and they never mix.

Two principals, and only one of them is a role:

* the **staff** — a Django user in the membership, resolved from the
  session;
* the **person** — the client, who owns her account and signs in with it.

**Each principal class has exactly one source of scope, and the scope is a
property of the ROUTE, never of the request.** A staff route reads the
session; a person's route reads her session and refuses one that names a
shop. There is no route that accepts both — the design §8.

**The credential is GONE.** The `codigo` that opened the client's own
statement was the third audience, and the 10.6 removed it: a client
without an account cannot have a fiado, and without a fiado there is no
debt to pay. The person has an account, and her account is her only
door.

Two mechanisms carry the invariant, and this module is one of them:

* `RoleRequired` and `IsDueño` — the staff side, by the membership;
* `current_shop(request)` — the **single reader** of the staff scope. Every
  staff queryset is filtered through it, so a request can never reach a row
  of another shop.

The person's side lives in `cuenta.py`: `SesionDePersona` reads the
session and refuses one that names a shop, and `EsClienteConVinculo`
adds the client profile. The split is deliberate: `permissions.py` knows
about roles and shops, and nothing else.
"""

from __future__ import annotations

from django.core.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission

from tienda.api.exceptions import (
    CODIGO_PERMISO_INSUFICIENTE,
    CUERPO_PERMISO_INSUFICIENTE,
)

#: The two shop roles. They live in the `MiembroDeTienda` - the
#: MEMBERSHIP - and not in a global Django group: a `dependiente` of one
#: shop is a `dependiente` of that shop and of no other, and a global
#: group said nothing about which shop it belonged to.
GRUPO_DUEÑO = "dueño"
GRUPO_DEPENDIENTE = "dependiente"


def rol_en_la_tienda(user, shop_id) -> str | None:
    """The role `user` holds in the shop `shop_id`, or `None`.

    **The role is the relation's, and the relation names the shop.** A
    `dependiente` of one shop is a `dependiente` of that shop and of no
    other, and the query says so: it filters by BOTH the person and the
    shop. The old check - a global group - answered "is this person a
    `dependiente`?" and the answer was the same in every shop.

    `None` means **no role in this shop**, and it is a refusal: there is
    no default role and no fallback.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    if shop_id is None:
        return None

    from tienda.models import MiembroDeTienda

    return (
        MiembroDeTienda.objects.filter(
            user=user, perfil_tienda__shop_id=shop_id
        )
        .values_list("rol", flat=True)
        .first()
    )


def es_dueño(user, shop_id=None) -> bool:
    """Whether the user is the OWNER of the shop.

    The shop is the session's: the role belongs to a membership, and a
    membership belongs to a shop. When the caller has no shop - the
    login, which is choosing one - the answer is `False`.
    """
    return rol_en_la_tienda(user, shop_id) == GRUPO_DUEÑO


def es_dependiente(user, shop_id=None) -> bool:
    """Whether the user is a `dependiente` of the shop."""
    return rol_en_la_tienda(user, shop_id) == GRUPO_DEPENDIENTE


def current_shop(request):
    """The shop of the acting staff session — the **only** reader of it.

    The scope is `request.session["shop_id"]`, written at login and never
    read from a request parameter or a body field. The shop id itself is
    never taken from the URL: the URL names a customer, not a shop.

    A request with no staff session, or with a session that names no shop,
    has **no** staff scope, and every staff endpoint answers 403. There is
    no default shop and no fallback: a missing scope is a refusal, not an
    absence.
    """
    session = getattr(request, "session", None)
    if session is None:
        return None
    shop_id = session.get("shop_id")
    if shop_id is None:
        return None
    return shop_id


def exigir_shop(request):
    """The shop of the acting staff session, or a refusal.

    The refusal raises DRF's `PermissionDenied`, which the handler of
    `exceptions.py` turns into the fixed 403 body — no request data, no
    identifier, no count.
    """
    shop_id = current_shop(request)
    if shop_id is None:
        raise PermissionDenied(CUERPO_PERMISO_INSUFICIENTE["detail"])
    return shop_id


class RoleRequired(BasePermission):
    """The acting user must hold one of the named roles **in the session's shop**.

    DRF instantiates the classes in `permission_classes`, so the roles
    cannot be constructor arguments: a view declares
    `permission_classes = [RoleRequired]` and the roles live in the class
    attribute `roles`. A subclass names them:

        class CashView(APIView):
            permission_classes = [RoleRequired]
            roles = ("dueño", "dependiente")

    **The role is checked against the session's shop.** The membership
    names the shop, so a `dependiente` of one shop holds no role in
    another - and a request whose session names no shop is refused
    outright.

    The message carries no request data: it says which role was required and
    nothing about who the request is.
    """

    #: The roles that are admitted. Overridden by the subclass.
    roles: tuple[str, ...] = ()

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        if user is None or not getattr(user, "is_authenticated", False):
            return False
        shop_id = current_shop(request)
        if shop_id is None:
            return False
        return rol_en_la_tienda(user, shop_id) in self.roles

    def has_object_permission(self, request, view, obj) -> bool:
        # The object-level check is the shop filter, and it lives in the
        # queryset: `current_shop(request)` scopes every row before it is
        # fetched, so there is never an unscoped object to check.
        return True


class SoloPersonal(RoleRequired):
    """The two shop roles, and only them.

    The cash, the close and the position are the shop's business: the
    `dueño` and the `dependiente` may both take part in them, and the
    client may not.
    """

    roles = (GRUPO_DUEÑO, GRUPO_DEPENDIENTE)


class SoloDueño(RoleRequired):
    """The `dueño`, and only the `dueño`.

    The credit book's POLICY is the owner's alone: the `credit_limit`, the
    suspension, the catalogue and the credential answer 403 to the
    `dependiente`, with no partial data in any field (design §7.1).

    The `dependiente` READS the credit book - it collects the payments -
    and it does so through a **reduced schema** that declares the debts
    and none of these fields. The reading and the policy are two
    different capabilities.
    """

    roles = (GRUPO_DUEÑO,)


class IsDueño(BasePermission):
    """The acting user must be the OWNER of the session's shop.

    The credit book's POLICY is the owner's alone. The `dependiente`
    answers 403 on every credit-book route, with no partial data in any
    field (design §7.1).
    """

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        if user is None or not getattr(user, "is_authenticated", False):
            return False
        return es_dueño(user, current_shop(request))

    def has_object_permission(self, request, view, obj) -> bool:
        return True


class SesionDeNegocio(BasePermission):
    """The request carries a BUSINESS session.

    It is the session of a person who is working in a shop: it is
    **authenticated** and it **names a shop**. It is the mirror of
    `SesionDePersona`, and the two never meet: a session is one or the
    other, never both.

    It is the permission of the routes that close the business scope -
    the sign-out that takes the shop away and leaves the central
    account open.
    """

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        if user is None or not getattr(user, "is_authenticated", False):
            return False
        return current_shop(request) is not None


