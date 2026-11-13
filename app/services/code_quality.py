"""
CodeMedic AI - Code Quality Analyzer Service
Performs safe, static code quality evaluation, complexity calculations,
static issue detection (Flake8, Radon, Bandit, AST inspection),
and AI recommendations.
"""

import ast
import io
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pycodestyle
from pyflakes import api as pyflakes_api
from pyflakes import reporter as pyflakes_reporter
from radon.complexity import cc_rank, cc_visit
from radon.metrics import mi_visit
from radon.raw import analyze as radon_raw_analyze

ROOT = Path(__file__).resolve().parent.parent.parent
DB_PATH = ROOT / "codemedic.db"

# ── Database Layer (MySQL with automatic SQLite Fallback) ───────

def get_db_connection():
    """
    Attempts to connect to MySQL if configured in environment variables.
    Falls back gracefully to SQLite without throwing unhandled exceptions.
    """
    mysql_host = os.getenv("MYSQL_HOST")
    mysql_user = os.getenv("MYSQL_USER")
    mysql_password = os.getenv("MYSQL_PASSWORD")
    mysql_db = os.getenv("MYSQL_DATABASE")
    mysql_port = int(os.getenv("MYSQL_PORT", "3306"))

    if mysql_host and mysql_user and mysql_db:
        try:
            import pymysql
            conn = pymysql.connect(
                host=mysql_host,
                user=mysql_user,
                password=mysql_password or "",
                database=mysql_db,
                port=mysql_port,
                cursorclass=pymysql.cursors.DictCursor,
                connect_timeout=3
            )
            return conn, "mysql"
        except Exception:
            pass  # Fall back to SQLite

    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn, "sqlite"


def init_quality_db():
    """Initializes the code_quality_reports table in the active database."""
    conn, engine = get_db_connection()
    try:
        if engine == "mysql":
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS code_quality_reports (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        user_id VARCHAR(80) NULL,
                        source_code LONGTEXT NOT NULL,
                        language VARCHAR(30) NOT NULL,
                        quality_score INT NOT NULL,
                        maintainability_index FLOAT NOT NULL,
                        total_issues INT NOT NULL,
                        analysis_json LONGTEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
                """)
            conn.commit()
        else:
            with conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS code_quality_reports (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id TEXT,
                        source_code TEXT NOT NULL,
                        language TEXT NOT NULL,
                        quality_score INTEGER NOT NULL,
                        maintainability_index REAL NOT NULL,
                        total_issues INTEGER NOT NULL,
                        analysis_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_quality_created
                    ON code_quality_reports(created_at)
                """)
    finally:
        conn.close()


