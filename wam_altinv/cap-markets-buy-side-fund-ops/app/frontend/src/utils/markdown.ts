export function applyInline(text: string): string {
  return text
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    // Italics: single-asterisk spans, but not the ** already consumed above.
    // Requires non-asterisk content so it won't match empty/bold remnants.
    .replace(/\*([^*\n]+?)\*/g, '<em>$1</em>')
    .replace(/`(.+?)`/g, '<code class="bg-acorn-50 text-acorn-700 px-1 rounded text-xs">$1</code>');
}

function isTableRow(line: string): boolean {
  return line.startsWith('|') && line.endsWith('|') && line.includes('|');
}

function isSeparatorRow(line: string): boolean {
  return /^\|[\s\-:|]+\|$/.test(line);
}

function parseTableCells(line: string): string[] {
  return line.split('|').slice(1, -1).map(c => c.trim());
}

function renderTable(rows: string[]): string {
  if (rows.length < 2) return rows.map(r => `<p class="text-sm text-gray-700 mb-1">${applyInline(r)}</p>`).join('\n');

  const headerCells = parseTableCells(rows[0]);
  // Skip separator row (row index 1 if it matches ---/---)
  const hasSep = rows.length > 1 && isSeparatorRow(rows[1]);
  const bodyStart = hasSep ? 2 : 1;

  let html = '<div class="overflow-x-auto my-2"><table class="min-w-full text-sm border border-gray-200 rounded">';
  html += '<thead><tr>';
  for (const cell of headerCells) {
    html += `<th class="table-header">${applyInline(cell)}</th>`;
  }
  html += '</tr></thead><tbody>';
  for (let i = bodyStart; i < rows.length; i++) {
    if (isSeparatorRow(rows[i])) continue;
    const cells = parseTableCells(rows[i]);
    html += '<tr>';
    for (let j = 0; j < cells.length; j++) {
      const isNumeric = /^[\$\-\d.,%()+]+$/.test(cells[j].trim());
      html += `<td class="${isNumeric ? 'table-cell-num' : 'table-cell'}">${applyInline(cells[j])}</td>`;
    }
    html += '</tr>';
  }
  html += '</tbody></table></div>';
  return html;
}

export function renderMarkdown(md: string): string {
  const lines = md.split('\n');
  const html: string[] = [];
  let inList = false;
  let tableBuffer: string[] = [];

  for (const line of lines) {
    const trimmed = line.trim();

    // Accumulate table rows
    if (isTableRow(trimmed)) {
      if (inList) { html.push('</ul>'); inList = false; }
      tableBuffer.push(trimmed);
      continue;
    }
    // Flush any accumulated table
    if (tableBuffer.length > 0) {
      html.push(renderTable(tableBuffer));
      tableBuffer = [];
    }

    if (!trimmed) continue;

    if (trimmed === '---' || trimmed === '***') {
      if (inList) { html.push('</ul>'); inList = false; }
      html.push('<hr class="my-3 border-t border-gray-200" />');
      continue;
    } else if (/^\d+\.\s/.test(trimmed)) {
      if (inList) { html.push('</ul>'); inList = false; }
      const text = trimmed.replace(/^\d+\.\s/, '');
      html.push(`<p class="text-sm text-gray-700 mb-1 ml-4">${applyInline(text)}</p>`);
    } else if (trimmed.startsWith('### ')) {
      if (inList) { html.push('</ul>'); inList = false; }
      html.push(`<h4 class="text-base font-bold text-acorn-700 mt-4 mb-1">${applyInline(trimmed.slice(4))}</h4>`);
    } else if (trimmed.startsWith('## ')) {
      if (inList) { html.push('</ul>'); inList = false; }
      html.push(`<h3 class="text-lg font-bold text-acorn-800 mt-5 mb-1">${applyInline(trimmed.slice(3))}</h3>`);
    } else if (trimmed.startsWith('# ')) {
      if (inList) { html.push('</ul>'); inList = false; }
      html.push(`<h2 class="text-xl font-bold text-acorn-900 mt-6 mb-2">${applyInline(trimmed.slice(2))}</h2>`);
    } else if (trimmed.startsWith('- ')) {
      if (!inList) { html.push('<ul class="space-y-0.5 my-1">'); inList = true; }
      html.push(`<li class="ml-4 text-sm text-gray-700 leading-relaxed">${applyInline(trimmed.slice(2))}</li>`);
    } else if (trimmed.startsWith('> ')) {
      if (inList) { html.push('</ul>'); inList = false; }
      html.push(`<blockquote class="border-l-2 border-acorn-300 pl-3 text-sm italic text-gray-600 my-2">${applyInline(trimmed.slice(2))}</blockquote>`);
    } else {
      if (inList) { html.push('</ul>'); inList = false; }
      html.push(`<p class="text-sm text-gray-700 mb-1">${applyInline(trimmed)}</p>`);
    }
  }
  // Flush trailing table
  if (tableBuffer.length > 0) html.push(renderTable(tableBuffer));
  if (inList) html.push('</ul>');
  return html.join('\n');
}

export function calcMom(current: number, prev: number | null | undefined): number | undefined {
  if (prev === undefined || prev === null || prev === 0) return undefined;
  return ((current - prev) / prev) * 100;
}
