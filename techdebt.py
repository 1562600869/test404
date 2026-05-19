#!/usr/bin/env python3
"""Python项目技术债务量化工具"""

import ast
import tokenize
import io
import os
import sys
import json
import argparse
import hashlib
import html
from datetime import datetime
from collections import defaultdict, Counter


DEFAULT_WEIGHTS = {
    'todo_comments': 2,
    'fixme_comments': 5,
    'hack_comments': 8,
    'xxx_comments': 4,
    'high_complexity': 10,
    'many_params': 7,
    'long_function': 6,
    'many_methods': 8,
    'duplicate_code': 12,
    'global_variable': 5,
}

DEFAULT_THRESHOLDS = {
    'todo_comments': 20,
    'fixme_comments': 10,
    'hack_comments': 5,
    'xxx_comments': 10,
    'high_complexity': 5,
    'many_params': 5,
    'long_function': 10,
    'many_methods': 3,
    'duplicate_code': 3,
    'global_variable': 10,
    'score': 50,
}

DEFAULT_LIMITS = {
    'max_params': 5,
    'max_function_lines': 50,
    'max_class_methods': 20,
    'max_complexity': 10,
    'min_duplicate_lines': 10,
}


class CommentDetector:
    """检测注释中的TODO/FIXME/HACK/XXX标记"""

    def __init__(self, source_code, filename):
        self.source_code = source_code
        self.filename = filename
        self.comments = {
            'todo': [],
            'fixme': [],
            'hack': [],
            'xxx': [],
        }

    def detect(self):
        try:
            tokens = tokenize.generate_tokens(io.StringIO(self.source_code).readline)
            for tok in tokens:
                if tok.type == tokenize.COMMENT:
                    comment_text = tok.string.lower()
                    line_num = tok.start[0]
                    col = tok.start[1]
                    if 'todo' in comment_text:
                        self.comments['todo'].append({
                            'file': self.filename,
                            'line': line_num,
                            'column': col,
                            'text': tok.string
                        })
                    if 'fixme' in comment_text:
                        self.comments['fixme'].append({
                            'file': self.filename,
                            'line': line_num,
                            'column': col,
                            'text': tok.string
                        })
                    if 'hack' in comment_text:
                        self.comments['hack'].append({
                            'file': self.filename,
                            'line': line_num,
                            'column': col,
                            'text': tok.string
                        })
                    if 'xxx' in comment_text:
                        self.comments['xxx'].append({
                            'file': self.filename,
                            'line': line_num,
                            'column': col,
                            'text': tok.string
                        })
        except (tokenize.TokenizeError, IndentationError):
            pass
        return self.comments


