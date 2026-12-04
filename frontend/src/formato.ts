/**
 * The figures of the business interface.
 *
 * **A money amount is a string with two decimals**, and it is shown as
 * it comes: the API sends `"120.00"` and the interface does not turn it
 * into a number that a locale would write its own way.
 *
 * **A missing figure is a dash and not a zero.** A zero is an answer -
 * "she owes nothing" - and a figure that is not there has not answered
 * anything. The limit that is not set is "sin limite", and that is
 * another answer.
 */

export function dinero(importe: string | null | undefined): string {
  if (importe === null || importe === undefined || importe === "") {
    return "-";
  }
  return importe;
}

/**
 * **The money of a summary is computed with INTEGERS.**
 *
 * The figure of a summary is a figure the person confirms, and the
 * figure that lands in the book is computed by the server with
 * `Decimal`. A float in the browser and a `Decimal` in the server are
 * NOT the same arithmetic - 3 x 1.15 is 3.4499999999999997 in
 * JavaScript and 3.45 in Python - so the browser does not multiply
 * floats: it multiplies INTEGERS and rounds by itself, with the rule
 * the server applies (half up, to two decimals).
 *
 * **The scale is the book's**: a quantity carries three decimals and a
 * price carries two, because that is how the book stores them.
 */

/** The decimals of a quantity: the scale the book stores it in. */
const DECIMALES_CANTIDAD = 3;

/** The decimals of a money figure. */
const DECIMALES_DINERO = 2;

/**
 * A plain decimal number as an integer of the given scale.
 *
 * **It refuses what it cannot represent exactly** - a number that is
 * not a plain decimal, and a number with more decimals than the scale.
 * It answers `null` instead of a wrong figure: a summary that cannot
 * be computed is not a summary, and a wrong one is worse.
 */
function aEscala(texto: string, decimales: number): bigint | null {
  const coincidencia = /^(\d+)(?:\.(\d*))?$/.exec(texto.trim());
  if (coincidencia === null) {
    return null;
  }
  const enteros = coincidencia[1] ?? "0";
  const cola = coincidencia[2] ?? "";
  if (cola.length > decimales) {
    return null;
  }
  const factor = 10n ** BigInt(decimales);
  return BigInt(enteros) * factor + BigInt(cola.padEnd(decimales, "0") || "0");
}

/** An amount of cents as a money string with two decimals. */
function aDinero(centavos: bigint): string {
  const signo = centavos < 0n ? "-" : "";
  const absoluto = centavos < 0n ? -centavos : centavos;
  const enteros = absoluto / 100n;
  const resto = absoluto % 100n;
  return `${signo}${enteros}.${resto.toString().padStart(2, "0")}`;
}

/**
 * The total of one line, in cents, or `null` when the line does not
 * make a line.
 */
function centavosDeLinea(cantidad: string, precio: string): bigint | null {
  const unidades = aEscala(cantidad, DECIMALES_CANTIDAD);
  const centimos = aEscala(precio, DECIMALES_DINERO);
  if (unidades === null || centimos === null) {
    return null;
  }
  // **A quantity of zero is not a line**: the server refuses it with
  // `importe_no_positivo`, and a summary of it would be a figure
  // nobody can confirm.
  if (unidades <= 0n) {
    return null;
  }

  // **The product, in cents, before the rounding.** The quantity is a
  // thousandth and the price a hundredth, so the product is a
  // thousandth of a cent.
  const factor = 10n ** BigInt(DECIMALES_CANTIDAD);
  const producto = unidades * centimos;
  // **Half up**: the half goes up, and the division of a `BigInt`
  // truncates toward zero, which is a floor for the positive figures
  // of a fiado.
  return (producto + factor / 2n) / factor;
}

/**
 * **The total of one line: `round(cantidad x precio, 2)`, half up.**
 *
 * It is the server's own rule (`domain/charges.py: total_de_linea`),
 * computed with integers. It answers `null` when the line does not
 * make a line: a quantity that is not a number, and a quantity that is
 * not positive.
 */
export function totalDeLinea(cantidad: string, precio: string): string | null {
  const centavos = centavosDeLinea(cantidad, precio);
  return centavos === null ? null : aDinero(centavos);
}

/**
 * **The total of a fiado: the sum of the totals of its lines.**
 *
 * The server adds the ROUNDED totals of the lines
 * (`domain/charges.py: propuesta_amount_matches`), and not the sum of
 * the products: so the total of a summary is the sum of what the
 * summary shows, line by line.
 *
 * **A fiado with no lines has no total**: the itemisation is
 * mandatory (IC-07), and a figure of nothing is not a figure anybody
 * can confirm.
 */
export function totalDeLineas(
  lineas: { cantidad: string; precio: string }[],
): string | null {
  if (lineas.length === 0) {
    return null;
  }
  let suma = 0n;
  for (const linea of lineas) {
    const centavos = centavosDeLinea(linea.cantidad, linea.precio);
    if (centavos === null) {
      return null;
    }
    suma += centavos;
  }
  return aDinero(suma);
}

/** The day of an instant, and not the instant. */
export function fecha(iso: string | null | undefined): string {
  if (!iso) {
    return "-";
  }
  return iso.slice(0, 10);
}
