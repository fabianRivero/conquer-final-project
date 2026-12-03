# The Sass design system

Objective: the frontend's styles become a Sass design system - a token layer that names every colour of the palette, reusable components for the buttons, the hovers and the fields - and the appearance stays the one the app has today, so the Figma designs that come later only change token VALUES.
Branch: feat/sass-design-system
Delivery: reviewable work units; the dependency first, then the token layer and the partials, then the parity check; frontend built through Vite and served by Django.

## Specs

### S1 - The palette lives in a token layer

Every distinct colour of `frontend/src/styles.css` SHALL become a named token in `frontend/src/styles/_tokens.scss`, and the token layer SHALL emit them as CSS custom properties inside `:root`.

Acceptance: no rule of the stylesheet carries a literal colour; every colour the app renders today is reachable through a token; the value a token resolves to is the value the rule carried before.

Checks: the parity diff of S5, and the build.

### S2 - The tokens are two layers, and the runtime one is a custom property

The token layer SHALL be Sass primitives (`$verde`, `$ambar`, ...) that emit CSS custom properties (`--color-brand`, `--color-accent`, ...). A component SHALL consume the custom property, never the Sass primitive, so that a scope can re-declare a token and every component inside it follows.

Acceptance: the rules of the stylesheet read `var(--color-...)` and never a Sass variable; the dark business card re-declares the tokens of its scope and the elements inside it follow without a rule of their own.

Checks: the parity diff of S5, and the browser walk of the account.

### S3 - The buttons are one component, not three declarations

`.action-primary`, `.action-secondary` and `.action-amber` SHALL be built from a shared mixin, and the buttons of a page shell SHALL be built from the same mixin. A variant SHALL declare its own colours, its hover and its focus ring, and SHALL NOT rely on the page shell to give it its metrics.

Acceptance: the three variants share their metrics, their focus ring and their disabled state; a variant inside a page shell keeps its own colours; the hover of a variant is an explicit colour and not a `filter: brightness()`.

Checks: the parity diff of S5, and the browser walk of the account and the board.

### S4 - The stylesheet is split by what it styles

`frontend/src/styles.css` SHALL become `frontend/src/styles/` with one partial per concern - tokens, base, mixins, buttons, fields, and one partial per shell - and `frontend/src/main.tsx` SHALL import the entry of that directory.

Acceptance: no rule of the old stylesheet is lost; the order of the rules is preserved, because the cascade decides by source order when two selectors have the same specificity; `npm --prefix frontend run build` passes.

Checks: the build, and the parity diff of S5.

### S5 - The appearance is preserved, and the deltas are enumerated

The resting appearance of every element SHALL be the one the app has today, with the exceptions that this document enumerates. The verification SHALL compile the stylesheet before and after, resolve the custom properties of the new one, and diff the two.

Acceptance: the diff shows the enumerated deltas and nothing else.

Checks: the parity diff.

### S6 - The Figma designs arrive as a change of values

The token layer SHALL be the only place a colour is written, so that a design of Figma changes the tokens and not the components.

Acceptance: changing a token changes every element that carries it, and no rule of a component mentions a colour.

Checks: the parity diff of S5, re-run after changing a token.

## Tasks

- T1 - S1 - inline - the dependency: `sass` in the frontend's devDependencies and the lockfile that `npm --prefix frontend ci` reads - complete - commit 8052e9e
- T2 - S2-S4 - inline - the token layer, the mixins and the partials, the entry point, and the deletion of the old stylesheet - complete - commit 2cdea7a
- T3 - S5 - inline - the parity diff of the stylesheet, before and after, with the custom properties resolved - complete - verified by the two parity checks and the browser (L13)
- T4 - S6 - inline - the token layer as the only place a colour is written - complete - commit 2cdea7a (the test that pins it)

## Log

L1: "puedo agregar un diseño de figma en este chat para que tengas una guia de como diseñar la interfaz de diferentes partes de la app?"

L2: "todavia no tengo los diseños preparados en figma, antes queria saber si era posible. Si quisiera que los estilos esten hechos con sass y que tengan componentes reutilizables para los botones, hovers, paleta de colores, etc."

L3: **The design system comes BEFORE the designs, and that is the right order.** A design transcribed from Figma to code is a manual transcription, and a manual transcription drifts on the first iteration. A token layer built first turns the Figma file into a CONSTRAINT instead of a transcription: the same `design/tokens.json` can feed the code AND the Figma variables, and the drift stops being possible. The designs are not blocked by this work - this work is what makes them cheap.

L4: **Two layers, not one.** The Sass primitives (`$verde`, `$ambar`) are the authoring layer; the CSS custom properties (`--color-brand`, `--color-accent`) are the runtime layer. A component reads the custom property, so a scope can re-declare a token and everything inside it follows. That is what the dark business card does: it re-declares the palette of its scope and the buttons, the links and the borders inside it follow without a rule of their own. Sass variables alone cannot do this - they are compile-time - and this is the reason the stylesheet uses both.

