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
