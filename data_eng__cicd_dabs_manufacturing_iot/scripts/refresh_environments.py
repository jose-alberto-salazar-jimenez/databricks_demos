"""Point the demo at a new pair of demo workspaces.

Demo workspaces are temporary, so their URLs (and usually the service principals) change between demos.
This script reads the values currently in databricks.yml and replaces each one in databricks.yml,
README.md and docs/*.md, so the bundle and every link in the docs move together.

Run from the bundle root:

    python scripts/refresh_environments.py            # show the current values and where they appear
    python scripts/refresh_environments.py \
        --dev-host https://<new-dev>.cloud.databricks.com/ --prod-host https://<new-prod>.cloud.databricks.com/ \
        --dev-sp <dev application id> --prod-sp <prod application id>

Every option is optional: pass only what changed. Values outside the repository (GitHub environment
secrets, grants, CLI login) cannot be changed here; the script prints them as next steps.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"

# option name -> description (order = output order)
SETTINGS = {
    "dev_host": "dev workspace URL",
    "prod_host": "prod workspace URL",
    "dev_sp": "dev service principal (application ID)",
    "prod_sp": "prod service principal (application ID)",
    "dev_catalog": "dev catalog",
    "prod_catalog": "prod catalog",
    "warehouse": "SQL warehouse name (looked up in each workspace)",
}


def target_files(root: Path) -> list[Path]:
    """Files that carry environment values: the bundle definition and the docs."""
    return [root / "databricks.yml", root / "README.md", *sorted((root / "docs").glob("*.md"))]


def current_values(root: Path) -> dict[str, str | None]:
    """Read the values in use from databricks.yml (the single source of truth)."""
    text = (root / "databricks.yml").read_text()
    cfg = yaml.safe_load(text)
    targets = cfg["targets"]
    # The dev service principal is not part of the dev target (dev runs as the deployer); it is
    # recorded in the comment of the dev target so that this script and the tests can find it.
    dev_sp = re.search(r"dev service principal (" + UUID + ")", text)
    return {
        "dev_host": targets["dev"]["workspace"]["host"],
        "prod_host": targets["prod"]["workspace"]["host"],
        "dev_sp": dev_sp.group(1) if dev_sp else None,
        "prod_sp": targets["prod"]["run_as"]["service_principal_name"],
        "dev_catalog": targets["dev"]["variables"]["catalog"],
        "prod_catalog": targets["prod"]["variables"]["catalog"],
        "warehouse": cfg["variables"]["warehouse_id"]["lookup"]["warehouse"],
    }


def _normalize(key: str, value: str) -> str:
    value = value.strip()
    if key.endswith("_host"):
        if not re.fullmatch(r"https://[A-Za-z0-9.-]+/?", value):
            raise ValueError(f"{key}: expected a workspace URL like https://<name>.cloud.databricks.com/, got {value!r}")
        return value.rstrip("/") + "/"
    if key.endswith("_sp") and not re.fullmatch(UUID, value):
        raise ValueError(f"{key}: expected an application ID (UUID), got {value!r}")
    if key.endswith("_catalog") and not re.fullmatch(r"[A-Za-z0-9_]+", value):
        raise ValueError(f"{key}: expected a catalog name (letters, digits, underscores), got {value!r}")
    return value


def _pattern(key: str, value: str) -> str:
    # Hosts are matched without the trailing slash so both forms are replaced;
    # the lookarounds stop a value from matching inside a longer name.
    if key.endswith("_host"):
        value = value.rstrip("/")
    return r"(?<![\w.-])" + re.escape(value) + r"(?![\w-])"


def replace_values(root: Path, old: dict, new: dict) -> dict[Path, int]:
    """Replace every old value with its new value in one pass (no chained replacements)."""
    pairs = {k: (old[k], new[k]) for k in new if old.get(k) and old[k] != new[k]}
    if not pairs:
        return {}
    replacement = {}
    for key, (before, after) in pairs.items():
        if key.endswith("_host"):
            before, after = before.rstrip("/"), after.rstrip("/")
        replacement[before] = after
    regex = re.compile("|".join(_pattern(k, v) for k, (v, _) in pairs.items()))
    changed = {}
    for path in target_files(root):
        text = path.read_text()
        updated, count = regex.subn(lambda m: replacement[m.group(0)], text)
        if count:
            path.write_text(updated)
            changed[path] = count
    return changed


def next_steps(values: dict) -> str:
    return f"""
Next steps outside the repository (see docs/github_setup.md):
  1. GitHub > Settings > Environments: update the secrets
       dev : DATABRICKS_HOST={values['dev_host']}  DATABRICKS_CLIENT_ID={values['dev_sp']}  DATABRICKS_CLIENT_SECRET=<dev OAuth secret>
       prod: DATABRICKS_HOST={values['prod_host']}  DATABRICKS_CLIENT_ID={values['prod_sp']}  DATABRICKS_CLIENT_SECRET=<prod OAuth secret>
  2. Grants (SQL editor of each workspace, as catalog owner):
       GRANT USE CATALOG, CREATE SCHEMA ON CATALOG {values['dev_catalog']} TO `{values['dev_sp']}`;
       GRANT USE CATALOG, CREATE SCHEMA ON CATALOG {values['prod_catalog']} TO `{values['prod_sp']}`;
     and CAN USE on the warehouse named '{values['warehouse']}' in each workspace.
  3. CLI login:  databricks auth login --host {values['dev_host']}
  4. Check:      pytest -q && databricks bundle validate --strict --target dev
  5. Commit and push the changed files."""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for key, help_text in SETTINGS.items():
        parser.add_argument("--" + key.replace("_", "-"), dest=key, help=f"new {help_text}")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="bundle root (default: this bundle)")
    args = parser.parse_args(argv)
    root = args.root.resolve()

    old = current_values(root)
    try:
        new = {k: _normalize(k, v) for k in SETTINGS if (v := getattr(args, k)) is not None}
    except ValueError as err:
        parser.error(str(err))

    if not new:
        print("Current environment values (from databricks.yml):")
        for key, help_text in SETTINGS.items():
            value = old[key]
            where = [p.relative_to(root).as_posix() for p in target_files(root)
                     if value and re.search(_pattern(key, value), p.read_text())]
            print(f"  --{key.replace('_', '-'):<13} {value}  ({help_text}; in {', '.join(where) or 'no file'})")
        print("\nPass the options that changed to replace them everywhere.")
        return 0

    changed = replace_values(root, old, new)
    if not changed:
        print("Nothing to change: the values passed are already in use.")
    for path, count in changed.items():
        print(f"updated {path.relative_to(root).as_posix()}: {count} replacement(s)")
    print(next_steps({**old, **new}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
