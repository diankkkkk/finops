/**
 * Extract text from a PDF in the browser using pdfjs-dist.
 *
 * Runs client-side at upload time so ANY document the user drops can be
 * sanitized (its text travels with the upload). Returns '' on anything the
 * parser can't read (scanned/image-only PDFs, non-PDF files), so the caller
 * falls back to the server's baked-in demo text by filename.
 *
 * pdfjs is imported LAZILY (dynamic import inside the function) so a failure
 * to initialise the library can never crash app startup — it only affects the
 * one upload that needed it. The views are eagerly imported at boot, so a
 * top-level pdfjs import here would blank the whole app if it threw.
 */
export async function extractPdfText(file: File): Promise<string> {
  if (!file.name.toLowerCase().endsWith('.pdf')) return '';
  try {
    const pdfjs = await import('pdfjs-dist');
    const workerUrl = (await import('pdfjs-dist/build/pdf.worker.min.mjs?url')).default;
    pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

    const buf = await file.arrayBuffer();
    const doc = await pdfjs.getDocument({ data: buf }).promise;
    const parts: string[] = [];
    for (let p = 1; p <= doc.numPages; p++) {
      const page = await doc.getPage(p);
      const content = await page.getTextContent();
      const line = content.items
        .map((it) => ('str' in it ? (it as { str: string }).str : ''))
        .join(' ')
        .replace(/\s+/g, ' ')
        .trim();
      if (line) parts.push(line);
    }
    return parts.join('\n');
  } catch {
    return '';
  }
}
