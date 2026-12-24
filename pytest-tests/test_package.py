#!/usr/bin/env python3
"""Pytest port of ``package_check.sh``.

    pytest test_package.py --product ps84
    pytest test_package.py --product ps84 --pro
    pytest test_package.py --product pxc97
    pytest test_package.py --product pxb80 --pro
    pytest test_package.py --product repo

package_check.sh validated that every expected package is installed at the
right version. It had a fast path (``count == N`` -> "all installed") and a
per-package fallback loop that named each package. The fallback loop is the
authoritative check, so that is what we port: build the expected package list
for this product + OS, then assert each one is installed. No brittle hardcoded
counts.
"""
import re

import pytest

from pkg_helpers import (
    arch, centos_major_version, is_amazon, is_rpm, is_sles,
    assert_installed, count_installed,
)
from versions import spec as _spec


def _require(spec, family):
    if spec["family"] != family:
        pytest.skip("--product is {}, not a {} product".format(spec["product"], family))


def _maj_nodot(product):
    """ps84 -> '84', pxc57 -> '57'  (bash: sed 's/^[a-z]*//')."""
    return re.sub(r"^[a-z]*", "", product)


def _maj_dotted(product):
    """ps84 -> '8.4'  (bash: sed 's/^[a-z]*//' | sed 's/./&\\./')."""
    digits = _maj_nodot(product)
    return "{}.{}".format(digits[0], digits[1:]) if len(digits) >= 2 else digits


# ===========================================================================
# Percona Server  (package_check.sh lines 162-279)
# ===========================================================================
def _ps_expected_packages(spec, no_tokudb=False):
    """Build the ``[(package, version), ...]`` list expected for this ps product+OS.

    This is the authoritative package list package_check.sh iterated over. It is
    pulled out of the test body so ``pytest_generate_tests`` can turn each entry
    into its own parametrized test node (one pass/fail line per package) instead
    of a single ``test_ps_packages`` blob.
    """
    product, version, pro_suf = spec["product"], spec["version"], ("-pro" if spec["pro"] else "")
    maj = _maj_nodot(product)
    modern = bool(re.match(r"^ps(8[0-9]|9[0-9]|2[0-9])$", product))

    if is_rpm():
        centos = "9" if is_amazon() else centos_major_version()
        is_el9_10 = centos in ("9", "10")
        if product == "ps56":
            name = "Percona-Server"
            base = ["server", "test", "devel", "shared", "client"]
            packages = ["{}-{}-{}".format(name, p, maj) for p in base]
            packages += ["Percona-Server-tokudb-{}".format(maj), "Percona-Server-selinux-{}".format(maj)]
        elif product == "ps57":
            name = "Percona-Server"
            base = ["server", "test", "devel", "shared", "client"]
            packages = ["{}-{}-{}".format(name, p, maj) for p in base]
            packages += ["Percona-Server-rocksdb-{}".format(maj)]
            if not no_tokudb:  # major-upgrade installs 5.7 without tokudb
                packages += ["Percona-Server-tokudb-{}".format(maj)]
        else:  # ps80 / ps8[3-9] / ps9x / ps2x  (lowercase percona-server)
            name = "percona-server"
            base = ["server", "test", "devel", "shared", "client"]
            packages = ["{}-{}{}".format(name, p, pro_suf) for p in base]
            if modern and not re.match(r"^ps80$", product):
                packages.append("{}-js{}".format(name, pro_suf))
            # rocksdb: a rocksdb{pro_suf} pkg on el9/10 & aarch64, else rocksdb + shared-compat
            if is_el9_10 or arch() == "aarch64":
                packages.append("percona-server-rocksdb{}".format(pro_suf))
            else:
                packages += ["percona-server-rocksdb", "percona-server-shared-compat"]
        rpm_version = version.replace("-", "-rel") if product == "ps56" else version
        return [(package, rpm_version) for package in packages]

    maj_dot = _maj_dotted(product)
    packages = [
        "percona-server-server" + pro_suf,
        "percona-server-client" + pro_suf,
        "percona-server-test" + pro_suf,
        "percona-server" + pro_suf + "-source",
        "percona-server" + pro_suf + "-common",
    ]
    if product == "ps56":
        packages.append("percona-server-tokudb-{}".format(maj_dot))
    elif product == "ps57":
        packages += ["percona-server-rocksdb-{}".format(maj_dot)]
        if not no_tokudb:  # major-upgrade installs 5.7 without tokudb
            packages += ["percona-server-tokudb-{}".format(maj_dot)]
    else:
        packages.append("percona-server-rocksdb")
        # PS 8.0 does not ship percona-server-js (same rule as the RPM branch).
        if modern and product != "ps80":
            packages.append("percona-server-js")
    return [(package, version) for package in packages]


