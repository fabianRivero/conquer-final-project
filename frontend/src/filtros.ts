/**
 * The finder and the filters of the business's lists.
 *
 * **The list arrives WHOLE and the narrowing happens here.** The API
 * answers a BARE LIST - the shape this project uses everywhere - and
 * the page is the one that narrows it: a shop's book of clients is the
 * shop's own, and the person reading it is the one who knows what she
 * is looking for.
 *
 * **A search is WORDS, and every word has to be in the row.** "Ana
 * Ruiz" finds the client whose name is Ana and whose surname is Ruiz,
 * and it finds the one whose ALIAS is Ana Ruiz - and a word that is
 * nowhere in the row rules the row out. The three fields are read
 * TOGETHER, and that is what makes ONE box enough for the name, the
 * surname and the alias.
 *
 * **A figure that is not there is not inside a range.** A client with
 * no credit limit has no available credit, and a filter that asks for a
 * range of available credit does not find her.
 */

/**
 * **How many rows a page of a list shows.**
 *
 * It is a CONSTANT and not a number written where it is used: a list of
 * fifteen in one manager and a list of twenty in another are two sizes
 * for the same thing.
 */
export const POR_PAGINA = 15;

/**
 * **The text without case and without accents.**
 *
 * "Ana" and "ana" are the same name, and "Beyonce" and "Beyoncé" are
 * the same one too: a person who types without the accents is looking
 * for the person who has them.
 */
export function normalizar(texto: string | null | undefined): string {
  return (texto ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

/**
 * **Whether the row answers the search.**
 *
 * Every word of the search has to be in ONE of the fields, and the
 * fields are read together: that is what makes ONE box enough for the
 * name, the surname and the alias.
 *
 * **An empty search matches everything**: a search that says nothing is
 * not a search.
 */
export function coincide(
  consulta: string,
  campos: (string | null | undefined)[],
): boolean {
  const palabras = normalizar(consulta).split(/\s+/).filter((p) => p !== "");
  if (palabras.length === 0) {
    return true;
  }
  const texto = normalizar(
    campos
      .filter((campo) => campo !== null && campo !== undefined)
      .join(" "),
  );
  return palabras.every((palabra) => texto.includes(palabra));
}

/**
 * **A figure as a number, or `null` when it is not one.**
 *
 * The comma is accepted too: a shopkeeper writes "12,50", and a
 * filter that refuses her own handwriting is a filter she will not
 * use.
 */
export function numero(texto: string | null | undefined): number | null {
  if (texto === null || texto === undefined) {
    return null;
  }
  const limpio = texto.trim().replace(",", ".");
  if (limpio === "") {
    return null;
  }
  const valor = Number(limpio);
  return Number.isFinite(valor) ? valor : null;
}

/**
 * **Whether the figure is inside the range.**
 *
 * **A range that says nothing says everything**: with no bound, every
 * row is inside it. With a bound, a figure that is NOT there cannot be
 * inside it - a client with no limit is not a client with a lot of
 * credit available, and she does not show up in a range of available
 * credit.
 */
export function enRango(
  valor: string | null | undefined,
  minimo: string,
  maximo: string,
): boolean {
  const min = numero(minimo);
  const max = numero(maximo);
  if (min === null && max === null) {
    return true;
  }
  const cifra = numero(valor);
  if (cifra === null) {
    return false;
  }
  if (min !== null && cifra < min) {
    return false;
  }
  if (max !== null && cifra > max) {
    return false;
  }
  return true;
}

/**
 * **Whether the day is inside the range.**
 *
 * The book holds INSTANTS and the reader writes DAYS, so the
 * comparison is between days: "2026-12-04" is the first ten characters
 * of the instant, and two days in the same order are two strings in
 * the same order.
 *
 * **A row without a date is not inside a range of dates.** A fiado that
 * was never paid has no payment date, and it does not show up among
 * the fiados paid in October.
 */
export function enRangoDeFechas(
  iso: string | null | undefined,
  desde: string,
  hasta: string,
): boolean {
  if (desde === "" && hasta === "") {
    return true;
  }
  if (iso === null || iso === undefined || iso === "") {
    return false;
  }
  const dia = iso.slice(0, 10);
  if (desde !== "" && dia < desde) {
    return false;
  }
  if (hasta !== "" && dia > hasta) {
    return false;
  }
  return true;
}

/**
 * **Whether any filter of the list is set.**
 *
 * **The page is not a filter.** The page is where the person is, and
 * she was already there before she touched a filter: the way out of the
 * filters is offered when there is something to undo.
 */
export function hayFiltros<T extends Record<string, unknown>>(
  filtros: T,
): boolean {
  return Object.entries(filtros).some(
    ([clave, valor]) => clave !== "pagina" && String(valor).trim() !== "",
  );
}

/** A page of a list: its rows, and where the page stands. */
export interface Pagina<T> {
  /** The rows of this page. */
  filas: T[];
  /** The page being shown, always inside the range of the pages. */
  pagina: number;
  /** How many pages the whole list has. At least one. */
  paginas: number;
  /** How many rows the whole list has, filtered or not. */
  total: number;
}

/**
 * **The page of a list.**
 *
 * **A list with no rows still has ONE page** and not zero: a pager
 * that divides by nothing is a pager that says nothing.
 *
 * **The page is always INSIDE the range**: a filter that narrows the
 * list while the person is on the third page does not leave her on a
 * page that does not exist.
 */
export function paginar<T>(
  filas: T[],
  pagina: number,
  porPagina: number = POR_PAGINA,
): Pagina<T> {
  const total = filas.length;
  const paginas = Math.max(1, Math.ceil(total / porPagina));
  const pedida = Number.isFinite(pagina) ? Math.floor(pagina) : 1;
  const actual = Math.min(Math.max(1, pedida), paginas);
  const desde = (actual - 1) * porPagina;
  return {
    filas: filas.slice(desde, desde + porPagina),
    pagina: actual,
    paginas,
    total,
  };
}
