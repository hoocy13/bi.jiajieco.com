from collections import Counter
from contextlib import closing
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from app.api.deps import require_permission
from app.api.routers import christmas as event
from app.models.user import User

router = APIRouter(prefix="/christmas-admin", tags=["圣诞投票管理"])
manager = require_permission("system.users.manage")


class Reset(event.Identity):
    scope: Literal["personal", "team", "cross", "all"]
    revision: str


def connect():
    db = event.connect()
    db.execute("""
        CREATE TABLE IF NOT EXISTS resets(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, categories TEXT NOT NULL,
            operator TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    return db


def revision(last_reset, count):
    # Votes are insert-only between resets. Both operations change the version.
    return f"{last_reset}-{count}"


@router.get("")
def overview(response: Response, user: User = Depends(manager)):
    response.headers["Cache-Control"] = "no-store"
    names = (event.DATA / "names.txt").read_text(encoding="utf-8-sig").splitlines()
    with closing(connect()) as db, db:
        db.execute("BEGIN")
        state = event.status(db, None)
        done = {name: {} for name in names if name}
        totals = Counter()
        for name, category, photo, created in db.execute(
            "SELECT name, category, photo, datetime(created, '+8 hours') FROM votes"
        ):
            done.setdefault(name, {})[category] = created
            totals[category, photo] += 1
        versions = dict(db.execute("SELECT name, MAX(id) FROM resets GROUP BY name"))
        history = [
            dict(name=name, categories=categories.split(","), operator=operator, created=created)
            for name, categories, operator, created in db.execute(
                "SELECT name, categories, operator, datetime(created, '+8 hours') FROM resets ORDER BY id DESC"
            )
        ]
    people = [dict(name=name, done=groups, count=len(groups),
                   revision=revision(versions.get(name, 0), len(groups)))
              for name, groups in done.items()]
    works = []
    for category, (prefix, size) in event.GROUPS.items():
        for n in range(1, size + 1):
            works.append(dict(category=category, photo=n, votes=totals[category, n],
                              author=state["authors"].get(f"{prefix}{n:02d}", "未署名")))
    return dict(people=people, works=works, history=history, closed=state["now"] >= state["deadline"])


@router.post("/reset")
def reset(body: Reset, user: User = Depends(manager)):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        groups = [row[0] for row in db.execute("SELECT category FROM votes WHERE name=?", (body.name,))]
        last = db.execute("SELECT MAX(id) FROM resets WHERE name=?", (body.name,)).fetchone()[0]
        targets = [g for g in groups if body.scope in ("all", g)]
        if not targets or body.revision != revision(last or 0, len(groups)):
            raise HTTPException(409, "投票状态已发生变化，请刷新后重新确认")
        db.executemany("DELETE FROM votes WHERE name=? AND category=?", [(body.name, g) for g in targets])
        db.execute("INSERT INTO resets(name,categories,operator) VALUES(?,?,?)",
                   (body.name, ",".join(targets), user.display_name or user.username))
    return {"removed": len(targets)}
