#!/usr/bin/env python3
"""
parse_chat_export.py — 解析已导出的微信聊天记录，统一为 chat.json。

支持的输入格式（自动识别）:
  1. CSV     — MemoTrace/WeChatMsg 导出（StrContent/CreateTime/StrTalker 或中文列名），
               以及任意含 时间/发言人/内容 列的通用 CSV
  2. JSON    — 数组或 JSONL，元素含 time/timestamp/CreateTime 与 sender/talker/content 等
  3. Markdown — wechat-memory-kit 风格导出（日期行 + 发言）
  4. 纯文本  — 每行 "2024-01-02 13:41 发言人：内容" 或 "发言人 2024-01-02 13:41:内容"

输出 chat.json:
{
  "generated_at": "...", "source": "...", "count": 1234,
  "span": {"first": "2024-01-02 08:10", "last": "2024-03-29 18:02"},
  "by_month": {...}, "by_day": {...},
  "speakers": [{"name": "张三", "count": 321} ...],   # 按消息数降序
  "items": [{"dt": "2024-01-02 13:41", "speaker": "张三", "text": "..."} ...],
  "skipped_lines": 12, "format": "csv"
}
"""
import argparse, csv, datetime, json, os, re, collections

TS_PATTERNS = [
    "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M",
    "%Y年%m月%d日 %H:%M:%S", "%Y年%m月%d日 %H:%M", "%Y-%m-%dT%H:%M:%S",
]

def parse_dt(v):
    """尽力把各种时间表示解析为 datetime。"""
    if v is None:
        return None
    if isinstance(v, (int, float)) or (isinstance(v, str) and re.fullmatch(r"\d{10,13}", v.strip())):
        # Unix 秒 / 毫秒（含数字字符串）
        try:
            n = float(v)
            if n > 1e12:  # 毫秒
                n /= 1000.0
            if 1e8 < n < 4e10:
                return datetime.datetime.fromtimestamp(n)
        except Exception:
            pass
        return None
    s = str(v).strip()
    for f in TS_PATTERNS:
        try:
            return datetime.datetime.strptime(s[:19].replace("T", " ") if "T" in s else s, f)
        except Exception:
            pass
    m = re.search(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})日?(?:\s+(\d{1,2}):(\d{1,2}))?", s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        h = int(m.group(4)) if m.group(4) else 0
        mi = int(m.group(5)) if m.group(5) else 0
        try:
            return datetime.datetime(y, mo, d, h, mi)
        except Exception:
            pass
    return None

KEY_TIME = ["time", "timestamp", "createtime", "create_time", "msgcreatetime", "时间", "发送时间", "datetime", "date"]
KEY_SPEAKER = ["talker", "sender", "speaker", "user", "nickname", "strtalker", "发言人", "发送人", "from", "who", "name", "is_sender"]
KEY_TEXT = ["content", "msg", "message", "strcontent", "text", "内容", "消息", "正文"]

def _find(d, keys):
    dl = {k.lower().replace("_", ""): v for k, v in d.items()}
    for k in keys:
        kk = k.lower().replace("_", "")
        if kk in dl:
            return dl[kk]
    return None

def norm_item(t, sp, tx):
    dt = parse_dt(t)
    if dt is None or not tx or not str(tx).strip():
        return None
    sp = str(sp).strip() if sp not in (None, "") else "(未知)"
    return {"dt": dt.strftime("%Y-%m-%d %H:%M"), "speaker": sp, "text": str(tx).strip()}

# ---------- 各格式解析 ----------

def parse_csv(path, items):
    fmt = "csv"
    with open(path, newline="", encoding="utf-8-sig", errors="ignore") as fh:
        rows = list(csv.DictReader(fh))
    if rows and not any(_find(r, KEY_TEXT) is not None for r in rows[:5]):
        return fmt, 0
    for r in rows:
        it = norm_item(_find(r, KEY_TIME), _find(r, KEY_SPEAKER), _find(r, KEY_TEXT))
        if it:
            items.append(it)
    return fmt, len(rows)

def parse_json_file(path, items):
    fmt = "json"
    txt = open(path, encoding="utf-8", errors="ignore").read()
    objs = []
    try:
        data = json.loads(txt)
        objs = data if isinstance(data, list) else data.get("msgs") or data.get("items") or data.get("data") or []
    except Exception:
        # JSONL
        for line in txt.splitlines():
            line = line.strip().rstrip(",")
            if line.startswith("{") and line.endswith("}"):
                try:
                    objs.append(json.loads(line))
                except Exception:
                    pass
    n = 0
    for o in objs:
        if not isinstance(o, dict):
            continue
        it = norm_item(_find(o, KEY_TIME), _find(o, KEY_SPEAKER), _find(o, KEY_TEXT))
        if it:
            items.append(it); n += 1
    return fmt, n