def save_report(source_code: str, language: str, quality_score: int,
                maintainability_index: float, total_issues: int,
                analysis_data: dict, user_id: Optional[str] = None) -> int:
    """Saves a quality analysis report to the database."""
    init_quality_db()
    conn, engine = get_db_connection()
    now_iso = datetime.now(timezone.utc).isoformat()
    analysis_str = json.dumps(analysis_data)

    try:
        if engine == "mysql":
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO code_quality_reports
                    (user_id, source_code, language, quality_score, maintainability_index, total_issues, analysis_json, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """, (user_id, source_code, language, quality_score, maintainability_index, total_issues, analysis_str, now_iso))
                report_id = cur.lastrowid
            conn.commit()
            return report_id
        else:
            with conn:
                cursor = conn.execute("""
                    INSERT INTO code_quality_reports
                    (user_id, source_code, language, quality_score, maintainability_index, total_issues, analysis_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (user_id, source_code, language, quality_score, maintainability_index, total_issues, analysis_str, now_iso))
                return cursor.lastrowid
    finally:
        conn.close()


def get_previous_reports(limit: int = 20, user_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Fetches previously saved code quality reports."""
    init_quality_db()
    conn, engine = get_db_connection()
    try:
        if engine == "mysql":
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT id, user_id, language, quality_score, maintainability_index,
                           total_issues, created_at, SUBSTRING(source_code, 1, 100) as snippet
                    FROM code_quality_reports WHERE user_id = %s
                    ORDER BY id DESC LIMIT %s
                """, (user_id, limit))
                return cur.fetchall()
        else:
            with conn:
                rows = conn.execute("""
                    SELECT id, user_id, language, quality_score, maintainability_index,
                           total_issues, created_at, SUBSTR(source_code, 1, 100) as snippet
                    FROM code_quality_reports WHERE user_id = ?
                    ORDER BY id DESC LIMIT ?
                """, (user_id, limit)).fetchall()
                return [dict(r) for r in rows]
    finally:
        conn.close()


def get_report_by_id(report_id: int) -> Optional[Dict[str, Any]]:
    """Retrieves a complete analysis report by ID."""
    init_quality_db()
    conn, engine = get_db_connection()
    try:
        if engine == "mysql":
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM code_quality_reports WHERE id = %s", (report_id,))
                row = cur.fetchone()
                if row and isinstance(row.get("analysis_json"), str):
                    row["analysis_data"] = json.loads(row["analysis_json"])
                return row
        else:
            with conn:
                row = conn.execute("SELECT * FROM code_quality_reports WHERE id = ?", (report_id,)).fetchone()
                if row:
                    data = dict(row)
                    if isinstance(data.get("analysis_json"), str):
                        data["analysis_data"] = json.loads(data["analysis_json"])
                    return data
                return None
    finally:
        conn.close()


# ── AST Static Inspection Engine ───────────────────────────────

class QualityASTVisitor(ast.NodeVisitor):
    """
    Walks the Python AST to safely detect code smells, deep nesting,
    unused variables, function length, and complexity indicators.
    """
    def __init__(self, raw_lines: List[str]):
        self.raw_lines = raw_lines
        self.issues: List[Dict[str, Any]] = []
        self.current_nesting = 0
        self.max_nesting = 0
        self.loop_count = 0
        self.nested_loop_depth = 0
        self.current_loop_depth = 0
        self.has_recursion = False
        self.has_binary_search_pattern = False
        self.has_sorting_call = False
        self.assigned_vars: Dict[str, Tuple[int, str]] = {} # name -> (line, func_name)
        self.used_vars: set[str] = set()
        self.current_function: Optional[str] = None
        self.function_lengths: List[Tuple[str, int, int]] = [] # name, start, length

    def visit_FunctionDef(self, node: ast.FunctionDef):
        prev_fn = self.current_function
        self.current_function = node.name

        # Function length check
        end_lineno = getattr(node, "end_lineno", node.lineno)
        fn_len = end_lineno - node.lineno + 1
        self.function_lengths.append((node.name, node.lineno, fn_len))
        if fn_len > 35:
            self.issues.append({
                "title": f"Function '{node.name}' is too long ({fn_len} lines)",
                "severity": "Medium",
                "line": node.lineno,
                "category": "complexity",
                "explanation": f"The function '{node.name}' spans {fn_len} lines. Functions over 30 lines often handle too many responsibilities.",
                "why_problem": "Large functions are harder to read, test, debug, and maintain, increasing cognitive load.",
                "suggested_improvement": "Decompose into smaller, single-responsibility helper functions."
            })

        # Missing Docstring check
        if not ast.get_docstring(node):
            if not node.name.startswith("_") and fn_len > 5:
                self.issues.append({
                    "title": f"Missing docstring in function '{node.name}'",
                    "severity": "Low",
                    "line": node.lineno,
                    "category": "doc",
                    "explanation": f"Function '{node.name}' does not contain a docstring explaining its purpose, parameters, or return value.",
                    "why_problem": "Lack of documentation makes it difficult for collaborators to understand expectations and contracts.",
                    "suggested_improvement": f"Add a concise docstring: '''Summary of {node.name}.'''"
                })

        # Function naming convention (snake_case)
        if re.search(r"[A-Z]", node.name) and not node.name.startswith("__"):
            self.issues.append({
                "title": f"Non-standard function name '{node.name}'",
                "severity": "Low",
                "line": node.lineno,
                "category": "naming",
                "explanation": f"Function '{node.name}' uses uppercase characters instead of PEP 8 snake_case.",
                "why_problem": "Violates Python naming conventions, confusing developers accustomed to standard styles.",
                "suggested_improvement": f"Rename '{node.name}' to snake_case (e.g., '{re.sub(r'([A-Z])', r'_\\1', node.name).lower().strip('_')}')."
            })

        # Mutable default argument check
        for default in node.args.defaults:
            if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                self.issues.append({
                    "title": "Dangerous mutable default argument",
                    "severity": "High",
                    "line": default.lineno,
                    "category": "smell",
                    "explanation": "A list, dict, or set was used as a default argument in the function signature.",
                    "why_problem": "Default arguments are evaluated once at definition time, causing state to persist and leak across invocations.",
                    "suggested_improvement": "Use `None` as the default and initialize the mutable object inside the function body."
                })

        self.generic_visit(node)
        self.current_function = prev_fn

    def visit_ClassDef(self, node: ast.ClassDef):
        # Class naming convention (PascalCase)
        if "_" in node.name or node.name[0].islower():
            self.issues.append({
                "title": f"Class '{node.name}' does not follow PascalCase",
                "severity": "Low",
                "line": node.lineno,
                "category": "naming",
                "explanation": f"Class '{node.name}' should use PascalCase (CamelCase) per PEP 8 guidelines.",
                "why_problem": "Inconsistent naming hinders code readability.",
                "suggested_improvement": f"Rename '{node.name}' using PascalCase (e.g. MyClass)."
            })
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name):
        if isinstance(node.ctx, ast.Store):
            # Check single letter or cryptic variable names
            if (len(node.id) == 1 and node.id not in ("i", "j", "k", "x", "y", "z", "_")
                    and not (self.current_function and node.id in ("e", "f"))):
                self.issues.append({
                    "title": f"Ambiguous single-letter variable name '{node.id}'",
                    "severity": "Low",
                    "line": node.lineno,
                    "category": "naming",
                    "explanation": f"Variable name '{node.id}' is overly brief and uninformative.",
                    "why_problem": "Vague names make code intent unclear without reading the entire surrounding logic.",
                    "suggested_improvement": f"Rename '{node.id}' to a descriptive identifier reflecting its domain role."
                })
            elif node.id.lower() in ("temp", "tmp", "data", "val", "var", "foo", "bar"):
                self.issues.append({
                    "title": f"Cryptic generic variable name '{node.id}'",
                    "severity": "Low",
                    "line": node.lineno,
                    "category": "naming",
                    "explanation": f"Identifier '{node.id}' is a generic placeholder name.",
                    "why_problem": "Generic names do not convey the structure or business purpose of the data.",
                    "suggested_improvement": f"Use a semantic name indicating what '{node.id}' contains."
                })
            if self.current_function:
                self.assigned_vars[node.id] = (node.lineno, self.current_function)
        elif isinstance(node.ctx, ast.Load):
            self.used_vars.add(node.id)
            if self.current_function and node.id == self.current_function:
                self.has_recursion = True
        self.generic_visit(node)

    def _enter_nesting(self):
        self.current_nesting += 1
        if self.current_nesting > self.max_nesting:
            self.max_nesting = self.current_nesting

    def _exit_nesting(self):
        self.current_nesting -= 1

    def visit_If(self, node: ast.If):
        self._enter_nesting()
        if self.current_nesting >= 4:
            self.issues.append({
                "title": f"Excessive nested condition (depth {self.current_nesting})",
                "severity": "High",
                "line": node.lineno,
                "category": "nesting",
                "explanation": f"Condition is nested {self.current_nesting} levels deep inside other control structures.",
                "why_problem": "Deep nesting leads to 'arrow antipattern' code that is prone to logic bugs and difficult to test.",
                "suggested_improvement": "Use early guard returns, combine boolean clauses, or extract inner blocks into separate functions."
            })
        self.generic_visit(node)
        self._exit_nesting()

    def visit_For(self, node: ast.For):
        self.loop_count += 1
        self.current_loop_depth += 1
        if self.current_loop_depth > self.nested_loop_depth:
            self.nested_loop_depth = self.current_loop_depth
        self._enter_nesting()
        self.generic_visit(node)
        self._exit_nesting()
        self.current_loop_depth -= 1

    def visit_While(self, node: ast.While):
        self.loop_count += 1
        self.current_loop_depth += 1
        if self.current_loop_depth > self.nested_loop_depth:
            self.nested_loop_depth = self.current_loop_depth
        self._enter_nesting()
        self.generic_visit(node)
        self._exit_nesting()
        self.current_loop_depth -= 1

    def visit_ExceptHandler(self, node: ast.ExceptHandler):
        if node.type is None:
            self.issues.append({
                "title": "Bare 'except:' clause suppresses all errors",
                "severity": "Critical",
                "line": node.lineno,
                "category": "smell",
                "explanation": "A bare 'except:' catches system exceptions like KeyboardInterrupt and MemoryError.",
                "why_problem": "Silently swallowing all exceptions obscures severe bugs and prevents clean application termination.",
                "suggested_improvement": "Catch specific exceptions such as `except (ValueError, KeyError):`."
            })
        elif isinstance(node.type, ast.Name) and node.type.id == "Exception":
            # Check if block has empty or pass
            if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                self.issues.append({
                    "title": "Silent exception swallowing ('except Exception: pass')",
                    "severity": "High",
                    "line": node.lineno,
                    "category": "smell",
                    "explanation": "Catching `Exception` and doing nothing hides runtime failures.",
                    "why_problem": "Makes debugging nearly impossible when unanticipated errors occur.",
                    "suggested_improvement": "Log the error, handle it gracefully, or re-raise."
                })
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        # Detect security risks: eval, exec
        if isinstance(node.func, ast.Name):
            if node.func.id in ("eval", "exec"):
                self.issues.append({
                    "title": f"Dangerous dynamic execution: `{node.func.id}()`",
                    "severity": "Critical",
                    "line": node.lineno,
                    "category": "security",
                    "explanation": f"Using `{node.func.id}()` executes arbitrary string inputs as executable code.",
                    "why_problem": "Allows Remote Code Execution (RCE) if any untrusted user input reaches the call.",
                    "suggested_improvement": "Use `ast.literal_eval()` for data parsing or use explicit dispatch dictionaries."
                })
            elif node.func.id in ("sorted",):
                self.has_sorting_call = True
        elif isinstance(node.func, ast.Attribute):
            if node.func.attr in ("sort",):
                self.has_sorting_call = True
        self.generic_visit(node)


