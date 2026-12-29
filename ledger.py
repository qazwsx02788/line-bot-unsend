import re
import time
from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from queries import TZ
from views import JADE, label, panel, text


def cents(value):
    return int(Decimal(str(value)) * 100)


def points(units):
    return units // 100 if units % 100 == 0 else units / 100


def add(r, a, b, value, note):
    r["ledger"].append([a, b, value, note[:60], int(time.time())])


def balances(r):
    """Net only the same two people in this room, never rewrite the journal."""
    by_name = defaultdict(list)
    for uid, name in r["names"].items():
        if not uid.startswith("name:"):
            by_name["name:" + name].append(uid)
    aliases = {k: ids[0] for k, ids in by_name.items() if len(ids) == 1}
    net = defaultdict(int)
    for a, b, value, *_ in r["ledger"]:
        a, b = aliases.get(a, a), aliases.get(b, b)
        if a == b:
            continue
        if a < b:
            net[a, b] += cents(value)
        else:
            net[b, a] -= cents(value)
    amounts = defaultdict(int)
    for (a, b), v in net.items():
        if v > 0:
            amounts[a, b] = points(v)
        elif v < 0:
            amounts[b, a] = points(-v)
    return amounts


def pair_summary(r, amounts, a, b):
    if amounts.get((a, b), 0) > 0:
        return f"{display(r, a)} 尚欠 {display(r, b)} {amounts[a, b]:,}"
    if amounts.get((b, a), 0) > 0:
        return f"{display(r, b)} 尚欠 {display(r, a)} {amounts[b, a]:,}"
    return "雙方已結清（尚欠 0）"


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
    if len(found) > 1:
        raise ValueError("群裡有人同名，請用 LINE 的 @ 標記指定對象。")
    return (found or [alias])[0]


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
    if (
        len(parts) < 3
        or not re.fullmatch(r"(?:0|[1-9][0-9]{0,6})(?:\.[0-9]{1,2})?", parts[2])
        or cents(parts[2]) <= 0
    ):
        return text("請輸入正整數或最多兩位小數。試試「" + usage + "」。")
    try:
        a, b = [identity(r, aliases.get(n, n), mentions) for n in parts[:2]]
    except ValueError as e:
        return text(str(e))
    if a == b:
        return text("兩個人不能相同，請重新輸入。")
    val = points(cents(parts[2]))
    if repay:
        current = balances(r)
        due = current[a, b]
        if due <= 0:
            if current[b, a] > 0:
                return text("還款方向相反，未扣款。\n" + pair_summary(r, current, a, b))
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
        f"已{'還款' if repay else '記帳'}｜{display(r, a)} {'還給' if repay else '欠'} {display(r, b)} {val:,}\n抵銷後｜{pair_summary(r, balances(r), a, b)}"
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
    if r.get("game") and r["game"]["net"]:
        items.append(label("進行中的牌桌會在下莊後入帳。", "xs"))
    actions = [("看明細", "明細"), ("記帳教學", "記帳教學"), ("回選單", "選單")]
    if pages > 1:
        actions.insert(0, ("下一頁", f"查帳 {page % pages + 1}"))
    return panel(
        f"同群公帳 · 雙向抵銷後    /    {page}・{pages}",
        f"{len(rows)} 筆未清款項" if rows else "帳目已結清",
        items,
        actions,
    )


def history(r, page=1):
    journal = r["ledger"]
    pages = max(1, (len(journal) + 5) // 6)
    page = min(max(1, page), pages)
    end = len(journal) - (page - 1) * 6
    items = []
    for a, b, v, note, ts in reversed(journal[max(0, end - 6) : end]):
        day = datetime.fromtimestamp(ts, TZ).strftime("%m/%d %H:%M")
        items.extend(
            [
                label(
                    f"{display(r, a)} {'欠' if v > 0 else '還給'} {display(r, b)} {abs(v):,}",
                    "sm",
                    JADE,
                    True,
                ),
                label(f"{day} · {note}", "xs"),
            ]
        )
    buttons = [("查剩餘欠款", "查帳")]
    if page < pages:
        buttons.append(("更早的紀錄", f"明細 {page + 1}"))
    if page > 1:
        buttons.append(("較新的紀錄", f"明細 {page - 1}"))
    return panel(
        f"公帳明細    /    {page}・{pages}",
        "抵銷前的原始紀錄",
        items or ["目前沒有紀錄。"],
        buttons,
    )
