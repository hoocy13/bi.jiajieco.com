"""Read-only expiry analysis for remaining reservation items."""
from collections import Counter
from datetime import datetime, timedelta, timezone

from app.services.inventory_watch import channels, rows

BUSINESS_TZ = timezone(timedelta(hours=8))
BUCKETS = {"expired": "已到期", "week": "7 天内", "month": "8–30 天", "later": "30 天后", "unknown": "日期未定"}


def release_suggestions(db, warehouse, keyword, page, page_size, bucket, sort, descending, channel_code, applicant=""):
    now = datetime.now(BUSINESS_TZ).replace(tzinfo=None)
    today = now.date()
    catalog = channels(db)
    channel_id = next((str(c["channel_id"]) for c in catalog if c["code"] == channel_code and c["channel_id"]), "")
    data = rows(db, """
        SELECT h.`预留单号` AS number, h.`预留仓库` AS warehouse, h.`预留对象` AS owners,
          TRIM(h.`申请人`) AS applicant,
          REPLACE(REPLACE(TRIM(h.`预留对象ID`), ' ', ''), '，', ',') AS owner_ids,
          h.`使用结束日期` AS expires_at, h.`到期释放` AS release_type,
          d.`货品编号` AS sku, MAX(d.`货品名称`) AS product,
          SUM(COALESCE(d.`剩余数量`,0)) AS remaining
        FROM `预留单查询` h JOIN `预留单货品明细` d ON d.`预留单ID`=h.`预留单ID`
        WHERE h.`状态`='执行中' AND NULLIF(TRIM(d.`货品编号`), '') IS NOT NULL
        GROUP BY h.`预留单ID`, h.`预留单号`, h.`预留仓库`, h.`预留对象`, owner_ids, applicant,
          h.`使用结束日期`, h.`到期释放`, d.`货品编号`
        HAVING remaining > 0
        ORDER BY h.`预留单号`, d.`货品编号`
    """)
    active_ids = {owner for item in data for owner in (item["owner_ids"] or "").split(",")}
    filtered = [item for item in data if not channel_code or
                (channel_id and channel_id in (item["owner_ids"] or "").split(","))]
    warehouses = sorted({item["warehouse"] for item in filtered if item["warehouse"]})
    applicants = sorted({item["applicant"] for item in data if item["applicant"]})
    term = keyword.casefold()
    matched = [item for item in filtered if (not warehouse or item["warehouse"] == warehouse)
               and (not applicant or item["applicant"] == applicant)
               and (not term or any(term in str(item[key] or "").casefold()
                                   for key in ("number", "sku", "product", "applicant")))]
    counts = Counter()
    skus_by_bucket = {key: set() for key in BUCKETS}
    quantities = Counter()
    weekly = Counter()
    weekly_skus = [set() for _ in range(8)]
    warning_end = now + timedelta(days=1)
    for item in matched:
        item.pop("owner_ids")
        point = item["expires_at"]
        days = (point.date() - today).days if point else None
        key = "unknown" if days is None else "expired" if point <= now else "week" if days <= 7 else "month" if days <= 30 else "later"
        item["expiry_bucket"] = key
        item["manual_expiring_soon"] = (
            item["release_type"] == "手工释放" and point is not None and now < point <= warning_end
        )
        counts[key] += 1
        skus_by_bucket[key].add(item["sku"])
        quantities[key] += item["remaining"]
        if point and point > now and 0 <= days < 56:
            weekly[days // 7] += item["remaining"]
            weekly_skus[days // 7].add(item["sku"])
    selected = [item for item in matched if not bucket or item["expiry_bucket"] == bucket]
    ranked = [item for item in selected if item[sort] is not None]
    ranked.sort(key=lambda item: item[sort], reverse=descending)
    ranked.extend(item for item in selected if item[sort] is None)
    scope = rows(db, """
        SELECT (SELECT MAX(`updatetime`) FROM `预留单查询`) AS headers_updated_at,
               (SELECT MAX(`updatetime`) FROM `预留单货品明细`) AS details_updated_at
    """)[0]
    return {
        "channels": [c for c in catalog if str(c["channel_id"]) in active_ids], "warehouses": warehouses,
        "applicants": applicants,
        "scope": scope, "today": today, "total": len(ranked),
        "summary": {"rows": len(matched), "remaining": sum(quantities.values()),
                    "sku_count": len({item["sku"] for item in matched})},
        "buckets": [{"key": key, "label": label, "rows": counts[key], "remaining": quantities[key],
                     "sku_count": len(skus_by_bucket[key])}
                    for key, label in BUCKETS.items()],
        "trend": [{"week": today + timedelta(days=7*i), "remaining": weekly[i],
                   "sku_count": len(weekly_skus[i])} for i in range(8)],
        "items": ranked if page_size is None else ranked[(page - 1) * page_size:page * page_size],
    }
