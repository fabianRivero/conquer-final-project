"""The URL map of design §9.1 — one service, one origin.

Three kinds of mount:

* `/health/` — the public liveness probe. It touches **no database**, so a
  keep-alive ping never exhausts the connection pool (design §18.1).
* `/api/v1/…` — the REST API, mounted from `tienda.api.urls` (task 4.21).
* `/app/posicion/` and `/app/cliente/` — the two React surfaces, served from
  the single-page bundle built by Vite in Phase 6 (design §11).
"""

from django.conf import settings
from django.http import FileResponse, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.urls import include, path, re_path, reverse
from django.views.static import serve as serve_static

import mimetypes

from tienda.views_login import login_view, logout_view


def health(request: HttpRequest) -> JsonResponse:
    """The liveness probe. No database access, by contract."""
    return JsonResponse({"status": "ok"})


def _bundle(request: HttpRequest, view_name: str) -> HttpResponse:
    """The single-page bundle, or the placeholder that stands for it.

    The bundle is built by Vite into `STATIC_ROOT` (task 7.3). Until that
    build exists, a placeholder keeps the route resolvable instead of
    404 - a route that does not exist and a route that is not built yet
    look the same from the outside, and the difference is the difference
    between "the contract is broken" and "the work is pending".

    **The FILE is served, out of the DIRECTORY.** Django's `serve()`
    takes the path of the file RELATIVE to `document_root`: it joins the
    two and refuses to escape the root. So the call is
    `serve(request, "index.html", document_root=STATIC_ROOT)` - the
    directory is the root, and the name inside it is the bundle's entry
    point. Passing the file as the path would look for a file named
    after the directory, inside that directory, and answer a 500.
    """
    raiz = settings.STATIC_ROOT
    indice = raiz / "index.html"
    if indice.exists():
        return serve_static(request, "index.html", document_root=str(raiz))
    return HttpResponse(
        "<!doctype html>"
        '<html lang="es"><head><meta charset="utf-8">'
        f"<title>{view_name}</title></head>"
        f"<body><div id=\"root\" data-route=\"{view_name}\"></div></body></html>",
        content_type="text/html; charset=utf-8",
    )


def asset_del_bundle(request: HttpRequest, nombre: str) -> HttpResponse:
    """`/assets/<name>` - a file of the Vite bundle.

    **The bundle is served BY THE APPLICATION, not by the static files
    machinery.** The reason is the manifest: `collectstatic` writes
    `staticfiles.json` and the production storage
    (`CompressedManifestStaticFilesStorage`) serves STRICTLY from it -
    the bundle is not in `STATICFILES_DIRS`, so `collectstatic` does not
    know about it, and the bundle's assets are not in the manifest.

    With `WHITENOISE_AUTOREFRESH` off - which is the production setting
    - the bundle's URL answered **404**, and the page loaded a bundle
    that could never boot. That is landmine 2, exactly: "the bundle URL
    must return 200, not a blank page".

    So the assets are served HERE, out of `STATIC_ROOT`, by name. The
    name is checked against the bundle's own directory: a path with a
    `..` in it is refused, and only a plain file name is read.

    Serving the bundle from the application also makes the design's claim
    provable: the pages and the API are on the SAME origin because the
    same service serves both (CAC-06).
    """
    raiz = settings.STATIC_ROOT
    # Only a plain file name: a path with a separator or a `..` in it
    # could escape the bundle's directory.
    if not nombre or "/" in nombre or "\\" in nombre or ".." in nombre:
        return HttpResponse(status=404)

    fichero = raiz / "assets" / nombre
    if not fichero.is_file():
        return HttpResponse(status=404)

    return FileResponse(
        fichero.open("rb"),
        content_type=mimetypes.guess_type(str(fichero))[0]
        or "application/octet-stream",
    )


def _bundle_con_csrf(request: HttpRequest, view_name: str = "") -> HttpResponse:
    """The bundle, and the CSRF token the session's mutations need.

    **The token is a COOKIE, and the SPA reads it from there.** The
    bundle's own HTML carries no token - the SPA reads the cookie and
    sends it as `X-CSRFToken` - so the page has to make Django set
    that cookie, and `get_token` is what makes it.

    **Without it, the SPA cannot write anything.** The middleware
    refuses an unsafe request with no CSRF cookie, and a page that
    never asks for the token never gets the cookie: the sign-in, the
    close of the day, the staff's high - every mutation of the
    application was unreachable from the browser.

    **The pages without a session do not get one.** The person's login
    is CSRF-exempt, and the client's page has no session for CSRF to
    protect (ADR-4).
    """
    from django.middleware.csrf import get_token

    get_token(request)
    return _bundle(request, view_name)


