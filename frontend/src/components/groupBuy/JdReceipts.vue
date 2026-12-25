<script setup>
import {groupRows, allocations, categories} from '../../utils/onlineReceipt.mjs'
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { jdReceipts, linkJd, saveJdMapping, excludeJd } from '../../api/groupBuy'

const emit = defineEmits(['updated'])
const status = ref('pending')
const props = defineProps({ sheetId: Number })
const today = new Date()
const iso = date => date.toLocaleDateString('sv-SE')
const dates = ref([iso(new Date(today.getFullYear(), today.getMonth() - 1, 1)), iso(today)])
const items = ref([])
const lines = ref([])
const busy = ref(false)
const search = ref('')
const active = ref(null)
const format = value => value.toLocaleString('zh-CN')
const orders = computed(() => {
  const byDoc = new Map()
  for (const line of lines.value) {
    if (!byDoc.has(line.doc_id)) byDoc.set(line.doc_id, { ...line, total: 0, linked: 0, rows: [] })
    const doc = byDoc.get(line.doc_id)
    doc.total += line.quantity
    doc.rows.push(line)
    if (line.target) doc.linked++
  }
  const q = search.value.trim().toLowerCase()
  return [...byDoc.values()].map(doc=>({...doc, categories:categories(doc.rows),
    excludedCount:doc.rows.filter(r=>r.excluded).length, remaining:doc.rows.length-doc.linked})).filter(doc => (!supplier.value || doc.supplier===supplier.value) && doc.rows.some(row =>
    [row.number, row.supplier, row.warehouse, row.note, row.code, row.name, row.barcode]
      .some(value => String(value??'').toLowerCase().includes(q))))
})
const pending = computed(() => orders.value.filter(d => d.linked < d.rows.length))
const done = computed(() => orders.value.filter(d => !d.remaining && !d.excludedCount))
const supplier = ref('')
const detailSearch = ref('')
const excluded = computed(()=>orders.value.filter(d=>d.excludedCount))
const stage = ref('全部')
const stages = ['未匹配','待确认','已关联','已排除']
const stateOf = row => row.excluded ? '已排除' : row.target ? '已关联' : row.item_key ? '待确认' : '未匹配'
const suppliers = computed(()=>[...new Set(lines.value.map(r=>r.supplier))])
function openDocument(doc) {
  detailSearch.value = ''
  stage.value = '全部'
  active.value = {...doc, rows:groupRows(doc.rows,items.value)}
}
const visible = computed(()=> (active.value?.rows || []).filter(r=>
  (stage.value==='全部'||stateOf(r)===stage.value) &&
  [r.name,r.code,r.barcode,r.target].some(v=>String(v||'').toLowerCase().includes(detailSearch.value.trim().toLowerCase())))
  .sort((a,b)=>stages.indexOf(stateOf(a))-stages.indexOf(stateOf(b))))
const selected = computed(()=> checked.value.filter(r=>r.item_key))
const conflict = computed(()=>items.value.find(item=>{
  const n = selected.value.filter(r=>r.item_key===item.key).reduce((s,r)=>s+r.quantity,item.received)
  return n<0 || n>item.ordered
}))
const selectable = computed(()=>visible.value.filter(r=>!r.target))
const checked = computed(()=>selectable.value.filter(r=>r.checked))
function selectVisible(checked, matchedOnly=false) {
  for(const r of selectable.value) r.checked=checked && (!matchedOnly || !!r.item_key)
}
async function changeExclusion(group) {
  const restore=!!group
  const rows=allocations(restore?[group]:checked.value)
  if(!rows.length || busy.value) return
  const action=restore?'恢复':'排除'
  try {
    await ElMessageBox.confirm(active.value.number+' · '+action+'当前订单的 '+rows.length+' 条明细？不计入到货。',action)
  } catch {return}
  busy.value=true
  try {
    await excludeJd(props.sheetId,rows,restore)
    active.value=null
    ElMessage.success('已'+action+' '+rows.length+' 条')
    await refresh()
  } finally {busy.value=false}
}
const ordered = computed(() => items.value.reduce((sum, item) => sum + item.ordered, 0))
const received = computed(() => items.value.reduce((sum, item) => sum + item.received, 0))

async function refresh() {
  busy.value = true
  try {
    const { data } = await jdReceipts({ sheet_id: props.sheetId, start: dates.value[0], end: dates.value[1] })
    items.value = data.items
    lines.value = data.lines
  } catch {
    lines.value = []
    items.value = []
  } finally {
    busy.value = false
  }
}
onMounted(refresh)

