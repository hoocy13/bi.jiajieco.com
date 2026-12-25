from datetime import date
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.routers import jd_receipts as jd


class JdReceiptTest(TestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        for model in (jd.JdOrderSheet, jd.JdReceiptLink, jd.JdProductMapping, jd.JdReceiptExclusion):
            model.__table__.create(engine)
        self.db = Session(engine, autoflush=False)
        self.addCleanup(self.db.close)
        for i in (1, 2):
            self.db.add(jd.JdOrderSheet(id=i, filename="test", checksum=str(i), plans=[
                dict(sets=5, items=[dict(sku="A", name="sample", count=1)])]))
        self.db.commit()
        self.user = SimpleNamespace(username="test")
        self.day = date(2026, 11, 5)
        self.records = {("d", k): dict(doc_id="d", rec_id=k, code="x", barcode="b", quantity=2,
                                        received=self.day.isoformat(), supplier="慧采") for k in ("1", "2")}
        for mock in (patch.object(jd, "offline_links", return_value=set()),
                     patch.object(jd, "read_receipts", side_effect=lambda *_: {k: v.copy() for k, v in self.records.items()})):
            mock.start()
            self.addCleanup(mock.stop)
        self.lines = [jd.ExclusionLine(**r) for r in self.records.values()]
        self.link = jd.Allocation(**self.lines[0].model_dump(), item_key="A")

    def read(self, sheet=1):
        result = jd.jd_receipts(sheet, self.day, self.day, self.db, None, self.user)["data"]
        self.db.rollback()
        return result

    def test_exclude_restore(self):
        jd.change_exclusion(1, self.lines, False, self.db, None, self.user)
        assert all(r["excluded"] for r in self.read()["lines"])
        assert not any(r["target"] for r in self.read(2)["lines"])
        with self.assertRaises(HTTPException):
            jd.link_jd(1, [self.link], self.db, None, self.user)
        self.db.rollback()
        jd.change_exclusion(1, self.lines, True, self.db, None, self.user)
        assert not any(r["target"] for r in self.read()["lines"])
        assert self.read()["items"][0]["received"] == 0

    def test_protect_linked_and_atomic_batch(self):
        jd.link_jd(1, [self.link], self.db, None, self.user)
        with self.assertRaises(HTTPException):
            jd.change_exclusion(1, self.lines[::-1], False, self.db, None, self.user)
        self.db.rollback()
        data = self.read()
        assert data["items"][0]["normal"] == 2
        assert data["lines"][1]["mapped_key"] == "A"
        assert not data["lines"][1]["target"]

    def test_replacement_not_learned(self):
        self.link.replacement = True
        jd.link_jd(1, [self.link], self.db, None, self.user)
        data = self.read()
        assert data["items"][0]["replacement"] == 2
        assert "mapped_key" not in data["lines"][1]
