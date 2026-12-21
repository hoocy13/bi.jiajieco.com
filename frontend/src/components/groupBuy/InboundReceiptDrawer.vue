<script setup>
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getInboundReceipt, getInboundComparison, confirmInboundReceipt, actInbound, getInboundHistory, saveInboundMapping, setInboundReceiptHold } from '../../api/groupBuy'
import { planInboundSuggestion } from '../../utils/groupBuyInboundSuggestion'
import { canReleaseReceiptLine, receiptLineStage, selectedReceiptActions, sortReceiptLines } from '../../utils/groupBuyInboundWorkspace'

const props=defineProps({modelValue:String,brand:String,options:Object,initialBatch:Number})
const emit=defineEmits(['update:modelValue','changed'])
const receipt=ref(null),loading=ref(false),busy=ref(false),failure=ref(''),selection=ref([]),table=ref(null)
const drafts=reactive({}),orders=reactive({}),defaultBatch=ref(null),defaultSource=ref(''),search=ref('')
const editing=ref(null),edit=reactive({batch_id:null,source_id:'',mode:'normal',product_id:'',credit_quantity:1,split:false,note:''}),editLoading=ref(false)
const substitutionReasons = ['规格替换', '柜台换色', '柜台换款', '新旧包装更换', '原商品缺货']
const history=ref(null),historyRows=ref([])
const draftChanged=ref(false),lineType=ref('all'),workState=ref('all')
let sequence=0,editSequence=0
const batches=computed(()=>props.options.batches.filter(b=>b.brand===props.brand))
const batch=id=>batches.value.find(b=>b.id===id)
const sources=id=>batch(id)?.sources||[]
const key=d=>`${d.batch_id}:${d.source_id}`
const rowOrders=d=>orders[key(d)]||[]
const matches=(row,d)=>rowOrders(d).filter(p=>row.barcode&&p.barcode===row.barcode)
const editable=row=>['pending','ready'].includes(row.status)&&!canReleaseReceiptLine(row)
const purchasable=row=>editable(row)&&row.purchase_eligible
const typeTag=row=>row.is_gift?'小样':row.product_type||'未分类'
const canAddSplit = row => row.status === 'confirmed' && row.mode === 'substitute' &&
  !row.normal_quantity && row.credit_quantity > 0 && row.credit_quantity < Number(row.quantity)
const ready = row => (canAddSplit(row) && drafts[row.id]?.split) ||
  (purchasable(row) && ['待确认','替代待确认'].includes(reason(row)))
