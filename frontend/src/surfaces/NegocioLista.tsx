/**
 * `NegocioLista` - the managers of the business, one page each.
 *
 * **The complete list is a PAGE of its own**, and not a scroll of the
 * panel: a list of five and a list of two hundred are two different
 * things, and the panel's blocks are the five that a person reads at a
 * glance.
 *
 * **The `dependiente` reads and does not write.** She sees the clients
 * and she may add a new fiado to one of them - and that is all. The
 * three actions of the owner (create, edit and remove) are not drawn
 * for her, and the API refuses them besides.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { cuerpo } from "../api/http";
import {
  ClienteDelNegocio,
  FiadoDelNegocio,
  Panel,
  ProductoDelNegocio,
  negocio as negocioApi,
} from "../api/negocio";
import { personal as personalApi, Miembro } from "../api/personal";
import { PropuestaPendiente, staff } from "../api/staff";
import { useAvisos } from "../components/Avisos";
import { CabeceraNegocio } from "../components/CabeceraNegocio";
import {
  BarraFiltros,
  BuscadorLista,
  EstadoFiltro,
  FechasFiltro,
  PaginacionLista,
  RangoFiltro,
  useFiltros,
} from "../components/FiltrosLista";
import { Modal } from "../components/Modal";
import { dinero, fecha, totalDeLinea, totalDeLineas } from "../formato";
import {
  coincide,
  enRango,
  enRangoDeFechas,
  hayFiltros,
  paginar,
} from "../filtros";
import { MOSTRADOR, redirigirAlCuenta } from "../navegacion";

export function NegocioLista() {
  const ubicacion = useLocation();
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
        <VolverAlNegocio />
        <p role="status">Cargando...</p>
      </main>
    );
  }

  const esDueño = panel.negocio.rol === "dueño";
  /**
   * **The route WITHOUT its final slash.**
   *
   * The server mounts the managers WITH a final slash
   * (`/app/negocio/clientes/`) and the router declares them without it,
   * so a manager opened by its OWN address arrives with the slash - and
   * a manager that is not drawn is a manager that is not there.
   */
  const ruta = ubicacion.pathname.replace(/\/+$/, "");

  return (
    <main className="dashboard-page negocio-page">
      <VolverAlNegocio />

      <CabeceraNegocio
        negocio={panel.negocio}
        esDueño={esDueño}
        onCambio={() => void cargar()}
      />

      {ruta.endsWith("/clientes") ? <GestorClientes esDueño={esDueño} /> : null}
      {ruta.endsWith("/fiados") ? <GestorFiados /> : null}
      {ruta.endsWith("/productos") ? <GestorProductos esDueño={esDueño} /> : null}
      {ruta.endsWith("/dependientes") ? <GestorDependientes /> : null}
    </main>
  );
}

/**
 * **The way back to the panel of the business.**
 *
 * The menu of the header reaches the OTHER managers, but not the panel
 * they came from: a person reading the list of the clients had no door
 * back to the board of her shop.
 */
function VolverAlNegocio() {
  return (
    <p className="negocio-enlace">
      <Link to="/app/negocio">← Volver al negocio</Link>
    </p>
  );
}

// ---------------------------------------------------------------------------
// The clients
// ---------------------------------------------------------------------------

/**
 * **The filters of the clients, as they are before anybody touches them.**
 *
 * They are a CONSTANT and not a literal written in the component: the
 * state of the filters and the way back to zero have to be the same
 * thing, and two literals are two things that can drift apart.
 */
const FILTROS_CLIENTES = {
  busqueda: "",
  disponibleMinimo: "",
  disponibleMaximo: "",
  pendienteMinimo: "",
  pendienteMaximo: "",
  estado: "",
};

/** **The states of a client's link.** The four the domain admits. */
const ESTADOS_CLIENTE = [
  { valor: "aceptado", etiqueta: "Aceptado" },
  { valor: "pendiente", etiqueta: "Pendiente" },
  { valor: "rechazado", etiqueta: "Rechazado" },
  { valor: "eliminado", etiqueta: "Eliminado" },
];

