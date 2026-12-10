from collections import OrderedDict, defaultdict
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
from threading import Lock
from time import monotonic
from urllib.parse import quote
from zipfile import BadZipFile

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from openpyxl import load_workbook
import xlsxwriter
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.db.ods import get_ods_db
from app.db.session import get_db
from app.models.core_cost_price import CoreCostPriceRevision
from app.models.user import User
from app.schemas.common import ok
from app.schemas.core_cost import PriceInput, ImportInput, BatchPriceInput
from app.services.core_cost_catalog import load_catalog, resolve_price, calculate_cost


router = APIRouter(prefix="/inventory/valuation", tags=["inventory-valuation"])


@router.get("/platform-stock-analysis", dependencies=[Depends(require_permission("inventory.view"))])
def platform_stock_analysis() -> dict:
    from app.services.platform_stock_analysis import latest_snapshot

    return ok(latest_snapshot())


def price_states(db: Session) -> tuple[dict[str, CoreCostPriceRevision], dict[str, CoreCostPriceRevision]]:
    revisions = db.query(CoreCostPriceRevision).filter(
        CoreCostPriceRevision.effective_date <= date.today()
    ).order_by(
        CoreCostPriceRevision.product_code,
        CoreCostPriceRevision.effective_date.desc(),
        CoreCostPriceRevision.id.desc(),
    ).all()
    deleted_ids = {}
    deleted = {}
    for revision in revisions:
        if revision.source == "delete" and revision.id > deleted_ids.get(revision.product_code, 0):
            deleted_ids[revision.product_code] = revision.id
            deleted[revision.product_code] = revision
    active = {}
    for revision in revisions:
        if revision.source != "delete" and revision.id > deleted_ids.get(revision.product_code, 0):
            active.setdefault(revision.product_code, revision)
    return active, {code: revision for code, revision in deleted.items() if code not in active}


def current_prices(db: Session) -> dict[str, CoreCostPriceRevision]:
    return price_states(db)[0]


MONTH_END_BRANDS = ("兰蔻", "YSL", "资生堂", "赫莲娜", "植村秀")
MONTH_END_TYPES = ("正装", "小样")
MONTH_PATTERN = r"^[0-9]{4}-(0[1-9]|1[0-2])$"
PLATFORM_BRANDS = {"兰蔻": "兰蔻/LANCOME", "YSL": "圣罗兰/YSL", "资生堂": "资生堂/SHISEIDO",
                   "赫莲娜": "赫莲娜/HR", "植村秀": "植村秀/shu uemura"}


_stock_reads = OrderedDict()
_stock_reads_lock = Lock()
_STOCK_READ_TTL = 60
_STOCK_READ_LIMIT = 24
_STOCK_ROWS_LIMIT = 10_000


def _read_stock(ods, statement, params):
    key = (ods.get_bind(), str(statement), tuple(sorted(params.items())))
    with _stock_reads_lock:
        cached = _stock_reads.get(key)
        if cached and cached[0] > monotonic():
            _stock_reads.move_to_end(key)
            return cached[1]
    rows = ods.execute(statement, params).mappings().all()
    if len(rows) <= _STOCK_ROWS_LIMIT:
        with _stock_reads_lock:
            _stock_reads[key] = (monotonic() + _STOCK_READ_TTL, rows)
            _stock_reads.move_to_end(key)
            while len(_stock_reads) > _STOCK_READ_LIMIT:
                _stock_reads.popitem(last=False)
    return rows


@router.get("/brand-summary")
def brand_valuation_summary(
    ods: Session = Depends(get_ods_db),
    admin: Session = Depends(get_db),
) -> dict:
    statement = text("""
        SELECT `品牌` AS brand, `货品编号` AS product_code,
            SUM(COALESCE(`库存数量`, 0)) AS stock,
            SUM(COALESCE(`可用库存`, 0)) AS available_stock,
            MAX(`updatetime`) AS updated_at
        FROM `总库存查询`
        WHERE `品牌` IN :brands AND `货品分类` IN :kinds
        GROUP BY `品牌`, `货品编号`, `零售价`, `含税价`
    """).bindparams(bindparam("brands", expanding=True), bindparam("kinds", expanding=True))
    rows = _read_stock(ods, statement, {"brands": MONTH_END_BRANDS, "kinds": MONTH_END_TYPES})
    prices = current_prices(admin)
    totals = {
        brand: {"brand": brand, "amount": Decimal(0), "availableAmount": Decimal(0),
                "availableStock": 0, "missingStock": 0, "updatedAt": None}
        for brand in MONTH_END_BRANDS
    }
    for row in rows:
        total = totals[row["brand"]]
        available = int(row["available_stock"])
        total["availableStock"] += available
        updated_at = row["updated_at"]
        if updated_at and (total["updatedAt"] is None or updated_at > total["updatedAt"]):
            total["updatedAt"] = updated_at
        revision = prices.get(str(row["product_code"] or "").strip())
        if revision and revision.price > 0:
            total["amount"] += int(row["stock"]) * revision.price
            total["availableAmount"] += available * revision.price
        else:
            total["missingStock"] += int(row["stock"])
    return ok(list(totals.values()))


def has_platform_inventory(ods: Session) -> bool:
    return bool(ods.execute(text("""
        SELECT 1 FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = '抖音货品库存'
    """)).scalar())


