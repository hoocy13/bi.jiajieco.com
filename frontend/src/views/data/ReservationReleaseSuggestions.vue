<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getReservationReleaseSuggestions } from '../../api/inventory'
import { exportExcel } from '../../api/exports'
import { useAuthStore } from '../../stores/auth'
import VChart from '../../components/common/ThemedChart.vue'
import { useThemeStore } from '../../stores/theme'
import { reservationChartColors } from '../../utils/chartColors'

const route = useRoute()
const router = useRouter()
const theme = useThemeStore()
const auth = useAuthStore()
const channel = ref(String(route.query.releaseChannel || ''))
const warehouse = ref(String(route.query.releaseWarehouse || ''))
const applicant = ref(String(route.query.releaseApplicant || ''))
const keyword = ref(String(route.query.releaseKeyword || ''))
const bucket = ref(String(route.query.releaseBucket || ''))
const sort = ref(route.query.releaseSort === 'remaining' ? 'remaining' : 'expires_at')
const descending = ref(route.query.releaseDesc === '1')
const page = ref(Math.max(1, Number.parseInt(route.query.releasePage, 10) || 1))
const pageSize = 20
const loading = ref(false)
const error = ref(false)
const result = ref(null)
const detailsOpen = ref(true)
const exporting = ref(false)
let appliedFilters = null
let request = 0

const qty = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 4 })
const quantity = (value) => qty.format(value ?? 0)
const axisQuantity = new Intl.NumberFormat('zh-CN', { notation: 'compact', maximumFractionDigits: 1 })
const expired = computed(() => result.value?.buckets.find(item => item.key === 'expired'))
const upcoming = computed(() => result.value?.buckets.find(item => item.key === 'week'))
const selectedBucket = computed(() => result.value?.buckets.find(item => item.key === bucket.value))
const kpis = computed(() => result.value ? [
  { label: '在预留单 SKU 数', value: result.value.summary.sku_count, unit: '种' },
  { label: '预留货品数量', value: result.value.summary.remaining, unit: '件' },
  { label: '已到期 SKU 数', value: expired.value.sku_count, unit: '种', bucket: 'expired' },
  { label: '7 天内到期 SKU 数', value: upcoming.value.sku_count, unit: '种', bucket: 'week' },
] : [])

const colors = computed(() => reservationChartColors(theme))
const datedBuckets = computed(() => result.value?.buckets.filter(item => item.key !== 'unknown') ?? [])
const percent = new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 1 })
const bucketShare = (value) => percent.format(result.value?.summary.remaining ? value / result.value.summary.remaining : 0)
const expiryRowClass = ({ row }) => row.expiry_bucket !== 'expired' && !row.manual_expiring_soon ? 'expiry-row-muted' : ''
const distribution = computed(() => ({
  tooltip: {
    trigger: 'item',
    renderMode: 'richText',
    formatter: ({ dataIndex }) => {
      const item = datedBuckets.value[dataIndex]
      return `${item.label} ${quantity(item.sku_count)}种；${quantity(item.remaining)}件；${bucketShare(item.remaining)}`
    },
  },
  grid: { left: 85, right: 25, top: 12, bottom: 33 },
  xAxis: { type: 'value', axisLabel: { formatter: value => axisQuantity.format(value) } },
  yAxis: { type: 'category', inverse: true, data: datedBuckets.value.map(item => item.label) },
  series: [{ type: 'bar', barMaxWidth: 19, data: datedBuckets.value.map(item => ({
    value: item.remaining, itemStyle: { color: colors.value[item.key], borderRadius: [0, 5, 5, 0] },
  })) }],
}))
const trend = computed(() => ({
  tooltip: {
    trigger: 'axis',
    renderMode: 'richText',
    formatter: ([point]) => {
      const week = result.value.trend[point.dataIndex]
      return [`${week.week} 起`, `SKU 数  ${quantity(week.sku_count)} 种`, `到期数量  ${quantity(week.remaining)} 件`].join('\n')
    },
  },
  grid: { left: 52, right: 20, top: 16, bottom: 33 },
  xAxis: { type: 'category', data: result.value?.trend.map(item => item.week.slice(5)) },
  yAxis: { type: 'value', axisLabel: { formatter: value => axisQuantity.format(value) } },
  series: [{ type: 'line', color: colors.value.primary, symbolSize: 7, areaStyle: { opacity: 0.1 },
    data: result.value?.trend.map(item => item.remaining) }],
}))