const stage=row=>canAddSplit(row)&&ready(row)?'ready':receiptLineStage(row,ready(row))
const stageLabels={unmatched:'未匹配',ready:'待确认',confirmed:'已关联',excluded:'已排除',sample:'小样'}
const stageType={unmatched:'warning',ready:'primary',confirmed:'success',excluded:'info',sample:'info'}
const stageCounts=computed(()=>{const counts={all:receipt.value?.rows.length||0,unmatched:0,ready:0,confirmed:0,excluded:0,sample:0};for(const row of receipt.value?.rows||[])counts[stage(row)]++;return counts})
const visibleRows=computed(()=>{const q=search.value.trim().toLowerCase();return sortReceiptLines((receipt.value?.rows||[]).filter(r=>(workState.value==='all'||stage(r)===workState.value)&&(lineType.value==='all'||(lineType.value==='other'?!['正装','小样'].includes(r.product_type):r.product_type===lineType.value))&&(!q||`${r.name} ${r.code} ${r.barcode}`.toLowerCase().includes(q))),stage)})
const expandedProducts = reactive(new Set())
const productGroups = computed(() => {
  const groups = new Map()
  for (const row of visibleRows.value) {
    if (!row.barcode) continue
    const productKey = JSON.stringify([stage(row), row.product_type, row.code, row.barcode])
    if (!groups.has(productKey)) groups.set(productKey, { key: productKey, rows: [], quantity: 0 })
    const group = groups.get(productKey)
    group.rows.push(row)
    group.quantity += Number(row.quantity)
  }
  const byRow = new Map()
  for (const group of groups.values()) {
    if (group.rows.length < 2) continue
    for (const row of group.rows) byRow.set(row.id, group)
  }
  return byRow
})
const groupFor = row => productGroups.value.get(row.id)
const groupLeader = row => groupFor(row)?.rows[0] === row
const groupCollapsed = row => groupFor(row) && !expandedProducts.has(groupFor(row).key)
const summaryRow = row => groupLeader(row) && groupCollapsed(row)
function toggleProduct(row) {
  const { key } = groupFor(row)
  if (expandedProducts.has(key)) expandedProducts.delete(key)
  else expandedProducts.add(key)
  nextTick(() => table.value?.doLayout())
}
watch(() => props.modelValue, () => expandedProducts.clear())
const selectedActions=computed(()=>selectedReceiptActions(selection.value,ready))
const hasSelectable=computed(()=>receipt.value?.rows.some(row=>editable(row)||canReleaseReceiptLine(row)))
const label=d=>{const b=batch(d?.batch_id);return b?`${b.month} · ${b.name} · ${sources(b.id).find(s=>s.id===d.source_id)?.name||'未选柜台'}`:'未选批次'}
const n=x=>Number(x||0).toLocaleString('zh-CN')
const suggestionIssues=computed(()=>{
  const issues=(receipt.value?.rows||[]).map(r=>drafts[r.id]?.suggestionIssue).filter(Boolean)
  return {count:issues.length,reasons:[...new Set(issues)].join('；')}
})
function reason(row){
  if(receipt.value?.hold?.waiting&&editable(row))return '待补下单表'
  if(!editable(row)||!row.purchase_eligible)return row.reason
  if(row.source_issue)return row.source_issue
  const d=drafts[row.id]
  if(!d?.batch_id||!d.source_id)return '待选归属'
  if(!d.manual&&!d.automatic&&row.auto_match_reason)return row.auto_match_reason
  if(!orders[key(d)])return '正在读取下单…'
  if(d.suggestionIssue)return d.suggestionIssue
  if(d.mode==='substitute')return d.product_id&&d.credit_quantity>0&&d.note.trim()?'替代待确认':'请补齐替代商品、抵扣数量和原因'
  const count=matches(row,d).length
  return count===1?'待确认':count?'下单表条码重复':'该柜台未下单此条码'
}
const canConfirm=computed(()=>!receipt.value?.hold?.waiting&&selectedActions.value.confirm.length>0)
function compactReason(row){const value=reason(row);return ({'本批次柜台尚未绑定或没有此条码下单商品':'柜台无此条码','往来单位未对应柜台':'柜台待对应','该柜台未下单此条码':'柜台无此条码','源资料已变化，需解除原处理状态后重试':'资料变更，需解除'})[value]||value}
function clearSelection(){table.value?.clearSelection();selection.value=[]}
function selectVisible(){clearSelection();for(const row of visibleRows.value)if(!receipt.value?.hold?.waiting&&(editable(row)||canReleaseReceiptLine(row)))table.value?.toggleRowSelection(row,true)}
async function fetchOrders(lineId,d){
  if(!d.batch_id||!d.source_id)return
  const cacheKey=key(d)
  if(orders[cacheKey])return
  const r=await getInboundComparison(lineId,{batch_id:d.batch_id,source_id:d.source_id})
  orders[cacheKey]=r.data.orders
}
async function load(){
  const token=++sequence,id=props.modelValue
  if(!id)return
  loading.value=true;failure.value='';selection.value=[];receipt.value=null;draftChanged.value=false
  for(const k of Object.keys(drafts))delete drafts[k]
  for(const k of Object.keys(orders))delete orders[k]
  try{
    const r=await getInboundReceipt(id,{brand:props.brand,batch_id:props.initialBatch||undefined})
    if(token!==sequence)return
    receipt.value=r.data
    let chosen=batch(props.initialBatch)||batch(r.data.recommended_batch_id)
    if(!chosen){const counts=new Map();for(const row of r.data.rows)for(const c of row.candidates)counts.set(c.batch_id,(counts.get(c.batch_id)||0)+1);const ranked=[...counts].sort((a,b)=>b[1]-a[1]);if(ranked.length&&(!ranked[1]||ranked[0][1]>ranked[1][1]))chosen=batch(ranked[0][0]);if(!chosen&&batches.value.length===1)chosen=batches.value[0]}
    defaultBatch.value=chosen?.id||null;defaultSource.value=''
    if(chosen){const c=await getInboundComparison(r.data.rows[0].id,{batch_id:chosen.id});if(token!==sequence)return;defaultSource.value=c.data.source_id||'';if(defaultSource.value)orders[`${chosen.id}:${defaultSource.value}`]=c.data.orders}
    const requests=new Map()
    for(const row of r.data.rows){const c=row.recommendation;const d={batch_id:c?.batch_id||chosen?.id||null,source_id:c?.source_id||defaultSource.value,mode:'normal',product_id:'',credit_quantity:Number(row.quantity)>0?Number(row.quantity):1,note:'',automatic:!!c?.automatic,manual:false};drafts[row.id]=d;if(d.batch_id&&d.source_id)requests.set(key(d),{id:row.id,d})}
    await Promise.all([...requests.values()].map(({id,d})=>fetchOrders(id,d)))
    if(token!==sequence)return
    loading.value=false
    await nextTick()
    if(token!==sequence)return
    for(const row of r.data.rows)if(purchasable(row)&&drafts[row.id].automatic&&reason(row)==='待确认')table.value?.toggleRowSelection(row,true)
  }catch{if(token===sequence)failure.value='入库单读取失败，请重试'}finally{if(token===sequence)loading.value=false}
}
watch(()=>props.modelValue,()=>{editing.value=null;history.value=null;search.value='';lineType.value='all';workState.value='all';++editSequence;if(props.modelValue)load();else ++sequence},{immediate:true})
async function defaultBatchChanged(){defaultSource.value='';if(!defaultBatch.value||!receipt.value)return;try{const id=defaultBatch.value,r=await getInboundComparison(receipt.value.rows[0].id,{batch_id:id});if(defaultBatch.value!==id)return;defaultSource.value=r.data.source_id||'';if(defaultSource.value)orders[`${id}:${defaultSource.value}`]=r.data.orders}catch{}}
async function applyDefault(){
  if(!selectedActions.value.exclude.length||!defaultBatch.value||!defaultSource.value)return ElMessage.warning('请选择待处理商品、批次和柜台')
  busy.value=true
  try{await fetchOrders(selection.value[0].id,{batch_id:defaultBatch.value,source_id:defaultSource.value});for(const row of selection.value)if(purchasable(row))Object.assign(drafts[row.id],{batch_id:defaultBatch.value,source_id:defaultSource.value,mode:'normal',split:false,product_id:'',note:'',manual:true,automatic:false,suggestionIssue:''});draftChanged.value=true}catch{}finally{busy.value=false}
}
async function rememberCounter(){
  const b=batch(defaultBatch.value),s=sources(defaultBatch.value).find(s=>s.id===defaultSource.value)
  if(!b||!s||!receipt.value)return
  try{await ElMessageBox.confirm(`记住“${receipt.value.supplier}”对应“${s.name}”，并重新自动匹配本单？未确认的归属设置将重新生成。`,'记住柜台对应')}catch{return}
  busy.value=true
  const existing=props.options.aliases.find(a=>a.brand===props.brand&&a.supplier===receipt.value.supplier)
  try{await saveInboundMapping({batch_id:b.id,revision:b.revision,source_id:s.id,supplier:receipt.value.supplier,supplier_code:existing?.supplier_code||undefined});emit('changed');await load();ElMessage.success('已记住柜台对应并重新匹配')}catch{}finally{busy.value=false}
}
function selectReady(){table.value?.clearSelection();for(const row of visibleRows.value)if(purchasable(row)&&reason(row)==='待确认')table.value?.toggleRowSelection(row,true)}
async function adoptSuggestion(){
  const suggestion=receipt.value?.suggestion,b=batch(props.initialBatch)
  if(!suggestion?.source_id||!b||receipt.value.hold?.waiting)return
  busy.value=true
  try{
    const d={batch_id:b.id,source_id:suggestion.source_id}
    await fetchOrders(receipt.value.rows[0].id,d)
    const plan=planInboundSuggestion(receipt.value.rows,rowOrders(d))
    search.value='';lineType.value='all';workState.value='all';await nextTick()
    table.value?.clearSelection();defaultBatch.value=b.id;defaultSource.value=d.source_id
    let count=0
    for(const item of plan){
      Object.assign(drafts[item.id],d,{mode:'normal',split:false,product_id:'',note:'',manual:true,automatic:false,suggestionIssue:item.issue})
      if(item.selectable){table.value?.toggleRowSelection(receipt.value.rows.find(r=>r.id===item.id),true);count++}
    }
    if(plan.length)draftChanged.value=true
    if(count)ElMessage.success(`已带入归属，勾选 ${count} 项`)
    else ElMessage.warning(suggestionIssues.value.reasons||'无可勾选项')
  }catch{}finally{busy.value=false}
}
async function openEdit(row){
  editing.value=row
  const existing=canAddSplit(row)
    ? { mode:'substitute', batch_id:row.batch_id, source_id:row.source_id,
        product_id:row.product_id, credit_quantity:row.credit_quantity, note:row.note, split:true }
    : { split:false, ...drafts[row.id] }
  Object.assign(edit,existing)
  await loadEditOrders()
}
const splitNormal = computed(() => edit.split && editing.value
  ? Number(editing.value.quantity) - Number(edit.credit_quantity) : 0)