function GestorClientes({ esDueño }: { esDueño: boolean }) {
  const avisos = useAvisos();
  const [clientes, setClientes] = useState<ClienteDelNegocio[]>([]);
  const [registrando, setRegistrando] = useState(false);
  const [editando, setEditando] = useState<ClienteDelNegocio | null>(null);
  const [quitando, setQuitando] = useState<ClienteDelNegocio | null>(null);
  const [fiadoPara, setFiadoPara] = useState<ClienteDelNegocio | null>(null);
  const { filtros, cambiar, limpiar, irA } = useFiltros(FILTROS_CLIENTES);

  async function cargar() {
    try {
      const respuesta = await negocioApi.clientes();
      if (!respuesta.ok) {
        avisos.error("no se pudo leer la lista de clientes");
        return;
      }
      setClientes(await cuerpo<ClienteDelNegocio[]>(respuesta));
    } catch {
      avisos.error("no se pudo leer la lista de clientes");
    }
  }

  useEffect(() => {
    void cargar();
  }, []);

  /**
   * **The rows of the list, once the finder and the filters have spoken.**
   *
   * **The search reads the name, the surname and the alias TOGETHER**,
   * and every word of it has to be in the row: "Ana Ruiz" finds the
   * client whose name is Ana and whose surname is Ruiz, and it also
   * finds the one the shop calls Ana Ruiz.
   */
  const filtradas = useMemo(
    () =>
      clientes.filter((cliente) => {
        if (
          !coincide(filtros.busqueda, [
            cliente.nombres,
            cliente.apellidos,
            cliente.alias,
          ])
        ) {
          return false;
        }
        /**
         * **The available credit is the OWNER's policy.** The limit is
         * not the `dependiente`'s, and the available credit is the
         * limit read another way - so she does not even receive the
         * figure, and the filter of it is not drawn for her.
         */
        if (
          esDueño &&
          !enRango(
            cliente.disponible,
            filtros.disponibleMinimo,
            filtros.disponibleMaximo,
          )
        ) {
          return false;
        }
        if (
          !enRango(
            cliente.pendiente,
            filtros.pendienteMinimo,
            filtros.pendienteMaximo,
          )
        ) {
          return false;
        }
        return filtros.estado === "" || cliente.estado === filtros.estado;
      }),
    [clientes, filtros, esDueño],
  );

  /** **The page of fifteen that the person is reading.** */
  const { filas, pagina, paginas, total } = paginar(filtradas, filtros.pagina);

  async function quitar(cliente: ClienteDelNegocio) {
    try {
      const respuesta = await negocioApi.eliminarCliente(cliente.id);
      if (!respuesta.ok) {
        const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
        avisos.error(fallo?.codigo_error ?? "no se pudo quitar la clienta");
        setQuitando(null);
        return;
      }
      const datos = await cuerpo<{ permanece?: boolean; pendiente?: string }>(
        respuesta,
      );
      // **She stays on the list while she owes something.**
      if (datos.permanece) {
        avisos.info(
          `La clienta sigue en la lista: debe ${datos.pendiente ?? "0.00"}`,
        );
      } else {
        avisos.exito("La clienta se ha quitado del negocio");
      }
      setQuitando(null);
      await cargar();
    } catch {
      avisos.error("no se pudo quitar la clienta");
    }
  }

  return (
    <section className="negocio-gestor" aria-labelledby="gestor-clientes">
      <div className="negocio-gestor-cabecera">
        <h2 id="gestor-clientes">Clientes</h2>
        {esDueño ? (
          <button
            type="button"
            className="action-primary"
            onClick={() => setRegistrando(true)}
          >
            Registrar cliente
          </button>
        ) : null}
      </div>

      <BarraFiltros activo={hayFiltros(filtros)} onLimpiar={limpiar}>
        <BuscadorLista
          id="clientes-busqueda"
          etiqueta="Buscar clienta"
          marcador="Nombre, apellido o alias..."
          valor={filtros.busqueda}
          onCambio={(valor) => cambiar("busqueda", valor)}
        />
        {esDueño ? (
          <RangoFiltro
            id="clientes-disponible"
            etiqueta="Fiado disponible"
            minimo={filtros.disponibleMinimo}
            maximo={filtros.disponibleMaximo}
            onCambio={(campo, valor) =>
              cambiar(
                campo === "minimo" ? "disponibleMinimo" : "disponibleMaximo",
                valor,
              )
            }
          />
        ) : null}
        <RangoFiltro
          id="clientes-pendiente"
          etiqueta="Fiado pendiente"
          minimo={filtros.pendienteMinimo}
          maximo={filtros.pendienteMaximo}
          onCambio={(campo, valor) =>
            cambiar(
              campo === "minimo" ? "pendienteMinimo" : "pendienteMaximo",
              valor,
            )
          }
        />
        <EstadoFiltro
          id="clientes-estado"
          etiqueta="Estado"
          valor={filtros.estado}
          opciones={ESTADOS_CLIENTE}
          onCambio={(valor) => cambiar("estado", valor)}
        />
      </BarraFiltros>

      <table className="negocio-tabla">
        <thead>
          <tr>
            <th scope="col">Nombres</th>
            <th scope="col">Apellidos</th>
            <th scope="col">Alias</th>
            {esDueño ? <th scope="col">Fiado maximo</th> : null}
            {esDueño ? <th scope="col">Fiado disponible</th> : null}
            <th scope="col">Fiado pendiente</th>
            <th scope="col">Fiados</th>
            <th scope="col">Estado</th>
            <th scope="col">Acciones</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((cliente) => (
            <tr key={cliente.id} className={cliente.estado === "eliminado" ? "fila-eliminada" : ""}>
              <td>{cliente.nombres}</td>
              <td>{cliente.apellidos}</td>
              <td>{cliente.alias}</td>
              {esDueño ? (
                <td>
                  {cliente.limite === null || cliente.limite === undefined
                    ? "Sin limite"
                    : dinero(cliente.limite)}
                </td>
              ) : null}
              {esDueño ? <td>{dinero(cliente.disponible)}</td> : null}
              <td>{dinero(cliente.pendiente)}</td>
              <td>{cliente.fiados}</td>
              <td>{cliente.estado}</td>
              <td className="negocio-acciones">
                {/*
                  **The new credit is for the clients the shop TRUSTS,
                  and only for them.**

                  A client who was removed keeps her debts and her place
                  in the list (S6), and she does NOT get fiados nuevos:
                  "quitar" takes the confidence away, and the domain
                  says it with a scoped 404 - `cliente_de_la_tienda`
                  only finds a client whose link is `aceptado`. So the
                  list does not offer what the book refuses.
                */}
                {cliente.estado === "aceptado" ? (
                  <button
                    type="button"
                    className="action-secondary"
                    onClick={() => setFiadoPara(cliente)}
                  >
                    Nuevo fiado
                  </button>
                ) : null}
                {esDueño ? (
                  <>
                    <button
                      type="button"
                      className="action-secondary"
                      onClick={() => setEditando(cliente)}
                    >
                      Editar
                    </button>
                    <button
                      type="button"
                      className="action-secondary"
                      onClick={() => setQuitando(cliente)}
                    >
                      Quitar
                    </button>
                  </>
                ) : null}
              </td>
            </tr>
          ))}
          {filas.length === 0 ? (
            <tr>
              <td colSpan={esDueño ? 9 : 7}>
                {hayFiltros(filtros)
                  ? "Ningun cliente coincide con la busqueda."
                  : "Todavia no hay clientes."}
              </td>
            </tr>
          ) : null}
        </tbody>
      </table>

      <PaginacionLista
        pagina={pagina}
        paginas={paginas}
        total={total}
        onCambia={irA}
      />

      {esDueño ? (
        <RegistrarCliente
          abierto={registrando}
          onCerrar={() => setRegistrando(false)}
          onGuardado={async () => {
            setRegistrando(false);
            await cargar();
          }}
        />
      ) : null}

      {editando ? (
        <EditarCliente
          cliente={editando}
          onCerrar={() => setEditando(null)}
          onGuardado={async () => {
            setEditando(null);
            await cargar();
          }}
        />
      ) : null}

      <Modal
        abierto={quitando !== null}
        titulo="Quitar a la clienta"
        descripcion="Se le quitan los fiados futuros. Lo que ya debe sigue debiendolo."
        ancho="estrecho"
        onCerrar={() => setQuitando(null)}
        pie={
          <>
            <button
              type="button"
              className="action-secondary"
              onClick={() => setQuitando(null)}
            >
              No
            </button>
            <button
              type="button"
              className="action-primary"
              onClick={() => {
                if (quitando) {
                  void quitar(quitando);
                }
              }}
            >
              Si
            </button>
          </>
        }
      >
        <p>
          Quitar a {quitando ? quitando.alias : ""}. Si debe algo, seguira en la
          lista hasta que lo pague.
        </p>
      </Modal>

      {fiadoPara ? (
        <NuevoFiado
          cliente={fiadoPara}
          onCerrar={() => setFiadoPara(null)}
          onGuardado={async () => {
            setFiadoPara(null);
            await cargar();
          }}
        />
      ) : null}
    </section>
  );
}

