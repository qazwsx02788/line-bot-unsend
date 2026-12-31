"""LINE Flex components shared by the lobby, games and utility replies."""

import os
from urllib.parse import quote

import animation

BASE = os.getenv(
    "PUBLIC_URL",
    os.getenv("RENDER_EXTERNAL_URL", "https://line-bot-unsend.onrender.com"),
).rstrip("/")
INK = "#12332F"
JADE = "#086858"
GOLD = "#F9CA73"
MINT = "#DCFAEF"
IVORY = "#FAF8EF"
RED = "#BE4238"


def text(value):
    # Stay below LINE's UTF-16 limit even with supplementary characters.
    s = str(value)
    if len(s.encode("utf-16-le")) > 9900:
        s = s.encode("utf-16-le")[:9800].decode("utf-16-le", "ignore") + "\n…請分段查看"
    return {"type": "text", "text": s or "請輸入「選單」"}


def label(s, size="sm", color=INK, bold=False, **kwargs):
    return dict(
        type="text",
        text=str(s) or "—",
        size=size,
        color=color,
        weight="bold" if bold else "regular",
        wrap=True,
        **kwargs,
    )


def box(layout, children, **opts):
    return dict(type="box", layout=layout, contents=children, **opts)


def action(title, cmd, tag=""):
    if cmd.startswith("https://"):
        return {"type": "uri", "uri": cmd, "label": title}
    return {
        "type": "postback",
        "label": title,
        "data": "v2|" + tag + "|" + quote(cmd),
        "displayText": title,
    }


def button(title, cmd, tag="", primary=False):
    return box(
        "vertical",
        [label(title, "sm", "#FFFFFF" if primary else JADE, True, align="center")],
        backgroundColor=JADE if primary else "#E1F0E9",
        cornerRadius="10px",
        paddingAll="12px",
        flex=1,
        justifyContent="center",
        action=action(title, cmd, tag),
    )


def panel(
    kicker, title, content, buttons=(), tag="", accent=GOLD, alt=None, *, video=None
):
    lines = [label(x) if isinstance(x, str) else x for x in content]
    head = box(
        "vertical",
        [
            label(kicker, "xs", accent, True),
            label(title, "xl", "#FFFFFF", True, margin="sm"),
        ],
        backgroundColor=INK,
        paddingAll="18px",
    )
    bubble = {"type": "bubble", "header": head}
    if lines:
        bubble["body"] = box(
            "vertical", lines, backgroundColor=IVORY, paddingAll="18px", spacing="md"
        )
    if video:
        movie, preview = video
        bubble.update(
            size="mega",
            hero={
                "type": "video",
                "url": BASE + movie,
                "previewUrl": BASE + preview,
                "aspectRatio": "20:9",
                "altContent": {
                    "type": "image",
                    "url": BASE + preview,
                    "size": "full",
                    "aspectMode": "cover",
                    "aspectRatio": "20:9",
                },
            },
        )
    if buttons:
        rows = []
        for i in range(0, len(buttons), 2):
            rows.append(
                box(
                    "horizontal",
                    [
                        button(*b, tag, primary=i == 0 and j == 0)
                        for j, b in enumerate(buttons[i : i + 2])
                    ],
                    spacing="sm",
                )
            )
        bubble["footer"] = box(
            "vertical", rows, spacing="sm", paddingAll="14px", backgroundColor="#FFFFFF"
        )
    return {"type": "flex", "altText": (alt or title)[:180], "contents": bubble}


def menu(*, show_settings=False):
    groups = [
        ("01   一起玩", [("推筒子", "玩推"), ("妞妞", "玩牛"), ("擲骰子", "骰子")]),
        ("02   日常查詢", [("金價", "金價"), ("日圓", "匯率"), ("天氣", "天氣")]),
        ("03   群組工具", [("帳本", "查帳"), ("翻譯", "翻譯"), ("收回", "抓")]),
    ]
    body = []
    for name, items in groups:
        body.extend(
            [
                label(name, "xs", JADE, True),
                box(
                    "horizontal",
                    [button(*item, primary=i == 0) for i, item in enumerate(items)],
                    spacing="sm",
                ),
            ]
        )
    actions = [("目前牌局", "牌桌")]
    if show_settings:
        actions.append(("設定", "設定"))
    actions.extend([("牌數統計", "牌數"), ("圖解手冊", BASE + "/guide")])
    actions.extend([("網頁遊戲廳", "遊戲廳"), ("德州撲克", "德州撲克")])
    return panel(
        "聚樂所    /    CLUBHOUSE",
        "今天想玩什麼？",
        body,
        actions,
        alt="聚樂所｜遊戲、記帳、天氣與翻譯",
    )


