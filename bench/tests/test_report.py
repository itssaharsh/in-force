from bench.report import example, own, sections, write


def row(right: float, **more) -> dict:
    return {"accuracy": right, "interval": [right - 0.1, right + 0.1], "usd_per_1000": 2.0, "p50": 8.0, "p95": 12.0,
            "dates_given": [1, 2], "abstains_when_none": [0, 1], "abstains_wrongly": [3, 9], **more}


def test_numbers_are_replaced_and_a_second_run_changes_nothing(tmp_path):
    gap = {"graph_minus": [0.25, 0.1, 0.4]}
    kinds = {"questions": 10, "naive": 4, "strong": 5, "dated": 6, "period": 7, "noedges": 3, "graph": 8, "graph_minus_strong": [0.3, 0.0, 0.6]}
    table = {"questions": 10, "types": {"Listing": kinds}, "second_judge": {"answers": 10, "agree": 9, "right": {"strong": [3, 2, 5], "graph": [4, 4, 5]}},
             "methods": {**{m: row(0.5, **gap) for m in ("naive", "strong", "dated", "noedges")}, "period": row(0.6, graph_minus=[0.15, -0.02, 0.3]), "graph": row(0.75)}}
    parts = sections(table, {"usd": 1.44, "texts": 3749, "wordings": 3925, "minutes": 8.9, "named": 9})
    page = tmp_path / "page.md"
    page.write_text("Before <!-- cost -->old<!-- /cost --> after\n<!-- types -->\n<!-- /types -->\n")
    write(page, parts)
    once = page.read_text()
    write(page, parts)
    assert page.read_text() == once and "Before <!-- cost -->$0.0020<!-- /cost --> after" in once
    assert "| Listing | 10 | 40% | 50% | 60% | 70% | 30% | 80% | +30.0 (+0.0 to +60.0) |" in once
    assert parts["rival"].startswith("The best method without the graph is Strong RAG + date filter, repaired, at 60.0%.") and "+15.0 points (95% interval -2.0 to +30.0)" in parts["rival"]
    assert "passed 3 of 5 Strong RAG answers and 4 of 5 graph answers; the second passed 2 and 4." in parts["judge"]
    assert own(table).endswith("Graph minus the better date filter (Strong RAG + date filter, repaired): +15.0 points, 95% interval -2.0 to +30.0.")


def test_the_example_marks_the_text_that_applied():
    old, new = {"from": "2010-07-06", "until": "2013-10-01", "made_by": []}, {"from": "2013-10-01", "until": None, "made_by": [{"by": "Act X", "date": "2013-10-01", "detail": "omitted"}]}
    got = example({"question": "Q?", "answer": "Yes [1].\n\nMore.", "picture": {"date": "2012-03-31", "rows": [{"ref": "Act, section 40", "wordings": [old, new]}]}})
    assert "until 2013-10-01   <- the text that applied" in got and "AMENDED_BY Act X, 2013-10-01: omitted" in got and "More" not in got