async function load(nextPage = 1) {
  const version = ++request
  loading.value = true
  error.value = false
  page.value = nextPage
  const params = { channel: channel.value || '', warehouse: warehouse.value || '', applicant: applicant.value || '', keyword: keyword.value.trim(),
    bucket: bucket.value, sort: sort.value, descending: descending.value, page: nextPage, page_size: pageSize }
  try {
    const response = await getReservationReleaseSuggestions(params)
    if (version !== request) return
    result.value = response.data
    const { page: _page, page_size: _pageSize, ...filters } = params
    appliedFilters = filters
    const lastPage = Math.max(1, Math.ceil(result.value.total / pageSize))
    if (nextPage > lastPage) return load(lastPage)
    router.replace({ query: {
      view: 'release',
      ...(params.channel ? { releaseChannel: params.channel } : {}),
      ...(params.warehouse ? { releaseWarehouse: params.warehouse } : {}),
      ...(params.applicant ? { releaseApplicant: params.applicant } : {}),
      ...(params.keyword ? { releaseKeyword: params.keyword } : {}),
      ...(params.bucket ? { releaseBucket: params.bucket } : {}),
      ...(params.sort === 'remaining' ? { releaseSort: params.sort } : {}),
      ...(params.descending ? { releaseDesc: '1' } : {}),
      ...(nextPage > 1 ? { releasePage: nextPage } : {}),
    } })
  } catch {
    if (version === request) error.value = true
  } finally {
    if (version === request) loading.value = false
  }
}

function setBucket(value) {
  bucket.value = value || ''
  detailsOpen.value = true
  load()
}

async function exportDetails() {
  if (exporting.value || !appliedFilters) return
  exporting.value = true
  try {
    const response = await exportExcel('reservation-release', appliedFilters)
    const url = URL.createObjectURL(response.data)
    const link = document.createElement('a')
    link.href = url
    link.download = `预留单货品明细_${result.value.today}.xlsx`
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  } catch {
    // The shared HTTP interceptor displays the error.
  } finally {
    exporting.value = false
  }
}

function reset() {
  channel.value = warehouse.value = applicant.value = keyword.value = bucket.value = ''
  load()
}

function changeSort({ prop, order }) {
  sort.value = order ? prop : 'expires_at'
  descending.value = order === 'descending'
  load()
}

onMounted(() => load(page.value))
</script>

