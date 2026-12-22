from resume_agent.workflow import semantic_review, analyze


def test_related_wording_does_not_create_a_skill():
    jd = "负责搜索服务的性能优化"
    resume = "优化了搜索服务的查询性能，缩短了响应时间。计划学习 Docker 部署。"
    state = {"jd":jd, "resume":resume, **analyze(jd,resume)}
    assert state["rows"] == [] and state["facts"] == []
    facts = semantic_review(state)["facts"]
    assert len(facts)==1 and facts[0]["candidate"] and not facts[0]["strong"]
    assert facts[0]["related"]==jd and "Docker" not in facts[0]["text"]
