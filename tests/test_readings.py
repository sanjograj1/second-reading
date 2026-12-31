import pytest

from second_reading.readings import Interpretation, Reading, Term, resolve, same
from second_reading.warehouse import BadQuery, Table


def term(name, **readings):
    return Term(name=name, readings=[Reading(label=k, meaning=k, sql=v) for k, v in readings.items()])


def ask(warehouse, query, *terms, settled=None):
    return resolve(warehouse, Interpretation(query=query, terms=list(terms), cannot_answer=""), settled or {}, 0.005)


def table(*rows):
    return Table(tuple("abc"[:len(rows[0])]), rows)


def test_same_ignores_row_order_and_rounding():
    assert same(table(("West", 100.0), ("East", 50)), table(("East", 50.1), ("West", 100)), 0.005)
    assert not same(table(("West", 100)), table(("East", 100)), 0.005)
    assert not same(table((100,)), table((101,)), 0.005)
    assert not same(table((None,)), table((0,)), 0.005)


def test_no_question_when_the_answer_is_the_same(warehouse):
    o = ask(warehouse, "SELECT 1 FROM thing", term("thing", a="SELECT 1 AS n", b="SELECT 2 AS n"))
    assert o.ask is None and o.answer.rows == ((1,),) and [t.name for t in o.harmless] == ["thing"]


def test_asks_only_about_the_term_that_matters(warehouse):
    o = ask(warehouse, "SELECT big.n * 100 + small.n * 0.001 AS n FROM big, small",
            term("small", a="SELECT 1 AS n", b="SELECT 2 AS n"), term("big", a="SELECT 1 AS n", b="SELECT 2 AS n"))
    assert o.ask.name == "big"
    assert [len(p.results) for p in o.options] == [1, 1]


def test_an_answer_can_settle_the_next_question(warehouse):
    size = term("size", none="SELECT 0 AS n", some="SELECT 5 AS n")
    price = term("price", low="SELECT 1 AS n", high="SELECT 2 AS n")
    query = "SELECT size.n * price.n AS n FROM size, price"
    assert ask(warehouse, query, size, price).ask.name == "size"
    assert ask(warehouse, query, size, price, settled={"size": size.readings[0]}).answer.rows == ((0,),)
    assert ask(warehouse, query, size, price, settled={"size": size.readings[1]}).ask.name == "price"


def test_broken_readings_are_reported_not_hidden(warehouse):
    o = ask(warehouse, "SELECT n FROM thing", term("thing", good="SELECT 1 AS n", bad="SELECT x FROM missing", odd="SELECT 1 AS m"))
    assert o.answer.rows == ((1,),) and o.skipped == ("bad", "odd")
    with pytest.raises(BadQuery):
        ask(warehouse, "SELECT n FROM thing", term("thing", bad="SELECT x FROM missing"))


@pytest.mark.parametrize("sql", [
    "DELETE FROM customers", "DROP TABLE customers", "PRAGMA table_info(customers)", "ATTACH 'x.db' AS x", "SELECT 1; SELECT 2",
    "SELECT load_extension('x')", "SELECT * FROM payments",
    "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n) SELECT COUNT(*) FROM n"])
def test_unsafe_or_huge_queries_are_refused(warehouse, sql):
    with pytest.raises(BadQuery):
        warehouse.run(sql)


def test_slow_queries_are_stopped(warehouse, monkeypatch):
    monkeypatch.setattr("second_reading.warehouse.MAX_SECONDS", 0.05)
    with pytest.raises(BadQuery, match="interrupted"):
        warehouse.run("SELECT COUNT(*) FROM payments a, payments b, payments c")
