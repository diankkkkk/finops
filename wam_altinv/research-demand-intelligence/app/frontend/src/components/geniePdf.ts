import { jsPDF } from 'jspdf'

export interface PdfTurn {
  question: string
  answer: string
  sql?: string | null
  columns?: string[] | null
  rows?: string[][] | null
}

/** Strip simple markdown so the answer reads cleanly as plain text in the PDF. */
function stripMarkdown(md: string): string {
  return md
    .replace(/```[\s\S]*?```/g, (m) => m.replace(/```/g, '').trim())
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/\*([^*]+)\*/g, '$1')
    .replace(/^#{1,6}\s*/gm, '')
    .replace(/^\s*[-*]\s+/gm, '• ')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .trim()
}

/** Build and download a readable, white-background PDF of the conversation
 *  thread. Title + timestamp, then each turn: question, answer, generated SQL,
 *  and the result as a simple table. */
export function downloadThreadPdf(turns: PdfTurn[], title: string, fileName: string): void {
  const doc = new jsPDF({ unit: 'pt', format: 'a4' })
  const pageW = doc.internal.pageSize.getWidth()
  const pageH = doc.internal.pageSize.getHeight()
  const margin = 48
  const contentW = pageW - margin * 2
  let y = margin

  const ink = '#1a2230'
  const muted = '#5a6577'
  const rule = '#d7dce4'

  const ensure = (need: number) => {
    if (y + need > pageH - margin) {
      doc.addPage()
      y = margin
    }
  }

  const writeLines = (text: string, size: number, color: string, font: 'normal' | 'bold' = 'normal', lh = 1.4) => {
    doc.setFont('helvetica', font)
    doc.setFontSize(size)
    doc.setTextColor(color)
    const lineH = size * lh
    for (const para of text.split('\n')) {
      const wrapped = doc.splitTextToSize(para === '' ? ' ' : para, contentW)
      for (const ln of wrapped) {
        ensure(lineH)
        doc.text(ln, margin, y)
        y += lineH
      }
    }
  }

  // Title
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(18)
  doc.setTextColor(ink)
  doc.text(title, margin, y)
  y += 24
  doc.setFont('helvetica', 'normal')
  doc.setFontSize(10)
  doc.setTextColor(muted)
  doc.text(new Date().toLocaleString(), margin, y)
  y += 14
  doc.setDrawColor(rule)
  doc.setLineWidth(0.8)
  doc.line(margin, y, pageW - margin, y)
  y += 20

  turns.forEach((t, idx) => {
    ensure(60)
    // Question
    doc.setFont('helvetica', 'bold')
    doc.setFontSize(8)
    doc.setTextColor(muted)
    doc.text(`QUESTION ${idx + 1}`, margin, y)
    y += 14
    writeLines(t.question, 12, ink, 'bold', 1.35)
    y += 8

    // Answer
    const ans = stripMarkdown(t.answer || '')
    if (ans) {
      doc.setFont('helvetica', 'bold')
      doc.setFontSize(8)
      doc.setTextColor(muted)
      ensure(14)
      doc.text('ANSWER', margin, y)
      y += 13
      writeLines(ans, 10.5, ink, 'normal', 1.45)
      y += 8
    }

    // SQL
    if (t.sql) {
      doc.setFont('helvetica', 'bold')
      doc.setFontSize(8)
      doc.setTextColor(muted)
      ensure(14)
      doc.text('GENERATED SQL', margin, y)
      y += 13
      writeLines(t.sql, 8.5, '#2a3340', 'normal', 1.4)
      // monospace-ish: render in courier
      y += 8
    }

    // Result table
    if (t.columns && t.rows && t.rows.length > 0) {
      doc.setFont('helvetica', 'bold')
      doc.setFontSize(8)
      doc.setTextColor(muted)
      ensure(14)
      doc.text('RESULT', margin, y)
      y += 12
      drawTable(doc, t.columns, t.rows, margin, contentW, () => y, (ny) => { y = ny }, ensure)
      y += 10
    }

    // Divider between turns
    if (idx < turns.length - 1) {
      ensure(16)
      doc.setDrawColor(rule)
      doc.setLineWidth(0.5)
      doc.line(margin, y, pageW - margin, y)
      y += 18
    }
  })

  doc.save(fileName)
}

/** Render a simple bordered table, wrapping rows across pages as needed. */
function drawTable(
  doc: jsPDF,
  columns: string[],
  rows: string[][],
  x: number,
  totalW: number,
  getY: () => number,
  setY: (y: number) => void,
  ensure: (need: number) => void,
) {
  const nCols = columns.length
  const colW = totalW / nCols
  const cellPad = 4
  const fontSize = 8
  const lineH = fontSize * 1.25

  const drawRow = (cells: string[], header: boolean) => {
    doc.setFont('helvetica', header ? 'bold' : 'normal')
    doc.setFontSize(fontSize)
    // Wrap each cell, find tallest
    const wrapped = cells.map((c) =>
      doc.splitTextToSize(String(c ?? ''), colW - cellPad * 2),
    )
    const maxLines = Math.max(1, ...wrapped.map((w) => w.length))
    const rowH = maxLines * lineH + cellPad * 2
    ensure(rowH)
    let y = getY()
    if (header) {
      doc.setFillColor('#eef1f6')
      doc.rect(x, y, totalW, rowH, 'F')
    }
    doc.setDrawColor('#d7dce4')
    doc.setLineWidth(0.4)
    doc.setTextColor(header ? '#3a4453' : '#222a36')
    for (let c = 0; c < nCols; c++) {
      const cx = x + c * colW
      doc.rect(cx, y, colW, rowH)
      const lines = wrapped[c]
      let ty = y + cellPad + fontSize * 0.9
      for (const ln of lines) {
        doc.text(ln, cx + cellPad, ty)
        ty += lineH
      }
    }
    setY(y + rowH)
  }

  drawRow(columns, true)
  // Cap rows in the PDF to keep files reasonable; note truncation.
  const maxRows = 40
  const shown = rows.slice(0, maxRows)
  for (const r of shown) drawRow(r, false)
  if (rows.length > maxRows) {
    doc.setFont('helvetica', 'italic')
    doc.setFontSize(7.5)
    doc.setTextColor('#5a6577')
    ensure(12)
    const y = getY()
    doc.text(`… ${rows.length - maxRows} more rows`, x, y + 9)
    setY(y + 14)
  }
}
