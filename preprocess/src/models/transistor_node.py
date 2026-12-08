import os
import re
import pandas as pd
import networkx as nx
from collections import defaultdict, Counter
import logging
from typing import Dict, List, Set, Tuple, Optional, Any

class TransistorNode:
    """晶体管节点处理类"""
    
    @staticmethod
    def is_transistor_node(node: str) -> bool:
        """检查是否为任何NM或PM格式的节点"""
        return bool(re.match(r'^(NM|PM)\d+', node))
    
    @staticmethod
    def strip_digits(node: str) -> str:
        """去除节点名称中的数字"""
        return re.sub(r'\d+', '', node)
    
    @staticmethod
    def extract_info(node: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """从晶体管节点名中提取前缀、数字和类型"""
        match = re.search(r'(NM|PM)(\d+)(?:_([DSG]))?', node)
        if match:
            prefix = match.group(1)  # NM 或 PM
            number = match.group(2)  # 数字部分
            node_type = match.group(3) if match.group(3) else ""  # D, S, G 或空
            return prefix, number, node_type
        return None, None, None
    
    @staticmethod
    def extract_prefix(node: str) -> Optional[str]:
        """从晶体管节点名中提取前缀+编号 (如NM5)"""
        match = re.search(r'(NM|PM)(\d+)', node)
        if match:
            return f"{match.group(1)}{match.group(2)}"
        return None

    @staticmethod
    def is_final_pair(paths: List[Dict]) -> bool:
        """判断是否为final pair"""
        path_prefixes = defaultdict(set)
        
        for path in paths:
            prefix = tuple(path['processed_path'][:-1])  # 去掉最后一个节点
            path_prefixes[prefix].add(path['targets'])
        
        # 检查是否有大于等于两个MOS管的节点类型G、D、S接的每个最短路径的pair path prefix都相同
        for prefix, targets in path_prefixes.items():
            if len(targets) >= 2:
                return True
        
        return False