const splitMatch = computed(() => editing.value ? matches(editing.value,edit) : [])

async function loadEditOrders(){const token=++editSequence;editLoading.value=true;try{await fetchOrders(editing.value.id,{...edit})}catch{}finally{if(token===editSequence)editLoading.value=false}}
async function editBatchChanged(){edit.source_id='';edit.product_id='';if(!edit.batch_id)return;const token=++editSequence;editLoading.value=true;try{const r=await getInboundComparison(editing.value.id,{batch_id:edit.batch_id});if(token!==editSequence)return;edit.source_id=r.data.source_id||'';if(edit.source_id)orders[key(edit)]=r.data.orders}catch{}finally{if(token===editSequence)editLoading.value=false}}
async function saveEdit(){
  const row=editing.value
  if(!row||editLoading.value)return
  if(!edit.batch_id||!edit.source_id)return ElMessage.warning('待选归属')
  const note=edit.note.trim()
  if(edit.mode==='substitute'&&(!edit.product_id||!edit.credit_quantity||!note)){
    return ElMessage.warning('请填写替代商品、抵扣数量和原因')
  }
  if(edit.mode==='substitute'&&note.length>500)return ElMessage.warning('替代原因不能超过500字')
  if(edit.mode==='substitute'&&edit.split&&
     (splitNormal.value<=0||splitMatch.value.length!==1||splitNormal.value>splitMatch.value[0].waiting)){
    return ElMessage.warning('正常部分须唯一匹配同条码商品，且数量不能超过待到量')
  }
  drafts[row.id]={...edit,split:edit.mode==='substitute'&&edit.split,note,manual:true,automatic:false,suggestionIssue:''}
  draftChanged.value=true
  editing.value=null
  if(!receipt.value?.hold?.waiting&&ready(row)){
    if(!visibleRows.value.includes(row))workState.value='all'
    await nextTick()
    table.value?.toggleRowSelection(row,true)
  }
}
async function confirm(){
  if(!canConfirm.value)return
  const rows=[...selectedActions.value.confirm]
  const targetLabels=[...new Set(rows.map(r=>label(drafts[r.id])))].join('；')
  try{await ElMessageBox.confirm(`确认将所选 ${rows.length} 项关联到：${targetLabels}？其中替代到货 ${rows.filter(r=>drafts[r.id].mode==='substitute').length} 项。`,'确认入库归属',{confirmButtonText:'确认所选',cancelButtonText:'取消'})}catch{return}
  busy.value=true
  try{await confirmInboundReceipt({lines:rows.map(r=>{const d=drafts[r.id];return {id:r.id,revision:r.revision,batch_id:d.batch_id,batch_revision:batch(d.batch_id).revision,source_id:d.source_id,mode:d.mode,product_id:d.mode==='substitute'?d.product_id:undefined,credit_quantity:d.mode==='substitute'?d.credit_quantity:undefined,normal_quantity:d.mode==='substitute'&&d.split?Number(r.quantity)-d.credit_quantity:undefined,note:d.note}})});ElMessage.success(`已关联 ${rows.length} 项`);emit('changed');await load()}catch{failure.value='未保存所选明细，请核对提示并刷新单据后重试。';emit('changed')}finally{busy.value=false}
}
async function action(action,rows=selection.value){
  if(!rows.length)return
  if(rows.length>1000)return ElMessage.warning('一次最多处理1000项')
  const title=action==='exclude'?'排除所选':rows.every(r=>r.status==='excluded')?'恢复所选':'解除所选关联'
  let note;try{note=(await ElMessageBox.prompt(action==='exclude'?`排除 ${rows.length} 项，已关联商品保留。`:`将 ${rows.length} 项恢复为待处理，到货核算会相应更新。`,title,{inputPlaceholder:'填写原因',confirmButtonText:'确认',cancelButtonText:'取消',inputValidator:v=>!!v?.trim()&&v.trim().length<=500||'请填写500字以内原因'})).value.trim()}catch{return}
  busy.value=true
  try{await actInbound({action,lines:rows.map(r=>({id:r.id,revision:r.revision})),note});emit('changed');await load();ElMessage.success('处理完成')}catch{}finally{busy.value=false}
}
async function openHistory(row){history.value=row;historyRows.value=[];try{historyRows.value=(await getInboundHistory(row.id)).data}catch{}}
async function resume(){
  const h=receipt.value.hold
  try{await ElMessageBox.confirm('恢复后重新生成匹配建议。','恢复匹配')}catch{return}
  busy.value=true
  try{await setInboundReceiptHold(receipt.value.doc_id,props.brand,{revision:h.revision,waiting:false,month:h.month,counter:h.counter,note:h.note});emit('changed');await load();ElMessage.success('已回到待处理，匹配建议已更新')}catch{}finally{busy.value=false}
}
async function close(done){if(busy.value)return;if(draftChanged.value){try{await ElMessageBox.confirm('关闭后未确认的归属设置不保留，是否关闭？','关闭入库单')}catch{return}}emit('update:modelValue','');done?.()}
</script>

