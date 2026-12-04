/**
 * The components of the owner's board.
 *
 * They are built one by one, and each one is a piece of the payload the
 * API answers. The board has TWO shapes - the owner's and the
 * `dependiente`'s - and the components that read the owner's fields are
 * only rendered when the payload carries them.
 */

export { ProveedorAvisos, useAvisos } from "./Avisos";
export { CabeceraNegocio } from "./CabeceraNegocio";
export { Cinta } from "./Cinta";
export { Cargos } from "./Cargos";
export { CerrarDia } from "./Cierre";
export { Ecuacion } from "./Ecuacion";
export { Escalera } from "./Escalera";
export {
  BarraFiltros,
  BuscadorLista,
  EstadoFiltro,
  FechasFiltro,
  PaginacionLista,
  RangoFiltro,
  useFiltros,
} from "./FiltrosLista";
export { Fiados } from "./Fiados";
export { FormularioTienda } from "./FormularioTienda";
export { GestorOpciones } from "./GestorOpciones";
export { Modal } from "./Modal";
export { PagosPropuestos } from "./PagosPropuestos";
export { Personal } from "./Personal";
export { PropuestaForm } from "./PropuestaForm";
export { Vinculos } from "./Vinculos";