def current_platform_valuation(ods, brands, kinds, prices, inventory_day, keyword, *, latest_platform=False):
    if len(brands) != 1 or brands[0] not in PLATFORM_BRANDS or not (inventory_day or latest_platform) or not has_platform_inventory(ods):
        return None
    brand = brands[0]
    records = _read_stock(ods, text("""
        SELECT TRIM(p.`货品条码`) AS barcode, p.`良品在库` AS quantity,
               p.`采集时间` AS captured_at,
               j.warehouse IS NOT NULL AS overlaps
        FROM `抖音货品库存` p
        LEFT JOIN (SELECT DISTINCT TRIM(`仓库`) AS warehouse FROM `分仓库查询`) j
          ON j.warehouse = TRIM(p.`仓库名称`)
        WHERE TRIM(p.`品牌名称`) IN (:brand, :platform_brand)
          AND p.`仓分组` = '直营仓'
          AND TRIM(p.`经营模式`) = '寄售' AND p.`良品在库` > 0
    """), {"brand": brand, "platform_brand": PLATFORM_BRANDS[brand]})
    if not records:
        return None
    captured_day = max(row["captured_at"].date() for row in records)
    if latest_platform:
        records = [row for row in records if row["captured_at"].date() == captured_day]
    elif any(row["captured_at"].date() != inventory_day for row in records):
        return {"date": captured_day, "status": "date_mismatch"}
    by_barcode = defaultdict(list)
    for item in load_catalog(ods, read_rows=_read_stock).values():
        if item["brand"] == brand and item["barcode"] and " / " not in item["barcode"]:
            by_barcode[item["barcode"]].append(item)
    amount = Decimal(0)
    excluded_units = 0
    search = keyword.strip().casefold()
    for row in records:
        quantity = int(row["quantity"])
        matches = by_barcode.get(row["barcode"], [])
        if row["overlaps"] or len(matches) != 1 or not matches[0]["product_type"] or " / " in matches[0]["product_type"]:
            excluded_units += quantity
            continue
        item = matches[0]
        if item["product_type"] not in kinds:
            continue
        if search and not any(search in item[field].casefold() for field in ("product_code", "product_name", "barcode")):
            continue
        revision = prices.get(item["product_code"])
        if not revision or revision.price <= 0 or (revision.barcode and row["barcode"] not in revision.barcode.split(" / ")):
            excluded_units += quantity
            continue
        amount += quantity * revision.price
    return {"date": captured_day, "status": "ready", "amount": amount, "excluded_units": excluded_units}


def platform_inventory_summary(ods: Session, brand: str) -> dict | None:
    if not has_platform_inventory(ods):
        return None
    row = ods.execute(text("""
        SELECT COUNT(*) AS row_count, MAX(`采集时间`) AS captured_at,
               SUM(`总库存` - `在途库存`) AS on_hand,
               SUM(`在途库存`) AS in_transit
        FROM `抖音货品库存`
        WHERE TRIM(`品牌名称`) IN (:brand, :platform_brand)
          AND `仓分组` = '直营仓'
    """), {"brand": brand, "platform_brand": PLATFORM_BRANDS[brand]}).mappings().one()
    return dict(row) if row["row_count"] else None


