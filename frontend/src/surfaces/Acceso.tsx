/**
 * `/login` - the PERSON's central account.
 *
 * **This is the door of the whole application.** The staff's sign-in
 * lives somewhere else - the business's own, `/<tienda_id>/login/` -
 * and this page never asks for a shop.
 *
 * **The person owns her account.** She creates it, she chose the
 * username and the password, and she is the only one who changes them.
 * The shop neither issues them nor knows them.
 *
 * **The password lives in React state and nowhere else.** It is not in
 * `localStorage`, not in `sessionStorage`, not in the URL, and it is
 * cleared as soon as the request is sent. A password in the browser's
 * storage is a password in every script that runs on the page.
 *
 * **A person who is already signed in does not see this page.** The
 * account is hers, and the account is where the businesses are.
 */

import { useEffect, useState } from "react";

import { cuenta } from "../api/cuenta";
import { cuerpo } from "../api/http";
import { useAvisos } from "../components/Avisos";

/** Where the account lives, once the session is open. */
const CUENTA = "/app/cuenta/";

export function Acceso() {
  /*
   * **The two forms hold their OWN text.** "Entrar" and "Crear una
   * cuenta" ask for the same two things, and they are two different
   * acts: entering with an account that exists, and creating one that
   * does not. A single pair of fields would be a single pair of
   * mistakes - typing the username in one form would write it in the
   * other, and the person could not try one account and create another
   * without erasing what she had typed.
   */
  const [usuario, setUsuario] = useState("");
  const [contraseña, setContraseña] = useState("");
  const [usuarioRegistro, setUsuarioRegistro] = useState("");
  const [contraseñaRegistro, setContraseñaRegistro] = useState("");

  /*
   * **The door says what it did, through the system's notices.**
   *
   * A person who pressed "Entrar" and saw nothing cannot tell whether
   * it worked - and a line of text inside the flow of the form is a
   * line of text that is read once and forgotten. So the success and
   * the failure go through the ONE notices component of the
   * application.
   */
  const avisos = useAvisos();

  useEffect(() => {
    /*
     * **The page asks the account whether she is already in.** The
     * session is the truth and the server holds it: one request, and
     * the account takes her where she belongs.
     */
    void (async () => {
      const respuesta = await cuenta.perfiles();
      if (respuesta.ok) {
        window.location.assign(CUENTA);
      }
    })();
  }, []);

  async function entrar(evento: React.FormEvent) {
    evento.preventDefault();
    const respuesta = await cuenta.login(usuario.trim(), contraseña);
    if (!respuesta.ok) {
      const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
      avisos.error(fallo?.codigo_error ?? "no se pudo entrar");
      return;
    }
    // The password is cleared as soon as the request is sent: it lived
    // in the state and nowhere else.
    setContraseña("");
    /*
     * **The success has to survive the navigation.** The door reloads
     * the page with `window.location.assign`, so a notice that lived in
     * React's memory would die with it: the notice is written down and
     * the page that opens next shows it - and forgets it.
     */
    avisos.paraLaSiguientePagina("Sesión iniciada correctamente", "exito");
    window.location.assign(CUENTA);
  }

  async function registrar(evento: React.FormEvent) {
    evento.preventDefault();
    const respuesta = await cuenta.registro(
      usuarioRegistro.trim(),
      contraseñaRegistro,
    );
    if (!respuesta.ok) {
      const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
      avisos.error(fallo?.codigo_error ?? "no se pudo crear la cuenta");
      return;
    }
    setContraseñaRegistro("");
    avisos.exito("Cuenta creada. Ya puedes entrar.");
  }

  return (
    <main className="cuenta-page">
      <header className="selector-header">
        <p>Tu cuenta</p>
        <h1>Entra con tu cuenta</h1>
        <p>
          Una sola cuenta para tus fiados y para tus negocios. Cada
          negocio tiene sus propias credenciales, y son suyas.
        </p>
      </header>

      <div className="auth-panel">
        <section aria-labelledby="entrar">
          <h2 id="entrar">Entrar</h2>
          <form className="cuenta-form" onSubmit={entrar}>
            <label htmlFor="cuenta-usuario">Tu nombre de usuario</label>
            <input
              id="cuenta-usuario"
              name="username"
              type="text"
              autoComplete="username"
              value={usuario}
              onChange={(e) => setUsuario(e.target.value)}
              required
            />
            <label htmlFor="cuenta-contraseña">Tu contraseña</label>
            <input
              id="cuenta-contraseña"
              name="password"
              type="password"
              autoComplete="current-password"
              value={contraseña}
              onChange={(e) => setContraseña(e.target.value)}
              required
            />
            <button type="submit">Entrar</button>
          </form>
        </section>

        <section aria-labelledby="crear-cuenta">
          <h2 id="crear-cuenta">Crear una cuenta</h2>
          <p>
            Eliges tu nombre de usuario y tu contraseña. La tienda no los
            conoce y no puede cambiarlos.
          </p>
          <form className="cuenta-form" onSubmit={registrar}>
            <label htmlFor="registro-usuario">Nombre de usuario</label>
            <input
              id="registro-usuario"
              name="username"
              type="text"
              autoComplete="username"
              value={usuarioRegistro}
              onChange={(e) => setUsuarioRegistro(e.target.value)}
              required
            />
            <label htmlFor="registro-contraseña">Contraseña</label>
            <input
              id="registro-contraseña"
              name="password"
              type="password"
              autoComplete="new-password"
              value={contraseñaRegistro}
              onChange={(e) => setContraseñaRegistro(e.target.value)}
              required
            />
            <button type="submit">Crear cuenta</button>
          </form>
        </section>
      </div>
    </main>
  );
}
