/**
 * `/<tienda_id>/login` - the BUSINESS's own staff login.
 *
 * **It is a different door from `/login/`, and it is a different
 * audience.** The person signs in to her central account first, picks
 * the business, and only then does the business ask for its own
 * credentials - a username and a password that belong to the SHOP and
 * not to the person.
 *
 * **The account is already open when this page appears.** The route is
 * guarded by the server: without a person's session it answers a
 * redirect to `/login/`, and without a membership in this business it
 * answers a redirect to the account.
 *
 * **The credentials are cleared as soon as the request is sent.** A
 * password in the browser's storage is a password in every script that
 * runs on the page.
 */

import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";

import { cuenta, PerfilTienda, Perfiles } from "../api/cuenta";
import { cuerpo } from "../api/http";

/** Where the board is: the shop's own surface. */
/**
 * **The business interface is what a person sees when she enters a
 * business.** The board (`/app/posicion/`) is the working bench and it
 * stays reachable from the panel - but the door opens on the panel.
 */
const TABLERO = "/app/negocio/";

export function LoginNegocio() {
  const { tiendaId } = useParams();
  const [negocio, setNegocio] = useState<PerfilTienda | null>(null);
  const [usuario, setUsuario] = useState("");
  const [clave, setClave] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    /*
     * **The name of the business comes from the account.** The server
     * already refused this page to a person with no membership, so the
     * business is there; the question is only which one, and the
     * account knows.
     */
    void (async () => {
      const respuesta = await cuenta.perfiles();
      if (!respuesta.ok) {
        window.location.assign("/login/");
        return;
      }
      const perfiles = await cuerpo<Perfiles>(respuesta);
      const elegido = (perfiles?.tiendas ?? []).find(
        (tienda) => tienda.id === Number(tiendaId),
      );
      if (!elegido) {
        window.location.assign("/app/cuenta/");
        return;
      }
      setNegocio(elegido);
    })();
  }, [tiendaId]);

  async function entrar(evento: React.FormEvent) {
    evento.preventDefault();
    const respuesta = await cuenta.entrarNegocio(
      Number(tiendaId),
      usuario.trim(),
      clave,
    );
    if (!respuesta.ok) {
      const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
      setError(fallo?.codigo_error ?? "no se pudo entrar al negocio");
      return;
    }
    setError(null);
    // The password is cleared as soon as the request is sent.
    setClave("");
    window.location.assign(TABLERO);
  }

  return (
    <main className="cuenta-page">
      <section className="business-login" aria-labelledby="entrar-negocio">
        <h1 id="entrar-negocio">
          {negocio ? `Entrar a ${negocio.nombre}` : "Entrar al negocio"}
        </h1>
        <p>
          Estas credenciales son independientes de tu cuenta personal. El
          negocio te las da y solo valen aquí.
        </p>
        <form className="cuenta-form" onSubmit={entrar}>
          <label htmlFor="negocio-usuario">Usuario del negocio</label>
          <input
            id="negocio-usuario"
            name="username"
            type="text"
            autoComplete="username"
            value={usuario}
            onChange={(evento) => setUsuario(evento.target.value)}
            required
          />
          <label htmlFor="negocio-clave">Contraseña del negocio</label>
          <input
            id="negocio-clave"
            name="password"
            type="password"
            autoComplete="current-password"
            value={clave}
            onChange={(evento) => setClave(evento.target.value)}
            required
          />
          <button className="action-primary" type="submit">
            Entrar al negocio →
          </button>
        </form>
        {/*
          **The way back.** The business's sign-out lands here - this
          business's login - and the MENU is one click away: the
          account is where she decides between the client account and
          her businesses, and the person is still signed in.
        */}
        <p className="cuenta-enlace">
          <a href="/app/cuenta/">← Volver al menú</a>
        </p>
        {error ? <p role="alert">{error}</p> : null}
      </section>
    </main>
  );
}