@router.get("/month-end")
def month_end_valuation(
    month: str | None = Query(None, pattern=MONTH_PATTERN),
    brand: str = "兰蔻",
    product_type: list[str] | None = Query(None),
    ods: Session = Depends(get_ods_db),
    admin: Session = Depends(get_db),
    end_month: str | None = Query(None, pattern=MONTH_PATTERN),
) -> dict:
    kinds = product_type or list(MONTH_END_TYPES)
    if brand not in MONTH_END_BRANDS or any(kind not in MONTH_END_TYPES for kind in kinds):
        raise HTTPException(422, "请选择支持的品牌与分类")
    today = date.today()
    current_month = today.strftime("%Y-%m")
    try:
        first = date.fromisoformat(f"{month or current_month}-01")
        last = date.fromisoformat(f"{end_month or month or current_month}-01")
        opening = first - timedelta(days=1)
    except (ValueError, OverflowError) as exc:
        raise HTTPException(422, "月份无效") from exc
    if first > last or last > today:
        raise HTTPException(422, "请选择有效的月份范围")
    use_current = last.strftime("%Y-%m") == current_month
    ending = last.replace(day=monthrange(last.year, last.month)[1])
    if use_current:
        ending = ods.execute(text("SELECT DATE(MAX(`updatetime`)) FROM `分仓库查询`")).scalar()
        if not ending or not last <= ending <= today:
            raise HTTPException(503, "暂无本月分仓库存快照")
    params = {"opening": opening, "ending": ending, "brand": brand}
    completed = ods.execute(text("""
        SELECT DISTINCT `快照日期` FROM `历史库存快照批次`
        WHERE `快照日期` IN (:opening, :ending) AND UPPER(`状态`) = 'SUCCESS'
    """), params).scalars().all()
    required = {opening} if use_current else {opening, ending}
    if not required.issubset(set(completed)):
        raise HTTPException(503, "所选月份缺少已完成的期初或期末快照")

    active, deleted = price_states(admin)
    by_barcode = defaultdict(list)
    for revision in active.values():
        barcode = (revision.barcode or "").strip()
        if barcode and " / " not in barcode and revision.price > 0:
            by_barcode[barcode].append(revision)

    groups = {kind: {period: dict(quantity=Decimal(0), priced_units=Decimal(0), units=Decimal(0),
                                  amount=Decimal(0), missing=0) for period in ("opening", "ending")}
              for kind in MONTH_END_TYPES if kind in kinds}
    items = {}
    stock = ods.execute(text("""
        SELECT `快照日期` AS day, TRIM(`货品编号`) AS code, TRIM(`条码`) AS barcode,
               TRIM(`分类`) AS kind, MAX(`货品名称`) AS name, SUM(COALESCE(`库存量`,0)) AS quantity
        FROM `历史库存` AS history
        WHERE (`快照日期` = :opening OR (:historical_end AND `快照日期` = :ending))
          AND TRIM(`品牌`) = :brand
          AND TRIM(`分类`) IN ('正装','小样')
          AND TRIM(history.`仓库`) IN (
              SELECT DISTINCT TRIM(`仓库`) FROM `分仓库查询`
              WHERE NULLIF(TRIM(`仓库`), '') IS NOT NULL
          )
        GROUP BY 1,2,3,4
        HAVING quantity <> 0
        ORDER BY day
    """), {**params, "historical_end": not use_current}).mappings().all()
    if use_current:
        stock += ods.execute(text("""
            SELECT CAST(:ending AS DATE) AS day, TRIM(`货品编号`) AS code, TRIM(`条码`) AS barcode,
                   TRIM(`货品分类`) AS kind, MAX(`货品名称`) AS name,
                   SUM(COALESCE(`库存数量`,0)) AS quantity
            FROM `分仓库查询`
            WHERE TRIM(`品牌`) = :brand AND TRIM(`货品分类`) IN ('正装','小样')
              AND NULLIF(TRIM(`仓库`), '') IS NOT NULL
            GROUP BY 1,2,3,4
            HAVING quantity <> 0
        """), params).mappings().all()
    for row in stock:
        kind, code, barcode = row["kind"], row["code"], row["barcode"]
        if kind not in groups:
            continue
        period = "opening" if str(row["day"]) == opening.isoformat() else "ending"
        qty = Decimal(str(row["quantity"]))
        revision = active.get(code)
        matches = by_barcode.get(barcode, [])
        if code in deleted or (revision and revision.barcode and barcode and barcode not in revision.barcode.split(" / ")):
            revision = None
        elif revision is None and len(matches) == 1:
            revision = matches[0]
        price = revision.price if revision and revision.price > 0 else None
        amount = qty * price if price is not None else None
        item = items.setdefault((kind, code, barcode), dict(
            kind=kind, code=code, barcode=barcode, name=row["name"], price=price,
            opening_quantity=0, ending_quantity=0, opening_amount=Decimal(0), ending_amount=Decimal(0),
        ))
        item["name"] = row["name"] or item["name"]
        item[f"{period}_quantity"] = qty
        item[f"{period}_amount"] = amount
        bucket = groups[kind][period]
        bucket["quantity"] += qty
        bucket["units"] += abs(qty)
        if amount is None:
            bucket["missing"] += 1
        else:
            bucket["priced_units"] += abs(qty)
            bucket["amount"] += amount

    summary = {}
    for period in ("opening", "ending"):
        summary[period] = totals = {
            field: sum(group[period][field] for group in groups.values())
            for field in ("quantity", "units", "priced_units", "amount", "missing")
        }
        totals["coverage"] = totals["priced_units"] / totals["units"] if totals["units"] else None
    for item in items.values():
        item["quantity_change"] = item["ending_quantity"] - item["opening_quantity"]
    platform_inventory = platform_inventory_summary(ods, brand) if use_current else None
    return ok(dict(opening_date=opening, ending_date=ending, ending_source="current" if use_current else "historical", summary=summary,
                   platform_inventory=platform_inventory,
                   categories=groups, rows=sorted(items.values(), key=lambda item: (-item["ending_quantity"], item["code"] or ""))))


@router.get("/month-end/export", dependencies=[Depends(require_permission("data.export"))])
def export_month_end_valuation(
    month: str | None = Query(None, pattern=MONTH_PATTERN),
    brand: str = "兰蔻",
    product_type: list[str] | None = Query(None),
    missing_only: bool = False,
    ods: Session = Depends(get_ods_db),
    admin: Session = Depends(get_db),
    end_month: str | None = Query(None, pattern=MONTH_PATTERN),
) -> Response:
    data = month_end_valuation(month, brand, product_type, ods, admin, end_month)["data"]
    output = BytesIO()
    with xlsxwriter.Workbook(output, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False}) as workbook:
        sheet = workbook.add_worksheet("货品明细")
        sheet.write_row(0, 0, ["期初快照", data["opening_date"].isoformat(), "期末快照", data["ending_date"].isoformat()])
        sheet.freeze_panes(2, 0)
        sheet.write_row(1, 0, ["货品编号", "条码", "货品名称", "分类", "期初数量", "期末数量",
                               "数量变动", "核算单价", "期初估值", "期末估值"])
        fields = ("code", "barcode", "name", "kind", "opening_quantity", "ending_quantity",
                  "quantity_change", "price", "opening_amount", "ending_amount")
        rows = [item for item in data["rows"] if not missing_only or item["ending_amount"] is None]
        for index, item in enumerate(rows, 2):
            sheet.write_row(index, 0, [item[field] for field in fields])
    return Response(output.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(f'{data["ending_date"]}-{brand}-库存核算.xlsx')}"})


