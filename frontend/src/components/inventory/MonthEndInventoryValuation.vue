<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getMonthEndValuation, exportMonthEndValuation } from '../../api/inventory'
import { useAuthStore } from '../../stores/auth'
import { queryArray } from '../../utils/inventoryFilters'

const props = defineProps({ brands: Array, download: Function })
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const currentMonth = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit' }).format(new Date())
const validMonth = value => typeof value === 'string' && /^\d{4}-(0[1-9]|1[0-2])$/.test(value) && value <= currentMonth
const kinds = ['正装', '小样']
const periods = [['opening', '期初'], ['ending', '期末']]
const month = ref(validMonth(route.query.month) ? route.query.month : currentMonth)
const endMonth = ref(validMonth(route.query.end_month) && route.query.end_month >= month.value ? route.query.end_month : null)
const rangeMode = ref(endMonth.value !== null)
const monthRange = computed({
  get: () => [month.value, endMonth.value || month.value],
  set: value => {
    if (value?.length === 2) [month.value, endMonth.value] = value
  },
})
const disableFuture = date => date.getFullYear() * 100 + date.getMonth() + 1 > Number(currentMonth.replace('-', ''))
const brand = ref([route.query.month_brand, route.query.brand].find(value => props.brands.includes(value)) || props.brands[0])
const initialKinds = queryArray(route.query.month_type).filter(kind => kinds.includes(kind))
const selected = ref(initialKinds.length ? initialKinds : [...kinds])
const detailsOpen = ref(false)
const missingOnly = ref(route.query.month_missing === '1')
const data = ref(null)
const loading = ref(false)
const exporting = ref(false)
const error = ref('')
const params = computed(() => ({ month: month.value, end_month: rangeMode.value ? endMonth.value : null, brand: brand.value, product_type: selected.value }))
const rows = computed(() => (data.value?.rows || []).filter(row => !missingOnly.value || row.ending_amount == null))
const chartKinds = computed(() => kinds.filter(kind => Object.hasOwn(data.value?.categories || {}, kind)))
const maxAmount = computed(() => Math.max(1, ...chartKinds.value.flatMap(kind =>
  periods.map(([key]) => Math.abs(data.value.categories[kind][key].amount)))))
const currency = new Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY' })
const quantity = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 0 })
const percentage = new Intl.NumberFormat('zh-CN', { style: 'percent', minimumFractionDigits: 2, maximumFractionDigits: 2 })
const money = value => value == null ? '—' : currency.format(value)
const signedMoney = value => (value > 0 ? '+' : '') + money(value)
const columns = [
  ['opening_quantity', '期初数量', quantity.format], ['ending_quantity', '期末数量', quantity.format],
  ['quantity_change', '数量变动', quantity.format], ['price', '核算单价', money],
  ['opening_amount', '期初估值', money], ['ending_amount', '期末估值', money],
]

watch([month, endMonth, rangeMode, brand, selected, missingOnly], () => {
  router.replace({ query: { ...route.query, tab: 'month-end', month: month.value,
    end_month: rangeMode.value ? endMonth.value || month.value : undefined,
    month_brand: brand.value, month_type: selected.value, month_missing: missingOnly.value ? '1' : undefined } })
}, { immediate: true })
watch(params, async (value, _, onCleanup) => {
  let current = true
  onCleanup(() => { current = false })
  loading.value = true
  data.value = null
  error.value = ''
  try {
    const response = await getMonthEndValuation(value)
    if (current) data.value = response.data
  } catch (err) {
    if (current) error.value = err.response?.data?.detail || '月末库存核算读取失败'
  } finally {
    if (current) loading.value = false
  }
}, { immediate: true })

function selectKinds(value) {
  if (value.length) selected.value = value
}

async function exportRows() {
  exporting.value = true
  try {
    const filters = { ...params.value, missing_only: missingOnly.value }
    const blob = await exportMonthEndValuation(filters)
    const period = filters.end_month && filters.end_month !== filters.month ? `${filters.month}_${filters.end_month}` : filters.month
    props.download(blob, `${period}-${filters.brand}-库存核算.xlsx`)
  } finally {
    exporting.value = false
  }
}
</script>

