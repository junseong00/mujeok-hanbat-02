"""Local roles and append-only workflow events for inspection records."""

import base64
import datetime as dt
import json
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

KST = dt.timezone(dt.timedelta(hours=9))
ROOT = Path(__file__).resolve().parent
DB = Path(os.getenv("AIR_DB", ROOT / "var" / "history.sqlite3"))
os.umask(0o077)
DB.parent.mkdir(exist_ok=True, parents=True)
ROLES = {
    "viewer": set(),
    "author": {"draft", "verify", "actions"},
    "reviewer": {"accept"},
    "operator": {"start", "finish"},
    "admin": {"draft", "verify", "actions", "accept", "start", "finish", "trash", "backup", "refresh"},
}
STEPS = {"요청": ("accept", "접수"), "접수": ("start", "처리 중"), "처리 중": ("finish", "완료")}
# In shared mode supply account credentials only via the process environment.
ACCOUNTS = json.loads(os.environ["AIR_ACCOUNTS"]) if "AIR_ACCOUNTS" in os.environ else None
if ACCOUNTS is not None:
    if not isinstance(ACCOUNTS, dict) or not ACCOUNTS:
        raise ValueError("AIR_ACCOUNTS must contain at least one account")
    for user, (role, secret) in ACCOUNTS.items():
        if not user or role not in ROLES or not isinstance(secret, str) or not secret:
            raise ValueError("Invalid dashboard account")


def identity(header):
    if ACCOUNTS is None:
        return {"name": "로컬 사용자", "role": "admin", "local": True}
    try:
        scheme, token = header.split()
        user, password = base64.b64decode(token, validate=True).decode().split(":", 1)
        role, expected = ACCOUNTS[user]
        if scheme.lower() == "basic" and secrets.compare_digest(expected.encode(), password.encode()):
            return {"name": user, "role": role, "local": False}
    except (KeyError, ValueError):
        pass
    return None


def authorize(actor, permission):
    if permission not in ROLES[actor["role"]]:
        raise PermissionError()


def now():
    return dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")


def event(actor, state, note="", **extra):
    return dict(at=now(), by=actor["name"], role=actor["role"], state=state, note=note, **extra)


with closing(sqlite3.connect(DB)) as db:
    db.executescript("""
        CREATE TABLE IF NOT EXISTS actions(id INTEGER PRIMARY KEY, created TEXT NOT NULL, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS trash(action_id INTEGER PRIMARY KEY REFERENCES actions(id));
        CREATE TABLE IF NOT EXISTS events(
            seq INTEGER PRIMARY KEY, action_id INTEGER NOT NULL REFERENCES actions(id), data TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS events_by_case ON events(action_id,seq);
    """)


def append(db, item, entry):
    db.execute(
        "INSERT INTO events(action_id,data) VALUES (?,?)", (item, json.dumps(entry, ensure_ascii=False))
    )


def save(data, actor):
    created = now()
    with closing(sqlite3.connect(DB)) as db, db:
        row = db.execute(
            "INSERT INTO actions(created,data) VALUES (?,?)",
            (created, json.dumps(data, ensure_ascii=False)),
        )
        if data["document"]:
            append(db, row.lastrowid, event(actor, "작성", data["method"]))
            append(db, row.lastrowid, event(actor, "자체 검토", "근거 대조 확인"))
        append(db, row.lastrowid, event(actor, "요청"))
        return {"id": row.lastrowid}


def records(include_trash=False):
    with closing(sqlite3.connect(DB)) as db:
        db.execute("BEGIN")
        items = {
            i: dict(
                id=i, created=t, trashed=removed is not None, events=[], state="기존 기록", **json.loads(s)
            )
            for i, t, s, removed in db.execute(
                "SELECT a.id,a.created,a.data,t.action_id FROM actions a "
                "LEFT JOIN trash t ON t.action_id=a.id WHERE t.action_id IS NULL OR ? ORDER BY a.id DESC",
                (include_trash,),
            )
        }
        for i, raw in db.execute("SELECT action_id,data FROM events ORDER BY seq"):
            if i in items:
                entry = json.loads(raw)
                items[i]["events"].append(entry)
                if entry["state"] in (*STEPS, "완료"):
                    items[i]["state"] = entry["state"]
        return list(items.values())


def update(d, actor, *, trash=False):
    item = d["id"]
    if type(item) is not int or not 0 < item < 2**63:
        raise ValueError()
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM actions WHERE id=?", (item,)).fetchone():
            raise ValueError()
        deleted = bool(db.execute("SELECT 1 FROM trash WHERE action_id=?", (item,)).fetchone())
        if trash:
            authorize(actor, "trash")
            if type(d["trashed"]) is not bool or d["trashed"] == deleted:
                raise ValueError()
            if deleted:
                db.execute("DELETE FROM trash WHERE action_id=?", (item,))
            else:
                db.execute("INSERT INTO trash(action_id) VALUES (?)", (item,))
            entry = event(actor, "복원" if deleted else "휴지통")
        else:
            previous = next(
                (
                    v["state"]
                    for (raw,) in db.execute(
                        "SELECT data FROM events WHERE action_id=? ORDER BY seq DESC", (item,)
                    )
                    if (v := json.loads(raw))["state"] in (*STEPS, "완료")
                ),
                None,
            )
            if deleted or previous not in STEPS or d["state"] != STEPS[previous][1]:
                raise ValueError()
            authorize(actor, STEPS[previous][0])
            note = d["note"]
            if not isinstance(note, str) or len(note) > 1000 or not note.strip():
                raise ValueError()
            entry = event(actor, d["state"], note.strip())
        append(db, item, entry)
        return entry


def backup(actor):
    authorize(actor, "backup")
    stamp = dt.datetime.now(KST).strftime("%Y%m%d-%H%M%S-%f")
    path = DB.with_name(f"{DB.stem}-{stamp}.sqlite3")
    path.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(DB)) as src, closing(sqlite3.connect(path)) as dest:
        src.backup(dest)
        if dest.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError("Backup integrity check failed")
        return {"name": path.name, "count": dest.execute("SELECT COUNT(*) FROM actions").fetchone()[0]}