<template>
  <section class="expiry-page" aria-label="货品预留到期">
    <header class="expiry-header panel">
      <h2>货品预留到期</h2>
      <span v-if="result" class="expiry-date">统计日 {{ result.today }}</span>
    </header>

    <form class="expiry-filters panel" @submit.prevent="load()">
      <label><span>渠道</span><el-select v-model="channel" aria-label="渠道" clearable filterable placeholder="全部渠道" @change="warehouse = ''">
        <el-option v-for="item in result?.channels" :key="item.code" :label="item.name" :value="item.code" />
      </el-select></label>
      <label><span>预留仓库</span><el-select v-model="warehouse" aria-label="预留仓库" clearable filterable placeholder="全部仓库">
        <el-option v-for="item in result?.warehouses" :key="item" :label="item" :value="item" />
      </el-select></label>
      <label><span>申请人</span><el-select v-model="applicant" aria-label="申请人" clearable filterable placeholder="搜索申请人">
        <el-option v-for="name in result?.applicants" :key="name" :label="name" :value="name" />
      </el-select></label>
      <label class="expiry-search"><span>关键词</span><el-input v-model="keyword" aria-label="关键词" clearable maxlength="100" placeholder="单号、货号、名称或申请人" /></label>
      <div><el-button type="primary" native-type="submit">查询</el-button><el-button @click="reset">重置</el-button></div>
    </form>

    <div v-loading="loading" class="expiry-content">
      <el-result v-if="error" class="panel" icon="error" title="货品预留数据加载失败">
        <template #extra><el-button type="primary" @click="load(page)">重试</el-button></template>
      </el-result>
      <template v-else-if="result">
        <div class="metric-grid expiry-kpis">
          <article v-for="item in kpis" :key="item.label" class="metric-card">
            <div class="expiry-kpi-header">
              <span class="metric-label">{{ item.label }}</span>
              <el-button v-if="item.bucket" link type="primary" size="small" :aria-label="`查看${item.label}明细`"
                :aria-pressed="bucket === item.bucket" @click="setBucket(item.bucket)">查看明细</el-button>
            </div>
            <div class="metric-value"><strong>{{ quantity(item.value) }}</strong><span>{{ item.unit }}</span></div>
          </article>
        </div>

        <div class="expiry-charts">
          <section class="panel chart-panel">
            <header class="expiry-chart-header"><div><h2>到期分布</h2><p>点击柱形筛选明细</p></div><span>单位：件</span></header>
            <div class="expiry-chart-body"><VChart use-option-colors class="expiry-chart" :option="distribution" autoresize @click="setBucket(datedBuckets[$event.dataIndex]?.key)" /></div>
          </section>
          <section class="panel chart-panel">
            <header class="expiry-chart-header"><div><h2>未来 8 周到期量</h2><p>按周汇总到期的剩余预留</p></div><span>单位：件</span></header>
            <div class="expiry-chart-body"><VChart use-option-colors class="expiry-chart" :option="trend" autoresize /></div>
          </section>
        </div>

        <section class="panel expiry-list">
          <header class="expiry-list-header">
            <h2>货品明细 <span class="panel-source">{{ quantity(result.total) }} 行</span></h2>
            <div class="header-actions expiry-detail-actions">
              <el-select v-model="bucket" aria-label="到期范围" clearable placeholder="全部到期范围" @change="setBucket">
              <el-option v-for="item in result.buckets" :key="item.key" :label="item.label" :value="item.key" />
              </el-select>
              <el-button class="bi-secondary-action" v-if="auth.hasPermission('data.export')" :icon="'Download'" :loading="exporting"
                :disabled="loading || !result.total" @click="exportDetails">导出 Excel</el-button>
              <el-button class="bi-secondary-action" :icon="detailsOpen ? 'ArrowUp' : 'ArrowDown'" :aria-expanded="detailsOpen"
                aria-controls="reservation-expiry-details" @click="detailsOpen = !detailsOpen">{{ detailsOpen ? '收起明细' : '展开明细' }}</el-button>
            </div>
          </header>
          <div id="reservation-expiry-details" v-show="detailsOpen">
          <el-table :data="result.items" :row-class-name="expiryRowClass" empty-text="没有符合条件的预留货品" @sort-change="changeSort"
            :default-sort="{ prop: sort, order: descending ? 'descending' : 'ascending' }">
            <el-table-column label="货品详情" min-width="225" show-overflow-tooltip>
              <template #default="{ row }"><strong>{{ row.product || row.sku }}</strong><div class="expiry-muted">{{ row.sku }}</div></template>
            </el-table-column>
            <el-table-column label="使用结束日期" prop="expires_at" min-width="170" sortable="custom">
              <template #default="{ row }">
                <strong :class="{ 'expiry-overdue': row.expiry_bucket === 'expired', 'expiry-soon': row.manual_expiring_soon }"
                  :title="row.manual_expiring_soon ? '手工释放 · 24 小时内到期' : undefined">{{ row.expires_at ? String(row.expires_at).replace('T', ' ').slice(0, 19) : '—' }}</strong>
              </template>
            </el-table-column>
            <el-table-column label="剩余预留" prop="remaining" align="right" min-width="105" sortable="custom"><template #default="{ row }">{{ quantity(row.remaining) }}</template></el-table-column>
            <el-table-column label="预留单 / 对象" min-width="185" show-overflow-tooltip>
              <template #default="{ row }">{{ row.number }}<div class="expiry-muted">{{ row.owners || '—' }}</div></template>
            </el-table-column>
            <el-table-column prop="applicant" label="申请人" min-width="88" show-overflow-tooltip />
            <el-table-column prop="release_type" label="释放方式" min-width="116" />
            <el-table-column prop="warehouse" label="预留仓库" min-width="110" show-overflow-tooltip />
          </el-table>
          <footer class="expiry-footer">
            <span>{{ selectedBucket?.label || '全部' }} · {{ quantity(result.total) }} 条</span>
            <el-pagination v-if="result.total > pageSize" :current-page="page" :page-size="pageSize"
              :total="result.total" layout="prev, pager, next" @current-change="load" />
          </footer>
          </div>
        </section>
      </template>
    </div>
  </section>
