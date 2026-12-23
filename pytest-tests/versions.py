#!/usr/bin/env python3
"""Single source of truth for the version / package checks.

Replaces the giant ``if/elif`` value-picking blocks at the top of both
``version_check.sh`` and ``package_check.sh``. ``VERSIONS`` stays the canonical
file (CI bumps it every release, ~90 playbooks read it); here we parse it and
describe each product *once* in :data:`PRODUCTS`.

  * add a release  -> edit VERSIONS   (exactly as today)
  * add a product  -> add one row below

``spec(product, pro=False)`` resolves a product name into the concrete
version/release/revision/... strings the tests assert on.
"""
import os
import re

_HERE = os.path.dirname(os.path.abspath(__file__))
_VERSIONS_FILE = os.getenv("VERSIONS_FILE", os.path.join(_HERE, "..", "VERSIONS"))


def load_versions(path=_VERSIONS_FILE):
    """Parse ``KEY="value"`` / ``KEY=value`` lines from the shell VERSIONS file."""
    values = {}
    line_re = re.compile(r'^\s*([A-Z0-9_]+)\s*=\s*"?([^"#\n]*)"?')
    with open(path) as f:
        for line in f:
            if line.lstrip().startswith("#"):
                continue
            m = line_re.match(line)
            if m:
                values[m.group(1)] = m.group(2).strip()
    return values


V = load_versions()


# ---------------------------------------------------------------------------
# One row per product. `family` selects which checks run (see the test files).
# Keys ending in `_key` point into VERSIONS. Everything else is a flag/value
# that replaces a nested bash conditional.
# ---------------------------------------------------------------------------
PRODUCTS = {
    # --- Percona Server -----------------------------------------------------
    "ps56": {"family": "ps", "ver_key": "PS56_VER", "rev_key": "PS56_REV", "tokudb": True},
    "ps57": {"family": "ps", "ver_key": "PS57_VER", "rev_key": "PS57_REV", "tokudb": True},
    "ps80": {"family": "ps", "ver_key": "PS80_VER", "rev_key": "PS80_REV",
             "pro_ver_key": "PS80_PRO_VER", "pro_rev_key": "PS80_PRO_REV", "mysql_shell": True},
    "ps81": {"family": "ps", "ver_key": "PS81_VER", "rev_key": "PS81_REV", "mysql_shell": True},
    "ps84": {"family": "ps", "ver_key": "PS84_VER", "rev_key": "PS84_REV",
             "pro_ver_key": "PS84_PRO_VER", "pro_rev_key": "PS84_PRO_REV", "mysql_shell": True},
    "ps97": {"family": "ps", "ver_key": "PS97_VER", "rev_key": "PS97_REV",
             "pro_ver_key": "PS97_PRO_VER", "pro_rev_key": "PS97_PRO_REV", "mysql_shell": True},
    "ps26": {"family": "ps", "ver_key": "PS26_VER", "rev_key": "PS26_REV", "mysql_shell": True},

    # --- Percona XtraDB Cluster --------------------------------------------
    "pxc56": {"family": "pxc", "ver_key": "PXC56_VER", "rev_key": "PXC56_REV",
              "innodb_key": "PXC56_INNODB", "wsrep_key": "PXC56_WSREP"},
    "pxc57": {"family": "pxc", "ver_key": "PXC57_VER", "rev_key": "PXC57_REV",
              "innodb_key": "PXC57_INNODB", "wsrep_key": "PXC57_WSREP"},
    "pxc80": {"family": "pxc", "ver_key": "PXC80_VER", "rev_key": "PXC80_REV",
              "innodb_key": "PXC80_INNODB", "wsrep_key": "PXC80_WSREP",
              "pro_ver_key": "PXC80PRO_VER", "pro_rev_key": "PXC80PRO_REV",
              "pro_innodb_key": "PXC80PRO_INNODB", "pro_wsrep_key": "PXC80PRO_WSREP"},
    "pxc84": {"family": "pxc", "ver_key": "PXC84_VER", "rev_key": "PXC84_REV",
              "innodb_key": "PXC84_INNODB", "wsrep_key": "PXC84_WSREP",
              "pro_ver_key": "PXC84PRO_VER", "pro_rev_key": "PXC84PRO_REV",
              "pro_innodb_key": "PXC84PRO_INNODB", "pro_wsrep_key": "PXC84PRO_WSREP"},
    "pxc97": {"family": "pxc", "ver_key": "PXC97_VER", "rev_key": "PXC97_REV",
              "innodb_key": "PXC97_INNODB", "wsrep_key": "PXC97_WSREP"},

    # --- Percona XtraBackup -------------------------------------------------
    "pxb23": {"family": "pxb", "ver_key": "PXB23_VER", "pkg_key": "PXB23_PKG_VER", "binaries": ["xtrabackup"]},
    "pxb24": {"family": "pxb", "ver_key": "PXB24_VER", "pkg_key": "PXB24_PKG_VER",
              "binaries": ["xtrabackup", "xbstream", "xbcloud", "xbcrypt"]},
    "pxb80": {"family": "pxb", "ver_key": "PXB80_VER", "pkg_key": "PXB80_PKG_VER",
              "pro_ver_key": "PXB80_PRO_VER", "pro_pkg_key": "PXB80_PRO_PKG_VER",
              "binaries": ["xtrabackup", "xbstream", "xbcloud", "xbcrypt"]},
    "pxb84": {"family": "pxb", "ver_key": "PXB84_VER", "pkg_key": "PXB84_PKG_VER",
              "pro_ver_key": "PXB84_PRO_VER", "pro_pkg_key": "PXB84_PRO_PKG_VER",
              "binaries": ["xtrabackup", "xbstream", "xbcloud", "xbcrypt"]},
    "pxb97": {"family": "pxb", "ver_key": "PXB97_VER", "rev_key": "PXB97_REV",
              "binaries": ["xtrabackup", "xbstream", "xbcloud", "xbcrypt"]},

    # --- Percona Toolkit ----------------------------------------------------
    "pt": {"family": "pt", "ver_key": "PT_VER", "binaries_file": "pt"},

    # --- PMM client ---------------------------------------------------------
    "pmm":    {"family": "pmm",  "ver_key": "PMM_VER"},
    "pmm2":   {"family": "pmm2", "ver_key": "PMM2_VER"},
    "pmm2-rc": {"family": "pmm2", "ver_key": "PMM2_RC_VER"},

    # --- ProxySQL -----------------------------------------------------------
    "proxysql":  {"family": "proxysql", "ver_key": "PROXYSQL_VER",
                  "binaries": ["proxysql", "proxysql-admin"]},
    "proxysql2": {"family": "proxysql", "ver_key": "PROXYSQL2_VER",
                  "binaries": ["proxysql", "proxysql-admin", "percona-scheduler-admin", "pxc_scheduler_handler"]},
    "proxysql3": {"family": "proxysql", "ver_key": "PROXYSQL3_VER",
                  "binaries": ["proxysql", "proxysql-admin", "percona-scheduler-admin", "pxc_scheduler_handler"]},

    "sysbench": {"family": "sysbench", "ver_key": "SYSBENCH_VER"},

    # --- Percona Backup for MongoDB ----------------------------------------
    "pbm": {"family": "pbm", "ver_key": "PBM_VER", "rev_key": "PBM_REV", "pkg_key": "PBM_PKG_VER"},

    # --- Percona Server for MongoDB ----------------------------------------
    "psmdb30": {"family": "psmdb", "ver_key": "PSMDB30_VER"},
    "psmdb32": {"family": "psmdb", "ver_key": "PSMDB32_VER"},
    "psmdb34": {"family": "psmdb", "ver_key": "PSMDB34_VER"},
    "psmdb36": {"family": "psmdb", "ver_key": "PSMDB36_VER"},
    "psmdb40": {"family": "psmdb", "ver_key": "PSMDB40_VER"},
    "psmdb42": {"family": "psmdb", "ver_key": "PSMDB42_VER"},
    "psmdb44": {"family": "psmdb", "ver_key": "PSMDB44_VER"},
    "psmdb50": {"family": "psmdb", "ver_key": "PSMDB50_VER"},

    "repo": {"family": "repo", "ver_key": "REPO_VER"},
}

