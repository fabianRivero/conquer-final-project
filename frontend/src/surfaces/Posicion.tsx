/**
 * `/app/posicion` - the owner's board.
 *
 * The board has **TWO shapes**, and the surface renders them apart:
 *
 * * the OWNER's payload: `caja`, `fiado_pendiente`, `posicion_real`,
 *   `buckets`, `clientes[]`, `serie_caja[]` and `cierre_hoy`;
 * * the `dependiente`'s payload: `caja`, `clientes` and `cierre_hoy`, and
 *   NOTHING else.
 *
 * The reduced payload is not the full one with the fields removed: it is
 * built from a different schema, so a field that is not declared cannot
 * appear whatever the query returns. **The surface does not invent the
 * difference**: it asks the payload which shape it is, and renders the
 * owner's components only when the owner is at the counter.
 *
 * The board **polls `/api/v1/posicion/` every 20 seconds**, and the
 * poll doubles as the keep-alive (ADR-10).
 */

import { useCallback, useEffect, useState } from "react";

import {
  Cinta,
  CerrarDia,
  Ecuacion,
  Escalera,
  PagosPropuestos,
  Personal,
  PropuestaForm,
} from "../components";
import { personal as personalApi, Miembro } from "../api/personal";
import { cuenta as cuentaApi } from "../api/cuenta";
import { staff } from "../api/staff";
import { cuerpo } from "../api/http";
import { useAvisos } from "../components/Avisos";

/** The owner's payload. */
interface TableroDueño {
  caja: string;
  fiado_pendiente: string;
  posicion_real: string;
  buckets: Record<string, string>;
  clientes: {
    alias: string;
    pendiente: string;
    antiguedad_max_dias: number;
    suspendido: boolean;
    motivo: string | null;
  }[];
  serie_caja: { fecha: string; caja: string }[];
  cierre_hoy: {
    date: string;
    esperado: string;
    contado: string;
    desviacion: string;
  } | null;
}

/** The `dependiente`'s payload. */
interface TableroDependiente {
  caja: string;
  clientes: unknown[];
  cierre_hoy: {
    date: string;
    esperado: string;
    contado: string;
    desviacion: string;
  } | null;
}

/**
 * One customer, as the `dependiente` reads it.
 *
 * The reduced schema carries the alias and the debts - and NONE of the
 * owner's policy: no `credit_limit`, no ageing, no `codigo`, no prefix.
 * The type declares only what the `dependiente` may see, so a field that
 * the server does not send has no place to be read from.
 */
interface ClienteDependiente {
  id: number;
  alias: string;
  pendiente: string;
  cargos: unknown[];
}

type Tablero = TableroDueño | TableroDependiente;

/** How often the board polls. The poll doubles as the keep-alive. */
export const SEGUNDOS_ENTRE_POLL = 20;

/** Whether the payload is the owner's. */
function esDelDueño(tablero: Tablero): tablero is TableroDueño {
  return "fiado_pendiente" in tablero;
}

