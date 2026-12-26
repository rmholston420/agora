"""EXP REQ 16 — per-repo test-environment installer + validator.

The live runner's pytest-direct path needs a Python with the repo's
dependencies installed. This module builds it once per seed and
proves it before any Hermes call is spent:

  setup_env(seed_dir, ...)      create <seed_dir>/.venv with the base
                                Python, upgrade pip, editable-install
                                the repo, install test deps.
  validate_env(seed_dir, inst)  run FAIL_TO_PASS + PASS_TO_PASS at
                                base_commit (before Hermes edits or
                                the test patch is applied). A valid
                                environment must show ALL PASS_TO_PASS
                                passing and ALL FAIL_TO_PASS failing —
                                that is exactly the SWE-bench oracle
                                invariant. Anything else means the
                                environment, not the agent, is wrong,
                                and the fire must not proceed.

Fail-closed throughout: any nonzero step raises EnvError (infra).
The first live smoke is pallets/flask-5014 (v2.3, 2023, pure Python,
5 runtime deps) on Python 3.12 — the default `python` below.
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

from exp_req_16_hermes_driver import run_tests_pytest_direct_with_presence
from exp_req_16_instance_adapter import Instance

Runner = Callable[..., "subprocess.CompletedProcess"]


class EnvError(RuntimeError):
    """Environment setup or validation failed (infra)."""
    __test__ = False  # not a pytest test class


def venv_python(seed_dir: str | Path) -> Path:
    return Path(seed_dir) / ".venv" / "bin" / "python"


def _default_runner(argv: list[str], *, cwd: str, timeout_s: int, env=None):
    import os
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True,
                          timeout=timeout_s,
                          env={**os.environ, **env} if env else None)


def _step(runner: Runner, argv: list[str], cwd: str, timeout_s: int,
          what: str, env: dict | None = None) -> None:
    try:
        proc = runner(argv, cwd=cwd, timeout_s=timeout_s,
                      **({"env": env} if env else {}))
    except subprocess.TimeoutExpired as exc:
        raise EnvError(f"{what} timed out after {timeout_s}s") from exc
    except OSError as exc:
        raise EnvError(f"{what} spawn failed: {exc}") from exc
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "")[-600:]
        raise EnvError(f"{what} exited {proc.returncode}: {tail}")


# Era presets for the first live smokes. An unpinned `pip install -e .`
# resolves TODAY's dependency majors, which break era-pinned code
# (Flask 2.3 + Werkzeug 3.x errors at fixture setup). `python` is the
# interpreter the instance's era supports; `pins` constrain the
# editable install's deps. Unknown instances get the bare default
# (python3.12, no pins) and validate_env is the gate that decides.
_UV_PY310 = (Path.home() / ".local/share/uv/python"
             / "cpython-3.10.20-linux-x86_64-gnu" / "bin" / "python3.10")

_UV_PY311 = (Path.home() / ".local/share/uv/python"
             / "cpython-3.11.15-linux-x86_64-gnu" / "bin" / "python3.11")

_UV_PY39 = (Path.home() / ".local/share/uv/python"
            / "cpython-3.9.25-linux-x86_64-gnu/bin/python3.9")
# Shared by the sphinx presets below: Jinja2 3.1 removed
# contextfunction/environmentfilter; docutils 0.17 breaks the era
# code; 2023 sphinxcontrib releases gate on Sphinx >= 5.0, and
# alabaster 0.7.13+ gates on Sphinx >= 3.4 — pin the 2020-era set.
_SPHINX_PINS = ("Jinja2>=2.11,<3.1", "docutils>=0.12,<0.17",
                "MarkupSafe<2.1", "alabaster==0.7.12",
                "sphinxcontrib-applehelp==1.0.2",
                "sphinxcontrib-devhelp==1.0.2",
                "sphinxcontrib-htmlhelp==1.0.3",
                "sphinxcontrib-jsmath==1.0.1",
                "sphinxcontrib-qthelp==1.0.3",
                "sphinxcontrib-serializinghtml==1.1.4")

ENV_PRESETS: dict[str, dict] = {
    "pallets__flask-5014": {
        "python": str(_UV_PY311),
        "pins": ("Werkzeug>=2.3.3,<3.0", "Jinja2>=3.1.2,<4.0",
                 "itsdangerous>=2.1.2,<3.0", "click>=8.1.3,<9.0",
                 "blinker>=1.6.2,<2.0", "MarkupSafe>=2.1.1,<3.0"),
    },
    "pytest-dev__pytest-7324": {
        # pytest 5.4: assertion-rewriter AST breaks on Python 3.10+;
        # `--no-header` is a pytest >= 7 flag.
        "python": str(_UV_PY39),
        "test_deps": (),
        "pytest_flags": (),
    },
    "sphinx-doc__sphinx-8593": {
        # Sphinx 3.5 era (2021).
        "python": str(_UV_PY39),
        "pins": ("Jinja2>=2.11,<3.1", "docutils>=0.12,<0.17",
                 "MarkupSafe<2.1",
                 "sphinxcontrib-applehelp==1.0.2",
                 "sphinxcontrib-devhelp==1.0.2",
                 "sphinxcontrib-htmlhelp==1.0.3",
                 "sphinxcontrib-jsmath==1.0.1",
                 "sphinxcontrib-qthelp==1.0.3",
                 "sphinxcontrib-serializinghtml==1.1.4"),
        "test_deps": ("pytest>=7,<9",),
    },
    "sphinx-doc__sphinx-7590": {
        # Sphinx 3.1 era (2020-05). Adds alabaster==0.7.12: newer
        # 0.7.x gates on Sphinx >= 3.4.
        "python": str(_UV_PY39),
        "pins": _SPHINX_PINS,
        "test_deps": ("pytest>=7,<9",),
    },
    "sphinx-doc__sphinx-9367": {
        # Sphinx 4.1 era (2021-06); same pin set validates as-is.
        "python": str(_UV_PY39),
        "pins": _SPHINX_PINS,
        "test_deps": ("pytest>=7,<9",),
    },
    "pylint-dev__pylint-8898": {
        # Pylint 3.0 dev era (2023-07). pyproject caps astroid
        # (<=3.1.0-dev0), so no extra pins needed; Python 3.10.
        "python": str(_UV_PY310),
        "pins": (),
        "test_deps": ("pytest>=7,<9",),
    },
    "pylint-dev__pylint-7080": {
        # 2022-06; setup.cfg caps astroid (<=2.12.0-dev0).
        "python": str(_UV_PY310),
        "pins": (),
        "test_deps": ("pytest>=7,<9",),
    },
    "pylint-dev__pylint-6528": {
        # 2022-05; same shape as 7080.
        "python": str(_UV_PY310),
        "pins": (),
        "test_deps": ("pytest>=7,<9",),
    },
    "pylint-dev__pylint-4551": {
        # 2021-06; 10 F2P / 0 P2P — oracle is F2P-only by dataset.
        "python": str(_UV_PY310),
        "pins": (),
        "test_deps": ("pytest>=7,<9",),
    },
    "pydata__xarray-3151": {
        # 2019-07; pandas 1.1 / numpy 1.19 pins validate.
        "python": str(_UV_PY39),
        "pins": ("numpy>=1.19,<1.20", "pandas>=1.1,<1.2"),
        "test_deps": ("pytest>=7,<9",),
    },
    "pydata__xarray-4629": {
        # 2020-12; same numpy/pandas era as 3151.
        "python": str(_UV_PY39),
        "pins": ("numpy>=1.19,<1.20", "pandas>=1.1,<1.2"),
        "test_deps": ("pytest>=7,<9",),
    },
    "pydata__xarray-6599": {
        # 2022-05; numpy 1.23 / pandas 1.4 era. dask is an
        # optional dep whose parametrizations are in PASS_TO_PASS.
        "python": str(_UV_PY39),
        "pins": ("numpy>=1.23,<1.24", "pandas>=1.4,<1.5",
                 "dask>=2022.5,<2023.1"),
        "test_deps": ("pytest>=7,<9",),
    },
    "pydata__xarray-7233": {
        # 2022-10; numpy 1.23 / pandas 1.4 era, plus dask and
        # cftime (both optional deps with P2P parametrizations).
        "python": str(_UV_PY39),
        "pins": ("numpy>=1.23,<1.24", "pandas>=1.4,<1.5",
                 "dask>=2022.9,<2023.1", "cftime<2"),
        "test_deps": ("pytest>=7,<9",),
    },
    "mwaskom__seaborn-3069": {
        # 2022-10; matplotlib 3.6 / numpy 1.23 / pandas 1.4 era.
        # scipy + statsmodels are optional [stats] deps needed by
        # the P2P suite.
        "python": str(_UV_PY39),
        "pins": ("numpy>=1.23,<1.24", "pandas>=1.4,<1.5",
                 "matplotlib>=3.6,<3.7", "scipy>=1.9,<1.11",
                 "statsmodels>=0.13,<0.14"),
        "test_deps": ("pytest>=7,<9",),
    },
    "mwaskom__seaborn-3187": {
        # 2022-12; same pin set as 3069 validates as-is.
        "python": str(_UV_PY39),
        "pins": ("numpy>=1.23,<1.24", "pandas>=1.4,<1.5",
                 "matplotlib>=3.6,<3.7", "scipy>=1.9,<1.11",
                 "statsmodels>=0.13,<0.14"),
        "test_deps": ("pytest>=7,<9",),
    },
    "pytest-dev__pytest-5787": {
        # 2019-08; the repo is pytest itself — editable install is
        # the test runner. Same shape as pytest-7324.
        "python": str(_UV_PY39),
        "test_deps": (),
        "pytest_flags": (),
    },
    "pytest-dev__pytest-7490": {
        # 2020-07; same shape as pytest-5787.
        "python": str(_UV_PY39),
        "test_deps": (),
        "pytest_flags": (),
    },
    "psf__requests-1142": {
        # 2013-01; vendored urllib3, no external deps.
        "python": str(_UV_PY39),
        "pins": (),
        "test_deps": ("pytest>=7,<9",),
    },
    "psf__requests-1724": {
        # 2013-11; live-httpbin tests need the bundled CA bundle
        # refreshed from the host trust store (2013 roots rotated).
        "python": str(_UV_PY39),
        "pins": (),
        "test_deps": ("pytest>=7,<9",),
        "refresh_ca_bundle": True,
    },
    "psf__requests-1766": {
        # 2013-11-27; same shape as 1724.
        "python": str(_UV_PY39),
        "pins": (),
        "test_deps": ("pytest>=7,<9",),
        "refresh_ca_bundle": True,
    },
    "astropy__astropy-8707": {
        # 2019-07, astropy 3.2 era. Bundled astropy_helpers needs
        # jinja2/numpy/Cython at build time and setuptools<81
        # (pkg_resources); GCC 15 needs gnu99 + demoted pointer
        # warnings for era C (cfitsio uses `nullptr` as an id).
        "python": str(_UV_PY39),
        "build_deps": ("setuptools<81", "wheel", "jinja2<3.1",
                       "numpy>=1.19,<1.20", "Cython>=0.29,<0.30"),
        "build_env": {"CFLAGS": "-std=gnu99 "
                                "-Wno-error=incompatible-pointer-types "
                                "-Wno-error=implicit-function-declaration"},
        "pins": ("numpy>=1.19,<1.20",),
        "test_deps": ("pytest>=7,<9",),
    },
    "astropy__astropy-14365": {
        # 2023-04, astropy 5.3 era. setuptools==69.5.1 restores
        # setuptools.dep_util (removed >=80); same CFLAGS as 8707.
        "python": str(_UV_PY311),
        "build_deps": ("setuptools==69.5.1", "wheel", "setuptools_scm>=6.2",
                       "cython==0.29.30", "oldest-supported-numpy",
                       "extension-helpers", "numpy>=1.23,<1.24"),
        "build_env": {"CFLAGS": "-std=gnu99 "
                                "-Wno-error=incompatible-pointer-types "
                                "-Wno-error=implicit-function-declaration"},
        "pins": ("numpy>=1.23,<1.24",),
        "test_deps": ("pytest>=7,<9",),
    },
    "astropy__astropy-14598": {
        # 2023-04-19; same shape as 14365.
        "python": str(_UV_PY311),
        "build_deps": ("setuptools==69.5.1", "wheel", "setuptools_scm>=6.2",
                       "cython==0.29.30", "oldest-supported-numpy",
                       "extension-helpers", "numpy>=1.23,<1.24"),
        "build_env": {"CFLAGS": "-std=gnu99 "
                                "-Wno-error=incompatible-pointer-types "
                                "-Wno-error=implicit-function-declaration"},
        "pins": ("numpy>=1.23,<1.24",),
        "test_deps": ("pytest>=7,<9",),
    },
    "astropy__astropy-13977": {
        # 2022-12; same shape as 14365.
        "python": str(_UV_PY311),
        "build_deps": ("setuptools==69.5.1", "wheel", "setuptools_scm>=6.2",
                       "cython==0.29.30", "oldest-supported-numpy",
                       "extension-helpers", "numpy>=1.23,<1.24"),
        "build_env": {"CFLAGS": "-std=gnu99 "
                                "-Wno-error=incompatible-pointer-types "
                                "-Wno-error=implicit-function-declaration"},
        "pins": ("numpy>=1.23,<1.24",),
        "test_deps": ("pytest>=7,<9",),
    },
    "scikit-learn__scikit-learn-25931": {
        # 2023-03, sklearn 1.3 era. Declared build-system; same
        # setuptools==69.5.1 + CFLAGS shape as astropy-14365.
        "python": str(_UV_PY311),
        "build_deps": ("setuptools==69.5.1", "wheel", "cython>=0.29.33,<0.30",
                       "oldest-supported-numpy", "numpy>=1.23,<1.24",
                       "scipy>=1.10,<1.11"),
        "build_env": {"CFLAGS": "-std=gnu99 "
                                "-Wno-error=incompatible-pointer-types "
                                "-Wno-error=implicit-function-declaration"},
        "pins": ("numpy>=1.23,<1.24", "scipy>=1.10,<1.11"),
        "test_deps": ("pytest>=7,<9",),
    },
    "scikit-learn__scikit-learn-15100": {
        # 2019-09, sklearn 0.21 era. numpy 1.17 has no py3.9
        # wheels, so numpy 1.19 / scipy 1.5 (nearest py3.9-wheel
        # era); pytest 5 because pytest 8 removed warns(None).
        "python": str(_UV_PY39),
        "build_deps": ("setuptools==69.5.1", "wheel", "cython>=0.29,<0.30",
                       "numpy>=1.19,<1.20", "scipy>=1.5,<1.6"),
        "build_env": {"CFLAGS": "-std=gnu99 "
                                "-Wno-error=incompatible-pointer-types "
                                "-Wno-error=implicit-function-declaration"},
        "pins": ("numpy>=1.19,<1.20", "scipy>=1.5,<1.6"),
        "test_deps": ("pytest>=5,<6",),
    },
    "scikit-learn__scikit-learn-10297": {
        # 2018-02; same shape as 15100.
        "python": str(_UV_PY39),
        "build_deps": ("setuptools==69.5.1", "wheel", "cython>=0.29,<0.30",
                       "numpy>=1.19,<1.20", "scipy>=1.5,<1.6"),
        "build_env": {"CFLAGS": "-std=gnu99 "
                                "-Wno-error=incompatible-pointer-types "
                                "-Wno-error=implicit-function-declaration"},
        "pins": ("numpy>=1.19,<1.20", "scipy>=1.5,<1.6"),
        "test_deps": ("pytest>=5,<6",),
    },
    "matplotlib__matplotlib-25287": {
        # 2023-02, matplotlib 3.7 era. Declared build-system
        # (pybind11); same setuptools==69.5.1 + CFLAGS shape as
        # astropy-14365.
        "python": str(_UV_PY311),
        "build_deps": ("setuptools==69.5.1", "wheel", "certifi>=2020.06.20",
                       "oldest-supported-numpy", "pybind11>=2.6",
                       "setuptools_scm>=7", "numpy>=1.23,<1.24"),
        "build_env": {"CFLAGS": "-std=gnu99 "
                                "-Wno-error=incompatible-pointer-types "
                                "-Wno-error=implicit-function-declaration"},
        "pins": ("numpy>=1.23,<1.24",),
        "test_deps": ("pytest>=7,<9",),
    },
    "sympy__sympy-19040": {
        # 2020-03; pure Python. mpmath era pin <1.3 (1.3+ postdates
        # this base). Dataset records bare test names, resolved by
        # the driver's repo-wide -k suffix path.
        "python": str(_UV_PY39),
        "pins": ("mpmath>=0.19,<1.3",),
        "test_deps": ("pytest>=7,<9",),
    },
}


def env_preset_for(instance_id: str) -> dict:
    return ENV_PRESETS.get(instance_id, {})


def setup_env(seed_dir: str | Path, *, python: str = "python3.12",
              test_deps: tuple[str, ...] = ("pytest>=7,<9",),
              pins: tuple[str, ...] = (),
              build_deps: tuple[str, ...] = (),
              build_env: dict | None = None,
              refresh_ca_bundle: bool = False,
              runner: Runner | None = None, timeout_s: int = 1200) -> Path:
    """Create <seed_dir>/.venv and install the repo + test deps.

    Returns the venv interpreter path. Re-runs are idempotent-ish:
    `python -m venv` on an existing venv is a no-op-ish refresh and
    pip installs are convergent; a dirty/corrupt venv should be
    removed by the caller before re-running.

    `pins` are era constraints installed AFTER the editable install
    (e.g. Flask 2.3 needs `Werkzeug<3.0`; an unpinned editable
    install pulls Werkzeug 3.x and the suite errors at fixture
    setup). The editable install's own unpinned deps resolve first,
    then pins downgrade/constrain them.
    """
    runner = runner or _default_runner
    seed = Path(seed_dir)
    if not (seed / "setup.py").is_file() and not (seed / "pyproject.toml").is_file():
        raise EnvError(f"{seed} has no setup.py/pyproject.toml — not a "
                       "materialized repo seed")
    _step(runner, [python, "-m", "venv", str(seed / ".venv")], cwd=str(seed),
          timeout_s=timeout_s, what="venv creation")
    vp = str(venv_python(seed))
    _step(runner, [vp, "-m", "pip", "install", "--upgrade", "pip"],
          cwd=str(seed), timeout_s=timeout_s, what="pip upgrade")
    if build_deps:
        # Era repos whose build needs deps pip's isolated build env
        # no longer provides (setuptools >= 82 dropped pkg_resources;
        # bundled astropy_helpers needs jinja2 + numpy at build time).
        # Pre-install them and build without isolation.
        _step(runner, [vp, "-m", "pip", "install", *build_deps],
              cwd=str(seed), timeout_s=timeout_s, what="build deps install")
        _step(runner, [vp, "-m", "pip", "install", "--no-build-isolation",
                       "-e", "."],
              cwd=str(seed), timeout_s=timeout_s, what="editable install",
              env=build_env)
    else:
        _step(runner, [vp, "-m", "pip", "install", "-e", "."],
              cwd=str(seed), timeout_s=timeout_s, what="editable install",
              env=build_env)
    if pins:
        _step(runner, [vp, "-m", "pip", "install", *pins],
              cwd=str(seed), timeout_s=timeout_s, what="era pins install")
    if test_deps:
        _step(runner, [vp, "-m", "pip", "install", *test_deps],
              cwd=str(seed), timeout_s=timeout_s, what="test deps install")
    if refresh_ca_bundle:
        # Era repos (requests 2013-14) ship a bundled cacert.pem
        # whose root CAs have rotated out; their live-httpbin tests
        # then fail CERTIFICATE_VERIFY_FAILED regardless of pins.
        # Refresh the data bundle from the host trust store — no
        # code change, only a stale CA file replaced.
        bundle = Path("/etc/ssl/certs/ca-certificates.crt")
        target = seed / "requests" / "cacert.pem"
        if target.exists() and bundle.exists():
            import shutil
            shutil.copyfile(bundle, target)
    return venv_python(seed)


def validate_env(seed_dir: str | Path, instance: Instance, *,
                 runner: Runner | None = None,
                 timeout_s: int = 1800,
                 pytest_flags: tuple[str, ...] | None = None) -> dict:
    """Check the base_commit oracle invariant in the seed's venv.

    Returns a report dict; `valid` is True only when every
    PASS_TO_PASS test passes and every FAIL_TO_PASS test fails.
    Raises EnvError (infra) if the venv is missing or pytest cannot
    run at all. `pytest_flags` defaults to the instance's env
    preset (era-dependent; `--no-header` is pytest >= 7 only).
    """
    vp = venv_python(seed_dir)
    if not vp.is_file():
        raise EnvError(f"no venv interpreter at {vp}; run setup_env first")
    # Run the two sets separately: FAIL_TO_PASS tests are often ADDED
    # by the test patch, so they do not exist at base_commit and a
    # combined run aborts collection on the missing node, poisoning
    # the PASS_TO_PASS results too. At base_commit a F2P test is
    # valid if it fails OR is absent (not collected); only an
    # unexpectedly PASSING F2P test indicts the environment.
    if pytest_flags is None:
        pytest_flags = env_preset_for(instance.instance_id).get(
            "pytest_flags", ("--no-header",))
    from dataclasses import replace
    p2p, p2p_present = run_tests_pytest_direct_with_presence(
        str(seed_dir), replace(instance, fail_to_pass=()), runner=runner,
        timeout_s=timeout_s, python=str(vp), pytest_flags=pytest_flags) if instance.pass_to_pass else ({}, set())
    if p2p and len([v for v in p2p.values() if not v]) == 1:
        # Exactly one P2P miss: re-run once. A live-network flake
        # (era requests hit httpbin.org) can fail a single P2P test
        # once and pass on retry; a genuine env failure reproduces.
        # Two or more misses are never retried (requests-2317's two
        # live-service misses stay invalid by design).
        p2p_retry, _ = run_tests_pytest_direct_with_presence(
            str(seed_dir), replace(instance, fail_to_pass=()), runner=runner,
            timeout_s=timeout_s, python=str(vp), pytest_flags=pytest_flags)
        p2p = p2p_retry
    f2p, _f2p_present = run_tests_pytest_direct_with_presence(
        str(seed_dir), replace(instance, pass_to_pass=()), runner=runner,
        timeout_s=timeout_s, python=str(vp), pytest_flags=pytest_flags) if instance.fail_to_pass else ({}, set())
    outcomes = {**f2p, **p2p}
    # A base-passing F2P test indicts the environment ONLY when the
    # test patch does not touch its file. Extension-style patches
    # (e.g. sphinx-8593) only *extend* an existing test's expected
    # output, so the old version legitimately passes at base_commit
    # and only fails once the test patch is applied. New tests (file
    # untouched by the patch, or absent at base) must fail/absent.
    import re as _re
    touched = {m.group(1) for m in
               _re.finditer(r"^diff --git a/(\S+)", instance.test_patch or "",
                            _re.MULTILINE)}
    f2p_bad = [t for t in instance.fail_to_pass
               if outcomes.get(t) and t.split("::", 1)[0] not in touched]
    # A failing P2P test indicts the environment only when it was
    # actually collected at base_commit. Tests the test patch ADDS
    # (e.g. pylint-8898's test_csv_regex_comma_in_quantifier) are
    # absent at base and judged only after the patch lands; an
    # absent test whose file the patch does not touch is a real
    # env/collection failure.
    p2p_bad = [t for t in instance.pass_to_pass
               if not outcomes.get(t) and (t in p2p_present
                                            or t.split("::", 1)[0] not in touched)]
    p2p_added = [t for t in instance.pass_to_pass
                 if not outcomes.get(t) and t not in p2p_bad]
    return {
        "instance_id": instance.instance_id,
        "python": str(vp),
        "valid": not f2p_bad and not p2p_bad,
        "fail_to_pass_failed": len(instance.fail_to_pass) - len(f2p_bad),
        "fail_to_pass_total": len(instance.fail_to_pass),
        "fail_to_pass_unexpectedly_passing": f2p_bad,
        "pass_to_pass_passing": len(instance.pass_to_pass) - len(p2p_bad),
        "pass_to_pass_total": len(instance.pass_to_pass),
        "pass_to_pass_failing": p2p_bad,
        "pass_to_pass_added_by_test_patch": p2p_added,
    }