L5: **The buttons are NOT React components.** The app already styles an `<a>` as a button (`Cuenta.tsx:385`), so a `<Boton>` would need polymorphism and would give nothing back. The reuse lives in the mixin and in the class. The React component that IS justified is the field: the `<label htmlFor>` + `<input>` pair is repeated in ten files, and there is behaviour there - the id, the error, the `aria-describedby`. It is out of the scope of this feature.

L6: **Two cascade accidents, found in the old stylesheet.** Both come from the same cause: a rule with a broad selector written LATER in the file beats an earlier rule with the same specificity.
  - (a) `.business-list button` (line 58) and `.cuenta-page button` (line 338) are both `(0,1,1)`, so the LATER one wins and the items of the dark card render as SOLID GREEN buttons instead of the translucent white the rule before describes. The hover of those items - `rgba(255,255,255,.16)` - replaces that green, so hovering turns a green item into a pale one. The author wrote those rules ON PURPOSE for the dark card; they were dead.
  - (b) `.action-amber` (line 90, `(0,1,0)`) loses against `.cuenta-page button` (line 338, `(0,1,1)`), so the amber button of the business login rendered GREEN. Here the accidental result was the RIGHT one - the panel of the login is cream, and an amber button on a cream panel is a button nobody sees, the very thing the comment of line 68 warns about. So the fix is on the MARKUP: `LoginNegocio.tsx:110` declares `action-amber` for a button that is, and must be, green. It now declares `action-primary`, and the rendering does not move at all.

L7: **The deltas of the appearance, enumerated.** The RESTING state changes in exactly two places, and the INTERACTION states in three:
  - D1 (resting) - the items of the business list in the dark card of the account stop being solid green and become the translucent white the stylesheet always described, with their 1px border, their 14px radius and their 15px 17px padding. (L6a)
  - D2 (resting) - the "Ver mis negocios" link of that card takes the metrics of every other button - radius 10px, padding 11px 16px - instead of the 12px and 14px 20px it had as an `<a>`. The same class rendered two ways depending on the tag; one metric set is the point of S3.
  - D3 (hover) - the hover of the SECONDARY button in the board darkens instead of lightening. The account darkened it and the board lightened it, for the same class. The convention that a light surface darkens on hover is the one the account already follows.
  - D4 (hover) - the hovers stop being a filter and become colours. FOUR of them change their MECHANISM, and TWO of those four move the colour that renders, by ONE unit of a channel: the amber of the link of the dark card and the amber of the board's button were `brightness(1.05)` and `brightness(1.06)` and are now ONE token, `#ffb839` - the LINK moves one unit of green (`#ffb739` becomes `#ffb839`) and the button does not; the pill of the filters was `#fbfcfa` multiplied by `brightness(.99)` and is now `#f8f9f8`, the very colour it rendered; and the items of the business list no longer multiply their translucent white by the brightness of the shell's hover, and their hover moves one unit (`#346150` becomes `#33614f`). The green does NOT move: `#12613f` multiplied by `brightness(1.06)` is `#136743`, and that is the token.
  - D5 (addition) - every button gets a 160 ms colour transition, the focus ring the inputs already had, and the opacity of a disabled button.
  Everything else is identical, including the palette: the colours do not move, they are only NAMED.

L8: **The focus ring of the buttons did not exist.** The `:focus` of the stylesheet reaches the inputs and only the inputs (`styles.css:100`); the buttons had nothing, and they relied on the default ring of the browser. Now every button carries the same ring the inputs already carry. This is an addition, not a change, and it is the accessibility of the keyboard that the system owes.

L9: **The hover stops being a filter.** `filter: brightness()` is not a colour: it touches the text and the border of the button too, and it MULTIPLIES a translucent background instead of replacing it - which is why the items of the business list no longer brighten their translucent white. The hover becomes an explicit colour, and the four that move are the ones D4 enumerates.

L10: **The dependency is `sass` and not `sass-embedded`.** The second one is a native binary and the Render builder is linux; the first one is Dart Sass compiled to JavaScript and has nothing to install. `npm --prefix frontend ci` in `render.yaml:24` reads the lockfile, so the lockfile is committed WITH the dependency or the deploy falls.

L11: **Route declaration: inline.** The token layer, the mixins and the partials are ONE unit of behaviour - a partial that does not find its tokens does not compile, and the cascade depends on the order of the whole file - so there is no parallelism to delegate and no writer trigger fires. The parity diff is the check that the unit is right, and it runs in the foreground.

L12: Risk: T1 and T2 touch item 5 (a dependency and the build that deploys it). Nothing else is high risk: no stored data changes, no authorization changes, no public API changes, and the stylesheet has a deterministic check that pins every rule it carries.

L13: **The appearance was verified in THREE ways, and the third one is the one that counts.**
  - (a) The **parity of the RULES**: the stylesheet before and the one after were parsed, every custom property of the new one was resolved, and the two were compared rule by rule: 115 rules compared, **the 44 colours of the old stylesheet all present, no rule lost, and 8 values moved - all of them the enumerated ones**.
  - (b) The **parity of the COMPUTED STYLES**: a harness with the real DOM of the four surfaces was measured in a real browser, before and after, element by element, 71 elements and 40 properties each: **27 expected deltas and 0 unexpected**. The 27 are D1 and D2, and nothing else in the app moves.
  - (c) The **artefact that the app serves**: the built CSS (`index-BT3CNU-5.css`) was measured in the same harness, and it is the same 27 deltas and 0 others.

