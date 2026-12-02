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
  error?: string | null;
}

export function FormularioTienda({ onCrear, error }: FormularioTiendaProps) {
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
    <form onSubmit={enviar}>
      <h3>Crear un negocio</h3>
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
      <label htmlFor="negocio-nif">NIF</label>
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
      <button type="submit">Crear</button>
      {error ? <p role="alert">{error}</p> : null}
    </form>
  );
}