export function Posicion() {
  const [tablero, setTablero] = useState<Tablero | null>(null);
  const [clientes, setClientes] = useState<{ id: number; alias: string }[]>([]);
  const [productos, setProductos] = useState<{
    id: number;
    nombre: string;
    precio: string;
  }[]>([]);
  const [pagos, setPagos] = useState<
    {
      id: number;
      alias: string;
      importe: string;
      referencia: string;
      estado: string;
    }[]
  >([]);
  const [clientesDependiente, setClientesDependiente] = useState<ClienteDependiente[]>(
    [],
  );
  const [miembros, setMiembros] = useState<Miembro[]>([]);

  /*
   * **The board says what it did, through the system's notices.**
   *
   * Closing the day, preparing a proposal, giving an account and
   * removing one are actions, and the person who does them has to be
   * told whether they happened - in the corner of the screen, and not
   * in a paragraph that the page carries on its own.
   */
  const avisos = useAvisos();

  const refrescar = useCallback(async () => {
    try {
      const respuesta = await staff.posicion();
      if (!respuesta.ok) {
        const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
        avisos.error(fallo?.codigo_error ?? "el tablero no se pudo leer");
        return;
      }
      setTablero(await cuerpo<Tablero>(respuesta));
    } catch {
      avisos.error("el tablero no se pudo leer");
    }
  }, [avisos]);

  useEffect(() => {
    void refrescar();
    const temporizador = setInterval(() => {
      void refrescar();
    }, SEGUNDOS_ENTRE_POLL * 1000);
    return () => clearInterval(temporizador);
  }, [refrescar]);

  /**
   * The shop's clients, for the proposal form.
   *
   * The form asks for **which** client and shows the **alias**; the limit
   * the owner gave them is not its business.
   */
  const recargarClientes = useCallback(async () => {
    const respuesta = await staff.clientes();
    if (!respuesta.ok) {
      return;
    }
    const datos = await cuerpo<{ id: number; alias: string }[]>(respuesta);
    setClientes(datos ?? []);
  }, []);

  /**
   * The `dependiente`'s customer list.
   *
   * The reduced schema: the alias and the debts, and none of the owner's
   * policy. The `dependiente` prepares the fiados, so it needs to know
   * **who** it is fiando - and the debts it already carries, because it
   * collects them.
   */
  const recargarClientesDependiente = useCallback(async () => {
    const respuesta = await staff.clientes();
    if (!respuesta.ok) {
      return;
    }
    const datos = await cuerpo<ClienteDependiente[]>(respuesta);
    setClientesDependiente(datos ?? []);
  }, []);

  /**
   * The shop's staff.
   *
   * **Only the owner reaches this.** The route is the owner's, and the
   * `dependiente`'s board never asks for it.
   */
  const recargarPersonal = useCallback(async () => {
    const respuesta = await personalApi.listar();
    if (!respuesta.ok) {
      return;
    }
    setMiembros(await cuerpo<Miembro[]>(respuesta) ?? []);
  }, []);

  useEffect(() => {
    void (async () => {
      // The three lists answer a BARE LIST, not a paginated object with
      // `results`: the API returns them as arrays.
        const catalogo = await staff.catalogo();
      if (catalogo.ok) {
        const datos = await cuerpo<
          { id: number; nombre: string; precio: string }[]
        >(catalogo);
        setProductos(datos ?? []);
      }
      const propuestos = await staff.pagosPropuestos();
      if (propuestos.ok) {
        const datos = await cuerpo<
          {
            id: number;
            alias: string;
            importe: string;
            referencia: string;
            estado: string;
          }[]
        >(propuestos);
        setPagos(datos ?? []);
      }
      // The shop's clients, for the proposal form.
      await recargarClientes();
      // The `dependiente`'s customers: the reduced schema.
      await recargarClientesDependiente();
      // The shop's staff: the owner's alone.
      await recargarPersonal();
    })();
  }, [recargarClientes, recargarClientesDependiente, recargarPersonal]);
  if (!tablero) {
    return (
      <main className="dashboard-page">
        <h1>Tablero</h1>
        <p>Cargando...</p>
      </main>
    );
  }

  return (
    <main className="dashboard-page">
      <header className="cuenta-header">
        <h1>Tablero</h1>
        {/*
          **Leaving the business is not leaving the account.** The shop
          scope goes and the person stays signed in, and the route she
          goes to next is that business's own login.
        */}
        <button
          type="button"
          className="action-secondary"
          onClick={async () => {
            const respuesta = await cuentaApi.salirNegocio();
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
          Salir del negocio
        </button>
      </header>

      {esDelDueño(tablero) ? (
        <>
          <Ecuacion
            caja={tablero.caja}
            fiadoPendiente={tablero.fiado_pendiente}
            posicionReal={tablero.posicion_real}
          />
          <Cinta buckets={tablero.buckets} />
          <Escalera clientes={tablero.clientes} />
          <CerrarDia
            cierreHoy={tablero.cierre_hoy}
            onCerrar={async (contado) => {
              const hoy = new Date().toISOString().slice(0, 10);
              const respuesta = await staff.cerrarDia({ date: hoy, contado });
              if (!respuesta.ok) {
                const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
                avisos.error(fallo?.codigo_error ?? "el cierre no se pudo registrar");
                return;
              }
              await refrescar();
            }}
          />
          <PropuestaForm
            clientes={clientes}
            productos={productos}
            onPreparar={async (clienteId, lineas, total) => {
              const respuesta = await staff.prepararPropuesta({
                cliente_id: clienteId,
                lineas,
                ...(total ? { total } : {}),
              });
              if (!respuesta.ok) {
                const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
                avisos.error(fallo?.codigo_error ?? "la propuesta no se pudo preparar");
              }
            }}
          />
          {/*
            The shop's staff: the OWNER's alone. Administrating the staff
            is the shop's policy, and the `dependiente` operates the
            counter.
          */}
          <Personal
            miembros={miembros}
            onAlta={async (usuarioPersonal, usuarioNegocio, claveNegocio, rol) => {
              const respuesta = await personalApi.alta(
                usuarioPersonal,
                usuarioNegocio,
                claveNegocio,
                rol,
              );
              if (!respuesta.ok) {
                const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
                avisos.error(fallo?.codigo_error ?? "no se pudo dar de alta");
                return;
              }
              await recargarPersonal();
            }}
            onCambiarCredenciales={async (miembroId, usuarioNegocio, claveNegocio) => {
              const respuesta = await personalApi.cambiarCredenciales(
                miembroId,
                usuarioNegocio,
                claveNegocio,
              );
              if (!respuesta.ok) {
                const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
                avisos.error(fallo?.codigo_error ?? "no se pudieron renovar las credenciales");
                return;
              }
              await recargarPersonal();
            }}
            onBaja={async (miembroId) => {
              const respuesta = await personalApi.baja(miembroId);
              if (!respuesta.ok) {
                const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
                avisos.error(fallo?.codigo_error ?? "no se pudo quitar");
                return;
              }
              await recargarPersonal();
            }}
          />
        </>
      ) : (
        <>
          <p data-figura="caja">Caja {tablero.caja}</p>
          <CerrarDia
            cierreHoy={tablero.cierre_hoy}
            onCerrar={async (contado) => {
              const hoy = new Date().toISOString().slice(0, 10);
              const respuesta = await staff.cerrarDia({ date: hoy, contado });
              if (!respuesta.ok) {
                const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
                avisos.error(fallo?.codigo_error ?? "el cierre no se pudo registrar");
              }
            }}
          />
          {/*
            The `dependiente` prepares the fiados too, so it gets the
            proposal form - with the customers of the REDUCED schema, and
            with the catalogue, which is the owner's.
          */}
          <PropuestaForm
            clientes={clientesDependiente.map((cliente) => ({
              id: cliente.id,
              alias: cliente.alias,
            }))}
            productos={productos}
            onPreparar={async (clienteId, lineas, total) => {
              const respuesta = await staff.prepararPropuesta({
                cliente_id: clienteId,
                lineas,
                ...(total ? { total } : {}),
              });
              if (!respuesta.ok) {
                const fallo = await cuerpo<{ codigo_error?: string }>(respuesta);
                avisos.error(fallo?.codigo_error ?? "la propuesta no se pudo preparar");
              }
            }}
          />
        </>
      )}

      <PagosPropuestos
        pagos={pagos}
        onValidar={async (pagoId) => {
          await staff.validarPago(pagoId);
          await refrescar();
        }}
        onRechazar={async (pagoId) => {
          await staff.rechazarPago(pagoId);
          await refrescar();
        }}
      />
    </main>
  );
}
