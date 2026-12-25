<script setup>
import { computed, ref, onMounted, onUnmounted } from 'vue'
import ChristmasMusic from './ChristmasMusic.vue'
import ChristmasPreview from './ChristmasPreview.vue'
import { ElDialog, ElMessage } from 'element-plus'


const groups = ['个人照','团体照','跨部门']
const keys = ['personal','team','cross']
const group = ref(0), choices = ref([0,0,0]), done = ref([])
const name = ref(''), input = ref(''), busy = ref(false), error = ref('')
const preview = ref(0), confirm = ref(false)
const celebrate = ref(false)
const remaining = ref(null)
const closed = computed(() => remaining.value === 0)
const locked = computed(() => closed.value || done.value.includes(keys[group.value]))
let endsAt, clock
function tick() {
  if (!endsAt) return
  remaining.value = Math.max(0, Math.ceil((endsAt-Date.now())/1000))
  if (closed.value) confirm.value=false
}
const countdown = computed(() => {
  const s=remaining.value
  return [Math.floor(s/3600),Math.floor(s/60)%60,s%60].map(n=>String(n).padStart(2,'0')).join(' : ')
})
const selected = computed(() => choices.value[group.value])
const counts = ref({})
const count = computed(() => counts.value[keys[group.value]] || 0)
const authors = ref({})
const code = n => 'PGC'[group.value] + String(n).padStart(2,'0')
const own = n => Boolean(name.value && authors.value[code(n)] === name.value)
const title = n => authors.value[code(n)] ? authors.value[code(n)] + '作品' : '作品'
const orders = new Map()
const order = computed(() => {
  const size = count.value
  if (!size) return []
  const key = 'christmas-vote:order:' + keys[group.value] + ':' + size
  if (orders.has(key)) return orders.get(key)
  let ids
  try { ids = JSON.parse(localStorage.getItem(key)) } catch { /* Storage may be disabled. */ }
  if (!Array.isArray(ids) || ids.length !== size || new Set(ids).size !== size ||
      !ids.every(id => Number.isInteger(id) && id >= 1 && id <= size)) {
    ids = Array.from({length:size}, (_, i) => i + 1)
    for (let i = size - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1))
      ;[ids[i], ids[j]] = [ids[j], ids[i]]
    }
    try { localStorage.setItem(key, JSON.stringify(ids)) } catch { /* Keep the in-memory order. */ }
  }
  orders.set(key, ids)
  return ids
})
const photo = (n, size=480) => {
  const version = code(n) === 'P21' ? '?v=2' : ''
  return '/api/v1/christmas/photos/'+keys[group.value]+'/'+n+'/'+size+version
}
function step(delta) {
  preview.value = order.value[(order.value.indexOf(preview.value) + delta + count.value) % count.value]
}
const wall = ref(null), width = ref(0), ratios = ref({})
let observer
const layout = computed(() => {
  const columns = width.value <= 568 ? 2 : 3
  const gap = columns === 2 ? 12 : 14
  const w = Math.max(1,(width.value-gap*(columns-1))/columns)
  const heights = Array(columns).fill(0)
  const cards = order.value.map(n => {
    const column = heights.indexOf(Math.min(...heights))
    const top = heights[column]
    const h = w / (ratios.value[code(n)] || 1)
    heights[column] += h + 46 + gap
    return {n, style:{width:w+'px',top:top+'px',left:column*(w+gap)+'px','--image-height':h+'px'}}
  })
  return {cards,height:Math.max(...heights)}
})
function nextGroup() {
  const next = keys.findIndex(k => !done.value.includes(k))
  if(next >= 0) group.value = next
}
async function request(path, body) {
  const res = await fetch('/api/v1/christmas/'+path, body ? {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
  } : {})
  const data = await res.json()
  if(!res.ok) {
    if(res.status===410) { endsAt=Date.now(); tick() }
    if(res.status===401) name.value=''
    if(res.status===409) await request('me')
    throw new Error(typeof data.detail==='string' ? data.detail : '请稍后再试')
  }
  ratios.value=data.ratios || {}
  endsAt=Date.now()+(data.deadline-data.now)*1000
  tick()
  name.value=data.name || ''
  done.value=data.done; counts.value=data.counts; authors.value=data.authors || {}
}
const voters = ref([])
let timer
let feedRequest
async function refreshVoters() {
  if (document.hidden) return
  feedRequest?.abort()
  feedRequest = new AbortController()
  try {
    const response = await fetch('/api/v1/christmas/voters', { signal: feedRequest.signal })
    if (response.ok) voters.value = await response.json()
  } catch { /* Keep the previous list until the next refresh. */ }
}
onUnmounted(() => {
  observer?.disconnect()
  clearInterval(clock)
  clearInterval(timer)
  feedRequest?.abort()
  document.removeEventListener('visibilitychange', refreshVoters)
})
onMounted(async()=>{
  width.value=wall.value.clientWidth
  observer=new ResizeObserver(([entry])=>{width.value=entry.contentRect.width})
  observer.observe(wall.value)
  clock=setInterval(tick,1000)
  refreshVoters()
  timer = setInterval(refreshVoters, 10000)
  document.addEventListener('visibilitychange', refreshVoters)
  document.title='圣诞照片投票'
  try { await request('me'); nextGroup() }
  catch { ElMessage.error('无法读取投票进度，请刷新重试') }
})
async function submit(){
  if(busy.value || locked.value) return
  busy.value=true
  error.value=''
  try {
    if(!name.value){
      await request('enter',{name:input.value.trim()})
      const self = own(selected.value)
      choices.value = choices.value.map((n,i) =>
        authors.value['PGC'[i]+String(n).padStart(2,'0')] === name.value ? 0 : n)
      if (self && !locked.value) {
        confirm.value = false
        ElMessage.warning('不能投给自己的作品，请重新选择')
        return
      }
      if(!locked.value) return
      ElMessage.info('这个组别已投票')
    } else {
      await request('vote',{category:keys[group.value],photo:selected.value})
      refreshVoters()
      if(done.value.length===3) celebrate.value=true
      else ElMessage.success('投票成功')
    }
    confirm.value=false
    nextGroup()
    window.scrollTo(0,0)
  } catch(e) { error.value=e.message || '网络异常，请重试' }
  finally {busy.value=false}
}
</script>

