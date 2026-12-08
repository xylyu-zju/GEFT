from typing import List, Dict  # 添加此行
from collections import defaultdict
import re
import logging

logger = logging.getLogger(__name__)

class SymmetryAnalyzer:
    """对称性分析类"""
    
    def analyze_final_pairs(all_paths: List[Dict]) -> List[Dict]:
        """
        分析DGS三端口共同的对称晶体管
        只对 start 为 VDD 的路径进行处理
        针对每个 net 组，遍历 D 端口的每一个 pair（如 "NM1, NM3"），将其元素与 G、S 端口所有 pair 的元素逐一比对。
        如果 D 端口的某个 pair里大于等于2个元素 在 G 和 S 端口所有 pair 中出现次数总和大于等于2，则认为该 pair 是 final pair。
        """
        net_groups = defaultdict(dict)

        # 只处理 start 为 VDD 的路径，并按net编号组织
        for path in all_paths:
            match = re.match(r'net(\d+)_([DSG])', path['net'])
            if match and path.get('start') == 'VDD':
                net_num = match.group(1)
                pin_type = match.group(2)
                net_groups[net_num][pin_type] = path

        logger.info(f"找到 {len(net_groups)} 个 VDD 网络组进行对称性分析")

        for net_num, pins in net_groups.items():
            if not {'D', 'G', 'S'}.issubset(pins.keys()):
                continue

            # 解析每个pin类型的pairs
            pin_pairs = {}
            for pin_type in ['D', 'G', 'S']:
                if 'pair' not in pins[pin_type] or not pins[pin_type]['pair']:
                    pin_pairs[pin_type] = []
                    continue
                    
                pairs = []
                for p in pins[pin_type]['pair'].split(';'):
                    if p.strip():
                        elements = [elem.strip() for elem in p.split(',') if elem.strip()]
                        if elements:
                            pairs.append(elements)
                pin_pairs[pin_type] = pairs
            
            # 检查D管脚的每个pair
            final_pairs = []
            for d_pair in pin_pairs['D']:
                d_set = set(d_pair)
                
                # 对每个D元素单独处理
                for d_elem in d_pair:
                    # 找到包含d_elem的G pairs
                    matching_g_pairs = []
                    for g_pair in pin_pairs['G']:
                        if d_elem in g_pair:
                            matching_g_pairs.append(g_pair)
                    
                    # 找到包含d_elem的S pairs
                    matching_s_pairs = []
                    for s_pair in pin_pairs['S']:
                        if d_elem in s_pair:
                            matching_s_pairs.append(s_pair)
                    
                    # 只有同时找到G和S的匹配pairs时才继续
                    if not matching_g_pairs or not matching_s_pairs:
                        continue
                    
                    # 检查每个G pair和S pair的组合
                    for g_pair in matching_g_pairs:
                        g_set = set(g_pair)
                        
                        for s_pair in matching_s_pairs:
                            s_set = set(s_pair)
                            
                            # 计算三端共有的元素
                            common_elements = d_set.intersection(g_set).intersection(s_set)
                            
                            # 如果共有元素至少有2个，添加到结果
                            if len(common_elements) >= 2:
                                final_pairs.append(', '.join(sorted(common_elements)))
            
            # 去除可能的重复项
            final_pairs = list(dict.fromkeys(final_pairs))
            
            # 保存final_pair结果
            if final_pairs:
                pins['D']['final_pair'] = '; '.join(final_pairs)
                logger.debug(f"网络 {net_num} 找到对称晶体管: {pins['D']['final_pair']}")
                logger.info(f"网络 {net_num} 找到 {len(final_pairs)} 组对称晶体管")

        return all_paths

    @staticmethod
    def prepare_for_output(paths: List[Dict]) -> List[Dict]:
        """准备路径数据用于输出"""
        for path in paths:
            # 转换path_prefix为字符串表示以便于CSV存储
            if isinstance(path['path_prefix'], tuple):
                path['path_prefix'] = ', '.join(path['path_prefix'])
            
            # 确保final_pair字段存在
            if 'final_pair' not in path:
                path['final_pair'] = ''
                
        return paths