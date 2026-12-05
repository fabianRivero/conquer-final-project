/**
 * `/app/negocios` - the page of "Mis negocios".
 *
 * **It is the account's business list, at full size.** The account's
 * menu shows the first five of them and a door to this one; here they
 * are ALL of them, with their figures, and the tools to find one.
 *
 * **The page is the PERSON's**, exactly like `/app/cuenta/`: it needs a
 * person's session, and without one the server answers a redirect to
 * `/login/` before the bundle is even served.
 *
 * **The figures are the OWNER's.** The `dueno` of a business reads how
 * many customers owe it and how much they owe; the `dependiente` of that
 * same business reads **neither** - the API does not send the keys, and
 * the card says **"Sin permiso"** where they would be. The credit book
 * belongs to the owner among the staff, and the card says the same thing
 * the API does.
 *
 * **The business has its own door.** "Ingresar" does not ask for the
 * credentials here: it opens that business's own login,
 * `/<tienda_id>/login/`, which asks for the credentials the business
 * gave - the owner's and the dependent's alike.
 */

import { useCallback, useEffect, useMemo, useState } from "react";

import { useAvisos } from "../components/Avisos";
import { FormularioTienda } from "../components/FormularioTienda";
import { Modal } from "../components/Modal";
import { cuenta, PerfilTienda, Perfiles } from "../api/cuenta";
import { cuerpo } from "../api/http";

/** The role a business is filtered by. */
type Rol = PerfilTienda["rol"];

/** The filter of the list: every role, or one of them. */
type Filtro = "todos" | Rol;

/** The name each role reads with. */
const NOMBRE_DEL_ROL: Record<Rol, string> = {
  dueño: "Dueño",
  dependiente: "Dependiente",
};

/**
 * The icon of a business, and the tone of its square.
 *
 * **They are derived from the NAME and not stored.** An icon is a
 * decoration, and a decoration with a column of its own is a column
 * that has to be filled, kept and explained. The name is already there,
 * and the same name always gets the same icon.
 */
const TONOS = [
  { icono: "🏪", tono: "verde" },
  { icono: "🧺", tono: "ambar" },
  { icono: "🍞", tono: "purpura" },
  { icono: "🔧", tono: "azul" },
  { icono: "💊", tono: "rosa" },
  { icono: "🧾", tono: "gris" },
] as const;

function tonoDe(nombre: string) {
  let suma = 0;
  for (const letra of nombre) {
    suma += letra.codePointAt(0) ?? 0;
  }
  return TONOS[suma % TONOS.length] ?? TONOS[0];
}

/**
 * How long ago the person entered the business.
 *
 * **It says "nunca" when there was no entry.** A blank would be a
 * silence, and a silence is not an answer.
 */
function accesoRelativo(instante: string | null): string {
  if (!instante) {
    return "nunca";
  }
  const momento = new Date(instante);
  if (Number.isNaN(momento.getTime())) {
    return "nunca";
  }
  const dias = Math.floor(
    (Date.now() - momento.getTime()) / 86_400_000,
  );
  if (dias <= 0) {
    return "hoy";
  }
  if (dias === 1) {
    return "ayer";
  }
  if (dias < 7) {
    return `hace ${dias} días`;
  }
  const semanas = Math.floor(dias / 7);
  if (semanas < 5) {
    return `hace ${semanas} ${semanas === 1 ? "semana" : "semanas"}`;
  }
  const meses = Math.floor(dias / 30);
  return `hace ${meses} ${meses === 1 ? "mes" : "meses"}`;
}

/**
 * The money, read the way the mockup reads it: short when it is big.
 *
 * **The unit is the one the business uses** - the shop's currency, and
 * not a symbol written in the page: a currency the page decides by
 * itself is a currency the page can get wrong.
 */
function dinero(cantidad: string, moneda: string | null): string {
  const valor = Number(cantidad);
  if (!Number.isFinite(valor)) {
    return cantidad;
  }
  const simbolo = moneda ?? "";
  if (Math.abs(valor) >= 1_000_000) {
    const millones = valor / 1_000_000;
    return `${millones.toFixed(1).replace(".", ",")} M ${simbolo}`.trim();
  }
  if (Math.abs(valor) >= 1_000) {
    const miles = Math.round(valor / 1_000);
    return `${miles} mil ${simbolo}`.trim();
  }
  return `${valor.toFixed(2).replace(".", ",")} ${simbolo}`.trim();
}