<template>
  <main class="xmas">
    <header>
      <ChristmasMusic/>
      <span v-for="i in 30" :key="i" :style="{left:i*37%99+'%',animationDelay:-i*.73+'s'}" aria-hidden="true">{{i%4?'•':'✧'}}</span>
      <small>✦　MERRY CHRISTMAS　✦</small>
      <h1>圣诞照片投票</h1>
      <div>{{done.length===3?'感谢参与，祝你圣诞快乐！':'每人共 3 票，三个组别各 1 票'}}</div>
      <div v-if="remaining!==null" class="deadline">
        <template v-if="!closed">距截止 <b>{{countdown}}</b> · 12月27日 24:00</template>
        <template v-else>投票已截止 · 欢迎继续欣赏照片</template>
      </div>
    </header>
    <section>
      <div class="line"><b>{{ name || '仅可投给他人' }}</b><span>已投 {{done.length}} / 3 组</span></div>
      <nav>
        <button v-for="(label,i) in groups" :key="label" :aria-pressed="group===i" @click="group=i">{{label}}{{done.includes(keys[i])?' ✓':''}}</button>
      </nav>
      <div class="line hint">{{count}} 张作品 · 不可自投 <span>点击图片看大图</span></div>
      <div ref="wall" class="wall" :style="{height:layout.height+'px'}">
        <article v-for="{n,style} in layout.cards" :key="keys[group]+n" :style="style" :class="{chosen:!locked && selected===n}">
          <button class="photo" :aria-label="'预览'+title(n)" @click="preview=n"><img :src="photo(n)" :alt="title(n)" loading="lazy"></button>
          <button class="line pick" :disabled="locked || own(n)" :aria-pressed="!locked && selected===n" @click="choices[group]=selected===n?0:n">
            <span class="author">{{title(n)}}</span> <strong v-if="!locked && !own(n)">{{selected===n?'♥':'♡'}}</strong>
          </button>
        </article>
      </div>
    </section>
    <footer><div class="line">
      <b>{{closed?'感谢参与':locked?'本组已投票 ✓':selected?'已选 '+title(selected):'点爱心选择作品'}}</b>
      <button class="primary" :disabled="locked || !selected" @click="error='';confirm=true">{{closed?'投票已截止':locked?'已完成':'确认投票'}}</button>
    </div>
      <aside v-if="voters.length" class="ticker" aria-label="已投票人员">
        <div class="track" :style="{animationDuration: Math.max(12, voters.length * 3) + 's'}">
          <div v-for="copy in 2" :key="copy" :aria-hidden="copy === 2">
            <span v-for="person in voters" :key="person">{{person}}已投票</span>
          </div>
        </div>
      </aside>
    </footer>
    <ElDialog :model-value="!!preview" width="min(94vw,1200px)" align-center title="作品预览" @close="preview=0">
      <div v-if="preview">
        <ChristmasPreview :key="preview" :src="photo(preview,1800)" :thumbnail="photo(preview)" :original="photo(preview,0)" :alt="title(preview)" @step="step"/>
        <div class="line viewer"><button @click="step(-1)">上一张</button><span class="author">{{title(preview)}}</span><button @click="step(1)">下一张</button></div>
        <button v-if="!locked" :disabled="own(preview)" class="primary" @click="choices[group]=preview;preview=0">{{own(preview)?"本人作品，不可投票":"选择这张"}}</button>
      </div>
    </ElDialog>
    <ElDialog v-model="confirm" :title="name?'确认投票':'验证姓名'" width="min(92vw,380px)" align-center :close-on-click-modal="false" :show-close="!busy" :close-on-press-escape="!busy">
      <form @submit.prevent="submit">
        <img v-if="selected" class="thumb" :src="photo(selected)" :alt="title(selected)">
        <p class="author">{{title(selected)}}</p>
        <input v-if="!name" v-model.trim="input" placeholder="请输入本人真实姓名" maxlength="32" required aria-label="姓名">
        <p v-else>{{name}}，提交后无法修改。</p>
        <p role="alert">{{error}}</p>
        <button class="primary" :disabled="busy || locked || (!name && !input)">{{name?'确认提交':'验证并继续'}}</button>
      </form>
    </ElDialog>
    <ElDialog v-model="celebrate" width="min(90vw,380px)" align-center :show-close="false" title="圣诞快乐" class="christmas-greeting">
      <div class="greeting">
        <div class="paper" aria-hidden="true">
          <i v-for="i in 64" :key="i" :style="{left:i*37%100+'%',animationDelay:i%13*.09+'s',animationDuration:2+i%7*.21+'s'}"/>
        </div>
        <small>✦　MERRY CHRISTMAS　✦</small>
        <h2>{{name}}，圣诞快乐！</h2>
        <p>三票已投完，感谢你的参与。</p>
        <p>愿照片里的笑容，陪你走进新的一年。</p>
        <button class="primary" @click="celebrate=false">继续欣赏照片</button>
      </div>
    </ElDialog>
  </main>
