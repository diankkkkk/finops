"""Every name the app's module-level functions use must actually resolve.

A closure can read its enclosing function's imports; lift it to module level and those names silently
disappear. Nothing catches it at import time and no unit test that patches the function ever runs the body —
so the failure surfaces on the deployment, mid-request, as a ``NameError`` inside a governed write. That
happened twice while moving the verdict writer out of the hooks factory: once for the Lakebase connection and
once for the screen/ownership readers, each time breaking the write for real customers.

So this imports the module and resolves every module-level function's free variables the way Python will.

Run: ``python3 -m pytest modules/kyc/tests/test_kyc_app_imports.py``.
"""
from __future__ import annotations

import ast
import builtins
from pathlib import Path

import pytest

# Every module whose functions run only in a deployment — an app request or a job — where an unresolved name
# surfaces as a mid-run failure rather than a test error. The orchestration modules belong here for the same
# reason the app ones do: a helper that reads a name its CALLER has, not itself, raises NameError only when
# the branch is reached, and that branch may be the one that puts a case in front of a reviewer.
_APP_MODULES = ("app/main.py", "app/reviews.py", "app/documents.py", "review_work_list.py",
                "orchestration/re_cdd.py", "orchestration/batch_onboard.py",
                "orchestration/refresh_cohort.py", "agent/suspend_batch.py", "agent/headless_graph.py",
                "agent/review.py", "persist_live.py", "persist_batch.py")


def _module_bindings(tree: ast.Module) -> set[str]:
    """Everything the module itself defines at top level: defs, classes, imports, assignments."""
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((a.asname or a.name).split(".")[0] for a in node.names)
    return names


def _bound_inside(node) -> set[str]:
    """Names the function itself binds: arguments, assignments, imports, comprehensions, nested defs.

    Nested definitions count as bindings, and their bodies are NOT descended into — a closure legitimately
    reads its parent's locals, which is exactly the case this check does not apply to.
    """
    bound: set[str] = set()
    for child in ast.iter_child_nodes(node):
        _collect_bindings(child, bound)
    for a in getattr(node.args, "args", []) + getattr(node.args, "kwonlyargs", []):
        bound.add(a.arg)
    for a in (node.args.vararg, node.args.kwarg):
        if a:
            bound.add(a.arg)
    return bound


def _collect_bindings(node, bound: set[str]) -> None:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        bound.add(node.name)
        return                                  # its body is its own scope
    if isinstance(node, ast.Lambda):
        return                                  # likewise, and its parameters are not this scope's
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        bound.update((a.asname or a.name).split(".")[0] for a in node.names)
    elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
        bound.add(node.id)
    elif isinstance(node, ast.ExceptHandler) and node.name:
        bound.add(node.name)
    elif isinstance(node, (ast.Global, ast.Nonlocal)):
        bound.update(node.names)
    for child in ast.iter_child_nodes(node):
        _collect_bindings(child, bound)


def _loads_outside_nested_defs(node) -> set[str]:
    """Names the function's OWN body reads, skipping nested definitions (their scope, not this one)."""
    used: set[str] = set()

    def walk(n):
        for child in ast.iter_child_nodes(n):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Load):
                used.add(child.id)
            walk(child)

    walk(node)
    return used


@pytest.mark.parametrize("rel", _APP_MODULES)
def test_every_module_level_function_resolves_the_names_it_uses(rel):
    path = Path(__file__).parents[1] / "kyc" / rel
    if not path.exists():
        pytest.skip(f"{rel} does not exist")
    tree = ast.parse(path.read_text())
    module_names = _module_bindings(tree) | set(dir(builtins))
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        missing = sorted(_loads_outside_nested_defs(node) - _bound_inside(node) - module_names)
        assert not missing, (
            f"{rel}::{node.name} reads {missing}, which nothing binds — a closure moved to module level "
            f"without its imports. This raises NameError on the deployment, inside the request.")


def test_the_app_module_imports_cleanly():
    """The cheapest possible smoke test, and it would have caught neither NameError — kept as the floor."""
    import kyc.app.main  # noqa: F401
