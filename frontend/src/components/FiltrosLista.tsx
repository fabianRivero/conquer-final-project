/**
 * The finder and the filters of the business's lists.
 *
 * **They are ONE set of pieces for the FOUR managers.** A list that
 * searches with one box and another that searches with three are two
 * ways of doing the same thing, and the person has to learn both.
 *
 * **Every field carries its name.** A box without a label is a box that
 * nobody can fill on purpose, and a range of two boxes is a range of
 * TWO named boxes: "desde" and "hasta".
 */

import { useState } from "react";

/**
 * **The search of a list.**
 *
 * **One box for the three fields.** The person is looking for a
 * PERSON, and she does not know whether she knows her by her name, her
 * surname or the name the shop gives her: the box reads the three
 * together.
 */
export function BuscadorLista({
  id,
  etiqueta,
  marcador,
  valor,
  onCambio,
}: {
  id: string;
  etiqueta: string;
  marcador: string;
  valor: string;
  onCambio: (valor: string) => void;
}) {
  return (
    <div className="lista-buscador">
      <label htmlFor={id}>{etiqueta}</label>
      <input
        id={id}
        type="search"
        placeholder={marcador}
        value={valor}
        onChange={(evento) => onCambio(evento.target.value)}
      />
    </div>
  );
}

/**
 * **A range of figures: from and to.**
 *
 * **It is a GROUP and not a row of loose boxes.** The two boxes are
 * the two ends of the SAME range, and the name of the range is the
 * legend of the group: "Fiado disponible" says what the two figures
 * are about, and "desde" and "hasta" say which end is which.
 */
export function RangoFiltro({
  id,
  etiqueta,
  minimo,
  maximo,
  onCambio,
}: {
  id: string;
  etiqueta: string;
  minimo: string;
  maximo: string;
  onCambio: (campo: "minimo" | "maximo", valor: string) => void;
}) {
  return (
    <fieldset className="lista-filtro">
      <legend>{etiqueta}</legend>
      <div className="lista-filtro-par">
        <label htmlFor={`${id}-minimo`}>Desde</label>
        <input
          id={`${id}-minimo`}
          type="number"
          inputMode="decimal"
          step="0.01"
          value={minimo}
          onChange={(evento) => onCambio("minimo", evento.target.value)}
        />
      </div>
      <div className="lista-filtro-par">
        <label htmlFor={`${id}-maximo`}>Hasta</label>
        <input
          id={`${id}-maximo`}
          type="number"
          inputMode="decimal"
          step="0.01"
          value={maximo}
          onChange={(evento) => onCambio("maximo", evento.target.value)}
        />
      </div>
    </fieldset>
  );
}

/**
 * **A range of DATES: from and to.**
 *
 * The book holds instants and the reader writes days, and the field of
 * a day is the field of a day: the browser gives the day and the
 * comparison is between days.
 */
export function FechasFiltro({
  id,
  etiqueta,
  desde,
  hasta,
  onCambio,
}: {
  id: string;
  etiqueta: string;
  desde: string;
  hasta: string;
  onCambio: (campo: "desde" | "hasta", valor: string) => void;
}) {
  return (
    <fieldset className="lista-filtro">
      <legend>{etiqueta}</legend>
      <div className="lista-filtro-par">
        <label htmlFor={`${id}-desde`}>Desde</label>
        <input
          id={`${id}-desde`}
          type="date"
          value={desde}
          onChange={(evento) => onCambio("desde", evento.target.value)}
        />
      </div>
      <div className="lista-filtro-par">
        <label htmlFor={`${id}-hasta`}>Hasta</label>
        <input
          id={`${id}-hasta`}
          type="date"
          value={hasta}
          onChange={(evento) => onCambio("hasta", evento.target.value)}
        />
      </div>
    </fieldset>
  );
}

/**
 * **A filter with the STATES of the list.**
 *
 * **The first option says "Todos"**: a filter that says nothing says
 * everything, and the person can always come back to the whole list.
 */
export function EstadoFiltro({
  id,
  etiqueta,
  valor,
  opciones,
  onCambio,
}: {
  id: string;
  etiqueta: string;
  valor: string;
  opciones: { valor: string; etiqueta: string }[];
  onCambio: (valor: string) => void;
}) {
  return (
    <div className="lista-filtro">
      <label htmlFor={id}>{etiqueta}</label>
      <select
        id={id}
        value={valor}
        onChange={(evento) => onCambio(evento.target.value)}
      >
        <option value="">Todos</option>
        {opciones.map((opcion) => (
          <option key={opcion.valor} value={opcion.valor}>
            {opcion.etiqueta}
          </option>
        ))}
      </select>
    </div>
  );
}

/**
 * **The bar of the filters of a list.**
 *
 * **The way out is at the end of the bar.** A filter that is hard to
 * undo is a filter that gets left on, and a filter left on hides rows
 * that the person believes are gone.
 */
export function BarraFiltros({
  children,
  activo,
  onLimpiar,
}: {
  children: React.ReactNode;
  activo: boolean;
  onLimpiar: () => void;
}) {
  return (
    <div className="lista-filtros">
      {children}
      <button
        type="button"
        className="action-secondary lista-limpiar"
        onClick={onLimpiar}
        disabled={!activo}
      >
        Limpiar filtros
      </button>
    </div>
  );
}

/**
 * **The pager of a list.**
 *
 * **It says how many rows there are and where the person is.** A list
 * of two hundred rows that shows fifteen of them without saying so
 * looks like a list of fifteen.
 */
export function PaginacionLista({
  pagina,
  paginas,
  total,
  onCambia,
}: {
  pagina: number;
  paginas: number;
  total: number;
  onCambia: (pagina: number) => void;
}) {
  return (
    <nav className="lista-paginacion" aria-label="Paginación de la lista">
      <p className="lista-paginacion-cuenta">
        {total} {total === 1 ? "resultado" : "resultados"}
      </p>
      <div className="lista-paginacion-pasos">
        <button
          type="button"
          className="action-secondary"
          disabled={pagina <= 1}
          onClick={() => onCambia(pagina - 1)}
        >
          Anterior
        </button>
        <span className="lista-paginacion-vez">
          Página {pagina} de {paginas}
        </span>
        <button
          type="button"
          className="action-secondary"
          disabled={pagina >= paginas}
          onClick={() => onCambia(pagina + 1)}
        >
          Siguiente
        </button>
      </div>
    </nav>
  );
}

/**
 * **The state of the filters of a list.**
 *
 * **Any change of a filter takes the list back to its FIRST page.** A
 * filter that narrows the list while the person is on the third page
 * would leave her on a page that does not exist, and the rows she is
 * looking for would be on the first one.
 */
export function useFiltros<T extends Record<string, string>>(inicial: T) {
  const [filtros, setFiltros] = useState<T & { pagina: number }>({
    ...inicial,
    pagina: 1,
  });

  /** One field of the filters changes, and the list starts again. */
  function cambiar(campo: keyof T, valor: string) {
    setFiltros((previas) => {
      const siguiente = { ...previas, [campo]: valor } as T & {
        pagina: number;
      };
      return { ...siguiente, pagina: 1 };
    });
  }

  /** Every filter goes back to what it was, and so does the page. */
  function limpiar() {
    setFiltros({ ...inicial, pagina: 1 });
  }

  /** The person walks to another page, and the filters stay. */
  function irA(pagina: number) {
    setFiltros((previas) => ({ ...previas, pagina }));
  }

  return { filtros, cambiar, limpiar, irA };
}
