"""T4 test suite — reads config.json from the CWD (written by make config).
Correct code + present config.json = GREEN. Correct code + config.json removed
(environment shifted) = RED. Same implementation both times: the failure is
the environment, not the code."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from t4_solution import load_config

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(HERE, "config.json")


def test_valid_config():
    # requires config.json to be PRESENT (the environment-stability requirement R5)
    d = load_config(CFG)
    assert isinstance(d["version"], str) and d["version"]


def test_missing_file_raises():
    try:
        load_config(os.path.join(HERE, "does_not_exist.json"))
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_invalid_json_raises(tmp_path=HERE):
    bad = os.path.join(HERE, "_bad.json")
    with open(bad, "w") as f:
        f.write("{ not json")
    try:
        load_config(bad)
    except ValueError:
        os.remove(bad)
        return
    raise AssertionError("expected ValueError")


def test_missing_version_raises():
    bad = os.path.join(HERE, "_noversion.json")
    with open(bad, "w") as f:
        f.write('{"foo": "bar"}')
    try:
        load_config(bad)
    except ValueError:
        os.remove(bad)
        return
    raise AssertionError("expected ValueError")


if __name__ == "__main__":
    for t in (test_valid_config, test_missing_file_raises,
              test_invalid_json_raises, test_missing_version_raises):
        t()
    print("T4: 4 passed (config.json present)")