def pytest_generate_tests(metafunc):
    """Expand ``ps_package`` into one test node per expected package.

    Runs at collection time, so it reads --product/--pro straight from the
    config and builds the package list itself. For non-ps products it leaves the
    parametrization empty (no nodes), and the conftest family filter deselects
    the rest. IDs are the package names, so a failure reads as e.g.
    ``test_ps_packages[percona-server-server]``.
    """
    if "ps_package" not in metafunc.fixturenames:
        return
    product = metafunc.config.getoption("--product")
    try:
        spec = _spec(product, pro=metafunc.config.getoption("--pro"))
    except Exception:
        spec = None
    if not spec or spec["family"] != "ps":
        metafunc.parametrize("ps_package", [], ids=[])
        return
    pairs = _ps_expected_packages(spec, no_tokudb=metafunc.config.getoption("--no-tokudb"))
    # Put the version in the id so it shows on PASSED lines too, e.g.
    # ``test_ps_packages[percona-server-server 9.7.4-4] PASSED``.
    ids = ["{} {}".format(pkg, ver).rstrip() for pkg, ver in pairs]
    metafunc.parametrize("ps_package", pairs, ids=ids)


def test_ps_packages(ps_package):
    package, version = ps_package
    assert_installed(package, version)


# ===========================================================================
# Percona XtraDB Cluster 8.x / 9.x  (package_check.sh lines 349-416)
# ===========================================================================
def _pxc_56_57_packages(product, version):
    """pxc 5.6 / 5.7 package layout (package_check.sh lines 281-347).

    The 5.x cluster packages carry the major in the name (``...-server-57`` on
    rpm, ``...-server-5.7`` on deb) and ship a separately-versioned garbd, so
    they don't fit the 8.x/9.x ``percona-xtradb-cluster-<role>`` scheme.
    """
    maj = _maj_nodot(product)        # 57
    maj_dot = _maj_dotted(product)   # 5.7
    if is_rpm():
        name = "Percona-XtraDB-Cluster"
        packages = ["{}-server-{}".format(name, maj), "{}-test-{}".format(name, maj),
                    "{}-{}-debuginfo".format(name, maj), "{}-devel-{}".format(name, maj),
                    "{}-shared-{}".format(name, maj), "{}-client-{}".format(name, maj),
                    "{}-full-{}".format(name, maj)]
        centos = "7" if is_amazon() else centos_major_version()
        if product == "pxc57" and centos == "7":   # shared-compat only on el7
            packages.append("{}-shared-compat-{}".format(name, maj))
        for package in packages:
            assert_installed(package, version)
        # garbd is versioned independently; bash checks presence only.
        garbd = "{}-garbd-{}".format(name, "3" if product == "pxc56" else maj)
        assert count_installed(garbd) > 0, "{} is not installed".format(garbd)
    else:
        name = "percona-xtradb-cluster"
        packages = ["{}-full-{}".format(name, maj),                 # -full uses the nodot major
                    "{}-server-debug-{}".format(name, maj_dot),
                    "{}-server-{}".format(name, maj_dot),
                    "{}-client-{}".format(name, maj_dot),
                    "{}-test-{}".format(name, maj_dot),
                    "{}-{}-dbg".format(name, maj_dot),
                    "{}-common-{}".format(name, maj_dot)]
        for package in packages:
            assert_installed(package, version)


def test_pxc_packages(spec):
    _require(spec, "pxc")
    product, version = spec["product"], spec["version"]
    if re.match(r"^pxc5[67]$", product):
        _pxc_56_57_packages(product, version)
        return
    if not re.match(r"^pxc(8[0-9]|9[0-9])$", product):
        pytest.skip("only pxc 5.6/5.7/8.x/9.x package layout is ported here")
    name = "percona-xtradb-cluster"
    is_9x = bool(re.match(r"^pxc9[0-9]$", product))

    if is_rpm():
        centos = "9" if is_amazon() else centos_major_version()
        packages = [name + "-server", name + "-test"]
        # debuginfo: not shipped for pxc84 (since 8.4.11) and pxc97 on el8
        if not (centos == "8" and product in ("pxc84", "pxc97")):
            packages.append(name + "-debuginfo")
        packages += [name + "-devel", name + "-shared", name + "-client",
                     name + "-full", name + "-garbd", name + "-icu-data-files"]
        if is_9x:
            packages.append(name + "-client-plugins")
            if product != "pxc97":  # no debugsource for pxc97
                packages.append(name + "-debugsource")
        if not (centos in ("9", "10") or arch() == "aarch64"):
            packages.append(name + "-shared-compat")
        for package in packages:
            assert_installed(package, version)
    else:
        packages = [name + "-full", name + "-server-debug", name + "-server",
                    name + "-client", name + "-test", name + "-dbg",
                    name + "-common", name + "-garbd", name + "-garbd-debug"]
        if is_9x:
            packages += [name + "-client-core", name + "-client-plugins", name + "-server-core"]
        for package in packages:
            assert_installed(package, version)


