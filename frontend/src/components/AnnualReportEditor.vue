<script setup>
import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

const props = defineProps(['match', 'teams', 'save', 'busy'])
const count = computed(() => props.match.score_a + props.match.score_b)
const fields = [
  ['kills','击杀',999], ['deaths','死亡',999], ['assists','助攻',999],
  ['rating','评分',20,0.1], ['gold','经济',999999], ['damage','输出 k',99999,0.1],
  ['taken','承伤 k',99999,0.1], ['participation','参团 %',100,0.1],
]
const game = ref(1)
const drafts = ref(Array.from({length: count.value}, (_, i) => {
  const saved = props.match.reports?.find(r => r.game === i+1)
  return saved ? JSON.parse(JSON.stringify(saved)) : {
    game:i+1, winner:'', duration:'',
    players:props.teams.flatMap(t => t.players.map(p => ({player_id:p.id, hero:'', mvp:false})))
  }
}))
const draft = computed(() => drafts.value[game.value-1])
async function submit(remove) {
  if (remove) {
    try { await ElMessageBox.confirm('确认撤下本局战报？比分保留。') } catch { return }
  }
  const reports = (props.match.reports || []).filter(r => r.game !== game.value)
  if (!remove) reports.push(draft.value)
  if (await props.save(reports)) ElMessage.success(remove ? '战报已撤下' : '本局战报已保存')
}
</script>

<template>
  <p v-if="!count">先保存本场比分，再按已完成的局数录入战报。</p>
  <form v-else class="editor" @submit.prevent="submit(false)">
    <el-radio-group v-model="game"><el-radio-button v-for="n in count" :key="n" :value="n">第 {{ n }} 局</el-radio-button></el-radio-group>
    <p>按选手核对结算图。输出、承伤填千位数值（如 37.5k 填 37.5）。公开姓名时同步展示战报。</p>
    <div class="inputs">
      <label>胜方<select v-model="draft.winner" required><option value="">请选择</option><option v-for="t in teams" :key="t.id" :value="t.id">{{ t.name }} 队</option></select></label>
      <label>用时<input v-model="draft.duration" required pattern="[0-9]{1,3}:[0-5][0-9]" placeholder="12:34" /></label>
    </div>
    <template v-for="(team,i) in teams" :key="team.id">
      <h3>{{ team.name }} 队</h3>
      <section v-for="(row,j) in draft.players.slice(i*5,i*5+5)" :key="row.player_id">
        <b>{{ team.players[j].name }} · {{ team.players[j].role }}</b>
        <input v-model.trim="row.hero" required maxlength="20" placeholder="英雄" aria-label="英雄" />
        <label><input v-model="row.mvp" type="checkbox" /> MVP</label>
        <div class="inputs">
          <label v-for="[key,label,max,step] in fields" :key="key">{{ label }}
            <input v-model.number="row[key]" type="number" required min="0" :max="max" :step="step || 1" />
          </label>
        </div>
      </section>
    </template>
    <el-button type="primary" native-type="submit" :loading="busy">保存第 {{ game }} 局战报</el-button>
    <el-button v-if="match.reports?.some(r=>r.game===game)" :disabled="busy" @click="submit(true)">撤下本局</el-button>
  </form>
</template>
<style scoped>
.editor { font-size:13px; line-height:1.7 }
section { border-top:1px solid var(--el-border-color); padding:14px 0 }
.inputs { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:8px; margin-top:8px }
input:not([type=checkbox]),select { display:block; width:100%; box-sizing:border-box; padding:6px; border:1px solid var(--el-border-color); border-radius:5px; color:inherit; background:var(--el-bg-color) }
section>input:not([type=checkbox]) { display:inline-block; width:30%; margin:0 10px }
</style>
