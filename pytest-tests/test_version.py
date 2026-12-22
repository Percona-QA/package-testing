#!/usr/bin/env python3
"""Pytest port of ``version_check.sh``.

Each invocation targets ONE product, exactly like the old script::

    pytest test_version.py --product ps84
    pytest test_version.py --product ps84 --pro
    pytest test_version.py --product pxc97
    pytest test_version.py --product pt

Tests for families other than the one under test skip themselves, so output is
scoped to the product you asked for. The per-product value lookup that used to
be a 150-line if/elif now lives in versions.py; what remains here is just the
checks, written once per family.
"""
import os
import re

import pytest

import versions as _versions
from common import detect_os_release, sh, sql_result
from versions import spec as _spec


def _require(spec, family):
    if spec["family"] != family:
        pytest.skip("--product is {}, not a {} product".format(spec["product"], family))


# --- value-on-pass ids -----------------------------------------------------
# The PS version checks below are parametrized via pytest_generate_tests so the
# EXPECTED value lands in the node id and shows on PASSED lines too, e.g.
#   test_ps_reported_version[@@INNODB_VERSION == 8.0.46-39] PASSED
#   test_ps_version_comment[rev 2b7bcb71 / rel 39]          PASSED
# mirroring the per-package visibility in test_package.py.
_PS_VERSION_VARS = ["@@INNODB_VERSION", "@@VERSION"]


def _ps_spec_or_none(config):
    """Resolve the ps spec at collection time, or None for other families."""
    try:
        spec = _spec(config.getoption("--product"), pro=config.getoption("--pro"))
    except Exception:
        return None
    return spec if spec["family"] == "ps" else None


def pytest_generate_tests(metafunc):
    spec = None
    if {"ps_var", "ps_comment"} & set(metafunc.fixturenames):
        spec = _ps_spec_or_none(metafunc.config)

    if "ps_var" in metafunc.fixturenames:
        if spec:
            ids = ["{} == {}".format(v, spec["version"]) for v in _PS_VERSION_VARS]
        else:
            ids = list(_PS_VERSION_VARS)
        metafunc.parametrize("ps_var", _PS_VERSION_VARS, ids=ids)

    if "ps_comment" in metafunc.fixturenames:
        if spec:
            ids = ["rev {} / rel {}".format(spec["revision"], spec["release"])]
        else:
            ids = ["version_comment"]
        # single node; the id just carries the expected revision/release so it
        # is visible on PASS.
        metafunc.parametrize("ps_comment", [None], ids=ids)


# ===========================================================================
# Percona Server  (version_check.sh lines 176-228)
# ===========================================================================
def test_ps_reported_version(spec, connection, ps_var):
    _require(spec, "ps")
    out = sql_result(connection, "SELECT {}".format(ps_var)).output
    assert spec["version"] in out, "{} was {!r}, expected {}".format(ps_var, out, spec["version"])


def test_ps_tokudb_version(spec, connection):
    _require(spec, "ps")
    if not spec["tokudb"]:
        pytest.skip("no tokudb on this product")
    out = sql_result(connection, "SELECT @@TOKUDB_VERSION").output
    assert spec["version"] in out


def test_ps_version_comment(spec, connection, ps_comment):
    _require(spec, "ps")
    comment = sql_result(connection, "SELECT @@VERSION_COMMENT").output
    assert spec["revision"] in comment, "revision {} missing from {!r}".format(spec["revision"], comment)
    assert spec["release"] in comment, "release {} missing from {!r}".format(spec["release"], comment)


def test_ps_pro_branding(spec, connection):
    _require(spec, "ps")
    if not spec["pro"]:
        pytest.skip("not a Pro build")
    marker = "Percona Server Pro (GPL)"
    assert marker in sql_result(connection, "SELECT @@VERSION_COMMENT").output
    assert marker in sh("mysql --version").output


def test_ps_mysql_shell_version(spec):
    _require(spec, "ps")
    if not spec["mysql_shell"]:
        pytest.skip("mysql-shell not expected for this product")
    # Opt-in only: mysql-shell is independently versioned and does not track the
    # server version, so this check runs only when explicitly requested.
    if os.getenv("install_mysql_shell", "") != "yes":
        pytest.skip("set install_mysql_shell=yes to run the mysql-shell version check")
    # percona-mysql-shell is not built for Amazon Linux 2023 (x86_64 and aarch64), so it is not installed there
    os_release = detect_os_release()
    if os_release.get("ID") == "amzn" and os_release.get("VERSION_ID") == "2023":
        pytest.skip("percona-mysql-shell is not available on Amazon Linux 2023")
    # e.g. "mysqlsh   Ver 8.4.10 for Linux on x86_64 - for MySQL 8.4.13-13 (Source distribution)"
    # The shell has its own version and can be built for a different PS release,
    # so (like version_check.sh) take the expected values from the job parameters
    # pshell_version / pshell_built_for, then PSHELL<NN>_VER / PSHELL<NN>_BUILT_FOR
    # from VERSIONS (non-Pro only), and finally the PS version under test.
    shell_key = "PSHELL" + spec["product"][2:]
    defaults = {} if spec["pro"] else _versions.V
    exp_ver = (os.getenv("pshell_version")
               or defaults.get(shell_key + "_VER")
               or spec["version"].split("-", 1)[0])
    exp_built_for = (os.getenv("pshell_built_for")
                     or defaults.get(shell_key + "_BUILT_FOR")
                     or spec["version"])
    out = sh("mysqlsh --version").output
    m = re.search(r"Ver ([0-9.]+) for .* for MySQL ([0-9.]+-[0-9]+)", out)
    assert m, "unexpected mysqlsh --version output: {!r}".format(out)
    assert m.group(1) == exp_ver, \
        "mysql-shell version is {}, expected {} ({!r})".format(m.group(1), exp_ver, out)
    assert m.group(2) == exp_built_for, \
        "mysql-shell is built for MySQL {}, expected {} ({!r})".format(m.group(2), exp_built_for, out)


