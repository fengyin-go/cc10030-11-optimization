#!/usr/bin/env python3
"""纯标准库测试运行器：在没有 pytest 的环境里跑 tests/ 下的 *Test 类。

用法：python3 -I tests/run_stdlib_tests.py
"""
from __future__ import annotations

import importlib
import inspect
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

MODULES = [
    "tests.test_crew_handover",
    "tests.test_business_rules",
    "tests.test_cross_module",
]


def main() -> int:
    passed = 0
    failed = 0
    failures: list[str] = []
    for module_name in MODULES:
        module = importlib.import_module(module_name)
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if cls.__module__ != module_name or not cls.__name__.startswith("Test"):
                continue
            instance = cls()
            for name, method in inspect.getmembers(instance, inspect.ismethod):
                if not name.startswith("test_"):
                    continue
                try:
                    method()
                    passed += 1
                    print(f"PASS {module_name}.{cls.__name__}.{name}")
                except Exception:  # noqa: BLE001 - 测试运行器需要捕获全部异常
                    failed += 1
                    failures.append(f"{module_name}.{cls.__name__}.{name}")
                    print(f"FAIL {module_name}.{cls.__name__}.{name}")
                    traceback.print_exc()
    print(f"\n{passed} passed, {failed} failed")
    if failures:
        print("失败用例：" + "、".join(failures))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
