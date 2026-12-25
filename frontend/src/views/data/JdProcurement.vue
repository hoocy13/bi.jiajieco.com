<script setup>
import { computed } from 'vue'
import { bundleProgress } from '../../utils/bundleProgress.mjs'

const props = defineProps({ order: Object })
defineEmits(['inbound'])
const plans = computed(() => props.order.plans)
const columns = {normal:'正常到货', replacement:'替换到货', pending:'待入库'}
const stores = computed(() => [{
  name: props.order.channel === '京东慧采' ? '慧采' : props.order.channel,
  groups: bundleProgress(plans.value, props.order.items)
}])
const quantity = value => value.toLocaleString('zh-CN')
const money = value => value.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const percent = value => (100 * value).toFixed(2) + '%'

const summary = computed(() => {
  let paid = 0
  let units = 0
  let sets = 0

  for (const plan of plans.value) {
    const size = plan.sets || 0
    sets += size
    paid += payment(plan) * size

    for (const item of plan.items) units += item.count * size
  }
  return { sets, units, paid }
})
const sheetPpi = computed(() => plans.value.reduce((sum, plan) => sum + payment(plan), 0)
  / plans.value.reduce((sum, plan) => sum + rsp(plan), 0))
function basePrice(plan) {
  const main = plan.items[0]
  return main.price * main.count
}
function payment(plan) {
  return basePrice(plan) * plan.discount
}
function rsp(plan) {
  return plan.items.reduce((sum, item) => sum + item.price * item.count, 0)
}
</script>

<template>
  <section class="jd">
    <template v-if="plans.length">
      <div class="metrics">
        <div>拍单套数<strong>{{ quantity(summary.sets) }}</strong></div>
        <div>备货件数<strong>{{ quantity(summary.units) }}</strong></div>
        <div>预计实付（元）<strong>{{ money(summary.paid) }}</strong></div>
        <div>券后 PPI（原表）<strong>{{ percent(sheetPpi) }}</strong></div>
      </div>
      <article>
        <header>
          <b>下单表</b>
          <el-button @click="$emit('inbound')">采购入库关联</el-button>
        </header>
        <div class="sheet">
          <table>
            <thead>
              <tr>
                <th rowspan="2">商品 SKU</th><th rowspan="2">商品简称</th>
                <th rowspan="2">单件 RSP</th><th rowspan="2">TTL RSP</th>
                <th rowspan="2">拍单方式</th><th rowspan="2">拍单件数</th><th rowspan="2">总 RSP</th>
                <th colspan="2">PPI</th><th colspan="2">到手价</th>
                <th rowspan="2">总件数</th><th rowspan="2">套数</th><th colspan="2">出货金额</th>
                <th v-for="store in stores" :key="store.name" :colspan="Object.keys(columns).length" class="edge">{{store.name}}</th>
              </tr>
              <tr><th>券前</th><th>券后</th><th>实付</th><th>折扣</th><th>TTL RSP</th><th>实付</th>
                <template v-for="store in stores" :key="store.name">
                  <th v-for="(label,field) in columns" :key="field" class="arrival">{{label}}</th>
                </template>
              </tr>
            </thead>
            <tbody v-for="(plan, group) in plans" :key="group">
              <tr v-for="(item, index) in plan.items" :key="index" :class="{main: index === 0}">
                <td>{{ item.sku }}</td><td>{{ item.name }}</td>
                <td>{{ money(item.price) }}</td><td>{{ index ? '' : money(basePrice(plan)) }}</td>
                <td>{{ index ? '' : '慧采' }}</td><td>{{ item.count }}</td>
                <template v-if="!index">
                  <td>{{ money(rsp(plan)) }}</td>
                  <td>{{ percent(basePrice(plan) / rsp(plan)) }}</td>
                  <td>{{ percent(payment(plan) / rsp(plan)) }}</td>
                  <td>{{ money(payment(plan)) }}</td><td>{{ percent(plan.discount) }}</td>
                </template>
                <td v-else colspan="5"></td>
                <td>{{ quantity(item.count * (plan.sets || 0)) }}</td>
                <template v-if="!index">
                  <td>{{ quantity(plan.sets) }}</td>
                  <td>{{ money(basePrice(plan) * (plan.sets || 0)) }}</td>
                  <td>{{ money(payment(plan) * (plan.sets || 0)) }}</td>
                </template>
                <td v-else colspan="3"></td>
                <template v-for="store in stores" :key="store.name">
                  <td v-for="(_,field) in columns" :key="field" class="arrival">{{ store.groups[group].rows[index][field] ? quantity(store.groups[group].rows[index][field]) : '' }}</td>
                </template>
              </tr>
            </tbody>
          </table>
        </div>
        <small>共用商品按套组顺序估算分配。</small>
      </article>
    </template>
  </section>
</template>

<style scoped>
.jd { display:grid; gap:16px; min-width:0; grid-template-columns:minmax(0,1fr); color:var(--text-soft); font-size:13px }
header { display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap }
h2 { color:var(--text); margin:0 0 6px; font-size:20px }
.metrics { display:flex; flex-wrap:wrap; gap:12px 28px }
article { background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:16px; min-width:0 }
strong { color:var(--text); margin-left:8px; font-size:15px }
article header { margin-bottom:16px }
small { font-size:12px }
article small { display:block; margin-top:14px }
.sheet { overflow:auto; max-height:calc(100dvh - 365px); min-height:240px }
.sheet th,.sheet td {padding:7px 6px;font-size:12px}
.sheet .arrival {min-width:62px;font-variant-numeric:tabular-nums}
.sheet .arrival,.sheet .edge {border-left:1px solid var(--border)}
.sheet td:nth-child(2) {position:sticky;left:0;background:var(--surface)}
 .sheet .main td:nth-child(2) {background:linear-gradient(var(--accent-soft),var(--accent-soft)),var(--surface)}
 .sheet th[rowspan]:nth-child(2) {position:sticky;left:0;background:linear-gradient(var(--theme-soft),var(--theme-soft)),var(--surface)}
table { border-collapse:separate; border-spacing:0; width:100%; white-space:nowrap; font-variant-numeric:tabular-nums }
thead { position:sticky; top:0; z-index:4; background:var(--surface) }
th,td { padding:8px 10px; border-bottom:1px solid var(--border); text-align:right }
th { text-align:center; background:var(--theme-soft) }
td:nth-child(-n+2) { text-align:left }
.main { font-weight:600; color:var(--text); background:var(--accent-soft) }
</style>
