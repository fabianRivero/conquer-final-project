/**
 * `navegacion` - the doors of the application.
 *
 * **The business's surfaces have ONE door when the API refuses them.**
 * The staff scope lives in the session, and a session without it is
 * refused with a 403 and the code `permiso_insuficiente`. The SERVER
 * answers that case with a redirect - `spa_staff` sends the person to
 * her account - but the bundle is also served by the dev server and by
 * any host that serves it, and there the SURFACE is the one that has
 * to answer: a page that the API refuses is a page that lies, and it
 * lies with an empty screen and a code that nobody can read.
 *
 * **The door is the ACCOUNT.** It lists her businesses, and it opens
 * the business's own door. And from there, with no session at all, the
 * account itself sends her to the central login - so the funnel is one
 * and it never dead-ends in an empty page.
 */

/** The account's own door. */
export const CUENTA = "/app/cuenta/";

/**
 * **The counter's screen of a proposal.**
 *
 * The place the client reads the figure at the counter: the shop opens
 * it, she answers there, and the shop may record her answer. **It is a
 * door and not an address**: the path is named here, once, and the
 * surfaces link to it instead of writing it.
 */
export const MOSTRADOR = (propuestaId: number | string) =>
  `/app/propuesta/${propuestaId}`;

/**
 * Whether the refusal is the one that says there is no business scope,
 * and the door it opens.
 *
 * **It only answers the LOAD of a page.** A 403 in the middle of a
 * page - a `dependiente` who asks for an owner's action - is a
 * permission that says no, and it is said with the notice of the
 * system: taking the person out of the business she is in is not the
 * answer to that one.
 */
export function redirigirAlCuenta(respuesta: Response): boolean {
  if (respuesta.status !== 403) {
    return false;
  }
  window.location.assign(CUENTA);
  return true;
}
