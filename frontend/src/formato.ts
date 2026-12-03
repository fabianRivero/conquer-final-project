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

/** The day of an instant, and not the instant. */
export function fecha(iso: string | null | undefined): string {
  if (!iso) {
    return "-";
  }
  return iso.slice(0, 10);
}