# ===========================================================================
# Percona XtraDB Cluster  (version_check.sh lines 230-253)
# ===========================================================================
@pytest.mark.parametrize("var", ["@@INNODB_VERSION", "@@VERSION"])
def test_pxc_reported_version(spec, connection, var):
    _require(spec, "pxc")
    expected = "{}-{}".format(spec["version"], spec["innodb"])  # bash: ${version}-${innodb_ver}
    assert expected in sql_result(connection, "SELECT {}".format(var)).output


def test_pxc_version_comment(spec, connection):
    _require(spec, "pxc")
    comment = sql_result(connection, "SELECT @@VERSION_COMMENT").output
    assert spec["revision"] in comment
    assert "rel{}".format(spec["innodb"]) in comment
    assert spec["release"] in comment


def test_pxc_wsrep_provider_version(spec, connection):
    _require(spec, "pxc")
    status = sql_result(connection, "SHOW STATUS LIKE 'wsrep_provider_version'").output
    assert spec["wsrep"] in status


# ===========================================================================
# Percona XtraBackup  (version_check.sh lines 307-332)
# ===========================================================================
def test_pxb_binary_versions(spec):
    _require(spec, "pxb")
    for binary in spec["binaries"]:
        out = sh("{} --version 2>&1".format(binary)).output
        assert spec["version"] in out, "{}: {!r} (want {})".format(binary, out, spec["version"])


def test_pxb_pro_branding(spec):
    _require(spec, "pxb")
    if not spec["pro"]:
        pytest.skip("not a Pro build")
    assert "pro" in sh("xtrabackup --version 2>&1").output.lower()


# ===========================================================================
# Percona Toolkit  (version_check.sh lines 255-284)
# ===========================================================================
def _pt_binaries():
    pt_dir = os.getenv("PACKAGE_TESTING_DIR", "/package-testing")
    try:
        with open(os.path.join(pt_dir, "pt")) as f:
            return [line.strip() for line in f if line.strip()]
    except OSError:
        return []


@pytest.mark.parametrize("binary", _pt_binaries() or ["<pt-file-missing>"])
def test_pt_binary_version(spec, binary):
    _require(spec, "pt")
    if binary == "<pt-file-missing>":
        pytest.fail("could not read the pt binary-list file")
    upstream = spec["version"].split("-", 1)[0]  # bash: ${PT_VER%-*}
    out = sh("{} --version".format(binary)).output
    assert upstream in out, "{} --version was {!r}, expected {}".format(binary, out, upstream)


def test_pt_package_version(spec):
    _require(spec, "pt")
    pkg_version = spec["version"]  # bash pkg_version = full PT_VER
    if sh("command -v dpkg").returncode == 0:
        installed = sh("dpkg-query -W -f='${Version}' percona-toolkit").output
    elif sh("command -v rpm").returncode == 0:
        installed = sh("rpm -q --qf '%{VERSION}-%{RELEASE}' percona-toolkit").output
    else:
        pytest.fail("neither dpkg nor rpm found")
    assert pkg_version in installed, "package was {!r}, expected {}".format(installed, pkg_version)


# ===========================================================================
# PMM / PMM2  (version_check.sh lines 286-305)
# ===========================================================================
def test_pmm_version(spec):
    _require(spec, "pmm")
    assert spec["version"] in sh("pmm-admin --version 2>&1").output


def test_pmm2_version(spec):
    _require(spec, "pmm2")
    assert spec["version"] in sh("pmm-admin --version 2>&1").output
    # bash then runs the client-upgrade smoke script
    assert sh("./check_pmm2_client_upgrade.sh {}".format(spec["version"])).returncode == 0


# ===========================================================================
# ProxySQL  (version_check.sh lines 335-359)
# ===========================================================================
def test_proxysql_binary_versions(spec):
    _require(spec, "proxysql")
    for binary in spec["binaries"]:
        # non-proxysql binaries report just X.Y.Z (strip the -percona-N suffix)
        version = spec["version"] if binary == "proxysql" else spec["version"].split("-", 1)[0]
        assert version in sh("{} --version 2>&1".format(binary)).output


# ===========================================================================
# sysbench  (version_check.sh lines 361-368)
# ===========================================================================
def test_sysbench_version(spec):
    _require(spec, "sysbench")
    assert spec["version"] in sh("sysbench --version 2>&1").output


# ===========================================================================
# PBM  (version_check.sh lines 370-388)
# ===========================================================================
@pytest.mark.parametrize("cmd", ["pbm-coordinator --version 2>&1", "pbmctl version 2>&1"])
def test_pbm_version_and_revision(spec, cmd):
    _require(spec, "pbm")
    out = sh(cmd).output
    assert spec["version"] in out, "{}: version {!r}".format(cmd, out)
    assert spec["revision"] in out, "{}: revision {!r}".format(cmd, out)


# ===========================================================================
# PSMDB  (version_check.sh lines 390-404)
# ===========================================================================
_PSMDB_BINARIES = ["mongo", "mongod", "mongos", "bsondump", "mongoexport",
                   "mongofiles", "mongoimport", "mongorestore", "mongotop", "mongostat"]


@pytest.mark.parametrize("binary", _PSMDB_BINARIES)
def test_psmdb_binary_version(spec, binary):
    _require(spec, "psmdb")
    first_line = sh("{} --version".format(binary)).output.splitlines()[0]
    assert spec["version"] in first_line, "{}: {!r}".format(binary, first_line)