def spa_publico(request: HttpRequest, view_name: str = "") -> HttpResponse:
    """The PUBLIC surface: the bundle, and never a redirect.

    `/app/cliente/` is public - the client reads its statement with a
    credential, not with a session - and the client's page carries no
    CSRF token, because the client has no session for CSRF to protect
    (ADR-4).
    """
    return _bundle(request, view_name)


def spa_persona(request: HttpRequest, view_name: str = "") -> HttpResponse:
    """`/login/` - the PERSON's central login.

    **It is public, and it has to be.** The bundle is served before she
    has any session - that is the whole point of a login page - and the
    session it opens is the central account's.
    """
    return _bundle(request, view_name)


def spa_cuenta(request: HttpRequest, view_name: str = "") -> HttpResponse:
    """`/app/cuenta/` - the account: the selector and the client side.

    **It needs a PERSON's session.** Without one there is nothing to
    show - the selector lists her businesses and the client page lists
    her debts - so the answer is a redirect to the central login.

    The test of the session is the SAME one the API uses
    (`es_sesion_de_persona`), because a page the API refuses is a page
    that lies.
    """
    from tienda.api.cuenta import es_sesion_de_persona

    if not es_sesion_de_persona(request):
        return redirect(reverse("login"))
    return _bundle_con_csrf(request, view_name)


def _es_miembro_del_negocio(user, tienda_id) -> bool:
    """Whether the person holds a membership in that business.

    The membership is what carries the business credentials, and the
    route asks for exactly those credentials - so a person with no
    membership in that business has nothing to enter it with.
    """
    from tienda.models import MiembroDeTienda

    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return MiembroDeTienda.objects.filter(
        user=user, perfil_tienda_id=tienda_id
    ).exists()


def spa_login_negocio(request: HttpRequest, tienda_id: str) -> HttpResponse:
    """`/<tienda_id>/login/` - the BUSINESS's own staff login.

    **Two conditions, and both of them are needed.**

    * a **PERSON's session**: the business is entered from the central
      account, and this route says so - without it, the answer is the
      central login;
    * a **MEMBERSHIP** in that business: the credentials the form asks
      for belong to a membership of it - the owner's and the
      dependent's alike - and to no other. Without it, the answer is
      the account, where the businesses are listed.

    The guard is the page's; the membership is checked again by the API
    that receives the credentials, so neither one is alone.
    """
    from tienda.api.cuenta import es_sesion_de_persona

    if not es_sesion_de_persona(request):
        return redirect(reverse("login"))
    if not _es_miembro_del_negocio(request.user, tienda_id):
        return redirect(reverse("app_cuenta"))
    return _bundle_con_csrf(request, "login-negocio")


def spa_staff(request: HttpRequest, view_name: str = "") -> HttpResponse:
    """The STAFF surface: the bundle, or a redirect to the login.

    The staff scope lives in the session, so a request without one has
    no scope and the surface answers "302 to login" - which is what the
    design's route table says.

    **A person who is signed in to the central account but is not in a
    shop** is sent to her account instead: the businesses are there, and
    the central login would ask her for what she already has.
    """
    from tienda.api.cuenta import es_sesion_de_persona
    from tienda.api.permissions import current_shop

    if current_shop(request) is None:
        if es_sesion_de_persona(request):
            return redirect(reverse("app_cuenta"))
        return redirect(reverse("login"))
    return _bundle_con_csrf(request, view_name)


def _api_urlpatterns():
    """Build the `/api/v1/…` patterns, tolerating the API's absence.

    `tienda.api.urls` arrives with task 4.21. The import is guarded so the
    project boots and every non-API route keeps working before then; once the
    module exists the mount is picked up with no change here.

    The patterns are included under the namespace **`api`**, so a route is
    reversed as `api:caja` rather than as `caja`. A plain `include()` of a
    list builds an unnamed resolver, and the names inside it are then not
    reversible at all — which would leave the tests unable to name the route
    they exercise. The namespace is the price of `reverse()`.
    """
    try:
        from tienda.api import urls as tienda_api_urls
    except ImportError:
        return []
    return tienda_api_urls.urlpatterns


