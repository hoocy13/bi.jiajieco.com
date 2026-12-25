from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.db.ods import get_ods_db
from app.db.session import get_db
from app.models.group_buy import JdOrderSheet, JdReceiptLink, JdProductMapping, JdReceiptExclusion
from app.models.group_buy_inbound import InboundLine
from app.schemas.common import ok
from app.services.group_buy import fail


router = APIRouter()
manage = require_permission("group_buy.manage")


def read_receipts(ods, start, end):
    if end < start or (end - start).days > 366:
        fail("请选择一年以内的入库日期")
    rows = ods.execute(text("""
        SELECT h.docId AS doc_id, d.recId AS rec_id, h.`入库单号` AS number,
               h.`入库时间` AS received, h.`往来单位` AS supplier, h.`入库仓库` AS warehouse,
               h.`备注` AS note, d.`货品编号` AS code, d.`货品名称` AS name,
               d.`条码` AS barcode, d.`货品分类` AS category, d.`数量` AS quantity
        FROM `入库查询` h JOIN `入库查询明细` d ON h.docId=d.docId
        WHERE h.`入库类型编码`='101' AND h.`往来单位` LIKE :supplier
          AND h.`入库时间` >= :start AND h.`入库时间` < :finish
        ORDER BY h.入库时间 DESC,h.docId,d.recId
    """), {"supplier": "%慧采%", "start": start, "finish": end + timedelta(days=1)})
    result = {}
    for row in rows.mappings():
        item = dict(row)
        item.update(doc_id=str(row.doc_id), rec_id=str(row.rec_id),
                    received=str(row.received)[:10], quantity=float(row.quantity))
        result[(item["doc_id"], item["rec_id"])] = item
    return result


class Allocation(BaseModel):
    doc_id: str
    rec_id: str
    item_key: str
    quantity: float
    code: str | None
    barcode: str | None
    received: date
    replacement: bool = False


def order_items(sheet):
    goods = {}
    for plan in sheet.plans:
        for item in plan["items"]:
            key = item["sku"] or "main:" + item["name"]
            product = goods.setdefault(key, {"key": key, "name": item["name"], "ordered": 0, "received": 0, "normal": 0, "replacement": 0})
            product["ordered"] += item["count"] * plan["sets"]
    return goods


def add_receipt(product, snapshot):
    kind = "replacement" if snapshot.get("replacement") else "normal"
    product[kind] += snapshot["quantity"]
    product["received"] += snapshot["quantity"]


def identity(item):
    return item["supplier"], item["code"] or "", item["barcode"] or ""


def remember(db, item, product, user):
    supplier, code, barcode = identity(item)
    if not code or not barcode or item["quantity"] <= 0:
        return
    mapping = db.get(JdProductMapping, (supplier, code, barcode))
    if mapping:
        if mapping.item_key != product["key"] or mapping.item_name != product["name"]:
            fail("已有其他商品对应，请核对或选择替换到货", 409)
        return
    db.add(JdProductMapping(supplier=supplier, code=code, barcode=barcode,
                            item_key=product["key"], item_name=product["name"], operator=user.username))
    db.flush()


def fill_mappings(db, goods, records):
    mappings = {(m.supplier, m.code, m.barcode): m for m in db.query(JdProductMapping)}
    for item in records.values():
        mapping = mappings.get(identity(item))
        if mapping and goods.get(mapping.item_key, {}).get("name") == mapping.item_name:
            item["mapped_key"] = mapping.item_key


@router.post("/jd/mappings/{sheet_id}")
def save_mapping(sheet_id: int, line: Allocation, db: Session = Depends(get_db),
                 ods: Session = Depends(get_ods_db), user=Depends(manage)):
    sheet = db.get(JdOrderSheet, sheet_id)
    if not sheet:
        fail("慧采订单不存在", 404)
    product = order_items(sheet).get(line.item_key)
    item = read_receipts(ods, line.received, line.received).get((line.doc_id, line.rec_id))
    if (not product or not item or line.replacement or not line.code or not line.barcode
            or line.quantity <= 0 or any(item[k] != getattr(line, k) for k in ("code", "barcode", "quantity"))):
        fail("请核对正常到货商品、编码及条码")
    try:
        remember(db, item, product, user)
        db.commit()
    except IntegrityError:
        db.rollback()
        fail("商品对应已更新，请刷新", 409)
    return ok(product["key"])


def offline_links(db):
    return set(db.query(InboundLine.doc_id, InboundLine.rec_id).filter(InboundLine.status == "confirmed").all())


