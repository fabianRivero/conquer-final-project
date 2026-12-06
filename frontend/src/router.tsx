/**
 * The routes of design 11, and the two doors of the account.
 *
 * * `/login` - **the PERSON's central account**. It is the door the
 *   whole application opens, and the account that holds her client
 *   profile and her businesses.
 * * `/app/cuenta` - the account itself: the selector between the
 *   client account and the businesses, and the client side.
 * * `/app/negocios` - **the account's business list, at full size**:
 *   every business she has, with its figures and the finder. The
 *   account's menu shows the first five and the door to this one.
 * * `/:tiendaId/login` - **the BUSINESS's own staff login**. It is a
 *   different door, and the business is entered from the account: the
 *   person signs in centrally, picks the business, and only then does
 *   the business ask for its own credentials.
 * * `/app/posicion` - the owner's board.
 * * `/app/propuesta/:id` - the shop's screen, the place the
 *   confirmation is given.
 *
 * **The routes are paths WITHOUT the trailing slash**, because Django
 * mounts them with one - `/app/posicion/` - and the two would not be
 * the same route. The trailing slash is the server's; the router's paths
 * are the ones the application navigates to, and the server's slash is
 * added by the mount.
 *
 * Each audience keeps its own prefix and its own component: the client's
 * page holds a credential, the staff's holds a shop session, and the
 * person's holds a session of her own. **The three never share a
 * component.**
 */

import { createBrowserRouter } from "react-router-dom";

import { Acceso } from "./surfaces/Acceso";
import { Cuenta } from "./surfaces/Cuenta";
import { LoginNegocio } from "./surfaces/LoginNegocio";
import { Mostrador } from "./surfaces/Mostrador";
import { Negocio } from "./surfaces/Negocio";
import { NegocioLista } from "./surfaces/NegocioLista";
import { Negocios } from "./surfaces/Negocios";
import { Posicion } from "./surfaces/Posicion";
import { Propuesta } from "./surfaces/Propuesta";
import { MOSTRADOR } from "./navegacion";

/**
 * The router.
 *
 * It is exported as a factory and not as a constant, so the tests can
 * build one with a memory history and the application can build one
 * with the browser's.
 */
export function crearRouter() {
  return createBrowserRouter([
    {
      path: "/login",
      element: <Acceso />,
    },
    {
      path: "/app/cuenta",
      element: <Cuenta />,
    },
    {
      path: "/app/negocios",
      element: <Negocios />,
    },
    {
      path: "/app/posicion",
      element: <Posicion />,
    },
    {
      path: "/app/propuesta/:id",
      element: <Propuesta />,
    },
    {
      path: "/app/mostrador",
      element: <Mostrador />,
    },
    {
      /*
       * **The business interface.** The panel of the business and the
       * five managers, each one a page of its own.
       */
      path: "/app/negocio",
      element: <Negocio />,
    },
    {
      path: "/app/negocio/clientes",
      element: <NegocioLista />,
    },
    {
      path: "/app/negocio/fiados",
      element: <NegocioLista />,
    },
    {
      path: "/app/negocio/productos",
      element: <NegocioLista />,
    },
    {
      path: "/app/negocio/dependientes",
      element: <NegocioLista />,
    },
    {
      /*
       * The business's own login. **It goes last**, because its shape -
       * a segment before `/login` - could swallow the routes above.
       */
      path: "/:tiendaId/login",
      element: <LoginNegocio />,
    },
  ]);
}

/** The paths, as the tests and the links name them. */
export const RUTAS = {
  login: "/login",
  posicion: "/app/posicion",
  propuesta: MOSTRADOR,
  cuenta: "/app/cuenta",
  negocios: "/app/negocios",
  mostrador: "/app/mostrador",
  /** The business interface: the panel and the five managers. */
  negocio: "/app/negocio",
  negocioClientes: "/app/negocio/clientes",
  negocioFiados: "/app/negocio/fiados",
  negocioProductos: "/app/negocio/productos",
  negocioDependientes: "/app/negocio/dependientes",
  loginNegocio: (id: number | string) => `/${id}/login`,
} as const;