function RegistrarCliente({
  abierto,
  onCerrar,
  onGuardado,
}: {
  abierto: boolean;
  onCerrar: () => void;
  onGuardado: () => Promise<void>;
}) {
  const avisos = useAvisos();
  const [usuario, setUsuario] = useState("");
  const [telefono, setTelefono] = useState("");
  const [limite, setLimite] = useState("");
  const [ocupado, setOcupado] = useState(false);

  async function enviar(evento: React.FormEvent) {
    evento.preventDefault();
    setOcupado(true);
    try {
      const respuesta = await negocioApi.crearCliente({
        usuario: usuario.trim(),
        telefono: telefono.trim(),
        limite: limite.trim() === "" ? null : limite.trim(),
      });
      if (!respuesta.ok) {
        /**
         * **The refusal is said in the words of a person.**
         *
         * The server answers a refusal with its CODE and with the
         * `detail` - the fixed human message of that code. The code is
         * for the application and the detail is for the reader: so the
         * notice says the detail, and falls back to the code when
         * there is none.
         */
        const fallo = await cuerpo<{ codigo_error?: string; detail?: string }>(
          respuesta,
        );
        avisos.error(
          fallo?.detail ?? fallo?.codigo_error ?? "no se pudo registrar la clienta",
        );
        return;
      }
      avisos.exito("Se le ha pedido a la clienta que sea cliente del negocio");
      setUsuario("");
      setTelefono("");
      setLimite("");
      await onGuardado();
    } catch {
      avisos.error("no se pudo registrar la clienta");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <Modal
      abierto={abierto}
      titulo="Registrar cliente"
      descripcion="La clienta tiene que tener una cuenta: le escribiras y aceptara la solicitud desde su cuenta."
      onCerrar={onCerrar}
      pie={
        <>
          <button type="button" className="action-secondary" onClick={onCerrar}>
            Cancelar
          </button>
          <button
            type="submit"
            form="registrar-cliente"
            className="action-primary"
            disabled={ocupado}
          >
            Registrar
          </button>
        </>
      }
    >
      <form id="registrar-cliente" onSubmit={enviar}>
        <label htmlFor="registrar-usuario">Usuario de la clienta</label>
        <input
          id="registrar-usuario"
          type="text"
          autoComplete="off"
          value={usuario}
          onChange={(evento) => setUsuario(evento.target.value)}
          required
        />
        <label htmlFor="registrar-telefono">Telefono</label>
        <input
          id="registrar-telefono"
          type="text"
          value={telefono}
          onChange={(evento) => setTelefono(evento.target.value)}
        />
        <label htmlFor="registrar-limite">Fiado maximo</label>
        <input
          id="registrar-limite"
          type="text"
          inputMode="decimal"
          value={limite}
          onChange={(evento) => setLimite(evento.target.value)}
        />
      </form>
    </Modal>
  );
}

function EditarCliente({
  cliente,
  onCerrar,
  onGuardado,
}: {
  cliente: ClienteDelNegocio;
  onCerrar: () => void;
  onGuardado: () => Promise<void>;
}) {
  const avisos = useAvisos();
  const [telefono, setTelefono] = useState(cliente.telefono ?? "");
  const [limite, setLimite] = useState(cliente.limite ?? "");
  const [ocupado, setOcupado] = useState(false);

  async function enviar(evento: React.FormEvent) {
    evento.preventDefault();
    setOcupado(true);
    try {
      const respuesta = await negocioApi.editarCliente(cliente.id, {
        telefono: telefono.trim(),
        limite: limite.trim() === "" ? null : limite.trim(),
      });
      if (!respuesta.ok) {
        const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
        avisos.error(fallo?.codigo_error ?? "no se pudo editar la clienta");
        return;
      }
      avisos.exito("Clienta actualizada");
      await onGuardado();
    } catch {
      avisos.error("no se pudo editar la clienta");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <Modal
      abierto
      titulo={`Editar a ${cliente.alias}`}
      descripcion="El alias es el nombre con el que la conoce la tienda y no se cambia aqui."
      onCerrar={onCerrar}
      pie={
        <>
          <button type="button" className="action-secondary" onClick={onCerrar}>
            Cancelar
          </button>
          <button
            type="submit"
            form="editar-cliente"
            className="action-primary"
            disabled={ocupado}
          >
            Guardar
          </button>
        </>
      }
    >
      <form id="editar-cliente" onSubmit={enviar}>
        <label htmlFor="editar-telefono">Telefono</label>
        <input
          id="editar-telefono"
          type="text"
          value={telefono}
          onChange={(evento) => setTelefono(evento.target.value)}
        />
        <label htmlFor="editar-limite">Fiado maximo</label>
        <input
          id="editar-limite"
          type="text"
          inputMode="decimal"
          value={limite}
          onChange={(evento) => setLimite(evento.target.value)}
        />
      </form>
    </Modal>
  );
}

/**
 * **The two views of the modal of a fiado.**
 *
 * The editing view is where the products are chosen, and the summary
 * view is where the fiado is READ BACK before it is written. They are
 * two views of ONE modal and not two screens: the person is deciding
 * about one fiado.
 */
type VistaFiado = "edicion" | "resumen";

/**
 * **One line of a fiado: a product and how many of it.**
 *
 * **The line has an id of its own** and not the product's: two lines
 * may name the same product - two kilos of the same bread - and they
 * are two lines.
 */
interface LineaFiado {
  /** The line's own key. */
  id: number;
  /** The product's id. */
  producto_id: number;
  /** How many of it, as the person wrote it. */
  cantidad: string;
}

function NuevoFiado({
  cliente,
  onCerrar,
  onGuardado,
}: {
  cliente: ClienteDelNegocio;
  onCerrar: () => void;
  onGuardado: () => Promise<void>;
}) {
  const avisos = useAvisos();
  const [productos, setProductos] = useState<ProductoDelNegocio[]>([]);
  const [lineas, setLineas] = useState<LineaFiado[]>([]);
  const [vista, setVista] = useState<VistaFiado>("edicion");
  const [ocupado, setOcupado] = useState(false);
  const siguienteLinea = useRef(1);

  useEffect(() => {
    async function cargar() {
      try {
        const respuesta = await negocioApi.productos();
        if (!respuesta.ok) {
          avisos.error("no se pudo leer el catalogo");
          return;
        }
        const catalogo = await cuerpo<ProductoDelNegocio[]>(respuesta);
        const activos = catalogo.filter((producto) => producto.activo);
        setProductos(activos);
        // **The fiado starts with ONE line**, with the first product of
        // the catalogue and a unit of it.
        setLineas([
          {
            id: siguienteLinea.current++,
            producto_id: activos[0]?.id ?? 0,
            cantidad: "1",
          },
        ]);
      } catch {
        avisos.error("no se pudo leer el catalogo");
      }
    }
    void cargar();
  }, [avisos]);

  /** The product of a line, while it is still in the catalogue. */
  function productoDe(linea: LineaFiado): ProductoDelNegocio | undefined {
    return productos.find((producto) => producto.id === linea.producto_id);
  }

  /** **A line is added**, with the first product of the catalogue. */
  function agregarLinea() {
    const primero = productos[0];
    setLineas((previas) => [
      ...previas,
      {
        id: siguienteLinea.current++,
        producto_id: primero?.id ?? 0,
        cantidad: "1",
      },
    ]);
  }

  /** **A line is taken out.** */
  function quitarLinea(id: number) {
    setLineas((previas) => previas.filter((linea) => linea.id !== id));
  }

  function cambiarProducto(id: number, productoId: string) {
    setLineas((previas) =>
      previas.map((linea) =>
        linea.id === id ? { ...linea, producto_id: Number(productoId) } : linea,
      ),
    );
  }

  function cambiarCantidad(id: number, cantidad: string) {
    setLineas((previas) =>
      previas.map((linea) => (linea.id === id ? { ...linea, cantidad } : linea)),
    );
  }

  /**
   * **How the fiado comes out**: every line with its total, and the
   * total of the fiado.
   *
   * **The figures are the ones the book will hold**: the total of a
   * line is `round(cantidad x precio, 2)` and the total of the fiado is
   * the sum of those - the server's own arithmetic, done with integers
   * (`formato.ts`).
   */
  const resumen = useMemo(() => {
    const filas = lineas.map((linea) => {
      const producto = productoDe(linea);
      return {
        linea,
        producto,
        total:
          producto === undefined
            ? null
            : totalDeLinea(linea.cantidad, producto.precio),
      };
    });
    return {
      filas,
      total: totalDeLineas(
        lineas.map((linea) => ({
          cantidad: linea.cantidad,
          precio: productoDe(linea)?.precio ?? "",
        })),
      ),
    };
  }, [lineas, productos]);

  /**
   * **"Guardar" opens the summary and writes NOTHING.**
   *
   * A charge is born at the CONFIRMATION of a proposal (ADR-19), and
   * the summary is the figure the person is asked to confirm: so the
   * draft is read back first and the write happens after. A "Guardar"
   * that wrote would be the shop writing the debt on its own, and the
   * client would find it already owed.
   */
  function prepararResumen(evento: React.FormEvent) {
    evento.preventDefault();

    if (lineas.length === 0) {
      avisos.error("Agrega al menos un producto al fiado");
      return;
    }
    for (const linea of lineas) {
      const producto = productoDe(linea);
      if (producto === undefined) {
        avisos.error("Elige un producto del catalogo");
        return;
      }
      if (totalDeLinea(linea.cantidad, producto.precio) === null) {
        avisos.error(
          "La cantidad de cada producto tiene que ser un numero mayor que cero",
        );
        return;
      }
    }
    setVista("resumen");
  }

  /**
   * **Going back to the editing keeps the products.**
   *
   * The fiado is not written yet, so the lines that were chosen are
   * still there: a person who reads the summary and changes her mind
   * comes back to the lines she had, and not to an empty form.
   */
  function volverAEditar() {
    setVista("edicion");
  }

  /**
   * **A cancelled fiado leaves NOTHING behind.**
   *
   * The lines are emptied and the view goes back to the beginning, so
   * not even React keeps a trace of the products that were chosen for a
   * fiado that was not made.
   */
  function cancelar() {
    setLineas([]);
    setVista("edicion");
    onCerrar();
  }

  /**
   * **The proposal is prepared, and the CLIENT confirms it.**
   *
   * The shop asks; she answers. The charge is born at HER confirmation
   * and not before: a charge the shop wrote alone is a debt she never
   * saw, and the whole project turns on the other way round.
   *
   * So this flow prepares the proposal and leaves it `pendiente`, and
   * the client answers it from her own account - with the lines in
   * front of her, because the answer is about them.
   */
  async function proponer() {
    setOcupado(true);
    try {
      const preparada = await staff.prepararPropuesta({
        cliente_id: cliente.id,
        lineas: lineas.map((linea) => ({
          producto_id: linea.producto_id,
          cantidad: linea.cantidad.trim(),
        })),
      });
      if (!preparada.ok) {
        /**
         * **A 404 is the domain saying that the client is not there.**
         *
         * A client who is not a TRUSTED client of this shop is NOT
         * FOUND by the proposal route - and the same is the answer for
         * a client of another shop, so it says nothing about anybody
         * else. The usual reason here is that the owner removed her
         * while the modal was open.
         */
        if (preparada.status === 404) {
          avisos.error(
            "Esta clienta ya no es de confianza: no se le puede anotar un fiado nuevo",
          );
          return;
        }
        const fallo = await cuerpo<{ codigo_error?: string }>(preparada);
        avisos.error(fallo?.codigo_error ?? "no se pudo preparar el fiado");
        return;
      }
      /*
       * **The notice says what actually happened.** Nothing is a debt
       * yet: the figure waits for the client's answer, and the shop
       * knows it. A notice that said "fiado registrado" would be a lie
       * the client would contradict from her own account.
       */
      avisos.exito("Fiado propuesto. La clienta lo confirma en su cuenta.");
      await onGuardado();
    } catch {
      avisos.error("no se pudo registrar el fiado");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <Modal
      abierto
      titulo={
        vista === "edicion"
          ? `Nuevo fiado para ${cliente.alias}`
          : `Fiado de ${cliente.alias}`
      }
      descripcion={
        vista === "edicion"
          ? "Agrega los productos del fiado y la cantidad de cada uno."
          : "Asi queda el fiado. La clienta lo confirma en su cuenta."
      }
      ancho="ancho"
      onCerrar={cancelar}
      pie={
        vista === "edicion" ? (
          <>
            <button type="button" className="action-secondary" onClick={cancelar}>
              Cancelar
            </button>
            <button
              type="submit"
              form="nuevo-fiado"
              className="action-primary"
              disabled={ocupado || lineas.length === 0}
            >
              Guardar
            </button>
          </>
        ) : (
          <>
            <button
              type="button"
              className="action-secondary"
              onClick={volverAEditar}
            >
              Volver a editar
            </button>
            <button
              type="button"
              className="action-primary"
              disabled={ocupado}
              onClick={() => {
                void proponer();
              }}
            >
              Proponer a la clienta
            </button>
          </>
        )
      }
    >
      {vista === "edicion" ? (
        <form id="nuevo-fiado" onSubmit={prepararResumen}>
          {lineas.map((linea) => {
            const producto = productoDe(linea);
            return (
              <div className="fiado-linea" key={linea.id}>
                <div className="fiado-linea-campo">
                  <label htmlFor={`fiado-producto-${linea.id}`}>Producto</label>
                  <select
                    id={`fiado-producto-${linea.id}`}
                    value={linea.producto_id}
                    onChange={(evento) =>
                      cambiarProducto(linea.id, evento.target.value)
                    }
                    required
                  >
                    {productos.map((opcion) => (
                      <option key={opcion.id} value={opcion.id}>
                        {opcion.nombre} - {dinero(opcion.precio)}{" "}
                        {opcion.unidad}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="fiado-linea-campo">
                  <label htmlFor={`fiado-cantidad-${linea.id}`}>Cantidad</label>
                  <input
                    id={`fiado-cantidad-${linea.id}`}
                    type="text"
                    inputMode="decimal"
                    value={linea.cantidad}
                    onChange={(evento) =>
                      cambiarCantidad(linea.id, evento.target.value)
                    }
                    required
                  />
                </div>
                <button
                  type="button"
                  className="action-secondary fiado-linea-quitar"
                  onClick={() => quitarLinea(linea.id)}
                  aria-label={
                    producto ? `Quitar ${producto.nombre}` : "Quitar la linea"
                  }
                >
                  Quitar
                </button>
              </div>
            );
          })}
          <button
            type="button"
            className="action-secondary fiado-agregar"
            onClick={agregarLinea}
          >
            + Agregar producto
          </button>
        </form>
      ) : (
        <div className="fiado-resumen">
          <table className="negocio-tabla">
            <thead>
              <tr>
                <th scope="col">Producto</th>
                <th scope="col">Cantidad</th>
                <th scope="col">Precio</th>
                <th scope="col">Total</th>
              </tr>
            </thead>
            <tbody>
              {resumen.filas.map(({ linea, producto, total }) => (
                <tr key={linea.id}>
                  <td>{producto?.nombre ?? "-"}</td>
                  <td>{linea.cantidad}</td>
                  <td>{dinero(producto?.precio)}</td>
                  <td>{dinero(total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="fiado-resumen-total">
            <span>Total del fiado</span>
            <strong>{dinero(resumen.total)}</strong>
          </p>
        </div>
      )}
    </Modal>
  );
}

// ---------------------------------------------------------------------------
// The fiados
// ---------------------------------------------------------------------------

/**
 * **The filters of the fiados, as they are before anybody touches them.**
 */
const FILTROS_FIADOS = {
  busqueda: "",
  saldoMinimo: "",
  saldoMaximo: "",
  fiadoDesde: "",
  fiadoHasta: "",
  pagoDesde: "",
  pagoHasta: "",
  estado: "",
};

/** **The three states a charge can be in.** They are derived on read. */
const ESTADOS_FIADO = [
  { valor: "pendiente", etiqueta: "Pendiente" },
  { valor: "parcial", etiqueta: "Parcial" },
  { valor: "pagado", etiqueta: "Pagado" },
];

function GestorFiados() {
  const avisos = useAvisos();
  const [fiados, setFiados] = useState<FiadoDelNegocio[]>([]);
  /**
   * **The questions that WAIT.**
   *
   * A proposal is not a debt - the charge exists only at the
   * confirmation - so it is not in the list of fiados. But it is a
   * question the shop is waiting for, and a question nobody can see is
   * a question nobody answers.
   */
  const [propuestas, setPropuestas] = useState<PropuestaPendiente[]>([]);
  const { filtros, cambiar, limpiar, irA } = useFiltros(FILTROS_FIADOS);

  const cargar = useCallback(async () => {
    try {
      const respuesta = await negocioApi.fiados();
      if (!respuesta.ok) {
        avisos.error("no se pudo leer la lista de fiados");
        return;
      }
      setFiados(await cuerpo<FiadoDelNegocio[]>(respuesta));

      const delAlta = await staff.propuestasPendientes();
      if (delAlta.ok) {
        setPropuestas(await cuerpo<PropuestaPendiente[]>(delAlta) ?? []);
      }
    } catch {
      avisos.error("no se pudo leer la lista de fiados");
    }
  }, [avisos]);

  useEffect(() => {
    void cargar();
  }, [cargar]);

  /**
   * **The shop takes the question back.**
   *
   * The cancellation is the SHOP's: the client declines, the shop
   * records it, and nothing is written but the instant (CC-04). And it
   * is the owner's of any proposal and the dependent's of its own.
   */
  async function cancelar(propuestaId: number) {
    const respuesta = await staff.cancelarPropuesta(propuestaId);
    if (!respuesta.ok) {
      const fallo = await cuerpo<{ codigo_error?: string; detail?: string }>(
        respuesta,
      );
      avisos.error(
        fallo?.detail ?? fallo?.codigo_error ?? "no se pudo cancelar la propuesta",
      );
      return;
    }
    avisos.exito("Propuesta cancelada. No hay deuda.");
    await cargar();
  }

  /**
   * **The rows of the list, once the finder and the filters have spoken.**
   *
   * **The search is by the CLIENT.** A debt belongs to a person, and the
   * person is what the person at the counter is looking for.
   */
  const filtradas = useMemo(
    () =>
      fiados.filter((fiado) => {
        if (!coincide(filtros.busqueda, [fiado.cliente])) {
          return false;
        }
        if (!enRango(fiado.saldo, filtros.saldoMinimo, filtros.saldoMaximo)) {
          return false;
        }
        if (
          !enRangoDeFechas(
            fiado.fecha_fiado,
            filtros.fiadoDesde,
            filtros.fiadoHasta,
          )
        ) {
          return false;
        }
        /**
         * **A fiado that was never paid has no payment date**, and it
         * does not show up among the fiados paid in October.
         */
        if (
          !enRangoDeFechas(fiado.fecha_pago, filtros.pagoDesde, filtros.pagoHasta)
        ) {
          return false;
        }
        return filtros.estado === "" || fiado.estado === filtros.estado;
      }),
    [fiados, filtros],
  );

  /** **The page of fifteen that the person is reading.** */
  const { filas, pagina, paginas, total } = paginar(filtradas, filtros.pagina);

  return (
    <section className="negocio-gestor" aria-labelledby="gestor-fiados">
      <h2 id="gestor-fiados">Fiados</h2>

      {/*
        **The questions that WAIT, and the two answers the shop has.**

        A proposal is not a debt - the charge exists only at the
        confirmation - so it does not belong to the list of fiados. But
        it is a question the shop is waiting for, and the shop has two
        ways to answer it: **open it at the counter**, where the client
        reads the figure and answers it there, or **take it back** and
        cancel it.

        **And the list of the charges below is not disturbed by them.**
        Two different things with two different states: a charge that
        was confirmed and a question that was asked.
      */}
      {propuestas.length > 0 ? (
        <section
          className="negocio-propuestas"
          aria-labelledby="propuestas-pendientes"
        >
          <h3 id="propuestas-pendientes">Esperando tu respuesta</h3>
          <table className="negocio-tabla">
            <thead>
              <tr>
                <th scope="col">Cliente</th>
                <th scope="col">Monto total</th>
                <th scope="col">Productos</th>
                <th scope="col">Fecha</th>
                <th scope="col">Acciones</th>
              </tr>
            </thead>
            <tbody>
              {propuestas.map((propuesta) => (
                <tr key={propuesta.id}>
                  <td>{propuesta.cliente}</td>
                  <td>{dinero(propuesta.total)}</td>
                  <td>{propuesta.productos.join(", ")}</td>
                  <td>{fecha(propuesta.fecha)}</td>
                  <td>
                    {/*
                      **The counter's screen of this proposal.** It is
                      the door that existed and that nothing opened: the
                      client reads the figure there and answers it.
                    */}
                    <Link to={MOSTRADOR(propuesta.id)}>
                      Abrir en el mostrador
                    </Link>
                    <button
                      type="button"
                      onClick={() => {
                        void cancelar(propuesta.id);
                      }}
                    >
                      Cancelar
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}

      <BarraFiltros activo={hayFiltros(filtros)} onLimpiar={limpiar}>
        <BuscadorLista
          id="fiados-busqueda"
          etiqueta="Buscar por clienta"
          marcador="Alias de la clienta..."
          valor={filtros.busqueda}
          onCambio={(valor) => cambiar("busqueda", valor)}
        />
        <RangoFiltro
          id="fiados-saldo"
          etiqueta="Saldo"
          minimo={filtros.saldoMinimo}
          maximo={filtros.saldoMaximo}
          onCambio={(campo, valor) =>
            cambiar(
              campo === "minimo" ? "saldoMinimo" : "saldoMaximo",
              valor,
            )
          }
        />
        <FechasFiltro
          id="fiados-fecha-fiado"
          etiqueta="Fecha de fiado"
          desde={filtros.fiadoDesde}
          hasta={filtros.fiadoHasta}
          onCambio={(campo, valor) =>
            cambiar(campo === "desde" ? "fiadoDesde" : "fiadoHasta", valor)
          }
        />
        <FechasFiltro
          id="fiados-fecha-pago"
          etiqueta="Fecha de pago"
          desde={filtros.pagoDesde}
          hasta={filtros.pagoHasta}
          onCambio={(campo, valor) =>
            cambiar(campo === "desde" ? "pagoDesde" : "pagoHasta", valor)
          }
        />
        <EstadoFiltro
          id="fiados-estado"
          etiqueta="Estado"
          valor={filtros.estado}
          opciones={ESTADOS_FIADO}
          onCambio={(valor) => cambiar("estado", valor)}
        />
      </BarraFiltros>

      <table className="negocio-tabla">
        <thead>
          <tr>
            <th scope="col">Cliente</th>
            <th scope="col">Monto total</th>
            <th scope="col">Pagado</th>
            <th scope="col">Saldo</th>
            <th scope="col">Productos</th>
            <th scope="col">Fecha de fiado</th>
            <th scope="col">Fecha de pago</th>
            <th scope="col">Estado</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((fiado) => (
            <tr key={fiado.id}>
              <td>{fiado.cliente}</td>
              <td>{dinero(fiado.total)}</td>
              <td>{dinero(fiado.pagado)}</td>
              <td>{dinero(fiado.saldo)}</td>
              <td>{fiado.productos.join(", ")}</td>
              <td>{fecha(fiado.fecha_fiado)}</td>
              <td>{fecha(fiado.fecha_pago)}</td>
              <td>{fiado.estado}</td>
            </tr>
          ))}
          {filas.length === 0 ? (
            <tr>
              <td colSpan={8}>
                {hayFiltros(filtros)
                  ? "Ningun fiado coincide con la busqueda."
                  : "Todavia no hay fiados."}
              </td>
            </tr>
          ) : null}
        </tbody>
      </table>

      <PaginacionLista
        pagina={pagina}
        paginas={paginas}
        total={total}
        onCambia={irA}
      />
    </section>
  );
}

// ---------------------------------------------------------------------------
// The catalogue
// ---------------------------------------------------------------------------

/**
 * **The filters of the catalogue, as they are before anybody touches
 * them.**
 */
const FILTROS_PRODUCTOS = {
  busqueda: "",
  precioMinimo: "",
  precioMaximo: "",
  estado: "",
};

/**
 * **The two states of a product.** A product that was retired stays in
 * what was already sold, so the list carries the two of them.
 */
const ESTADOS_PRODUCTO = [
  { valor: "activo", etiqueta: "Activo" },
  { valor: "retirado", etiqueta: "Retirado" },
];

function GestorProductos({ esDueño }: { esDueño: boolean }) {
  const avisos = useAvisos();
  const [productos, setProductos] = useState<ProductoDelNegocio[]>([]);
  const [creando, setCreando] = useState(false);
  const [editando, setEditando] = useState<ProductoDelNegocio | null>(null);
  const { filtros, cambiar, limpiar, irA } = useFiltros(FILTROS_PRODUCTOS);

  async function cargar() {
    try {
      const respuesta = await negocioApi.productos();
      if (!respuesta.ok) {
        avisos.error("no se pudo leer el catalogo");
        return;
      }
      setProductos(await cuerpo<ProductoDelNegocio[]>(respuesta));
    } catch {
      avisos.error("no se pudo leer el catalogo");
    }
  }

  useEffect(() => {
    void cargar();
  }, []);

  /**
   * **The rows of the list, once the finder and the filters have spoken.**
   */
  const filtradas = useMemo(
    () =>
      productos.filter((producto) => {
        if (!coincide(filtros.busqueda, [producto.nombre])) {
          return false;
        }
        if (!enRango(producto.precio, filtros.precioMinimo, filtros.precioMaximo)) {
          return false;
        }
        if (filtros.estado !== "") {
          const activo = filtros.estado === "activo";
          if (producto.activo !== activo) {
            return false;
          }
        }
        return true;
      }),
    [productos, filtros],
  );

  /** **The page of fifteen that the person is reading.** */
  const { filas, pagina, paginas, total } = paginar(filtradas, filtros.pagina);

  async function retirar(producto: ProductoDelNegocio) {
    try {
      const respuesta = await negocioApi.eliminarProducto(producto.id);
      if (!respuesta.ok) {
        const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
        avisos.error(fallo?.codigo_error ?? "no se pudo retirar el producto");
        return;
      }
      avisos.exito("Producto retirado del catalogo");
      await cargar();
    } catch {
      avisos.error("no se pudo retirar el producto");
    }
  }

  return (
    <section className="negocio-gestor" aria-labelledby="gestor-productos">
      <div className="negocio-gestor-cabecera">
        <h2 id="gestor-productos">Productos</h2>
        {esDueño ? (
          <button
            type="button"
            className="action-primary"
            onClick={() => setCreando(true)}
          >
            Nuevo producto
          </button>
        ) : null}
      </div>
      <BarraFiltros activo={hayFiltros(filtros)} onLimpiar={limpiar}>
        <BuscadorLista
          id="productos-busqueda"
          etiqueta="Buscar producto"
          marcador="Nombre del producto..."
          valor={filtros.busqueda}
          onCambio={(valor) => cambiar("busqueda", valor)}
        />
        <RangoFiltro
          id="productos-precio"
          etiqueta="Precio"
          minimo={filtros.precioMinimo}
          maximo={filtros.precioMaximo}
          onCambio={(campo, valor) =>
            cambiar(
              campo === "minimo" ? "precioMinimo" : "precioMaximo",
              valor,
            )
          }
        />
        <EstadoFiltro
          id="productos-estado"
          etiqueta="Estado"
          valor={filtros.estado}
          opciones={ESTADOS_PRODUCTO}
          onCambio={(valor) => cambiar("estado", valor)}
        />
      </BarraFiltros>

      <table className="negocio-tabla">
        <thead>
          <tr>
            <th scope="col">Nombre</th>
            <th scope="col">Precio</th>
            <th scope="col">Unidad</th>
            <th scope="col">Estado</th>
            {esDueño ? <th scope="col">Acciones</th> : null}
          </tr>
        </thead>
        <tbody>
          {filas.map((producto) => (
            <tr key={producto.id}>
              <td>{producto.nombre}</td>
              <td>{dinero(producto.precio)}</td>
              <td>{producto.unidad}</td>
              <td>{producto.activo ? "Activo" : "Retirado"}</td>
              {esDueño ? (
                <td className="negocio-acciones">
                  <button
                    type="button"
                    className="action-secondary"
                    onClick={() => setEditando(producto)}
                  >
                    Editar
                  </button>
                  {producto.activo ? (
                    <button
                      type="button"
                      className="action-secondary"
                      onClick={() => void retirar(producto)}
                    >
                      Retirar
                    </button>
                  ) : null}
                </td>
              ) : null}
            </tr>
          ))}
          {filas.length === 0 ? (
            <tr>
              <td colSpan={esDueño ? 5 : 4}>
                {hayFiltros(filtros)
                  ? "Ningun producto coincide con la busqueda."
                  : "Todavia no hay productos."}
              </td>
            </tr>
          ) : null}
        </tbody>
      </table>

      <PaginacionLista
        pagina={pagina}
        paginas={paginas}
        total={total}
        onCambia={irA}
      />

      {esDueño ? (
        <FormularioProducto
          abierto={creando || editando !== null}
          producto={editando}
          onCerrar={() => {
            setCreando(false);
            setEditando(null);
          }}
          onGuardado={async () => {
            setCreando(false);
            setEditando(null);
            await cargar();
          }}
        />
      ) : null}
    </section>
  );
}

function FormularioProducto({
  abierto,
  producto,
  onCerrar,
  onGuardado,
}: {
  abierto: boolean;
  producto: ProductoDelNegocio | null;
  onCerrar: () => void;
  onGuardado: () => Promise<void>;
}) {
  const avisos = useAvisos();
  const [nombre, setNombre] = useState(producto?.nombre ?? "");
  const [precio, setPrecio] = useState(producto?.precio ?? "");
  const [unidad, setUnidad] = useState(producto?.unidad ?? "unidad");
  const [ocupado, setOcupado] = useState(false);

  async function enviar(evento: React.FormEvent) {
    evento.preventDefault();
    setOcupado(true);
    try {
      const datos = {
        nombre: nombre.trim(),
        precio: precio.trim(),
        unidad: unidad.trim(),
      };
      const respuesta = producto
        ? await negocioApi.editarProducto(producto.id, datos)
        : await negocioApi.crearProducto(datos);
      if (!respuesta.ok) {
        const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
        avisos.error(fallo?.codigo_error ?? "no se pudo guardar el producto");
        return;
      }
      avisos.exito(producto ? "Producto actualizado" : "Producto creado");
      await onGuardado();
    } catch {
      avisos.error("no se pudo guardar el producto");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <Modal
      abierto={abierto}
      titulo={producto ? `Editar ${producto.nombre}` : "Nuevo producto"}
      descripcion="El precio es el de siempre, y el de un fiado puede ser otro."
      onCerrar={onCerrar}
      pie={
        <>
          <button type="button" className="action-secondary" onClick={onCerrar}>
            Cancelar
          </button>
          <button
            type="submit"
            form="formulario-producto"
            className="action-primary"
            disabled={ocupado}
          >
            Guardar
          </button>
        </>
      }
    >
      <form id="formulario-producto" onSubmit={enviar}>
        <label htmlFor="producto-nombre">Nombre</label>
        <input
          id="producto-nombre"
          type="text"
          value={nombre}
          onChange={(evento) => setNombre(evento.target.value)}
          required
        />
        <label htmlFor="producto-precio">Precio</label>
        <input
          id="producto-precio"
          type="text"
          inputMode="decimal"
          value={precio}
          onChange={(evento) => setPrecio(evento.target.value)}
          required
        />
        <label htmlFor="producto-unidad">Unidad</label>
        <input
          id="producto-unidad"
          type="text"
          value={unidad}
          onChange={(evento) => setUnidad(evento.target.value)}
        />
      </form>
    </Modal>
  );
}

// ---------------------------------------------------------------------------
// The staff
// ---------------------------------------------------------------------------

/**
 * **The filters of the staff, as they are before anybody touches them.**
 */
const FILTROS_DEPENDIENTES = {
  busqueda: "",
};

function GestorDependientes() {
  const avisos = useAvisos();
  const [miembros, setMiembros] = useState<Miembro[]>([]);
  const [creando, setCreando] = useState(false);
  const [editando, setEditando] = useState<Miembro | null>(null);
  const { filtros, cambiar, limpiar, irA } = useFiltros(FILTROS_DEPENDIENTES);

  async function cargar() {
    try {
      const respuesta = await personalApi.listar();
      if (!respuesta.ok) {
        avisos.error("no se pudo leer el personal de la tienda");
        return;
      }
      setMiembros(await cuerpo<Miembro[]>(respuesta));
    } catch {
      avisos.error("no se pudo leer el personal de la tienda");
    }
  }

  useEffect(() => {
    void cargar();
  }, []);

  /**
   * **The rows of the list, once the finder has spoken.**
   *
   * **The search reads the name and the surname TOGETHER**: the person
   * at the counter knows the person by one name or by the other.
   */
  const filtradas = useMemo(
    () =>
      miembros.filter((miembro) =>
        coincide(filtros.busqueda, [miembro.nombres, miembro.apellidos]),
      ),
    [miembros, filtros],
  );

  /** **The page of fifteen that the person is reading.** */
  const { filas, pagina, paginas, total } = paginar(filtradas, filtros.pagina);

  async function quitar(miembro: Miembro) {
    try {
      // **The id is the id of the PERSON**, because that is what the
      // route names.
      const respuesta = await personalApi.baja(miembro.user_id);
      if (!respuesta.ok) {
        const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
        avisos.error(fallo?.codigo_error ?? "no se pudo quitar al dependiente");
        return;
      }
      avisos.exito("Dependiente quitado de la tienda");
      await cargar();
    } catch {
      avisos.error("no se pudo quitar al dependiente");
    }
  }

  return (
    <section className="negocio-gestor" aria-labelledby="gestor-dependientes">
      <div className="negocio-gestor-cabecera">
        <h2 id="gestor-dependientes">Dependientes</h2>
        <button
          type="button"
          className="action-primary"
          onClick={() => setCreando(true)}
        >
          Nuevo dependiente
        </button>
      </div>
      <BarraFiltros activo={hayFiltros(filtros)} onLimpiar={limpiar}>
        <BuscadorLista
          id="dependientes-busqueda"
          etiqueta="Buscar dependiente"
          marcador="Nombre o apellido..."
          valor={filtros.busqueda}
          onCambio={(valor) => cambiar("busqueda", valor)}
        />
      </BarraFiltros>

      <table className="negocio-tabla">
        <thead>
          <tr>
            <th scope="col">Nombres</th>
            <th scope="col">Apellidos</th>
            <th scope="col">Horario</th>
            <th scope="col">Usuario del negocio</th>
            <th scope="col">Acciones</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((miembro) => (
            <tr key={miembro.id}>
              <td>{miembro.nombres}</td>
              <td>{miembro.apellidos}</td>
              <td>{miembro.horario || "-"}</td>
              <td>{miembro.usuario_negocio}</td>
              <td className="negocio-acciones">
                <button
                  type="button"
                  className="action-secondary"
                  onClick={() => setEditando(miembro)}
                >
                  Editar
                </button>
                <button
                  type="button"
                  className="action-secondary"
                  onClick={() => void quitar(miembro)}
                >
                  Quitar
                </button>
              </td>
            </tr>
          ))}
          {filas.length === 0 ? (
            <tr>
              <td colSpan={5}>
                {hayFiltros(filtros)
                  ? "Ningun dependiente coincide con la busqueda."
                  : "Todavia no hay dependientes."}
              </td>
            </tr>
          ) : null}
        </tbody>
      </table>

      <PaginacionLista
        pagina={pagina}
        paginas={paginas}
        total={total}
        onCambia={irA}
      />

      <FormularioDependiente
        abierto={creando || editando !== null}
        miembro={editando}
        onCerrar={() => {
          setCreando(false);
          setEditando(null);
        }}
        onGuardado={async () => {
          setCreando(false);
          setEditando(null);
          await cargar();
        }}
      />
    </section>
  );
}

function FormularioDependiente({
  abierto,
  miembro,
  onCerrar,
  onGuardado,
}: {
  abierto: boolean;
  miembro: Miembro | null;
  onCerrar: () => void;
  onGuardado: () => Promise<void>;
}) {
  const avisos = useAvisos();
  const [nombres, setNombres] = useState("");
  const [apellidos, setApellidos] = useState("");
  const [horario, setHorario] = useState("");
  const [cuenta, setCuenta] = useState("");
  const [usuario, setUsuario] = useState("");
  const [clave, setClave] = useState("");
  const [ocupado, setOcupado] = useState(false);

  async function enviar(evento: React.FormEvent) {
    evento.preventDefault();
    setOcupado(true);
    try {
      const respuesta = miembro
        ? await personalApi.editar(miembro.user_id, {
            nombres: nombres.trim(),
            apellidos: apellidos.trim(),
            horario: horario.trim(),
          })
        : await personalApi.alta(
            // **An empty personal account is the legacy way**: the shop
            // creates the user and hands the credentials over. A person
            // who already has an account writes her username here, and
            // the shop links the account it already knows.
            cuenta.trim(),
            usuario.trim(),
            clave,
            "dependiente",
            {
              nombres: nombres.trim(),
              apellidos: apellidos.trim(),
              horario: horario.trim(),
            },
          );
      if (!respuesta.ok) {
        const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
        avisos.error(fallo?.codigo_error ?? "no se pudo guardar el dependiente");
        return;
      }
      avisos.exito(miembro ? "Dependiente actualizado" : "Dependiente dado de alta");
      setNombres("");
      setApellidos("");
      setHorario("");
      setUsuario("");
      setClave("");
      await onGuardado();
    } catch {
      avisos.error("no se pudo guardar el dependiente");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <Modal
      abierto={abierto}
      titulo={miembro ? `Editar a ${miembro.nombres}` : "Nuevo dependiente"}
      descripcion="El horario lo escribes como lo dice tu tienda."
      onCerrar={onCerrar}
      pie={
        <>
          <button type="button" className="action-secondary" onClick={onCerrar}>
            Cancelar
          </button>
          <button
            type="submit"
            form="formulario-dependiente"
            className="action-primary"
            disabled={ocupado}
          >
            Guardar
          </button>
        </>
      }
    >
      <form id="formulario-dependiente" onSubmit={enviar}>
        <label htmlFor="dependiente-nombres">Nombres</label>
        <input
          id="dependiente-nombres"
          type="text"
          value={nombres}
          onChange={(evento) => setNombres(evento.target.value)}
        />
        <label htmlFor="dependiente-apellidos">Apellidos</label>
        <input
          id="dependiente-apellidos"
          type="text"
          value={apellidos}
          onChange={(evento) => setApellidos(evento.target.value)}
        />
        <label htmlFor="dependiente-horario">Horario</label>
        <input
          id="dependiente-horario"
          type="text"
          value={horario}
          onChange={(evento) => setHorario(evento.target.value)}
        />
        {miembro === null ? (
          <>
            <label htmlFor="dependiente-cuenta">Cuenta personal (opcional)</label>
            <input
              id="dependiente-cuenta"
              type="text"
              autoComplete="off"
              value={cuenta}
              onChange={(evento) => setCuenta(evento.target.value)}
            />
            <label htmlFor="dependiente-usuario">Usuario del negocio</label>
            <input
              id="dependiente-usuario"
              type="text"
              autoComplete="off"
              value={usuario}
              onChange={(evento) => setUsuario(evento.target.value)}
              required
            />
            <label htmlFor="dependiente-clave">Contrasena del negocio</label>
            <input
              id="dependiente-clave"
              type="password"
              autoComplete="new-password"
              value={clave}
              onChange={(evento) => setClave(evento.target.value)}
              required
            />
          </>
        ) : null}
      </form>
    </Modal>
  );
}
