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
import { getYearToDateProfit } from '../../api/salesProfit'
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
  { name: '吉客云库存估值（五品牌）', value: inventory.value ? stockTotals.value.amount : null, itemStyle: { color: chartStyle.value.stock } },
  { name: '抖音直营仓在仓库存货值', value: platform.value.amount, itemStyle: { color: theme.isDark ? '#edbc7c' : '#b77736' } },
])
const canCompareInventory = computed(() => (platform.value.amount ?? 0) >= 0 &&
  stockTotals.value.amount >= 0 && inventoryTotal.value > 0)
const showInventoryDates = computed(() => platform.value.date &&
  inventoryDate.value !== '—' && platform.value.date !== inventoryDate.value)
const inventoryTotal = computed(() => stockTotals.value.amount + (platform.value.amount ?? 0))
const profitSummary = computed(() => profit.value?.summary)
const profitPeriod = computed(() => profit.value?.end_date
  ? `${profit.value.start_date} 至 ${profit.value.end_date}`
  : '')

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

const brandInventorySlices = computed(() => {
  const colors = [chartStyle.value.stock, '#b77736', '#6286a6', '#8c75a3', '#a2924e', '#778752']
  return brandInventoryRows.value
    .filter(row => row.amount > 0)
    .map((row, index) => ({ ...row, color: colors[index % colors.length] }))
})
const brandInventoryTotal = computed(() => brandInventorySlices.value.reduce((total, row) => total + row.amount, 0))
const inventoryDoughnutSeries = {
  type: 'pie',
  radius: ['62%', '88%'],
  itemStyle: { borderRadius: 8 },
  label: { show: false },
}
const brandInventoryChart = computed(() => ({
  animation: false,
  tooltip: {
    trigger: 'item', renderMode: 'richText',
    formatter: ({ dataIndex, percent }) => {
      const row = brandInventorySlices.value[dataIndex]
      return [
        row.brand,
        `${platformSelected.value ? '在仓库存货值' : '库存核算价值'} ${money(row.amount)} · ${rate(percent)}`,
        ...(!platformSelected.value ? [
          `可用库存 ${integer.format(row.availableStock)} 件 · ${money(row.availableAmount)}`,
          `缺核算价 ${integer.format(row.missingStock)} 件`,
        ] : []),
      ].join('\n')
    },
  },
  series: [{
    ...inventoryDoughnutSeries,
    data: brandInventorySlices.value.map(row => ({
      name: row.brand, value: row.amount, itemStyle: { color: row.color },
      cursor: !platformSelected.value && brands.includes(row.brand) ? 'pointer' : 'default',
    })),
  }],
}))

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
    ...inventoryDoughnutSeries,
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
const monthlyRows = computed(() => (profit.value?.months || [])
  .filter(row => row.month <= Number(profit.value?.end_date?.slice(5, 7))))
