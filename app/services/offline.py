"""Offline Python analysis. Never import or execute submitted source."""

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

from app.services.code_quality import analyze_code_quality
from app.services.shortest_paths import plan_repairs

RULES = "F,B,SIM,C4,PIE,RET,RUF,PLE,PLW,E711,E712"
LIMIT = "Static checks only. Test the result against your expected outputs."


def lint(code, fix=False):
    exe = Path(sys.executable).with_name(
        "ruff.exe" if sys.platform == "win32" else "ruff"
    )
    args = [
        str(exe),
        "check",
        "--isolated",
        "--no-cache",
        "--select",
        RULES,
        "--fix" if fix else "--output-format=json",
        "-",
    ]
    try:
        run = subprocess.run(
            args,
            input=code,
            capture_output=True,
            timeout=8,
            encoding="utf-8",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(
            "Local Ruff unavailable. Check requirements.txt or try a smaller snippet."
        ) from exc
    if run.returncode not in (0, 1):
        raise ValueError("Local lint failed. Check the installed Ruff version.")
    return run.stdout if fix else json.loads(run.stdout)


def syntax_fix(code):
    changes = []
    for _ in range(10):
        try:
            compile(code, "<snippet>", "exec", dont_inherit=True)
            return code, changes
        except SyntaxError as err:
            lines = code.split("\n")
            i = (err.lineno or 1) - 1
            msg = f"SyntaxError on line {i + 1}: {err.msg}"
            if not 0 <= i < len(lines):
                raise ValueError(msg)
            before = lines[i]
            after = before
            if "expected ':'" in err.msg:
                pos = err.offset - 1
                after = before[:pos] + ":" + before[pos:]
            elif (
                "was never closed" in err.msg
                and i == len(code.rstrip().split("\n")) - 1
                and "#" not in before
            ):
                close = {"(": ")", "[": "]", "{": "}"}.get(before[err.offset - 1])
                if close:
                    after += close
            elif re.fullmatch(r"\s*(if|elif|while)\s+\w+\s*=\s*[^=:#]+:\s*", before):
                after = before.replace("=", "==", 1)
            if after == before:
                raise ValueError(
                    msg + ". Check the statement and surrounding indentation."
                )
            changes.append(f"{msg} · {before.strip()[:100]} → {after.strip()[:100]}")
            lines[i] = after
            code = "\n".join(lines)
    raise ValueError("Too many syntax errors. Try a smaller section.")


def hazards(code):
    for line, divisor, call in division_cases(code):
        yield (
            line,
            "Zero divisor in direct call",
            f"{call} binds {divisor} to 0. Successful integer division requires {divisor} != 0.",
            "Guard zero before dividing and define the fallback.",
        )
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.BinOp) and isinstance(
            node.op, (ast.Div, ast.FloorDiv, ast.Mod)
        ):
            if (
                isinstance(node.left, ast.Constant)
                and type(node.left.value) in (int, float)
                and isinstance(node.right, ast.Constant)
                and node.right.value == 0
            ):
                yield (
                    node.lineno,
                    "Zero denominator",
                    "Numeric division or remainder requires a nonzero divisor. The literal divisor equals zero.",
                    "Check the divisor and handle zero explicitly.",
                )
        if isinstance(node, ast.Subscript) and isinstance(
            node.value, (ast.List, ast.Tuple)
        ):
            index = node.slice
            if (
                isinstance(index, ast.Constant)
                and type(index.value) is int
                and not any(isinstance(x, ast.Starred) for x in node.value.elts)
                and index.value >= len(node.value.elts)
            ):
                yield (
                    node.lineno,
                    "Index out of bounds",
                    f"Index {index.value} must be less than sequence length {len(node.value.elts)}.",
                    "Check the intended index or guard against a short sequence.",
                )