def price_data(revision: CoreCostPriceRevision) -> dict:
    return {
        "id": revision.id,
        "product_code": revision.product_code,
        "barcode": revision.barcode,
        "product_name": revision.product_name,
        "price": float(revision.price),
        "pricing_mode": getattr(revision, "pricing_mode", None) or "fixed",
        "discount": float(revision.discount) if getattr(revision, "discount", None) is not None else None,
        "base_retail_price": float(revision.base_retail_price) if getattr(revision, "base_retail_price", None) is not None else None,
        "effective_date": revision.effective_date.isoformat(),
        "source": revision.source,
        "restored_from_id": revision.restored_from_id,
        "operator": revision.operator,
        "created_at": revision.created_at.isoformat() if revision.created_at else None,
    }


def add_revision(db: Session, item: PriceInput, operator: str, source: str, restored_from_id: int | None = None) -> None:
    db.add(CoreCostPriceRevision(
        product_code=item.product_code.strip(), product_name=item.product_name.strip(), barcode=item.barcode,
        price=item.price, effective_date=item.effective_date, source=source,
        pricing_mode=item.pricing_mode, discount=item.discount, base_retail_price=item.base_retail_price,
        restored_from_id=restored_from_id, operator=operator,
    ))


@router.get("")
def valuation(
    keyword: str = "",
    warehouse: list[str] | None = Query(None),
    product_type: list[str] | None = Query(None),
    brand: list[str] | None = Query(None),
    scope: str = Query("total", pattern="^(total|split)$"),
    missing_price: str = Query("all", pattern="^(all|retail|tax|core)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=10, le=100),
    ods: Session = Depends(get_ods_db),
    admin: Session = Depends(get_db),
    latest_platform: bool = False,
    include_platform: bool = True,
    dashboard: bool = False,
) -> dict:
    filters = []
    params: dict = {}
    if keyword.strip():
        filters.append("(`货品编号` LIKE :keyword OR `货品名称` LIKE :keyword OR `条码` LIKE :keyword)")
        params["keyword"] = f"%{keyword.strip()}%"
    brands = sorted({value.strip() for value in brand or [] if value.strip()})
    query_brands = MONTH_END_BRANDS if dashboard else brands
    if query_brands:
        keys = []
        for index, value in enumerate(query_brands):
            param = f"brand_{index}"
            params[param] = value
            keys.append(f":{param}")
        filters.append(f"`品牌` IN ({', '.join(keys)})")
    kinds = {value.strip() for value in product_type or []}
    if not kinds or "__all__" in kinds:
        kinds = set(MONTH_END_TYPES)
    if kinds.difference(MONTH_END_TYPES):
        raise HTTPException(422, "库存价格估算仅支持正装和小样")
    for field, values, key in (("仓库", warehouse if scope == "split" else None, "warehouse"), ("货品分类", kinds, "type")):
        values = sorted({value.strip() for value in values or [] if value.strip() and value != "__all__"})
        if values:
            keys = []
            for index, value in enumerate(values):
                param = f"{key}_{index}"
                params[param] = value
                keys.append(f":{param}")
            filters.append(f"`{field}` IN ({', '.join(keys)})")
    where = " AND ".join(filters) if filters else "1 = 1"
    source_table = "总库存查询" if scope == "total" else "分仓库查询"
    warehouse_column = "MAX(`仓库`)" if scope == "total" else "`仓库`"
    group_columns = "`货品编号`, `零售价`, `含税价`" if scope == "total" else "`货品编号`, `仓库`, `零售价`, `含税价`"
    if dashboard:
        group_columns += ", `品牌`, `货品分类`"
    stock_rows = _read_stock(ods, text(f"""
        SELECT `货品编号` AS product_code, MAX(`货品名称`) AS product_name,
          MAX(`品牌`) AS brand, {warehouse_column} AS warehouse, MAX(`货品分类`) AS product_type,
          SUM(COALESCE(`库存数量`, 0)) AS stock,
          SUM(COALESCE(`可用库存`, 0)) AS available_stock,
          `零售价` AS retail_price, `含税价` AS tax_price,
          MAX(`updatetime`) AS updated_at
        FROM `{source_table}` WHERE {where}
        GROUP BY {group_columns}
        ORDER BY stock DESC, product_code, warehouse
    """), params)
    prices = current_prices(admin)
    rows = []
    latest = None
    brand_values = defaultdict(lambda: defaultdict(float))
    for row in stock_rows:
        sku = str(row["product_code"] or "").strip()
        stock = int(row["stock"] or 0)
        revision = prices.get(sku)
        values = {"retail": row["retail_price"], "tax": row["tax_price"], "core": revision.price if revision else None}
        item = {
            "product_code": sku, "product_name": row["product_name"], "brand": row["brand"],
            "warehouse": row["warehouse"], "product_type": row["product_type"],
            "stock": stock, "available_stock": int(row["available_stock"] or 0),
            "core_effective_date": revision.effective_date.isoformat() if revision else None,
        }
        for key, value in values.items():
            valid = value is not None and Decimal(str(value)) > 0
            item[f"{key}_price"] = float(value) if valid else None
            item[f"{key}_amount"] = round(stock * float(value), 2) if valid else None
        if dashboard:
            brand_values[row["brand"]][row["product_type"]] += item["core_amount"] or 0
            if brands and row["brand"] not in brands:
                continue
        if row["updated_at"] and (latest is None or row["updated_at"] > latest):
            latest = row["updated_at"]
        rows.append(item)
    metrics = {key: {"amount": 0.0, "priced_stock": 0, "missing_stock": 0, "priced_rows": 0, "missing_rows": 0}
               for key in ("retail", "tax", "core")}
    categories = {}
    for row in rows:
        group = categories.setdefault(row["product_type"] or "未分类", dict(stock=0, priced_stock=0, amount=0))
        group["stock"] += row["stock"]
        if row["core_price"] is not None:
            group["priced_stock"] += row["stock"]
            group["amount"] += row["core_amount"]
        for key in metrics:
            valid = row[f"{key}_price"] is not None
            bucket = metrics[key]
            bucket["priced_rows" if valid else "missing_rows"] += 1
            bucket["priced_stock" if valid else "missing_stock"] += row["stock"]
            if valid:
                bucket["amount"] += row[f"{key}_amount"]
    for bucket in metrics.values():
        bucket["amount"] = round(bucket["amount"], 2)
    stock = sum(row["stock"] for row in rows)
    available_stock = sum(row["available_stock"] for row in rows)
    available_core_amount = round(sum(row["available_stock"] * row["core_price"] for row in rows if row["core_price"] is not None), 2)
    platform = current_platform_valuation(
        ods, brands, kinds, prices, latest.date() if latest else None, keyword, latest_platform=latest_platform
    ) if scope == "total" and include_platform else None
    if dashboard and scope == "total" and include_platform and len(brands) != 1:
        contributions = [current_platform_valuation(
            ods, [brand_name], kinds, prices, latest.date() if latest else None,
            keyword, latest_platform=latest_platform,
        ) for brand_name in (brands or MONTH_END_BRANDS)]
        ready = [part for part in contributions if part and part["status"] == "ready"]
        if ready:
            platform = {"status": "ready", "amount": sum(part["amount"] for part in ready)}
    if missing_price != "all":
        rows = [row for row in rows if row[f"{missing_price}_price"] is None]
    charts = {}
    if dashboard:
        products = {}
        for row in rows:
            if not row["product_code"] or row["core_amount"] is None:
                continue
            key = (row["product_code"], row["brand"])
            product = products.setdefault(key, {
                "code": row["product_code"], "name": row["product_name"], "brand": row["brand"], "amount": 0,
            })
            product["amount"] += row["core_amount"]
        ranked = sorted((item for item in products.values() if item["amount"] > 0),
                        key=lambda item: (-item["amount"], item["code"]))[:10]
        positive_value = sum(item["amount"] for item in products.values() if item["amount"] > 0)
        charts = {"brand_values": brand_values, "top_products": ranked,
                  "top_share": sum(item["amount"] for item in ranked) / positive_value * 100 if positive_value else None}
    rows.sort(key=lambda row: (-row["stock"], row["product_code"]))
    return ok({
        **charts,
        "metrics": metrics,
        "stock": stock,
        "available_stock": available_stock,
        "available_core_amount": available_core_amount,
        "platform_valuation": platform,
        "categories": categories,
        "updated_at": latest.isoformat() if latest else None,
        "pagination": {"page": page, "page_size": page_size, "total": len(rows)},
        "rows": rows[(page - 1) * page_size:page * page_size],
    })


@router.get("/export", dependencies=[Depends(require_permission("data.export"))])
def export_valuation(
    keyword: str = "", warehouse: list[str] | None = Query(None),
    product_type: list[str] | None = Query(None), brand: list[str] | None = Query(None),
    scope: str = Query("total", pattern="^(total|split)$"),
    missing_price: str = Query("all", pattern="^(all|retail|tax|core)$"),
    ods: Session = Depends(get_ods_db), admin: Session = Depends(get_db),
) -> Response:
    data = valuation(keyword=keyword, warehouse=warehouse, product_type=product_type,
                     brand=brand, scope=scope, missing_price=missing_price, page=1, page_size=100_000,
                     ods=ods, admin=admin)["data"]
    output = BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True})
    sheet = workbook.add_worksheet("总库存估算" if scope == "total" else "分仓库存估算")
    headers = [
        ("product_code", "货品编号"), ("product_name", "货品名称"), ("brand", "品牌"),
        ("product_type", "分类"), ("warehouse", "仓库"), ("stock", "库存数量"),
        ("available_stock", "可用库存"), ("retail_price", "零售价"),
        ("tax_price", "含税价"), ("core_price", "核心成本价"),
        ("retail_amount", "零售价估值"), ("tax_amount", "含税价估值"),
        ("core_amount", "核心成本估值"), ("core_effective_date", "核心成本价生效日期"),
    ]
    header_format = workbook.add_format({"bold": True, "bg_color": "#E8F2EC"})
    money_format = workbook.add_format({"num_format": "#,##0.00"})
    sheet.write_row(0, 0, [label for _, label in headers], header_format)
    sheet.set_column(0, 0, 20)
    sheet.set_column(1, 1, 38)
    sheet.set_column(2, 4, 18)
    sheet.set_column(5, len(headers) - 1, 17)
    for index, row in enumerate(data["rows"], start=1):
        for column, (key, _) in enumerate(headers):
            value = row.get(key)
            if value is None:
                continue
            if key in {"product_code", "product_name", "brand", "product_type", "warehouse", "core_effective_date"}:
                sheet.write_string(index, column, str(value))
            elif key.endswith("_price") or key.endswith("_amount"):
                sheet.write_number(index, column, float(value), money_format)
            else:
                sheet.write_number(index, column, int(value))
    sheet.autofilter(0, 0, len(data["rows"]), len(headers) - 1)
    sheet.freeze_panes(1, 2)
    workbook.close()
    filename = quote(f"{'总库存' if scope == 'total' else '分仓库存'}价格估算_{date.today():%Y%m%d}.xlsx")
    return Response(output.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"})


def catalog_prices(ods, admin, keyword="", brand=None, product_type=None, source="all",
                   min_price=None, max_price=None, min_discount=None, max_discount=None):
    active, deleted = price_states(admin)
    prices = deleted if source == "delete" else active
    catalog = load_catalog(ods)
    codes = set(prices) if source == "delete" else set(catalog) | set(prices)
    by_barcode = {}
    for product in catalog.values():
        if product.get("barcode") and " / " not in product["barcode"]:
            by_barcode.setdefault(product["barcode"], []).append(product)
    selected_brands = set(brand or [])
    selected_types = set(product_type or []) - {"__all__"}
    term = keyword.strip().casefold()
    rows = []
    for code in sorted(codes):
        revision = prices.get(code)
        product = catalog.get(code)
        if revision and revision.barcode and len(by_barcode.get(revision.barcode, [])) == 1:
            product = by_barcode[revision.barcode][0]
        product = product or {"product_code": code, "product_name": revision.product_name if revision else ""}
        row = {"id": None, "price": None, "source": "", "discount": None,
               "pricing_mode": "fixed", "base_retail_price": None, **product}
        if revision:
            row.update(price_data(revision))
            row["product_name"] = product.get("product_name") or revision.product_name
            row["barcode"] = product.get("barcode") or revision.barcode
        row.setdefault("brand", "")
        row.setdefault("product_type", "")
        row.setdefault("retail_price", None)
        row.setdefault("tax_price", None)
        row["base_changed"] = bool(revision and row["pricing_mode"] == "discount" and (
            row.get("retail_price_conflict") or row["retail_price"] is None or row["base_retail_price"] is None or
            Decimal(str(row["base_retail_price"])) != Decimal(str(row["retail_price"]))
        ))
        if term and not any(term in str(row.get(key, "")).casefold() for key in ("product_code", "product_name", "barcode")):
            continue
        if selected_brands and row["brand"] not in selected_brands:
            continue
        if selected_types and not selected_types.intersection(row["product_type"].split(" / ")):
            continue
        if source == "priced" and not revision:
            continue
        if source == "missing" and revision:
            continue
        if source in {"manual", "import", "batch", "restore"} and row["source"] != source:
            continue
        if source == "changed" and not row["base_changed"]:
            continue
        if source == "conflict" and not row.get("retail_price_conflict"):
            continue
        if min_price is not None and (row["price"] is None or Decimal(str(row["price"])) < min_price):
            continue
        if max_price is not None and (row["price"] is None or Decimal(str(row["price"])) > max_price):
            continue
        row["reference_discount"] = (float((Decimal(str(row["price"])) / Decimal(str(row["retail_price"])) * 10).quantize(Decimal("0.0001")))
                                     if revision and source != "delete" and row["price"] is not None
                                     and row["retail_price"] and not row.get("retail_price_conflict") else None)
        percentage = Decimal(str(row["discount"] if row["discount"] is not None else row["reference_discount"])) * 10 if (row["discount"] is not None or row["reference_discount"] is not None) and source != "delete" else None
        if min_discount is not None and (percentage is None or percentage < min_discount):
            continue
        if max_discount is not None and (percentage is None or percentage > max_discount):
            continue
        for key in ("retail_price", "tax_price"):
            row[key] = float(row[key]) if row[key] is not None else None
        rows.append(row)
    return rows


@router.get("/prices", dependencies=[Depends(require_permission("inventory.price.manage"))])
def list_prices(
    keyword: str = "", brand: list[str] | None = Query(None), product_type: list[str] | None = Query(None),
    source: str = Query("all", pattern="^(all|priced|missing|changed|conflict|delete|manual|import|batch|restore)$"),
    min_price: Decimal | None = None, max_price: Decimal | None = None,
    min_discount: Decimal | None = Query(None, ge=0), max_discount: Decimal | None = Query(None, ge=0),
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=10, le=100),
    sort_by: str = Query("product_code", pattern="^(barcode|product_code|product_name|brand|product_type|retail_price|tax_price|discount|price)$"),
    sort_order: str = Query("asc", pattern="^(asc|desc)$"),
    ods: Session = Depends(get_ods_db), admin: Session = Depends(get_db),
) -> dict:
    if min_discount is not None and max_discount is not None and min_discount > max_discount:
        raise HTTPException(422, "最低折扣不能高于最高折扣")
    rows = catalog_prices(ods, admin, keyword, brand, product_type, source, min_price, max_price, min_discount, max_discount)
    def sort_value(row):
        return (row.get("discount") if row.get("discount") is not None else row.get("reference_discount")) if sort_by == "discount" else row.get(sort_by)
    populated = [row for row in rows if sort_value(row) is not None]
    missing = [row for row in rows if sort_value(row) is None]
    populated.sort(key=sort_value, reverse=sort_order == "desc")
    rows = populated + missing
    return ok({"rows": rows[(page - 1) * page_size:page * page_size],
               "pagination": {"page": page, "page_size": page_size, "total": len(rows)}})


