"""Small single-bot store: one transactional snapshot, no remote calls inside a mutation."""

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import RLock


def fresh():
    return {
        "groups": {},
        "admins": [],
        "blocked": [],
        "events": {},
        "media": {},
        "pending": {},
    }


def room(kind="group"):
    return {
        "kind": kind,
        "active": kind == "user",
        "game": None,
        "ledger": [],
        "names": {},
        "sound": True,
        "sound_version": 1,
        "archive": [],
        "consent": [],
        "thai": True,
        "timers": {},
        "cached": {},
        "withdrawn": [],
        "clear": None,
    }


def load_snapshot(payload):
    db = json.loads(payload) if payload else fresh()
    # v2.0 had no way to tell an explicit mute from its silent default.
    # Apply the owner's new default once. Subsequent mutes must survive restarts.
    for r in db["groups"].values():
        # Drop retired game state, keeping the ledger and both shared packs.
        r.pop("shoe", None)
        if r.get("club", {}).get("mode") == "baccarat":
            r.pop("club")
        if "sound_version" not in r:
            r.update(sound=True, sound_version=1)
    return db


class Store:
    key = "line:state:v2"

    def __init__(self, path=None, client=None):
        self.mutex = RLock()
        self.client = client
        if client is None and not path and os.getenv("REDIS_URL"):
            from redis import Redis

            self.client = Redis.from_url(
                os.environ["REDIS_URL"],
                socket_connect_timeout=3,
                socket_timeout=5,
                decode_responses=True,
            )
        if self.client is None:
            p = Path(path or os.getenv("BOT_DB", "data/line.sqlite3"))
            p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.path = p
            with self.db() as c:
                c.execute(
                    "create table if not exists bot (id integer primary key, payload text not null)"
                )

    @contextmanager
    def db(self):
        c = sqlite3.connect(self.path, timeout=8)
        try:
            with c:
                yield c
        finally:
            c.close()

    def mutate(self, fn):
        with self.mutex:
            if self.client is not None:
                from redis.exceptions import WatchError

                for _ in range(8):
                    with self.client.pipeline() as p:
                        try:
                            p.watch(self.key)
                            before = p.get(self.key)
                            db = load_snapshot(before)
                            result = fn(db)
                            after = json.dumps(
                                db, ensure_ascii=False, separators=(",", ":")
                            )
                            if before != after:
                                p.multi()
                                p.set(self.key, after)
                                p.execute()
                            return result
                        except WatchError:
                            continue
                raise RuntimeError("Concurrent updates")
            with self.db() as c:
                c.execute("BEGIN IMMEDIATE")
                row = c.execute("select payload from bot where id=1").fetchone()
                db = load_snapshot(row[0] if row else None)
                result = fn(db)
                after = json.dumps(db, ensure_ascii=False, separators=(",", ":"))
                if not row or after != row[0]:
                    c.execute("insert or replace into bot values(1,?)", (after,))
                return result

    def read(self):
        if self.client is not None:
            b = self.client.get(self.key)
            return load_snapshot(b)
        with self.db() as c:
            row = c.execute("select payload from bot where id=1").fetchone()
            return load_snapshot(row[0] if row else None)
