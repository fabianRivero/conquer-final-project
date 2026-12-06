/**
 * `/app/cuenta` - the person's own account.
 *
 * **The person owns her account.** She creates it, she chose the
 * username and the password, and she is the only one who changes them.
 * The shop neither issues them nor knows them. **The sign-in lives at
 * `/login/`**, which is the door of the whole application.
 *
 * **This surface is not the staff's.** It lives under its own path, and
 * the session it opens carries no shop: the person is not in a shop.
 * That is what keeps this session away from the staff routes.
 *
 * The two things she can do here:
 *
 * 1. hold her profiles - **one** client profile, because she is one
 *    client wherever she buys on credit, and **several** business
 *    profiles, because a person may own more than one shop;
 * 2. pick a door - the client account, or one of her businesses, which
 *    has **its own** login and **its own** credentials.
 */

import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { useAvisos } from "../components/Avisos";
import { Cargos } from "../components/Cargos";
import { Fiados } from "../components/Fiados";
import { FormularioTienda } from "../components/FormularioTienda";
import { Modal } from "../components/Modal";
import { EstadoVinculos, Vinculos } from "../components/Vinculos";
import { cuenta, PerfilTienda, Perfiles } from "../api/cuenta";
import { fiados as fiadosApi, Cargo, Fiado } from "../api/fiados";
import { vinculos as vinculosApi, Vinculo } from "../api/vinculos";
import { cuerpo } from "../api/http";

/** What the surface is showing. */
type Pantalla = "selector" | "cliente";

/**
 * **The door of the account, and it is in the URL.**
 *
 * The account is ONE page with two doors - the client's and the
 * businesses' - and the door she is in has to survive a refresh: she
 * was answering the shop's question, the page was reloaded, and the
 * menu took her away from the answer she was giving.
 *
 * **The URL is where a view lives.** The parameter names the door, so
 * the reload opens the same one, and the door can be shared and the
 * browser's back button walks it. And the account stores NOTHING in
 * the browser: a word in the URL is a word in the address bar, and
 * nothing of hers lies in a storage.
 */
const PARAMETRO_PUERTA = "puerta";

/**
 * **How many businesses the card shows.**
 *
 * **The card is a MENU, and a menu has a size.** The page of "Mis
 * negocios" has them all, with their figures and the finder; the card
 * shows the first five and the door to that page.
 */
const NEGOCIOS_EN_EL_CUADRO = 5;

