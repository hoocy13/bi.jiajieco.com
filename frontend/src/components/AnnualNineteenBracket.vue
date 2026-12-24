<script setup>
import { isFive, fiveStages } from '../utils/annualFive'
import AnnualBracketLineup from './AnnualBracketLineup.vue'
import { computed } from 'vue'
import { annualOpeningSchedule, compareAnnualOpeningSchedule } from '../utils/annualOpeningSchedule'
import { hasSemifinalDraw } from '../utils/annualFinalists'
const props=defineProps({tournament:Object,resolve:Function,status:Function,score:Function,screen:Boolean,busy:Boolean,lineupStage:String,publicView:Boolean})
const emit=defineEmits(['open','bye'])
const five = computed(() => isFive(props.tournament))
const positions = {
  G1: [2, 170], G2: [2, 405], W1: [3, 170], L1: [3, 405],
  X1: [4, 530], X2: [4, 300], F1: [5, 360],
}
const opening = computed(() => props.tournament.matches
  .filter(m => ['opening','playin'].includes(m.stage)).sort(compareAnnualOpeningSchedule))
const compact = computed(() => five.value && opening.value.length === 10 && opening.value.every(m => m.winner))
const fiveDrawn = computed(() => compact.value && props.tournament.qualification_slots?.length === 5)
const bye = computed(() => props.resolve(props.tournament.matches.find(m => m.id === 'X1')?.sources[1] || 'team:pending'))
const stages = computed(() => [
{key:'opening',name:'19进10',bo:3},{key:'second',name:'10进5',bo:3},...(five.value ? [
  {key:'five',name:'五强',bo:5}, {key:'groups',name:'胜败分组',bo:5},
  {key:'challenge',name:'突围晋级',bo:5}, {key:'final',name:'总决赛',bo:5},
] : [{key:'semi',name:'半决赛',bo:5},{key:'final',name:'决赛',bo:5}])])
const step = computed(() => fiveDrawn.value ? 185 : compact.value ? 180 : five.value ? 1000/6 : 220)
const half = computed(() => fiveDrawn.value ? 79 : compact.value ? 74 : five.value ? 70 : 85)

