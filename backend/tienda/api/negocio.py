"""The business interface's API — the panel and its five managers.

**The surface is the business's, and the business's alone.** Every route
here reads the shop of the SESSION (`current_shop`) and never a shop
named by the request, and every queryset is filtered by that shop: a
client of another shop is **not found**, not refused - a 403 would
confirm that it exists.

**The permissions are the ones of the interface the owner asked for.**

* the `dueño` may CREATE, EDIT and REMOVE the dependents, the products
  and the clients;
* the `dependiente` READS the credit book - the debts and the names -
  and she may add new fiados; what she may not write is a policy: the
  limit, the catalogue, the name and the address of the business, and
  the credential.

**The catalogue is READ by both roles, and that is deliberate.** The N5
gate opened the credit book to the `dependiente`, and a charge is born
at the CONFIRMATION of a proposal (ADR-19) whose itemisation is
MANDATORY (rule 3) and names products of this shop (rule 11). A
`dependiente` who cannot read the vocabulary cannot write an itemised
charge - and an unitemised charge is not a charge this domain admits.
So the READ of the catalogue is the vocabulary of the book and it
reaches both roles; the WRITE of it - who sets a price, who retires a
product - stays the owner's, exactly as it was.

**The removal of a client takes the trust away and not the debt.** A
client who still owes something STAYS on the list, marked as removed; a
client with nothing pending leaves it. The book is append-only and
`LedgerEntry.customer` is `PROTECT`: the charge that was recorded stays
recorded.
"""

from __future__ import annotations

from decimal import Decimal

from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from tienda import services
from tienda.api.exceptions import DomainValidationError
from tienda.api.permissions import (
    SoloDueño,
    SoloPersonal,
    current_shop,
    es_dependiente,
    es_dueño,
)
from tienda.models import (
    Customer,
    MiembroDeTienda,
    PerfilTienda,
    Producto,
    Shop,
    Vinculo,
)

#: How many rows the panel shows in each block. The rest of the list is
#: on its own page, and the button of the block is the way there.
FILAS_DEL_PANEL = 5


# ---------------------------------------------------------------------------
# The scope
# ---------------------------------------------------------------------------


def _tienda(request) -> Shop | None:
    """The shop of the acting staff session, or `None`.

    The shop is read from the SESSION and from nowhere else, and it is
    the only scope there is.
    """
    shop_id = current_shop(request)
    if shop_id is None:
        return None
    return Shop.objects.filter(id=shop_id).first()


def _perfil(request) -> PerfilTienda | None:
    """The business profile of the acting staff session, or `None`."""
    shop_id = current_shop(request)
    if shop_id is None:
        return None
    return PerfilTienda.objects.filter(shop_id=shop_id).order_by("id").first()


def _miembro(request) -> MiembroDeTienda | None:
    """The membership that opened the business, or `None`.

    **The session names it** when it was opened through
    `POST /api/v1/negocios/entrar/`, and the membership is the fallback
    for the legacy door, which writes only the shop.
    """
    shop_id = current_shop(request)
    if shop_id is None:
        return None

    miembro_id = request.session.get("miembro_tienda_id")
    if miembro_id is not None:
        miembro = (
            MiembroDeTienda.objects.select_related("perfil_tienda", "user")
            .filter(id=miembro_id, perfil_tienda__shop_id=shop_id)
            .first()
        )
        if miembro is not None:
            return miembro

    return (
        MiembroDeTienda.objects.select_related("perfil_tienda", "user")
        .filter(perfil_tienda__shop_id=shop_id, user=request.user)
        .order_by("id")
        .first()
    )


def _es_el_dueño(request, tienda) -> bool:
    """Whether the acting user owns the session's shop."""
    return es_dueño(request.user, tienda.id)


# ---------------------------------------------------------------------------
# The panel
# ---------------------------------------------------------------------------


