<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import http from '../../api/http'

const labels = { personal: '个人照', team: '团体照', cross: '跨部门' }
const endpoint = '/christmas-admin'
const options = { metadata: { rawResponse: true } }
const state = ref({ people: [], works: [], history: [] })
const tab = ref('people'), category = ref('personal'), query = ref(''), filter = ref('')
const updated = ref(''), failure = ref(''), loading = ref(false), editing = ref(false)
const person = ref(null), scope = ref('')
const people = computed(() => state.value.people)
const participants = computed(() => people.value.filter(p => p.count).length)
const completed = computed(() => people.value.filter(p => p.count === 3).length)
const votes = computed(() => people.value.reduce((n,p) => n+p.count,0))
const filtered = computed(() => people.value.filter(p => p.name.includes(query.value.trim()) &&
  (!filter.value || (filter.value==='none' ? !p.count : filter.value==='partial' ? p.count>0 && p.count<3 :
    filter.value==='full' ? p.count===3 : !p.done[filter.value]))))
const targets = computed(() => Object.keys(person.value?.done || {}).filter(k => scope.value==='all'||scope.value===k))
function workPhoto(row, size) {
  const version = row.category === 'personal' && row.photo === 21 ? '?v=2' : ''
  return '/api/v1/christmas/photos/'+row.category+'/'+row.photo+'/'+size+version
}
const ranking = computed(() => {
  const rows = state.value.works.filter(w => w.category===category.value).sort((a,b)=>b.votes-a.votes)
  const awards = category.value==='personal' ? ['一等奖','二等奖','二等奖','三等奖','三等奖','三等奖'] : ['获奖']
  return rows.map(w => {
    const start = rows.findIndex(r=>r.votes===w.votes)
    const end = start + rows.filter(r=>r.votes===w.votes).length-1
    const award = awards[start]===awards[end] ? awards[start] : '同票待复核'
    return {...w,rank:w.votes ? start+1 : null, award:w.votes ? award : ''}
  })
})
let interval
async function refresh() {
  if(loading.value) return
  loading.value=true
  try {
    state.value=(await http.get(endpoint, options)).data
    updated.value=new Date().toLocaleTimeString('zh-CN',{hour12:false})
    failure.value=''
  } catch { failure.value='更新失败，请检查管理权限或网络后刷新。' }
  finally { loading.value=false }
}
onMounted(()=>{
  refresh()
  interval=setInterval(()=>{ if(!document.hidden && !person.value) refresh() },15000)
})
onUnmounted(()=>clearInterval(interval))
function openReset(row) {
  person.value=row
  scope.value=''
}
async function reset() {
  if(editing.value || !targets.value.length) return
  const row=person.value
  const groups=targets.value.map(k=>labels[k]).join('、')
  const message='将撤销'+row.name+'的'+groups+'，共 '+targets.value.length+' 票。'+
    (state.value.closed?'投票已截止，撤销后无法重投。':'该员工刷新投票页后可在截止前重投。')
  try {
    await ElMessageBox.confirm(message,'确认重置投票',{type:'warning',confirmButtonText:'确认撤销',cancelButtonText:'取消',confirmButtonClass:'el-button--danger'})
  } catch { return }
  editing.value=true
  try {
    const {data}=await http.post(endpoint+'/reset',{name:row.name,scope:scope.value,revision:row.revision},options)
    ElMessage.success('已撤销'+row.name+'的 '+data.removed+' 票')
    person.value=null
  } catch(e) {
    if(e.response?.status===409) person.value=null
    ElMessage.error(e.response?.status===409 ? '投票状态已变化，请重新核对' : '未能确认重置结果，请刷新核对')
  } finally { editing.value=false; await refresh() }
}
</script>