function lineupSides(match) {
  if (fiveDrawn.value && positions[match.id]) {
    if (props.publicView && !props.lineupStage) return []
    const sides = match.sources.map(props.resolve)
    return sides.every(team => team.id) ? sides : []
  }
  return props.lineupStage === match.stage ? match.sources.map(props.resolve) : []
}
const nodes = computed(() => stages.value.flatMap((stage, column) => {
  const matches = column===0 ? opening.value : props.tournament.matches
    .filter(m => five.value && positions[m.id] ? positions[m.id][0]===column : m.stage===stage.key)
    .sort(compareAnnualOpeningSchedule)
  const shortColumns = fiveDrawn.value ? 2 : compact.value ? 1 : 0
  const short = column < shortColumns
  const shortStep = fiveDrawn.value ? 80 : 100
  const x = short ? (column+.5)*shortStep : shortColumns*shortStep+(column-shortColumns+.5)*step.value
  return matches.map((match,i) => ({
    match, column, x, short, edge:short ? (fiveDrawn.value ? 28 : 34) : half.value,
    sides:short ? [] : lineupSides(match),
    schedule:short ? null : annualOpeningSchedule(match),
    y:five.value && positions[match.id] ? positions[match.id][1]
      : column===0 ? 45+i*70 : column===1 ? (compact.value ? 80+i*140 : 100+i*130)
      : stage.key==='semi' ? 230+i*280 : 370,
  }))
}))
const hasLineup = node => node.sides.some(team => team.players?.length)
const paths = computed(() => {
  const map = Object.fromEntries(nodes.value.map(n => [n.match.id,n]))
  const result = []
  const edge = half.value
  // Draw one common vertical spine between rounds that are randomly paired.
  function connect(inputs, outputs) {
    if (!inputs.length || !outputs.length) return
    const trunk = (inputs[0].x+inputs[0].edge+outputs[0].x-outputs[0].edge)/2
    const ys = [...inputs,...outputs].map(n=>n.y)
    result.push(`M${trunk} ${Math.min(...ys)}V${Math.max(...ys)}`)
    for (const n of inputs) result.push(`M${n.x+n.edge} ${n.y}H${trunk}`)
    for (const n of outputs) result.push(`M${trunk} ${n.y}H${n.x-n.edge}`)
  }
  const column = i => nodes.value.filter(n=>n.column===i)
  if (five.value) {
    const {G1,G2,W1,L1,X1,X2,F1}=map
    const idle={x:G1.x,y:625,edge}
    connect(column(0),column(1))
    connect(column(1),[G1,G2,idle])
    connect([G1,G2],[W1,L1])
    const split=(W1.x+X2.x)/2
    const join=(X2.x+F1.x)/2
    result.push(
      `M${W1.x+edge} ${W1.y}H${join}V${F1.y} M${join} ${X2.y}H${X2.x+edge}`,
      `M${join} ${F1.y}H${F1.x-edge}`,
      `M${split} ${W1.y}V${X2.y}H${X2.x-edge}`,
      `M${L1.x+edge} ${L1.y}H${split}V${idle.y}H${idle.x+edge}`,
      `M${split} ${X1.y}H${X1.x-edge}`,
    )
  } else {
    for (const n of nodes.value) for (const source of n.match.sources) {
      const [kind,key]=source.split(':')
      const from=map[key]
      if (!from || kind!=='winner') continue
      result.push(`M${from.x+edge} ${from.y}H${(from.x+n.x)/2}V${n.y}H${n.x-edge}`)
    }
    if(hasSemifinalDraw(props.tournament)) connect(column(1),column(2))
  }
  return [...new Set(result)]
})
const extraMatches=computed(()=>props.tournament.matches.filter(m=>m.stage==='qualifier'))
const extraName=m=>m.stage==='playin'?'突围挑战赛':props.tournament.qualification_mode==='four-paired'?`四强突围赛 · 第${m.number}组`:'四强突围赛'
const fourPending=computed(()=>props.tournament.qualification_mode==='four-paired'&&props.tournament.matches.filter(m=>m.stage==='qualifier').every(m=>m.winner))
const champion=computed(()=>props.tournament.teams.find(t=>t.id===props.tournament.matches.find(m=>m.stage==='final')?.winner))
function sideName(source) {
  const team = props.resolve(source)
  if (!five.value || team.id) return team.name
  return ({
    'winner:G1':'第 1 场胜者', 'winner:G2':'第 2 场胜者',
    'loser:G1':'第 1 场败者', 'loser:G2':'第 2 场败者',
    'winner:W1':'胜者组胜者', 'loser:W1':'胜者组败者',
    'winner:L1':'败者组胜者', 'winner:X1':'突围赛胜者', 'winner:X2':'资格赛胜者',
  })[source] || team.name
}
const nodeName=node=>five.value && positions[node.match.id] ? (node.match.stage==='five' ? '五强 · 第'+node.match.number+'场' : fiveStages[node.match.stage]) : node.match.stage==='playin'?'首轮突围':stages.value[node.column].name