class ComplexityCalculator:
    """计算McCabe圈复杂度 - 每个函数独立计算"""

    def __init__(self):
        self.function_complexities = []

    def _calculate_complexity(self, node):
        """计算单个函数的圈复杂度，不递归进入嵌套函数"""
        complexity = 1

        def visit_subtree(subnode):
            nonlocal complexity
            if isinstance(subnode, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return
            if isinstance(subnode, ast.If):
                complexity += 1
            elif isinstance(subnode, (ast.For, ast.AsyncFor, ast.While)):
                complexity += 1
            elif isinstance(subnode, ast.Try):
                complexity += len(subnode.handlers)
            elif isinstance(subnode, ast.BoolOp):
                complexity += len(subnode.values) - 1
            elif isinstance(subnode, ast.comprehension):
                complexity += 1
            for child in ast.iter_child_nodes(subnode):
                visit_subtree(child)

        for child in ast.iter_child_nodes(node):
            visit_subtree(child)
        return complexity

    def visit(self, tree):
        """遍历AST，计算所有函数的圈复杂度"""
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                complexity = self._calculate_complexity(node)
                self.function_complexities.append({
                    'name': node.name,
                    'complexity': complexity,
                    'lineno': node.lineno,
                    'end_lineno': getattr(node, 'end_lineno', node.lineno)
                })

    def visit_FunctionDef(self, node):
        self.visit(node)

    def visit_AsyncFunctionDef(self, node):
        self.visit(node)


class CodeMetricsAnalyzer(ast.NodeVisitor):
    """分析代码度量：函数参数、函数长度、类方法数量、全局变量"""

    def __init__(self, source_lines, filename):
        self.source_lines = source_lines
        self.filename = filename
        self.functions = []
        self.classes = []
        self.global_variables = []
        self._class_stack = []
        self._function_stack = []

    def visit_Global(self, node):
        for name in node.names:
            self.global_variables.append({
                'name': name,
                'file': self.filename,
                'lineno': node.lineno
            })
        self.generic_visit(node)

    def visit_Assign(self, node):
        if not self._class_stack and not self._function_stack:
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self.global_variables.append({
                        'name': target.id,
                        'file': self.filename,
                        'lineno': node.lineno
                    })
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        self._function_stack.append(node.name)
        func_info = {
            'name': node.name,
            'file': self.filename,
            'lineno': node.lineno,
            'end_lineno': getattr(node, 'end_lineno', node.lineno),
            'params': len(node.args.args) + len(node.args.kwonlyargs),
            'class': self._class_stack[-1] if self._class_stack else None
        }
        func_info['length'] = func_info['end_lineno'] - func_info['lineno'] + 1
        self.functions.append(func_info)
        self.generic_visit(node)
        self._function_stack.pop()

    def visit_AsyncFunctionDef(self, node):
        self.visit_FunctionDef(node)

    def visit_ClassDef(self, node):
        self._class_stack.append(node.name)
        method_count = 0
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                method_count += 1
        self.classes.append({
            'name': node.name,
            'file': self.filename,
            'lineno': node.lineno,
            'method_count': method_count
        })
        self.generic_visit(node)
        self._class_stack.pop()


class DuplicateCodeDetector:
    """基于AST子树哈希检测重复代码"""

    def __init__(self, min_lines=10):
        self.min_lines = min_lines
        self.hash_map = defaultdict(list)

    def _normalize_names(self, node):
        """规范化子树中的所有ast.Name节点，将id替换为VAR_x"""
        name_map = {}
        counter = 0

        def visit(subnode):
            nonlocal counter
            if isinstance(subnode, ast.Name):
                if subnode.id not in name_map:
                    name_map[subnode.id] = f'VAR_{counter}'
                    counter += 1
                return ast.Name(id=name_map[subnode.id], ctx=subnode.ctx)
            return subnode

        return ast.fix_missing_locations(ast.NodeTransformer().visit(visit(node)))

    def _hash_node(self, node, name_map=None, counter=None):
        """生成AST节点的哈希值，规范化名称，忽略位置信息和字符串常量"""
        if name_map is None:
            name_map = {}
            counter = [0]

        if not isinstance(node, ast.AST):
            if isinstance(node, str):
                return '__STR_CONST__'
            return str(node)

        if isinstance(node, ast.Name):
            if node.id not in name_map:
                name_map[node.id] = f'VAR_{counter[0]}'
                counter[0] += 1
            return f'Name:{name_map[node.id]}'

        parts = [type(node).__name__]
        for field, value in ast.iter_fields(node):
            if field in ('lineno', 'col_offset', 'end_lineno', 'end_col_offset', 'name'):
                continue
            if isinstance(value, list):
                parts.append('[')
                for item in value:
                    parts.append(self._hash_node(item, name_map, counter))
                parts.append(']')
            else:
                parts.append(self._hash_node(value, name_map, counter))
        return hashlib.md5('|'.join(parts).encode()).hexdigest()

    def analyze_file(self, tree, filename, source_lines):
        """分析文件中的函数和类，寻找重复代码"""
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                func_length = getattr(node, 'end_lineno', node.lineno) - node.lineno + 1
                if func_length >= self.min_lines:
                    func_hash = self._hash_node(node)
                    self.hash_map[func_hash].append({
                        'file': filename,
                        'name': node.name,
                        'lineno': node.lineno,
                        'end_lineno': getattr(node, 'end_lineno', node.lineno),
                        'length': func_length
                    })

    def get_duplicates(self):
        """获取重复的代码块"""
        duplicates = []
        for hash_val, occurrences in self.hash_map.items():
            if len(occurrences) > 1:
                duplicates.append({
                    'hash': hash_val,
                    'occurrences': occurrences,
                    'count': len(occurrences)
                })
        return sorted(duplicates, key=lambda x: -x['count'])


class DebtScorer:
    """计算技术债务评分"""

    def __init__(self, weights=None):
        self.weights = weights or DEFAULT_WEIGHTS

    def calculate_score(self, metrics):
        """计算0-100的技术债务评分（越低越好）"""
        total_debt = 0
        max_possible = 0

        metric_keys = [
            ('todo_comments', 'todo_count'),
            ('fixme_comments', 'fixme_count'),
            ('hack_comments', 'hack_count'),
            ('xxx_comments', 'xxx_count'),
            ('high_complexity', 'high_complexity_count'),
            ('many_params', 'many_params_count'),
            ('long_function', 'long_function_count'),
            ('many_methods', 'many_methods_count'),
            ('duplicate_code', 'duplicate_count'),
            ('global_variable', 'global_var_count'),
        ]

        for weight_key, metric_key in metric_keys:
            count = metrics.get(metric_key, 0)
            weight = self.weights.get(weight_key, 1)
            total_debt += count * weight
            max_possible += 100 * weight

        if max_possible == 0:
            return 0

        score = min(100, int((total_debt / max_possible) * 100 * 10))
        return score


class ReportGenerator:
    """生成HTML报告"""

    def __init__(self, results, history=None):
        self.results = results
        self.history = history or []

    def _generate_pie_chart(self, data, title):
        """生成SVG饼图"""
        total = sum(data.values())
        if total == 0:
            return f'<div class="chart-empty">{title}: 无数据</div>'

        colors = ['#FF6B6B', '#4ECDC4', '#45B7D1', '#96CEB4', '#FFEAA7',
                  '#DDA0DD', '#98D8C8', '#F7DC6F', '#BB8FCE', '#85C1E9']
        svg_width = 300
        svg_height = 300
        center_x = svg_width // 2
        center_y = svg_height // 2
        radius = 100

        svg_parts = [f'<svg width="{svg_width}" height="{svg_height}" viewBox="0 0 {svg_width} {svg_height}">']

        start_angle = 0
        color_idx = 0
        for label, value in data.items():
            if value == 0:
                continue
            angle = (value / total) * 360
            end_angle = start_angle + angle

            import math
            start_rad = math.radians(start_angle - 90)
            end_rad = math.radians(end_angle - 90)

            x1 = center_x + radius * math.cos(start_rad)
            y1 = center_y + radius * math.sin(start_rad)
            x2 = center_x + radius * math.cos(end_rad)
            y2 = center_y + radius * math.sin(end_rad)

            large_arc = 1 if angle > 180 else 0

            svg_parts.append(
                f'<path d="M{center_x},{center_y} L{x1},{y1} A{radius},{radius} 0 {large_arc},1 {x2},{y2} Z" '
                f'fill="{colors[color_idx % len(colors)]}" stroke="white" stroke-width="2">'
                f'<title>{label}: {value}</title></path>'
            )
            start_angle = end_angle
            color_idx += 1

        svg_parts.append(f'<text x="{center_x}" y="{center_y}" text-anchor="middle" '
                        f'dominant-baseline="middle" font-size="24" font-weight="bold">'
                        f'{total}</text>')
        svg_parts.append('</svg>')

        legend = '<div class="legend">'
        color_idx = 0
        for label, value in data.items():
            legend += f'<div class="legend-item"><span class="legend-color" style="background:{colors[color_idx % len(colors)]}"></span>{label}: {value}</div>'
            color_idx += 1
        legend += '</div>'

        return f'<div class="chart-container"><h4>{title}</h4>{"".join(svg_parts)}{legend}</div>'

    def _generate_bar_chart(self, data, title):
        """生成SVG条形图"""
        if not data:
            return f'<div class="chart-empty">{title}: 无数据</div>'

        svg_width = 600
        bar_height = 30
        padding = 20
        label_width = 150
        clamped_data = {k: max(0, v) for k, v in data.items()}
        max_value = max(clamped_data.values()) if clamped_data else 1
        chart_width = svg_width - label_width - padding * 2

        svg_height = len(clamped_data) * (bar_height + 10) + padding * 2
        svg_height = max(0, min(1000, svg_height))

        svg_parts = [f'<svg width="{svg_width}" height="{svg_height}" viewBox="0 0 {svg_width} {svg_height}">']
        svg_parts.append(f'<rect width="{svg_width}" height="{svg_height}" fill="#f9f9f9"/>')

        colors = ['#4ECDC4', '#45B7D1', '#96CEB4', '#FFEAA7', '#DDA0DD',
                  '#FF6B6B', '#98D8C8', '#F7DC6F', '#BB8FCE', '#85C1E9']

        y = padding
        color_idx = 0
        for label, value in clamped_data.items():
            bar_width = max(0, (value / max_value) * chart_width) if max_value > 0 else 0
            svg_parts.append(
                f'<text x="{padding}" y="{y + bar_height//2}" text-anchor="start" '
                f'dominant-baseline="middle" font-size="12">{label}</text>'
            )
            svg_parts.append(
                f'<rect x="{label_width + padding}" y="{y}" width="{bar_width}" height="{bar_height}" '
                f'fill="{colors[color_idx % len(colors)]}" rx="3">'
                f'<title>{label}: {value}</title></rect>'
            )
            svg_parts.append(
                f'<text x="{label_width + padding + bar_width + 5}" y="{y + bar_height//2}" '
                f'text-anchor="start" dominant-baseline="middle" font-size="12">{value}</text>'
            )
            y += bar_height + 10
            color_idx += 1

        svg_parts.append('</svg>')
        return f'<div class="chart-container"><h4>{title}</h4>{"".join(svg_parts)}</div>'

    def _generate_trend_chart(self, history):
        """生成趋势折线图"""
        if len(history) < 2:
            return '<div class="chart-empty">趋势图: 需要至少2次扫描记录</div>'

        svg_width = 800
        svg_height = 300
        padding = 50
        chart_width = svg_width - padding * 2
        chart_height = svg_height - padding * 2

        scores = [max(0, min(100, h.get('score', 0))) for h in history]
        max_score = max(scores) if scores else 100
        if max_score < 100:
            max_score = 100

        svg_parts = [f'<svg width="{svg_width}" height="{svg_height}" viewBox="0 0 {svg_width} {svg_height}">']
        svg_parts.append(f'<rect width="{svg_width}" height="{svg_height}" fill="#f9f9f9"/>')

        svg_parts.append(
            f'<line x1="{padding}" y1="{padding}" x2="{padding}" y2="{svg_height - padding}" stroke="#ccc" stroke-width="1"/>'
        )
        svg_parts.append(
            f'<line x1="{padding}" y1="{svg_height - padding}" x2="{svg_width - padding}" y2="{svg_height - padding}" stroke="#ccc" stroke-width="1"/>'
        )

        for i in range(0, 101, 20):
            y = padding + chart_height - (i / 100) * chart_height
            svg_parts.append(
                f'<line x1="{padding}" y1="{y}" x2="{svg_width - padding}" y2="{y}" stroke="#eee" stroke-width="1"/>'
            )
            svg_parts.append(
                f'<text x="{padding - 10}" y="{y}" text-anchor="end" dominant-baseline="middle" font-size="10">{i}</text>'
            )

        if len(history) > 1:
            path_parts = []
            for i, h in enumerate(history):
                x = padding + (i / (len(history) - 1)) * chart_width if len(history) > 1 else padding
                clamped_score = max(0, min(100, h.get('score', 0)))
                y = padding + chart_height - (clamped_score / max_score) * chart_height
                path_parts.append(f'{x},{y}')
                svg_parts.append(
                    f'<circle cx="{x}" cy="{y}" r="5" fill="#FF6B6B">'
                    f'<title>{h.get("timestamp", "")}: {clamped_score}分</title></circle>'
                )
            if len(path_parts) > 1:
                svg_parts.append(
                    f'<polyline points="{" ".join(path_parts)}" fill="none" stroke="#FF6B6B" stroke-width="2"/>'
                )

        svg_parts.append(
            f'<text x="{svg_width//2}" y="{svg_height - 10}" text-anchor="middle" font-size="12">扫描次数</text>'
        )
        svg_parts.append(
            f'<text x="15" y="{svg_height//2}" text-anchor="middle" dominant-baseline="middle" '
            f'font-size="12" transform="rotate(-90, 15, {svg_height//2})">债务评分</text>'
        )

        svg_parts.append('</svg>')
        return f'<div class="chart-container"><h4>债务评分趋势</h4>{"".join(svg_parts)}</div>'

    def generate_html(self, output_file):
        """生成完整的HTML报告"""
        r = self.results
        metrics = r.get('metrics', {})

        breakdown_data = {
            'TODO': metrics.get('todo_count', 0),
            'FIXME': metrics.get('fixme_count', 0),
            'HACK': metrics.get('hack_count', 0),
            'XXX': metrics.get('xxx_count', 0),
            '高复杂度': metrics.get('high_complexity_count', 0),
            '多参数': metrics.get('many_params_count', 0),
            '长函数': metrics.get('long_function_count', 0),
            '多方法': metrics.get('many_methods_count', 0),
            '重复代码': metrics.get('duplicate_count', 0),
            '全局变量': metrics.get('global_var_count', 0),
        }

        score = r.get('score', 0)
        score_color = '#4CAF50' if score < 30 else '#FF9800' if score < 60 else '#F44336'

        html_content = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>技术债务报告 - {html.escape(r.get('project', ''))}</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f5f5f5; color: #333; line-height: 1.6; }}
        .container {{ max-width: 1400px; margin: 0 auto; padding: 20px; }}
        header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; border-radius: 10px; margin-bottom: 30px; }}
        h1 {{ font-size: 28px; margin-bottom: 10px; }}
        .subtitle {{ opacity: 0.9; font-size: 14px; }}
        .score-card {{ background: white; padding: 30px; border-radius: 10px; text-align: center; margin-bottom: 30px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
        .score-value {{ font-size: 72px; font-weight: bold; color: {score_color}; }}
        .score-label {{ font-size: 18px; color: #666; margin-top: 10px; }}
        .score-desc {{ font-size: 14px; color: #888; margin-top: 5px; }}
        .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(350px, 1fr)); gap: 20px; margin-bottom: 30px; }}
        .card {{ background: white; padding: 20px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
        .card h3 {{ color: #333; margin-bottom: 15px; font-size: 18px; border-bottom: 2px solid #667eea; padding-bottom: 10px; }}
        .stat-item {{ display: flex; justify-content: space-between; padding: 8px 0; border-bottom: 1px solid #eee; }}
        .stat-item:last-child {{ border-bottom: none; }}
        .stat-value {{ font-weight: bold; color: #667eea; }}
        .stat-value.high {{ color: #F44336; }}
        .chart-container {{ text-align: center; }}
        .chart-container h4 {{ margin-bottom: 15px; color: #555; }}
        .chart-empty {{ padding: 40px; color: #999; text-align: center; }}
        .legend {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 15px; margin-top: 15px; }}
        .legend-item {{ display: flex; align-items: center; gap: 5px; font-size: 12px; }}
        .legend-color {{ width: 12px; height: 12px; border-radius: 2px; }}
        .details {{ background: white; padding: 20px; border-radius: 10px; margin-top: 20px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
        .details h3 {{ margin-bottom: 15px; color: #333; }}
        .detail-list {{ max-height: 300px; overflow-y: auto; }}
        .detail-item {{ padding: 10px; border-bottom: 1px solid #eee; font-size: 13px; }}
        .detail-item:hover {{ background: #f9f9f9; }}
        .file-path {{ color: #667eea; font-family: monospace; }}
        .line-num {{ color: #F44336; font-weight: bold; }}
        .trend-section {{ background: white; padding: 20px; border-radius: 10px; margin-bottom: 30px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
        footer {{ text-align: center; padding: 20px; color: #888; font-size: 12px; }}
        .badge {{ display: inline-block; padding: 2px 8px; border-radius: 10px; font-size: 11px; font-weight: bold; margin-left: 5px; }}
        .badge.warning {{ background: #FFF3CD; color: #856404; }}
        .badge.danger {{ background: #F8D7DA; color: #721C24; }}
        .badge.success {{ background: #D4EDDA; color: #155724; }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>🔍 技术债务分析报告</h1>
            <div class="subtitle">项目: {html.escape(r.get('project', ''))}</div>
            <div class="subtitle">扫描时间: {html.escape(r.get('timestamp', ''))}</div>
            <div class="subtitle">扫描文件: {metrics.get('files_scanned', 0)} 个 | 代码行数: {metrics.get('total_lines', 0)}</div>
        </header>

        <div class="score-card">
            <div class="score-value">{score}</div>
            <div class="score-label">技术债务评分</div>
            <div class="score-desc">
                {"🟢 优秀 - 代码质量良好" if score < 30 else "🟡 中等 - 需要关注" if score < 60 else "🔴 严重 - 需要立即处理"}
                (分数越低越好)
            </div>
        </div>

        <div class="trend-section">
            {self._generate_trend_chart(self.history)}
        </div>

        <div class="grid">
            <div class="card">
                <h3>📊 债务明细</h3>
                {self._generate_bar_chart(breakdown_data, '各项债务指标')}
            </div>
            <div class="card">
                <h3>🥧 债务分布</h3>
                {self._generate_pie_chart(breakdown_data, '债务类型分布')}
            </div>
        </div>

        <div class="grid">
            <div class="card">
                <h3>📈 统计摘要</h3>
                <div class="stat-item"><span>TODO注释</span><span class="stat-value">{metrics.get('todo_count', 0)}</span></div>
                <div class="stat-item"><span>FIXME注释</span><span class="stat-value {'high' if metrics.get('fixme_count', 0) > 0 else ''}">{metrics.get('fixme_count', 0)}</span></div>
                <div class="stat-item"><span>HACK注释</span><span class="stat-value {'high' if metrics.get('hack_count', 0) > 0 else ''}">{metrics.get('hack_count', 0)}</span></div>
                <div class="stat-item"><span>XXX注释</span><span class="stat-value">{metrics.get('xxx_count', 0)}</span></div>
                <div class="stat-item"><span>高复杂度函数</span><span class="stat-value {'high' if metrics.get('high_complexity_count', 0) > 0 else ''}">{metrics.get('high_complexity_count', 0)}</span></div>
                <div class="stat-item"><span>多参数函数</span><span class="stat-value {'high' if metrics.get('many_params_count', 0) > 0 else ''}">{metrics.get('many_params_count', 0)}</span></div>
                <div class="stat-item"><span>长函数</span><span class="stat-value {'high' if metrics.get('long_function_count', 0) > 0 else ''}">{metrics.get('long_function_count', 0)}</span></div>
                <div class="stat-item"><span>大类</span><span class="stat-value {'high' if metrics.get('many_methods_count', 0) > 0 else ''}">{metrics.get('many_methods_count', 0)}</span></div>
                <div class="stat-item"><span>重复代码块</span><span class="stat-value {'high' if metrics.get('duplicate_count', 0) > 0 else ''}">{metrics.get('duplicate_count', 0)}</span></div>
                <div class="stat-item"><span>全局变量</span><span class="stat-value">{metrics.get('global_var_count', 0)}</span></div>
            </div>
            <div class="card">
                <h3>⚙️ 配置信息</h3>
                <div class="stat-item"><span>最大参数数量</span><span class="stat-value">{r.get('limits', {}).get('max_params', 5)}</span></div>
                <div class="stat-item"><span>最大函数行数</span><span class="stat-value">{r.get('limits', {}).get('max_function_lines', 50)}</span></div>
                <div class="stat-item"><span>最大类方法数</span><span class="stat-value">{r.get('limits', {}).get('max_class_methods', 20)}</span></div>
                <div class="stat-item"><span>最大圈复杂度</span><span class="stat-value">{r.get('limits', {}).get('max_complexity', 10)}</span></div>
                <div class="stat-item"><span>最小重复行</span><span class="stat-value">{r.get('limits', {}).get('min_duplicate_lines', 10)}</span></div>
            </div>
        </div>

        {self._generate_details_section('🔴 FIXME注释', r.get('details', {}).get('fixme_comments', []), 'fixme')}
        {self._generate_details_section('⚠️ HACK注释', r.get('details', {}).get('hack_comments', []), 'hack')}
        {self._generate_details_section('🔵 TODO注释', r.get('details', {}).get('todo_comments', []), 'todo')}
        {self._generate_details_section('⚫ 高复杂度函数', r.get('details', {}).get('high_complexity', []), 'complexity')}
        {self._generate_details_section('📏 长函数', r.get('details', {}).get('long_functions', []), 'length')}
        {self._generate_details_section('📦 多参数函数', r.get('details', {}).get('many_params', []), 'params')}
        {self._generate_details_section('🏗️  大类', r.get('details', {}).get('many_methods', []), 'methods')}
        {self._generate_details_section('♻️ 重复代码', r.get('details', {}).get('duplicates', []), 'duplicate')}
        {self._generate_details_section('🌐 全局变量', r.get('details', {}).get('global_variables', []), 'global')}

        <footer>
            <p>技术债务量化工具 v1.0 | 基于Python标准库构建</p>
        </footer>
    </div>
</body>
</html>'''

        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(html_content)

    def _generate_details_section(self, title, items, item_type):
        """生成详情区域"""
        if not items:
            return ''

        html_parts = [f'<div class="details"><h3>{title} ({len(items)})</h3><div class="detail-list">']

        for item in items:
            if item_type in ('todo', 'fixme', 'hack', 'xxx'):
                html_parts.append(
                    f'<div class="detail-item">'
                    f'<span class="file-path">{html.escape(item.get("file", ""))}</span>:'
                    f'<span class="line-num">{item.get("line", 0)}</span> '
                    f'{html.escape(item.get("text", ""))}'
                    f'</div>'
                )
            elif item_type == 'complexity':
                html_parts.append(
                    f'<div class="detail-item">'
                    f'<span class="file-path">{html.escape(item.get("file", ""))}</span>:'
                    f'<span class="line-num">{item.get("lineno", 0)}</span> '
                    f'函数 <strong>{html.escape(item.get("name", ""))}</strong> '
                    f'圈复杂度: <span class="stat-value high">{item.get("complexity", 0)}</span>'
                    f'</div>'
                )
            elif item_type == 'length':
                html_parts.append(
                    f'<div class="detail-item">'
                    f'<span class="file-path">{html.escape(item.get("file", ""))}</span>:'
                    f'<span class="line-num">{item.get("lineno", 0)}</span> '
                    f'函数 <strong>{html.escape(item.get("name", ""))}</strong> '
                    f'长度: <span class="stat-value high">{item.get("length", 0)}行</span>'
                    f'</div>'
                )
            elif item_type == 'params':
                html_parts.append(
                    f'<div class="detail-item">'
                    f'<span class="file-path">{html.escape(item.get("file", ""))}</span>:'
                    f'<span class="line-num">{item.get("lineno", 0)}</span> '
                    f'函数 <strong>{html.escape(item.get("name", ""))}</strong> '
                    f'参数: <span class="stat-value high">{item.get("params", 0)}个</span>'
                    f'</div>'
                )
            elif item_type == 'methods':
                html_parts.append(
                    f'<div class="detail-item">'
                    f'<span class="file-path">{html.escape(item.get("file", ""))}</span>:'
                    f'<span class="line-num">{item.get("lineno", 0)}</span> '
                    f'类 <strong>{html.escape(item.get("name", ""))}</strong> '
                    f'方法数: <span class="stat-value high">{item.get("method_count", 0)}个</span>'
                    f'</div>'
                )
            elif item_type == 'duplicate':
                occs = item.get('occurrences', [])
                if occs:
                    html_parts.append(
                        f'<div class="detail-item">'
                        f'重复代码块 ({item.get("count", 0)}次出现, {occs[0].get("length", 0)}行):<br>'
                    )
                    for occ in occs:
                        html_parts.append(
                            f'&nbsp;&nbsp;📄 <span class="file-path">{html.escape(occ.get("file", ""))}</span>:'
                            f'<span class="line-num">{occ.get("lineno", 0)}</span> '
                            f'函数 <strong>{html.escape(occ.get("name", ""))}</strong><br>'
                        )
                    html_parts.append('</div>')
            elif item_type == 'global':
                html_parts.append(
                    f'<div class="detail-item">'
                    f'<span class="file-path">{html.escape(item.get("file", ""))}</span>:'
                    f'<span class="line-num">{item.get("lineno", 0)}</span> '
                    f'全局变量: <strong>{html.escape(item.get("name", ""))}</strong>'
                    f'</div>'
                )

        html_parts.append('</div></div>')
        return ''.join(html_parts)


class TechDebtAnalyzer:
    """主分析器类"""

    def __init__(self, src_path, thresholds=None, limits=None, weights=None):
        self.src_path = src_path
        self.thresholds = thresholds or DEFAULT_THRESHOLDS
        self.limits = limits or DEFAULT_LIMITS
        self.weights = weights or DEFAULT_WEIGHTS
        self.results = None

    def _collect_python_files(self):
        """收集所有Python文件"""
        python_files = []
        if os.path.isfile(self.src_path):
            if self.src_path.endswith('.py'):
                python_files.append(self.src_path)
        else:
            for root, dirs, files in os.walk(self.src_path):
                for file in files:
                    if file.endswith('.py'):
                        python_files.append(os.path.join(root, file))
        return python_files

    def analyze(self):
        """执行完整分析"""
        python_files = self._collect_python_files()

        all_comments = {'todo': [], 'fixme': [], 'hack': [], 'xxx': []}
        all_functions = []
        all_classes = []
        all_global_vars = []
        all_complexities = []
        duplicate_detector = DuplicateCodeDetector(self.limits['min_duplicate_lines'])

        total_lines = 0

        for filepath in python_files:
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    source_code = f.read()
                source_lines = source_code.splitlines()
                total_lines += len(source_lines)

                comment_detector = CommentDetector(source_code, filepath)
                comments = comment_detector.detect()
                for key in all_comments:
                    all_comments[key].extend(comments[key])

                tree = ast.parse(source_code, filename=filepath)

                metrics_analyzer = CodeMetricsAnalyzer(source_lines, filepath)
                metrics_analyzer.visit(tree)
                all_functions.extend(metrics_analyzer.functions)
                all_classes.extend(metrics_analyzer.classes)
                all_global_vars.extend(metrics_analyzer.global_variables)

                complexity_calc = ComplexityCalculator()
                complexity_calc.visit(tree)
                for fc in complexity_calc.function_complexities:
                    fc['file'] = filepath
                    all_complexities.append(fc)

                duplicate_detector.analyze_file(tree, filepath, source_lines)

            except (SyntaxError, UnicodeDecodeError, IOError):
                continue

        high_complexity = [
            fc for fc in all_complexities
            if fc['complexity'] > self.limits['max_complexity']
        ]
        many_params = [
            f for f in all_functions
            if f['params'] > self.limits['max_params'] and not f.get('class')
        ]
        long_functions = [
            f for f in all_functions
            if f['length'] > self.limits['max_function_lines'] and not f.get('class')
        ]
        many_methods = [
            c for c in all_classes
            if c['method_count'] > self.limits['max_class_methods']
        ]
        duplicates = duplicate_detector.get_duplicates()

        metrics = {
            'files_scanned': len(python_files),
            'total_lines': total_lines,
            'todo_count': len(all_comments['todo']),
            'fixme_count': len(all_comments['fixme']),
            'hack_count': len(all_comments['hack']),
            'xxx_count': len(all_comments['xxx']),
            'high_complexity_count': len(high_complexity),
            'many_params_count': len(many_params),
            'long_function_count': len(long_functions),
            'many_methods_count': len(many_methods),
            'duplicate_count': sum(d['count'] - 1 for d in duplicates),
            'global_var_count': len(all_global_vars),
        }

        scorer = DebtScorer(self.weights)
        score = scorer.calculate_score(metrics)

        self.results = {
            'project': os.path.basename(os.path.abspath(self.src_path)),
            'timestamp': datetime.now().isoformat(),
            'score': score,
            'metrics': metrics,
            'details': {
                'todo_comments': all_comments['todo'],
                'fixme_comments': all_comments['fixme'],
                'hack_comments': all_comments['hack'],
                'xxx_comments': all_comments['xxx'],
                'high_complexity': high_complexity,
                'many_params': many_params,
                'long_functions': long_functions,
                'many_methods': many_methods,
                'duplicates': duplicates,
                'global_variables': all_global_vars,
            },
            'thresholds': self.thresholds,
            'limits': self.limits,
        }

        return self.results

    def check_thresholds(self):
        """检查是否超出阈值"""
        if not self.results:
            return []

        violations = []
        metrics = self.results['metrics']

        threshold_map = [
            ('todo_comments', 'todo_count', 'TODO注释'),
            ('fixme_comments', 'fixme_count', 'FIXME注释'),
            ('hack_comments', 'hack_count', 'HACK注释'),
            ('xxx_comments', 'xxx_count', 'XXX注释'),
            ('high_complexity', 'high_complexity_count', '高复杂度函数'),
            ('many_params', 'many_params_count', '多参数函数'),
            ('long_function', 'long_function_count', '长函数'),
            ('many_methods', 'many_methods_count', '大类'),
            ('duplicate_code', 'duplicate_count', '重复代码'),
            ('global_variable', 'global_var_count', '全局变量'),
        ]

        for thresh_key, metric_key, label in threshold_map:
            threshold = self.thresholds.get(thresh_key)
            value = metrics.get(metric_key, 0)
            if threshold is not None and value > threshold:
                violations.append({
                    'type': label,
                    'value': value,
                    'threshold': threshold
                })

        score_threshold = self.thresholds.get('score')
        if score_threshold is not None and self.results['score'] > score_threshold:
            violations.append({
                'type': '总评分',
                'value': self.results['score'],
                'threshold': score_threshold
            })

        return violations


class HistoryManager:
    """管理历史记录"""

    def __init__(self, history_file='.techdebt_history.json'):
        self.history_file = history_file

    def load_history(self):
        """加载历史记录"""
        if os.path.exists(self.history_file):
            try:
                with open(self.history_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                return []
        return []

    def save_history(self, history):
        """保存历史记录"""
        try:
            with open(self.history_file, 'w', encoding='utf-8') as f:
                json.dump(history, f, indent=2, ensure_ascii=False)
        except IOError:
            pass

    def add_record(self, result):
        """添加新记录"""
        history = self.load_history()
        record = {
            'timestamp': result['timestamp'],
            'score': result['score'],
            'metrics': result['metrics'],
        }
        history.append(record)
        history = history[-50:]
        self.save_history(history)
        return history

    def get_trend(self, history):
        """分析趋势"""
        if len(history) < 2:
            return None, 'insufficient_data'

        recent_scores = [h.get('score', 0) for h in history[-5:]]
        if len(recent_scores) >= 2:
            avg_recent = sum(recent_scores[-3:]) / min(3, len(recent_scores))
            avg_older = sum(recent_scores[:-1]) / (len(recent_scores) - 1)
            if avg_recent > avg_older * 1.1:
                return recent_scores, 'increasing'
            elif avg_recent < avg_older * 0.9:
                return recent_scores, 'decreasing'
            else:
                return recent_scores, 'stable'

        return recent_scores, 'stable'


def main():
    parser = argparse.ArgumentParser(description='Python项目技术债务量化工具')
    parser.add_argument('--src', required=True, help='要分析的源代码目录或文件')
    parser.add_argument('--output', default='techdebt_report.html', help='HTML报告输出路径')
    parser.add_argument('--threshold', nargs=2, action='append',
                        metavar=('METRIC', 'VALUE'),
                        help='设置阈值，如: --threshold fixme_comments 5')
    parser.add_argument('--limit', nargs=2, action='append',
                        metavar=('LIMIT', 'VALUE'), type=int,
                        help='设置限制，如: --limit max_params 5')
    parser.add_argument('--weight', nargs=2, action='append',
                        metavar=('METRIC', 'VALUE'), type=int,
                        help='设置权重，如: --weight high_complexity 15')
    parser.add_argument('--no-history', action='store_true', help='不保存历史记录')
    parser.add_argument('--json-output', help='输出JSON结果到文件')
    args = parser.parse_args()

    thresholds = DEFAULT_THRESHOLDS.copy()
    if args.threshold:
        for metric, value in args.threshold:
            try:
                thresholds[metric] = int(value)
            except ValueError:
                print(f"警告: 阈值 {metric} 的值 {value} 不是有效整数")

    limits = DEFAULT_LIMITS.copy()
    if args.limit:
        for limit, value in args.limit:
            limits[limit] = value

    weights = DEFAULT_WEIGHTS.copy()
    if args.weight:
        for metric, value in args.weight:
            weights[metric] = value

    print(f"🔍 开始分析: {args.src}")
    analyzer = TechDebtAnalyzer(args.src, thresholds=thresholds, limits=limits, weights=weights)
    results = analyzer.analyze()

    print(f"\n📊 分析完成:")
    print(f"   扫描文件: {results['metrics']['files_scanned']} 个")
    print(f"   代码行数: {results['metrics']['total_lines']}")
    print(f"\n💡 技术债务评分: {results['score']} (0-100, 越低越好)")

    print(f"\n📋 债务明细:")
    print(f"   TODO注释: {results['metrics']['todo_count']}")
    print(f"   FIXME注释: {results['metrics']['fixme_count']}")
    print(f"   HACK注释: {results['metrics']['hack_count']}")
    print(f"   XXX注释: {results['metrics']['xxx_count']}")
    print(f"   高复杂度函数: {results['metrics']['high_complexity_count']}")
    print(f"   多参数函数: {results['metrics']['many_params_count']}")
    print(f"   长函数: {results['metrics']['long_function_count']}")
    print(f"   大类: {results['metrics']['many_methods_count']}")
    print(f"   重复代码块: {results['metrics']['duplicate_count']}")
    print(f"   全局变量: {results['metrics']['global_var_count']}")

    history = []
    if not args.no_history:
        history_mgr = HistoryManager()
        history = history_mgr.add_record(results)
        _, trend = history_mgr.get_trend(history)
        trend_text = {
            'increasing': '📈 债务正在增加',
            'decreasing': '📉 债务正在减少',
            'stable': '➡️  债务保持稳定',
            'insufficient_data': '❓ 数据不足，无法判断趋势'
        }
        print(f"\n📈 趋势: {trend_text.get(trend, '未知')}")

    violations = analyzer.check_thresholds()
    if violations:
        print(f"\n⚠️  阈值违规 ({len(violations)} 项):")
        for v in violations:
            print(f"   {v['type']}: {v['value']} (阈值: {v['threshold']})")

    report_gen = ReportGenerator(results, history)
    report_gen.generate_html(args.output)
    print(f"\n📄 HTML报告已生成: {os.path.abspath(args.output)}")

    if args.json_output:
        with open(args.json_output, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=2, ensure_ascii=False)
        print(f"📄 JSON结果已保存: {os.path.abspath(args.json_output)}")

    if violations:
        sys.exit(1)
    sys.exit(0)


if __name__ == '__main__':
    main()
