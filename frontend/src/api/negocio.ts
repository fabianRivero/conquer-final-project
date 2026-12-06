/**
 * The business interface's API client.
 *
 * **The routes live under `/api/v1/negocio/`.** They are the surface of
 * ONE business - the panel and its five managers - and they are not the
 * credit book's own routes: those keep their own permissions, and the
 * business interface adds the reads the panel is drawn from.
 *
 * **The money crosses as a string with two decimals.** A `Decimal` that
 * crosses as a number is a float, and a float is not a money.
 */

import { cuerpo, peticion } from "./http";
import { PropuestaPendiente } from "./staff";

export interface Negocio {
  /** The id of the business profile. */
  id: number;
  /** The name of the shop. */
  nombre: string;
  /** The address of the shop. */
  direccion: string;
  /** The role of the person who is in the shop. */
  rol: "dueño" | "dependiente";
  /** The id of the membership that opened the business. */
  miembro_id: number;
  /** The username of the business's own access. */
  usuario_negocio: string;
  /** The currency of the shop. */
  moneda: string;
}

export interface ClienteDelNegocio {
  id: number;
  /** The name the SHOP calls her by. */
  alias: string;
  /** The name of the person. */
  nombres: string;
  /** The surname of the person. */
  apellidos: string;
  /** Her phone. The owner's record, and the `dependiente` does not get it. */
  telefono?: string;
  /** The limit of the link. The owner's policy, and it may be `null`. */
  limite?: string | null;
  /** What is left of the limit. The owner's arithmetic. */
  disponible?: string | null;
  /** What she owes. */
  pendiente: string;
  /** How many charges she has in this shop. */
  fiados: number;
  /** The state of the link: `aceptado`, `pendiente`, `rechazado`, `eliminado`. */
  estado: string;
}

export interface FiadoDelNegocio {
  id: number;
  cliente_id: number;
  /** The name the shop calls her by. */
  cliente: string;
  /** The amount of the charge. */
  total: string;
  /** How much of it was paid. */
  pagado: string;
  /** What is still owed of it. */
  saldo: string;
  /** The names of the products of the charge. */
  productos: string[];
  /** When the charge was made. */
  fecha_fiado: string;
  /** When the last payment of it was made, or `null`. */
  fecha_pago: string | null;
  /** The state: `pendiente`, `parcial` or `pagado`. */
  estado: string;
}

export interface DependienteDelNegocio {
  id: number;
  /** The id of the PERSON. The removal and the edition name her. */
  user_id?: number;
  nombres: string;
  apellidos: string;
  /** The schedule of the member. The shop's own words. */
  horario: string;
  /** The username of the business's access of this member. */
  usuario_negocio: string;
  rol: string;
}

export interface ProductoDelNegocio {
  id: number;
  nombre: string;
  precio: string;
  unidad: string;
  /** Whether the product is still offered. */
  activo: boolean;
}

export interface Panel {
  negocio: Negocio;
  clientes: ClienteDelNegocio[];
  fiados: FiadoDelNegocio[];
  /**
   * **The proposals that wait for the client's answer.**
   *
   * A proposal is not a debt - the charge exists only at the
   * confirmation - so it is not in the fiados. But it is a question the
   * shop is waiting for, and the panel is where the person at the
   * counter looks first.
   */
  propuestas?: PropuestaPendiente[];
  dependientes: DependienteDelNegocio[];
  productos: ProductoDelNegocio[];
}

export interface ClienteNuevo {
  /** The username of the person. She must have an account. */
  usuario: string;
  telefono?: string;
  limite?: string | null;
}

export interface ProductoNuevo {
  nombre: string;
  precio: string;
  unidad: string;
}

export const negocio = {
  /** The whole dashboard, in one answer. */
  panel: () => peticion("/negocio/panel/"),

  /** The manager of the clients. */
  clientes: () => peticion("/negocio/clientes/"),

  /** The owner ASKS for a client. The link is born `pendiente`. */
  crearCliente: (datos: ClienteNuevo) =>
    peticion("/negocio/clientes/", { method: "POST", cuerpo: datos }),

  /** The owner writes the phone and the limit of a client. */
  editarCliente: (
    id: number,
    datos: { telefono?: string; limite?: string | null },
  ) => peticion(`/negocio/clientes/${id}/`, { method: "PATCH", cuerpo: datos }),

  /** The owner takes a client off the shop. Her debts stay. */
  eliminarCliente: (id: number) =>
    peticion(`/negocio/clientes/${id}/`, { method: "DELETE" }),

  /** The manager of the shop's fiados. */
  fiados: () => peticion("/negocio/fiados/"),

  /** The manager of the catalogue. */
  productos: () => peticion("/negocio/productos/"),

  /** The owner writes a product. */
  crearProducto: (datos: ProductoNuevo) =>
    peticion("/negocio/productos/", { method: "POST", cuerpo: datos }),

  /** The owner edits a product. */
  editarProducto: (
    id: number,
    datos: { nombre?: string; precio?: string; unidad?: string },
  ) => peticion(`/negocio/productos/${id}/`, { method: "PATCH", cuerpo: datos }),

  /** The owner retires a product. What was sold with it stays sold. */
  eliminarProducto: (id: number) =>
    peticion(`/negocio/productos/${id}/`, { method: "DELETE" }),

  /** The owner writes the name and the address of the business. */
  opciones: (datos: { nombre?: string; direccion?: string }) =>
    peticion("/negocio/opciones/", { method: "PATCH", cuerpo: datos }),
};

export { cuerpo };
