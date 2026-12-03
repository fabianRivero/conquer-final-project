/**
 * `Modal` - the ONE modal of the application.
 *
 * **A modal that exists twice is a modal that changes once and forgets
 * the other.** The codebase had no modal at all: every "dialog" was an
 * inline conditional block next to the button that opened it, and each
 * one invented its own shape, its own way of closing and its own way of
 * being unreachable with the keyboard. This component is the system's
 * answer, and every modal of the application - the confirmation of the
 * sign-out, the manager of the business's options, the form of a new
 * fiado - is THIS component.
 *
 * **It lives in a portal, over the page.** A modal that is a child of
 * the thing it covers inherits its `overflow`, its stacking context and
 * its clipping, and a modal that is clipped by the list it was opened
 * from is not a modal. The portal puts it on `document.body`, where
 * nothing clips it.
 *
 * **It is a real dialog, and it behaves like one.** It announces itself
 * with `role="dialog"` and `aria-modal="true"`, it is labelled by its
 * title, it closes with `Escape`, it closes with a click on the
 * backdrop, it keeps the focus inside while it is open and it gives the
 * focus back to the button that opened it when it closes.
 */

import { useEffect, useId, useRef } from "react";
import { createPortal } from "react-dom";

/**
 * The elements that can hold the focus, in the order the trap walks
 * them. The `tabindex="-1"` is excluded on purpose: an element that
 * says it is not in the tab order does not belong in the trap.
 */
const FOCALIZABLES =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export interface ModalProps {
  /** Whether the modal is open. A closed modal renders NOTHING at all. */
  abierto: boolean;
  /** The title of the modal. It is the label the dialog announces. */
  titulo: string;
  /** The explanation under the title. It is optional. */
  descripcion?: string;
  /**
   * The call that closes the modal. `Escape`, the backdrop and the
   * button of the header all call it, and the caller decides what
   * closing MEANS.
   */
  onCerrar: () => void;
  /** The width of the modal. The default is the middle one. */
  ancho?: "estrecho" | "medio" | "ancho";
  /** The actions of the footer. The modal renders no footer without it. */
  pie?: React.ReactNode;
  /** The body of the modal. */
  children: React.ReactNode;
}

export function Modal({
  abierto,
  titulo,
  descripcion,
  onCerrar,
  ancho = "medio",
  pie,
  children,
}: ModalProps) {
  const idTitulo = useId();
  const idDescripcion = useId();
  const cajaRef = useRef<HTMLDivElement | null>(null);
  const disparoRef = useRef<HTMLElement | null>(null);

  /**
   * **The focus goes in and it comes back.**
   *
   * On opening, the element that had the focus is remembered - it is
   * the button that opened the modal - and the focus moves to the first
   * thing inside the modal, or to the modal itself when there is
   * nothing to focus inside it. On closing, the focus returns to where
   * it was: a person who opened a modal and closed it without touching
   * anything is standing exactly where she was.
   */
  useEffect(() => {
    if (!abierto) {
      return;
    }
    disparoRef.current =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;

    const caja = cajaRef.current;
    if (caja) {
      const primero = caja.querySelector<HTMLElement>(FOCALIZABLES);
      (primero ?? caja).focus();
    }

    return () => {
      disparoRef.current?.focus?.();
    };
  }, [abierto]);

  /**
   * **The keyboard closes the modal and stays inside it.**
   *
   * `Escape` closes it, and `Tab` walks the focusable elements of the
   * modal and comes back to the first one instead of leaving for the
   * page behind, which is still there and would still take the focus.
   */
  useEffect(() => {
    if (!abierto) {
      return;
    }

    function alPulsar(evento: KeyboardEvent) {
      if (evento.key === "Escape") {
        evento.preventDefault();
        onCerrar();
        return;
      }
      if (evento.key !== "Tab") {
        return;
      }

      const caja = cajaRef.current;
      if (!caja) {
        return;
      }
      const focales = Array.from(caja.querySelectorAll<HTMLElement>(FOCALIZABLES));
      if (focales.length === 0) {
        evento.preventDefault();
        caja.focus();
        return;
      }
      const primero = focales[0];
      const ultimo = focales[focales.length - 1];
      if (primero === undefined || ultimo === undefined) {
        return;
      }
      if (evento.shiftKey && document.activeElement === primero) {
        evento.preventDefault();
        ultimo.focus();
      } else if (!evento.shiftKey && document.activeElement === ultimo) {
        evento.preventDefault();
        primero.focus();
      }
    }

    document.addEventListener("keydown", alPulsar);
    return () => document.removeEventListener("keydown", alPulsar);
  }, [abierto, onCerrar]);

  /**
   * **The page behind does not scroll.** The modal is over the page,
   * and a page that scrolls under a modal takes the reading away from
   * the thing the person came to read. The lock is a CLASS and not a
   * style written by hand, so the stylesheet owns it.
   */
  useEffect(() => {
    if (!abierto) {
      return;
    }
    document.body.classList.add("modal-abierto");
    return () => document.body.classList.remove("modal-abierto");
  }, [abierto]);

  if (!abierto || typeof document === "undefined") {
    return null;
  }

  return createPortal(
    <>
      {/**
       * The backdrop is a SIBLING of the box and not its parent, so a
       * click on the box never reaches the backdrop and the modal does
       * not close on itself.
       */}
      <div className="modal-fondo" onClick={onCerrar} role="presentation" />
      <div
        className={`modal-caja modal-caja--${ancho}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby={idTitulo}
        aria-describedby={descripcion ? idDescripcion : undefined}
        ref={cajaRef}
        tabIndex={-1}
      >
        <header className="modal-cabecera">
          <div className="modal-titulos">
            <h2 className="modal-titulo" id={idTitulo}>
              {titulo}
            </h2>
            {descripcion ? (
              <p className="modal-descripcion" id={idDescripcion}>
                {descripcion}
              </p>
            ) : null}
          </div>
          <button
            type="button"
            className="modal-cerrar"
            onClick={onCerrar}
            aria-label="Cerrar"
          >
            ×
          </button>
        </header>
        <div className="modal-cuerpo">{children}</div>
        {pie ? <footer className="modal-pie">{pie}</footer> : null}
      </div>
    </>,
    document.body,
  );
}