async function rememberProduct(row) {
  const product=items.value.find(i=>i.key===row.item_key)
  const data=allocations([row])[0]
  try {
    await ElMessageBox.confirm(row.name+' → '+product.name+'。仅保存商品对应，不计入到货。','记住对应')
  } catch {return}
  busy.value=true
  try {
    await saveJdMapping(props.sheetId,data)
    for(const line of lines.value) {
      if(line.supplier===row.supplier && line.code===row.code && line.barcode===row.barcode)
        line.mapped_key=data.item_key
    }
    row.mapped_key=data.item_key
    row.checked=false
    ElMessage.success('已记住对应，未计入到货')
  } finally {busy.value=false}
}

async function confirm() {
  const rows = allocations(selected.value)
  try {
    await ElMessageBox.confirm(active.value.number + ' · 将 ' + rows.length + ' 条明细计入当前慧采订单？正常到货将记住对应，替换仅本次有效。', '确认关联')
  } catch { return }
  busy.value = true
  try {
    await linkJd(props.sheetId, rows)
    active.value = null
    ElMessage.success('已关联 ' + rows.length + ' 条')
    emit('updated')
    await refresh()
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div v-loading="busy">
    <el-radio-group v-model="status">
      <el-radio-button value="pending">待处理 {{ pending.length }}</el-radio-button>
      <el-radio-button value="done">已处理 {{ done.length }}</el-radio-button>
      <el-radio-button value="excluded">已排除 {{ excluded.length }}</el-radio-button>
      <el-radio-button value="all">全部 {{ orders.length }}</el-radio-button>
    </el-radio-group>
    <el-collapse><el-collapse-item title="商品到货进度">
    <div class="bar">
      <b>订单到货</b>
      <span v-if="items.length">应到 {{ format(ordered) }}　已关联 {{ format(received) }}　待到 {{ format(ordered - received) }}</span>
    </div>
    <el-table :data="items" max-height="330" empty-text="暂无订单进度">
      <el-table-column label="订单商品" prop="name" sortable min-width="230"/>
      <el-table-column label="京东 SKU" min-width="145"><template #default="{row}">{{ row.key.startsWith('main:') ? '' : row.key }}</template></el-table-column>
      <el-table-column label="下单" sortable prop="ordered" align="right" :formatter="row => format(row.ordered)"/>
      <el-table-column label="正常到货" sortable prop="normal" align="right" :formatter="row => row.normal ? format(row.normal) : ''"/>
      <el-table-column label="替换到货" sortable prop="replacement" align="right" :formatter="row => row.replacement ? format(row.replacement) : ''"/>
      <el-table-column label="待入库" sortable :sort-by="row => row.ordered - row.received" align="right" :formatter="row => format(row.ordered - row.received)"/>
    </el-table>
    </el-collapse-item></el-collapse>
    <div class="bar">
      <el-select v-model="supplier" clearable filterable placeholder="全部往来单位" style="width:175px">
        <el-option v-for="v in suppliers" :key="v" :label="v" :value="v"/>
      </el-select>
      <el-date-picker v-model="dates" type="daterange" value-format="YYYY-MM-DD" :clearable="false" style="max-width:270px" @change="refresh"/>
      <el-input v-model="search" placeholder="单号 / 条码 / 商品 / 备注" clearable style="width:210px"/>
      <el-button @click="refresh">刷新</el-button>
    </div>
    <el-table :data="status==='pending'?pending:status==='done'?done:status==='excluded'?excluded:orders" max-height="60vh" >
      <el-table-column label="入库单号" prop="number" sortable min-width="178">
        <template #default="{row}"><el-button link type="primary" @click="openDocument(row)">{{ row.number }}</el-button></template>
      </el-table-column>
      <el-table-column label="入库日期" prop="received" sortable width="135"/>
      <el-table-column label="往来单位" prop="supplier" sortable min-width="130"/>
      <el-table-column label="商品 / 分类" prop="categories" sortable min-width="150"/>
      <el-table-column label="仓库"  prop="warehouse" sortable min-width="125"/>
      <el-table-column label="备注" prop="note" sortable min-width="145"/>
      <el-table-column label="净入库" prop="total" sortable align="right" width="120" :formatter="row => format(row.total)"/>
      <el-table-column label="已核对 / 待核对" prop="remaining" sortable align="center" width="155"><template #default="{row}">{{row.linked}} / {{row.remaining}}</template></el-table-column>
      <el-table-column label="状态" width="105"><template #default="{row}"><el-tag size="small" :type="row.remaining?'warning':'success'">{{row.excludedCount===row.rows.length?'已排除':row.remaining?(row.linked?'部分核对':'待处理'):'已处理'}}</el-tag></template></el-table-column>
      <el-table-column label="操作" width="110" fixed="right"><template #default="{row}"><el-button link type="primary" @click="openDocument(row)">{{row.remaining?'核对匹配':'查看'}}</el-button></template></el-table-column>
    </el-table>
    <el-drawer v-if="active" :model-value="true" :title="active.number + ' · ' + active.supplier" size="min(1280px,96vw)" append-to-body :before-close="close => { if (!busy) close() }" @closed="active = null">
      <p>{{ active.received }}　{{ active.warehouse }}　{{ active.note }}</p>
      <el-radio-group v-model="stage">
        <el-radio-button v-for="v in ['全部',...stages]" :key="v" :value="v">{{v}} {{active.rows.filter(r=>v==='全部'||stateOf(r)===v).length}}</el-radio-button>
      </el-radio-group>
      <div class="bar">
        <el-input v-model="detailSearch" clearable placeholder="商品 / 编码 / 条码" style="width:240px"/>
        <el-button @click="selectVisible(true)" :disabled="!selectable.length||busy">全选当前</el-button>
        <el-button @click="selectVisible(true,true)">勾选匹配项</el-button>
        <el-button @click="selectVisible(false)">取消当前勾选</el-button>
        <small>未匹配优先 · 同款合并</small>
      </div>
      <el-table :data="visible" row-key="key" max-height="60vh">
        <el-table-column width="44">
          <template #header><el-checkbox aria-label="全部勾选" :disabled="!selectable.length||busy" :model-value="!!selectable.length && checked.length===selectable.length" :indeterminate="checked.length>0 && checked.length<selectable.length" @change="selectVisible($event)"/></template>
          <template #default="{row}"><el-checkbox v-model="row.checked" :disabled="!!row.target||busy" aria-label="选择商品"/></template></el-table-column>
        <el-table-column type="expand" width="40"><template #default="{row}">
          <div v-for="line in row.parts" :key="line.rec_id" class="part">明细 {{line.rec_id}}　{{line.name}}　× {{format(line.quantity)}}</div>
        </template></el-table-column>
        <el-table-column label="入库商品" prop="name" sortable min-width="260"><template #default="{row}">{{ row.name }} <small v-if="row.parts.length>1">共 {{row.parts.length}} 条</small><br><small>{{ row.code }} · {{ row.barcode }}</small></template></el-table-column>
        <el-table-column label="分类" prop="category" width="85"/>
        <el-table-column label="数量" prop="quantity" sortable width="105" align="right" :formatter="row => format(row.quantity)"/>
        <el-table-column label="核对状态" width="100"><template #default="{row}"><el-tag size="small" :type="row.target?'success':row.item_key?'primary':'warning'">{{stateOf(row)}}</el-tag></template></el-table-column>
        <el-table-column label="到货方式"  width="122">
          <template #default="{row}">
            <el-select v-if="!row.target" :model-value="row.replacement ?? false" @change="v=>row.replacement=v" :disabled="busy">
              <el-option label="正常到货" :value="false"/><el-option label="替换到货" :value="true"/>
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="对应订单商品"  min-width="300">
          <template #default="{row}">
            <span v-if="row.target">{{ row.target }}</span>
            <el-select v-else v-model="row.item_key" @change="v=>row.checked=!!v" filterable clearable :disabled="busy" placeholder="选择订单商品">
              <el-option v-for="item in items" :key="item.key" :value="item.key" :label="item.name + ' · 待到 ' + format(item.ordered - item.received)"/>
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="商品对应" width="112" fixed="right">
          <template #default="{row}">
            <el-button v-if="row.excluded" link type="primary" :disabled="busy" @click="changeExclusion(row)">恢复</el-button>
            <template v-else-if="!row.target">
              <span v-if="row.replacement">仅本次</span>
              <span v-else-if="row.mapped_key">{{row.item_key!==row.mapped_key?'对应冲突':row.overLimit?'超出待到':'已记住'}}</span>
              <el-button v-else-if="row.code && row.barcode && row.quantity>0" link type="primary" :disabled="!row.item_key||busy" @click="rememberProduct(row)">记住对应</el-button>
            </template>
          </template>
        </el-table-column>
      </el-table>
      <template #footer>
        <span v-if="conflict" style="color:var(--el-color-danger)">{{conflict.name}} 数量超出范围　</span>
        <el-button :disabled="busy" @click="active=null">关闭</el-button>
        <el-button type="danger" plain :disabled="busy || !checked.length" @click="changeExclusion()">排除所选（{{checked.length}}）</el-button>
        <el-button type="primary" :disabled="busy || !selected.length || !!conflict"  @click="confirm">确认关联（{{ selected.length }}）</el-button></template>
    </el-drawer>
  </div>
</template>

<style scoped>
.part { padding:6px 40px; color:var(--text-soft) }
.bar { display:flex; gap:14px; align-items:center; flex-wrap:wrap; margin:20px 0 10px }
.bar b { color:var(--text); font-size:15px }
</style>