MD_HEAD = re.compile(r"^\#{1,6}\s*(\d{4}[-/年]\d{1,2}[-/月]\d{1,2})")
MD_MSG = re.compile(r"^\*{0,2}(\d{1,2}:\d{1,2}(?::\d{2})?)\*{0,2}\s*[—\-–]?\s*(?:\*{0,2}(.+?)\*{0,2})?\s*[:：]\s*(.*)$")
MD_MSG2 = re.compile(r"^(.+?)\s+(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}\s+\d{1,2}:\d{1,2}(?::\d{2})?)\s*[:：]\s*(.*)$")

def parse_md(path, items):
    fmt = "md"
    cur_date = None
    total = 0
    for line in open(path, encoding="utf-8", errors="ignore"):
        line = line.rstrip("\n").strip()
        if not line:
            continue
        m = MD_HEAD.match(line)
        if m:
            d = parse_dt(m.group(1))
            cur_date = d.strftime("%Y-%m-%d") if d else None
            continue
        if line.startswith((">", "-", "*")):
            line = line.lstrip(">-* ").strip()
        if not line or line.startswith(("---", "===", "```")):
            continue
        it = None
        m2 = MD_MSG2.match(line)
        if m2:
            sp, t, tx = m2.group(1).strip(), m2.group(2), m2.group(3).strip()
            it = norm_item(t, sp, tx)
        else:
            m1 = MD_MSG.match(line)
            if m1 and cur_date:
                t, sp, tx = cur_date + " " + m1.group(1), m1.group(2) or "(未知)", m1.group(3).strip()
                it = norm_item(t, sp, tx)
        if it:
            items.append(it); total += 1
    return fmt, total

TXT_LINE = re.compile(r"^(?:(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}\s+\d{1,2}:\d{1,2}(?::\d{2})?)\s+)?(.+?)\s*[:：]\s*(.+)$")

def parse_txt(path, items):
    fmt = "txt"
    total = 0
    for line in open(path, encoding="utf-8", errors="ignore"):
        line = line.rstrip("\n").strip()
        if not line:
            continue
        m = TXT_LINE.match(line)
        if m:
            t = m.group(1) or ""
            it = norm_item(t if t else None, m.group(2), m.group(3))
            # 无日期的行：沿用上一条时间
            if it is None and not t and items:
                it = norm_item(items[-1]["dt"], m.group(2), m.group(3))
            if it:
                items.append(it); total += 1
    return fmt, total

def guess_and_parse(path, items):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        fmt, n = parse_csv(path, items)
        if n == 0:  # CSV 头不匹配时退化为文本
            fmt, n = parse_txt(path, items)
        return fmt, n
    if ext in (".json", ".jsonl"):
        return parse_json_file(path, items)
    if ext in (".md", ".markdown"):
        return parse_md(path, items)
    # .txt / 其他：先按 Markdown 规则再按纯文本
    fmt, n = parse_md(path, items)
    if n == 0:
        fmt, n = parse_txt(path, items)
    return fmt, n

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="记录文件或文件夹")
    ap.add_argument("-o", "--out", default="chat.json")
    args = ap.parse_args()

    targets = []
    if os.path.isdir(args.input):
        for r, _, fs in os.walk(args.input):
            targets += [os.path.join(r, f) for f in fs if os.path.splitext(f)[1].lower() in
                        (".csv", ".json", ".jsonl", ".md", ".markdown", ".txt")]
    else:
        targets = [args.input]

    items, skipped, fmts = [], 0, collections.Counter()
    for t in sorted(targets):
        before = len(items)
        fmt, n = guess_and_parse(t, items)
        fmts[fmt] += 1
        if len(items) == before:
            skipped += 1
        print(f"  {os.path.basename(t)}: [{fmt}] 解析 {len(items)-before} 条")

    # 去重 + 排序
    seen = set()
    uniq = []
    for it in items:
        k = (it["dt"], it["speaker"], it["text"][:80])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(it)
    uniq.sort(key=lambda x: x["dt"])

    by_day = collections.Counter(i["dt"][:10] for i in uniq)
    by_month = collections.Counter(i["dt"][:7] for i in uniq)
    spk = collections.Counter(i["speaker"] for i in uniq)

    out = {
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "source": args.input, "count": len(uniq),
        "span": {"first": uniq[0]["dt"], "last": uniq[-1]["dt"]} if uniq else None,
        "by_month": dict(sorted(by_month.items())),
        "by_day": dict(sorted(by_day.items())),
        "speakers": [{"name": k, "count": v} for k, v in spk.most_common(50)],
        "items": uniq,
        "skipped_files": skipped,
        "formats": dict(fmts),
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)

    print(f"[parse_chat_export] 共 {len(uniq)} 条消息 → {args.out}")
    if uniq:
        print(f"时间跨度: {out['span']['first']} → {out['span']['last']}")
        print("月份分布:", "  ".join(f"{k}:{v}" for k, v in sorted(by_month.items())))
        print("活跃前5:", "  ".join(f"{s['name']}:{s['count']}" for s in out['speakers'][:5]))
    if skipped:
        print(f"⚠ {skipped} 个文件未解析出消息，请确认导出格式")

if __name__ == "__main__":
    main()