@router.get("/jd/receipts")
def jd_receipts(sheet_id: int, start: date, end: date, db: Session = Depends(get_db),
                ods: Session = Depends(get_ods_db), user=Depends(manage)):
    sheet = db.get(JdOrderSheet, sheet_id)
    if not sheet:
        fail("慧采订单不存在", 404)
    goods = order_items(sheet)
    records = read_receipts(ods, start, end)
    offline = offline_links(db)
    for key, item in records.items():
        item["target"] = "线下已关联" if key in offline else ""
    for link in db.query(JdReceiptLink):
        key = (link.doc_id, link.rec_id)
        target = "其他慧采订单"
        if link.sheet_id == sheet_id:
            product = goods[link.item_key]
            add_receipt(product, link.snapshot)
            target = ("替换 · " if link.snapshot.get("replacement") else "正常 · ") + product["name"]
        if key in records:
            records[key]["target"] = target
    for key in exclusions(db, sheet_id):
        if key in records and not records[key]["target"]:
            records[key]["target"] = "已排除"
            records[key]["excluded"] = True
    fill_mappings(db, goods, records)
    return ok({"items": list(goods.values()), "lines": list(records.values())})


@router.post("/jd/receipts/{sheet_id}")
def link_jd(sheet_id: int, lines: list[Allocation], db: Session = Depends(get_db),
            ods: Session = Depends(get_ods_db), user=Depends(manage)):
    if not lines:
        fail("请选择入库明细")
    start = min(line.received for line in lines)
    end = max(line.received for line in lines)
    records = read_receipts(ods, start, end)
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    sheet = db.query(JdOrderSheet).filter_by(id=sheet_id).with_for_update().first()
    if not sheet:
        fail("慧采订单不存在", 404)
    goods = order_items(sheet)
    offline = offline_links(db) | exclusions(db, sheet_id)
    for link in db.query(JdReceiptLink).filter_by(sheet_id=sheet_id):
        add_receipt(goods[link.item_key], link.snapshot)
    learned = []
    for line in lines:
        key = (line.doc_id, line.rec_id)
        item = records.get(key)
        product = goods.get(line.item_key)
        if not product or not item or key in offline or any(
            item[field] != getattr(line, field) for field in ("quantity", "code", "barcode")
        ):
            fail("入库明细或归属已变化，请刷新核对")
        product["received"] += item["quantity"]
        if not 0 <= product["received"] <= product["ordered"]:
            fail(product["name"] + " 到货数量超出订单范围")
        if not line.replacement:
            learned.append((item, product))
        db.add(JdReceiptLink(doc_id=line.doc_id, rec_id=line.rec_id, sheet_id=sheet_id,
                             item_key=line.item_key, snapshot=dict(item, replacement=line.replacement), operator=user.username))
    try:
        for item, product in learned:
            remember(db, item, product, user)
        db.commit()
    except IntegrityError:
        db.rollback()
        fail("存在已关联明细，请刷新核对", 409)
    return ok(len(lines))

@router.get("/online/orders")
def online_orders(db: Session = Depends(get_db), user=Depends(manage)):
    orders = []
    for sheet in db.query(JdOrderSheet).order_by(JdOrderSheet.id.desc()):
        goods = order_items(sheet)
        for link in db.query(JdReceiptLink).filter_by(sheet_id=sheet.id):
            add_receipt(goods[link.item_key], link.snapshot)
        orders.append(dict(id=sheet.id, channel="京东慧采", kind="jd", filename=sheet.filename,
                           imported=str(sheet.imported_at)[:10], plans=sheet.plans,
                           items=list(goods.values()), ordered=sum(i["ordered"] for i in goods.values()),
                           received=sum(i["received"] for i in goods.values())))
    return ok(orders)


def exclusions(db, sheet_id):
    return {(r.doc_id, r.rec_id) for r in db.query(JdReceiptExclusion).filter_by(sheet_id=sheet_id)}


class ExclusionLine(BaseModel):
    doc_id: str
    rec_id: str
    received: date
    quantity: float
    code: str | None
    barcode: str | None


@router.post("/jd/exclusions/{sheet_id}")
def change_exclusion(sheet_id: int, lines: list[ExclusionLine], restore: bool = False,
                     db: Session = Depends(get_db), ods: Session = Depends(get_ods_db), user=Depends(manage)):
    if not lines or len({(r.doc_id, r.received) for r in lines}) != 1:
        fail("请选择同一张入库单的明细")
    records = read_receipts(ods, lines[0].received, lines[0].received)
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    if not db.query(JdOrderSheet).filter_by(id=sheet_id).with_for_update().first():
        fail("慧采订单不存在", 404)
    blocked = offline_links(db) | {(r.doc_id, r.rec_id) for r in
                                   db.query(JdReceiptLink).filter_by(doc_id=lines[0].doc_id)}
    changes = {}
    for line in lines:
        key = line.doc_id, line.rec_id
        item = records.get(key)
        existing = db.get(JdReceiptExclusion, (sheet_id, *key))
        if (key in blocked or not item or key in changes or bool(existing) != restore
                or any(item[k] != getattr(line, k) for k in ("code", "barcode", "quantity"))):
            fail("明细已变化，请刷新核对", 409)
        changes[key] = existing
    for (doc_id, rec_id), existing in changes.items():
        if restore:
            db.delete(existing)
        else:
            db.add(JdReceiptExclusion(sheet_id=sheet_id, doc_id=doc_id, rec_id=rec_id, operator=user.username))
    db.commit()
    return ok(len(changes))
