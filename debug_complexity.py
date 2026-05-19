#!/usr/bin/env python3
"""调试脚本 - 验证复杂度计算"""

import ast
import sys
sys.path.insert(0, '/Users/wangzhengnan/work/project/zqzl/test404')
from techdebt import ComplexityCalculator

with open('/Users/wangzhengnan/work/project/zqzl/test404/test_project/nested_complex_test.py', 'r') as f:
    source = f.read()

tree = ast.parse(source)
calc = ComplexityCalculator()
calc.visit(tree)

print("所有函数的复杂度:")
for fc in calc.function_complexities:
    print(f"  {fc['name']}: 复杂度 {fc['complexity']} (行 {fc['lineno']}-{fc['end_lineno']})")