class NegocioPanelView(APIView):
    """`GET /api/v1/negocio/panel/` — the dashboard of the business.

    **One round trip.** The panel shows four blocks, and the owner used
    to need six requests to compose them. One request answers the whole
    panel, and the answer is shaped by the role.

    **The block of the dependents is not there for the `dependiente`.**
    She does not administer the staff, so the block is not sent - and
    it is not sent as an empty list that the interface would draw as a
    table with no rows.
    """

    permission_classes = [SoloPersonal]
    http_method_names = ["get"]

    def get(self, request):
        tienda = _tienda(request)
        perfil = _perfil(request)
        miembro = _miembro(request)
        if tienda is None or perfil is None or miembro is None:
            return Response(status=status.HTTP_403_FORBIDDEN)

        del_dueno = _es_el_dueño(request, tienda)

        clientes = (
            services.clientes_del_negocio(tienda)
            if del_dueno
            else services.clientes_del_negocio_del_dependiente(tienda)
        )

        return Response(
            {
                "negocio": {
                    "id": perfil.id,
                    "nombre": perfil.nombre,
                    "direccion": perfil.direccion or "",
                    "rol": miembro.rol,
                    "miembro_id": miembro.id,
                    "usuario_negocio": miembro.credencial_usuario,
                    "moneda": tienda.currency,
                },
                "clientes": clientes[:FILAS_DEL_PANEL],
                "fiados": services.fiados_del_negocio(tienda)[:FILAS_DEL_PANEL],
                # **The questions that WAIT.** A proposal is not a debt,
                # but it is something the shop is waiting for, and the
                # panel is where the person at the counter looks first.
                "propuestas": services.propuestas_del_negocio(
                    tienda, request.user
                )[:FILAS_DEL_PANEL],
                "dependientes": (
                    services.dependientes_del_negocio(perfil)[:FILAS_DEL_PANEL]
                    if del_dueno
                    else []
                ),
                "productos": services.productos_del_negocio(
                    tienda, solo_activos=True
                )[:FILAS_DEL_PANEL],
            }
        )


# ---------------------------------------------------------------------------
# The clients
# ---------------------------------------------------------------------------


