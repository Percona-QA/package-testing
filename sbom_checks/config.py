"""The gate.

The packages and docker images do not ship SBOM files yet, so a hard-failing
check would break currently-green jobs on every run. The rule is:

    absence is tolerated, presence is strict.

Two independent gates, because "the SBOM is malformed" and "a vendored library
has a new CVE" are different signals and must not share one red light:

  SBOM_CHECK_MODE  structural + consistency validation
  SBOM_VULN_MODE   trivy vulnerability scan

Both are one of off / warn / enforce.

                 | files absent        | files present and bad
  ---------------+---------------------+----------------------
  off            | skip                | skip
  warn (default) | skip                | FAIL
  enforce        | FAIL                | FAIL

Every gating decision in this package goes through resolve_mode()/decide().
Nothing else calls os.getenv for gating.
"""

import os

from . import products

OFF = "off"
WARN = "warn"
ENFORCE = "enforce"
MODES = (OFF, WARN, ENFORCE)

# Grep-able token so a permanently-skipping check is visible in job output
# rather than silently green forever.
NOT_SHIPPED = "SBOM-NOT-SHIPPED"

ENV_CHECK_MODE = "SBOM_CHECK_MODE"
ENV_VULN_MODE = "SBOM_VULN_MODE"
ENV_LICENSE_STRICT = "SBOM_LICENSE_STRICT"
ENV_EXTERNAL_TOOLS = "SBOM_EXTERNAL_TOOLS"
ENV_DIR = "SBOM_DIR"

# Not a gate: which product's SBOM files are being checked. Unset in every
# pipeline, so everything resolves to products.DEFAULT (PXB) exactly as before
# the checks were made per-product.
ENV_PRODUCT = "SBOM_PRODUCT"

# Not a gate: the version the SBOM root component must declare, for a directory
# of files with no installed package to compare against. One name for every
# product, paired with SBOM_PRODUCT.
#
# Deliberately NOT PXB_VERSION. In the docker suite that variable is already the
# image tag and the version each binary must report (settings.py,
# test_container_att.py), and the PXB docker job exports it -- so reading it here
# would turn it into an SBOM assertion in any environment that happens to set
# it. The checks read it only for manual runs. The binary tarball scenarios set
# it on the TARGET, for the collector (tasks/check_sbom.yml,
# sbom_expect_version), which records it in the manifest the agent checks.
ENV_PRODUCT_VERSION = "SBOM_PRODUCT_VERSION"

# Not gates: the agent-side run in the molecule jobs. Each target only collects
# its SBOM files (sbom_checks.collect) and the whole suite runs once per platform
# on the Jenkins agent, over the zips fetched back into the workspace.
#   SBOM_FETCHED             glob of the fetched zips, e.g. '*_sbom.zip'
#   SBOM_EXPECTED_PLATFORMS  comma-separated labels the job launched; a label
#                            with no zip is a failure, not an absence
ENV_FETCHED = "SBOM_FETCHED"
ENV_EXPECTED_PLATFORMS = "SBOM_EXPECTED_PLATFORMS"


def _mode(name, default=WARN):
    value = (os.environ.get(name) or "").strip().lower()
    if value not in MODES:
        return default
    return value


def check_mode():
    return _mode(ENV_CHECK_MODE)


def vuln_mode():
    return _mode(ENV_VULN_MODE)


def _flag(name, default=False):
    value = (os.environ.get(name) or "").strip().lower()
    if not value:
        return default
    return value in ("1", "true", "yes", "on", ENFORCE)


def license_strict():
    """Require identical license operand sets across formats, not just overlap.

    On by default: all four files are produced by one generator in one run, so a
    component that declares Zlib in the CycloneDX document and Zlib OR Apache-2.0
    in the SPDX one is a generator bug, not a legitimate difference. Overlap-only
    comparison would pass that silently. Set SBOM_LICENSE_STRICT=0 to fall back
    to overlap if a real SBOM turns out to need it.
    """
    return _flag(ENV_LICENSE_STRICT, default=True)


def external_tools_on_target():
    """Run trivy/cyclonedx on the molecule target host. Off by default: the
    24-platform matrix spans centos-7 through debian-13 on two architectures and
    cyclonedx-cli is a self-contained .NET binary. Deep validation belongs in the
    docker job's controlled environment."""
    return _flag(ENV_EXTERNAL_TOOLS)


def sbom_dir():
    """Explicit override for the SBOM location. Escape hatch for verifying a
    pre-release package before the install path is finalised."""
    return os.environ.get(ENV_DIR) or None


def product(key=None):
    """The product being checked: key if given, else $SBOM_PRODUCT, else PXB."""
    return products.get(key or (os.environ.get(ENV_PRODUCT) or "").strip()
                        or products.DEFAULT)


def fetched_glob():
    """Glob of fetched collector zips, or None when not running on the agent."""
    return (os.environ.get(ENV_FETCHED) or "").strip() or None


def expected_platforms():
    """Platform labels the job launched, in order, without blanks."""
    raw = os.environ.get(ENV_EXPECTED_PLATFORMS) or ""
    return [p.strip() for p in raw.split(",") if p.strip()]


def expect_version():
    """Version the SBOM root component must describe, or None.

    Needed because a directory of downloaded SBOM files has no installed package
    to compare against -- without this, a local run can check structure and
    cross-format consistency but not which release the files are for.
    """
    return (os.environ.get(ENV_PRODUCT_VERSION) or "").strip() or None


SKIP_ABSENT = "skip-absent"
FAIL_ABSENT = "fail-absent"
SKIP_ALL = "skip-all"
ACTIVE = "active"


def decide(mode, found):
    """What to do given a gate mode and whether any SBOM file was found."""
    if mode == OFF:
        return SKIP_ALL
    if found:
        return ACTIVE
    return FAIL_ABSENT if mode == ENFORCE else SKIP_ABSENT


def absent_message(where, considered):
    """Skip/failure text for 'no SBOM found'. Always lists what was searched --
    otherwise a broken discovery ladder is indistinguishable from a package that
    genuinely ships no SBOM, and in warn mode that difference is invisible."""
    lines = ["%s: no SBOM files found for %s" % (NOT_SHIPPED, where)]
    if considered:
        lines.append("candidate locations considered:")
        lines.extend("  - %s" % c for c in considered)
    else:
        lines.append("(discovery produced no candidate locations at all)")
    return "\n".join(lines)