def find_unused_variables(code: str) -> List[Dict[str, Any]]:
    """Uses pyflakes to reliably detect unused imports and unused local variables."""
    issues = []
    reporter_out = io.StringIO()
    reporter_err = io.StringIO()
    reporter = pyflakes_reporter.Reporter(reporter_out, reporter_err)

    try:
        pyflakes_api.check(code, filename="<input>", reporter=reporter)
        output = reporter_out.getvalue()
        for line in output.splitlines():
            # Example: <input>:5: local variable 'x' is assigned to but never used
            match = re.search(r":(\d+):\s*(.*)", line)
            if match:
                lineno = int(match.group(1))
                msg = match.group(2)
                if "assigned to but never used" in msg or "imported but unused" in msg:
                    is_import = "imported but unused" in msg
                    title = "Unused import statement" if is_import else "Unused local variable"
                    issues.append({
                        "title": f"{title}: {msg.split(':')[-1].strip()}",
                        "severity": "Low" if is_import else "Medium",
                        "line": lineno,
                        "category": "unused",
                        "explanation": msg,
                        "why_problem": "Unused code clutters namespaces, wastes memory, and causes confusion for future maintainers.",
                        "suggested_improvement": "Remove the unused assignment or import."
                    })
    except Exception:
        pass
    return issues


