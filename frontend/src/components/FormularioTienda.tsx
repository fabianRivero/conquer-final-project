/**
 * `FormularioTienda` - the form that creates a business.
 *
 * **It lives in a component because TWO surfaces ask for it**: the
 * account's client side and the page of "Mis negocios". One form, two
 * places - and a form that exists twice is a form that changes once and
 * forgets the other.
 *
 * **The business asks for its own credentials, and they are made here.**
 * The person chooses the username and the password of the business she
 * is creating, and the business answers with them at its own door. The
 * central password is not one of them: they are independent, and the
 * fields say so.
 *
 * **The NIF is OPTIONAL.** The API takes a business without it - the
 * design says `nif?` - and a field that asks for what the business
 * does not need is a field that stops the person who has no NIF at
 * all. The label says so, because a field that is not required and
 * does not say it looks broken.
 *
 * **The button belongs to whoever holds the form.** Without an `id`,
 * the form draws its own "Crear" button - which is what the account's
 * page does. With one, the caller owns the action: the footer of a
 * modal lives OUTSIDE the form and reaches it with the `form`
 * attribute, and the form steps aside.
 */

import { useState } from "react";

export interface FormularioTiendaProps {
  onCrear: (
    nombre: string,
    direccion: string,
    nif: string,
    usuarioNegocio: string,
    claveNegocio: string,
  ) => Promise<void>;
  /**
   * The id of the `<form>`.
   *
   * **With an id, the caller owns the button**: the footer of a modal
   * is outside the form and submits it with `form="<id>"`. Without an
   * id, the form draws its own.
   */
  id?: string;
  /**
   * The heading of the form. `null` removes it, because the modal that
   * holds the form already says its own title.
   */
  titulo?: string | null;
}

export function FormularioTienda({
  onCrear,
  id,
  titulo = "Crear un negocio",
}: FormularioTiendaProps) {
  const [nombre, setNombre] = useState("");
  const [direccion, setDireccion] = useState("");
  const [nif, setNif] = useState("");
  const [usuarioNegocio, setUsuarioNegocio] = useState("");
  const [claveNegocio, setClaveNegocio] = useState("");

  async function enviar(evento: React.FormEvent) {
    evento.preventDefault();
    await onCrear(
      nombre.trim(),
      direccion.trim(),
      nif.trim(),
      usuarioNegocio.trim(),
      claveNegocio,
    );
    setNombre("");
    setDireccion("");
    setNif("");
    setUsuarioNegocio("");
    setClaveNegocio("");
  }

  return (
    <form id={id} className="formulario-tienda" onSubmit={enviar}>
      {titulo ? <h3>{titulo}</h3> : null}
      <label htmlFor="negocio-nombre">Nombre</label>
      <input
        id="negocio-nombre"
        type="text"
        value={nombre}
        onChange={(e) => setNombre(e.target.value)}
        required
      />
      <label htmlFor="negocio-direccion">Direccion</label>
      <input
        id="negocio-direccion"
        type="text"
        value={direccion}
        onChange={(e) => setDireccion(e.target.value)}
      />
      <label htmlFor="negocio-nif">NIF (opcional)</label>
      <input
        id="negocio-nif"
        type="text"
        value={nif}
        onChange={(e) => setNif(e.target.value)}
      />
      <label htmlFor="negocio-usuario">Usuario del negocio</label>
      <input
        id="negocio-usuario"
        type="text"
        autoComplete="off"
        value={usuarioNegocio}
        onChange={(e) => setUsuarioNegocio(e.target.value)}
        required
      />
      <label htmlFor="negocio-clave">Contraseña del negocio</label>
      <input
        id="negocio-clave"
        type="password"
        autoComplete="new-password"
        value={claveNegocio}
        onChange={(e) => setClaveNegocio(e.target.value)}
        required
      />
      {/*
        **The button is the caller's when the form has an id.** The
        footer of a modal reaches the form from outside it, and a form
        that draws its own button too would show two of them.
      */}
      {id ? null : <button type="submit">Crear</button>}
    </form>
  );
}
