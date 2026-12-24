export const fiveStages = {
  five: '五强', upper: '胜者组', lower: '败者组',
  breakout: '突围挑战赛', ticket: '决赛资格赛', final: '总决赛',
}

export const isFive = t => t?.qualification_mode === 'five-bye'
export const reportable = m => m.stage === 'semi' || Object.hasOwn(fiveStages, m.stage)

export function sourceId(t, source) {
  const [kind, id] = source.split(':')
  if (kind === 'team') return id
  const match = t.matches.find(m => m.id === id)
  if (!match?.winner) return
  if (kind === 'winner') return match.winner
  if (kind === 'loser') return match.sources.map(s => sourceId(t, s)).find(team => team !== match.winner)
}