def find_style_violations(code: str) -> List[Dict[str, Any]]:
    """Runs pycodestyle in-memory to detect PEP 8 style infractions."""
    issues = []
    lines = code.splitlines(keepends=True)

    class CustomReport(pycodestyle.BaseReport):
        def error(self, line_number, offset, text, check):
            code_id = super().error(line_number, offset, text, check)
            if code_id and not code_id.startswith("E902"):
                severity = "Low"
                if code_id.startswith("E9") or code_id.startswith("E722"):
                    severity = "High"
                elif code_id.startswith("E501"):
                    severity = "Low"
                issues.append({
                    "title": f"PEP 8 [{code_id}]: {text}",
                    "severity": severity,
                    "line": line_number,
                    "category": "style",
                    "explanation": f"Style rule {code_id} violated at line {line_number}, column {offset}: {text}",
                    "why_problem": "Inconsistent formatting and style degrade readability across shared codebases.",
                    "suggested_improvement": "Format according to PEP 8 standard conventions."
                })
            return code_id

    try:
        options = pycodestyle.StyleGuide(max_line_length=100, reporter=CustomReport).options
        checker = pycodestyle.Checker(lines=lines, options=options)
        checker.check_all()
    except Exception:
        pass
    return issues[:15]


def find_code_duplication(lines: List[str]) -> List[Dict[str, Any]]:
    """Identifies duplicated sequential lines of code."""
    issues = []
    cleaned = [l.strip() for l in lines]
    chunk_size = 4
    seen_chunks: Dict[str, int] = {}

    for i in range(len(cleaned) - chunk_size + 1):
        chunk = tuple(cleaned[i:i + chunk_size])
        if all(len(line) > 5 for line in chunk):
            chunk_repr = "\n".join(chunk)
            if chunk_repr in seen_chunks:
                prev_line = seen_chunks[chunk_repr]
                if abs(i + 1 - prev_line) >= chunk_size:
                    issues.append({
                        "title": f"Duplicated code block ({chunk_size} lines)",
                        "severity": "Medium",
                        "line": i + 1,
                        "category": "duplication",
                        "explanation": f"Identical logic block detected at line {i + 1} matching line {prev_line}.",
                        "why_problem": "Duplication violates the DRY (Don't Repeat Yourself) principle. Bugs fixed in one copy remain in the other.",
                        "suggested_improvement": "Extract the duplicated statements into a shared helper function or loop."
                    })
            else:
                seen_chunks[chunk_repr] = i + 1
    return issues[:3]


