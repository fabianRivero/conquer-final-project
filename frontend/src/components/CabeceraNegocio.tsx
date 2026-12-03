/**
 * `CabeceraNegocio` - the header of the business interface.
 *
 * **It says who the shop is.** The name and the address of the shop are
 * in the header, and both are the shop's own - the `dependiente` reads
 * them exactly as the owner does, and only the WRITING of them is the
 * owner's.
 *
 * **The menu of the business's profile is at the top right**, and it is
 * the way to everything the interface has: the options of the business,
 * the five managers, and the way out of the business.
 *
 * **The sign-out asks before it acts.** It opens the modal of S1, and
 * answering "No" leaves the person exactly where she was.
 */

import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { cuerpo } from "../api/http";
import { cuenta } from "../api/cuenta";
import { Negocio } from "../api/negocio";
import { useAvisos } from "./Avisos";
import { GestorOpciones } from "./GestorOpciones";
import { Modal } from "./Modal";

export interface CabeceraNegocioProps {
  /** The business of the session. */
  negocio: Negocio;
  /** Whether the person in the shop is its owner. */
  esDueño: boolean;
  /** The call that refreshes the business's data after a write. */
  onCambio?: () => void;
}

export function CabeceraNegocio({ negocio, esDueño, onCambio }: CabeceraNegocioProps) {
  const avisos = useAvisos();
  const [menuAbierto, setMenuAbierto] = useState(false);
  const [opcionesAbiertas, setOpcionesAbiertas] = useState(false);
  const [salidaAbierta, setSalidaAbierta] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  /**
   * **The menu closes with Escape and with a click outside it.** A menu
   * that stays open over the page is a menu that covers the page.
   */
  useEffect(() => {
    if (!menuAbierto) {
      return;
    }

    function fuera(evento: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(evento.target as Node)) {
        setMenuAbierto(false);
      }
    }
    function escape(evento: KeyboardEvent) {
      if (evento.key === "Escape") {
        setMenuAbierto(false);
      }
    }

    document.addEventListener("mousedown", fuera);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", fuera);
      document.removeEventListener("keydown", escape);
    };
  }, [menuAbierto]);

  /**
   * **The sign-out closes the BUSINESS, not the account.**
   *
   * The answer names the route the person goes to next - the business's
   * own door - and the notice is written down first, because the
   * navigation takes this page with it.
   */
  async function confirmarSalida() {
    setOcupado(true);
    try {
      const respuesta = await cuenta.salirNegocio();
      if (!respuesta.ok) {
        const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
        avisos.error(fallo?.codigo_error ?? "no se pudo cerrar la sesion");
        setSalidaAbierta(false);
        return;
      }
      const datos = await cuerpo<{ ok?: boolean; redirigir?: string }>(respuesta);
      avisos.paraLaSiguientePagina("Sesion cerrada correctamente", "exito");
      window.location.assign(datos.redirigir ?? "/login/");
    } catch {
      avisos.error("no se pudo cerrar la sesion");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <header className="negocio-cabecera">
      <div className="negocio-identidad">
        <h1 className="negocio-nombre">{negocio.nombre}</h1>
        <p className="negocio-direccion">{negocio.direccion || "Sin direccion"}</p>
      </div>

      <div className="negocio-menu" ref={menuRef}>
        <button
          type="button"
          className="negocio-menu-boton"
          onClick={() => setMenuAbierto(!menuAbierto)}
          aria-expanded={menuAbierto}
          aria-haspopup="menu"
        >
          <span className="negocio-menu-nombre">{negocio.nombre}</span>
          <span aria-hidden="true">▾</span>
        </button>

        {menuAbierto ? (
          <ul className="negocio-menu-lista" role="menu">
            <li role="none">
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuAbierto(false);
                  setOpcionesAbiertas(true);
                }}
              >
                Opciones del negocio
              </button>
            </li>
            <li role="none">
              <Link role="menuitem" to="/app/negocio/clientes">
                Clientes
              </Link>
            </li>
            <li role="none">
              <Link role="menuitem" to="/app/negocio/fiados">
                Fiados
              </Link>
            </li>
            <li role="none">
              <Link role="menuitem" to="/app/negocio/productos">
                Productos
              </Link>
            </li>
            {esDueño ? (
              <li role="none">
                <Link role="menuitem" to="/app/negocio/dependientes">
                  Dependientes
                </Link>
              </li>
            ) : null}
            <li role="none">
              <button
                type="button"
                role="menuitem"
                className="negocio-menu-salir"
                onClick={() => {
                  setMenuAbierto(false);
                  setSalidaAbierta(true);
                }}
              >
                Cerrar sesion
              </button>
            </li>
          </ul>
        ) : null}
      </div>

      <GestorOpciones
        negocio={negocio}
        esDueño={esDueño}
        abierto={opcionesAbiertas}
        onCerrar={() => setOpcionesAbiertas(false)}
        onGuardado={onCambio}
      />

      <Modal
        abierto={salidaAbierta}
        titulo="Cerrar sesion"
        descripcion="Vas a salir del negocio. Tu cuenta personal sigue abierta."
        ancho="estrecho"
        onCerrar={() => setSalidaAbierta(false)}
        pie={
          <>
            <button
              type="button"
              className="action-secondary"
              onClick={() => setSalidaAbierta(false)}
              disabled={ocupado}
            >
              No
            </button>
            <button
              type="button"
              className="action-primary"
              onClick={confirmarSalida}
              disabled={ocupado}
            >
              Si
            </button>
          </>
        }
      >
        <p className="salida-pregunta">
          Estas seguro de que quieres cerrar sesion del negocio?
        </p>
      </Modal>
    </header>
  );
}