<template>
  <el-drawer append-to-body :model-value="!!modelValue" title="入库核对" size="min(1380px, 98vw)" :before-close="close" class="receipt-workbench">
    <div class="receipt-workspace" v-loading="loading||busy">
      <el-alert v-if="failure" :title="failure" type="error" :closable="false"><el-button link @click="load">刷新单据</el-button></el-alert>
      <template v-if="receipt">
        <el-alert v-if="receipt.hold?.waiting" title="匹配已暂停" type="warning" :closable="false"><el-button link type="primary" @click="resume" :disabled="busy">恢复匹配</el-button></el-alert>
        <div class="receipt-heading"><div><strong>{{receipt.receipt_number}}</strong><div class="receipt-meta"><span>{{receipt.supplier}}</span><span>{{receipt.receipt_time.slice(0,10)}}</span><span>上海仓库新</span></div></div><div class="classification-summary"><el-tag v-for="(count,kind) in receipt.type_counts" :key="kind" :type="kind==='正装'?'success':kind==='小样'?'info':'warning'" effect="plain">{{kind}}{{count}}</el-tag></div></div>
        <div v-if="receipt.suggestion?.matched_count>0" class="suggestion-bar"><div class="suggestion-copy"><el-tag :type="receipt.suggestion.level==='high'?'success':'warning'" size="small">{{({high:'高匹配',possible:'疑似相关',review:'待核对'})[receipt.suggestion.level]}}</el-tag><span>{{receipt.suggestion.label}}</span><span class="suggestion-count">条码 {{receipt.suggestion.matched_count}}/{{receipt.suggestion.pending_count}}</span><el-tooltip :content="receipt.suggestion.reason"><span class="suggestion-reason">{{receipt.suggestion.reason}}</span></el-tooltip></div><el-button v-if="receipt.suggestion.source_id&&receipt.suggestion.level!=='high'" @click="adoptSuggestion" :disabled="busy||loading" size="small">采用建议</el-button></div>
        <div v-if="suggestionIssues.count" class="suggestion-notice">未勾选 {{suggestionIssues.count}} 项：{{suggestionIssues.reasons}}</div>
        <el-radio-group class="workspace-tabs" v-model="workState" @change="clearSelection" :disabled="busy||loading" aria-label="商品处理状态"><el-radio-button value="all">全部 {{stageCounts.all}}</el-radio-button><el-radio-button value="unmatched">未匹配 {{stageCounts.unmatched}}</el-radio-button><el-radio-button value="ready">待确认 {{stageCounts.ready}}</el-radio-button><el-radio-button value="confirmed">已关联 {{stageCounts.confirmed}}</el-radio-button><el-radio-button v-if="stageCounts.excluded" value="excluded">已排除 {{stageCounts.excluded}}</el-radio-button><el-radio-button v-if="stageCounts.sample" value="sample">小样 {{stageCounts.sample}}</el-radio-button></el-radio-group>
        <div class="selection-controls"><el-input v-model="search" clearable placeholder="商品 / 编码 / 条码" aria-label="单内商品搜索" @input="clearSelection"/><el-select v-if="Object.keys(receipt.type_counts||{}).length>1" v-model="lineType" aria-label="商品分类" @change="clearSelection"><el-option value="all" label="全部分类"/><el-option value="正装" label="正装"/><el-option value="小样" label="小样"/><el-option value="other" label="待核实"/></el-select><el-button v-if="hasSelectable" @click="selectVisible" :disabled="busy||!visibleRows.length">全选当前</el-button><el-button v-if="receipt.rows.some(purchasable)" @click="selectReady" :disabled="busy||!visibleRows.some(ready)">勾选匹配项</el-button><span class="sort-hint">未匹配优先</span></div>
        <details v-if="receipt.rows.some(purchasable)" class="advanced-target"><summary>批量设置归属</summary><div class="target-controls"><el-select v-model="defaultBatch" filterable placeholder="月份 / 批次" aria-label="整单默认批次" @change="defaultBatchChanged" :disabled="busy"><el-option v-for="b in batches" :key="b.id" :value="b.id" :label="`${b.month} · ${b.name}`"/></el-select><el-select v-model="defaultSource" filterable placeholder="选择柜台" aria-label="整单默认柜台" :disabled="busy"><el-option v-for="s in sources(defaultBatch)" :key="s.id" :value="s.id" :label="s.name"/></el-select><el-button @click="applyDefault" :disabled="busy||!selectedActions.exclude.length">应用到所选</el-button><el-button @click="rememberCounter" :disabled="busy||!defaultBatch||!defaultSource">记住柜台对应</el-button></div></details>
        <div class="receipt-lines"><el-table ref="table" :data="visibleRows" row-key="id" height="100%" @selection-change="selection=$event" :row-class-name="({row})=>[`line-${stage(row)}`, groupCollapsed(row) ? (groupLeader(row) ? 'product-summary' : 'product-hidden') : ''].join(' ')" :empty-text="loading?'读取中':'没有符合条件的商品'">
          <el-table-column v-if="hasSelectable" type="selection" width="44" :selectable="row=>!busy&&!receipt.hold?.waiting&&(editable(row)||canReleaseReceiptLine(row))"/>
          <el-table-column label="入库商品" min-width="320"><template #default="{row}"><div class="product-name">{{row.name}}</div><small class="product-code">{{row.code}} · {{row.barcode||'无条码'}}</small> <el-button v-if="groupLeader(row)" link type="primary" :aria-expanded="!groupCollapsed(row)" @click="toggleProduct(row)">{{groupCollapsed(row)?`展开 ${groupFor(row).rows.length} 条`:'收起明细'}}</el-button></template></el-table-column>
          <el-table-column label="分类" width="75"><template #default="{row}"><el-tag :type="row.product_type==='正装'?'success':row.is_gift?'info':'warning'" effect="plain" size="small">{{typeTag(row)}}</el-tag></template></el-table-column>
          <el-table-column label="数量" width="80" align="right"><template #default="{row}"><strong class="line-quantity">{{n(summaryRow(row)?groupFor(row).quantity:row.quantity)}}</strong></template></el-table-column>
          <el-table-column v-if="receipt.rows.some(r=>r.status!=='gift')" label="归属" class-name="individual-line-cell" min-width="215"><template #default="{row}">{{row.status==='gift'?'—':purchasable(row)?label(drafts[row.id]):[row.batch_label,row.counter].filter(Boolean).join(' · ')||'—'}}</template></el-table-column>
          <el-table-column label="核对状态" class-name="individual-line-cell" min-width="240"><template #default="{row}">
            <el-tag :type="stageType[stage(row)]" effect="light" size="small">{{stageLabels[stage(row)]}}</el-tag>
            <template v-if="purchasable(row)&&drafts[row.id]"><template v-if="drafts[row.id].mode==='substitute'"><small>替代 {{rowOrders(drafts[row.id]).find(p=>p.id===drafts[row.id].product_id)?.name}} · 抵扣 {{n(drafts[row.id].credit_quantity)}}</small><small v-if="drafts[row.id].split">正常到货 {{n(Number(row.quantity)-drafts[row.id].credit_quantity)}} 件</small></template><template v-else-if="matches(row,drafts[row.id]).length===1"><small>下单 {{n(matches(row,drafts[row.id])[0].ordered)}} · 待到 {{n(matches(row,drafts[row.id])[0].waiting)}}</small></template><small v-if="!ready(row)">{{compactReason(row)}}</small><small v-if="drafts[row.id].automatic&&drafts[row.id].batch_id!==defaultBatch">其他批次 · {{batch(drafts[row.id].batch_id)?.month}}</small></template>
            <template v-else><small v-if="canReleaseReceiptLine(row)&&!['confirmed','excluded'].includes(row.status)">{{compactReason(row)}}</small><small v-if="row.mode==='substitute'">替代到货 · 抵扣 {{n(row.credit_quantity)}}<template v-if="row.normal_quantity||drafts[row.id]?.split"> · 正常到货 {{n(row.normal_quantity||Number(row.quantity)-row.credit_quantity)}}</template></small><small v-if="row.note" class="line-note">{{row.note}}</small></template>
          </template></el-table-column>
          <el-table-column label="操作" class-name="individual-line-cell" width="135" fixed="right"><template #default="{row}"><el-button v-if="purchasable(row)" link type="primary" @click="openEdit(row)" :disabled="busy||receipt.hold?.waiting">调整归属</el-button><el-button v-if="canAddSplit(row)" link type="primary" @click="openEdit(row)" :disabled="busy||receipt.hold?.waiting">拆分</el-button><el-button v-if="canReleaseReceiptLine(row)" link @click="action('release',[row])" :disabled="busy">{{row.status==='excluded'?'恢复':'解除'}}</el-button><el-button link @click="openHistory(row)" :disabled="busy">记录</el-button></template></el-table-column>
        </el-table></div>
      </template>
    </div>
    <template #footer><div class="workspace-footer"><div class="selection-summary"><span>已选 <strong>{{selection.length}}</strong> 项</span><el-button v-if="selection.length" link @click="clearSelection" :disabled="busy">取消选择</el-button></div><div class="footer-actions"><el-button @click="close()" :disabled="busy">关闭</el-button><el-button v-if="receipt?.rows.some(canReleaseReceiptLine)" @click="action('release',selectedActions.release)" :disabled="busy||!selectedActions.release.length">{{selectedActions.release.length&&selectedActions.release.every(r=>r.status==='excluded')?'批量恢复':'批量解除'}}<template v-if="selectedActions.release.length">（{{selectedActions.release.length}}）</template></el-button><el-button v-if="receipt?.rows.some(editable)" @click="action('exclude',selectedActions.exclude)" :disabled="busy||!selectedActions.exclude.length">排除所选<template v-if="selectedActions.exclude.length">（{{selectedActions.exclude.length}}）</template></el-button><el-button v-if="receipt?.rows.some(r=>purchasable(r)||canAddSplit(r))" type="primary" @click="confirm" :disabled="busy||!canConfirm" :loading="busy">确认关联（{{selectedActions.confirm.length}}）</el-button></div></div></template>
  </el-drawer>
  <el-dialog append-to-body :model-value="!!editing" title="调整商品归属" width="min(650px, 96vw)" :close-on-click-modal="false" @close="editing=null">
    <template v-if="editing"><p>{{editing.name}} · 实收 {{n(editing.quantity)}}</p><el-form label-position="top" v-loading="editLoading">
      <el-form-item label="月份 / 批次"><el-select v-model="edit.batch_id" :disabled="canAddSplit(editing)" filterable aria-label="单项归属批次" @change="editBatchChanged"><el-option v-for="b in batches" :key="b.id" :value="b.id" :label="`${b.month} · ${b.name}`"/></el-select></el-form-item>
      <el-form-item label="柜台"><el-select v-model="edit.source_id" :disabled="canAddSplit(editing)" filterable aria-label="单项归属柜台" @change="edit.product_id='';loadEditOrders()"><el-option v-for="s in sources(edit.batch_id)" :key="s.id" :value="s.id" :label="s.name"/></el-select></el-form-item>
      <el-form-item label="处理方式"><el-radio-group v-model="edit.mode" :disabled="canAddSplit(editing)"><el-radio-button value="normal">正常到货</el-radio-button><el-radio-button value="substitute">替代到货</el-radio-button></el-radio-group></el-form-item>
      <template v-if="edit.mode==='substitute'"><el-form-item label="抵扣哪个下单商品"><el-select v-model="edit.product_id" :disabled="canAddSplit(editing)" filterable aria-label="被替代下单商品"><el-option v-for="p in rowOrders(edit)" :key="p.id" :value="p.id" :label="`${p.code} · ${p.name}（尚欠 ${n(p.waiting)}）`"/></el-select></el-form-item><el-form-item label="抵扣原订单数量"><el-input-number v-model="edit.credit_quantity" :disabled="canAddSplit(editing)" :min="1" :max="100000000" :precision="0"/></el-form-item><el-form-item label="拆分到货"><el-checkbox v-model="edit.split" :disabled="canAddSplit(editing)">剩余数量按同条码正常到货</el-checkbox><small v-if="edit.split">正常到货 {{n(splitNormal)}} 件<template v-if="splitMatch.length===1"> · {{splitMatch[0].code}} {{splitMatch[0].name}}</template></small></el-form-item><el-form-item label="替代原因"><el-select v-model="edit.note" filterable allow-create default-first-option clearable placeholder="请选择原因，也可输入后按回车" aria-label="替代原因"><el-option v-for="reason in substitutionReasons" :key="reason" :label="reason" :value="reason"/></el-select></el-form-item></template>
      <template v-else><el-alert :title="matches(editing,edit).length===1?`条码一致：${matches(editing,edit)[0].name}`:matches(editing,edit).length>1?'下单表条码重复':'该柜台未下单此条码'" :type="matches(editing,edit).length===1?'success':'warning'" :closable="false"/></template>
    </el-form></template>
    <template #footer><el-button @click="editing=null">取消</el-button><el-button type="primary" @click="saveEdit" :disabled="editLoading">应用到本项</el-button></template>
  </el-dialog>
  <el-dialog append-to-body :model-value="!!history" title="处理记录" width="min(620px,96vw)" @close="history=null"><el-empty v-if="!historyRows.length" description="暂无记录"/><div v-for="h in historyRows" :key="h.id" class="audit-entry">{{({confirm:'确认关联',release:'解除 / 恢复',exclude:'排除',source_update:'源资料更新',source_missing:'源明细待复核'})[h.action]||h.action}} · {{h.operator}} · {{h.created_at.replace('T',' ').slice(0,19)}}<p>{{h.changes.note}}</p><small v-if="h.changes.mode==='substitute'">替代到货：实收 {{h.changes.source_quantity}}，抵扣 {{h.changes.credit_quantity}}</small></div></el-dialog>
