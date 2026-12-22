#!/usr/bin/env python3
"""OS / package-manager helpers for the package-check tests.

Encapsulates the environment probing that ``package_check.sh`` open-codes
repeatedly: rpm-vs-deb, the CentOS/RHEL major version, the CPU arch, and the
Amazon-Linux / SLES special cases. Kept out of the test files so those stay
readable.
"""
import os
import re

from common import sh


def is_rpm():
    """bash: ``[ -f /etc/redhat-release ] || [ -f /etc/system-release ]``"""
    return os.path.exists("/etc/redhat-release") or os.path.exists("/etc/system-release")


def is_amazon():
    """bash: ``grep -c Amazon /etc/system-release``"""
    try:
        with open("/etc/system-release") as f:
            return "Amazon" in f.read()
    except OSError:
        return False


def is_sles():
    try:
        with open("/etc/os-release") as f:
            return any(line.startswith('NAME="SLES') for line in f)
    except OSError:
        return False


def centos_major_version():
    """bash: ``cat /etc/redhat-release | grep -oE '[0-9]+' | head -n1``"""
    try:
        with open("/etc/redhat-release") as f:
            m = re.search(r"[0-9]+", f.read())
            return m.group(0) if m else ""
    except OSError:
        return ""


def arch():
    """bash: ``uname -m``"""
    return sh("uname -m").output.strip()


def lsb_codename():
    """bash: ``lsb_release -sc`` (debian codename, e.g. jammy)."""
    return sh("lsb_release -sc").output.strip()


# --- installed-package queries ---------------------------------------------

def rpm_qa():
    """bash: ``rpm -qa`` — full list of installed rpm package-version strings."""
    return sh("rpm -qa").output


def dpkg_l():
    """bash: ``dpkg -l`` — installed deb packages."""
    return sh("dpkg -l").output


def _installed_listing():
    return rpm_qa() if is_rpm() else dpkg_l()


def count_installed(*needles):
    """Count installed-package lines containing ALL of ``needles``.

    ``rpm -qa`` joins name and version with a hyphen
    (``percona-server-server-8.4.13-13...``) while ``dpkg -l`` keeps them in
    separate columns (``percona-server-server   8.4.13-13-1.jammy``). Matching
    each needle as an independent substring works for both, mirroring the bash
    ``dpkg -l | grep <pkg> | grep <ver>`` logic.
    """
    return sum(1 for line in _installed_listing().splitlines()
               if all(n in line for n in needles))


def _installed_lines_for(package):
    """Installed-listing lines mentioning ``package`` (any version).

    Used to show what IS actually installed when a version-match assertion
    fails, so the failure message carries the real version instead of a bare
    "not installed".
    """
    return [line.strip() for line in _installed_listing().splitlines()
            if package in line]


def assert_installed(package, version):
    """Assert a package at the given version is installed (rpm or deb).

    Replaces the per-package fallback loop in package_check.sh. Raises
    AssertionError with a clear message instead of a bare ``exit 1``. On
    failure the message also reports what IS installed for that package name
    (if anything), so a version mismatch is obvious from the node alone.
    """
    needles = (package, version) if version else (package,)
    if count_installed(*needles) > 0:
        return
    expected = "{} {}".format(package, version).rstrip()
    found = _installed_lines_for(package)
    if found:
        detail = "expected {!r}, but installed is:\n  {}".format(
            expected, "\n  ".join(found))
    else:
        detail = "expected {!r}, but no package matching {!r} is installed".format(
            expected, package)
    raise AssertionError(detail)