class NegocioClientesView(APIView):
    """`GET` and `POST /api/v1/negocio/clientes/` — the manager of the
    clients.

    **The owner creates a client by ASKING for one.** A client without
    an account cannot have a fiado - `Customer.user` is NOT NULL - and
    the shop does not create people: the owner's act is the QUESTION
    and the client's is the answer. So the manager asks for the
    username of the person, and the link is born `pendiente` until she
    accepts it from her own account.

    **The list keeps the client who was removed and still owes.** The
    removal takes the confidence away; the debt stays, and so does she.
    """

    permission_classes = [SoloPersonal]
    http_method_names = ["get", "post"]

    def get(self, request):
        tienda = _tienda(request)
        if tienda is None:
            return Response(status=status.HTTP_403_FORBIDDEN)

        if es_dependiente(request.user, tienda.id):
            return Response(services.clientes_del_negocio_del_dependiente(tienda))
        return Response(services.clientes_del_negocio(tienda))

    def post(self, request):
        tienda = _tienda(request)
        if tienda is None:
            return Response(status=status.HTTP_403_FORBIDDEN)
        if not _es_el_dueño(request, tienda):
            return Response(status=status.HTTP_403_FORBIDDEN)

        try:
            services.exigir_campos_no_admitidos(
                request.data, {"usuario", "telefono", "limite"}
            )

            usuario = (request.data.get("usuario") or "").strip()
            if not usuario:
                raise DomainValidationError("usuario_requerido")

            limite = request.data.get("limite")
            if limite is not None:
                limite = Decimal(str(limite))
                if limite < 0:
                    raise DomainValidationError("importe_no_positivo")

            cliente = Customer.objects.filter(user__username=usuario).first()
            if cliente is None:
                raise DomainValidationError("cliente_no_existe")

            telefono = (request.data.get("telefono") or "").strip()
            if telefono and not cliente.phone:
                cliente.phone = telefono
                cliente.save(update_fields=["phone"])

            vinculo = services.pedir_vinculo(
                request.user, tienda, cliente, credit_limit=limite
            )
        except DomainValidationError as exc:
            return Response(
                {"codigo_error": exc.codigo_error, "detail": exc.detail},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        return Response(
            {
                "id": cliente.id,
                "alias": cliente.alias,
                "vinculo": vinculo.id,
                "estado": vinculo.estado,
            },
            status=status.HTTP_201_CREATED,
        )


class NegocioClienteView(APIView):
    """`PATCH` and `DELETE /api/v1/negocio/clientes/{id}/` — the owner
    edits a client and takes one off the shop.

    **The alias is not editable.** The alias identifies the PERSON and
    she is one person in every shop, so it is hers and not a name this
    shop may change. What the owner writes is the phone and the limit.

    **The removal is a removal of the LINK.** The client's debts and her
    history stay - the book is append-only - and the confidence is
    gone: no new fiado can be made for her.
    """

    permission_classes = [SoloDueño]
    http_method_names = ["patch", "delete"]

    def _vinculo(self, tienda, cliente_id):
        return (
            Vinculo.objects.filter(tienda=tienda, cliente_id=cliente_id)
            .select_related("cliente", "cliente__user")
            .first()
        )

    def patch(self, request, cliente_id):
        tienda = _tienda(request)
        if tienda is None:
            return Response(status=status.HTTP_403_FORBIDDEN)

        vinculo = self._vinculo(tienda, cliente_id)
        if vinculo is None:
            return Response(status=status.HTTP_404_NOT_FOUND)

        cliente = vinculo.cliente
        try:
            services.exigir_campos_no_admitidos(
                request.data, {"telefono", "limite"}
            )

            with transaction.atomic():
                if "telefono" in request.data:
                    telefono = (request.data.get("telefono") or "").strip()
                    cliente.phone = telefono or None
                    cliente.save(update_fields=["phone"])

                if "limite" in request.data:
                    # **An ABSENT field and an explicit `null` are two
                    # different things.** The first says "change nothing";
                    # the second says "no limit".
                    limite = request.data.get("limite")
                    if limite is not None:
                        limite = Decimal(str(limite))
                        if limite < 0:
                            raise DomainValidationError("importe_no_positivo")
                    vinculo.credit_limit = limite
                    vinculo.save(update_fields=["credit_limit"])
        except DomainValidationError as exc:
            return Response(
                {"codigo_error": exc.codigo_error, "detail": exc.detail},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        return Response(
            {
                "id": cliente.id,
                "alias": cliente.alias,
                "telefono": cliente.phone or "",
                "limite": (
                    None
                    if vinculo.credit_limit is None
                    else services.dinero(vinculo.credit_limit)
                ),
            }
        )

    def delete(self, request, cliente_id):
        tienda = _tienda(request)
        if tienda is None:
            return Response(status=status.HTTP_403_FORBIDDEN)

        vinculo = self._vinculo(tienda, cliente_id)
        if vinculo is None:
            return Response(status=status.HTTP_404_NOT_FOUND)

        cliente = vinculo.cliente
        services.eliminar_vinculo(request.user, tienda, cliente)
        pendiente = services.pendiente_de(cliente, tienda=tienda)

        return Response(
            {
                "id": cliente.id,
                "estado": "eliminado",
                # **She stays on the list while she owes something.**
                "permanece": pendiente > 0,
                "pendiente": services.dinero(pendiente),
            }
        )


# ---------------------------------------------------------------------------
# The fiados
# ---------------------------------------------------------------------------


class NegocioFiadosView(APIView):
    """`GET /api/v1/negocio/fiados/` — the manager of the shop's fiados.

    **The `dependiente` reads it too.** Collecting a debt needs to see
    the debt, and the N5 gate opened the book to her. What the list
    does not carry is the owner's policy.
    """

    permission_classes = [SoloPersonal]
    http_method_names = ["get"]

    def get(self, request):
        tienda = _tienda(request)
        if tienda is None:
            return Response(status=status.HTTP_403_FORBIDDEN)
        return Response(services.fiados_del_negocio(tienda))


# ---------------------------------------------------------------------------
# The catalogue
# ---------------------------------------------------------------------------


class NegocioProductosView(APIView):
    """`GET` and `POST /api/v1/negocio/productos/` — the manager of the
    products.

    **The read is the vocabulary of the book**, and the `dependiente`
    reads it because she writes charges in that book. **The write is the
    owner's**: who sets a price and who retires a product is the
    catalogue's policy.
    """

    permission_classes = [SoloPersonal]
    http_method_names = ["get", "post"]

    def get(self, request):
        tienda = _tienda(request)
        if tienda is None:
            return Response(status=status.HTTP_403_FORBIDDEN)
        return Response(services.productos_del_negocio(tienda))

    def post(self, request):
        tienda = _tienda(request)
        if tienda is None:
            return Response(status=status.HTTP_403_FORBIDDEN)
        if not _es_el_dueño(request, tienda):
            return Response(status=status.HTTP_403_FORBIDDEN)

        try:
            services.exigir_campos_no_admitidos(
                request.data, {"nombre", "precio", "unidad"}
            )

            nombre = (request.data.get("nombre") or "").strip()
            if not nombre:
                raise DomainValidationError("nombre_requerido")

            precio = request.data.get("precio")
            precio = Decimal(str(precio)) if precio is not None else Decimal("0")
            if precio < 0:
                raise DomainValidationError("importe_no_positivo")

            unidad = (request.data.get("unidad") or "").strip() or "unidad"

            with transaction.atomic():
                producto = Producto.objects.create(
                    shop=tienda, nombre=nombre, precio=precio, unidad=unidad
                )
        except DomainValidationError as exc:
            return Response(
                {"codigo_error": exc.codigo_error, "detail": exc.detail},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        except IntegrityError:
            return Response(
                {
                    "codigo_error": "producto_duplicado",
                    "detail": "Ese producto ya esta en el catalogo de la tienda.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        return Response(
            {
                "id": producto.id,
                "nombre": producto.nombre,
                "precio": services.dinero(producto.precio),
                "unidad": producto.unidad,
                "activo": producto.activo,
            },
            status=status.HTTP_201_CREATED,
        )


class NegocioProductoView(APIView):
    """`PATCH` and `DELETE /api/v1/negocio/productos/{id}/` — the owner
    edits a product and takes it off the catalogue.

    **"Eliminar" is a BAJA, not a deletion.** `CargoLinea.producto` is
    `PROTECT` and PC-01 says that a product which is not `activo` is
    not offered as the default price of a new charge, while a charge
    that named it still names it. So the product is retired: it leaves
    what the shop sells and it stays in what was already sold.
    """

    permission_classes = [SoloDueño]
    http_method_names = ["patch", "delete"]

    def _producto(self, tienda, producto_id):
        return Producto.objects.filter(id=producto_id, shop=tienda).first()

    def patch(self, request, producto_id):
        tienda = _tienda(request)
        if tienda is None:
            return Response(status=status.HTTP_403_FORBIDDEN)

        producto = self._producto(tienda, producto_id)
        if producto is None:
            return Response(status=status.HTTP_404_NOT_FOUND)

        try:
            services.exigir_campos_no_admitidos(
                request.data, {"nombre", "precio", "unidad"}
            )

            with transaction.atomic():
                if "nombre" in request.data:
                    nombre = (request.data.get("nombre") or "").strip()
                    if not nombre:
                        raise DomainValidationError("nombre_requerido")
                    producto.nombre = nombre
                if "precio" in request.data:
                    precio = request.data.get("precio")
                    precio = (
                        Decimal(str(precio)) if precio is not None else Decimal("0")
                    )
                    if precio < 0:
                        raise DomainValidationError("importe_no_positivo")
                    producto.precio = precio
                if "unidad" in request.data:
                    unidad = (request.data.get("unidad") or "").strip() or "unidad"
                    producto.unidad = unidad
                producto.save(update_fields=["nombre", "precio", "unidad"])
        except DomainValidationError as exc:
            return Response(
                {"codigo_error": exc.codigo_error, "detail": exc.detail},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        except IntegrityError:
            return Response(
                {
                    "codigo_error": "producto_duplicado",
                    "detail": "Ese producto ya esta en el catalogo de la tienda.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        return Response(
            {
                "id": producto.id,
                "nombre": producto.nombre,
                "precio": services.dinero(producto.precio),
                "unidad": producto.unidad,
                "activo": producto.activo,
            }
        )

    def delete(self, request, producto_id):
        tienda = _tienda(request)
        if tienda is None:
            return Response(status=status.HTTP_403_FORBIDDEN)

        producto = self._producto(tienda, producto_id)
        if producto is None:
            return Response(status=status.HTTP_404_NOT_FOUND)

        producto.activo = False
        producto.save(update_fields=["activo"])

        return Response({"id": producto.id, "activo": False})


# ---------------------------------------------------------------------------
# The options of the business
# ---------------------------------------------------------------------------


class NegocioOpcionesView(APIView):
    """`PATCH /api/v1/negocio/opciones/` — the owner writes the name and
    the address of her business.

    **The password of the business's access is NOT here.** The
    credential of the shop is the owner's, and it is rotated by the
    route that already rotates a member's credential - the owner
    rotating her own.
    """

    permission_classes = [SoloDueño]
    http_method_names = ["patch"]

    def patch(self, request):
        perfil = _perfil(request)
        if perfil is None:
            return Response(status=status.HTTP_403_FORBIDDEN)

        try:
            services.exigir_campos_no_admitidos(
                request.data, {"nombre", "direccion"}
            )

            with transaction.atomic():
                if "nombre" in request.data:
                    nombre = (request.data.get("nombre") or "").strip()
                    if not nombre:
                        raise DomainValidationError("nombre_requerido")
                    perfil.nombre = nombre
                if "direccion" in request.data:
                    perfil.direccion = (
                        request.data.get("direccion") or ""
                    ).strip()
                perfil.save(update_fields=["nombre", "direccion"])
        except DomainValidationError as exc:
            return Response(
                {"codigo_error": exc.codigo_error, "detail": exc.detail},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        return Response(
            {
                "id": perfil.id,
                "nombre": perfil.nombre,
                "direccion": perfil.direccion or "",
            }
        )
