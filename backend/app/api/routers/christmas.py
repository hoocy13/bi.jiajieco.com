import json
import os
import time
from datetime import datetime
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Cookie, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

router = APIRouter(prefix="/christmas", tags=["圣诞投票"])
DATA = Path(__file__).resolve().parents[3] / "data" / "christmas"
GROUPS = {"personal": ("P", 22), "team": ("G", 19), "cross": ("C", 19)}
DEADLINE = int(datetime.fromisoformat("2026-12-28T00:00:00+08:00").timestamp())


def photo_path(category, photo, size):
    if category not in GROUPS or not 1 <= photo <= GROUPS[category][1] or size not in (0, 480, 900, 1800):
        raise HTTPException(404, "作品不存在")
    # Size 0 preserves source dimensions without camera metadata.
    path = DATA / "photos" / f"{GROUPS[category][0]}{photo:02d}-{size}.jpg"
    if not path.is_file():
        raise HTTPException(404, "作品不存在")
    return path


@router.get("/photos/{category}/{photo}/{size}")
def picture(category: str, photo: int, size: int):
    return FileResponse(photo_path(category, photo, size), media_type="image/jpeg",
                        headers={"Cache-Control": "private, max-age=600"})


class Identity(BaseModel):
    name: str = Field(min_length=1, max_length=32)


class Vote(BaseModel):
    category: Literal["personal", "team", "cross"]
    photo: int = Field(ge=1, le=22, strict=True)


def connect():
    if not (DATA / "names.txt").exists():
        raise HTTPException(503, "活动尚未开放")
    db = sqlite3.connect(DATA / ("votes.db" if os.getenv("BI_BACKEND_ROOT") == "/app" else "photos-preview.db"))
    db.executescript("""
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, name TEXT);
        CREATE TABLE IF NOT EXISTS votes(
            name TEXT, category TEXT, photo INTEGER, created TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(name, category)
        );
    """)
    return db


def voter(db, token):
    row = db.execute("SELECT name FROM sessions WHERE token=?", (token,)).fetchone()
    return row[0] if row else None


def status(db, name):
    rows = db.execute("SELECT category FROM votes WHERE name=?", (name,))
    manifest = DATA / "entries.json"
    entries = json.loads(manifest.read_text(encoding="utf-8-sig")) if manifest.is_file() else []
    return {"authors": {item["code"]: item["name"] for item in entries},
            "ratios": {item["code"]: item.get("ratio", 1) for item in entries},
            "deadline": DEADLINE, "now": time.time(),
            "name": name, "done": [row[0] for row in rows],
            "counts": {key: value[1] for key, value in GROUPS.items()}}


@router.get("/voters")
def voters(response: Response):
    response.headers["Cache-Control"] = "no-store"
    with closing(connect()) as db:
        rows = db.execute("SELECT name FROM votes GROUP BY name ORDER BY MIN(rowid) DESC")
        return [row[0] for row in rows]


@router.get("/me")
def me(response: Response, christmas_session: str = Cookie("")):
    response.headers["Cache-Control"] = "no-store"
    with closing(connect()) as db:
        return status(db, voter(db, christmas_session))


@router.post("/enter")
def enter(body: Identity, response: Response, christmas_session: str = Cookie("")):
    name = body.name.strip()
    with closing(connect()) as db, db:
        current = voter(db, christmas_session)
        if current and current != name:
            raise HTTPException(409, "当前浏览器已验证其他姓名，请刷新")
        if name not in (DATA / "names.txt").read_text(encoding="utf-8-sig").splitlines():
            raise HTTPException(403, "未找到该姓名，请核对后重试")
        if not current:
            token = secrets.token_urlsafe(32)
            db.execute("INSERT INTO sessions VALUES (?,?)", (token, name))
            response.set_cookie("christmas_session", token, httponly=True, samesite="lax", secure=os.getenv("BI_BACKEND_ROOT") == "/app",
                                max_age=86400 * 7, path="/api/v1/christmas")
        return status(db, name)


@router.post("/vote")
def vote(body: Vote, christmas_session: str = Cookie("")):
    photo_path(body.category, body.photo, 1800)
    with closing(connect()) as db, db:
        name = voter(db, christmas_session)
        if not name:
            raise HTTPException(401, "请重新验证姓名")
        code = f"{GROUPS[body.category][0]}{body.photo:02d}"
        author = status(db, name)["authors"].get(code)
        if not author:
            raise HTTPException(409, "作品署名尚未确认")
        if author == name:
            raise HTTPException(403, "不能投给自己的作品，请选择其他作品")
        db.execute("BEGIN IMMEDIATE")
        if time.time() >= DEADLINE:
            raise HTTPException(410, "投票已截止")
        try:
            db.execute("INSERT INTO votes(name,category,photo) VALUES (?,?,?)",
                       (name, body.category, body.photo))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "这个组别已经投过票了") from None
        return status(db, name)