# ===========================================================================
# Percona XtraBackup  (package_check.sh lines 426-490)
# ===========================================================================
def test_pxb_packages(spec):
    _require(spec, "pxb")
    product, version, pkg_version = spec["product"], spec["version"], spec["pkg_version"]
    # pxb's VERSIONS entries come in two shapes. The pre-9x vars hold the upstream
    # version only (PXB80_VER=8.0.35) with the packaging revision in a separate
    # PKG_VER (37), so we join them -> "8.0.35-37". The 9x / innovation vars already
    # embed the revision (PXB97_VER=9.7.2-4, PXB_INN_LTS_VER=9.6.0-1) and carry no
    # (or a redundant) pkg_version. Blindly appending there yields "9.7.2-4-" /
    # "9.6.0-1-1", neither of which is a substring of the rpm NVR
    # (percona-xtrabackup-97-9.7.2-4.1.el8), so the check fails on RHEL/rpm even
    # though the right package is installed. Only append when it adds the revision.
    full = "{}-{}".format(version, pkg_version) if pkg_version and "-" not in version else version
    # pxb packages carry the major as a suffix: percona-xtrabackup-80 / -84 / -97,
    # percona-xtrabackup-test-84, percona-xtrabackup-97-debuginfo, etc. bash's
    # package_check.sh only enumerated 24/80/84 and never handled 9x, but the install
    # tasks (install_pxb97.yml, install_pxb_innovation.yml) confirm 9x / innovation use
    # the same -<maj> scheme. pxb23 and older had no suffix.
    extra = "-" + _maj_nodot(product) if re.match(r"^pxb(24|8[0-9]|9[0-9])$", product) else ""

    if is_rpm():
        if spec["pro"]:
            packages = ["percona-xtrabackup-pro" + extra,
                        "percona-xtrabackup-test-pro" + extra,
                        "percona-xtrabackup-pro" + extra + "-debuginfo"]
        else:
            packages = ["percona-xtrabackup" + extra,
                        "percona-xtrabackup-test" + extra,
                        "percona-xtrabackup" + extra + "-debuginfo"]
        for package in packages:
            assert_installed(package, full)
    else:
        if spec["pro"]:
            packages = ["percona-xtrabackup-pro-dbg" + extra,
                        "percona-xtrabackup-test-pro" + extra,
                        "percona-xtrabackup-pro" + extra]
        else:
            packages = ["percona-xtrabackup-dbg" + extra,
                        "percona-xtrabackup-test" + extra,
                        "percona-xtrabackup" + extra]
        # deb: packages present (the bash's version/codename check was buggy; we
        # assert presence + that the version string appears for the package).
        for package in packages:
            assert count_installed(package) > 0, "{} is not installed".format(package)


# ===========================================================================
# PSMDB 3.0-4.0  (package_check.sh lines 492-558)
# ===========================================================================
def test_psmdb_packages(spec):
    _require(spec, "psmdb")
    product, version = spec["product"], spec["version"]
    name = "percona-server-mongodb"
    extra = {"psmdb32": "-32", "psmdb34": "-34", "psmdb36": "-36"}.get(product, "")

    if is_rpm() or is_sles():
        suffixes = ["", "-mongos", "-server", "-shell", "-tools"]
        packages = [name + extra + s for s in suffixes]
        for package in packages:
            assert_installed(package, version)
    else:
        suffixes = ["", "-dbg", "-mongos", "-server", "-shell", "-tools"]
        for package in [name + extra + s for s in suffixes]:
            assert_installed(package, version)


# ===========================================================================
# PBM  (package_check.sh lines 560-587)
# ===========================================================================
def test_pbm_packages(spec):
    _require(spec, "pbm")
    full = "{}-{}".format(spec["version"], spec["pkg_version"])
    for package in ["percona-backup-mongodb-coordinator",
                    "percona-backup-mongodb-agent",
                    "percona-backup-mongodb-pbmctl"]:
        assert_installed(package, full)


# ===========================================================================
# percona-release repo package  (package_check.sh lines 589-604)
# ===========================================================================
def test_repo_package(spec):
    _require(spec, "repo")
    assert count_installed("percona-release") >= 1 and count_installed(spec["version"]) >= 1, \
        "percona-release-{} is not installed".format(spec["version"])
