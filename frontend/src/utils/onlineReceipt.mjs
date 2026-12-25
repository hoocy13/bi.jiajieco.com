export function groupRows(lines,items) {
  const groups = new Map()
  for(const row of lines) {
    const key = JSON.stringify([row.code,row.barcode,row.name,row.category,row.target,Math.sign(row.quantity)])
    if(!groups.has(key)) groups.set(key,{...row,key,parts:[],quantity:0,checked:false})
    const g = groups.get(key)
    g.parts.push(row)
    g.quantity+=row.quantity
  }
  const result = [...groups.values()]
  for(const row of result) {
    if(row.target || row.quantity<=0) continue
    row.candidate=items.find(i=>i.key===row.mapped_key)
  }
  for(const row of result) {
    const item=row.candidate
    if(!item) continue
    const sum=result.filter(r=>r.candidate===item).reduce((s,r)=>s+r.quantity,0)
    row.item_key=item.key
    row.overLimit=sum>item.ordered-item.received
    if(!row.overLimit) {
      row.checked=true
    }
  }
  return result
}
export function allocations(groups) {
  return groups.flatMap(g=>g.parts.map(({doc_id,rec_id,code,barcode,quantity,received})=>
    ({doc_id,rec_id,code,barcode,quantity,received,item_key:g.item_key,replacement:!!g.replacement})))
}
export function categories(rows) {
  const counts=new Map()
  for(const r of rows) {
    const label=r.category||'待分类'
    if(!counts.has(label)) counts.set(label,new Set())
    counts.get(label).add(r.code||r.barcode||r.name)
  }
  return [...counts].sort(([a],[b])=>Number(b==='正装')-Number(a==='正装')).map(([k,v])=>k+v.size).join('、')
}
