# pytest package tests

These are the pytest port of the legacy `bats/` tests (the original bash tests
are archived under `bats/old/`). They run locally on the target host where the
Percona packages are installed and drive the system through plain `subprocess`
calls.

Explanation of files:

* `test_ps_admin_integration.py` - these tests need to be run when PS is installed
* `test_ps_admin_unit.py` - these tests can be run standalone (without server)
* `ps_admin_plugins.py` - helper functions for the ps-admin integration tests
* `test_mysql_init_scripts.py` - tests for mysql init scripts
* `test_pxc_init_scripts.py` - tests for pxc init scripts
* `test_mongo_init_scripts.py` - tests for mongo init scripts
* `test_ps_tokudb_admin_integration.py` - these tests need to be run when PS is installed
* `test_ps_tokudb_admin_unit.py` - these tests can be run standalone (without server)
* `tokudb_plugins.py` - helper functions for the ps_tokudb_admin integration tests
* `service_helpers.py` - shared init-system helpers (systemctl/service detection, etc.)
* `common.py` - shared subprocess helper and version/connection detection
* `conftest.py` - shared pytest fixtures

### Version / package checks (port of `version_check.sh` + `package_check.sh`)

* `versions.py` - single source of truth: parses the repo's `VERSIONS` file and
  maps each product (ps84, pxc97, pxb80, pt, ...) to its version data in the
  `PRODUCTS` table. Replaces the giant `if/elif` value-picking blocks.
* `pkg_helpers.py` - OS / package-manager probing (rpm vs deb, CentOS major
  version, arch, Amazon/SLES) used by the package checks.
* `test_version.py` - port of `version_check.sh` (reported `@@VERSION`,
  `@@VERSION_COMMENT`, wsrep, binary `--version`, ...).
* `test_package.py` - port of `package_check.sh` (installed-package assertions).

Each run targets ONE product; tests for other families skip themselves:

```bash
python3 -m pytest test_version.py --product ps84          # Percona Server 8.4
python3 -m pytest test_version.py --product ps84 --pro    # Pro build
python3 -m pytest test_package.py --product pxc97         # PXC 9.7 packages
python3 -m pytest test_version.py --product pt            # Percona Toolkit
```

To migrate a playbook, swap the shell call:

```yaml
# before
shell: /package-testing/version_check.sh ps84 {{ pro }} > version-check.log 2>&1
# after (pytest exits non-zero on failure, so register/failed_when still work)
shell: >
  cd /package-testing/pytest-tests &&
  python3 -m pytest -v test_version.py --product ps84 {{ '--pro' if pro == 'pro' else '' }}
  > version-check.log 2>&1
```

Environment variables for testrun customization (if not specified defaults are used):
* `CONNECTION` - specify a way for mysql client to connect and authorize to mysqld, example: `export CONNECTION="-S/run/mysqld/mysqld.sock"`
* `PS_ADMIN_BIN` - specify full path to ps-admin script, example: `export PS_ADMIN_BIN="/usr/bin/ps-admin"`
* `PS_TOKUDB_ADMIN_BIN` - specify full path to ps_tokudb_admin script, example: `export PS_TOKUDB_ADMIN_BIN="/usr/bin/ps_tokudb_admin"`

## Running

Install pytest and run a single file (mirrors how the Ansible jobs invoke them):

```bash
pip3 install pytest
python3 -m pytest -v test_ps_admin_unit.py
```