const monthlyChart = computed(() => {
  const colors = chartStyle.value
  return {
    animation: false,
    grid: { left: 65, right: 18, top: 30, bottom: 32 },
    xAxis: {
      type: 'category', data: monthlyRows.value.map(row => `${row.month} 月`),
      axisLabel: { color: colors.axis, hideOverlap: true },
    },
    yAxis: {
      type: 'value', name: '万元', nameTextStyle: { color: colors.axis },
      axisLabel: { color: colors.axis, formatter: value => wan(value, percent) },
      splitLine: { lineStyle: { color: colors.grid } },
    },
    tooltip: {
      trigger: 'axis', renderMode: 'richText',
      formatter: ([{ dataIndex }]) => {
        const row = monthlyRows.value[dataIndex]
        return [`${row.month} 月`, `预估毛利 ${money(row.estimated_profit)}`,
          `毛利率 ${rate(row.margin_rate)}`, `核算价覆盖率 ${rate(row.coverage_rate)}`].join('\n')
      },
    },
    series: [{
      type: 'bar', barMaxWidth: 36,
      data: monthlyRows.value.map(row => ({
        value: row.estimated_profit,
        itemStyle: Number(row.estimated_profit) < 0 ? { color: colors.loss } : undefined,
      })),
      itemStyle: { color: colors.stock, borderRadius: 3 },
    }],
  }
})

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
    profit.value = await loadOverviewData(auth.token, 'profit-year-to-date', async () => {
      const { data } = await getYearToDateProfit()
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
            <span>库存估值合计</span>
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
    <section v-if="canSeeStock" v-loading="inventoryLoading" class="panel finance-panel">
      <header class="finance-heading">
        <h2>品牌库存分布</h2>
        <div class="inventory-source-switch" role="group" aria-label="库存来源">
          <button type="button" :aria-pressed="!platformSelected" @click="inventorySource = 'warehouse'">吉客云</button>
          <button type="button" :aria-pressed="platformSelected" @click="inventorySource = 'platform'">抖音直营仓</button>
        </div>
      </header>
      <figure v-if="brandInventorySlices.length" class="finance-figure inventory-doughnut">
        <ThemedChart class="finance-chart" :option="brandInventoryChart" autoresize @click="openInventoryBrand"
          role="img" :aria-label="brandInventorySlices.map(row => `${row.brand} ${money(row.amount)}`).join('，')" />
        <div class="inventory-doughnut-total">
          <span>库存估值合计</span>
          <strong>{{ wan(brandInventoryTotal) }} 万元</strong>
        </div>
      </figure>
      <ul v-if="brandInventorySlices.length" class="inventory-legend finance-panel-footer" aria-label="库存品牌图例">
        <li v-for="slice in brandInventorySlices" :key="slice.brand">
          <i :style="{ background: slice.color }" aria-hidden="true"></i>
          <span>{{ slice.brand }}</span>
          <strong>{{ money(slice.amount) }}</strong>
          <span class="finance-date">{{ rate(slice.amount / brandInventoryTotal * 100) }}</span>
        </li>
      </ul>
      <el-empty v-else-if="!inventoryLoading" description="暂无库存估值" :image-size="48" />
    </section>
    <section v-if="canSeeProfit" v-loading="profitLoading" class="panel finance-panel finance-panel-wide">
      <header class="finance-heading">
        <h2>品牌预估毛利</h2>
        <div v-if="profitPeriod" class="finance-heading-actions">
          <span class="finance-date">{{ profitPeriod }}</span>
        </div>
      </header>
      <el-alert v-if="profitError" title="预估毛利读取失败" type="error" :closable="false" />
      <template v-else-if="profit">
        <figure v-if="profitBrands.length" class="finance-figure">
          <ThemedChart class="finance-chart" :option="profitChart" autoresize
            role="img" :aria-label="profitBrands.map(row => `${row.brand} ${money(row.amount)}`).join('，')" />
        </figure>
        <el-empty v-else description="该期间暂无可计算毛利的销售" :image-size="48" />
        <div class="finance-scope finance-panel-footer">线上及线下 · 全品牌正装、小样</div>
      </template>
    </section>
    <section v-if="canSeeProfit" v-loading="profitLoading" class="panel finance-panel finance-panel-wide">
      <header class="finance-heading">
        <h2>本年预估毛利</h2>
        <span v-if="profitPeriod" class="finance-date">{{ profitPeriod }}</span>
      </header>
      <el-alert v-if="profitError" title="预估毛利读取失败" type="error" :closable="false" />
      <template v-else-if="profit">
        <div class="finance-hero">
          <div class="profit-amount">
            <strong>{{ money(profitSummary.estimated_profit) }}</strong>
            <span class="finance-rate">毛利率 {{ rate(profitSummary.margin_rate) }}</span>
            <span class="finance-date">核算价覆盖率 {{ rate(profitSummary.coverage_rate) }}</span>
          </div>
          <div class="finance-scope">按当前核算价估算 · 正向销售</div>
        </div>
        <figure v-if="profitSummary.estimated_profit != null" class="finance-figure">
          <ThemedChart class="finance-chart" :option="monthlyChart" autoresize role="img"
            :aria-label="monthlyRows.map(row => `${row.month} 月 ${money(row.estimated_profit)}`).join('；')" />
        </figure>
        <el-empty v-else description="暂无可核算的销售" :image-size="48" />
      </template>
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
.inventory-legend { display: grid; grid-template-columns: 17px minmax(0, max-content) max-content max-content; gap: 4px 8px; align-content: start; margin: 0; padding: 0; list-style: none; }
.inventory-legend li { display: grid; grid-column: 1 / -1; grid-template-columns: subgrid; align-items: center; min-height: 20px; font-size: 12px; line-height: 20px; }
.inventory-legend i { width: 17px; height: 5px; border-radius: 3px; align-self: center; }
.inventory-legend strong, .inventory-legend .finance-date { justify-self: end; font-variant-numeric: tabular-nums; white-space: nowrap; }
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