/**
 * **What the figures say when they are not there.**
 *
 * **"Sin permiso" is for the `dependiente`**, whose business has a book
 * and the book is not hers. **"Sin activar" is for a business that is
 * not a shop yet**: there is nothing to forbid - there is no book to
 * read, and no shop to read it from. One of them is a permission and the
 * other is a state, and the card must not say the same word for both.
 */
function etiquetaSinCifras(tienda: PerfilTienda): string {
  return tienda.moneda === null ? "Sin activar" : "Sin permiso";
}

export function Negocios() {
  const [perfiles, setPerfiles] = useState<Perfiles | null>(null);
  const [busqueda, setBusqueda] = useState("");
  const [filtro, setFiltro] = useState<Filtro>("todos");
  const [registrando, setRegistrando] = useState(false);

  /*
   * **The page says what it did, through the system's notices.**
   *
   * Registering a business is an action, and the person who does it has
   * to be told whether it happened - in the corner of the screen, and
   * not in a paragraph that the page carries on its own.
   */
  const avisos = useAvisos();

  /**
   * **The page reads itself when it opens.**
   *
   * The account's session is already open - it is the account that sent
   * her here - and the session is the truth about what she has.
   */
  const leer = useCallback(async () => {
    const respuesta = await cuenta.perfiles();
    if (!respuesta.ok) {
      /*
       * **No person's session: the account is not here.** The session is
       * the truth and the server holds it, so the answer is the door:
       * the central login.
       */
      window.location.assign("/login/");
      return;
    }
    setPerfiles(await cuerpo<Perfiles>(respuesta));
  }, []);

  useEffect(() => {
    void leer();
  }, [leer]);

  const todas = perfiles?.tiendas ?? [];

  /**
   * **The list is narrowed by the search and by the filter.**
   *
   * The search is over the NAME, and it is a narrowing and not a
   * question: the list is already all of them, and the search says
   * which ones she is looking at.
   */
  const visibles = useMemo(() => {
    const texto = busqueda.trim().toLowerCase();
    return todas.filter((tienda) => {
      if (filtro !== "todos" && tienda.rol !== filtro) {
        return false;
      }
      if (!texto) {
        return true;
      }
      return tienda.nombre.toLowerCase().includes(texto);
    });
  }, [todas, busqueda, filtro]);

  return (
    <main className="cuenta-page pagina-negocios">
      {/*
        **The way back.** The account is a MENU - the client account or
        the businesses - and every door of it returns to the menu.
      */}
      <p className="cuenta-enlace">
        <a href="/app/cuenta/">← Volver al menú</a>
      </p>

      <header className="negocios-cabecera">
        <div>
          <h1>Mis negocios</h1>
          <p>
            Elige el negocio al que quieres entrar. Cada uno tiene sus
            propias credenciales de acceso.
          </p>
        </div>
        <button
          type="button"
          className="action-primary"
          onClick={() => setRegistrando(true)}
        >
          + Registrar negocio
        </button>
      </header>

      {/*
        **The finder.** The search narrows the list by name, and the
        filters narrow it by role - the two roles the system has.
      */}
      <div className="negocios-buscador">
        <div className="negocios-busqueda">
          <label htmlFor="negocios-busqueda">Buscar negocio</label>
          <input
            id="negocios-busqueda"
            type="search"
            placeholder="Buscar negocio..."
            value={busqueda}
            onChange={(evento) => setBusqueda(evento.target.value)}
          />
        </div>
        <div className="negocios-filtros" role="group" aria-label="Filtrar por rol">
          <button
            type="button"
            className={filtro === "todos" ? "filtro filtro-activo" : "filtro"}
            onClick={() => setFiltro("todos")}
          >
            Todos {todas.length}
          </button>
          <button
            type="button"
            className={
              filtro === "dueño" ? "filtro filtro-activo" : "filtro"
            }
            onClick={() => setFiltro("dueño")}
          >
            Dueño
          </button>
          <button
            type="button"
            className={
              filtro === "dependiente" ? "filtro filtro-activo" : "filtro"
            }
            onClick={() => setFiltro("dependiente")}
          >
            Dependiente
          </button>
        </div>
      </div>

      <div className="negocios-rejilla">
        {visibles.map((tienda) => (
          <TarjetaNegocio key={tienda.id} tienda={tienda} />
        ))}

        {/*
          **The door to a new business.** It is a card and not a button
          in the corner, because creating a business is one of the two
          things this page is for.
        */}
        <button
          type="button"
          className="negocios-nuevo"
          onClick={() => setRegistrando(true)}
        >
          <span className="negocios-nuevo-icono" aria-hidden="true">
            +
          </span>
          <strong>Registrar un nuevo negocio</strong>
          <span>Crea tu tienda o únete a una con el código de invitación.</span>
        </button>
      </div>

      {/*
        **The form of the new business, in the system's modal.**

        **It is ONE modal for the whole application**, and the form of
        a new business is one of the things it holds: a form that
        opens as a block of the page is a form that covers the list
        she was reading and pushes the page down. The modal is over
        the page, it closes with `Escape` and it gives the focus back
        to the button that opened it.

        **It is the same form of the account's client side**, and it is
        the same component: one form, two places - and a form that
        exists twice is a form that changes once and forgets the other.
      */}
      <Modal
        abierto={registrando}
        titulo="Registrar un negocio"
        descripcion="El negocio tendrá su propio usuario y su propia contraseña."
        onCerrar={() => setRegistrando(false)}
        pie={
          <>
            <button
              type="button"
              className="action-secondary"
              onClick={() => setRegistrando(false)}
            >
              Cancelar
            </button>
            <button
              type="submit"
              form="formulario-negocio"
              className="action-primary"
            >
              Crear negocio
            </button>
          </>
        }
      >
        <FormularioTienda
          id="formulario-negocio"
          titulo={null}
          onCrear={async (nombre, direccion, nif, usuarioNegocio, claveNegocio) => {
            const respuesta = await cuenta.crearPerfilTienda(
              nombre,
              direccion,
              nif,
              usuarioNegocio,
              claveNegocio,
            );
            if (!respuesta.ok) {
              const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
              avisos.error(fallo?.codigo_error ?? "no se pudo crear el negocio");
              return;
            }
            /*
             * **The creation says it happened.**
             *
             * The notice is the SYSTEM's one - the corner of the
             * screen, ten seconds, and it gets out of the way. The page
             * does not go anywhere, so the notice lives here and not
             * in the session's storage.
             */
            avisos.exito("Negocio creado. Ya puedes entrar.");
            setRegistrando(false);
            await leer();
          }}
        />
      </Modal>

      {/*
        **The note about the credentials.** The person is already signed
        in, and the business will ask for its own anyway - and the page
        says it before she finds out.
      */}
      <p className="negocios-nota">
        Por seguridad, al entrar a un negocio te pediremos el usuario y
        la contraseña de ese negocio, aunque ya hayas iniciado sesión en
        tu cuenta.
      </p>
    </main>
  );
}

