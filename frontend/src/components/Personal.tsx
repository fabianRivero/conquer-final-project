/**
 * `Personal` - the staff the shop gave a user.
 *
 * **Only the owner sees this.** Administrating the staff is the shop's
 * POLICY - the same policy as the `credit_limit` and the catalogue - and
 * the N5 gate did not open it. The `dependiente` operates the counter.
 *
 * The owner gives a staff member a **user**: a username and a password
 * that belong to the SHOP, not to the person. A `dependiente` who is
 * also a person in her own right holds a **separate** account - a
 * different user, a different password, a different session - and the
 * shop knows nothing about it.
 *
 * **Business credentials are separate from the central account.** The owner
 * links an existing personal account and creates credentials that only work
 * inside this business.
 */

import { useState } from "react";

export interface Miembro {
  id: number;
  /** The id of the PERSON. The removal route names her, not the membership. */
  user_id: number;
  username: string;
  usuario_personal?: string;
  usuario_negocio?: string;
  rol: string;
}

export interface PersonalProps {
  /** The staff of the shop. */
  miembros: Miembro[];
  /** The owner's act: give a staff member a user. */
  onAlta: (
    usuarioPersonal: string,
    usuarioNegocio: string,
    claveNegocio: string,
    rol: string,
  ) => Promise<void>;
  onCambiarCredenciales: (
    miembroId: number,
    usuarioNegocio: string,
    claveNegocio: string,
  ) => Promise<void>;
  /** The owner's act: take a staff member off the shop. */
  onBaja: (usuarioId: number) => Promise<void>;
  error?: string | null;
}

export function Personal({ miembros, onAlta, onCambiarCredenciales, onBaja, error }: PersonalProps) {
  const [usuarioPersonal, setUsuarioPersonal] = useState("");
  const [usuarioNegocio, setUsuarioNegocio] = useState("");
  const [claveNegocio, setClaveNegocio] = useState("");
  const [editando, setEditando] = useState<number | null>(null);
  const [rol, setRol] = useState("dependiente");

  async function enviar(evento: React.FormEvent) {
    evento.preventDefault();
    await onAlta(usuarioPersonal.trim(), usuarioNegocio.trim(), claveNegocio, rol);
    // The password is cleared as soon as the request is sent: it lived
    // in the state and nowhere else.
    setUsuarioPersonal("");
    setUsuarioNegocio("");
    setClaveNegocio("");
  }

  return (
    <section aria-labelledby="personal">
      <h2 id="personal">Personal de la tienda</h2>

      <table>
        <thead>
          <tr>
            <th>Cuenta personal</th>
            <th>Usuario del negocio</th>
            <th>Rol</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {miembros.map((miembro) => (
            <tr key={miembro.id}>
              <td>{miembro.usuario_personal ?? miembro.username}</td>
              <td>{miembro.usuario_negocio ?? "sin configurar"}</td>
              <td>{miembro.rol}</td>
              <td>
                <button
                  type="button"
                  onClick={() => setEditando(editando === miembro.id ? null : miembro.id)}
                >
                  Credenciales
                </button>
                <button
                  type="button"
                  onClick={() => {
                    void onBaja(miembro.user_id);
                  }}
                >
                  Quitar
                </button>
              </td>
            </tr>
          ))}
          {miembros.length === 0 ? (
            <tr>
              <td colSpan={4}>Todavia no hay personal.</td>
            </tr>
          ) : null}
        </tbody>
      </table>

      <form onSubmit={enviar}>
        <h3>Vincular una cuenta personal</h3>
        <label htmlFor="personal-cuenta">Usuario de la cuenta personal</label>
        <input
          id="personal-cuenta"
          type="text"
          autoComplete="off"
          value={usuarioPersonal}
          onChange={(e) => setUsuarioPersonal(e.target.value)}
          required
        />
        <label htmlFor="personal-usuario">Usuario del negocio</label>
        <input
          id="personal-usuario"
          type="text"
          autoComplete="off"
          value={usuarioNegocio}
          onChange={(e) => setUsuarioNegocio(e.target.value)}
          required
        />
        <label htmlFor="personal-contraseña">Contraseña del negocio</label>
        <input
          id="personal-contraseña"
          type="password"
          autoComplete="new-password"
          value={claveNegocio}
          onChange={(e) => setClaveNegocio(e.target.value)}
          required
        />
        <label htmlFor="personal-rol">Rol</label>
        <select
          id="personal-rol"
          value={rol}
          onChange={(e) => setRol(e.target.value)}
        >
          <option value="dependiente">Dependiente</option>
          <option value="dueño">Dueño</option>
        </select>
        <button type="submit">Dar de alta</button>
      </form>
      {miembros.map((miembro) =>
        editando === miembro.id ? (
          <FormularioCredenciales
            key={`credenciales-${miembro.id}`}
            miembro={miembro}
            onGuardar={onCambiarCredenciales}
            onCerrar={() => setEditando(null)}
          />
        ) : null,
      )}
      {error ? <p role="alert">{error}</p> : null}
    </section>
  );
}

function FormularioCredenciales({
  miembro,
  onGuardar,
  onCerrar,
}: {
  miembro: Miembro;
  onGuardar: PersonalProps["onCambiarCredenciales"];
  onCerrar: () => void;
}) {
  const [usuario, setUsuario] = useState(miembro.usuario_negocio ?? "");
  const [clave, setClave] = useState("");

  async function guardar(evento: React.FormEvent) {
    evento.preventDefault();
    await onGuardar(miembro.id, usuario.trim(), clave);
    setClave("");
    onCerrar();
  }

  return (
    <form onSubmit={guardar}>
      <h3>Renovar credenciales de {miembro.usuario_personal ?? miembro.username}</h3>
      <label htmlFor={`credencial-usuario-${miembro.id}`}>Usuario del negocio</label>
      <input
        id={`credencial-usuario-${miembro.id}`}
        value={usuario}
        onChange={(evento) => setUsuario(evento.target.value)}
        required
      />
      <label htmlFor={`credencial-clave-${miembro.id}`}>Nueva contraseña</label>
      <input
        id={`credencial-clave-${miembro.id}`}
        type="password"
        value={clave}
        onChange={(evento) => setClave(evento.target.value)}
        required
      />
      <button type="submit">Guardar credenciales</button>
      <button type="button" onClick={onCerrar}>Cancelar</button>
    </form>
  );
}
