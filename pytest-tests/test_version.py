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
# Version checks are parametrized via pytest_generate_tests so the EXPECTED value
# lands in the node id and shows on PASSED lines too (not just on failure), e.g.
#   test_ps_reported_version[@@INNODB_VERSION == 8.0.46-39]  PASSED
#   test_ps_version_comment[rev 2b7bcb71 / rel 39]           PASSED
#   test_pxc_reported_version[@@INNODB_VERSION == 9.7.4-4]   PASSED
#   test_pxc_version_comment[rev 1ef0a57dd / rel 4]          PASSED
#   test_pxc_wsrep_provider_version[wsrep 4.29(XXXX)]        PASSED
#   test_pxb_binary_versions[xtrabackup == 9.7.2-4]          PASSED
# mirroring the per-package visibility in test_package.py.
_PS_VERSION_VARS = ["@@INNODB_VERSION", "@@VERSION"]
_PXC_VERSION_VARS = ["@@INNODB_VERSION", "@@VERSION"]


def _spec_or_none(config, family):
    """Resolve the spec at collection time, or None for other families / errors.

    Used only to build value-carrying node ids; the real assertions use the
    ``spec`` fixture. Returns None when --product is another family (so the ids
    fall back to a plain label) or unset.
    """
    try:
        spec = _spec(config.getoption("--product"), pro=config.getoption("--pro"))
    except Exception:
        return None
    return spec if spec["family"] == family else None


def _pxc_reported_expected(spec):
    """Expected @@INNODB_VERSION / @@VERSION substring for a pxc product.

    Kept in sync with test_pxc_reported_version: 8.0+ report the full package
    version verbatim; 5.6/5.7 report base + the upstream InnoDB number.
    """
    version, innodb = spec["version"], spec["innodb"]
    major = int(version.split(".", 1)[0])
    if major >= 8:
        return version
    base = version.rsplit("-", 1)[0]
    return "{}-{}".format(base, innodb)


def pytest_generate_tests(metafunc):
    names = set(metafunc.fixturenames)

    # --- Percona Server ----------------------------------------------------
    if "ps_var" in names:
        spec = _spec_or_none(metafunc.config, "ps")
        ids = (["{} == {}".format(v, spec["version"]) for v in _PS_VERSION_VARS]
               if spec else list(_PS_VERSION_VARS))
        metafunc.parametrize("ps_var", _PS_VERSION_VARS, ids=ids)

    if "ps_comment" in names:
        spec = _spec_or_none(metafunc.config, "ps")
        # single node; the id just carries the expected revision/release.
        ids = (["rev {} / rel {}".format(spec["revision"], spec["release"])]
               if spec else ["version_comment"])
        metafunc.parametrize("ps_comment", [None], ids=ids)

    # --- Percona XtraDB Cluster --------------------------------------------
    if "pxc_var" in names:
        spec = _spec_or_none(metafunc.config, "pxc")
        if spec:
            exp = _pxc_reported_expected(spec)
            ids = ["{} == {}".format(v, exp) for v in _PXC_VERSION_VARS]
        else:
            ids = list(_PXC_VERSION_VARS)
        metafunc.parametrize("pxc_var", _PXC_VERSION_VARS, ids=ids)

    if "pxc_comment" in names:
        spec = _spec_or_none(metafunc.config, "pxc")
        ids = (["rev {} / rel {}".format(spec["revision"], spec["release"])]
               if spec else ["version_comment"])
        metafunc.parametrize("pxc_comment", [None], ids=ids)

    if "pxc_wsrep" in names:
        spec = _spec_or_none(metafunc.config, "pxc")
        ids = (["wsrep {}".format(spec["wsrep"])] if spec else ["wsrep_provider_version"])
        metafunc.parametrize("pxc_wsrep", [None], ids=ids)

    # --- Percona XtraBackup ------------------------------------------------
    # One node per binary, each carrying the expected version, e.g.
    #   test_pxb_binary_versions[xbstream == 9.7.2-4]
    if "pxb_binary" in names:
        spec = _spec_or_none(metafunc.config, "pxb")
        if spec:
            binaries = spec["binaries"]
            ids = ["{} == {}".format(b, spec["version"]) for b in binaries]
        else:
            binaries = ["<pxb>"]
            ids = ["binary_versions"]
        metafunc.parametrize("pxb_binary", binaries, ids=ids)


# ===========================================================================
# Percona Server  (version_check.sh lines 176-228)
# ===========================================================================
def test_ps_reported_version(spec, connection, ps_var):
    _require(spec, "ps")
    out = sql_result(connection, "SELECT {}".format(ps_var)).output
    assert spec["version"] in out, "{} was {!r}, expected {}".format(ps_var, out, spec["version"])


def test_ps_tokudb_version(spec, connection, no_tokudb):
    _require(spec, "ps")
    if not spec["tokudb"] or no_tokudb:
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
def test_pxc_reported_version(spec, connection, pxc_var):
    _require(spec, "pxc")
    # Two reporting schemes (see _pxc_reported_expected), keyed off the major
    # version so this stays correct regardless of how PXCxx_INNODB is written:
    #   * 5.6/5.7: @@INNODB_VERSION is base + a distinct upstream InnoDB number
    #     (e.g. 5.7.44-60), which differs from the package version 5.7.44-31.65.
    #   * 8.0 and later: the server reports the full package version verbatim
    #     (@@INNODB_VERSION = 9.7.4-4, @@VERSION = 9.7.4-4.1); reconstructing
    #     base + innodb there would double the suffix into 9.7.4-4-4.
    expected = _pxc_reported_expected(spec)
    out = sql_result(connection, "SELECT {}".format(pxc_var)).output
    assert expected in out, "{} was {!r}, expected {}".format(pxc_var, out, expected)


def test_pxc_version_comment(spec, connection, pxc_comment):
    _require(spec, "pxc")
    comment = sql_result(connection, "SELECT @@VERSION_COMMENT").output
    assert spec["revision"] in comment
    assert "rel{}".format(spec["innodb"]) in comment
    assert spec["release"] in comment


def test_pxc_wsrep_provider_version(spec, connection, pxc_wsrep):
    _require(spec, "pxc")
    status = sql_result(connection, "SHOW STATUS LIKE 'wsrep_provider_version'").output
    assert spec["wsrep"] in status


# ===========================================================================
# Percona XtraBackup  (version_check.sh lines 307-332)
# ===========================================================================
def test_pxb_binary_versions(spec, pxb_binary):
    _require(spec, "pxb")
    out = sh("{} --version 2>&1".format(pxb_binary)).output
    assert spec["version"] in out, "{}: {!r} (want {})".format(pxb_binary, out, spec["version"])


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