</script>
<template><div class="nineteen-board" :class="{'five-board':five,compact,'five-drawn':fiveDrawn}">
  <div v-if="!five && !publicView" class="flow">19队 → 10队 → 5队 → 正式四强 → 冠军</div>
  <div class="nineteen-scroll"><div class="nineteen-canvas" :class="{ 'with-lineups': nodes.some(hasLineup), 'opening-lineups': lineupStage==='opening', 'second-lineups': lineupStage==='second', 'playin-lineups': lineupStage==='playin' }"><div class="nineteen-labels"><div v-for="stage in stages" :key="stage.key"><b>{{stage.name}}</b><small>BO{{stage.bo}}</small></div></div><div class="nineteen-tree" :style="{'--half-gap': ((positions.X1[1]-positions.X2[1])/1440*100)+'cqh'}"><svg viewBox="0 0 1000 720" preserveAspectRatio="none" aria-hidden="true"><path v-for="(path,i) in paths" :key="i" :d="path" /></svg><button v-for="node in nodes" :key="node.match.id" class="nineteen-match" :class="{ 'score-only': node.short, 'link-up':node.match.id==='X1', 'link-down':node.match.id==='X2', scored: node.match.score_a || node.match.score_b }" :style="{left: `${(node.x-node.edge)/10}%`,width:`${node.edge/5}%`,top:`${node.y/720*100}%`}" :aria-label="`${nodeName(node)} ${node.match.id}`" @click="emit('open',node.match.id)"><header v-if="!node.short"><span>{{nodeName(node)}}</span><small>{{status(node.match)}}</small></header><time v-if="node.schedule" :datetime="node.schedule.date + 'T18:30:00+08:00'">{{node.schedule.label}} 18:30</time>
  <AnnualBracketLineup v-if="hasLineup(node)" :match="node.match" :sides="node.sides" :score="score" />
  <template v-else><div v-for="(source,i) in node.match.sources" :key="i" :class="{winner:node.match.winner&&resolve(source).id===node.match.winner,loser:node.match.winner&&resolve(source).id!==node.match.winner}"><span :class="{ 'pending-team': five && !resolve(source).id }">{{node.match.stage==='breakout' && i===1 && !bye.id ? '轮空队' : sideName(source)}}</span><b>{{score(node.match,i)}}</b></div></template><span v-if="node.match.stage==='qualifier'&&!tournament.qualification_slots?.length" class="qualify-action">第四、第五名 · 对阵待填写</span><span v-if="node.match.stage==='playin'&&node.match.sources[1]==='loser:pending'" class="qualify-action">轮空队 vs 1:2败队 · 待填写</span></button><aside v-if="five" class="five-bye">
    <header>五强轮空队</header>
    <strong>{{bye.id ? bye.name : '待抽签'}}</strong>
    <div v-if="(!publicView || lineupStage) && bye.players?.length" class="bye-members">
      <span v-for="p in bye.players" :key="p.id">{{p.name}}</span>
    </div>

  </aside>
  <div class="nineteen-champion"><svg viewBox="0 0 48 48" aria-hidden="true"><path d="M14 7h20v10c0 9-4 15-10 15s-10-6-10-15V7Z M14 11H7v7c0 6 4 9 10 9 M34 11h7v7c0 6-4 9-10 9 M24 32v8 M16 42h16" /></svg><small>冠军</small><strong>{{champion?.name || '待定'}}</strong></div></div></div></div><button v-if="!screen&&!tournament.bye_team_id" class="bye-choice" @click="emit('bye')">选择轮空队</button><div v-if="!five" class="extra-matches"><button v-for="match in extraMatches" :key="match.id" class="extra-match" :aria-label="`${extraName(match)} ${match.id}`" @click="emit('open',match.id)"><header><b>{{extraName(match)}}</b><small>BO{{match.best_of}} · {{status(match)}}</small></header>
  <AnnualBracketLineup v-if="lineupSides(match).some(t=>t.players?.length)" :match="match" :sides="lineupSides(match)" :score="score" />
  <template v-else><div v-for="(source,side) in match.sources" :key="side" class="extra-side" :class="{winner:match.winner&&resolve(source).id===match.winner,loser:match.winner&&resolve(source).id!==match.winner}"><span :title="resolve(source).name">{{resolve(source).name}}</span><b>{{score(match,side)}}</b></div></template></button></div><div v-if="tournament.qualification_mode==='four-paired'" class="final-seat-pending">{{fourPending?'最后席位待确认':'四队两组 · BO3'}}</div></div></template>
