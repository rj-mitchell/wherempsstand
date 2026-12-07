// Where They Stand family kit (2.11.0): print every closed <details> open, and close it again afterwards, for
// browsers that can't open them in CSS (family.css, @media print, ::details-content). A site that already loads a
// script includes this one too (family/README.md, "Printing"); a site without scripts needs nothing, and the CSS does
// what it can. No dependencies, no network, nothing kept.
(() => {
  const mark = "data-wts-print-opened";
  addEventListener("beforeprint", () => {
    for (const d of document.querySelectorAll("details:not([open])")) { d.setAttribute(mark, ""); d.open = true; }
  });
  addEventListener("afterprint", () => {
    for (const d of document.querySelectorAll(`details[${mark}]`)) { d.removeAttribute(mark); d.open = false; }
  });
})();
