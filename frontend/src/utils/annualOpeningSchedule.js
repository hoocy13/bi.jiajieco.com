// The published order uses the existing match IDs so scores and advancement stay linked.
const openingDays = [
  { date: '2026-12-02', ids: ['A5', 'A6', 'A9'] },
  { date: '2026-12-03', ids: ['A1', 'A2', 'A3', 'A4', 'A7', 'A8'] },
]

// Bind dates and room assignments to the confirmed draw.
const secondRound = {
  B1: ['2026-12-15', 1, 'winner:P1,winner:A8', ['梧颜小会议室', '一楼小会议室']],
  B5: ['2026-12-15', 2, 'winner:A9,winner:A7', ['走廊大会议室', '销售办公室']],
  B4: ['2026-12-15', 3, 'winner:A5,winner:A1', ['一楼大会议室', '茶水间']],
  B2: ['2026-12-18', 1, 'winner:A6,winner:A2', ['走廊大会议室', '一楼大会议室']],
  B3: ['2026-12-21', 1, 'winner:A3,winner:A4', ['走廊大会议室', '一楼大会议室']],
}

export function annualOpeningSchedule(match) {
  if (match.stage === 'opening') {
    for (const { date, ids } of openingDays) {
      const index = ids.indexOf(match.id)
      if (index >= 0) return { date, label: date.slice(5).replace('-', '/'), order: index + 1 }
    }
  }
  if (match.stage === 'playin' && match.id === 'P1') {
    return { date: '2026-12-08', label: '12/08', order: 1 }
  }
  if (match.stage === 'second' && Object.hasOwn(secondRound, match.id)) {
    const [date, order, sources, rooms] = secondRound[match.id]
    if (match.sources?.join(',') === sources) {
      return { date, label: date.slice(5).replace('-', '/'), order, rooms }
    }
  }
  return null
}

export function compareAnnualOpeningSchedule(a, b) {
  const first = annualOpeningSchedule(a)
  const second = annualOpeningSchedule(b)
  if (!first || !second) return Number(!first) - Number(!second)
  return first.date.localeCompare(second.date) || first.order - second.order
}
