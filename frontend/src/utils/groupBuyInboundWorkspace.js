// Keep unresolved purchase lines first without changing the receipt's source order.
export function receiptLineStage(row, ready = false) {
  if (row.status === 'confirmed') return 'confirmed'
  if (row.status === 'excluded') return 'excluded'
  if (row.status === 'gift') return 'sample'
  return ready ? 'ready' : 'unmatched'
}

export function sortReceiptLines(rows, stage) {
  const rank = { unmatched: 0, ready: 1, confirmed: 2, excluded: 3, sample: 4 }
  return [...rows].sort((a, b) => rank[stage(a)] - rank[stage(b)])
}

export function canReleaseReceiptLine(row) {
  return ['confirmed', 'excluded'].includes(row.status) || !!row.reason?.includes('解除')
}

export function selectedReceiptActions(rows, ready) {
  return {
    confirm: rows.filter(ready),
    release: rows.filter(canReleaseReceiptLine),
    exclude: rows.filter(row => ['pending', 'ready'].includes(row.status) && !canReleaseReceiptLine(row)),
  }
}