export function Cuenta() {
  const [parametros, cambiarParametros] = useSearchParams();

  /**
   * **The door the account shows.**
   *
   * It is READ from the URL and it is WRITTEN to it: the account has
   * two doors, and the one she is in is part of where she is.
   */
  const pantalla: Pantalla =
    parametros.get(PARAMETRO_PUERTA) === "cliente" ? "cliente" : "selector";

  /** The door she opens. */
  const setPantalla = useCallback(
    (puerta: Pantalla) => {
      if (puerta === "cliente") {
        cambiarParametros({ [PARAMETRO_PUERTA]: "cliente" });
        return;
      }
      cambiarParametros({});
    },
    [cambiarParametros],
  );

  const [perfiles, setPerfiles] = useState<Perfiles | null>(null);
  const [susVinculos, setSusVinculos] = useState<Vinculo[]>([]);
  const [susFiados, setSusFiados] = useState<Fiado[]>([]);
  const [susCargos, setSusCargos] = useState<Cargo[]>([]);
  const [registrando, setRegistrando] = useState(false);
  /**
   * **Whether she has a client profile.**
   *
   * The link's routes are the CLIENT's - the server refuses a session
   * without a profile - so this is what opens them. And it is what
   * tells an empty list from a list that was never read.
   */
  const [tienePerfilCliente, setTienePerfilCliente] = useState(false);
  /**
   * **Whether the links were READ.**
   *
   * An empty list and a list that was never read are two different
   * things, and the surface may not confuse them: one says that no
   * shop has asked her, and the other says nothing at all.
   */
  const [vinculosLeidos, setVinculosLeidos] = useState(false);

  /*
   * **The account says what it did, through the system's notices.**
   *
   * Accepting a link, answering a fiado, proposing a payment and
   * claiming a row are actions, and the person who does them has to be
   * told whether they happened - in the corner of the screen, and not
   * in a paragraph that the page carries on its own.
   */
  const avisos = useAvisos();

  const refrescar = useCallback(async () => {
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
    const losPerfiles = await cuerpo<Perfiles>(respuesta);
    setPerfiles(losPerfiles);
    setTienePerfilCliente(Boolean(losPerfiles?.cliente));
    /*
     * **The refresh does NOT move her.**
     *
     * The account is read again after every action - accepting the
     * shop's question, answering a fiado, proposing a payment - and the
     * read leaves her in the screen she was in. She accepted the shop's
     * question, and the link she just accepted is right there, now
     * saying that she is a trusted client of that shop.
     *
     * The menu is still a door, and the button that opens it is on the
     * screen: **the way back is a DECISION**, and not a side effect of
     * an action that happened somewhere else.
     */

    // The links: the shops that asked her, and the answer she gave.
    const delVinculo = await vinculosApi.misVinculos();
    if (delVinculo.ok) {
      setSusVinculos(await cuerpo<Vinculo[]>(delVinculo) ?? []);
      setVinculosLeidos(true);
    } else {
      /*
       * **A refused read is NOT an empty list.**
       *
       * The routes of the link are the client's, so a session without a
       * client profile reads no links at all - and a surface that says
       * "no shop has asked you" after that refusal is a surface that
       * LIES: a shop may be waiting for an answer she cannot read. The
       * list stays unknown, and the section says what is missing.
       */
      setVinculosLeidos(false);
    }

    // The fiados waiting for her answer, and her charges.
    const delFiado = await fiadosApi.mios();
    if (delFiado.ok) {
      setSusFiados(await cuerpo<Fiado[]>(delFiado) ?? []);
    } else {
      avisos.error("No se pudieron leer tus fiados.");
    }
    const delCargo = await fiadosApi.misCargos();
    if (delCargo.ok) {
      setSusCargos(await cuerpo<Cargo[]>(delCargo) ?? []);
    } else {
      avisos.error("No se pudieron leer tus cargos.");
    }
  }, [avisos]);

  /**
   * **She creates her client profile.**
   *
   * The profile is the door of the client's routes, and it is HERS:
   * nobody else may create one for her. The account offers it in the
   * section that says she has none, and in the section of the shops
   * that asked her - because that is where she looks for the answer
   * she is owed.
   */
  const crearPerfilCliente = useCallback(async () => {
    const respuesta = await cuenta.crearPerfilCliente();
    if (!respuesta.ok) {
      const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
      avisos.error(fallo?.codigo_error ?? "no se pudo crear el perfil");
      return;
    }
    avisos.exito("Creaste tu perfil de cliente.");
    await refrescar();
  }, [avisos, refrescar]);

  /**
   * **The state of the list of the shops.**
   *
   * It is read from what the server said: the profile she has, and
   * whether the links were read. An empty list and a list that was
   * never read are two different things.
   */
  const estadoVinculos: EstadoVinculos = !tienePerfilCliente
    ? "sin_perfil"
    : vinculosLeidos
      ? "leidos"
      : "error";

  /**
   * **The account reads itself when it opens.**
   *
   * The sign-in lives at `/login/` now, so the account is reached with
   * the session already open - and the session is the truth about what
   * she has: the client profile, the businesses, the links and the
   * fiados that wait for her answer.
   */
  useEffect(() => {
    void refrescar();
  }, [refrescar]);

  return (
    <main className="cuenta-page">
      <header className="cuenta-header">
        <h1>Tu cuenta</h1>
        {/*
          **The account's sign-out**, and it goes back to the account's
          own door: `/login/`. The route is named by the server, so the
          contract lives in one place.
        */}
        <button
          type="button"
          className="action-secondary"
          onClick={async () => {
            const respuesta = await cuenta.logout();
            const datos = await cuerpo<{ redirigir?: string }>(respuesta);
            /*
             * **The sign-out has to survive the navigation.** The door
             * reloads the page, so the notice is written down and the
             * page that opens next is the one that shows it.
             */
            avisos.paraLaSiguientePagina("Sesión cerrada correctamente", "exito");
            window.location.assign(datos?.redirigir ?? "/login/");
          }}
        >
          Cerrar sesión
        </button>
      </header>

      {pantalla === "selector" ? (
        <SelectorCuentas
          perfiles={perfiles}
          onEntrarCliente={() => setPantalla("cliente")}
          onRegistrar={() => setRegistrando(true)}
        />
      ) : (
        <section aria-labelledby="perfiles">
          {/*
            **The way back.** The account is a MENU - the client account
            or one of the businesses - and this button is the way back
            to it. The person who came in as a client goes back to the
            menu to become a shopkeeper, or the other way round.

            **And it is the ONLY way back**: an action does not take her
            out of the screen she is in. She answered the shop, and the
            answer is right there, under her eyes.
          */}
          <button
            type="button"
            className="action-secondary"
            onClick={() => setPantalla("selector")}
          >
            ← Volver al menú
          </button>

          <h2 id="perfiles">Tus perfiles</h2>

          <h3>Cliente</h3>
          {perfiles?.cliente ? (
            <p>Ya tienes tu perfil de cliente.</p>
          ) : (
            <button type="button" onClick={() => void crearPerfilCliente()}>
              Crear mi perfil de cliente
            </button>
          )}

          <h3>Tus negocios</h3>
          <ul>
            {(perfiles?.tiendas ?? []).map((tienda: PerfilTienda) => (
              <li key={tienda.id}>
                {tienda.nombre}
                {tienda.direccion ? ` - ${tienda.direccion}` : ""}
              </li>
            ))}
          </ul>

          {/*
            **The door to a new business, next to the list of the ones
            she has.** The form itself lives in the MODAL: a form that
            is written twice on the same page is a form whose labels
            and fields point at each other by mistake.
          */}
          <button
            type="button"
            className="action-secondary"
            onClick={() => setRegistrando(true)}
          >
            + Registrar un negocio
          </button>

          {/*
            The links: the shops that asked her, and her answer. **A
            pending link shows the shop's name and the buttons - and
            nothing else.**
          */}
          <Vinculos
            vinculos={susVinculos}
            estado={estadoVinculos}
            onCrearPerfil={crearPerfilCliente}
            onAceptar={async (vinculoId) => {
              const respuesta = await vinculosApi.aceptar(vinculoId);
              if (!respuesta.ok) {
                const fallo = await cuerpo<{
                  codigo_error?: string;
                  detail?: string;
                }>(respuesta);
                avisos.error(
                  fallo?.detail ??
                    fallo?.codigo_error ??
                    "No se pudo aceptar la petición.",
                );
                return;
              }
              /*
               * **The account says what it did.**
               *
               * The consent is the HERS and she has just given it: the
               * shop asked, and the answer is hers. A person who said
               * yes and saw nothing cannot tell whether the shop knows
               * yet - and the list under her changes without a word.
               */
              avisos.exito("Aceptaste la petición de la tienda.");
              await refrescar();
            }}
            onRechazar={async (vinculoId) => {
              const respuesta = await vinculosApi.rechazar(vinculoId);
              if (!respuesta.ok) {
                const fallo = await cuerpo<{
                  codigo_error?: string;
                  detail?: string;
                }>(respuesta);
                avisos.error(
                  fallo?.detail ??
                    fallo?.codigo_error ??
                    "No se pudo rechazar la petición.",
                );
                return;
              }
              /*
               * **A refusal is an answer too**, and it says so: the
               * shop may ask again, and she may answer differently the
               * next time - but she has answered now.
               */
              avisos.exito("Rechazaste la petición de la tienda.");
              await refrescar();
            }}
          />

          {/*
            **The fiados, and her answer.** The shop asked and she
            answers here - the figure, its lines, and the buttons. And
            the reason of a refusal is HERS: she may write one and she
            may leave it empty.
          */}
          <Fiados
            fiados={susFiados}
            onAceptar={async (fiadoId) => {
              const respuesta = await fiadosApi.aceptar(fiadoId);
              if (!respuesta.ok) {
                const fallo = await cuerpo<{ codigo_error?: string }>(
                  respuesta,
                );
                avisos.error(fallo?.codigo_error ?? "no se pudo aceptar");
                return;
              }
              avisos.exito("Aceptaste el fiado.");
              await refrescar();
            }}
            onRechazar={async (fiadoId, motivo) => {
              const respuesta = await fiadosApi.rechazar(fiadoId, motivo);
              if (!respuesta.ok) {
                const fallo = await cuerpo<{ codigo_error?: string }>(
                  respuesta,
                );
                avisos.error(fallo?.codigo_error ?? "no se pudo rechazar");
                return;
              }
              avisos.exito("Rechazaste el fiado.");
              await refrescar();
            }}
          />

          {/*
            **Her charges, with the state each one is in** - including
            `parcial`, the payment that retired part of a charge - and
            the payment she proposes.
          */}
          <Cargos
            cargos={susCargos}
            onProponerPago={async (importe, tienda) => {
              const respuesta = await fiadosApi.proponerPago(
                importe,
                tienda ? Number(tienda) : undefined,
              );
              if (!respuesta.ok) {
                const fallo = await cuerpo<{ codigo_error?: string }>(
                  respuesta,
                );
                avisos.error(fallo?.codigo_error ?? "no se pudo proponer el pago");
                return;
              }
              avisos.exito("Propusiste el pago. La tienda lo valida.");
              await refrescar();
            }}
          />

          {/*
            **The claim.** The shop registered her before she had an
            account, and it calls her by an alias. Her account finds the
            row she claims - and until she claims it, the account and the
            row are two things, and the shop's question waits.

            It appears only when there is nothing to answer: a shop that
            asked her means the row is already hers, and there is
            nothing left to claim.

            **And only when the list was READ.** An empty list that was
            never read is not an answer, and the surface may not offer
            a claim on the strength of a read that failed.
          */}
          {vinculosLeidos && susVinculos.length === 0 ? (
            <FormularioReclamar
              onReclamar={async (alias) => {
                const respuesta = await cuenta.reclamar(alias);
                if (!respuesta.ok) {
                  const fallo = await cuerpo<{ codigo_error?: string }>(
                    respuesta,
                  );
                  avisos.error(fallo?.codigo_error ?? "no se pudo reclamar");
                  return;
                }
                avisos.exito("Reclamaste tu ficha. Ya puedes ver tus tiendas.");
                await refrescar();
              }}
            />
          ) : null}

        </section>
      )}

      {/*
        **The form of a new business, in the system's modal.**

        **It is the same form of the page of "Mis negocios"** - one
        form, two surfaces - and it is the same component: a form that
        exists twice is a form that changes once and forgets the other.

        **The page does not go anywhere**, so the notice that says it
        happened lives here and not in the session's storage.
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
              form="formulario-negocio-cuenta"
              className="action-primary"
            >
              Crear negocio
            </button>
          </>
        }
      >
        <FormularioTienda
          id="formulario-negocio-cuenta"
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
            avisos.exito("Negocio creado. Ya puedes entrar.");
            setRegistrando(false);
            await refrescar();
          }}
        />
      </Modal>
    </main>
  );
}

interface SelectorCuentasProps {
  perfiles: Perfiles | null;
  onEntrarCliente: () => void;
  onRegistrar: () => void;
}

function SelectorCuentas({
  perfiles,
  onEntrarCliente,
  onRegistrar,
}: SelectorCuentasProps) {
  return (
    <section aria-labelledby="selector-cuentas">
      <header className="selector-header">
        <p>Sesión personal iniciada</p>
        <h1 id="selector-cuentas">¿Con qué cuenta quieres entrar?</h1>
      </header>

      <div className="selector-grid">
      <section className="account-card" aria-labelledby="cuenta-cliente">
        <h2 id="cuenta-cliente">Cuenta de cliente</h2>
        <p>Consulta tus fiados, saldos y pagos en tus tiendas de confianza.</p>
        <button className="action-primary" type="button" onClick={onEntrarCliente}>
          Entrar como cliente →
        </button>
      </section>

      <section className="account-card business-card" aria-labelledby="mis-negocios">
        <h2 id="mis-negocios">Mis negocios</h2>
        {perfiles?.tiendas.length ? (
          <ul className="business-list">
            {perfiles.tiendas.slice(0, NEGOCIOS_EN_EL_CUADRO).map((tienda) => (
              <li key={tienda.id}>
                {/*
                  **The business has its own door.** Clicking it does not
                  ask for the credentials here: it opens that business's
                  own login, `/<tienda_id>/login/`, which asks for the
                  credentials the business gave - the owner's and the
                  dependent's alike - and which only a person signed in
                  to this account can reach.
                */}
                <button
                  type="button"
                  disabled={!tienda.puede_entrar}
                  onClick={() =>
                    window.location.assign(`/${tienda.id}/login/`)
                  }
                >
                  {tienda.nombre} — {tienda.rol}
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p>Aún no tienes negocios disponibles.</p>
        )}

        {/*
          **The door to the whole list.** The card is a MENU and it shows
          the first five - a person may own a dozen, and un menu de doce
          filas es un menu que ya no es un menu. The page has them all,
          with their figures, their last access and the finder.
        */}
        <p className="business-card-pie">
          {/*
            **And the door to a NEW business.** The card is the menu of
            her businesses, and a menu that cannot add one is a menu
            that only takes things away. The form opens in the system's
            modal, the same one the page of "Mis negocios" opens.
          */}
          <button type="button" className="action-secondary" onClick={onRegistrar}>
            + Registrar negocio
          </button>
          <a className="action-primary" href="/app/negocios/">
            Ver mis negocios
          </a>
        </p>
      </section>
      </div>
    </section>
  );
}

interface FormularioReclamarProps {
  onReclamar: (alias: string) => Promise<void>;
}

/**
 * **The claim of the customer row.**
 *
 * The shop registered her before she had an account, and it calls her by
 * an alias - "Ana". Her username is her own and it is not the alias.
 * She names the alias the shop gave her, and the row is hers.
 *
 * The alias is not a secret: it is the name the shop calls her by, and
 * the shop says it out loud.
 */
function FormularioReclamar({ onReclamar }: FormularioReclamarProps) {
  const [alias, setAlias] = useState("");

  async function enviar(evento: React.FormEvent) {
    evento.preventDefault();
    await onReclamar(alias.trim());
    setAlias("");
  }

  return (
    <form onSubmit={enviar}>
      <h3>Reclamar tu ficha</h3>
      <p>
        Una tienda te llamo de otra manera antes de que tuvieras cuenta.
        Escribe el nombre con el que te registraron y tu ficha sera tuya.
      </p>
      <label htmlFor="reclamar-alias">El nombre que te dio la tienda</label>
      <input
        id="reclamar-alias"
        type="text"
        value={alias}
        onChange={(e) => setAlias(e.target.value)}
        required
      />
      <button type="submit">Reclamar</button>
    </form>
  );
}