L14: **The harness measured the GREY of the browser, not the GREEN of the app, and that was the transition.** The first run of the harness injected the stylesheet with JavaScript, so the browser painted the buttons with its own default first and then animated them to the green - and the measurement caught the FIRST FRAME of that animation. The app serves the stylesheet with a `<link>` in the head, which blocks the render, so the flash does not exist there; the harness now writes the `<link>` in the head as well, because a harness that measures something the app never does is a harness that measures a ghost. The `prefers-reduced-motion` rule covers the readers who ask for less motion.

L15: **Vite 5 calls the LEGACY API of Sass, and that API is deprecated.** Every build printed a warning that says so. The `modern-compiler` is the same Sass with the same output - the built CSS has the SAME HASH (`index-BT3CNU-5.css`) before and after the change - so the warning was the only difference.

L16: **The 346 errors of the suite are the ENVIRONMENT, and the differential proves it.** The migrations use PostgreSQL (`ALTER TABLE ... DROP COLUMN IF EXISTS`) and this machine has SQLite. The same suite at the baseline `683acd7`, in a scratch worktree, gives **1 failed, 269 passed, 13 skipped, 346 errors** - the same 346 - and the candidate gives **0 failed, 278 passed, 12 skipped, 346 errors**. The failure of the baseline is `test_la_superficie_del_cliente_es_publica`, which needs the bundle that the scratch worktree does not have. The seven tests of the design system are the difference in the passed count.

L17: **Sass emits the declarations that come AFTER a mixin with nested rules in a SEPARATE block.** `@include boton-base;` brings the rules of `:focus-visible` and `:disabled`, and what comes after the include lands in its own rule, further down. The compiled stylesheet therefore has `.action-primary` twice: once with the metrics and once with the colours. It is correct CSS, and the parity of the rules caught it before the parity of the computed styles did.

L18: **The markup said one thing and the cascade said another, and the markup was the liar.** The button of the business login declared `action-amber` and rendered GREEN, because the shell's rule is more specific. The fix is on the markup - `action-primary`, which is what it renders and what it should be: the panel of that login is cream, and an amber button on a cream panel is the very thing the comment of the old stylesheet warns about. The rendering does not move at all.

L19: **The change is 780 authored lines, and the budget is 400.** The honest count: the lockfile is generated and does not count, and the migration moves 390 lines that were already there - but a MOVE is a deletion and an addition, and the rule counts both. The unit could not be split: a partial that does not find its tokens does not compile, and the cascade depends on the order of the whole file. The three commits are what CAN be reviewed apart: the dependency, the system, and this document.

L20: Risk: T1 and T2 name item 5 (a dependency and the build that deploys it). The verification was an independent verifier, and its report is the next entry of this log.

L21: **Independent verification: APPROVED, and it found what the author's own probes had missed.** The native review could not run - `immutable_review_transport_unsupported`, the same limitation of the feature before this one - so the verification was an independent verifier with ITS OWN probes, in scratch copies, against the baseline `683acd7`.
  - The first report was **BLOCKED with one blocker**: the amber of the link of the dark card rendered `#ffb739` and rendered `#ffb839` now - ONE unit of green - and that delta was NOT among the enumerated ones. The author's own parity had seen the change of the MECHANISM and had not seen that the VALUE moved.
  - The correction was ONE batch: the fallback of the text of a button stopped reading `--color-surface` - which the dark card re-declares with its own green, and that was a latent trap, not a visible defect - and the enumeration of L7 was completed with D4 and D5.
  - The recheck was **APPROVED with 0 blockers**, and it confirmed what the correction did NOT break: the compiled CSS between the two commits differs in EXACTLY two declarations, the build passes, the 23 tests pass, the resting state still moves only by D1 and D2, and the hovers only by D3 and D4.
  - The verifier also measured what the author's probes had not: the settled `:hover` of the 37 interactive elements, one at a time, and the modal colour of the rendered pixels. That is how the one unit of green was found.
  - **What the verifier taught the author**: measuring the baseline and the candidate in ONE browser session keeps the viewport identical, and two separate sessions produce sixteen phantom deltas in the `clamp(2rem, 4vw, ...)` headings. A token that means "the colour of a surface" is not a safe stand-in for "the colour of the text on it". And a filter over a translucent background MULTIPLIES it, so replacing it with a colour lands a unit away.

L22: **Delivery: `single-pr`, ONE PR against `main`.** The branch carries 1592 changed lines and the review budget is 400, so the cut is of PR and not of commit: the unit could not be split - a partial that does not find its tokens does not compile, and the cascade depends on the order of the whole file. The PR holds the six commits of the branch: the dependency, the system, the document, the correction, the verification report, and this entry. The history reads as one idea, which is how a design system reads.
