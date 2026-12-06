/**
 * `Negocio` - the panel of the business.
 *
 * **This is what a person sees when she enters a business.** The header
 * says who the shop is, and the four blocks below it are the shop's
 * four lists: the clients it trusts, its fiados, its staff and its
 * catalogue.
 *
 * **Each block shows five rows and a way to the rest.** The complete
 * list is a PAGE of its own - not a scroll of this one - because a list
 * of two hundred clients and a list of five are two different things.
 *
 * **The `dependiente` sees three blocks.** The block of the dependents
 * is not drawn for her: she does not administer the staff. And the
 * columns of the credit limit and of the available credit are not
 * drawn either: the limit is the owner's policy, and the API does not
 * even send it to her.
 */

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { cuerpo } from "../api/http";
import { Negocio as NegocioDatos, Panel, negocio as negocioApi } from "../api/negocio";
import { useAvisos } from "../components/Avisos";
import { CabeceraNegocio } from "../components/CabeceraNegocio";
import { dinero, fecha } from "../formato";
import { redirigirAlCuenta } from "../navegacion";

function Bloque({
  id,
  titulo,
  enlace,
  children,
}: {
  id: string;
  titulo: string;
  enlace: string;
  children: React.ReactNode;
}) {
  return (
    <section className="negocio-bloque" aria-labelledby={`bloque-${id}`}>
      <div className="negocio-bloque-cabecera">
        <h2 className="negocio-bloque-titulo" id={`bloque-${id}`}>
          {titulo}
        </h2>
        <Link className="negocio-bloque-enlace" to={enlace}>
          Ver todos
        </Link>
      </div>
      {children}
    </section>
  );
}

export function Negocio() {
  const avisos = useAvisos();
  const [panel, setPanel] = useState<Panel | null>(null);

  async function cargar() {
    try {
      const respuesta = await negocioApi.panel();
      if (!respuesta.ok) {
        /*
         * **A refusal that says there is no business scope opens the
         * account.** The scope lives in the session, and a page that
         * the API refuses is a page that lies: an empty screen and a
         * code that nobody can read. The door is the account - it lists
         * her businesses - and from there the account itself sends
         * her to the login if she has no session either.
         */
        if (redirigirAlCuenta(respuesta)) {
          return;
        }
        const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
        avisos.error(fallo?.codigo_error ?? "no se pudo leer el negocio");
        return;
      }
      setPanel(await cuerpo<Panel>(respuesta));
    } catch {
      avisos.error("no se pudo leer el negocio");
    }
  }

  useEffect(() => {
    void cargar();
  }, []);

  if (!panel) {
    return (
      <main className="dashboard-page negocio-page">
        <p role="status">Cargando...</p>
      </main>
    );
  }

  const negocio: NegocioDatos = panel.negocio;
  const esDueño = negocio.rol === "dueño";

  return (
    <main className="dashboard-page negocio-page">
      <CabeceraNegocio negocio={negocio} esDueño={esDueño} onCambio={() => void cargar()} />

      <div className="negocio-bloques">
        <Bloque id="clientes" titulo="Clientes de confianza" enlace="/app/negocio/clientes">
          <table className="negocio-tabla">
            <thead>
              <tr>
                <th scope="col">Nombres</th>
                <th scope="col">Apellidos</th>
                {esDueño ? <th scope="col">Fiado maximo</th> : null}
                {esDueño ? <th scope="col">Fiado disponible</th> : null}
                <th scope="col">Fiados del cliente</th>
              </tr>
            </thead>
            <tbody>
              {panel.clientes.map((cliente) => (
                <tr key={cliente.id}>
                  <td>{cliente.nombres || cliente.alias}</td>
                  <td>{cliente.apellidos}</td>
                  {esDueño ? (
                    <td>
                      {cliente.limite === null || cliente.limite === undefined
                        ? "Sin limite"
                        : dinero(cliente.limite)}
                    </td>
                  ) : null}
                  {esDueño ? <td>{dinero(cliente.disponible)}</td> : null}
                  <td>{cliente.fiados}</td>
                </tr>
              ))}
              {panel.clientes.length === 0 ? (
                <tr>
                  <td colSpan={esDueño ? 5 : 3}>Todavia no hay clientes.</td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </Bloque>

        <Bloque id="fiados" titulo="Fiados" enlace="/app/negocio/fiados">
          {/*
            **The questions that WAIT, and the way to answer them.**
            A proposal is not a debt - the charge exists only at the
            confirmation - so it is not a row of this table. But it is
            something the shop is waiting for, and the panel is where
            the person at the counter looks first: the count is here,
            and the manager has the list and the two actions.
          */}
          {(panel.propuestas ?? []).length > 0 ? (
            <p className="negocio-propuestas-aviso">
              {(panel.propuestas ?? []).length === 1
                ? "1 fiado espera la respuesta de la clienta."
                : `${(panel.propuestas ?? []).length} fiados esperan la respuesta de la clienta.`}{" "}
              <Link to="/app/negocio/fiados">Ver los pendientes</Link>
            </p>
          ) : null}
          <table className="negocio-tabla">
            <thead>
              <tr>
                <th scope="col">Cliente</th>
                <th scope="col">Monto total</th>
                <th scope="col">Productos</th>
                <th scope="col">Fecha de fiado</th>
                <th scope="col">Fecha de pago</th>
                <th scope="col">Estado</th>
              </tr>
            </thead>
            <tbody>
              {panel.fiados.map((fiado) => (
                <tr key={fiado.id}>
                  <td>{fiado.cliente}</td>
                  <td>{dinero(fiado.total)}</td>
                  <td>{fiado.productos.join(", ")}</td>
                  <td>{fecha(fiado.fecha_fiado)}</td>
                  <td>{fecha(fiado.fecha_pago)}</td>
                  <td>{fiado.estado}</td>
                </tr>
              ))}
              {panel.fiados.length === 0 ? (
                <tr>
                  <td colSpan={6}>Todavia no hay fiados.</td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </Bloque>

        {esDueño ? (
          <Bloque
            id="dependientes"
            titulo="Dependientes"
            enlace="/app/negocio/dependientes"
          >
            <table className="negocio-tabla">
              <thead>
                <tr>
                  <th scope="col">Nombres</th>
                  <th scope="col">Apellidos</th>
                  <th scope="col">Horario</th>
                </tr>
              </thead>
              <tbody>
                {panel.dependientes.map((dependiente) => (
                  <tr key={dependiente.id}>
                    <td>{dependiente.nombres}</td>
                    <td>{dependiente.apellidos}</td>
                    <td>{dependiente.horario || "-"}</td>
                  </tr>
                ))}
                {panel.dependientes.length === 0 ? (
                  <tr>
                    <td colSpan={3}>Todavia no hay dependientes.</td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </Bloque>
        ) : null}

        <Bloque id="productos" titulo="Productos" enlace="/app/negocio/productos">
          <table className="negocio-tabla">
            <thead>
              <tr>
                <th scope="col">Nombre</th>
                <th scope="col">Precio</th>
                <th scope="col">Unidad</th>
              </tr>
            </thead>
            <tbody>
              {panel.productos.map((producto) => (
                <tr key={producto.id}>
                  <td>{producto.nombre}</td>
                  <td>{dinero(producto.precio)}</td>
                  <td>{producto.unidad}</td>
                </tr>
              ))}
              {panel.productos.length === 0 ? (
                <tr>
                  <td colSpan={3}>Todavia no hay productos.</td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </Bloque>
      </div>
    </main>
  );
}
