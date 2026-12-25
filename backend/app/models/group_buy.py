from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class GroupBuyBatch(Base):
    __tablename__ = "group_buy_batches"
    __table_args__ = (UniqueConstraint("month", "brand", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    month: Mapped[str] = mapped_column(String(7), index=True)
    brand: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(64))
    revision: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    document: Mapped[dict] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class GroupBuyChange(Base):
    __tablename__ = "group_buy_changes"
    __table_args__ = (UniqueConstraint("batch_id", "revision"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("group_buy_batches.id"), index=True)
    revision: Mapped[int] = mapped_column()
    action: Mapped[str] = mapped_column(String(32))
    changes: Mapped[dict] = mapped_column(JSON)
    operator: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

class JdOrderSheet(Base):
    __tablename__ = "jd_order_sheets"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    checksum: Mapped[str] = mapped_column(String(64), unique=True)
    plans: Mapped[list] = mapped_column(JSON)
    imported_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class JdReceiptLink(Base):
    __tablename__ = "jd_receipt_links"

    doc_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    rec_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    sheet_id: Mapped[int] = mapped_column(ForeignKey("jd_order_sheets.id"))
    item_key: Mapped[str] = mapped_column(String(255))
    snapshot: Mapped[dict] = mapped_column(JSON)
    operator: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

class JdProductMapping(Base):
    __tablename__ = "jd_product_mappings"
    supplier: Mapped[str] = mapped_column(String(180), primary_key=True)
    code: Mapped[str] = mapped_column(String(100), primary_key=True)
    barcode: Mapped[str] = mapped_column(String(100), primary_key=True)
    item_key: Mapped[str] = mapped_column(String(255))
    item_name: Mapped[str] = mapped_column(String(255))
    operator: Mapped[str] = mapped_column(String(100))
    confirmed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class JdReceiptExclusion(Base):
    __tablename__ = "jd_receipt_exclusions"
    sheet_id: Mapped[int] = mapped_column(ForeignKey("jd_order_sheets.id"), primary_key=True)
    doc_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    rec_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    operator: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