urlpatterns = [
    path("health/", health, name="health"),
    # The bundle's assets. They are served by the APPLICATION and not by
    # the static files machinery: the production storage serves strictly
    # from the manifest that `collectstatic` writes, and the bundle is
    # not in it - so the bundle's URL answered 404 and the page loaded a
    # bundle that could never boot (landmine 2).
    path(
        "assets/<str:nombre>",
        asset_del_bundle,
        name="asset_del_bundle",
    ),
    # **The PERSON's login.** It is the central account's door, and it
    # is public: the bundle has to be served before she has any
    # session. The staff's own sign-in is a DIFFERENT route - the
    # business's own, `/<tienda_id>/login/`.
    path("login/", lambda request: spa_persona(request, "login"), name="login"),
    # The sign-out. It knows WHICH sign-out it is: the session says.
    path("logout/", logout_view, name="logout"),
    # **The LEGACY staff sign-in**, kept during the migration for the
    # staff who has no central account yet. It moved from `/login/`
    # when `/login/` became the person's own door.
    path("tienda/login/", login_view, name="login_tienda"),
    # **The BUSINESS's own staff login**: `/<tienda_id>/login/`. It is
    # reachable only by a person who is signed in to the central
    # account and who holds a membership in that business.
    re_path(
        r"^(?P<tienda_id>\d+)/login/$",
        spa_login_negocio,
        name="login_negocio",
    ),
    # The owner's board: staff, so it redirects to the login without a
    # session.
    path("app/posicion/", lambda request: spa_staff(request, "posicion"), name="app_posicion"),
    # The client's statement: public.
    path("app/cliente/", lambda request: spa_publico(request, "cliente"), name="app_cliente"),
    # **The person's own account**: the selector and the client side.
    # It needs a person's session - without one, it redirects to the
    # central login.
    path("app/cuenta/", lambda request: spa_cuenta(request, "cuenta"), name="app_cuenta"),
    # **The person's business list, at full size.** It is the SAME
    # audience as the account - the person, and the person alone - so
    # it asks for the same session and answers the same redirect
    # without one.
    #
    # **It is declared BEFORE the SPA's own catch-all**, because the
    # catch-all would answer it with the STAFF surface - and the
    # person's page is not the staff's.
    path("app/negocios/", lambda request: spa_cuenta(request, "negocios"), name="app_negocios"),
    # **The business interface.** The panel of the business and the five
    # managers, each one a page of its own.
    #
    # **They are declared BEFORE the SPA's own catch-all, one by one.**
    # The catch-all accepts ONE segment - `^app/(?P<view_name>[a-z\-]+)...$`
    # - so `/app/negocio/clientes/` cannot reach it, and a page of the
    # business that the server does not serve is a page that answers 404
    # to the person who opens it.
    path("app/negocio/", lambda request: spa_staff(request, "negocio"), name="app_negocio"),
    path(
        "app/negocio/clientes/",
        lambda request: spa_staff(request, "negocio-clientes"),
        name="app_negocio_clientes",
    ),
    path(
        "app/negocio/fiados/",
        lambda request: spa_staff(request, "negocio-fiados"),
        name="app_negocio_fiados",
    ),
    path(
        "app/negocio/productos/",
        lambda request: spa_staff(request, "negocio-productos"),
        name="app_negocio_productos",
    ),
    path(
        "app/negocio/dependientes/",
        lambda request: spa_staff(request, "negocio-dependientes"),
        name="app_negocio_dependientes",
    ),
    # The SPA owns its own sub-paths. The shop's screen is
    # `/app/propuesta/{id}/`, so the pattern has to accept a segment with
    # an id in it - not only a word.
    re_path(
        r"^app/(?P<view_name>[a-z\-]+)(?:/(?P<row_id>\d+))?/$",
        lambda request, view_name, row_id=None: spa_staff(request, view_name),
    ),
]

# The API mount is appended last so the explicit routes above always win.
urlpatterns += [path("api/v1/", include("tienda.api.urls"))]