# Regex fallbacks for the "innovation LTS" families (bash used ^ps9[0-9]$ etc.).
# Any psNN / pxcNN / pxbNN not listed explicitly above resolves through these.
_REGEX_PRODUCTS = [
    (re.compile(r"^ps9[0-9]$"),   {"family": "ps",  "ver_key": "PS_INN_LTS_VER",  "rev_key": "PS_INN_LTS_REV",  "mysql_shell": True}),
    (re.compile(r"^ps2[0-9]$"),   {"family": "ps",  "ver_key": "PS26_VER",        "rev_key": "PS26_REV",        "mysql_shell": True}),
    (re.compile(r"^pxc9[0-9]$"),  {"family": "pxc", "ver_key": "PXC_INN_LTS_VER", "rev_key": "PXC_INN_LTS_REV", "innodb_key": "PXC_INN_LTS_INNODB", "wsrep_key": "PXC_INN_LTS_WSREP"}),
    (re.compile(r"^pxb9[1-9]$"),  {"family": "pxb", "ver_key": "PXB_INN_LTS_VER", "pkg_key": "PXB_INN_LTS_PKG_VER", "binaries": ["xtrabackup", "xbstream", "xbcloud", "xbcrypt"]}),
]


def _row(product):
    if product in PRODUCTS:
        return PRODUCTS[product]
    for pattern, row in _REGEX_PRODUCTS:
        if pattern.match(product):
            return row
    raise KeyError("Unknown product {!r} (add a row to versions.PRODUCTS)".format(product))


def _release(ver):      # "8.4.13-13" -> "13"  (bash: ${VER#*-})
    return ver.split("-", 1)[1] if "-" in ver else ver


def spec(product, pro=False):
    """Resolve ``product`` (+ optional Pro build) into concrete version strings."""
    row = _row(product)

    def pick(base_key, pro_key):
        if pro and pro_key and row.get(pro_key):
            return V[row[pro_key]]
        return V[row[base_key]] if row.get(base_key) else ""

    ver = pick("ver_key", "pro_ver_key")
    result = {
        "product": product,
        "family": row["family"],
        "pro": pro,
        "version": ver,
        "release": _release(ver),
        "revision": pick("rev_key", "pro_rev_key"),
        "pkg_version": pick("pkg_key", "pro_pkg_key"),
        "innodb": pick("innodb_key", "pro_innodb_key"),
        "wsrep": pick("wsrep_key", "pro_wsrep_key"),
        "tokudb": row.get("tokudb", False),
        "mysql_shell": row.get("mysql_shell", False),
        "binaries": row.get("binaries", []),
        "binaries_file": row.get("binaries_file"),
    }
    return result
