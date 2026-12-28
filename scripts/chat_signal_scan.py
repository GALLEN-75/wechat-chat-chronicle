#!/usr/bin/env python3
"""
chat_signal_scan.py — 从 chat.json 扫描工程管理信号。

用法:
    python3 chat_signal_scan.py chat.json -o signals.json
    python3 chat_signal_scan.py chat.json -o signals.json --keywords my.txt

输出 signals.json:
{
  "hits": [ {"category": "变更与签证", "dt": "...", "speaker": "...", "excerpt": "...", "keyword": "变更"} ... ],
  "by_category": {"决策拍板": 12, ...},
  "density": {"spikes": [...], "gaps": [...]},
  "speakers_top": [...]
}

自定义关键词文件格式（每行）:
    决策|就这么定了
    变更|设计变更
    变更|签证
（"类别|词"，无竖线时归入"自定义"）
"""
import argparse, collections, datetime, json, re, statistics

DEFAULT_KEYWORDS = {
    "决策拍板": ["就这么定了", "拍板", "同意", "批准", "按这个执行", "定了", "通过", "确认执行", "就这么干", "行，按"],
    "变更与签证": ["设计变更", "变更单", "签证", "洽商", "工程量增", "追加", "图纸改", "改图", "补充协议", "变更"],
    "进度工期": ["工期", "节点", "滞后", "赶工", "抢工", "进度计划", "里程碑", "延期", "提前", "总包计划", "倒排"],
    "停工复工": ["停工", "复工", "放假", "春节", "停产", "暂缓施工", "暂停施工"],
    "验收整改": ["验收", "整改", "回复单", "通知单", "报验", "隐蔽", "复验", "消项", "监理通知"],
    "安全质量": ["安全帽", "安全带", "隐患", "事故", "质量问题", "返工", "修补", "空鼓", "开裂", "渗漏", "罚款", "扣款"],
    "付款结算": ["付款", "进度款", "结算", "开票", "发票", "请款", "拨款", "尾款", "质保金"],
    "材料设备": ["材料进场", "进场报验", "送检", "复试", "供货", "到货", "缺货", "设备调", "样品", "封样"],
    "会议协调": ["开会", "例会", "专题会", "碰头", "协调会", "会议纪要", "约谈", "见面聊"],
    "甲方监理动向": ["甲方", "业主", "监理", "建设方", "代建", "审计", "检查组", "迎检"],
}

def load_keywords(path):
    kws = {}
    for line in open(path, encoding="utf-8", errors="ignore"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "|" in line:
            cat, w = line.split("|", 1)
            kws.setdefault(cat.strip(), []).append(w.strip())
        else:
            kws.setdefault("自定义", []).append(line)
    return kws

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chat")
    ap.add_argument("-o", "--out", default="signals.json")
    ap.add_argument("--keywords", help="自定义关键词文件")
    ap.add_argument("--excerpt", type=int, default=60, help="摘录最大长度(默认60)")
    ap.add_argument("--gap-days", type=int, default=5, help="连续无消息天数视为沉默期(默认5)")
    ap.add_argument("--spike-x", type=float, default=2.5, help="日消息数超中位数倍数视为突增(默认2.5)")
    args = ap.parse_args()

    chat = json.load(open(args.chat, encoding="utf-8"))
    items = chat["items"]
    kws = load_keywords(args.keywords) if args.keywords else DEFAULT_KEYWORDS

    # 关键词命中
    hits = []
    for it in items:
        text = it["text"]
        for cat, words in kws.items():
            for w in words:
                if w and w.lower() in text.lower():
                    hits.append({
                        "category": cat, "dt": it["dt"], "speaker": it["speaker"],
                        "keyword": w,
                        "excerpt": (text[:args.excerpt] + "…") if len(text) > args.excerpt else text,
                    })
                    break  # 每条消息每类只记一次
    by_cat = collections.Counter(h["category"] for h in hits)

    # 消息密度
    by_day = {k: v for k, v in chat.get("by_day", {}).items()}
    days = sorted(by_day)
    gaps = []
    for a, b in zip(days, days[1:]):
        d0, d1 = datetime.date.fromisoformat(a), datetime.date.fromisoformat(b)
        span = (d1 - d0).days - 1
        if span >= args.gap_days:
            gaps.append({"from": a, "to": b, "days": span,
                         "hint": "沉默期：春节/停工/群冷场 —— 需人工核实"})
    spikes = []
    for day, cnt in by_day.items():
        window = [by_day.get((datetime.date.fromisoformat(day) + datetime.timedelta(days=k)).isoformat(), 0)
                  for k in range(-5, 6) if k != 0]
        vals = [w for w in window if w > 0]
        med = statistics.median(vals) if vals else 0
        if med and cnt >= med * args.spike_x and cnt >= 20:
            spikes.append({"day": day, "count": cnt, "x_median": round(cnt / med, 1),
                           "hint": "消息突增：抢工/迎检/扯皮高峰 —— 需人工核实"})

    out = {
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "source_chat": args.chat, "count_messages": len(items),
        "hits": hits, "by_category": dict(by_cat.most_common()),
        "density": {"spikes": spikes, "gaps": gaps},
        "speakers_top": chat.get("speakers", [])[:10],
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)

    print(f"[chat_signal_scan] {len(items)} 条消息扫描完成 → {args.out}")
    print("信号命中:", "  ".join(f"{k}:{v}" for k, v in by_cat.most_common()))
    if spikes:
        print("消息突增日:", ", ".join(f"{s['day']}({s['count']}条,{s['x_median']}x)" for s in spikes))
    if gaps:
        print("沉默期:", ", ".join(f"{g['from']}→{g['to']}({g['days']}天)" for g in gaps))

if __name__ == "__main__":
    main()
