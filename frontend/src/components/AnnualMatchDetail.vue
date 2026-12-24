<script setup>
import { reportable } from '../utils/annualFive'
import { computed, ref } from 'vue'
import { annualOpeningSchedule } from '../utils/annualOpeningSchedule'

const props = defineProps(['match', 'teams', 'showNames', 'roles'])
const schedule = computed(() => annualOpeningSchedule(props.match))
const reports = computed(() => props.showNames ? props.match.reports || [] : [])
const game = ref(reports.value[0]?.game || 0)
const report = computed(() => reports.value.find(r => r.game === game.value))
const rows = computed(() => report.value?.players.map((row,i) => ({
  ...row, name:props.teams[Math.floor(i/5)]?.players[i%5]?.name
})) || [])
const lineup = computed(() => props.roles.map(role => ({
  role, players:props.teams.map(t => t?.players.find(p => p.role === role))
})))
const awards = computed(() => {
  if (!report.value) return []
  const winner = props.teams.findIndex(t => t.id === report.value.winner)
  const mvp = rows.value.slice(winner*5,winner*5+5).find(r=>r.mvp)
  const best = (label,key,unit) => {
    const max = Math.max(...rows.value.map(r=>r[key]))
    return [label,rows.value.filter(r=>r[key]===max).map(r=>r.name).join('、'),max+unit]
  }
  return [
    ['胜方 MVP',mvp?.name || '—',mvp ? mvp.hero+' · '+mvp.rating.toFixed(1) : ''],
    best('最高输出','damage','k'), best('最高承伤','taken','k'), best('最高参团','participation','%')
  ]
})
const bans = computed(() => props.match.bans.filter(b=>b.red.length || b.blue.length))
function resultClass(index) {
  const id = props.teams[index]?.id
  if (!props.match.winner || !id) return ''
  return id === props.match.winner ? 'won' : 'lost-side'
}
const ready = computed(() => props.teams.every(Boolean))
</script>
<template>
  <section class="detail">
    <header>
      <span v-if="schedule">{{ schedule.label }} 18:30 · </span>{{ match.winner ? '已结束' : match.score_a || match.score_b ? '进行中' : ready ? '待开赛' : '等待对阵' }}
      <div class="duel">
        <strong :class="resultClass(0)">{{ teams[0]?.name || '待定' }}</strong>
        <b v-if="match.score_a || match.score_b"><span :class="resultClass(0)">{{ match.score_a }}</span> : <span :class="resultClass(1)">{{ match.score_b }}</span></b>
        <b v-else>VS</b>
        <strong :class="resultClass(1)">{{ teams[1]?.name || '待定' }}</strong>
      </div>
    </header>
    <nav v-if="reports.length">
      <button :aria-pressed="game===0" @click="game=0">双方阵容</button>
      <button v-for="r in reports" :key="r.game" :aria-pressed="game===r.game" @click="game=r.game">第 {{ r.game }} 局</button>
    </nav>
    <template v-if="report">
      <p>{{ teams.find(t=>t.id===report.winner)?.name }} 队获胜　·　用时 {{ report.duration }}</p>
      <div class="awards">
        <div v-for="[label,name,value] in awards" :key="label"><small>{{ label }}</small><strong>{{ name }}</strong>{{ value }}</div>
      </div>
      <div class="stats">
        <table v-for="(team,i) in teams" :key="team.id">
          <thead><tr><th>{{ team.name }} 队 · {{ rows.slice(i*5,i*5+5).reduce((sum,r)=>sum+r.kills,0) }} 击杀</th><th>击杀 / 死亡 / 助攻</th><th>评分</th><th>输出</th><th>承伤</th><th>经济</th><th>参团</th></tr></thead>
          <tbody><tr v-for="(row,j) in rows.slice(i*5,i*5+5)" :key="j">
            <td><b>{{ row.name }}</b><em v-if="row.mvp">MVP</em><small>{{ row.hero }}</small></td>
            <td>{{ row.kills }} / {{ row.deaths }} / {{ row.assists }}</td>
            <td data-label="评分"><b>{{ row.rating.toFixed(1) }}</b></td><td data-label="输出">{{ row.damage }}k</td><td data-label="承伤">{{ row.taken }}k</td><td data-label="经济">{{ row.gold }}</td><td data-label="参团">{{ row.participation }}%</td>
          </tr></tbody>
        </table>
      </div>
    </template>
    <template v-else>
      <p v-if="!showNames">队员姓名未公开</p>
      <div v-else-if="teams.some(Boolean)" v-for="line in lineup" :key="line.role" class="duel line">
        <span :class="resultClass(0)"><em class="captain-tag" v-if="line.players[0]?.is_captain">队长</em>{{ line.players[0]?.name || '待定' }}</span>
        <small>{{ line.role }}</small>
        <span :class="resultClass(1)">{{ line.players[1]?.name || '待定' }}<em class="captain-tag" v-if="line.players[1]?.is_captain">队长</em></span>
      </div>
      <p v-if="showNames && reportable(match) && !reports.length">战报待发布 · 赛后可逐局查看 MVP、输出和承伤</p>
    </template>
    <details v-if="bans.length"><summary>逐局禁用英雄</summary><p v-for="b in bans" :key="b.game">第 {{ b.game }} 局 · 红方 {{ b.red.join('、') || '无' }} ／ 蓝方 {{ b.blue.join('、') || '无' }}</p></details>
  </section>