PRICE_COLUMNS = [("product_code", "商品编号"), ("product_name", "商品名称"), ("brand", "品牌"),
                 ("product_type", "分类"), ("retail_price", "零售价"), ("tax_price", "含税价"),
                 ("discount", "核心成本折扣"), ("price", "核心成本价")]


@router.get("/prices/export", dependencies=[Depends(require_permission("inventory.price.manage"))])
def export_prices(
    keyword: str = "", brand: list[str] | None = Query(None), product_type: list[str] | None = Query(None),
    source: str = "all", min_price: Decimal | None = None, max_price: Decimal | None = None,
    min_discount: Decimal | None = Query(None, ge=0), max_discount: Decimal | None = Query(None, ge=0),
    ods: Session = Depends(get_ods_db), admin: Session = Depends(get_db),
) -> Response:
    if min_discount is not None and max_discount is not None and min_discount > max_discount:
        raise HTTPException(422, "最低折扣不能高于最高折扣")
    rows = catalog_prices(ods, admin, keyword, brand, product_type, source, min_price, max_price, min_discount, max_discount)
    output = BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False})
    sheet = workbook.add_worksheet("核心成本价")
    header = workbook.add_format({"bold": True, "bg_color": "#E8F2EC"})
    money = workbook.add_format({"num_format": "#,##0.00"})
    discount = workbook.add_format({"num_format": '0.####"折"'})
    sheet.write_row(0, 0, [label for _, label in PRICE_COLUMNS], header)
    sheet.set_column(0, 0, 22)
    sheet.set_column(1, 1, 42)
    sheet.set_column(2, 7, 19)
    for index, row in enumerate(rows, start=1):
        for column, (key, _) in enumerate(PRICE_COLUMNS):
            value = row.get(key)
            if key in {"price", "discount"} and row["source"] == "delete":
                value = None
            if value is not None:
                if column < 4:
                    sheet.write_string(index, column, str(value))
                else:
                    if value is not None:
                        sheet.write_number(index, column, float(value), discount if key == "discount" else money)
    sheet.autofilter(0, 0, len(rows), 7)
    sheet.freeze_panes(1, 2)
    workbook.close()
    return Response(output.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(f"核心成本价_{date.today():%Y%m%d}.xlsx")})