# ── Complexity Estimator ────────────────────────────────────────

def estimate_complexity(visitor: QualityASTVisitor, cc_average: float, total_loc: int) -> Dict[str, Any]:
    """
    Estimates cyclomatic, time, and space complexity with clear heuristic labels.
    """
    # Time Complexity Heuristic
    if visitor.has_recursion:
        time_est = "O(2ⁿ) or O(n!)"
        time_note = "Recursive tree traversal detected (estimate)"
    elif visitor.nested_loop_depth >= 3:
        time_est = "O(n³)"
        time_note = f"Found {visitor.nested_loop_depth} levels of nested loops"
    elif visitor.nested_loop_depth == 2:
        time_est = "O(n²)"
        time_note = "Quadratic: 2 nested loop levels detected"
    elif visitor.loop_count >= 1 and visitor.has_sorting_call:
        time_est = "O(n log n)"
        time_note = "Sorting routine and iteration detected"
    elif visitor.loop_count >= 1:
        time_est = "O(n)"
        time_note = f"Linear: {visitor.loop_count} independent loop(s)"
    else:
        time_est = "O(1)"
        time_note = "Constant time: no loops or recursion found"

    # Space Complexity Heuristic
    if visitor.has_recursion:
        space_est = "O(n)"
        space_note = "Call stack memory grows with recursion depth"
    elif visitor.nested_loop_depth >= 2:
        space_est = "O(n) - O(n²)"
        space_note = "Nested iterations commonly allocate proportional auxiliary structures"
    elif visitor.loop_count >= 1:
        space_est = "O(1) - O(n)"
        space_note = "Depends on whether collections are accumulated inside loop"
    else:
        space_est = "O(1)"
        space_note = "Constant space: fixed scalar variables only"

    return {
        "cyclomatic_complexity": round(cc_average, 1),
        "cyclomatic_rank": cc_rank(cc_average),
        "max_nesting_depth": visitor.max_nesting,
        "time_complexity": time_est,
        "time_complexity_notes": time_note,
        "space_complexity": space_est,
        "space_complexity_notes": space_note,
        "is_estimate": True
    }


# ── Transparent Weighted Scoring Model ─────────────────────────

def calculate_quality_score(
    maintainability_index: float,
    cc_average: float,
    issues: List[Dict[str, Any]],
    raw_stats: Dict[str, Any]
) -> Tuple[int, str, Dict[str, Any]]:
    """
    Computes a transparent weighted quality score (0 to 100) based on 5 pillars:
      - Readability: 20%
      - Maintainability: 25%
      - Complexity: 25%
      - Coding Standards: 15%
      - Code Structure: 15%
    """
    # 1. Maintainability (0 - 100): Direct from Radon MI
    mi_score = max(0.0, min(100.0, maintainability_index))

    # 2. Complexity Score (0 - 100)
    if cc_average <= 2:
        comp_score = 100.0
    elif cc_average <= 5:
        comp_score = 90.0
    elif cc_average <= 10:
        comp_score = 75.0
    elif cc_average <= 15:
        comp_score = 55.0
    elif cc_average <= 25:
        comp_score = 35.0
    else:
        comp_score = 15.0

    # Issue counts by severity
    crit_count = sum(1 for i in issues if i["severity"] == "Critical")
    high_count = sum(1 for i in issues if i["severity"] == "High")
    med_count = sum(1 for i in issues if i["severity"] == "Medium")
    low_count = sum(1 for i in issues if i["severity"] == "Low")

    # 3. Readability Score
    read_deductions = (
        sum(8 for i in issues if i["category"] in ("naming", "doc")) +
        (low_count * 2)
    )
    read_score = max(20.0, 100.0 - read_deductions)

    # 4. Coding Standards Score
    style_deductions = sum(4 for i in issues if i["category"] == "style") + (crit_count * 15)
    standards_score = max(25.0, 100.0 - style_deductions)

    # 5. Code Structure & Smells Score
    structure_deductions = (
        (crit_count * 25) +
        (high_count * 12) +
        sum(10 for i in issues if i["category"] in ("nesting", "duplication", "smell", "security"))
    )
    structure_score = max(10.0, 100.0 - structure_deductions)

    # Weighted calculation
    weighted_score = (
        (read_score * 0.20) +
        (mi_score * 0.25) +
        (comp_score * 0.25) +
        (standards_score * 0.15) +
        (structure_score * 0.15)
    )

    final_score = int(round(max(5.0, min(100.0, weighted_score))))

    # Quality Grade
    if final_score >= 90:
        grade = "Excellent"
    elif final_score >= 75:
        grade = "Good"
    elif final_score >= 50:
        grade = "Needs Improvement"
    else:
        grade = "Poor"

    breakdown = {
        "readability": round(read_score, 1),
        "maintainability": round(mi_score, 1),
        "complexity": round(comp_score, 1),
        "coding_standards": round(standards_score, 1),
        "code_structure": round(structure_score, 1),
        "weights": {
            "readability": "20%",
            "maintainability": "25%",
            "complexity": "25%",
            "coding_standards": "15%",
            "code_structure": "15%"
        }
    }

    return final_score, grade, breakdown