<template>
  <section class="panel month-end-filters">
    <el-date-picker v-if="rangeMode" v-model="monthRange" type="monthrange" value-format="YYYY-MM"
      format="YYYY-MM" start-placeholder="开始月份" end-placeholder="结束月份" aria-label="核算月份范围"
      :clearable="false" :disabled-date="disableFuture" />
    <el-date-picker v-else v-model="month" type="month" value-format="YYYY-MM" format="YYYY-MM"
      aria-label="核算月份" class="month-select" :clearable="false" :disabled-date="disableFuture" />
    <el-checkbox v-model="rangeMode">跨月查询</el-checkbox>
    <el-select :model-value="selected" multiple aria-label="核算分类" class="kind-select" @update:model-value="selectKinds">
      <el-option v-for="kind in kinds" :key="kind" :label="kind" :value="kind" />
    </el-select>
    <span class="month-end-scope">
      吉客云仓内<span v-if="data"> · {{ data.opening_date }} → {{ data.ending_date }}</span>
      <span> · 按当前分仓清单及核算价回算</span>
      <span> · 抖音直营仓未计入</span>
    </span>
  </section>
  <nav class="brand-tabs month-end-brands" aria-label="月末库存品牌">
    <button v-for="item in brands" :key="item" type="button" :aria-pressed="brand === item" @click="brand = item">{{ item }}</button>
  </nav>
  <div v-loading="loading" class="month-end-content" :aria-busy="loading">
    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
    <template v-else-if="data">
      <section class="month-end-summary" aria-label="月末库存概况">
        <article v-for="[key, label] in periods" :key="key" class="panel month-end-metric" :class="{ accent: key === 'ending' }">
          <span>{{ key === 'ending' && data.ending_source === 'current' ? '最新库存' : label }}估值</span>
          <strong>{{ money(data.summary[key].amount) }}</strong>
          <small>{{ quantity.format(data.summary[key].quantity) }} 件 · 核算价覆盖率 {{ data.summary[key].coverage == null ? '—' : percentage.format(data.summary[key].coverage) }}</small>
        </article>
        <article class="panel month-end-metric">
          <span>估值变动</span>
          <strong>{{ signedMoney(data.summary.ending.amount - data.summary.opening.amount) }}</strong>
          <small>库存变动 {{ quantity.format(data.summary.ending.quantity - data.summary.opening.quantity) }} 件</small>
        </article>
      </section>
      <section v-if="data.ending_source === 'current'" class="panel month-end-detail-header">
        <h2>抖音直营仓 <small>当前品牌 · 全分类</small></h2>
        <template v-if="data.platform_inventory">
          <span>实物在库 {{ quantity.format(data.platform_inventory.on_hand) }}</span>
          <span>在途 {{ quantity.format(data.platform_inventory.in_transit) }}</span>
          <small>{{ data.platform_inventory.captured_at?.replace('T', ' ') }}</small>
        </template>
        <span v-else>暂无该品牌的已同步库存</span>
      </section>
      <section class="panel month-end-chart" aria-label="分类估值对比">
        <h2>分类估值对比</h2>
        <div v-for="kind in chartKinds" :key="kind" class="month-end-category">
          <strong>{{ kind }}</strong>
          <div v-for="[key, label] in periods" :key="key" class="month-end-bar">
            <span>{{ label }}</span>
            <div class="month-end-track" aria-hidden="true">
              <i :class="[key, { negative: data.categories[kind][key].amount < 0 }]" :style="{ width: Math.abs(data.categories[kind][key].amount) / maxAmount * 100 + '%' }"></i>
            </div>
            <b>{{ money(data.categories[kind][key].amount) }}</b>
          </div>
        </div>
      </section>
      <section class="panel month-end-detail">
        <header class="month-end-detail-header">
          <h2>货品明细 <small>{{ rows.length }} 行</small></h2>
          <el-checkbox v-if="detailsOpen" v-model="missingOnly">仅看期末缺价（{{ data.summary.ending.missing }}）</el-checkbox>
          <el-button v-if="auth.hasPermission('data.export')" :loading="exporting" @click="exportRows">导出 Excel</el-button>
          <el-button :aria-expanded="detailsOpen" aria-controls="month-end-item-details" @click="detailsOpen = !detailsOpen">
            {{ detailsOpen ? '收起明细' : '展开明细' }}
          </el-button>
        </header>
        <el-table v-show="detailsOpen" id="month-end-item-details" :data="rows" max-height="600" :default-sort="{ prop: 'ending_quantity', order: 'descending' }">
          <el-table-column prop="code" label="货品编号" min-width="120" sortable />
          <el-table-column prop="name" label="货品名称" min-width="220" show-overflow-tooltip />
          <el-table-column prop="kind" label="分类" width="75" sortable />
          <el-table-column v-for="[key, label, format] in columns" :key="key" :prop="key" :label="label"
            :min-width="key.endsWith('amount') ? 138 : 100" align="right" sortable>
            <template #default="{ row }">{{ format(row[key]) }}</template>
          </el-table-column>
        </el-table>
      </section>
    </template>
  </div>
