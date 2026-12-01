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


def count_installed(substring):
    """Equivalent of ``rpm -qa | grep -c <substring>`` / ``dpkg -l | grep -c``.

    Counts installed-package lines containing ``substring``.
    """
    listing = rpm_qa() if is_rpm() else dpkg_l()
    return sum(1 for line in listing.splitlines() if substring in line)


def assert_installed(package, version):
    """Assert a single package at the given version is installed.

    Mirrors the per-package fallback loop in package_check.sh
    (``grep -c <package>-<version>  > 0``). Raises AssertionError with a clear
    message on failure instead of a bare ``exit 1``.
    """
    needle = "{}-{}".format(package, version) if version else package
    assert count_installed(needle) > 0, \
        "{} is not installed (looked for {!r})".format(package, needle)
