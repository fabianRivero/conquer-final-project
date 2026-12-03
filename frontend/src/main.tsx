/**
 * The mount.
 *
 * One bundle, one origin, three routes. The application takes over the
 * `root` element of `index.html` and nothing else.
 *
 * **The client page does not poll.** The board polls `/api/v1/posicion/`
 * every 20 seconds, and the poll doubles as the keep-alive (ADR-10); the
 * client's page does not, because a poll would multiply the credential's
 * exposure for no benefit.
 */

import React from "react";
import ReactDOM from "react-dom/client";
import { RouterProvider } from "react-router-dom";

import { crearRouter } from "./router";
import { ProveedorAvisos } from "./components/Avisos";
import "./styles/index.scss";

const contenedor = document.getElementById("root");

if (!contenedor) {
  throw new Error("El mount point #root no existe en el documento.");
}

ReactDOM.createRoot(contenedor).render(
  <React.StrictMode>
    {/**
     * The notices wrap EVERYTHING, so every surface of the application
     * can raise one: a notice that needed a provider of its own would
     * be a notice that some surfaces do not have.
     */}
    <ProveedorAvisos>
      <RouterProvider router={crearRouter()} />
    </ProveedorAvisos>
  </React.StrictMode>,
);
