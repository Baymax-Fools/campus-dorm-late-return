"""实验 8：运行核心模块单元测试并输出真实语句覆盖率报告。"""

import ast
import os
import sys
import trace
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


def get_executable_lines(filepath: str) -> set[int]:
    """借助 AST 提取函数/方法体内的可执行语句行号。"""
    with open(filepath, "r", encoding="utf-8") as fh:
        source = fh.read()
    tree = ast.parse(source, filename=filepath)
    exec_lines: set[int] = set()

    def collect_body(stmts: list[ast.stmt]) -> None:
        for stmt in stmts:
            if (
                isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Constant)
                and isinstance(stmt.value.value, str)
            ):
                continue
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                collect_body(stmt.body)
                continue
            exec_lines.add(stmt.lineno)
            for child_attr in ("body", "orelse", "finalbody"):
                child = getattr(stmt, child_attr, None)
                if isinstance(child, list):
                    collect_body(child)
            if isinstance(stmt, ast.Try):
                for handler in stmt.handlers:
                    collect_body(handler.body)

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            collect_body(node.body)
    return exec_lines


def run_unit_tests_with_coverage() -> int:
    """仅运行单元测试套件并统计核心业务模块语句覆盖率。"""
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=os.path.join(PROJECT_ROOT, "tests"),
        pattern="test_unit_*.py",
    )

    tracer = trace.Trace(count=True, trace=False)
    runner = unittest.TextTestRunner(verbosity=2)
    result = tracer.runfunc(runner.run, suite)

    counts = tracer.results().counts
    executed_by_file: dict[str, set[int]] = {}
    for (filename, lineno), hit in counts.items():
        if hit > 0:
            norm = os.path.normcase(os.path.abspath(filename))
            executed_by_file.setdefault(norm, set()).add(lineno)

    target_files = [
        os.path.join("src", "services", "late_record_service.py"),
        os.path.join("src", "services", "dorm_service.py"),
        os.path.join("src", "services", "user_service.py"),
    ]

    print("\n" + "=" * 72)
    print("单元测试语句覆盖率报告（Statement Coverage）")
    print("=" * 72)
    print(f"{'模块文件':<38} {'可执行语句':>10} {'已覆盖':>10} {'覆盖率':>10}")
    print("-" * 72)

    total_stmts = 0
    total_hit = 0
    for rel in target_files:
        abs_path = os.path.normcase(os.path.abspath(os.path.join(PROJECT_ROOT, rel)))
        exec_lines = get_executable_lines(abs_path)
        hit_lines = exec_lines & executed_by_file.get(abs_path, set())
        pct = (len(hit_lines) / len(exec_lines) * 100.0) if exec_lines else 100.0
        total_stmts += len(exec_lines)
        total_hit += len(hit_lines)
        print(f"{rel:<38} {len(exec_lines):>10} {len(hit_lines):>10} {pct:>9.1f}%")

    overall_pct = (total_hit / total_stmts * 100.0) if total_stmts else 100.0
    print("-" * 72)
    print(f"{'小计':<38} {total_stmts:>10} {total_hit:>10} {overall_pct:>9.1f}%")
    print("=" * 72)
    print(
        f"单元测试汇总：共运行 {result.testsRun} 个用例，"
        f"失败 {len(result.failures)} 个，错误 {len(result.errors)} 个。"
    )
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(run_unit_tests_with_coverage())
