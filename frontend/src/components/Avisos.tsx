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

export interface AvisosApi {
  /** The action was done. */
  exito: (texto: string) => void;
  /** The action failed. */
  error: (texto: string) => void;
  /** Something worth knowing that is neither of the two. */
  info: (texto: string) => void;
  /**
   * **The notice will be read on the NEXT page.**
   *
   * The sign-out navigates to the business's own door, and a notice
   * that only lived in this page's memory would die with it. So the
   * notice is written down and the next page shows it - and forgets it.
   */
  paraLaSiguientePagina: (texto: string, tipo?: TipoAviso) => void;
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
  /**
   * **The clock of each notice.**
   *
   * The × button cancels the clock of THAT notice, so a notice that was
   * dismissed does not wait for its clock to fire.
   */
  const temporizadores = useRef<Record<number, number>>({});
  /**
   * **Whether the page is still there.**
   *
   * The clock of a notice is the ONLY thing that removes it, and a page
   * that is gone must not write its state - but the clock cannot be
   * cleared when the page goes either, and this flag is what says that
   * the page is gone.
   */
  const vivo = useRef(true);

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
      if (!vivo.current) {
        return;
      }
      setAvisos((previos) => previos.filter((aviso) => aviso.id !== id));
    }, SEGUNDOS_DEL_AVISO * 1000);
  }, []);

  const quitar = useCallback((id: number) => {
    window.clearTimeout(temporizadores.current[id]);
    delete temporizadores.current[id];
    setAvisos((previos) => previos.filter((aviso) => aviso.id !== id));
  }, []);

  const publicar = useCallback((tipo: TipoAviso, texto: string) => {
    añadir(tipo, texto);
  }, [añadir]);

  const paraLaSiguientePagina = useCallback(
    (texto: string, tipo: TipoAviso = "exito") => {
      escribirPendiente(tipo, texto);
    },
    [],
  );

  const api = useMemo<AvisosApi>(
    () => ({
      exito: (texto) => publicar("exito", texto),
      error: (texto) => publicar("error", texto),
      info: (texto) => publicar("info", texto),
      paraLaSiguientePagina,
    }),
    [publicar, paraLaSiguientePagina],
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
   * **The page that is gone does not write.**
   *
   * React's StrictMode MOUNTS, UNMOUNTS and MOUNTS again. The flag is
   * raised again on the second mount, and **the clocks are NOT
   * cleared**: they are the only thing that removes a notice, and a
   * cleanup that took them would leave the notice that the page had
   * just shown on the screen for ever - with no clock left to remove
   * it.
   *
   * **And this is why it only showed in the dev server.** The
   * production bundle does not mount twice, so there the notice always
   * left by itself - and the person who works with the dev server was
   * the one who said that the notices do not go.
   */
  useEffect(() => {
    vivo.current = true;
    return () => {
      vivo.current = false;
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
