from contextlib import closing

import pytest

from app.repositories import memory
from app.services import bootstrap, evolink_search as search
from app.schemas import EvolinkCaseSearchRequest
from test_evolink_case_search import case


def test_warm_index_skips_payloads_but_detects_same_version_sql_changes(tmp_path, monkeypatch):
    repo = memory.InMemoryV2Repository(tmp_path / "cases.sqlite3")
    for module in (bootstrap, search):
        monkeypatch.setattr(module, "repository", repo)
    monkeypatch.setattr(search, "_index", None)
    repo.upsert_cases([case("a", "Coffee poster"), case("b", "Tea poster")])
    statements = []
    connect = memory.connect

    def traced(path):
        db = connect(path)
        db.set_trace_callback(statements.append)
        return db

    monkeypatch.setattr(memory, "connect", traced)
    first = search._current_index()
    cursor = first.search(EvolinkCaseSearchRequest(limit=1)).next_cursor
    assert cursor
    statements.clear()
    with closing(connect(repo.database_path)) as db:
        db.execute("UPDATE v2_records SET payload=payload WHERE namespace='providers'")
        db.commit()
        db.execute("DELETE FROM v2_records WHERE namespace='prompt_cases'")
        db.rollback()
        assert search._current_index() is first
        assert not any("SELECT PAYLOAD FROM V2_RECORDS WHERE NAMESPACE='PROMPT_CASES'" in
                       " ".join(q.upper().split()) for q in statements)
        # SQL from a different worker does not pass through our Python mapping.
        with db:
            db.execute("UPDATE v2_records SET payload=? WHERE namespace='prompt_cases' AND record_key='a'",
                       (case("a", "Cocoa poster").model_dump_json(),))
        second = search._current_index()
        assert second.cases["a"].case.title == "Cocoa poster"
        with pytest.raises(search.CaseSearchCursorError) as exc:
            second.search(EvolinkCaseSearchRequest(limit=1, cursor=cursor))
        assert exc.value.stale
        with db:
            db.execute("DELETE FROM v2_records WHERE namespace='prompt_cases' AND record_key='a'")
        assert set(search._current_index().cases) == {"b"}
        repo.upsert_cases([case("c", "New")])
        assert set(search._current_index().cases) == {"b", "c"}
        repo.upsert_cases([case("b", "Tea poster", active=False)])
        assert set(search._current_index().cases) == {"c"}


def test_static_summary_is_local_to_snapshot_and_never_owns_ranking(monkeypatch):
    calls = []
    original = search._case_summary

    def counted(item, **kwargs):
        calls.append(item.case_id)
        return original(item, **kwargs)

    monkeypatch.setattr(search, "_case_summary", counted)
    index = search.EvolinkCaseIndex([case("fixture", "Coffee poster")], "v1")
    exact = index.search(EvolinkCaseSearchRequest(query_text="Coffee poster")).cases[0]
    exact.profile_tags.append("caller edit")
    browse = index.search(EvolinkCaseSearchRequest()).cases[0]
    assert "caller edit" not in browse.profile_tags
    assert exact.why_selected != browse.why_selected
    assert calls == ["fixture"]
    updated = search.EvolinkCaseIndex([case("fixture", "Tea poster")], "v2")
    assert updated.search(EvolinkCaseSearchRequest()).cases[0].title == "Tea poster"
    assert calls == ["fixture", "fixture"]