def scan(code):
    diagnostics = lint(code)
    plan = plan_repairs(code)
    extra = list(plan.findings)
    for d in diagnostics:
        rule = d["code"]
        if rule in ("F401", "F841"):
            continue  # already covered by Pyflakes
        extra.append(
            dict(
                line=d["location"]["row"],
                category="lint",
                title=f"{rule} · {d['message']}",
                severity="High" if rule in ("F821", "F823") else "Medium",
                explanation=d["message"],
                why_problem=f"Python lint rule {rule}",
                suggested_improvement=(d.get("fix") or {}).get(
                    "message", "Review this expression and its bindings."
                ),
            )
        )
    for line, title, reason, tip in hazards(code):
        extra.append(
            dict(
                line=line,
                title=title,
                severity="Critical",
                category="runtime",
                explanation=reason,
                why_problem="Fails if evaluated with these operands.",
                suggested_improvement=tip,
            )
        )
    return analyze_code_quality(code, extra_issues=extra), diagnostics, plan


def branch(label, *children):
    return {"label": label, "children": list(children)}


def review(original):
    source = original
    if "&#x20;" in source and source.count("\\\n") >= 3:
        source = re.sub(r"\\$", "", source, flags=re.M).replace("&#x20;", " ")
        source = re.sub(r"\\([_*:#])", r"\1", source)
    code, syntax = syntax_fix(source)
    report, diagnostics, plan = scan(code)
    guarded, guards = guard_divisions(plan.apply(code))
    fixed = (
        lint(guarded, fix=True)
        if any((d.get("fix") or {}).get("applicability") == "safe" for d in diagnostics)
        else guarded
    )
    try:
        compile(fixed, "<repair>", "exec", dont_inherit=True)
    except SyntaxError:
        fixed = guarded = code
        guards = []
        plan = None
    after = scan(fixed)[0] if fixed != code else report
    changes = syntax + guards
    proofs = []
    if source != original:
        changes.insert(0, "Removed escaped Markdown line endings and indentation.")
    if plan and plan.edits:
        changes.append(
            "Dijkstra repair assumes zero-based vertices, directed edges and strictly positive weights."
        )
        changes.extend(
            f"L{i['line']} · {i['suggested_improvement']}" for i in plan.findings
        )
        proofs.extend(plan.proofs)
    if syntax:
        proofs.append(
            "Assume the original compiles. Python rejected it: "
            + syntax[0].split(" · ")[0]
            + ". This contradicts successful compilation. The proposed source compiles."
        )
    if fixed != guarded:
        changes.append("Applied Ruff safe fixes and recompiled the result.")
    for item in report["detected_issues"]:
        if item["category"] == "runtime":
            if item["title"] == "Zero divisor in direct call" and any(
                g.startswith(f"L{item['line']} ") for g in guards
            ):
                proofs.append(
                    f"Assume the original call returns a quotient. {item['explanation']} "
                    "Contradiction. Assume the revised call reaches division. The zero branch "
                    "returns None first, contradicting reachability. This proves avoidance for this call only."
                )
                continue
            proofs.append(
                f"Line {item['line']}: assume this operation succeeds with the literal operands. "
                + item["explanation"]
                + " Contradiction. This requires manual repair."
            )
    if not proofs:
        proofs.append(
            "No contradiction established. A lint warning alone cannot prove incorrect behavior."
        )
    evidence = []
    goals = []
    for item in report["detected_issues"][:100]:
        label = f"L{item['line']} · {item['title']}"
        action = next(
            (
                g
                for g in guards
                if g.startswith(f"L{item['line']} ") and item["category"] == "runtime"
            ),
            item["suggested_improvement"],
        )
        evidence.append(branch(label, branch(item["explanation"], branch(action))))
        goals.append(
            branch(
                item["suggested_improvement"],
                branch(label, branch(item["explanation"])),
            )
        )
    if guards:
        goals.insert(
            0,
            branch(
                "Avoid division on zero",
                *[
                    branch(g, branch("The guard exits before division."))
                    for g in guards
                ],
            ),
        )
    report["repair"] = dict(
        original_code=original,
        improved_code=fixed,
        improvements_made=changes,
        explanation=(
            "Proposed changes. " if changes else "No automatic edit available. "
        )
        + LIMIT,
        syntax_changes=syntax,
        proofs=proofs,
        remaining=after["detected_issues"],
        after_score=after["quality_score"],
        forward=branch(
            "Source → findings → actions",
            *map(branch, syntax),
            *evidence,
            branch(f"Recheck · {after['total_issues']} findings"),
        ),
        backward=branch(
            "Goal → required checks → evidence",
            branch(
                "Compilable Python", branch("Candidate compiled"), *map(branch, syntax)
            ),
            *goals,
        ),
    )
    return report


