import type { InductionPlan } from './api'
import { formatDate } from './helpers'

// The PDF's built-in font knows only Western European letters: write the usual "smart" punctuation
// plainly, and anything else it can't show as "?" rather than garbage.
const PLAIN: Record<string, string> = {
  '‘': "'", '’': "'", '“': '"', '”': '"', '–': '-', '—': '-', '…': '...', '•': '-', ' ': ' ', '→': '->',
}
const plain = (text: unknown) =>
  String(text ?? '').replace(/[‘’“”–—…• →]/g, (c) => PLAIN[c]).replace(/[^\n\x20-\xff]/g, '?')

/** The file name, like the Excel one: induction-plan-<name>-<candidate id>.pdf */
export function planFileName(plan: InductionPlan) {
  const safe = (t: string) => t.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '').toLowerCase()
  return `induction-plan-${[safe(plan.joiner.name), safe(plan.joiner.candidate_id)].filter(Boolean).join('-') || 'joiner'}.pdf`
}

/** One joiner's induction plan as an A4 PDF, downloaded straight away. The PDF library is loaded
 * only now, so it doesn't slow down the rest of COMPASS. */
export async function downloadPlanPdf(plan: InductionPlan) {
  const [{ jsPDF }, { default: autoTable }] = await Promise.all([import('jspdf'), import('jspdf-autotable')])
  const { joiner, induction } = plan
  const doc = new jsPDF({ unit: 'mm', format: 'a4' })
  const margin = 14
  const brand: [number, number, number] = [30, 64, 175]
  // where the last table ended (jspdf-autotable records it on the document)
  const endY = () => (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY

  doc.setFont('helvetica', 'bold').setFontSize(16).setTextColor(20)
  doc.text(plain(`${joiner.name}'s induction plan`), margin, 18)
  doc.setFont('helvetica', 'normal').setFontSize(9).setTextColor(110)
  doc.text(plain(`COMPASS · United Group · ${formatDate(new Date().toISOString().slice(0, 10))}`), margin, 24)

  autoTable(doc, {
    startY: 29,
    theme: 'plain',
    styles: { fontSize: 9, cellPadding: { top: 1, bottom: 1, left: 0, right: 4 } },
    columnStyles: { 0: { fontStyle: 'bold', cellWidth: 32 }, 2: { fontStyle: 'bold', cellWidth: 32 } },
    margin: { left: margin, right: margin },
    body: [
      ['Candidate ID', joiner.candidate_id, 'Date of joining', formatDate(joiner.date_of_joining)],
      ['Department', joiner.department, 'Buddy', joiner.buddy ?? 'Not assigned yet'],
      ['Location', joiner.location, 'Progress', `${induction.done} of ${induction.total} done (${induction.percent}%)`],
    ].map((row) => row.map(plain)),
  })

  let y = endY() + 6
  for (const { week, items } of induction.weeks) {
    if (y > 270) {
      doc.addPage()
      y = 18
    }
    doc.setFont('helvetica', 'bold').setFontSize(11).setTextColor(...brand)
    doc.text(`Week ${week}`, margin, y)
    if (items.length === 0) {
      doc.setFont('helvetica', 'normal').setFontSize(9).setTextColor(110)
      doc.text('Nothing planned.', margin, y + 5)
      y += 12
      continue
    }
    autoTable(doc, {
      startY: y + 2,
      margin: { left: margin, right: margin },
      head: [['Day', 'Time', 'Activity', 'With', 'Done']],
      body: items.map((i) => [i.day, [i.time, i.end_time].filter(Boolean).join(' - '), i.activity, i.owner, i.done ? 'Yes' : 'No'].map(plain)),
      styles: { fontSize: 8.5, cellPadding: 1.8, valign: 'top', lineColor: 210, lineWidth: 0.2 },
      headStyles: { fillColor: [232, 238, 248], textColor: 20, fontStyle: 'bold' },
      columnStyles: { 0: { cellWidth: 20 }, 1: { cellWidth: 24 }, 3: { cellWidth: 32 }, 4: { cellWidth: 13, halign: 'center' } },
    })
    y = endY() + 8
  }

  const pages = doc.getNumberOfPages()
  for (let p = 1; p <= pages; p++) {
    doc.setPage(p)
    doc.setFont('helvetica', 'normal').setFontSize(8).setTextColor(140)
    doc.text(`Page ${p} of ${pages}`, 210 - margin, 290, { align: 'right' })
  }
  doc.save(planFileName(plan))
}