</template>

<style scoped>
.receipt-workspace{display:flex;flex-direction:column;height:100%;min-height:0;gap:12px}
.receipt-heading{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-shrink:0;padding-bottom:4px}
.receipt-heading strong{font-size:20px;font-weight:650;letter-spacing:.2px;font-variant-numeric:tabular-nums}
.receipt-meta{display:flex;gap:14px;flex-wrap:wrap;margin-top:7px;font-size:13px;color:var(--text-soft)}
.classification-summary{display:flex;align-items:center;flex-wrap:wrap;gap:8px;flex-shrink:0}
.suggestion-bar{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px 12px;border:1px solid var(--border-color,var(--border));background:var(--surface-soft);border-radius:8px;flex-shrink:0}
.suggestion-copy{display:flex;align-items:center;flex-wrap:wrap;gap:10px;font-size:13px;min-width:0}.suggestion-count{font-variant-numeric:tabular-nums;color:var(--text-soft)}.suggestion-reason{color:var(--text-soft);font-size:12px}
.suggestion-notice{font-size:13px;color:var(--el-color-warning-dark-2);line-height:1.6;flex-shrink:0}
.workspace-tabs{flex-shrink:0;display:flex;flex-wrap:wrap}.workspace-tabs :deep(.el-radio-button__inner){padding:9px 16px}
.selection-controls,.target-controls{display:flex;align-items:center;flex-wrap:wrap;gap:8px;flex-shrink:0}.selection-controls>.el-input{width:285px}.selection-controls>.el-select{width:120px}.selection-controls>.el-button,.target-controls>.el-button{margin-left:0}.sort-hint{margin-left:auto;color:var(--text-soft);font-size:12px}
.advanced-target{flex-shrink:0}.advanced-target>summary{cursor:pointer;font-size:12px;color:var(--text-soft);width:fit-content}.advanced-target[open]>.target-controls{padding:12px;background:var(--surface-soft);margin-top:8px;border-radius:6px}.target-controls>.el-select{width:220px}
.receipt-lines{flex:1;min-height:180px;overflow:hidden;border:1px solid var(--border-color,var(--border));border-radius:8px}.receipt-lines :deep(.el-table .cell){overflow-wrap:anywhere;line-height:1.6;padding:0 12px}.receipt-lines :deep(.el-table__cell){padding:12px 0}.receipt-lines :deep(.el-table__header .el-table__cell){padding:10px 0}.receipt-lines :deep(.line-unmatched){--el-table-tr-bg-color:color-mix(in srgb,var(--el-color-warning) 4%,var(--surface))}
.product-name{font-size:13px;font-weight:500;color:var(--text)}.product-code{font-variant-numeric:tabular-nums}.line-quantity{font-weight:550;font-variant-numeric:tabular-nums;color:var(--text)}small{display:block;line-height:1.6;color:var(--text-soft);font-size:12px;margin-top:3px}.line-note{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.workspace-footer{display:flex;justify-content:space-between;align-items:center;gap:12px}.selection-summary,.footer-actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.selection-summary{font-size:13px;color:var(--text-soft)}.selection-summary strong{color:var(--text)}.footer-actions>.el-button{margin-left:0}
.el-form :deep(.el-select){width:100%}.audit-entry{padding:12px 0;border-bottom:1px solid var(--border-color,#ebeef5)}.audit-entry p{margin:6px 0}.receipt-workspace>.el-alert{flex-shrink:0}
@media(max-width:760px){.receipt-heading{align-items:flex-start}.receipt-heading strong{font-size:17px}.receipt-meta{gap:6px 12px}.classification-summary{justify-content:flex-end}.selection-controls>.el-input{width:100%}.sort-hint{display:none}.workspace-tabs :deep(.el-radio-button__inner){padding:8px 10px}.workspace-footer{align-items:flex-start;flex-direction:column}.footer-actions{width:100%;justify-content:flex-end}.target-controls>.el-select{width:100%}}
@media(max-height:650px){.receipt-workspace{height:auto;min-height:450px}.receipt-lines{height:260px;flex:none}}
.receipt-lines :deep(.product-hidden){display:none}
.receipt-lines :deep(.product-summary .individual-line-cell .cell),.receipt-lines :deep(.product-summary .el-table-column--selection .cell){visibility:hidden}
</style>

<style>
/* The workbench needs an opaque surface even when the surrounding BI uses glass. */
.receipt-workbench.el-drawer{background:var(--surface,#fff)!important;backdrop-filter:none;-webkit-backdrop-filter:none}
.receipt-workbench>.el-drawer__header{margin-bottom:0;padding:18px 24px;border-bottom:1px solid var(--border-color,var(--border));font-size:14px}
.receipt-workbench>.el-drawer__body{padding:20px 24px 16px}
.receipt-workbench>.el-drawer__footer{padding:14px 24px;border-top:1px solid var(--border-color,var(--border));background:var(--surface,#fff)}
@media(max-width:760px){.receipt-workbench>.el-drawer__body{padding:16px 12px}.receipt-workbench>.el-drawer__header,.receipt-workbench>.el-drawer__footer{padding:12px}}
</style>