<template>
  <div class="vote-admin">
    <div class="bar">
      <h2>圣诞投票管理</h2>
      <el-tag v-if="updated" :type="state.closed?'info':'success'">{{state.closed?'已截止':'投票中'}}</el-tag>
      <span class="muted">{{updated && updated+' 更新 · '}}每 15 秒刷新</span>
      <el-button class="bi-secondary-action" :loading="loading" @click="refresh">刷新</el-button>
    </div>
    <el-alert v-if="failure" :title="failure" type="error" :closable="false"/>
    <div v-if="updated" class="metrics">
      <div v-for="[title,value,total] in [['已参与',participants,people.length],['三组已投完',completed,people.length],['尚未参与',people.length-participants,people.length],['有效票数',votes,people.length*3]]" :key="title">
        {{title}}<div><b>{{value}}</b> / {{total}}</div>
      </div>
    </div>
    <div class="sheet">
      <el-tabs v-model="tab">
        <el-tab-pane label="人员进度" name="people"/>
        <el-tab-pane label="作品排名" name="ranking"/>
        <el-tab-pane label="重置记录" name="history"/>
      </el-tabs>
      <template v-if="tab==='people'">
        <div class="bar">
          <el-input v-model="query" clearable placeholder="搜索员工姓名" style="width:180px"/>
          <el-select v-model="filter" clearable placeholder="全部进度" style="width:155px">
            <el-option label="尚未参与" value="none"/><el-option label="部分完成" value="partial"/><el-option label="全部完成" value="full"/>
            <el-option v-for="(label,k) in labels" :key="k" :value="k" :label="label+'未投'"/>
          </el-select>
          <span class="muted">共 {{filtered.length}} 人 · 时间为北京时间</span>
        </div>
        <el-table :data="filtered" row-key="name" max-height="62vh">
          <el-table-column prop="name" label="姓名" fixed sortable width="106"/>
          <el-table-column prop="count" label="已投" sortable width="88"><template #default="{row}">{{row.count}} / 3</template></el-table-column>
          <el-table-column v-for="(label,k) in labels" :key="k" :label="label" :prop="'done.'+k" sortable min-width="156">
            <template #default="{row}"><span :class="row.done[k]?'voted':'muted'">{{row.done[k]?.slice(5) || '未投'}}</span></template>
          </el-table-column>
          <el-table-column label="操作" fixed="right" width="94"><template #default="{row}">
            <el-button link type="danger" :disabled="!row.count || loading || !!failure" @click="openReset(row)">重置投票</el-button>
          </template></el-table-column>
        </el-table>
      </template>
      <template v-else-if="tab==='ranking'">
        <div class="bar">
          <el-radio-group v-model="category"><el-radio-button v-for="(label,k) in labels" :key="k" :value="k">{{label}}</el-radio-button></el-radio-group>
          <span class="muted">共 {{ranking.reduce((n,r)=>n+r.votes,0)}} 票 · 点击图片查看大图</span>
        </div>
        <el-table :data="ranking" max-height="62vh">
          <el-table-column prop="rank" label="排名" sortable width="90"><template #default="{row}">{{row.rank || '—'}}</template></el-table-column>
          <el-table-column label="作品" min-width="104"><template #default="{row}">
            <el-image style="width:68px;height:56px" fit="contain" preview-teleported :src="workPhoto(row,480)" :preview-src-list="[workPhoto(row,1800)]"/>
          </template></el-table-column>
          <el-table-column prop="author" label="参赛署名" sortable min-width="120"/>
          <el-table-column prop="votes" label="得票数" sortable min-width="100"/>
          <el-table-column prop="award" :label="state.closed?'奖项参考':'暂列奖项'" min-width="124"/>
        </el-table>
      </template>
      <el-table v-else :data="state.history" max-height="62vh" empty-text="暂无重置记录">
        <el-table-column prop="created" label="重置时间" sortable min-width="186"/>
        <el-table-column prop="name" label="投票人" sortable min-width="110"/>
        <el-table-column label="已撤销组别" min-width="190"><template #default="{row}">{{row.categories.map(k=>labels[k]).join('、')}}</template></el-table-column>
        <el-table-column prop="operator" label="操作人" sortable min-width="120"/>
      </el-table>
    </div>
    <el-dialog :model-value="!!person" title="重置个人投票" width="min(420px,92vw)" append-to-body :close-on-click-modal="false" :before-close="()=>{if(!editing) person=null}">
      <template v-if="person">
        <p>{{person.name}} 已投 {{person.count}} 票，请选择要撤销的组别。</p>
        <el-radio-group v-model="scope" style="display:grid;justify-content:start">
          <el-radio v-for="(label,k) in labels" :key="k" :value="k" :disabled="!person.done[k]">{{label}} · {{person.done[k] || '未投'}}</el-radio>
          <el-radio v-if="person.count>1" value="all">该员工全部已投组别</el-radio>
        </el-radio-group>
      </template>
      <template #footer>
        <el-button :disabled="editing" @click="person=null">取消</el-button>
        <el-button type="danger" :disabled="!targets.length" :loading="editing" @click="reset">重置所选投票</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.vote-admin{display:grid;grid-template-columns:minmax(0,1fr);gap:16px;min-width:0;color:var(--text)}
.bar{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
h2{font-size:18px;margin:0 auto 0 0}
.muted,.metrics{color:var(--muted);font-size:12px}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;font-weight:600}
.metrics>div,.sheet{background:var(--surface);border:1px solid var(--border);border-radius:14px;padding:16px;min-width:0}
.metrics b{display:inline-block;font:720 27px 'Segoe UI',sans-serif;color:var(--text);margin:6px 4px 0 0}
.sheet .bar{margin-bottom:14px}
.voted{color:var(--el-color-success-dark-2)}
@media(max-width:720px){.metrics{grid-template-columns:repeat(2,1fr)}.metrics b{font-size:21px}.sheet{padding:10px}}
</style>