</template>

<style scoped>
.xmas{min-height:100vh;background:#faf6eb;color:#16493e;padding-bottom:calc(100px + env(safe-area-inset-bottom))}
header{background:radial-gradient(ellipse at top,#ba3938,#8d1927);color:#fff8e4;text-align:center;position:relative;overflow:hidden;padding:32px 0 40px;font-size:14px}
header span{position:absolute;top:-24px;color:#ffdfa4;animation:snow 8s linear infinite;opacity:.6}
@keyframes snow{to{transform:translate(-15px,240px)}}
@media(prefers-reduced-motion:reduce){header span{animation:none}}
small{color:#ffe0a7;letter-spacing:3px;font:bold 12px Georgia}
h1{font:bold clamp(32px,8vw,46px) "Songti SC",SimSun,serif;letter-spacing:4px;margin:10px 0}
section,footer>div{max-width:960px;margin:auto;padding:0 16px}
section{position:relative;margin-top:-18px;background:#faf6eb;border-radius:22px 22px 0 0}
.line{display:flex;justify-content:space-between;align-items:center;min-height:51px;font-size:14px}
.hint{color:#716d61;font-size:13px;min-height:45px}
nav{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
nav{background:#eae7da;border-radius:14px;padding:4px;gap:2px}
button{font:inherit;background:none;border:none;color:inherit;padding:0;cursor:pointer;min-height:44px;touch-action:manipulation}
nav button{font-weight:600;border-radius:11px;font-size:15px}
nav button[aria-pressed=true]{background:#145445;color:white}
article{background:white;border-radius:16px;overflow:hidden;box-shadow:0 3px 12px #683b1712}
.chosen{outline:3px solid #bd3038;color:#b42535}
.photo,img{display:block;width:100%}
.author{color:#767676;font-size:14px;font-weight:400}
footer b{font-size:13px;font-weight:400;color:#767676}
.pick{width:100%;padding:0 9px;font-weight:bold;min-height:46px}
strong{font:26px Arial;color:#bd3038}
footer{position:fixed;bottom:0;left:0;right:0;background:#fffef9;box-shadow:0 -3px 20px #41240d12;padding:10px 0 calc(10px + env(safe-area-inset-bottom))}
.primary{background:#b52635;color:white;border-radius:14px;font-weight:bold;width:100%;min-height:48px;font-size:16px}
footer .primary{width:48%}
.ticker{overflow:hidden;background:#f8f3e7;color:#716450;font-size:12px;line-height:24px;margin:6px 0 -10px;border-top:1px solid #eee3cd}
.track{display:flex;width:max-content;animation:roll linear infinite}
.track div{display:flex;min-width:100vw;justify-content:space-around}
.track span{white-space:nowrap;padding:0 15px}
.track span::before{content:'✦';color:#b58a43;margin-right:7px}
@keyframes roll{to{transform:translateX(-50%)}}
.ticker:active .track{animation-play-state:paused}
@media(prefers-reduced-motion:reduce){
  .ticker{overflow-x:auto}
  .track{animation:none}
  .track div:last-child{display:none}
}
.primary:disabled{background:#e9dfd6;color:#74645e;cursor:default}
.viewer button{padding:0 10px;color:#145445}
.photo img{height:var(--image-height);object-fit:contain;background:#f0ece4}

.thumb{object-fit:contain}
.wall{position:relative}
.wall article{position:absolute}
.wall .pick{height:46px}
.deadline{margin-top:12px;font-size:12px;color:#ffe7bc}
.deadline b{font:600 16px monospace;color:white;margin:0 4px}
:global(.el-dialog.christmas-greeting){padding:0;border-radius:22px;overflow:hidden}
:global(.christmas-greeting .el-dialog__header){display:none}
.greeting{padding:48px 12px 24px;background:radial-gradient(ellipse at top,#206453,#103a32);text-align:center;color:#fff9e8}
.greeting h2{font-size:24px;margin:26px 0 16px}
.greeting button{margin-top:22px;background:#ffe1a0;color:#144538;width:88%}
.paper{position:absolute;inset:0;overflow:hidden;pointer-events:none}
.paper i{position:absolute;top:-18px;width:7px;height:13px;background:#ffd277;animation:fall linear forwards}
.paper i:nth-child(3n){background:#fb6860}
.paper i:nth-child(3n+1){background:#faf2de}
@keyframes fall{to{transform:translate(18px,480px) rotate(650deg) rotateX(420deg)}}
@media(prefers-reduced-motion:reduce){.paper{display:none}}
form{text-align:center}
.thumb{height:min(20vh,155px)}
input{width:100%;box-sizing:border-box;border:1px solid #ccc;border-radius:10px;font-size:16px;padding:12px}
[role=alert]{color:#b52635}
@media(max-width:600px){header{padding-top:25px}}
</style>
