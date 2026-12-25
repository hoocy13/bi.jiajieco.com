export function bundleProgress(plans, items) {
  const pool = new Map(items.map(i=>[i.key,{...i}]))
  return plans.map((plan,index)=>{
    let ready = plan.sets
    let value = 0, arrived = 0
    const rows = plan.items.map((item,index)=>{
      const stock = pool.get(item.sku || 'main:' + item.name)
      const ordered = item.count * plan.sets
      const normal = Math.min(ordered,stock.normal)
      const replacement = Math.min(ordered-normal,stock.replacement)
      stock.normal -= normal
      stock.replacement -= replacement
      const received = normal + replacement
      ready = Math.min(ready,Math.floor(received/item.count))
      value += ordered * item.price
      arrived += received * item.price
      return {...item,index,ordered,normal,replacement,pending:ordered-received,
              value:ordered*item.price,arrived:received*item.price}
    })
    return {...plan,index,ready,rows,value,arrived}
  })
}
export function productMatrix(groups) {
  const goods = new Map()
  for (const group of groups) {
    for (const item of group.rows) {
      const key = item.sku || 'main:' + item.name
      if (!goods.has(key)) goods.set(key, {
        key, sku:item.sku, name:item.name, price:item.price, category:item.index?'小样':'正装',
        ordered:0, received:0, pending:0, value:0, arrived:0, cells:{}
      })
      const row = goods.get(key)
      const cell = row.cells[group.index] ??= {ordered:0,normal:0,replacement:0,pending:0,count:0}
      for (const field of Object.keys(cell)) cell[field] += item[field]
      for (const field of ['ordered','pending','value','arrived']) row[field] += item[field]
      row.received += item.normal + item.replacement
    }
  }
  return [...goods.values()]
}