def settings(r):
    return panel(
        "聚樂所    /    擁有者專用設定",
        "這個聊天室",
        [
            "動畫內建音效。是否自動播放及出聲由 LINE 和手機設定決定。"
            if r["sound"]
            else "遊戲動畫已靜音。開啟後，新動畫會包含音效。",
            "只偵測含泰文字母的訊息。翻譯會將該段文字交由翻譯服務處理。",
            "收回內容預設不暫存。只有自己能同意或取消暫存自己的訊息。",
        ],
        [
            (
                "關閉音效" if r["sound"] else "開啟音效",
                "音效關" if r["sound"] else "音效開",
            ),
            (
                "關閉泰翻中" if r["thai"] else "開啟泰翻中",
                "泰翻關" if r["thai"] else "泰翻開",
            ),
            ("暫存說明", "暫存說明"),
            ("回選單", "選單"),
        ],
    )


def dice(n, sound=False):
    stem = f"/static/roll/{n}"
    return panel(
        "小遊戲    /    擲骰子",
        f"你擲出了 {n} 點",
        [],
        [("再擲一次", "骰子"), ("回選單", "選單")],
        video=(stem + (".mp4" if sound else "-quiet.mp4"), stem + ".jpg"),
    )


def face_line(cards, mode):
    if mode == "推":
        return "　".join("白板" if n == 0.5 else f"{n}筒" for n in cards)
    return "  ".join(s + animation.RANKS[n - 1].replace("T", "10") for n, s in cards)


def hand(tiles, mode, desc, who, banker=False, tag="", *, stats=None, sound=False):
    role = "莊家" if banker else "閒家"
    title = ("推筒子" if mode == "推" else "妞妞") + "    /    " + role
    faces = face_line(tiles, mode)
    body = [
        label(faces, "md", INK, True, align="center"),
        label(desc, "xl", JADE, True, align="center"),
    ]
    if stats:
        body.append(stats)
    if banker and tag:
        body.append(label("請在 20 秒內按「我也開牌」。逾時按原押金額判輸。", "xs"))
    return panel(
        title,
        who,
        body,
        [("我也開牌", "開牌"), ("看牌桌", "牌桌")] if tag else [("回選單", "選單")],
        tag,
        GOLD if banker else "#99E5D5",
        f"{who}｜{desc}｜{faces}",
        video=animation.links(tiles, mode, sound),
    )


def trial(cards, scores, stats, sound):
    rows = []
    for i, player in enumerate(("甲方", "乙方")):
        faces = face_line(cards[i * 2 : i * 2 + 2], "推")
        rows.append(
            box(
                "horizontal",
                [
                    label(player, "sm", JADE, True, flex=2),
                    label(faces, "sm", INK, True, flex=5, align="center"),
                    label(scores[i], "sm", JADE, True, flex=3, align="end"),
                ],
            )
        )
    return panel(
        "推筒子    /    單次試牌",
        "左邊甲方，右邊乙方",
        rows + [stats],
        [("再試一次", "試牌"), ("回選單", "選單")],
        alt=f"推筒子｜甲方 {scores[0]} · 乙方 {scores[1]}",
        video=animation.links(cards, "推", sound),
    )


def mentions(lines):
    """Split long summaries; every @ uses textV2's real LINE user substitution."""
    out = []
    body = []
    subs = {}

    def flush():
        if subs:
            out.append(
                {"type": "textV2", "text": "\n".join(body), "substitution": dict(subs)}
            )
        elif body:
            out.append(text("\n".join(body)))
        body.clear()
        subs.clear()

    for uid, desc in lines:
        if len(subs) >= 20:
            flush()
        if uid:
            k = "m" + str(len(subs))
            subs[k] = {"type": "mention", "mentionee": {"type": "user", "userId": uid}}
            body.append("{" + k + "} " + desc)
        else:
            body.append(desc)
    flush()
    return out