interface TarjetaNegocioProps {
  tienda: PerfilTienda;
}

/**
 * **One business, and everything she needs to choose it.**
 *
 * **The figures say "Sin permiso" when the API did not send them.** The
 * card does not invent a zero: a zero is an answer, and the answer for
 * a `dependiente` is that the credit book is not hers.
 */
function TarjetaNegocio({ tienda }: TarjetaNegocioProps) {
  const tono = tonoDe(tienda.nombre);

  return (
    <article className="negocio-tarjeta">
      <header className="negocio-tarjeta-cabecera">
        <span className={`negocio-icono icono-${tono.tono}`} aria-hidden="true">
          {tono.icono}
        </span>
        <span className={`negocio-rol rol-${tienda.rol}`}>
          {NOMBRE_DEL_ROL[tienda.rol] ?? tienda.rol}
        </span>
      </header>

      <h2 className="negocio-nombre">{tienda.nombre}</h2>
      {tienda.direccion ? (
        <p className="negocio-direccion">📍 {tienda.direccion}</p>
      ) : null}

      {/*
        **The figures of the business.** They are the owner's alone, and
        the card says so when they are not there.
      */}
      <dl className="negocio-cifras">
        <div className="negocio-cifra">
          <dt>Clientes con fiado</dt>
          <dd>
            {tienda.clientes_con_fiado === undefined
              ? etiquetaSinCifras(tienda)
              : tienda.clientes_con_fiado}
          </dd>
        </div>
        <div className="negocio-cifra">
          <dt>Por cobrar</dt>
          <dd>
            {tienda.por_cobrar === undefined
              ? etiquetaSinCifras(tienda)
              : dinero(tienda.por_cobrar, tienda.moneda)}
          </dd>
        </div>
      </dl>

      <footer className="negocio-tarjeta-pie">
        <span className="negocio-acceso">
          🔒 Último acceso: {accesoRelativo(tienda.ultimo_acceso)}
        </span>
        {/*
          **The business has its own door.** The button opens THAT
          business's login, and not the credentials of it asked here.
        */}
        <button
          type="button"
          className="action-primary"
          disabled={!tienda.puede_entrar}
          onClick={() => window.location.assign(`/${tienda.id}/login/`)}
        >
          Ingresar →
        </button>
      </footer>
    </article>
  );
}
