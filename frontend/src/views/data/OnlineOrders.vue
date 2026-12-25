<script setup>
import {computed, ref, onMounted} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import {onlineOrders} from '../../api/groupBuy'
import JdProcurement from './JdProcurement.vue'
import JdReceipts from '../../components/groupBuy/JdReceipts.vue'

const route = useRoute()
const router = useRouter()
const inbound = route.path.endsWith('/inbound')
const orders = ref([])
const busy = ref(false)
const channels = computed(()=> [...new Set(orders.value.map(r=>r.channel))])
const rows = computed(()=>orders.value.filter(r=>!route.query.channel || r.channel===route.query.channel))
const current = computed(()=>rows.value.find(r=>r.key===route.query.order))
const format = n=>n.toLocaleString('zh-CN')
const columns = {ordered:'下单', received:'已确认到货数量'}
const detailColumns = {...columns, pending:'待入库'}

function orderStatus(row) {
  return row.pending ? '进行中' : '已到齐'
}
function select(row) {
  router.push({query:{channel:route.query.channel, order:row?.key}})
}
function jump() {
  router.push({path:inbound?'/group-buy/online':'/group-buy/online/inbound',query:route.query})
}
async function load() {
  busy.value=true
  try {
    const {data}=await onlineOrders()
    orders.value=[...data].sort((a,b)=>b.imported.localeCompare(a.imported)).map(o=>({...o,key:o.kind+'-'+o.id,count:o.items.length,pending:o.ordered-o.received}))
  } finally {busy.value=false}
}
onMounted(load)
</script>

<template>
  <section class="online" v-loading="busy">
    <header class="heading">
      <div>
        <el-button v-if="inbound" link @click="jump">← 采购下单表</el-button>
        <h2>{{inbound?'采购入库关联':'采购订单'}}</h2>
      </div>
      <el-button v-if="!inbound && !current" @click="jump">采购入库关联</el-button>
    </header>
    <article v-if="!current" class="order-picker">
      <header>
        <div>
          <h3>选择采购订单</h3>
          <p>按导入日期从新到旧排列，选择后查看{{inbound?'对应途径的采购入库':'订单明细'}}。</p>
        </div>
        <el-select :model-value="route.query.channel" clearable placeholder="全部线上途径" style="width:180px" @change="v=>router.replace({query:{channel:v||undefined}})">
          <el-option v-for="name in channels" :key="name" :value="name" :label="name"/>
        </el-select>
      </header>
      <el-table :data="rows" @row-click="select" empty-text="暂无采购订单">
        <el-table-column prop="imported" label="导入日期" sortable width="135"/>
        <el-table-column prop="channel" label="线上途径" sortable width="130"/>
        <el-table-column prop="filename" label="订单" sortable min-width="220"/>
        <el-table-column prop="count" label="商品数" sortable align="right" width="100"/>
        <el-table-column v-for="(label,key) in columns" :key="key" :prop="key" :label="label" sortable align="right" :width="key==='received'?160:110" :formatter="r=>format(r[key])"/>
        <el-table-column label="状态" width="105"><template #default="{row}"><el-tag :type="row.pending?'warning':'success'">{{ orderStatus(row) }}</el-tag></template></el-table-column>
        <el-table-column width="110" fixed="right"><template #default="{row}"><el-button link type="primary" @click.stop="select(row)">{{ inbound?'查看入库':'查看订单' }}</el-button></template></el-table-column>
      </el-table>
    </article>
    <template v-else>
      <header>
        <el-button @click="select(null)">选择采购订单</el-button>
        <b>{{current.channel}}</b>{{current.filename}}
        <el-tag v-if="!inbound" size="small" :type="current.pending?'warning':'success'">{{current.pending?'进行中':'已到齐'}}</el-tag>
        <span v-if="inbound" class="totals"><span v-for="(label,key) in detailColumns" :key="key">{{label}} <b>{{format(current[key])}}</b></span></span>
      </header>
      <template v-if="current.kind==='jd'">
        <article v-if="inbound"><JdReceipts :key="current.key" :sheet-id="current.id" @updated="load"/></article>
        <JdProcurement v-else @inbound="jump" @refresh="load" :key="current.key" :order="current"/>
      </template>
    </template>
  </section>
</template>

<style scoped>
.online { min-width:0; color:var(--text-soft); font-size:13px }
header,.totals { display:flex; flex-wrap:wrap; gap:14px; align-items:center }
header { margin-bottom:16px }
 .heading {justify-content:space-between;margin-bottom:20px}
.heading .el-button.is-link {font-size:13px}
h2 {font-size:21px;margin:8px 0 0}
.order-picker {padding:20px;border:1px solid var(--border-color,#e4e7ed);border-radius:7px}
.order-picker h3 {font-size:16px;margin:0;color:var(--text)}
.order-picker p {font-size:12px;margin:8px 0 0}
h2,b { color:var(--text) }
b { font-size:14px }
.totals { margin-left:auto; font-variant-numeric:tabular-nums }
article { background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:16px; min-width:0 }
article>header { justify-content:space-between }
article:has(>header) :deep(.el-table__row) { cursor:pointer }
</style>