<style scoped>
.nineteen-board{padding:24px;border:1px solid #365571;border-radius:12px;background:linear-gradient(120deg,#10263bf2,#0b1829e8);color:#e8f3fc}.flow{font-size:13px;color:#a1cbe9;padding-bottom:24px;border-bottom:1px solid #ffffff15}.nineteen-canvas{min-width:800px}.nineteen-scroll{overflow-x:auto}.nineteen-labels{display:grid;grid-template-columns:repeat(4,1fr);width:88%;padding:28px 0 18px;text-align:center}.nineteen-labels>div{position:relative}.nineteen-labels>div:not(:last-child)::after{content:"→";position:absolute;right:-8px;color:#7695ad}.extra-matches{display:grid;grid-template-columns:repeat(2,minmax(0,320px));justify-content:center;gap:14px;padding-top:18px;margin-top:12px;border-top:1px solid #ffffff12}.extra-match{min-width:0;padding:11px 15px;border:1px solid #36526a;border-radius:6px;background:#10263b80;color:inherit;text-align:left;cursor:pointer;transition:background .2s,border-color .2s}.extra-match header{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:9px}.extra-match header b{font-size:12px;font-weight:600}.extra-match header small{color:#8ba7bc;font-size:10px;white-space:nowrap}.extra-scoreline{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);gap:12px;align-items:center;font-size:13px;line-height:1.6}.extra-scoreline span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.extra-scoreline span:last-child{text-align:right}.extra-scoreline b{font-size:14px;color:#c9e4f7;font-variant-numeric:tabular-nums}.extra-scoreline em{font-style:normal;color:#7595ae;margin:0 5px}.extra-match:hover{border-color:#6c9fbe;background:#16314a}.extra-match:focus-visible{outline:2px solid #8dc9ef;outline-offset:3px}@media(max-width:600px){.extra-matches{grid-template-columns:minmax(0,360px);gap:10px}}
.nineteen-labels small{margin-left:8px;color:#8bacc5;font-size:10px}.nineteen-tree{position:relative;height:1050px}.nineteen-tree>svg{position:absolute;width:100%;height:100%;inset:0;pointer-events:none}.nineteen-champion{position:absolute;left:89%;width:11%;top:51.39%;transform:translateY(-50%);display:flex;align-items:center;flex-direction:column;gap:9px;text-align:center;color:#e4bd70}.nineteen-champion svg{width:48px;height:48px;fill:none;stroke:currentColor;stroke-width:1.5}.nineteen-champion small{font-size:11px}.nineteen-champion strong{font-size:15px;overflow-wrap:anywhere}.nineteen-tree>svg path{fill:none;stroke:#42617b;stroke-width:1;vector-effect:non-scaling-stroke}.nineteen-match{position:absolute;width:17%;padding:11px;border:1px solid #42617b;border-radius:7px;background:#102b43;color:inherit;transform:translateY(-50%);text-align:left;cursor:pointer}.nineteen-match header{display:flex;justify-content:space-between;gap:5px;font-size:10px;color:#92aec4;margin-bottom:9px}.nineteen-match header small{font-size:9px}.nineteen-match>div{display:flex;justify-content:space-between;gap:8px;font-size:13px;line-height:1.8}.nineteen-match>div span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.nineteen-match .winner{color:#cdeebc}.nineteen-match:hover{border-color:#9cd6ff}.nineteen-bye{position:absolute;left:2.5%;top:93.75%;width:17%;transform:translateY(-50%);box-sizing:border-box;border:1px solid #42617b;border-radius:7px;background:#102b43;padding:12px;display:flex;flex-direction:column;gap:6px}.nineteen-bye small,.nineteen-bye span{font-size:10px;color:#b9cbd8}.qualify-action{display:block;font-size:10px;color:#a5d7fa;margin-top:9px;border-top:1px solid #ffffff18;padding-top:7px}.qualify-action[aria-disabled=true]{color:#71869b}
</style>

<style scoped>.bye-choice{border:1px solid #57778c;background:#20394d;color:#d3e9fb;border-radius:4px;font:inherit;font-size:11px;padding:6px;cursor:pointer}</style>

<style scoped>.final-seat-pending{text-align:center;color:#9db6ca;font-size:13px;padding:18px 0 4px}</style>

<style scoped>.nineteen-match .loser>span,.extra-scoreline>span.loser{color:#7890a4;font-weight:400}.nineteen-match .loser>b{color:#7890a4}</style>

<style scoped>
.extra-match{padding:11px;border-color:#42617b;border-radius:7px;background:#102b43}
.extra-match header{gap:5px;align-items:baseline;color:#92aec4}
.extra-match header b{font-size:10px;font-weight:400}
.extra-match header small{font-size:9px;color:inherit}
.extra-side{display:flex;justify-content:space-between;gap:8px;font-size:13px;line-height:1.8}
.extra-side>span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.extra-side>b{font-size:13px;font-variant-numeric:tabular-nums}
.extra-side.winner{color:#cdeebc}
.extra-side.loser{color:#7890a4}
</style>

<style scoped>.nineteen-match:has(time) header{margin-bottom:2px}.nineteen-match time{display:block;text-align:center;white-space:nowrap;color:#fff;font-size:13px;font-weight:650;line-height:1.3}.nineteen-match:has(time){padding-block:7px}.nineteen-match>div{color:#a8bfd2}.nineteen-match.scored>div{color:#f0f7ff}.nineteen-match.scored .winner{color:#cdeebc}</style>


<style scoped>
.with-lineups { min-width:1200px }
.with-lineups.second-lineups .nineteen-tree { height:1150px }
.with-lineups.opening-lineups .nineteen-tree { height:2100px }
.with-lineups.playin-lineups .nineteen-tree { height:1550px }
</style>

<style scoped>
.five-board .nineteen-canvas { min-width:1230px }
.five-board .with-lineups { min-width:1340px }
.five-board .nineteen-labels { grid-template-columns:repeat(6,1fr); width:100% }
.five-board .nineteen-champion { left:84%; width:15% }
/* Before the draw the trophy shares the final column. Anchor its top, independent of trophy height. */
.five-board:not(.five-drawn) .nineteen-champion { top:calc(50% + 76px); transform:none }
.five-bye {
  position:absolute; left:34.6667%; width:14%; top:86.8056%; transform:translateY(-50%);
  padding:11px; border:1px solid transparent; border-radius:12px; text-align:left;
}
.five-bye header { font-size:10px; margin-bottom:9px }
.five-bye strong { display:block; font-size:14px; line-height:20px }
.bye-members {
  display:flex; flex-wrap:wrap; gap:4px 10px;
  border-top:1px solid var(--event-control-border); margin-top:6px; padding-top:10px;
}
.five-board.five-drawn .nineteen-labels { grid-template-columns:repeat(2,8%) repeat(4,18.5%) }
.five-board.five-drawn .nineteen-champion { left:90%; width:10%; top:50% }
.five-board.five-drawn .five-bye { left:17.35%; width:15.8% }
.five-board .nineteen-match,.five-bye { box-sizing:border-box }
.five-board .nineteen-tree { container-type:size }
.nineteen-match > div > .pending-team { color:var(--event-loser, #909399) }

/* Each card draws from its own edge to the midpoint, including when lineups expand. */
.five-board .link-up::before, .five-board .link-down::after {
  content:''; position:absolute; left:50%; width:1px; background:var(--bracket-line);
  height:calc(var(--half-gap) - 50%); pointer-events:none;
}
.five-board .link-up::before { bottom:100% }
.five-board .link-down::after { top:100% }
.five-board.five-drawn .score-only { padding-inline:8px }
.compact .nineteen-canvas { min-width:1040px }
.compact .with-lineups { min-width:1300px }
.compact .nineteen-labels { grid-template-columns:10% repeat(5,18%) }
.compact .nineteen-champion { left:82%; width:18% }
.compact .five-bye { left:29.6%; width:14.8% }
.compact .nineteen-tree { height:800px }
.compact .nineteen-match.score-only { padding:6px 11px }
.compact .score-only > div { line-height:1.6 }
</style>
