#!/usr/bin/env python3
"""
build_chat_report.py — 从 chat.json + signals.json 生成《项目群聊复盘报告》Markdown 骨架。

用法:
    python3 build_chat_report.py chat.json --signals signals.json -o report.md \
        --project "示例大厦" --role "项目经理"

报告结构（复盘向）:
  一、群概况  二、事件与决策时间线  三、决策与变更台账  四、进度节点复盘
  五、协调与扯皮热点  六、经验教训(发现→原因→对策)  七、可复用清单  附录:消息证据索引
"""
import argparse, datetime

def esc(s, n=42):
    s = (s or "").replace("|", "\\|").replace("\n", " ")
    return s[:n] + ("…" if len(s) > n else "")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chat")
    ap.add_argument("--signals", default=None)
    ap.add_argument("-o", "--out", default="report.md")
    ap.add_argument("--project", default="未命名项目")
    ap.add_argument("--role", default="项目经理")
    args = ap.parse_args()

    import json
    chat = json.load(open(args.chat, encoding="utf-8"))
    sig = json.load(open(args.signals, encoding="utf-8")) if args.signals else {"hits": [], "by_category": {}, "density": {"spikes": [], "gaps": []}}

    items = chat["items"]
    span = chat.get("span") or {}
    L = []
    A = L.append

    A(f"# {args.project} 项目群聊复盘报告（消息证据版）")
    A("")
    A(f"> 生成时间: {chat['generated_at']} ｜ 复盘视角: {args.role} ｜ 消息证据: {chat['count']} 条")
    if span:
        A(f"> 记录覆盖: {span.get('first','')} → {span.get('last','')}")
    A("")
    A("## 一、群概况")
    A("")
    A("- 群名称/项目名称: " + args.project)
    A("- 消息总量: " + str(chat["count"]) + " 条")
    A("- 活跃成员 TOP5: " + "、".join(f"{s['name']}({s['count']}条)" for s in chat.get("speakers", [])[:5]))
    A("- 月度消息分布:")
    A("")
    A("| 月份 | 消息数 | 推断阶段/热点 | 关键事件 |")
    A("|---|---|---|---|")
    for m, c in chat.get("by_month", {}).items():
        A(f"| {m} | {c} | （AI/人工填） | （待填） |")
    A("")
    A("## 二、事件与决策时间线")
    A("")
    A("> 每条 = 日期 + 发言人 + 原文摘录。AI 按信号扫描结果与上下文精读还原。")
    A("")
    A("| 日期 | 事件 | 证据（发言人+原文） |")
    A("|---|---|---|")
    A("| （待填） | | （2024-01-02 张三：\"原文…\"） |")
    A("")
    A("## 三、决策与变更台账")
    A("")
    A("| 日期 | 类型（决策/变更/签证） | 内容 | 拍板人 | 证据日期 |")
    A("|---|---|---|---|---|")
    A("| （待填） | | | | |")
    A("")
    A("## 四、进度节点复盘")
    A("")
    A("（开工/停工/复工/验收/结算等节点达成情况，每条挂消息日期证据）")
    A("")
    A("### 消息密度信号（自动检测，需人工核实）")
    A("")
    for s in sig.get("density", {}).get("spikes", []):
        A(f"- 突增 {s['day']}: {s['count']} 条（{s['x_median']}x）→ {s['hint']}；当时发生了什么？（待填）")
    for g in sig.get("density", {}).get("gaps", []):
        A(f"- 沉默期 {g['from']} → {g['to']}（{g['days']} 天）→ {g['hint']}；当时发生了什么？（待填）")
    A("")
    A("## 五、协调与扯皮热点")
    A("")
    A("（围绕 甲方监理动向/付款结算/变更签证 类消息，还原争议点与各方立场）")
    A("")
    A("## 六、经验与教训")
    A("")
    A("> 铁律：每条 = 发现了什么 → 为什么会这样 → 下个项目怎么防；每个论断引用原文消息做证据。")
    A("")
    A("| # | 发现了什么 | 为什么 | 下个项目怎么防 | 证据（日期+发言人+摘录） |")
    A("|---|---|---|---|---|")
    A("| 1 | （待填） | （待填） | （待填） | |")
    A("")
    A("## 七、可复用的管理清单（给下一个项目）")
    A("")
    A("- [ ] （待填）")
    A("")
    A("## 附录：消息证据索引")
    A("")
    A("| 日期 | 发言人 | 类别 | 摘录 |")
    A("|---|---|---|---|")
    for h in sig.get("hits", []):
        A(f"| {h['dt']} | {esc(h['speaker'], 12)} | {h['category']} | {esc(h['excerpt'], 40)} |")

    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    print(f"[build_chat_report] {args.out} 已生成（骨架，待填事件还原与经验教训）")

if __name__ == "__main__":
    main()
