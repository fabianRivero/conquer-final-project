/**
 * `GestorOpciones` - the manager of the business's options.
 *
 * **It is the modal of S1**, like every other modal of the application.
 *
 * **The name and the address are the OWNER's.** The `dependiente` opens
 * the same manager and READS the same two fields, and they do not even
 * become editable - a field that is disabled is a field that says "this
 * is not yours" without a word.
 *
 * **The password of the business's access is the owner's too, and it is
 * a separate act.** The credential of the shop is not the personal
 * password of the person, and it is rotated by the route that rotates
 * a member's credential - the owner rotating her own.
 */

import { useState } from "react";

import { Negocio, negocio as negocioApi } from "../api/negocio";
import { personal as personalApi } from "../api/personal";
import { cuerpo } from "../api/http";
import { useAvisos } from "./Avisos";
import { Modal } from "./Modal";

export interface GestorOpcionesProps {
  /** The business of the session. */
  negocio: Negocio;
  /** Whether the person in the shop is its owner. */
  esDueño: boolean;
  /** Whether the manager is open. */
  abierto: boolean;
  /** The call that closes it. */
  onCerrar: () => void;
  /** The call that refreshes the business's data after a write. */
  onGuardado?: (() => void) | undefined;
}

export function GestorOpciones({
  negocio,
  esDueño,
  abierto,
  onCerrar,
  onGuardado,
}: GestorOpcionesProps) {
  const avisos = useAvisos();
  const [nombre, setNombre] = useState(negocio.nombre);
  const [direccion, setDireccion] = useState(negocio.direccion);
  const [usuario, setUsuario] = useState(negocio.usuario_negocio);
  const [clave, setClave] = useState("");
  const [ocupado, setOcupado] = useState(false);

  async function guardar(evento: React.FormEvent) {
    evento.preventDefault();
    setOcupado(true);
    try {
      const respuesta = await negocioApi.opciones({
        nombre: nombre.trim(),
        direccion: direccion.trim(),
      });
      if (!respuesta.ok) {
        const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
        avisos.error(
          fallo?.codigo_error ?? "no se pudieron guardar las opciones del negocio",
        );
        return;
      }
      avisos.exito("Opciones del negocio guardadas");
      onGuardado?.();
      onCerrar();
    } catch {
      avisos.error("no se pudieron guardar las opciones del negocio");
    } finally {
      setOcupado(false);
    }
  }

  async function cambiarClave(evento: React.FormEvent) {
    evento.preventDefault();
    setOcupado(true);
    try {
      const respuesta = await personalApi.cambiarCredenciales(
        negocio.miembro_id,
        usuario.trim(),
        clave,
      );
      if (!respuesta.ok) {
        const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
        avisos.error(
          fallo?.codigo_error ?? "no se pudo cambiar la contrasena del negocio",
        );
        return;
      }
      // The password is cleared as soon as the request is sent: it lived
      // in the state and nowhere else.
      setClave("");
      avisos.exito("Contrasena del acceso de negocio cambiada");
    } catch {
      avisos.error("no se pudo cambiar la contrasena del negocio");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <Modal
      abierto={abierto}
      titulo="Opciones del negocio"
      descripcion={
        esDueño
          ? "El nombre y la direccion de tu tienda, y el acceso de negocio."
          : "El nombre y la direccion de la tienda."
      }
      onCerrar={onCerrar}
      pie={
        <>
          <button type="button" className="action-secondary" onClick={onCerrar}>
            Cerrar
          </button>
          {esDueño ? (
            <button
              type="submit"
              form="negocio-opciones"
              className="action-primary"
              disabled={ocupado}
            >
              Guardar
            </button>
          ) : null}
        </>
      }
    >
      <form id="negocio-opciones" onSubmit={guardar}>
        <label htmlFor="opciones-nombre">Nombre de la tienda</label>
        <input
          id="opciones-nombre"
          type="text"
          value={nombre}
          readOnly={!esDueño}
          onChange={(evento) => setNombre(evento.target.value)}
        />

        <label htmlFor="opciones-direccion">Direccion de la tienda</label>
        <input
          id="opciones-direccion"
          type="text"
          value={direccion}
          readOnly={!esDueño}
          onChange={(evento) => setDireccion(evento.target.value)}
        />

        {esDueño ? (
          <section className="opciones-acceso" aria-labelledby="opciones-acceso-titulo">
            <h3 id="opciones-acceso-titulo">Acceso de negocio</h3>
            <p className="opciones-acceso-explicacion">
              El usuario con el que entras en el negocio. No es tu contrasena
              personal.
            </p>
            <label htmlFor="opciones-usuario">Usuario del negocio</label>
            <input
              id="opciones-usuario"
              type="text"
              autoComplete="off"
              value={usuario}
              onChange={(evento) => setUsuario(evento.target.value)}
            />
            <label htmlFor="opciones-clave">Nueva contrasena</label>
            <input
              id="opciones-clave"
              type="password"
              autoComplete="new-password"
              value={clave}
              onChange={(evento) => setClave(evento.target.value)}
            />
            <button
              type="button"
              className="action-secondary"
              onClick={cambiarClave}
              disabled={ocupado || !usuario.trim() || clave.length < 6}
            >
              Cambiar la contrasena
            </button>
          </section>
        ) : null}
      </form>
    </Modal>
  );
}
