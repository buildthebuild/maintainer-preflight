"""Offline, dependency-free repository readiness checker."""
import argparse
import json
from pathlib import Path
import sys

CHECKS = {
    "readme": ("README.md", "README.rst", "README"),
    "license": ("LICENSE", "LICENSE.md", "COPYING", "LICENSE.txt"),
    "contributing": ("CONTRIBUTING.md", ".github/CONTRIBUTING.md", "docs/CONTRIBUTING.md"),
    "security": ("SECURITY.md", ".github/SECURITY.md", "docs/SECURITY.md"),
    "changelog": ("CHANGELOG.md", "CHANGES.md", "HISTORY.md"),
}

def audit(root):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("repository root must be an existing directory")
    findings = []
    def present(path):
        candidate = root / path
        try:
            return candidate.resolve().is_relative_to(root) and candidate.is_file() and candidate.stat().st_size > 0
        except OSError:
            return False
    for name, paths in CHECKS.items():
        match = next((p for p in paths if present(p)), None)
        findings.append({"id": name, "status": "pass" if match else "missing",
            "severity": "required" if name in {"readme", "license"} else "recommended",
            "detail": match or "Add one of: " + ", ".join(paths)})
    workflow_dir = root / ".github" / "workflows"
    workflows = sorted(p.relative_to(root).as_posix() for p in workflow_dir.glob("*")
                       if p.suffix in {".yaml", ".yml"} and present(p.relative_to(root)))
    findings.append({"id": "ci", "status": "pass" if workflows else "missing",
                    "severity": "recommended",
                    "detail": ", ".join(workflows) or "Add automated tests in CI"})
    return {"schema_version": 1, "findings": findings,
            "required_missing": sum(f["status"] == "missing" and f["severity"] == "required" for f in findings),
            "recommended_missing": sum(f["status"] == "missing" and f["severity"] == "recommended" for f in findings)}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    parser.add_argument("--strict", action="store_true", help="fail on missing recommended checks too")
    args = parser.parse_args(argv)
    try:
        report = audit(args.root)
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        for finding in report["findings"]:
            print(f'{finding["status"].upper():7} {finding["id"]:14} {finding["detail"]}')
        print(f'Required missing: {report["required_missing"]}; recommended missing: {report["recommended_missing"]}')
    return int(bool(report["required_missing"] or (args.strict and report["recommended_missing"])))

if __name__ == "__main__":
    sys.exit(main())
