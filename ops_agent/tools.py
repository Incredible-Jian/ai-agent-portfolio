"""Synthetic 5-minute telemetry. SQL is compiled from a typed plan, never from model text."""
from contextlib import closing
from datetime import datetime, timedelta
import math
import random
import sqlite3
from threading import Lock
from typing import Literal

from langchain_core.tools import tool
from pydantic import Field

from common import DATA, Input

DB = DATA / "ops-v1.sqlite"
HOSTS = ("api-01", "web-02", "db-03")
LABELS = {"cpu": "CPU", "memory": "内存", "disk": "磁盘"}
START = datetime(2026, 10, 1)
END = START + timedelta(days=7)
LOCK = Lock()


class Plan(Input):
    metric: Literal["cpu", "memory", "disk"] = Field(description="资源指标")
    host: Literal["all", "api-01", "web-02", "db-03"] = "all"
    hours: int = Field(default=24, ge=1, le=168, strict=True)
    order: Literal["peak", "average", "breach"] = Field(default="peak", description="按峰值、均值或超限点数降序")
    threshold: float = Field(default=85, ge=0, le=100, allow_inf_nan=False, strict=True)


def stamp(time):
    return time.strftime("%Y-%m-%d %H:%M")


def generate():
    rng = random.Random(101)
    for i in range(7 * 288):
        t = START + timedelta(minutes=i*5)
        day = math.sin((t.hour + t.minute/60 - 9) * math.pi / 12)
        for j, host in enumerate(HOSTS):
            cpu = [43, 31, 24][j] + 12*day + rng.uniform(-5, 5)
            memory = [49, 42, 69][j] + 6*day + rng.uniform(-2, 2)
            disk = [39, 29, 62][j] + i/200 + rng.uniform(-.6, .6)
            if host == "api-01" and t.day in (4, 7) and t.hour == 14 and 10 <= t.minute < 50:
                cpu = rng.uniform(91, 99)
            if host == "db-03" and t.day == 7 and t.hour == 20 and t.minute < 25:
                memory = rng.uniform(88, 94)
            if host == "web-02" and t.day == 7 and t.hour == 9 and t.minute == 30:
                cpu = 90
            yield (stamp(t), host, round(cpu, 1), round(memory, 1), round(disk, 1))


def connect():
    with LOCK:
        if not DB.exists():
            tmp = DB.with_suffix(".tmp")
            with closing(sqlite3.connect(tmp)) as db, db:
                db.execute("DROP TABLE IF EXISTS samples")
                db.execute("CREATE TABLE samples(ts TEXT,host TEXT,cpu REAL,memory REAL,disk REAL,"
                           "PRIMARY KEY(host,ts)) WITHOUT ROWID")
                db.executemany("INSERT INTO samples VALUES (?,?,?,?,?)", generate())
            tmp.replace(DB)
    db = sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)
    db.execute("PRAGMA query_only=ON")
    db.row_factory = sqlite3.Row
    return db


def statement(plan, breaches_only=False):
    # The only interpolated identifier is selected from a fixed server-side enumeration.
    column = {"cpu": "cpu", "memory": "memory", "disk": "disk"}[plan.metric]
    sql = f"SELECT ts, host, {column} AS value FROM samples WHERE ts >= ? AND ts < ?"
    params = [stamp(END-timedelta(hours=plan.hours)), stamp(END)]
    if plan.host != "all":
        sql += " AND host = ?"
        params.append(plan.host)
    if breaches_only:
        sql += f" AND {column} > ?"
        params.append(plan.threshold)
    return sql + " ORDER BY host, ts LIMIT 6048", params


def read(plan, breaches_only=False):
    sql, params = statement(plan, breaches_only)
    with closing(connect()) as db:
        return [dict(r) for r in db.execute(sql, params)], {"sql": sql, "params": params}


@tool(args_schema=Plan)
def measure_resources(**kwargs):
    """查询模拟主机的 CPU、内存或磁盘使用率，比较各主机峰值、均值或超限点数。"""
    plan = Plan.model_validate(kwargs)
    rows, audit = read(plan)
    step = max(1, math.ceil(plan.hours*12 / 144))
    stats, series = [], []
    for host in HOSTS:
        points = [r for r in rows if r["host"] == host]
        if not points:
            continue
        peak = max(points, key=lambda r: r["value"])
        stats.append({"host": host, "peak": peak["value"], "at": peak["ts"],
                      "average": round(sum(r["value"] for r in points)/len(points), 2),
                      "breach": sum(r["value"] > plan.threshold for r in points)})
        buckets = [points[i:i+step] for i in range(0, len(points), step)]
        series.append({"host": host, "points": [[b[0]["ts"],max(p["value"] for p in b)] for b in buckets]})
    stats.sort(key=lambda r: -r[plan.order])
    return {"stats": stats, "series": series, "sample_count": len(rows), "bucket_minutes": step*5,
            "audit": audit, "start": audit["params"][0], "end": audit["params"][1]}


@tool(args_schema=Plan)
def inspect_windows(**kwargs):
    """对超过指定阈值的采样点按主机、连续五分钟间隔分组，保留连续三次及以上的窗口。"""
    plan = Plan.model_validate(kwargs)
    rows, audit = read(plan, True)
    groups = []
    for row in rows:
        time = datetime.fromisoformat(row["ts"])
        if not groups or groups[-1]["host"] != row["host"] or groups[-1]["until"] != row["ts"]:
            groups.append({"host": row["host"], "start": row["ts"], "peak": 0, "count": 0})
        group = groups[-1]
        group["peak"] = max(group["peak"], row["value"])
        group["count"] += 1
        group["until"] = stamp(time+timedelta(minutes=5))
    return {"windows": [g for g in groups if g["count"] >= 3], "audit": audit}