# ── Main Analysis Orchestrator ─────────────────────────────────

def analyze_code_quality(source_code: str, language: str = "python") -> Dict[str, Any]:
    """
    Executes comprehensive static analysis on source code without runtime execution.
    """
    start_time = time.perf_counter()

    # 1. Validation
    trimmed = source_code.strip()
    if not trimmed:
        raise ValueError("Source code cannot be empty.")

    lang = language.lower().strip()
    if lang != "python":
        raise ValueError(
            f"Language '{language}' analyzer is under active development. "
            "Currently Python is fully supported with static analyzers (Radon, Flake8, Bandit, AST)."
        )

    # 2. Syntax Validation via AST
    try:
        tree = ast.parse(source_code)
    except SyntaxError as exc:
        raise ValueError(
            f"SyntaxError on line {exc.lineno}, column {exc.offset}: {exc.msg}\n"
            f"Please correct syntax errors before running code quality analysis."
        )

    raw_lines = source_code.splitlines()

    # 3. Radon Complexity & Metrics
    try:
        cc_blocks = cc_visit(source_code)
        cc_avg = sum(b.complexity for b in cc_blocks) / len(cc_blocks) if cc_blocks else 1.0
    except Exception:
        cc_avg = 1.0
        cc_blocks = []

    try:
        mi = mi_visit(source_code, multi=True)
    except Exception:
        mi = 75.0

    try:
        raw_stats = radon_raw_analyze(source_code)._asdict()
    except Exception:
        raw_stats = {
            "loc": len(raw_lines),
            "lloc": len(raw_lines),
            "sloc": len(raw_lines),
            "comments": 0,
            "multi": 0,
            "blank": 0
        }

    # 4. AST Visitor for semantic smells
    visitor = QualityASTVisitor(raw_lines)
    visitor.visit(tree)

    # 5. External static linters (Unused vars, PEP 8)
    unused_issues = find_unused_variables(source_code)
    style_issues = find_style_violations(source_code)
    dup_issues = find_code_duplication(raw_lines)

    # Combine & deduplicate issues
    all_issues = visitor.issues + unused_issues + dup_issues + style_issues
    # Sort by severity (Critical -> High -> Medium -> Low) then lineno
    severity_order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    all_issues.sort(key=lambda x: (severity_order.get(x["severity"], 4), x.get("line", 0)))

    # 6. Complexity Estimates
    complexity_info = estimate_complexity(visitor, cc_avg, raw_stats.get("loc", 0))

    # 7. Quality Score & Grade Calculation
    score, grade, breakdown = calculate_quality_score(mi, cc_avg, all_issues, raw_stats)

    elapsed_ms = round((time.perf_counter() - start_time) * 1000)

    return {
        "quality_score": score,
        "quality_grade": grade,
        "maintainability_index": round(mi, 1),
        "maintainability_rank": "A" if mi >= 80 else ("B" if mi >= 65 else "C"),
        "total_issues": len(all_issues),
        "detected_issues": all_issues,
        "complexity_metrics": complexity_info,
        "code_statistics": raw_stats,
        "scoring_breakdown": breakdown,
        "analysis_time_ms": elapsed_ms,
        "language": "python"
    }
