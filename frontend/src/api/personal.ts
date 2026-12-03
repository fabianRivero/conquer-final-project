/**
 * The shop's staff - the routes the OWNER uses to give a user.
 *
 * **Only the owner.** Administrating the staff is the shop's POLICY -
 * the same policy as the `credit_limit` and the catalogue - and the N5
 * gate did not open it. The `dependiente` operates the counter.
 *
 * The credentials travel in the **body**, and the request carries the
 * staff session - so it is a session route, with the CSRF contract of
 * every other mutation.
 */

import { cuerpo, peticion } from "./http";

export interface Miembro {
  id: number;
  /** The id of the PERSON. The removal route names her, not the membership. */
  user_id: number;
  username: string;
  usuario_personal?: string;
  usuario_negocio?: string;
  rol: string;
  creado_en?: string;
  /** The name of the person. */
  nombres?: string;
  /** The surname of the person. */
  apellidos?: string;
  /** The schedule of the member. The shop's own words. */
  horario?: string;
}

/** What the owner may write about a staff member. */
export interface MiembroEditable {
  nombres?: string;
  apellidos?: string;
  horario?: string;
}

export const personal = {
  /** The staff of the shop. */
  listar: () => peticion("/tienda/personal/", { credentials: "same-origin" }),

  /** Link an existing central account and assign business credentials. */
  alta: (
    usuarioPersonal: string,
    usuarioNegocio: string,
    claveNegocio: string,
    rol: string,
    extra?: MiembroEditable,
  ) =>
    peticion("/tienda/personal/", {
      method: "POST",
      credentials: "same-origin",
      cuerpo: {
        usuario_personal: usuarioPersonal,
        usuario_negocio: usuarioNegocio,
        clave_negocio: claveNegocio,
        rol,
        ...(extra ?? {}),
      },
    }),

  /** Rotate one member's business credential. */
  cambiarCredenciales: (miembroId: number, usuarioNegocio: string, claveNegocio: string) =>
    peticion(`/tienda/personal/${miembroId}/credenciales/`, {
      method: "POST",
      credentials: "same-origin",
      cuerpo: { usuario_negocio: usuarioNegocio, clave_negocio: claveNegocio },
    }),

  /** The owner writes the name and the schedule of a member. */
  editar: (usuarioId: number, datos: MiembroEditable) =>
    peticion(`/tienda/personal/${usuarioId}/`, {
      method: "PATCH",
      credentials: "same-origin",
      cuerpo: datos,
    }),

  /**
   * Take a staff member off the shop. The user and its rows stay.
   *
   * **The id is the id of the PERSON**, because that is what the route
   * names: the membership has an id of its own, and the two are not the
   * same number.
   */
  baja: (usuarioId: number) =>
    peticion(`/tienda/personal/${usuarioId}/`, {
      method: "DELETE",
      credentials: "same-origin",
    }),
};

export { cuerpo };
