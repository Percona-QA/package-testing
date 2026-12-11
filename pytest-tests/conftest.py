#!/usr/bin/env python3
"""Shared pytest fixtures for the package-testing suites.

These tests are the pytest port of the old ``bats/`` tests. They run locally on
the target host (where the Percona packages are installed) and drive the system
through plain ``subprocess`` calls (see :mod:`common`), mirroring the way the
original bats ``run`` helper worked.
"""
import os

import pytest

from common import detect_connection, detect_mongo_version, detect_mysql_version, is_rhel10 as _is_rhel10
from versions import spec as _spec


def pytest_addoption(parser):
    """CLI options that replace the positional args of version_check.sh.

    Old:  ./version_check.sh ps84 pro
    New:  pytest --product ps84 --pro
    """
    parser.addoption("--product", action="store", default=os.getenv("PRODUCT"),
                     help="product under test, e.g. ps84, pxc97, pxb80, pt")
    parser.addoption("--pro", action="store_true", default=False,
                     help="the installed build is a Pro build")
    # Replaces the old `ps57_tokudb=no` environment flag used by the major-upgrade
    # playbooks, where PS 5.7 is installed without TokuDB (e.g. before upgrading to
    # 8.0, which has no TokuDB). Drops the tokudb package/version checks.
    parser.addoption("--no-tokudb", action="store_true",
                     default=os.getenv("ps57_tokudb", "") == "no",
                     help="the installed build has no TokuDB (skip tokudb checks)")


def pytest_collection_modifyitems(config, items):
    """Keep only the tests for the product's family, so output is scoped.

    Without this, ``--product ps84`` collects all ~70 tests and skips the ~60
    that belong to other product families, burying the few that matter. Here we
    deselect the other families outright (tests are named ``test_<family>_*``).
    Within-family skips (tokudb, pro, mysql-shell) are kept — those are
    informative.
    """
    product = config.getoption("--product")
    if not product:
        return
    try:
        family = _spec(product)["family"]
    except Exception:
        return
    prefix = "test_{}_".format(family)
    selected, deselected = [], []
    for item in items:
        (selected if item.name.startswith(prefix) else deselected).append(item)
    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = selected


@pytest.fixture(scope="session")
def product(request):
    value = request.config.getoption("--product")
    if not value:
        pytest.skip("no --product given")
    return value


@pytest.fixture(scope="session")
def spec(request, product):
    """Resolved version/revision/... for the product under test."""
    return _spec(product, pro=request.config.getoption("--pro"))


@pytest.fixture(scope="session")
def no_tokudb(request):
    """True when the build under test has no TokuDB (``--no-tokudb``)."""
    return request.config.getoption("--no-tokudb")


@pytest.fixture(scope="session")
def mysql_version():
    return detect_mysql_version()


@pytest.fixture(scope="session")
def mongo_version():
    return detect_mongo_version()


@pytest.fixture(scope="session")
def connection():
    return detect_connection()


@pytest.fixture(scope="session")
def ps_admin_bin():
    return os.getenv("PS_ADMIN_BIN", "/usr/bin/ps-admin")


@pytest.fixture(scope="session")
def ps_tokudb_admin_bin():
    return os.getenv("PS_TOKUDB_ADMIN_BIN", "/usr/bin/ps_tokudb_admin")


@pytest.fixture(scope="session")
def is_rhel10():
    return _is_rhel10()
