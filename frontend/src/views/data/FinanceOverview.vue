<script>
const overviewCache = new Map()
const overviewCacheTtl = 5 * 60_000
let overviewSession

async function loadOverviewData(session, key, fetchData) {
  if (overviewSession !== session) {
    overviewSession = session
    overviewCache.clear()
  }
  const cached = overviewCache.get(key)
  if (cached?.expiresAt > Date.now()) return cached.data

  const data = await fetchData()
  if (overviewSession === session) {
    overviewCache.set(key, { data, expiresAt: Date.now() + overviewCacheTtl })
  }
  return data
}
</script>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { BarChart, PieChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { getInventoryValuation, getPlatformStockAnalysis } from '../../api/inventory'
import { getQuarterlyProfit, getSalesProfitAnalysis } from '../../api/salesProfit'
import ThemedChart from '../../components/common/ThemedChart.vue'
import { useAuthStore } from '../../stores/auth'
import { useThemeStore } from '../../stores/theme'
import { DEFAULT_INVENTORY_PRODUCT_TYPES } from '../../constants/inventory'

use([CanvasRenderer, BarChart, PieChart, GridComponent, TooltipComponent])

const auth = useAuthStore()
const router = useRouter()
const theme = useThemeStore()
const canSeeStock = computed(() => auth.hasPermission('inventory.view'))
const canSeeProfit = computed(() => auth.hasPermission('sales.profit.view'))
const brands = ['兰蔻', 'YSL', '资生堂', '赫莲娜', '植村秀']
const inventory = ref(null)
const profit = ref(null)
const quarterly = ref(null)
const quarterlyLoading = ref(false)
const quarterlyError = ref(false)
const inventoryLoading = ref(false)
const profitLoading = ref(false)
const inventoryError = ref(false)
const profitError = ref(false)
const inventorySource = ref('warehouse')
const currency = new Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY' })
const percent = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 1 })
const compact = new Intl.NumberFormat('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const integer = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 0 })
const money = value => value == null ? '—' : currency.format(value)
const rate = value => value == null ? '—' : `${percent.format(value)}%`
const wan = (value, formatter = compact) => formatter.format(value / 10000)
const platform = ref({ date: null, amount: null, brands: [] })
const platformError = ref(false)
const stockTotals = computed(() => (inventory.value || []).reduce((totals, row) => ({
  amount: totals.amount + row.amount,
  availableAmount: totals.availableAmount + row.availableAmount,
  missingStock: totals.missingStock + row.missingStock,
}), { amount: 0, availableAmount: 0, missingStock: 0 }))
const inventoryDate = computed(() => {
  const dates = (inventory.value || []).map(row => row.updatedAt?.slice(0, 10)).filter(Boolean).sort()
  if (!dates.length) return '—'
  return dates[0] === dates.at(-1) ? dates[0] : `${dates[0]} 至 ${dates.at(-1)}`
})
const inventorySlices = computed(() => [
  { name: '吉客云库存（五品牌）', value: inventory.value ? stockTotals.value.amount : null, itemStyle: { color: chartStyle.value.stock } },
  { name: '抖音直营仓在仓库存货值', value: platform.value.amount, itemStyle: { color: theme.isDark ? '#edbc7c' : '#b77736' } },
])
const canCompareInventory = computed(() => (platform.value.amount ?? 0) >= 0 &&
  stockTotals.value.amount >= 0 && inventoryTotal.value > 0)
const showInventoryDates = computed(() => platform.value.date &&
  inventoryDate.value !== '—' && platform.value.date !== inventoryDate.value)
const inventoryTotal = computed(() => stockTotals.value.amount + (platform.value.amount ?? 0))
const profitSummary = computed(() => profit.value?.summary)
const platformSelected = computed(() => inventorySource.value === 'platform')
const brandInventoryRows = computed(() => (platformSelected.value ? platform.value.brands : inventory.value || [])
  .map(row => ({ ...row, amount: Number(row.amount) }))
  .filter(row => Number.isFinite(row.amount) && row.amount !== 0)
  .sort((a, b) => b.amount - a.amount))
const chartStyle = computed(() => theme.isDark
  ? { label: '#dadddf', axis: '#aeb5be', grid: '#3c424a', stock: '#86b69b', loss: '#e58a91' }
  : { label: '#283630', axis: '#56616b', grid: '#e1e7e3', stock: '#52846b', loss: '#bb4957' })

function distributionChart(rows, tooltip) {
  const colors = chartStyle.value
  return {
    animation: false,
    grid: { left: rows.some(row => row.amount < 0) ? 105 : 72, right: 105, top: 12, bottom: 38 },
    tooltip: {
      trigger: 'item',
      renderMode: 'richText',
      formatter: ({ dataIndex }) => tooltip(rows[dataIndex]),
    },
    xAxis: {
      type: 'value', name: '万元', nameLocation: 'end',
      nameTextStyle: { color: colors.axis },
      axisLabel: { color: colors.axis, formatter: value => wan(value, percent), hideOverlap: true },
      splitLine: { lineStyle: { color: colors.grid } },
      splitNumber: 3,
    },
    yAxis: {
      type: 'category', inverse: true, data: rows.map(row => row.brand),
      axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { color: colors.label, fontSize: 13 },
    },
    series: [{
      type: 'bar', barMaxWidth: 19, cursor: 'default',
      itemStyle: { color: colors.stock, borderRadius: 4 },
      label: { show: true, color: colors.label, fontSize: 12, fontWeight: 600,
        formatter: ({ value }) => wan(value) },
      data: rows.map(row => ({
        name: row.brand, value: row.amount,
        label: { position: row.amount < 0 ? 'left' : 'right' },
        ...(row.amount < 0 ? { itemStyle: { color: colors.loss } } : {}),
      })),
    }],
  }
}

const brandInventoryChart = computed(() => distributionChart(brandInventoryRows.value, row => [
  row.brand, `${platformSelected.value ? '在仓库存货值' : '库存核算价值'} ${money(row.amount)}`,
  ...(platformSelected.value
    ? []
    : [`可用库存 ${integer.format(row.availableStock)} 件 · ${money(row.availableAmount)}`,
      `缺核算价 ${integer.format(row.missingStock)} 件`]),
].join('\n')))

function openInventoryBrand({ name }) {
  if (!platformSelected.value && brands.includes(name)) {
    router.push({ path: '/inventory/valuation', query: { brand: name } })
  }
}

const inventoryChart = computed(() => ({
  animation: false,
  tooltip: { trigger: 'item', renderMode: 'richText', formatter: ({ name, value, percent }) =>
    `${name}\n${money(value)} · ${rate(percent)}` },
  series: [{
    type: 'pie', radius: ['62%', '88%'],
    itemStyle: { borderRadius: 8 },
    label: { show: false },
    data: inventorySlices.value,
  }],
}))

const profitBrands = computed(() => {
  const rows = (profit.value?.breakdown || [])
    .filter(row => row.estimated_profit != null)
    .map(row => ({ brand: row.label || '未归类', amount: Number(row.estimated_profit), margin: row.margin_rate }))
    .sort((a, b) => Math.abs(b.amount) - Math.abs(a.amount))
  const featured = rows.slice(0, 5).sort((a, b) => b.amount - a.amount)
  const remainder = Math.round((Number(profitSummary.value?.estimated_profit || 0)
    - featured.reduce((sum, row) => sum + row.amount, 0)) * 100) / 100
  if (rows.length > featured.length || remainder !== 0) {
    featured.push({ brand: '其余品牌', amount: remainder })
  }
  return featured
})
const profitChart = computed(() => distributionChart(profitBrands.value, row =>
  [row.brand, `预估毛利 ${money(row.amount)}`, ...(row.margin == null ? [] : [`毛利率 ${rate(row.margin)}`])].join('\n')
))
const quarterlyRows = computed(() => (quarterly.value?.months || [])
  .filter(row => row.estimated_profit != null)
  .map(row => ({ ...row, brand: `${row.month} 月`, amount: Number(row.estimated_profit) })))
const quarterlyChart = computed(() => distributionChart(quarterlyRows.value, row => [
  row.brand, `预估毛利 ${money(row.amount)}`, `毛利率 ${rate(row.margin_rate)}`,
  `核算价覆盖率 ${rate(row.coverage_rate)}`, `缺价销售额 ${money(row.missing_cost_amount)}`,
].join('\n')))

async function loadQuarterly() {
  quarterlyLoading.value = true
  try {
    quarterly.value = await loadOverviewData(auth.token, 'profit-2026-q3', async () => {
      const { data } = await getQuarterlyProfit()
      return data
    })
  } catch {
    quarterlyError.value = true
  } finally {
    quarterlyLoading.value = false
  }
}


async function loadInventory() {
  inventoryLoading.value = true
  inventoryError.value = false
  try {
    inventory.value = await loadOverviewData(auth.token, 'inventory', () => Promise.all(brands.map(async brand => {
      const { data } = await getInventoryValuation({ brand: [brand], scope: 'total',
        product_type: DEFAULT_INVENTORY_PRODUCT_TYPES, page_size: 10, include_platform: false })
      return { brand, amount: Number(data.metrics.core.amount), updatedAt: data.updated_at,
        availableAmount: Number(data.available_core_amount), availableStock: Number(data.available_stock),
        missingStock: Number(data.metrics.core.missing_stock) }
    })))
  } catch {
    inventoryError.value = true
  } finally {
    inventoryLoading.value = false
  }
}

async function loadProfit() {
  profitLoading.value = true
  profitError.value = false
  try {
    profit.value = await loadOverviewData(auth.token, 'profit', async () => {
      const { data } = await getSalesProfitAnalysis({ range: 'month', group_by: 'brand', page_size: 10 })
      return data
    })
  } catch {
    profitError.value = true
  } finally {
    profitLoading.value = false
  }
}

async function loadPlatform() {
  try {
    const snapshot = await loadOverviewData(auth.token, 'platform-stock-analysis-on-hand', async () => {
      const { data } = await getPlatformStockAnalysis()
      return data
    })
    if (snapshot?.basis === '在仓库存货值') platform.value = { ...snapshot, amount: Number(snapshot.amount) }
  } catch {
    platformError.value = true
  }
}

onMounted(() => {
  if (canSeeStock.value) {
    loadInventory()
    loadPlatform()
  }
  if (canSeeProfit.value) {
    loadProfit()
    loadQuarterly()
  }
})
</script>

<template>
  <div class="page-stack finance-overview">
    <section v-if="canSeeStock" v-loading="inventoryLoading" class="panel finance-panel">
      <header class="finance-heading">
        <h2>库存价值分布</h2>
        <div v-if="showInventoryDates" class="inventory-snapshot-dates finance-date">
          <span>吉客云 {{ inventoryDate }}</span>
          <span>平台送仓 {{ platform.date }}</span>
        </div>
      </header>
      <el-alert v-if="inventoryError" title="货品估值读取失败" type="error" :closable="false" />
      <template v-if="inventory || platform.amount != null">
        <el-alert v-if="platformError" title="平台在仓库存货值读取失败" type="warning" :closable="false" />
        <figure v-if="canCompareInventory" class="finance-figure inventory-doughnut">
          <ThemedChart class="finance-chart" :option="inventoryChart" autoresize
            role="img" :aria-label="inventorySlices.map(row => `${row.name} ${money(row.value)}`).join('，')" />
          <div class="inventory-doughnut-total">
            <span>已核算合计</span>
            <strong>{{ wan(inventoryTotal) }} 万元</strong>
          </div>
        </figure>
        <el-empty v-else description="暂无可展示的库存估值" :image-size="48" />
        <ul class="inventory-legend finance-panel-footer" aria-label="库存来源图例">
          <li v-for="slice in inventorySlices" :key="slice.name">
            <i :style="{ background: slice.itemStyle.color }" aria-hidden="true"></i>
            <span>{{ slice.name }}</span>
            <strong>{{ money(slice.value) }}</strong>
            <span v-if="canCompareInventory && slice.value != null" class="finance-date">{{ rate(slice.value / inventoryTotal * 100) }}</span>
          </li>
        </ul>
      </template>
    </section>
    <section v-if="canSeeProfit" v-loading="profitLoading" class="panel finance-panel">
      <header class="finance-heading">
        <h2>预估毛利分布</h2>
        <div v-if="profit" class="finance-heading-actions">
          <span class="finance-date">销售 {{ profit.start_date }} 至 {{ profit.end_date }}</span>
        </div>
      </header>
      <el-alert v-if="profitError" title="预估毛利读取失败" type="error" :closable="false" />
      <template v-else-if="profit">
        <figure v-if="profitBrands.length" class="finance-figure">
          <ThemedChart class="finance-chart" :option="profitChart" autoresize
            role="img" :aria-label="profitBrands.map(row => `${row.brand} ${money(row.amount)}`).join('，')" />
        </figure>
        <el-empty v-else description="该期间暂无可计算毛利的销售" :image-size="48" />
        <div class="finance-hero finance-panel-footer">
          <div class="profit-amount">
            <strong>{{ money(profitSummary?.estimated_profit) }}</strong>
            <span class="finance-rate" v-if="profitSummary?.margin_rate != null">{{ rate(profitSummary.margin_rate) }} 毛利率</span>
          </div>
          <div class="finance-scope" aria-label="毛利统计范围">
            <span>线上及线下</span>
            <span>全部品牌 · 正装、小样</span>
            <span>已核价正向销售</span>
          </div>
        </div>
      </template>
    </section>
    <section v-if="canSeeProfit" v-loading="quarterlyLoading" class="panel finance-panel finance-panel-wide">
      <header class="finance-heading">
        <h2>三季度预估毛利</h2>
        <span class="finance-date">2026-07-01 至 2026-09-30</span>
      </header>
      <el-alert v-if="quarterlyError" title="季度毛利读取失败" type="error" :closable="false" />
      <template v-else-if="quarterly">
        <div class="finance-hero">
          <div class="profit-amount">
            <strong>{{ money(quarterly.summary.estimated_profit) }}</strong>
            <span class="finance-rate">毛利率 {{ rate(quarterly.summary.margin_rate) }}</span>
            <span class="finance-date">核算价覆盖率 {{ rate(quarterly.summary.coverage_rate) }}</span>
          </div>
          <div class="finance-scope">全品牌正装、小样 · 当前核算价 · 已核价正向销售</div>
        </div>
        <figure v-if="quarterlyRows.length" class="finance-figure">
          <ThemedChart class="finance-chart" :option="quarterlyChart" autoresize role="img"
            :aria-label="quarterlyRows.map(row => `${row.brand} ${money(row.amount)}，覆盖率 ${rate(row.coverage_rate)}`).join('；')" />
        </figure>
        <el-empty v-else description="暂无可核算的销售" :image-size="48" />
      </template>
    </section>
    <section v-if="canSeeStock && (inventory || platform.amount != null)" class="panel finance-panel finance-panel-wide">
      <header class="finance-heading">
        <h2>品牌库存分布</h2>
        <div class="inventory-source-switch" role="group" aria-label="库存来源">
          <button type="button" :aria-pressed="!platformSelected" @click="inventorySource = 'warehouse'">吉客云</button>
          <button type="button" :aria-pressed="platformSelected" @click="inventorySource = 'platform'">抖音直营仓</button>
        </div>
      </header>
      <figure v-if="brandInventoryRows.length" class="finance-figure">
        <ThemedChart class="finance-chart" :option="brandInventoryChart" autoresize @click="openInventoryBrand"
          role="img" :aria-label="brandInventoryRows.map(row => `${row.brand} ${money(row.amount)}`).join('，')" />
      </figure>
      <el-empty v-else description="暂无库存估值" :image-size="48" />
    </section>
  </div>
</template>

<style scoped>
.finance-overview { gap: 14px; }
.finance-panel { --finance-accent: var(--theme-primary, #527f2e); display: grid; align-content: start; gap: 12px; padding: 18px; min-height: 120px; min-width: 0; }
.finance-panel .finance-heading { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; padding: 0 0 12px; }
.finance-overview > .finance-panel > .finance-heading { box-sizing: border-box; min-height: 44px; }
.finance-heading h2 { margin: 0; font-size: 17px; }
.finance-heading-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; }
.finance-date { font-size: 12px; font-variant-numeric: tabular-nums; }
.inventory-snapshot-dates { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 2px 12px; }
.finance-hero { display: grid; gap: 6px; padding: 0 0 8px; }
.finance-hero strong { font-size: clamp(24px, 4vw, 32px); line-height: 1.2; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.profit-amount, .finance-scope { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 12px; min-width: 0; }
.finance-rate { color: var(--finance-accent); font-size: 12px; font-weight: 600; }
.finance-scope { font-size: 12px; }
.finance-date, .finance-scope, .inventory-doughnut-total span {
  color: color-mix(in srgb, var(--el-text-color-secondary) 90%, var(--el-bg-color));
}
.finance-scope span + span { border-inline-start: 1px solid var(--el-border-color-light); padding-inline-start: 12px; }
.finance-panel-wide { grid-column: 1 / -1; }
.inventory-source-switch { display: inline-flex; gap: 2px; padding: 2px; border-radius: 6px; background: var(--el-fill-color-light); }
.inventory-source-switch button { border: 0; border-radius: 4px; padding: 4px 8px; background: transparent; color: var(--el-text-color-regular); font: inherit; font-size: 12px; cursor: pointer; }
.inventory-source-switch button[aria-pressed="true"] { background: var(--el-bg-color); color: var(--finance-accent); font-weight: 600; }
.inventory-source-switch button:focus-visible { outline: 2px solid var(--finance-accent); outline-offset: -2px; }
.finance-figure { margin: 0; min-width: 0; }
.finance-chart { width: 100%; height: 248px; }
.inventory-doughnut { position: relative; }
.inventory-doughnut-total { position: absolute; inset: 0; display: grid; place-content: center; gap: 4px; text-align: center; pointer-events: none; }
.inventory-doughnut-total span { font-size: 12px; }
.inventory-doughnut-total strong { font-size: 15px; font-variant-numeric: tabular-nums; }
.inventory-legend { display: grid; gap: 7px; margin: 0; padding: 0; list-style: none; }
.inventory-legend li { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 8px; font-size: 12px; }
.inventory-legend i { width: 17px; height: 5px; border-radius: 3px; }
.inventory-legend strong { font-variant-numeric: tabular-nums; }
@media (min-width: 1280px) {
  .finance-overview:has(> .finance-panel:not(.finance-panel-wide) + .finance-panel:not(.finance-panel-wide)) {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    align-items: stretch;
  }
  .finance-panel-footer { min-height: 64px; align-content: start; }
}
@media (max-width: 580px) {
  .finance-panel { padding: 12px; }
}
</style>
