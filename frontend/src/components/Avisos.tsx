/**
 * `Avisos` - the ONE notices component of the application.
 *
 * **Every action says what it did.** A person who creates a client, who
 * removes one, who signs out of the business and who fails at any of
 * them, has to be TOLD - and the codebase had no way to tell her: every
 * surface invented its own `<p role="alert">`, and a notice that is a
 * line of text inside the flow is a notice that is read once, in the
 * wrong place, and forgotten.
 *
 * **The notice is a corner of the screen, and it leaves by itself.**
 * Ten seconds, at the top left, and then it is gone. It does not ask
 * to be dismissed and it does not pile up: it says what happened, it
 * says it once, and it gets out of the way.
 *
 * **A notice that has to survive a navigation is written down first.**
 * The sign-out navigates to the business's own door, and a notice that
 * only lived in React's memory would die with the page that raised it.
 * So the pending notice goes to the session's storage, and the next
 * page shows it and forgets it.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";

/** How long a notice stays on the screen, in seconds. */
export const SEGUNDOS_DEL_AVISO = 10;

/** The kinds of notice. */
export type TipoAviso = "exito" | "error" | "info";

export interface Aviso {
  /** The notice's own id. It is what the timer and the dismissal use. */
  id: number;
  /** The kind of notice. */
  tipo: TipoAviso;
  /** What the notice says. */
  texto: string;
}

export interface OpcionesAviso {
  /**
   * Whether the notice SURVIVES a navigation. The sign-out needs it:
   * the notice is raised on one page and read on the next one.
   */
  persistir?: boolean;
}

export interface AvisosApi {
  /** The action was done. */
  exito: (texto: string, opciones?: OpcionesAviso) => void;
  /** The action failed. */
  error: (texto: string, opciones?: OpcionesAviso) => void;
  /** Something worth knowing that is neither of the two. */
  info: (texto: string, opciones?: OpcionesAviso) => void;
}

/** Where the pending notice waits for the next page. */
const CLAVE_PENDIENTE = "avisos-pendientes";

function escribirPendiente(tipo: TipoAviso, texto: string) {
  try {
    sessionStorage.setItem(CLAVE_PENDIENTE, JSON.stringify({ tipo, texto }));
  } catch {
    // A browser that refuses to store cannot carry the notice to the
    // next page, and that is not a reason to break the action that
    // raised it.
  }
}

function leerPendiente(): { tipo: TipoAviso; texto: string } | null {
  try {
    const crudo = sessionStorage.getItem(CLAVE_PENDIENTE);
    if (!crudo) {
      return null;
    }
    const pendiente = JSON.parse(crudo) as { tipo?: TipoAviso; texto?: string };
    if (!pendiente.texto) {
      return null;
    }
    return {
      tipo: pendiente.tipo === "error" ? "error" : pendiente.tipo === "info" ? "info" : "exito",
      texto: pendiente.texto,
    };
  } catch {
    return null;
  }
}

function borrarPendiente() {
  try {
    sessionStorage.removeItem(CLAVE_PENDIENTE);
  } catch {
    // Nothing to do: the pending notice simply stays where it is.
  }
}

const ContextoAvisos = createContext<AvisosApi | null>(null);

export interface ProveedorAvisosProps {
  children: React.ReactNode;
}

export function ProveedorAvisos({ children }: ProveedorAvisosProps) {
  const [avisos, setAvisos] = useState<Aviso[]>([]);
  const siguiente = useRef(1);
  const temporizadores = useRef<Record<number, number>>({});

  /**
   * **Every notice has its own clock.** The clock of a notice is not
   * restarted because another notice arrived: ten seconds are ten
   * seconds.
   */
  const añadir = useCallback((tipo: TipoAviso, texto: string) => {
    const id = siguiente.current;
    siguiente.current += 1;

    setAvisos((previos) => [...previos, { id, tipo, texto }]);

    temporizadores.current[id] = window.setTimeout(() => {
      delete temporizadores.current[id];
      setAvisos((previos) => previos.filter((aviso) => aviso.id !== id));
    }, SEGUNDOS_DEL_AVISO * 1000);
  }, []);

  const quitar = useCallback((id: number) => {
    window.clearTimeout(temporizadores.current[id]);
    delete temporizadores.current[id];
    setAvisos((previos) => previos.filter((aviso) => aviso.id !== id));
  }, []);

  const publicar = useCallback(
    (tipo: TipoAviso, texto: string, opciones?: OpcionesAviso) => {
      if (opciones?.persistir) {
        escribirPendiente(tipo, texto);
      }
      añadir(tipo, texto);
    },
    [añadir],
  );

  const api = useMemo<AvisosApi>(
    () => ({
      exito: (texto, opciones) => publicar("exito", texto, opciones),
      error: (texto, opciones) => publicar("error", texto, opciones),
      info: (texto, opciones) => publicar("info", texto, opciones),
    }),
    [publicar],
  );

  /**
   * **The pending notice is shown and forgotten.** It was written by the
   * page before this one, and this page is the one that reads it.
   */
  useEffect(() => {
    const pendiente = leerPendiente();
    if (pendiente) {
      borrarPendiente();
      añadir(pendiente.tipo, pendiente.texto);
    }
  }, [añadir]);

  /**
   * The clocks die with the page. A notice whose timer fires after the
   * page is gone would set the state of a component that is not there.
   */
  useEffect(() => {
    const reloj = temporizadores.current;
    return () => {
      Object.keys(reloj).forEach((clave) => {
        window.clearTimeout(reloj[Number(clave)]);
      });
    };
  }, []);

  return (
    <ContextoAvisos.Provider value={api}>
      {children}
      {typeof document === "undefined"
        ? null
        : createPortal(
            <div className="avisos">
              {avisos.map((aviso) => (
                <div
                  key={aviso.id}
                  className={`aviso aviso--${aviso.tipo}`}
                  role={aviso.tipo === "error" ? "alert" : "status"}
                >
                  <p className="aviso-texto">{aviso.texto}</p>
                  <button
                    type="button"
                    className="aviso-cerrar"
                    onClick={() => quitar(aviso.id)}
                    aria-label="Cerrar el aviso"
                  >
                    ×
                  </button>
                </div>
              ))}
            </div>,
            document.body,
          )}
    </ContextoAvisos.Provider>
  );
}

/**
 * **The notices of the application.**
 *
 * It throws when it is used outside the provider: a notice that goes
 * nowhere is a notice that was never raised, and a silent failure there
 * would hide a whole surface's feedback.
 */
export function useAvisos(): AvisosApi {
  const api = useContext(ContextoAvisos);
  if (!api) {
    throw new Error("useAvisos se usa fuera de un ProveedorAvisos");
  }
  return api;
}
