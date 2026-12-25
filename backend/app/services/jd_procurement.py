from decimal import Decimal, InvalidOperation
from zipfile import ZipFile

from openpyxl import load_workbook


def number(value, row, integer=False):
    try:
        result = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f"第 {row} 行缺少有效价格、折扣或数量") from None
    if not result.is_finite() or not 0 < result <= 100000000:
        raise ValueError(f"第 {row} 行数值超出范围")
    if integer and result != int(result):
        raise ValueError(f"第 {row} 行件数须为整数")
    return int(result) if integer else result


def read_plans(stream):
    try:
        with ZipFile(stream) as archive:
            if sum(item.file_size for item in archive.infolist()) > 20000000:
                raise ValueError
        book = load_workbook(stream, data_only=True, read_only=True, keep_links=False)
        try:
            sheet = book["订单 -更新"]
            if (sheet.max_row or 0) > 3000:
                raise ValueError
            rows = list(sheet.iter_rows(max_col=16, max_row=3001, values_only=True))
        finally:
            book.close()
    except Exception:
        raise ValueError("请上传含「订单 -更新」的慧采 V6 格式工作簿（最多 3000 行）") from None

    plans = []
    for index, row in enumerate(rows[3:], 4):
        sku, name, price, _, channel, count = row[1:7]
        if not any(v is not None for v in (sku, name, price, channel, count, row[12])):
            continue
        if not name:
            raise ValueError(f"第 {index} 行缺少商品名称")
        price = number(price, index)
        count = number(count, index, True)
        if channel == "慧采":
            quantity = number(row[12], index, True)
            discount = number(row[11], index)
            if quantity % count or discount > 1:
                raise ValueError(f"第 {index} 行套数或折扣异常")
            plans.append(dict(name=name, sets=quantity // count, discount=float(discount), items=[]))
        elif channel or not plans or not sku:
            raise ValueError(f"第 {index} 行请核对拍单方式和配货 SKU")
        plan = plans[-1]
        if row[12] is not None and number(row[12], index, True) != plan["sets"] * count:
            raise ValueError(f"第 {index} 行总件数与每套数量不符")
        plan["items"].append(dict(sku=str(sku or ""), name=name, price=float(price), count=count))
    if not plans:
        raise ValueError("未找到慧采组合")
    return plans