def chat_reply(message):
    match = re.search(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", message, re.S | re.I)
    code = match[1] if match else message
    if (
        not match
        and "\n" not in code
        and re.match(r"(?i)(explain|what|how|why|help|hello|hi)\b", code)
    ):
        if "typeerror" in code.lower():
            return "TypeError means an operation received an incompatible type. For example, 1 + '2' mixes int and str. Use 1 + int('2') for arithmetic or str(1) + '2' for text."
        return "Paste Python source directly or inside a fenced Python block for local debugging."
    try:
        result = review(code)
    except (ValueError, RecursionError) as err:
        return str(err) + "\nPaste just the Python source for a local check."
    repair = result["repair"]
    lines = [
        f"Python · {result['quality_score']}/100 · {result['total_issues']} findings",
        *repair["improvements_made"],
        *repair["proofs"][:4],
        repair["explanation"],
    ]
    if repair["improvements_made"]:
        lines.append("```python\n" + repair["improved_code"] + "\n```")
    lines.extend(
        f"L{i['line']} · {i['title']} — {i['suggested_improvement']}"
        for i in repair["remaining"][:10]
    )
    lines.append("Open Code Quality for the full report and both reasoning trees.")
    return "\n\n".join(lines)


def division_cases(code):
    """Recognize direct numeric calls to a simple, unannotated quotient function."""
    module = ast.parse(code)
    for func, statement in zip(module.body, module.body[1:]):
        if not isinstance(func, ast.FunctionDef) or func.decorator_list or func.returns:
            continue
        args = func.args
        if (
            len(args.args) != 2
            or args.posonlyargs
            or args.kwonlyargs
            or args.vararg
            or args.kwarg
        ):
            continue
        if len(func.body) != 1 or not isinstance(func.body[0], ast.Return):
            continue
        expr = func.body[0].value
        if not isinstance(expr, ast.BinOp) or not isinstance(expr.op, ast.Div):
            continue
        a, b = [arg.arg for arg in args.args]
        if not (
            isinstance(expr.left, ast.Name)
            and expr.left.id == a
            and isinstance(expr.right, ast.Name)
            and expr.right.id == b
        ):
            continue
        if not isinstance(statement, (ast.Expr, ast.Assign)):
            continue
        call = statement.value
        if (
            isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name)
            and call.func.id == "print"
            and len(call.args) == 1
        ):
            call = call.args[0]
        if not (
            isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name)
            and call.func.id == func.name
            and len(call.args) == 2
            and not call.keywords
        ):
            continue
        if (
            all(isinstance(x, ast.Constant) and type(x.value) is int for x in call.args)
            and call.args[1].value == 0
        ):
            yield func.body[0].lineno, b, ast.unparse(call)


def guard_divisions(code):
    lines = code.split("\n")
    changes = []
    for line, divisor, call in reversed(list(division_cases(code))):
        raw = lines[line - 1]
        indent = raw[: len(raw) - len(raw.lstrip())]
        if not indent or not raw.lstrip().startswith("return "):
            continue
        lines.insert(
            line - 1, f"{indent}if {divisor} == 0:\n{indent}{indent}return None"
        )
        changes.append(
            f"L{line} · {call} now returns None for a zero divisor. Confirm callers accept None."
        )
    return "\n".join(lines), changes