@router.get("/prices/{product_code}/history", dependencies=[Depends(require_permission("inventory.price.manage"))])
def price_history(product_code: str, admin: Session = Depends(get_db)) -> dict:
    rows = admin.query(CoreCostPriceRevision).filter(CoreCostPriceRevision.product_code == product_code).order_by(CoreCostPriceRevision.id.desc()).all()
    return ok([price_data(item) for item in rows])


@router.post("/prices", dependencies=[Depends(require_permission("inventory.price.manage"))])
def save_price(item: PriceInput, user: User = Depends(get_current_user), admin: Session = Depends(get_db), ods: Session = Depends(get_ods_db)) -> dict:
    resolved = resolve_price(item, load_catalog(ods, [item.product_code]), current_prices(admin))
    add_revision(admin, resolved, user.username, "manual")
    admin.commit()
    return ok({"saved": 1})


def revision_input(revision):
    return PriceInput(product_code=revision.product_code, product_name=revision.product_name, barcode=revision.barcode,
                      price=revision.price, effective_date=date.today(),
                      pricing_mode=revision.pricing_mode or "fixed", discount=revision.discount,
                      base_retail_price=revision.base_retail_price)


@router.delete("/prices/{product_code}", dependencies=[Depends(require_permission("inventory.price.manage"))])
def delete_price(product_code: str, user: User = Depends(get_current_user), admin: Session = Depends(get_db)) -> dict:
    current = current_prices(admin).get(product_code)
    if current is None:
        raise HTTPException(404, "当前核心成本价不存在")
    add_revision(admin, revision_input(current), user.username, "delete")
    admin.commit()
    return ok({"deleted": 1})