</template>

<style scoped>
.expiry-page, .expiry-content { display: grid; gap: 14px; min-width: 0; }
.expiry-content { min-height: 140px; }
.expiry-header, .expiry-list-header { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 14px 18px; }
.expiry-header h2, .expiry-list-header h2 { margin: 0; font-size: 18px; }
.expiry-list-header p, .expiry-muted, .expiry-date { margin: 4px 0 0; color: var(--el-text-color-secondary); font-size: 12px; }
.expiry-filters { display: flex; align-items: end; flex-wrap: wrap; gap: 12px; padding: 12px 16px; }
.expiry-filters label { display: grid; gap: 4px; width: 150px; font-size: 12px; }
.expiry-filters .expiry-search { width: 235px; max-width: 100%; }
.expiry-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.expiry-kpi-header { display: flex; justify-content: space-between; align-items: center; gap: 4px 12px; flex-wrap: wrap; min-height: 20px; }
.expiry-kpi-header .el-button { min-height: 20px; padding: 0; }
.expiry-kpi-header .el-button[aria-pressed='true'] { text-decoration: underline; }
.expiry-kpis .metric-value { flex-wrap: wrap; }
.expiry-kpis strong { font-size: clamp(19px, 1.8vw, 27px); font-variant-numeric: tabular-nums; }
.expiry-charts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.expiry-charts > section, .expiry-list { min-width: 0; overflow: hidden; }
.panel .expiry-chart-header { min-height: 0; padding: 14px 18px 12px; gap: 12px; }
.expiry-chart-header p { margin: 4px 0 0; color: var(--muted); font-size: 12px; line-height: 1.45; }
.expiry-chart-header > span { color: var(--muted); font-size: 12px; white-space: nowrap; }
.expiry-chart-body { padding: 5px 12px 3px; }
.expiry-chart { height: 224px; }
.expiry-list :deep(.expiry-row-muted td), .expiry-list :deep(.expiry-row-muted .expiry-muted) { color: var(--el-text-color-secondary); }
.expiry-list-header .el-select { width: 155px; }
.expiry-detail-actions { flex-wrap: wrap; }
.expiry-detail-actions .el-button + .el-button { margin-left: 0; }
.expiry-overdue { color: var(--el-color-danger); }
.expiry-soon { color: var(--el-color-warning-dark-2); }
.expiry-footer { display: flex; justify-content: space-between; align-items: center; padding: 12px 16px; font-size: 13px; }
@media (max-width: 800px) {
  .expiry-charts { grid-template-columns: 1fr; }
  .expiry-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .expiry-list-header { flex-wrap: wrap; }
}
</style>
