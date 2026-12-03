// Stub for jsPDF's optional browser deps (html2canvas / canvg / dompurify).
// We build PDFs from structured text via jsPDF only — never jsPDF.html() — so
// these are never loaded at runtime. Aliasing them here keeps them out of the
// bundle (and avoids minified-code false positives in secret scanners).
export default {}
