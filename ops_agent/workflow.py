"""Bounded LangGraph workflow with optional native LangChain tool calls."""
import os
import re
from typing import TypedDict

from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, START, END
from pydantic import Field, ValidationError

from common import Input
from .tools import HOSTS, LABELS, Plan, measure_resources, inspect_windows


class Question(Input):
    question: str = Field(min_length=2, max_length=240)
    previous: Plan | None = None
    cloud: bool = False


class State(TypedDict, total=False):
    question: str
    previous: dict | None
    cloud: bool
    plan: dict
    error: str
    mode: str
    trace: list[str]
    data: dict
    audit: list[dict]
    windows: list[dict]
    answer: str


def local_fields(q):
    fields = {}
    metrics = [m for m, pattern in [("cpu", r"\bcpu\b|cpu|处理器|算力"),
                                     ("memory", "内存|memory|ram"), ("disk", "磁盘|硬盘|disk|存储空间")]
               if re.search(pattern, q)]
    if len(metrics) > 1:
        raise ValueError("一次只比较一种指标。请选择 CPU、内存或磁盘。")
    if metrics:
        fields["metric"] = metrics[0]
    hosts = re.findall(r"[a-z]+-\d+", q)
    if len(set(hosts)) > 1 or any(h not in HOSTS for h in hosts):
        raise ValueError("可查询全部主机或指定一台 api-01、web-02、db-03。")
    if hosts:
        fields["host"] = hosts[0]
    elif re.search("全部|所有|哪台|各台|每台", q):
        fields["host"] = "all"
    times = re.findall(r"(-?\d+(?:\.\d+)?)\s*(小时|天|日|h(?![a-z])|周|分钟|个月|月)", q)
    if len(times) > 1 or re.search(r"昨天|今天|明天|上周|下周|上月|明年|上个|今年|本月|去年|前天|小时前|\d+月\d+|\d+:\d+|[-/]\d+[-/]\d+", q):
        raise ValueError("这是固定七天的模拟快照，请用“最近 6 小时”或“最近 3 天”等相对范围。")
    if times:
        n, unit = times[0]
        if not n.isdigit() or unit in ("分钟","个月","月"):
            raise ValueError("窗口支持 1 至 168 个完整小时。")
        fields["hours"] = int(n) * {"天":24, "日":24, "周":168}.get(unit, 1)
    elif "一周" in q or "七天" in q:
        fields["hours"] = 168
    elif "一天" in q:
        fields["hours"] = 24
    elif re.search("[一二三四五六七八九十两半]+(小时|天|周|分钟)", q):
        raise ValueError("请用阿拉伯数字标明时间，例如“最近 12 小时”。")
    thresholds = re.findall(r"(-?\d+(?:\.\d+)?)\s*[%％]|(?:超过|高于|阈值|大于|>)\s*(-?\d+(?:\.\d+)?)", q)
    if len(thresholds) > 1:
        raise ValueError("一次只支持一个阈值，请分两次查询。")
    if thresholds:
        fields["threshold"] = float(thresholds[0][0] or thresholds[0][1])
    if re.search("平均|均值|平均值", q):
        fields["order"] = "average"
    elif re.search("异常|超限|超标|告警|报警|超过|高于|大于|>", q):
        fields["order"] = "breach"
    elif re.search("峰值|最高|最大|高峰", q):
        fields["order"] = "peak"
    return fields


def plan_with_model(state):
    model = ChatOpenAI(api_key=os.environ["STUDIO_API_KEY"], base_url=os.environ["STUDIO_BASE_URL"],
                       model=os.environ["STUDIO_MODEL"], temperature=0, timeout=20, max_retries=0)
    agent = model.bind_tools([measure_resources], tool_choice="auto")
    msg = agent.invoke([("system", "你是只读资源分析助手。只能调用 measure_resources。"
                         "只接受资源使用率查询，无法理解时不要调用。默认最近24小时、所有主机、峰值、阈值85。"
                         "追问继承上次参数。上次参数为 " + str(state.get("previous"))),
                        ("human", state["question"])])
    if len(msg.tool_calls) != 1 or msg.tool_calls[0]["name"] != measure_resources.name:
        raise ValueError("模型没有给出唯一有效的工具请求。")
    return Plan.model_validate(msg.tool_calls[0]["args"]).model_dump(exclude_unset=True)


