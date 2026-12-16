import test from 'node:test'
import assert from 'node:assert/strict'
import { receiptLineStage, selectedReceiptActions, sortReceiptLines } from './groupBuyInboundWorkspace.js'

test('混合入库单先核对未匹配项，保留同组原顺序且不改动源记录', () => {
  const rows = [{id:1,status:'confirmed'}, {id:2,status:'pending'}, {id:3,status:'gift'}, {id:4,status:'ready'}, {id:5,status:'pending'}, {id:6,status:'excluded'}]
  const result = sortReceiptLines(rows, row => receiptLineStage(row, row.status === 'ready'))
  assert.deepEqual(result.map(row=>row.id), [2,5,4,1,6,3])
  assert.deepEqual(rows.map(row=>row.id), [1,2,3,4,5,6])
})

test('全选混合状态时，解除和确认只提交各自适用项', () => {
  const rows = [{id:1,status:'confirmed'}, {id:2,status:'pending'}, {id:3,status:'gift'}, {id:4,status:'ready'}, {id:5,status:'pending',reason:'源资料已变化，需解除原处理状态后重试'}, {id:6,status:'excluded'}]
  const actions = selectedReceiptActions(rows, row=>row.status==='ready')
  assert.deepEqual(actions.release.map(row=>row.id), [1,5,6])
  assert.deepEqual(actions.confirm.map(row=>row.id), [4])
  assert.deepEqual(actions.exclude.map(row=>row.id), [2,4])
})