@router.post("/prices/{product_code}/restore", dependencies=[Depends(require_permission("inventory.price.manage"))])
def restore_price(product_code: str, revision_id: int, user: User = Depends(get_current_user), admin: Session = Depends(get_db)) -> dict:
    revision = admin.get(CoreCostPriceRevision, revision_id)
    if revision is None or revision.product_code != product_code or revision.source == "delete":
        raise HTTPException(404, "价格版本不存在")
    add_revision(admin, revision_input(revision), user.username, "restore", revision.id)
    admin.commit()
    return ok({"restored": 1})


@router.post("/prices/import-preview", dependencies=[Depends(require_permission("inventory.price.manage"))])
async def import_preview(file: UploadFile = File(...), ods: Session = Depends(get_ods_db), admin: Session = Depends(get_db)) -> dict:
    content = await file.read(5_000_001)
    if len(content) > 5_000_000 or not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(400, "请上传不超过 5 MB 的 xlsx 文件")
    workbook = None
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
        iterator = workbook.active.values
        header = next(iterator)
        columns = {str(value).strip(): index for index, value in enumerate(header) if value is not None}
        code_key = "商品编号" if "商品编号" in columns else "货品编号"
        name_key = "商品名称" if "商品名称" in columns else "货品名称"
        if code_key not in columns or ("核心成本价" not in columns and "核心成本折扣" not in columns):
            raise HTTPException(400, "请提供商品编号及核心成本价或核心成本折扣列，兼容旧版货品编号")
        raw_rows = []
        for number, raw in enumerate(iterator, 2):
            if number > 5001:
                raise HTTPException(400, "一次最多导入 5000 行")
            if any(value is not None for value in raw):
                raw_rows.append((number, raw))
        def value(raw, key):
            index = columns.get(key)
            return raw[index] if index is not None and index < len(raw) else None
        codes = [str(value(raw, code_key) or "").strip() for _, raw in raw_rows]
        catalog = load_catalog(ods, list(set(codes)))
        existing = current_prices(admin)
        rows, errors, seen = [], [], set()
        blank = 0
        for (number, raw), code in zip(raw_rows, codes):
            if not code or code in seen or len(code) > 128:
                errors.append(f"第 {number} 行商品编号为空、重复或过长")
                continue
            seen.add(code)
            price, discount = value(raw, "核心成本价"), value(raw, "核心成本折扣")
            if price in (None, "") and discount in (None, ""):
                blank += 1
                continue
            try:
                # Imported explicit amounts are authoritative, including exports
                # whose reference discount or retail basis differs locally.
                discount = (Decimal(str(discount).strip().removesuffix("折"))
                            if price in (None, "") and discount not in (None, "") else None)
                base = value(raw, "零售价") if discount is not None else None
                item = PriceInput(product_code=code, product_name=str(value(raw, name_key) or "")[:255],
                                  price=price if price not in (None, "") else None,
                                  pricing_mode="discount" if discount is not None else "fixed", discount=discount,
                                  base_retail_price=base if base not in (None, "") else None,
                                  expected_revision_id=existing[code].id if code in existing else None)
                resolved = resolve_price(item, catalog, existing)
                rows.append({**resolved.model_dump(mode="json"), "brand": catalog.get(code, {}).get("brand", str(value(raw, "品牌") or ""))})
            except HTTPException as exc:
                errors.append(f"第 {number} 行：{exc.detail}")
            except (InvalidOperation, ValueError):
                errors.append(f"第 {number} 行核心成本价或折扣无效")
        return ok({"rows": rows, "errors": errors, "blank_price_count": blank})
    except HTTPException:
        raise
    except (ValueError, KeyError, StopIteration, OSError, BadZipFile) as exc:
        raise HTTPException(400, "Excel 格式或表头不正确") from exc
    finally:
        if workbook:
            workbook.close()


