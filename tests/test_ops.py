import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app import app
from ops_agent.tools import connect, generate, Plan, statement

api = TestClient(app)


def ask(q, previous=None):
    response = api.post("/ops/ask", json={"question":q, "previous":previous})
    assert response.status_code == 200
    return response.json()


def test_synthetic_and_spike():
    rows = list(generate())
    assert len(rows) == 6048 and len(set((r[0],r[1]) for r in rows)) == 6048
    result = ask("最近 24 小时哪台主机 CPU 峰值最高？")
    assert result["data"]["sample_count"] == 864 and len(result["audit"])==2
    assert result["data"]["stats"][0]["peak"] == 96.4
    assert result["windows"] == [{"host":"api-01","count":8,"start":"2026-10-07 14:10",
                                  "until":"2026-10-07 14:50","peak":96.4}]
    assert result["data"]["stats"][1]["breach"] == 1


def test_followup_and_new_turn():
    result = ask("最近 7 天 CPU 峰值")
    assert result["data"]["sample_count"] == 6048
    only = ask("只看 api-01 呢？", result["plan"])
    assert only["plan"]["hours"] == 168 and only["data"]["sample_count"] == 2016
    assert len(only["windows"]) == 2
    other = ask("内存超过 85% 的主机有哪些？", only["plan"])
    assert other["plan"]["hours"] == 24 and other["plan"]["host"] == "all"
    assert other["windows"][0]["host"] == "db-03" and other["windows"][0]["count"]==5


def test_dry_route_average_and_readonly():
    result = ask("最近 7 天磁盘平均使用率")
    assert result["plan"]["order"]=="average" and result["windows"]==[]
    assert len(result["audit"])==1 and result["data"]["stats"][0]["host"]=="db-03"
    sql, parameters = statement(Plan(metric="cpu",host="api-01"))
    assert "api-01" not in sql and parameters[-1]=="api-01"
    with closing(connect()) as db:
        assert db.execute("PRAGMA query_only").fetchone()[0] == 1
        with pytest.raises(sqlite3.OperationalError):
            db.execute("DELETE FROM samples")


@pytest.mark.parametrize("q",["删除 CPU 记录","未来内存使用率","最近 8 天 CPU","CPU 和内存","磁盘超过 150%",
                              "CPU 最低值","web-99 的 CPU","今天天气","select * from samples","CPU 最近 3 分钟",
                              "CPU < 50%","CPU 不高于 50%","CPU 90%以上","CPU 超过 75% 和 80%","10月7日 CPU"])
def test_reject(q):
    result = ask(q)
    assert result.get("error") and "audit" not in result


def test_strict_threshold():
    result=ask("web-02 的 CPU 超过 90% 吗？")
    assert result["data"]["stats"][0]["peak"]==90 and result["data"]["stats"][0]["breach"]==0
    assert len(result["audit"]) == 1


def test_all_hosts_above_threshold():
    result=ask("最近 12h内 CPU 超过 85% 的主机有哪些？")
    assert result["plan"]["hours"] == 12
    assert "api-01" in result["answer"] and "web-02" not in result["answer"]
    full_day=ask("CPU 超过 85% 的主机有哪些？")
    assert "api-01（8 次）" in full_day["answer"] and "web-02（1 次）" in full_day["answer"]