</template>

<style scoped>
.month-end-filters, .month-end-detail-header { display:flex; align-items:center; flex-wrap:wrap; gap:10px; padding:10px 14px; }
.month-select { width:130px; }
.kind-select { width:170px; }
.month-end-scope { margin-inline-start:auto; color:var(--el-text-color-secondary); font-size:12px; }
.month-end-brands { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:5px; padding:5px; background:var(--el-bg-color); border:1px solid var(--el-border-color-light); border-radius:6px; }
.month-end-brands button { border:0; border-radius:4px; padding:8px 4px; background:transparent; color:var(--el-text-color-regular); font:inherit; cursor:pointer; }
.month-end-brands button[aria-pressed="true"] { background:var(--theme-primary,#4f8b3c); color:#fff; font-weight:600; }
.month-end-brands button:focus-visible { outline:2px solid var(--theme-primary,#4f8b3c); outline-offset:2px; }
.month-end-content { display:grid; gap:12px; min-height:100px; }
.month-end-summary { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; }
.month-end-metric { display:grid; gap:7px; padding:14px 16px; font-variant-numeric:tabular-nums; }
.month-end-metric span, .month-end-metric small { font-size:12px; color:var(--el-text-color-secondary); }
.month-end-metric strong { font-size:20px; overflow-wrap:anywhere; }
.month-end-metric.accent { background:var(--theme-primary,#4f8b3c); color:#fff; }
.month-end-metric.accent span, .month-end-metric.accent small { color:inherit; }
.month-end-chart { display:grid; gap:10px; padding:14px 16px; }
h2 { font-size:14px; margin:0; }
.month-end-category { display:grid; grid-template-columns:3em minmax(0,1fr); gap:6px 12px; align-items:center; font-size:12px; }
.month-end-category > strong { grid-row:span 2; }
.month-end-bar { display:grid; grid-template-columns:2.5em minmax(0,1fr) 10em; align-items:center; gap:8px; }
.month-end-bar b { text-align:right; font-variant-numeric:tabular-nums; }
.month-end-track { background:var(--el-fill-color-light); height:8px; border-radius:4px; }
.month-end-track i { display:block; height:100%; border-radius:inherit; background:var(--theme-primary,#4f8b3c); }
.month-end-track .opening { opacity:.48; }
.month-end-track .negative { background:var(--el-color-danger); }
.month-end-detail-header h2 { margin-inline-end:auto; }
.month-end-detail-header small { color:var(--el-text-color-secondary); font-weight:400; margin-inline-start:5px; }
.month-end-detail { min-width:0; overflow:hidden; }
@media (max-width:700px) {
  .month-end-summary { grid-template-columns:1fr; }
  .month-end-scope { width:100%; }
}
</style>
