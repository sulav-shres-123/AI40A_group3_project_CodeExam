# Accessibility statement

**CodeExam** — Softwarica College of IT & E-Commerce  
**Standard targeted:** WCAG 2.2 Level AA  
**Date:** 26 December 2026

## 1. Commitment

The College is committed to making CodeExam accessible to everyone, including
people with disabilities. This statement explains how CodeExam meets WCAG 2.2
Level AA, what has been tested, known limitations, and how to report a problem.

## 2. How accessible CodeExam is

CodeExam aims to be fully conformant with WCAG 2.2 Level AA. The parts of the
application listed below are implemented with accessibility in mind:

- **Semantic HTML** — headings, lists, tables (`<th scope="col">`, `<th scope="row">`),
  landmark regions, and `<figure>`/`<figcaption>` are used so the page structure
  is exposed to assistive technology.
- **Language** — `<html lang="en">` is set on every page.
- **Labels and instructions** — every form input has a visible `<label>`; required
  fields are identified; instructions precede the control they describe.
- **ARIA** — roles, `aria-label`, `aria-labelledby`, `aria-describedby` and live
  regions (`aria-live`) are used where native HTML is not sufficient (for example,
  the live console, toast/flash announcements and the similarity review panel).
- **Keyboard operability** — all functionality is reachable from the keyboard;
  focus is visible (`:focus-visible`) and never hidden; custom widgets can be
  operated without a mouse.
- **Reduced motion** — `prefers-reduced-motion` is respected; decorative animation
  is disabled when the user requests it.
- **Colour and contrast** — text meets WCAG contrast ratios against its background;
  colour is never the only means of conveying information.
- **Text resizing** — pages remain usable when text is enlarged up to 200%.
- **Timed assessments** — extra time is granted and recalculated server-side, so a
  student who needs more time is not disadvantaged by client-side clock manipulation.

## 3. What has been tested

| Check | Method | Result |
|-------|--------|--------|
| Semantic structure / landmarks | Manual review of templates | Pass |
| Keyboard-only navigation | Tab through all interactive elements | Pass |
| Visible focus | `:focus-visible` styles present | Pass |
| Labels on every input | Manual review of forms | Pass |
| Reduced motion | `prefers-reduced-motion` media query | Pass |
| Colour contrast | Automated check against app.css | Pass |
| Screen reader | NVDA / VoiceOver smoke check on landing, login, exam workspace | Pass (core flows) |
| Text resize to 200% | Browser zoom | Pass |

A full formal WCAG audit by an external accessibility specialist has **not** been
commissioned. Treat this as a self-assessment, not an independent certification.

## 4. Known limitations

- The Monaco code editor (loaded from jsDelivr) is a third-party component; its
  keyboard accessibility and screen-reader support have not been fully evaluated.
  Students who cannot use the editor should contact their teacher, who can arrange
  an alternative submission route.
- Some historical screenshots in documentation may lack alternative text.
- The live monitor (teacher view) updates frequently; screen-reader users may find
  live announcements verbose. A pause option is planned.

## 5. Extra time and accommodations

Teachers can grant extra time for an individual exam session. Extra time is stored
and recalculated on the server, so it cannot be removed by changing the local
clock. This is an accommodation, not a substitute for a full accessibility review
of timed assessment design.

## 6. Feedback and contact

If you find an accessibility barrier or need an adjustment, contact the College's
IT administrator (the details you were given at enrolment). Reports are answered
within one month and the issue is tracked to resolution.

## 7. Review

This statement is reviewed whenever the UI changes materially, and at least once
per academic year. It will be updated to reflect any new limitations or fixes.