def plan(state):
    q = state["question"].lower()
    if re.search(r"删除|清空|更新|写入|修改|重启|关机|执行|导出密码|drop|delete|insert|update|alter|select |pragma|attach|;|；", q):
        return {"error":"这里只提供主机指标查询，不能执行命令、修改数据或接收 SQL。"}
    if re.search(r"预测|未来|最低|最小|低于|小于|不超过|不高于|不大于|不少于|以上|以下|至少|至多|等于|<|>\s*=|＜|＞|流量|带宽|温度|延迟|iops|成本|费用|p99|p95|<=|>=|≥|≤",q):
        return {"error":"仅支持历史 CPU、内存、磁盘使用率的峰值、均值和严格超限统计。"}
    try:
        fields = local_fields(q)
    except ValueError as exc:
        return {"error": str(exc)}
    follow = bool(state.get("previous")) and bool(re.search(r"换成|改成|改为|那|再看|继续|同样|呢|只看|前面|也看",q))
    base = state["previous"] if follow else {}
    if not fields and not state["cloud"]:
        return {"error":"请说明想看哪项指标，例如“最近 24 小时哪台主机 CPU 峰值最高？”"}
    mode = "本地解析"
    proposal = {}
    if state["cloud"]:
        try:
            proposal = plan_with_model({**state, "previous": base or None})
            mode = "模型工具调用"
        except Exception:
            mode = "模型不可用，已切回本地"
    try:
        # Explicitly stated filters always take precedence over a model suggestion.
        args = Plan.model_validate({**base, **proposal, **fields}).model_dump()
    except ValidationError:
        return {"error": "请指定 CPU、内存或磁盘。时间范围为 1–168 小时，阈值为 0–100%。"}
    return {"plan": args, "mode": mode, "trace": ["继承上次条件" if follow else "解析查询条件", "校验工具参数"]}


def measure(state):
    data = measure_resources.invoke(state["plan"])
    return {"data": data, "audit": [data["audit"]], "trace": state["trace"] + ["只读查询与聚合"]}


def inspect(state):
    details = inspect_windows.invoke(state["plan"])
    return {"windows": details["windows"], "audit": state["audit"]+[details["audit"]],
            "trace":state["trace"]+["追查连续超限窗口"]}


def explain(state):
    p, rows = state["plan"], state["data"]["stats"]
    order = p["order"]
    best = rows[0][order]
    winners = "、".join(r["host"] for r in rows if r[order] == best)
    metric = LABELS[p["metric"]]
    if order == "breach":
        affected = "、".join(f"{r['host']}（{r['breach']} 次）" for r in rows if r["breach"])
        answer = (f"{metric} 使用率超过 {p['threshold']:g}% 的主机有 {affected}。"
                  if best else f"没有 {metric} 使用率超过 {p['threshold']:g}% 的采样点。")
    else:
        label = "平均使用率" if order == "average" else "使用率峰值"
        answer = f"{winners} 的 {metric} {label}为 {best:g}%。"
    count = len(state.get("windows", []))
    return {"answer": answer+f" 查询范围内共发现 {count} 个连续超限窗口。",
            "trace": state["trace"] + ["按查询结果生成结论"]}


def build():
    g = StateGraph(State)
    for node in (plan, measure, inspect, explain):
        g.add_node(node.__name__, node)
    g.add_edge(START, "plan")
    g.add_conditional_edges("plan", lambda s: END if s.get("error") else "measure", [END, "measure"])
    g.add_conditional_edges("measure", lambda s: "inspect" if any(r["breach"] for r in s["data"]["stats"])
                            else "explain", ["inspect", "explain"])
    g.add_edge("inspect", "explain")
    g.add_edge("explain", END)
    return g.compile()


workflow = build()