</template>
<style scoped>
.detail { color:#413a42; font-variant-numeric:tabular-nums; max-height:72dvh; overflow:auto; scrollbar-width:thin; overscroll-behavior:contain }
header { background:var(--event-highlight); padding:16px 0; text-align:center; border-radius:12px; color:#695e67; font-size:13px }
.duel { display:grid; grid-template-columns:1fr 23% 1fr; align-items:center; text-align:center; overflow-wrap:anywhere }
header .duel { font-size:26px; margin-top:10px; color:#423941 }
header strong { font-size:30px }
header .won { color:#30634f }
.line { border-bottom:1px solid var(--event-control-border); padding:15px 0; font-weight:600; font-size:16px }
small,p { font-weight:400; color:#70636c; font-size:13px; text-align:center }
em { font-style:normal; display:inline-block; font-size:10px; color:#815324; background:#eee0cb; padding:1px 4px; border-radius:4px; margin:0 4px }
nav { display:flex; justify-content:center; flex-wrap:wrap; gap:6px; margin:14px auto }
button { border:0; border-radius:6px; padding:8px 12px; background:transparent; cursor:pointer; color:inherit }
button[aria-pressed=true],button:hover { background:var(--event-control-accent); color:#fff }
.awards { display:grid; grid-template-columns:repeat(4,1fr); gap:8px }
.awards div { padding:12px 4px; text-align:center; background:var(--event-board); border-radius:8px; font-size:12px; overflow-wrap:anywhere }
.awards div:first-child { background:#efe1ce }
.awards strong { display:block; margin:6px 0; font-size:16px }
.stats { overflow-x:auto; scrollbar-width:thin }
table { width:100%; min-width:595px; border-collapse:collapse; font-size:13px; text-align:right; margin-top:14px }
th,td { padding:7px; border-bottom:1px solid var(--event-control-border) }
th { background:var(--event-board); font-size:12px }
th:first-child,td:first-child { text-align:left; width:23% }
td small { display:block; text-align:left; font-size:11px }
details { margin:16px 0; cursor:pointer }
@media(max-width:600px){
  .awards { grid-template-columns:repeat(2,1fr) }
  .line { font-size:14px }
  table,tbody { display:block; min-width:0 }
  thead,thead tr,th:first-child { display:block; width:auto }
  th:not(:first-child) { display:none }
  tbody tr { display:grid; grid-template-columns:repeat(4,1fr); align-items:center; padding:8px 0; border-bottom:1px solid var(--event-control-border) }
  td,td:first-child { padding:3px; border:none; width:auto; text-align:center }
  td:first-child { grid-column:span 2; text-align:left }
  td small { display:inline; margin-left:4px }
  td:nth-child(2) { white-space:nowrap }
  td:nth-child(n+3)::before { content:attr(data-label); display:block; font-size:10px; color:#736472 }
  td:nth-child(3)::before { display:inline; margin-right:4px }
  td:nth-child(2)::before { content:'击杀/死亡/助攻'; display:block; font-size:10px; color:#736472 }
}
</style>
