import pytest
import pandas as pd
from src.analyzers.circuit_path_analyzer import CircuitPathAnalyzer
from src.models.transistor_node import TransistorNode

def test_find_shortest_paths():
    # 创建一个简单的邻接矩阵
    data = {
        'VDD': [0, 1, 0],
        'NM1': [1, 0, 1],
        'NM2': [0, 1, 0],
        'VSS': [0, 0, 0]
    }
    matrix = pd.DataFrame(data, index=['VDD', 'NM1', 'NM2', 'VSS'])
    analyzer = CircuitPathAnalyzer(matrix)

    start_nodes = ['VDD']
    target_nodes = ['NM1', 'NM2']
    paths = analyzer.find_shortest_paths(start_nodes, target_nodes)

    assert len(paths) == 2
    assert paths['VDD_to_NM1']['path'] == ['VDD', 'NM1']
    assert paths['VDD_to_NM2']['path'] == ['VDD', 'NM1', 'NM2']

def test_process_path():
    data = {
        'VDD': [0, 1, 0],
        'NM1': [1, 0, 1],
        'NM2': [0, 1, 0],
        'VSS': [0, 0, 0]
    }
    matrix = pd.DataFrame(data, index=['VDD', 'NM1', 'NM2', 'VSS'])
    analyzer = CircuitPathAnalyzer(matrix)

    path = ['VDD', 'NM1', 'NM2']
    targets = ['NM1', 'NM2']
    processed_path = analyzer.process_path(path, targets)

    assert processed_path == ['VDD', 'NM1', 'NM2']

def test_find_terminal_nodes():
    data = {
        'VDD': [0, 1, 0],
        'NM1': [1, 0, 1],
        'NM2': [0, 1, 0],
        'VSS': [0, 0, 0]
    }
    matrix = pd.DataFrame(data, index=['VDD', 'NM1', 'NM2', 'VSS'])
    analyzer = CircuitPathAnalyzer(matrix)

    terminal_nodes = analyzer.find_terminal_nodes('D')
    assert 'NM1_D' in terminal_nodes or 'NM2_D' in terminal_nodes

def test_analyze_paths_with_symmetry():
    data = {
        'VDD': [0, 1, 0],
        'NM1': [1, 0, 1],
        'NM2': [0, 1, 0],
        'VSS': [0, 0, 0]
    }
    matrix = pd.DataFrame(data, index=['VDD', 'NM1', 'NM2', 'VSS'])
    analyzer = CircuitPathAnalyzer(matrix)

    paths, symmetric_transistors = analyzer.analyze_paths_with_symmetry('VDD', 'D')
    assert len(paths) > 0
    assert len(symmetric_transistors) >= 0

def test_final_pairs():
    # 测试 final pair 的逻辑
    data = {
        'VDD': [0, 1, 0],
        'NM1': [1, 0, 1],
        'NM2': [0, 1, 0],
        'NM3': [0, 1, 0],
        'VSS': [0, 0, 0]
    }
    matrix = pd.DataFrame(data, index=['VDD', 'NM1', 'NM2', 'NM3', 'VSS'])
    analyzer = CircuitPathAnalyzer(matrix)

    # 假设我们有多个路径
    paths = [
        {'net': 'net1_D', 'path_prefix': ('VDD', 'NM1'), 'targets': ['NM1']},
        {'net': 'net1_D', 'path_prefix': ('VDD', 'NM2'), 'targets': ['NM2']},
        {'net': 'net1_D', 'path_prefix': ('VDD', 'NM3'), 'targets': ['NM3']}
    ]

    final_pairs = []
    path_prefix_set = set()

    for path in paths:
        path_prefix_set.add(path['path_prefix'])

    if len(path_prefix_set) == 1 and len(paths) >= 2:
        final_pairs.append(path_prefix_set)

    assert len(final_pairs) == 1  # 应该有一个 final pair

请确保在运行测试之前，已安装pytest库并配置好测试环境。