def persist_prices(payload, user, admin, ods, source):
    codes = [item.product_code for item in payload.rows]
    if len(codes) != len(set(codes)):
        raise HTTPException(400, "导入数据包含重复商品编号")
    catalog, existing = load_catalog(ods, codes), current_prices(admin)
    # Validate the entire selection before writing any revisions.
    resolved = [resolve_price(item, catalog, existing) for item in payload.rows]
    saved = 0
    for item in resolved:
        previous = existing.get(item.product_code)
        if previous and all(getattr(previous, key) == getattr(item, key) for key in ("price", "pricing_mode", "discount", "base_retail_price")):
            continue
        add_revision(admin, item, user.username, source)
        saved += 1
    admin.commit()
    return ok({"saved": saved, "skipped": len(codes) - saved})


@router.post("/prices/import", dependencies=[Depends(require_permission("inventory.price.manage"))])
def import_prices(payload: ImportInput, user: User = Depends(get_current_user), admin: Session = Depends(get_db), ods: Session = Depends(get_ods_db)) -> dict:
    return persist_prices(payload, user, admin, ods, "import")


@router.post("/prices/batch-preview", dependencies=[Depends(require_permission("inventory.price.manage"))])
def batch_preview(payload: BatchPriceInput, ods: Session = Depends(get_ods_db), admin: Session = Depends(get_db)) -> dict:
    if not payload.brand and not payload.product_type and not payload.keyword.strip():
        raise HTTPException(422, "批量设置前请先选择品牌、分类或输入关键词，避免影响全部商品")
    existing = current_prices(admin)
    rows = catalog_prices(ods, admin, payload.keyword, payload.brand, payload.product_type)
    if len(rows) > 5000:
        raise HTTPException(422, "匹配超过 5000 个商品，请缩小筛选范围")
    preview, errors = [], []
    skipped = 0
    for row in rows:
        if row["price"] is not None and row["pricing_mode"] == "fixed" and not payload.overwrite_fixed:
            skipped += 1
            continue
        if row.get("retail_price_conflict") or row["retail_price"] is None:
            errors.append(row["product_code"] + ("：零售价冲突" if row.get("retail_price_conflict") else "：缺少零售价"))
            continue
        try:
            price = calculate_cost(row["retail_price"], payload.discount)
        except HTTPException as exc:
            errors.append(f"{row['product_code']}：{exc.detail}")
            continue
        item = PriceInput(product_code=row["product_code"], product_name=row["product_name"][:255],
                          pricing_mode="discount", discount=payload.discount,
                          price=price,
                          base_retail_price=row["retail_price"],
                          expected_revision_id=existing[row["product_code"]].id if row["product_code"] in existing else None)
        preview.append({**item.model_dump(mode="json"), "old_price": row["price"], "brand": row["brand"]})
    return ok({"rows": preview, "errors": errors, "skipped": skipped, "matched": len(rows)})


@router.post("/prices/batch", dependencies=[Depends(require_permission("inventory.price.manage"))])
def batch_save(payload: ImportInput, user: User = Depends(get_current_user), admin: Session = Depends(get_db), ods: Session = Depends(get_ods_db)) -> dict:
    return persist_prices(payload, user, admin, ods, "batch")
