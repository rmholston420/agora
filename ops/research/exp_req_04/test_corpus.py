from exp_req_04.corpus import load_corpus, real_tasks, select_gold
from exp_req_04.phase15 import TASKS, validate_gold_ids


def test_corpus_has_477_passages():
    assert len(load_corpus()) == 477


def test_real_tasks_pass_validate_gold_ids():
    assert validate_gold_ids(real_tasks()) == []


def test_gold_ids_are_real_and_deterministic():
    first = real_tasks()
    second = real_tasks()
    assert first == second
    ids = {p.pid for p in load_corpus()}
    for task in first:
        if task.answerable:
            assert len(task.gold_passage_ids) == 2
            assert set(task.gold_passage_ids) <= ids
            assert all(not g.startswith("gold-") for g in task.gold_passage_ids)
        else:
            assert task.gold_passage_ids == ()


def test_placeholder_tasks_still_blocked():
    assert validate_gold_ids(TASKS)  # fixture state remains blocked


def test_select_gold_unknown_task_is_empty():
    assert select_gold("no-such-task", load_corpus()) == ()
