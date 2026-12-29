import re
import time
from collections import defaultdict
from datetime import datetime

from queries import TZ
from views import JADE, label, panel, text


def add(r, a, b, value, note):
    r["ledger"].append([a, b, value, note[:60], int(time.time())])


def balances(r):
    amounts = defaultdict(int)
    for a, b, value, *_ in r["ledger"]:
        amounts[a, b] += value
    return amounts


def display(r, u):
    return r["names"].get(u, u.removeprefix("name:"))


def identity(r, name, mentions):
    name = name.strip().lstrip("@＠").strip()
    if not name or len(name) > 50:
        raise ValueError("請輸入有效的名字。")
    alias = "name:" + name
    found = [
        u for u, n in r["names"].items() if n == name and not u.startswith("name:")
    ]
    if name in mentions:
        uid = mentions[name]
        if not found or found == [uid]:
            for row in r["ledger"]:
                for ix in (0, 1):
                    if row[ix] == alias:
                        row[ix] = uid
        r["names"][uid] = name
        return uid
    ids = [u for u in found if any(u in row[:2] for row in r["ledger"])]
    if len(ids) > 1 or len(found) > 1 and not ids:
        raise ValueError("群裡有人同名，請用 LINE 的 @ 標記指定對象。")
    return (ids or found or [alias])[0]


def record(r, repay, body, mentions):
    usage = "還 小明 小美 40" if repay else "記 小明 小美 100 晚餐"
    # Preserve spaces in actual LINE display names.
    aliases = {}
    for i, name in enumerate(sorted(mentions, key=len, reverse=True)):
        key = f"＠#{i}"
        body = body.replace("@" + name, key)
        aliases[key] = name
    parts = body.strip().split()
    if len(parts) > 1 and parts[1] in (
        ("還", "還給", "給") if repay else ("欠", "欠了")
    ):
        parts.pop(1)
    if len(parts) < 3 or not re.fullmatch(r"[1-9]\d{0,6}", parts[2]):
        return text("金額要填正整數。試試「" + usage + "」。")
    try:
        a, b = [identity(r, aliases.get(n, n), mentions) for n in parts[:2]]
    except ValueError as e:
        return text(str(e))
    if a == b:
        return text("兩個人不能相同，請重新輸入。")
    val = int(parts[2])
    if repay:
        due = balances(r)[a, b]
        if due <= 0:
            return text(
                "這兩個人之間查不到這筆欠款。請確認名字與還款方向，或用 @ 標記。"
            )
        if val > due:
            return text(f"目前只欠 {due:,}，未扣款。請核對金額。")
    add(
        r,
        a,
        b,
        -val if repay else val,
        " ".join(parts[3:]) or ("還款" if repay else "記帳"),
    )
    return text(
        f"已{'還款' if repay else '記帳'}｜{display(r, a)} {'還給' if repay else '欠'} {display(r, b)} {val:,}\n尚欠 {balances(r)[a, b]:,}"
    )


def show(r, page=1):
    rows = [
        f"{display(r, a)} 欠 {display(r, b)}　{v:,}"
        for (a, b), v in balances(r).items()
        if v > 0
    ]
    pages = max(1, (len(rows) + 7) // 8)
    page = min(max(1, page), pages)
    due = rows[(page - 1) * 8 : page * 8]
    items = [label(v, "sm", JADE, True) for v in due] or ["目前沒有未清款項。"]
    if r["ledger"]:
        items.append(label("最近 5 筆", "xs", JADE, True))
        for a, b, v, note, ts in reversed(r["ledger"][-5:]):
            day = datetime.fromtimestamp(ts, TZ).strftime("%m/%d")
            items.append(
                label(
                    f"{day}  {display(r, a)} {'欠' if v > 0 else '還給'} {display(r, b)} {abs(v):,} · {note}",
                    "xs",
                )
            )
    actions = [("記帳教學", "記帳教學"), ("回選單", "選單")]
    if pages > 1:
        actions.insert(0, ("下一頁", f"查帳 {page % pages + 1}"))
    return panel(
        f"公帳    /    {page}・{pages}",
        f"{len(rows)} 筆未清款項" if rows else "帳目已結清",
        items,
        actions,
    )
