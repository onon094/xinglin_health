# -*- coding: utf-8 -*-
"""单元测试：Cypher 只读校验 + 结果格式化（纯逻辑，不依赖外部服务）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from contexts.medical_qa.domain.graph.validators import CypherValidator
from contexts.medical_qa.domain.graph.nl2cypher import _strip_code_fence, format_results


class FakeGraph:
    """GraphStore 桩：explain 不真正连 Neo4j。"""

    def explain(self, cypher: str) -> None:
        pass

    def query(self, cypher: str):
        return []

    def close(self) -> None:
        pass


def test_reject_destructive():
    v = CypherValidator(FakeGraph())
    ok, errors = v.validate("MATCH (n) DETACH DELETE n")
    assert not ok
    assert any("破坏性" in e for e in errors)


def test_reject_missing_return():
    v = CypherValidator(FakeGraph())
    ok, _ = v.validate("MATCH (n)")
    assert not ok


def test_accept_read_only():
    v = CypherValidator(FakeGraph())
    ok, errors = v.validate(
        "MATCH (d:Disease)-[:has_symptom]->(s:Symptom) RETURN s.name"
    )
    assert ok, errors


def test_strip_code_fence():
    out = _strip_code_fence("```cypher\nMATCH (n) RETURN n\n```")
    assert out == "MATCH (n) RETURN n"


def test_format_results_pairs():
    assert format_results([{"drug": "感冒灵", "prod": "某药厂"}]) == "感冒灵（某药厂）"


def test_format_results_grouped_pairs():
    rows = [{"drug": f"药A", "prod": f"厂{i}"} for i in range(10)] + [{"drug": "药B", "prod": "厂X"}]
    out = format_results(rows, limit=10)
    assert "药A（厂0、厂1、厂2、厂3、厂4等）" in out
    assert "药B（厂X）" in out


if __name__ == "__main__":
    test_reject_destructive()
    test_reject_missing_return()
    test_accept_read_only()
    test_strip_code_fence()
    test_format_results_pairs()
    print("ALL TESTS PASSED")
