"""AST-based architecture & constraint checker (Rules X-1, D-2, D-3/G-05, T-1/G-03).

Pure Python (stdlib only) so it runs fast inside `python manage.py test` and standalone.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

# Allowed local-module dependencies per architecture.md §6 (ADR-007).
# Note: scheduler -> moderation is intentionally NOT allowed until S7 (ADR-008 / G-02).
ALLOWED_IMPORTS: dict[str, set[str]] = {
    "shared_kernel": set(),
    "notifications": {"shared_kernel"},
    "accounts": {"shared_kernel", "notifications"},
    "listings": {"shared_kernel", "accounts", "notifications"},
    "messaging": {"shared_kernel", "accounts", "listings", "notifications"},
    "escrow": {"shared_kernel", "accounts", "listings", "notifications"},
    "moderation": {"shared_kernel", "accounts", "listings", "escrow", "notifications"},
    "scheduler": {"shared_kernel", "listings", "escrow", "notifications"},
    "web": {
        "shared_kernel",
        "config",  # web may access wired facades/ports via config.wiring
        "accounts",
        "listings",
        "messaging",
        "escrow",
        "moderation",
    },
    # Composition root may wire all modules
    "config": {
        "shared_kernel",
        "accounts",
        "listings",
        "messaging",
        "escrow",
        "moderation",
        "notifications",
        "scheduler",
        "web",
    },
}

ALL_MODULES: set[str] = set(ALLOWED_IMPORTS.keys())

# Files explicitly permitted to call system wall-clock functions (Rule T-1 / G-03)
CLOCK_ALLOWLIST_SUFFIXES = (
    "shared_kernel/clock.py",
)

FORBIDDEN_CLOCK_CALLS = {
    ("timezone", "now"),
    ("datetime", "now"),
    ("datetime", "utcnow"),
    ("date", "today"),
    ("time", "time"),
}


@dataclass(frozen=True)
class BoundaryViolation:
    rule: str
    file_path: str
    line: int
    detail: str


def _iter_imported_targets(tree: ast.AST) -> list[tuple[int, str]]:
    targets: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                targets.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom) and node.module:
            targets.append((node.lineno, node.module))
    return targets


def _check_cross_module_fk(
    tree: ast.AST, module_name: str, rel_str: str
) -> list[BoundaryViolation]:
    """Rule D-3 / G-05: forbid ForeignKey('other_module.Model') across module boundaries."""
    violations: list[BoundaryViolation] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func_name = ""
        if isinstance(node.func, ast.Name):
            func_name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            func_name = node.func.attr
        if func_name not in ("ForeignKey", "OneToOneField", "ManyToManyField"):
            continue
        first_arg = node.args[0] if node.args else None
        if first_arg is None:
            for kw in node.keywords:
                if kw.arg == "to":
                    first_arg = kw.value
                    break
        if isinstance(first_arg, ast.Constant) and isinstance(first_arg.value, str):
            target_str = first_arg.value
            if "." in target_str:
                target_app = target_str.split(".", 1)[0]
                if target_app in ALL_MODULES and target_app != module_name:
                    violations.append(
                        BoundaryViolation(
                            rule="D-3/G-05",
                            file_path=rel_str,
                            line=node.lineno,
                            detail=(
                                f"Cross-module {func_name}('{target_str}') from '{module_name}' "
                                "is forbidden; store a plain integer id column instead."
                            ),
                        )
                    )
    return violations


def _check_clock_rule(
    tree: ast.AST, module_name: str, rel_str: str
) -> list[BoundaryViolation]:
    """Rule T-1 / G-03: module code must use injected Clock, not wall-clock or auto_now."""
    if module_name == "config":
        return []
    normalized = rel_str.replace("\\", "/")
    if any(normalized.endswith(suffix) for suffix in CLOCK_ALLOWLIST_SUFFIXES):
        return []

    violations: list[BoundaryViolation] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            # Check timezone.now(), datetime.now(), etc.
            if isinstance(node.func, ast.Attribute) and isinstance(
                node.func.value, ast.Name
            ):
                pair = (node.func.value.id, node.func.attr)
                if pair in FORBIDDEN_CLOCK_CALLS:
                    violations.append(
                        BoundaryViolation(
                            rule="T-1",
                            file_path=rel_str,
                            line=node.lineno,
                            detail=(
                                f"Forbidden wall-clock call '{pair[0]}.{pair[1]}()'; "
                                "use the injected Clock port instead."
                            ),
                        )
                    )
            # Check auto_now=True / auto_now_add=True in Django model fields
            for kw in node.keywords:
                if kw.arg in ("auto_now", "auto_now_add") and isinstance(
                    kw.value, ast.Constant
                ) and kw.value.value is True:
                    violations.append(
                        BoundaryViolation(
                            rule="T-1",
                            file_path=rel_str,
                            line=node.lineno,
                            detail=(
                                f"Forbidden '{kw.arg}=True' on model field; "
                                "pass timestamps explicitly from Clock."
                            ),
                        )
                    )
    return violations


def check_project_boundaries(
    project_root: Path,
    allowed_imports: dict[str, set[str]] | None = None,
) -> list[BoundaryViolation]:
    """Scan all local module packages under project_root and return any violations."""
    rules = allowed_imports if allowed_imports is not None else ALLOWED_IMPORTS
    violations: list[BoundaryViolation] = []

    for module_name, allowed_targets in rules.items():
        mod_dir = project_root / module_name
        if not mod_dir.is_dir():
            continue
        for py_file in sorted(mod_dir.rglob("*.py")):
            # Skip Django migration files
            if "migrations" in py_file.parts:
                continue
            rel_str = py_file.relative_to(project_root).as_posix()
            source = py_file.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=rel_str)

            # 1. X-1 & D-2 import checks
            for lineno, full_target in _iter_imported_targets(tree):
                parts = full_target.split(".")
                target_root = parts[0]
                if target_root not in ALL_MODULES or target_root == module_name:
                    continue

                if target_root not in allowed_targets:
                    violations.append(
                        BoundaryViolation(
                            rule="X-1",
                            file_path=rel_str,
                            line=lineno,
                            detail=(
                                f"Module '{module_name}' is not allowed to import "
                                f"'{full_target}' (allowed: {sorted(allowed_targets)})."
                            ),
                        )
                    )
                elif module_name != "config" and len(parts) >= 2 and parts[1] == "models":
                    violations.append(
                        BoundaryViolation(
                            rule="D-2",
                            file_path=rel_str,
                            line=lineno,
                            detail=(
                                f"Module '{module_name}' must not import private persistence "
                                f"module '{full_target}'; use '{target_root}.api' or a port."
                            ),
                        )
                    )

            # 2. D-3 / G-05 cross-module ForeignKey check
            violations.extend(_check_cross_module_fk(tree, module_name, rel_str))

            # 3. T-1 wall-clock check
            violations.extend(_check_clock_rule(tree, module_name, rel_str))

    return violations
