# import os
# import re
# import pandas as pd
# import networkx as nx
# from collections import defaultdict, Counter
# import logging
# from typing import Dict, List, Set, Tuple, Optional, Any
# from models import TransistorNode
# # 配置日志
# logging.basicConfig(level=logging.INFO, 
#                     format='%(asctime)s - %(levelname)s - %(message)s')
# logger = logging.getLogger(__name__)

# class CircuitPathAnalyzer:
#     """电路路径分析器类"""
    
#     def __init__(self, matrix: pd.DataFrame):
#         """初始化分析器"""
#         self.matrix = matrix
#         self.nodes = matrix.index.tolist()
#         self.graph = nx.from_pandas_adjacency(matrix)
        
#     def find_shortest_paths(self, start_nodes: List[str], target_nodes: List[str]) -> Dict[str, Dict]:
#         """从起点到终点寻找最短路径，使用更高效的算法"""
#         paths = {}
        
#         for start in start_nodes:
#             try:
#                 shortest_paths = nx.single_source_shortest_path(self.graph, start)
                
#                 for target in target_nodes:
#                     if target in shortest_paths:
#                         path_key = f"{start}_to_{target}"
#                         paths[path_key] = {
#                             'start': start,
#                             'target': target,
#                             'path': shortest_paths[target]
#                         }
#             except (nx.NetworkXNoPath, nx.NodeNotFound) as e:
#                 logger.warning(f"路径计算错误: {e} (起点: {start})")
#                 continue
        
#         return paths
    
#     def process_path(self, path: List[str], targets: List[str]) -> List[str]:
#         """处理路径，优化识别对应晶体管过程"""
#         processed = []
        
#         target_transistors = {}
#         transistor_numbers = defaultdict(set)
        
#         for target in targets:
#             prefix, number, _ = TransistorNode.extract_info(target)
#             if prefix and number:
#                 target_transistors[(prefix, number)] = target
#                 transistor_numbers[prefix].add(number)
        
#         for node in path:
#             prefix, number, _ = TransistorNode.extract_info(node)
            
#             if prefix and number and prefix in transistor_numbers and number in transistor_numbers[prefix]:
#                 new_node = node.replace(f"{prefix}{number}", f"{prefix}")
#                 processed.append(new_node)
#             elif TransistorNode.is_transistor_node(node):
#                 processed.append(node)
#             else:
#                 processed.append(TransistorNode.strip_digits(node))
        
#         return processed
    
#     def find_source_nodes(self, source_type: str) -> List[str]:
#         """查找特定类型的源节点（VDD/VSS）"""
#         if source_type.upper() == "VDD":
#             return [n for n in self.nodes if n.upper() == "VDD"]
#         elif source_type.upper() == "VSS":
#             return [n for n in self.nodes if n.upper() == "VSS"]
#         return []
    
#     def find_terminal_nodes(self, terminal_suffix: str) -> List[str]:
#         """查找特定后缀的晶体管端口节点"""
#         target_pattern = f'^(NM|PM)\\d+_{terminal_suffix}$'
#         return [n for n in self.nodes if re.match(target_pattern, n)]
    
#     def analyze_paths_with_symmetry(self, start_type: str, target_suffix: str) -> Tuple[List[Dict], Set[str]]:
#         """分析特定类型的路径并识别对称结构"""
#         start_nodes = self.find_source_nodes(start_type)
#         if not start_nodes:
#             logger.warning(f"未找到{start_type}节点")
#             return [], set()
        
#         target_nodes = self.find_terminal_nodes(target_suffix)
#         if not target_nodes:
#             logger.warning(f"未找到晶体管的{target_suffix}端节点")
#             return [], set()
        
#         paths = self.find_shortest_paths(start_nodes, target_nodes)
#         if not paths:
#             logger.warning(f"未找到从{start_type}到晶体管{target_suffix}端的路径")
#             return [], set()
        
#         processed_paths = {}
#         for key, path_info in paths.items():
#             processed = self.process_path(path_info['path'], target_nodes)
#             path_info['processed_path'] = processed
#             processed_paths[key] = path_info
        
#         path_groups = defaultdict(list)
#         for key, path_info in processed_paths.items():
#             path_without_last = tuple(path_info['processed_path'][:-1] if path_info['processed_path'] else [])
#             if path_without_last:
#                 path_groups[path_without_last].append(key)
        
#         path_info_list = []
#         net_id = 1
#         symmetric_transistors_set = set()
        
#         for path_prefix, keys in path_groups.items():
#             group_paths = [processed_paths[k] for k in keys]
#             targets = [data['target'] for data in group_paths]
#             is_symmetric = len(keys) >= 2
            
#             transistor_pairs = []
#             for target in targets:
#                 prefix = TransistorNode.extract_prefix(target)
#                 if prefix:
#                     transistor_pairs.append(prefix)
            
#             path_info = {
#                 'net': f'net{net_id}_{target_suffix}',
#                 'start': start_type,
#                 'path_prefix': path_prefix,
#                 'targets': ', '.join(targets),
#                 'node_count': len(path_prefix),
#                 'is_symmetric': is_symmetric,
#                 'pair': ', '.join(sorted(set(transistor_pairs)))
#             }
            
#             if is_symmetric:
#                 transistor_info = []
#                 for target in targets:
#                     prefix, number, node_type = TransistorNode.extract_info(target)
#                     if prefix and number:
#                         transistor_info.append((prefix, number, node_type))
                
#                 transistor_numbers = [info[1] for info in transistor_info]
#                 number_counts = Counter(transistor_numbers)
                
#                 symmetric_numbers = [num for num, count in number_counts.items() if count >= 2]
                
#                 symmetric_transistors = [f"{info[0]}{info[1]}" for info in transistor_info 
#                                         if info[1] in symmetric_numbers]
                
#                 symmetric_transistors_set.update(symmetric_transistors)
            
#             path_info_list.append(path_info)
#             net_id += 1
        
#         return path_info_list, symmetric_transistors_set

#     def identify_diff_pairs(self, all_paths: List[Dict]) -> List[Dict]:
#         """
#         识别差分对 (diff pair)
#         查找所有 MOS 管的 G、D、S 节点接的最短路径 path_prefix
#         将 G、D、S 接的每个最短路径分别都相同的大于等于两个的 MOS 管认为是 diff pair
#         返回每个晶体管节点及其所属的差分对编号
#         """
#         # 按 MOS 管和端口类型组织路径信息
#         mos_paths = defaultdict(lambda: defaultdict(list))
        
#         for path in all_paths:
#             for target in path['targets'].split(', '):
#                 prefix, number, node_type = TransistorNode.extract_info(target)
#                 if prefix and number and node_type in ['G', 'D', 'S']:
#                     mos_id = f"{prefix}{number}"
#                     # 存储该 MOS 管特定端口类型的路径前缀
#                     mos_paths[mos_id][node_type].append(tuple(path['path_prefix']))
        
#         # 按路径前缀组织 MOS 管
#         # 格式: {('G_prefix1', 'D_prefix1', 'S_prefix1'): ['NM1', 'NM3', ...], ...}
#         path_groups = defaultdict(list)
        
#         for mos_id, node_paths in mos_paths.items():
#             # 只处理有 G、D、S 三个端口路径的 MOS 管
#             if len(node_paths) == 3 and all(node_type in node_paths for node_type in ['G', 'D', 'S']):
#                 # 为每个端口选择第一个路径前缀 (通常只有一个)
#                 g_path = node_paths['G'][0] if node_paths['G'] else None
#                 d_path = node_paths['D'][0] if node_paths['D'] else None
#                 s_path = node_paths['S'][0] if node_paths['S'] else None
                
#                 if g_path and d_path and s_path:
#                     # 创建端口路径组合键
#                     path_key = (g_path, d_path, s_path)
#                     path_groups[path_key].append(mos_id)
        
#         # 形成差分对结果（转换为所需的格式）
#         diff_pair_nodes = []
#         diffpair_counter = 1
        
#         for path_key, mos_group in path_groups.items():
#             # 只有当组内有至少两个 MOS 管时才认为是差分对
#             if len(mos_group) >= 2:
#                 diffpair_name = f"diffpair_{diffpair_counter}"
                
#                 # 为每个 MOS 管创建条目
#                 for mos_id in mos_group:
#                     diff_pair_nodes.append({
#                         'Node': mos_id,
#                         'diffpair': diffpair_name
#                     })
                
#                 diffpair_counter += 1
        
#         return diff_pair_nodes
    
#     def identify_current_mirrors(self) -> List[Dict]:
#         """识别电路中的电流镜结构"""
#         logger.info("开始识别电流镜结构...")
#         current_mirrors = []
        
#         # 提取所有晶体管设备
#         nmos_devices = {}
#         pmos_devices = {}
        
#         # 收集所有NMOS和PMOS节点
#         for node in self.nodes:
#             prefix, number, node_type = TransistorNode.extract_info(node)
#             if not prefix or not number or not node_type:
#                 continue
            
#             transistor_key = f"{prefix}{number}"
            
#             if prefix == "NM":
#                 if transistor_key not in nmos_devices:
#                     nmos_devices[transistor_key] = {}
#                 nmos_devices[transistor_key][node_type] = node
#             elif prefix == "PM":
#                 if transistor_key not in pmos_devices:
#                     pmos_devices[transistor_key] = {}
#                 pmos_devices[transistor_key][node_type] = node
        
#         # 检查晶体管数据是否完整
#         nmos_keys = list(nmos_devices.keys())
#         for key in list(nmos_devices.keys()):
#             if not all(port in nmos_devices[key] for port in ['G', 'D', 'S']):
#                 logger.warning(f"NMOS {key} 缺少必要的端口，将被排除")
#                 nmos_keys.remove(key)
#                 del nmos_devices[key]
        
#         pmos_keys = list(pmos_devices.keys())
#         for key in list(pmos_devices.keys()):
#             if not all(port in pmos_devices[key] for port in ['G', 'D', 'S']):
#                 logger.warning(f"PMOS {key} 缺少必要的端口，将被排除")
#                 pmos_keys.remove(key)
#                 del pmos_devices[key]
        
#         logger.info(f"发现 {len(nmos_keys)} 个完整的 NMOS 和 {len(pmos_keys)} 个完整的 PMOS")
        
#         # 识别NMOS电流镜
#         nmos_candidates = []
#         nmos_home_key = []
#         nmos_sun_key = []
        
#         for transistor_key in nmos_keys:
#             # 获取G和D端节点
#             g_node = nmos_devices[transistor_key]['G']
#             d_node = nmos_devices[transistor_key]['D']
            
#             # 检查G和D端的连接情况
#             g_connections = set(node for node in self.nodes if self.matrix.at[g_node, node] > 0)
#             d_connections = set(node for node in self.nodes if self.matrix.at[d_node, node] > 0)
            
#             # 去除自身连接
#             nmos_self_nodes = {nmos_devices[transistor_key]['G'], 
#                             nmos_devices[transistor_key]['D'], 
#                             nmos_devices[transistor_key]['S']}
            
#             # 计算外部连接
#             g_external = g_connections - nmos_self_nodes
#             d_external = d_connections - nmos_self_nodes
            
#             # 检查是否存在共同的外部连接节点
#             common_external = g_external & d_external
#             logger.debug(f"NMOS {transistor_key} 的G和D连接到的外部公共节点: {common_external}")
            
#             # 根据共同外部节点的数量分类
#             if common_external:
#                 nmos_candidates.append(transistor_key)
                
#                 if len(common_external) >= 2:
#                     nmos_home_key.append(transistor_key)
#                     logger.debug(f"NMOS {transistor_key} 是home_key，G和D连接到多个外部公共节点: {common_external}")
#                 elif len(common_external) >= 1:
#                     nmos_sun_key.append(transistor_key)
#                     logger.debug(f"NMOS {transistor_key} 是sun_key，G和D连接到单个外部公共节点: {common_external}")
        
#         # 根据G端连接分组NMOS候选者
#         nmos_groups = {}
#         processed_nmos = set()
        
#         # 从每个home_key开始形成组
#         for home_key in nmos_home_key:
#             if home_key in processed_nmos:
#                 continue
            
#             g_node = nmos_devices[home_key]['G']
#             current_group = [home_key]
#             processed_nmos.add(home_key)
            
#             # 查找所有G端相连的其他NMOS
#             for other_key in nmos_keys:  # 注意：这里使用 nmos_keys 而不是 nmos_key
#                 if other_key == home_key or other_key in processed_nmos:
#                     continue
                    
#                 # 确保 other_key 在 nmos_devices 中并有 G 键
#                 if other_key not in nmos_devices or 'G' not in nmos_devices[other_key]:
#                     logger.warning(f"跳过无效的 NMOS 键: {other_key}")
#                     continue
                    
#                 other_g = nmos_devices[other_key]['G']
                
#                 # 检查直接连接
#                 if self.matrix.at[g_node, other_g] > 0:
#                     current_group.append(other_key)
#                     processed_nmos.add(other_key)
#                     continue
                    
#                 # 检查通过第三节点间接连接
#                 g_connections = set(node for node in self.nodes if self.matrix.at[g_node, node] > 0)
#                 other_g_connections = set(node for node in self.nodes if self.matrix.at[other_g, node] > 0)
                
#                 if g_connections & other_g_connections:
#                     current_group.append(other_key)
#                     processed_nmos.add(other_key)
            
#             # 只有当组中至少有2个晶体管时才视为电流镜
#             if len(current_group) >= 2:
#                 group_key = tuple(sorted(current_group))
#                 nmos_groups[group_key] = current_group
        
#         # 将NMOS电流镜添加到结果中
#         curr_mirror_id = 1
#         for group in nmos_groups.values():
#             mirror_name = f"current_mirror_{curr_mirror_id}"
#             for transistor in group:
#                 current_mirrors.append({
#                     'transistor': transistor,
#                     # 'type': 'NMOS',
#                     'group': mirror_name
#                 })
#             curr_mirror_id += 1
                
#         # 识别PMOS电流镜（完整实现）
#         # 识别PMOS电流镜（完整实现）
#         pmos_candidates = []
#         pmos_home_key = []
#         pmos_sun_key = []

#         for transistor_key in pmos_keys:
#             # 获取G和S端节点（PMOS电流镜通常是G和S相连）
#             g_node = pmos_devices[transistor_key]['G']
#             s_node = pmos_devices[transistor_key]['S']
            
#             # 检查G和S端的连接情况
#             g_connections = set(node for node in self.nodes if self.matrix.at[g_node, node] > 0)
#             s_connections = set(node for node in self.nodes if self.matrix.at[s_node, node] > 0)
            
#             # 去除自身连接
#             pmos_self_nodes = {pmos_devices[transistor_key]['G'], 
#                             pmos_devices[transistor_key]['D'], 
#                             pmos_devices[transistor_key]['S']}
            
#             # 计算外部连接
#             g_external = g_connections - pmos_self_nodes
#             s_external = s_connections - pmos_self_nodes
            
#             # 检查是否存在共同的外部连接节点
#             common_external = g_external & s_external
#             logger.debug(f"PMOS {transistor_key} 的G和S连接到的外部公共节点: {common_external}")
            
#             # 根据共同外部节点的数量分类
#             if common_external:
#                 pmos_candidates.append(transistor_key)
                
#                 if len(common_external) >= 2:
#                     pmos_home_key.append(transistor_key)
#                     logger.debug(f"PMOS {transistor_key} 是home_key，G和S连接到多个外部公共节点: {common_external}")
#                 elif len(common_external) >= 1:
#                     pmos_sun_key.append(transistor_key)
#                     logger.debug(f"PMOS {transistor_key} 是sun_key，G和S连接到单个外部公共节点: {common_external}")

#         # 根据G端连接分组PMOS候选者
#         pmos_groups = {}
#         processed_pmos = set()

#         # 从每个home_key开始形成组
#         for home_key in pmos_home_key:
#             if home_key in processed_pmos:
#                 continue
            
#             g_node = pmos_devices[home_key]['G']
#             current_group = [home_key]
#             processed_pmos.add(home_key)
            
#             # 查找所有G端相连的其他PMOS
#             for other_key in pmos_keys:
#                 if other_key == home_key or other_key in processed_pmos:
#                     continue
                    
#                 # 确保other_key在pmos_devices中并有G键
#                 if other_key not in pmos_devices or 'G' not in pmos_devices[other_key]:
#                     logger.warning(f"跳过无效的PMOS键: {other_key}")
#                     continue
                    
#                 other_g = pmos_devices[other_key]['G']
                
#                 # 检查直接连接
#                 if self.matrix.at[g_node, other_g] > 0:
#                     current_group.append(other_key)
#                     processed_pmos.add(other_key)
#                     continue
                    
#                 # 检查通过第三节点间接连接
#                 g_connections = set(node for node in self.nodes if self.matrix.at[g_node, node] > 0)
#                 other_g_connections = set(node for node in self.nodes if self.matrix.at[other_g, node] > 0)
                
#                 if g_connections & other_g_connections:
#                     current_group.append(other_key)
#                     processed_pmos.add(other_key)
            
#             # 只有当组中至少有2个晶体管时才视为电流镜
#             if len(current_group) >= 2:
#                 group_key = tuple(sorted(current_group))
#                 pmos_groups[group_key] = current_group

#         # 将PMOS电流镜添加到结果中
#         for group in pmos_groups.values():
#             mirror_name = f"current_mirror_{curr_mirror_id}"
#             for transistor in group:
#                 current_mirrors.append({
#                     'transistor': transistor,
#                     # 'type': 'PMOS',
#                     'group': mirror_name
#                 })
#             curr_mirror_id += 1
            
#         logger.info(f"共识别出 {len(current_mirrors)} 个晶体管属于电流镜结构")
#         return current_mirrors  
#         # def identify_current_mirrors(self) -> List[Dict]:
#     #     """
#     #     从邻接矩阵中识别电流镜
        
#     #     NMOS电流镜条件: 
#     #     - 找到每个NMOS对应的G和D端是否连接到除自身外同一个节点
#     #     - 寻找G端与其他NMOS的G端相连的所有NMOS
#     #     - 组合大于等于2时视为电流镜
        
#     #     PMOS电流镜条件:
#     #     - 找到每个PMOS对应的G和S端是否连接到除自身外同一个节点
#     #     - 寻找G端与其他PMOS的G端相连的所有PMOS
#     #     - 组合大于等于2时视为电流镜
        
#     #     返回晶体管节点及其所属的电流镜编号
#     #     """
#     #     # 提取所有晶体管节点信息
#     #     transistor_nodes = {}  # 格式: {晶体管前缀+编号: {D: D节点, G: G节点, S: S节点}}
        
#     #     # 构建晶体管节点映射
#     #     for node in self.nodes:
#     #         prefix, number, node_type = TransistorNode.extract_info(node)
#     #         if prefix and number and node_type in ['D', 'G', 'S']:
#     #             transistor_key = f"{prefix}{number}"
#     #             if transistor_key not in transistor_nodes:
#     #                 transistor_nodes[transistor_key] = {}
#     #             transistor_nodes[transistor_key][node_type] = node
        
#     #     # 分离NMOS和PMOS器件，要求每个晶体管都有完整的D、G、S端口
#     #     nmos_devices = {key: nodes for key, nodes in transistor_nodes.items() 
#     #                 if key.startswith('NM') and set(nodes.keys()) >= {'D', 'G', 'S'}}
#     #     pmos_devices = {key: nodes for key, nodes in transistor_nodes.items() 
#     #                 if key.startswith('PM') and set(nodes.keys()) >= {'D', 'G', 'S'}}
        
#     #     logger.info(f"识别到 {len(nmos_devices)} 个NMOS和 {len(pmos_devices)} 个PMOS")
        
#     #     current_mirror_results = []
        
#     #     # ------------- 处理NMOS电流镜 -------------
#     #     nmos_candidates = []
#     #     nmos_home_key = []  # G和D连接到大于等于2个相同节点的NMOS
#     #     nmos_sun_key = []   # G和D有共同连接点但少于2个的NMOS
#     #     # 找到G和D连到相同外部节点的NMOS
#     #     for nmos_key, nodes in nmos_devices.items():
#     #         g_node = nodes['G']
#     #         d_node = nodes['D']
#     #         # print(f"NMOS {nmos_key} 的G端: {g_node}, D端: {d_node}")
#     #         # 获取G和D连接到的所有节点
#     #         g_connections = set(node for node in self.nodes if self.matrix.at[g_node, node] > 0 and node != g_node)
#     #         d_connections = set(node for node in self.nodes if self.matrix.at[d_node, node] > 0 and node != d_node)
            
#     #         # 排除属于当前晶体管自身的节点
#     #         nmos_self_nodes = set(nodes.values())
#     #         g_external = g_connections - nmos_self_nodes
#     #         d_external = d_connections - nmos_self_nodes
#     #         # print(f"NMOS {nmos_key} 的G端连接到的外部节点: {g_external}") 
#     #         # 检查是否存在共同的外部连接节点
#     #         common_external = g_external & d_external
#     #         print(f"NMOS {nmos_key} 的G和D连接到的外部公共节点: {common_external}")
#     #         # common_external = {n for n in common_external if n != nmos_key}
#     #         if len(common_external) == 1:
#     #             common_external_sun = common_external
#     #             print(f"NMOS {nmos_key} 的G和D连接到的唯一外部公共节点: {common_external}")
#     #         if len(common_external) > 1:
#     #             common_external_mom = common_external
#     #             print(f"NMOS {nmos_key} 的G和D连接到的多个外部公共节点: {common_external}")
#     #         # if nmos_key in common_external:
#     #         #     common_external.remove(nmos_key)
#     #         print(f"NMOS {nmos_key} 的G和D连接到的外部公共节点: {common_external}")
#     #         # print(f"NMOS {nmos_key} 的D端连接到的外部节点: {d_external}")
#     #         # print(f"NMOS {nmos_key} 的G和D连接到的外部公共节点: {common_external}")
#     #         # 优化逻辑：如果common_external只包含nmos_key本身，或等于{nmos_key}，则不认为是外部公共节点
#     #         if common_external :
#     #         #and not (len(common_external) == 1 and nmos_key in common_external):
#     #             nmos_candidates.append(nmos_key)
            
#     #         if len(common_external) > 1:
#     #             nmos_home_key.append(nmos_key)
#     #             logger.debug(f"NMOS {nmos_key} 是home_key，G和D连接到多个外部公共节点: {common_external}")
#     #         elif len(common_external) == 1:
#     #             nmos_sun_key.append(nmos_key)
#     #             logger.debug(f"NMOS {nmos_key} 的G和D连接到外部公共节点: {common_external}")
        
#     #     # 根据G端连接分组NMOS候选者
#     #     nmos_groups = {}
#     #     processed_nmos = set()
        
#     #     # for nmos_key in nmos_candidates:
#     #     #     if nmos_key in processed_nmos:
#     #     #         continue
#     #     for home_key in nmos_home_key:
#     #         if home_key in processed_nmos:
#     #             continue       
#     #         g_node = nmos_devices[nmos_key]['G']
#     #         current_group = [nmos_key]
#     #         processed_nmos.add(nmos_key)
            
#     #         # 查找所有G端相连的其他NMOS
#     #         for other_key in nmos_key:
#     #             if other_key == home_key or other_key in processed_nmos:
#     #                 continue
                    
#     #             other_g = nmos_devices[other_key]['G']
                
#     #             # 检查直接连接
#     #             if self.matrix.at[g_node, other_g] > 0:
#     #                 current_group.append(other_key)
#     #                 processed_nmos.add(other_key)
#     #                 continue
                    
#     #             # 检查通过第三节点间接连接
#     #             g_connections = set(node for node in self.nodes if self.matrix.at[g_node, node] > 0)
#     #             other_g_connections = set(node for node in self.nodes if self.matrix.at[other_g, node] > 0)
                
#     #             if g_connections & other_g_connections:
#     #                 current_group.append(other_key)
#     #                 processed_nmos.add(other_key)
            
#     #         # 只有当组中至少有2个晶体管时才视为电流镜
#     #         if len(current_group) >= 2:
#     #             group_key = tuple(sorted(current_group))
#     #             nmos_groups[group_key] = current_group
        
#     #     # 将NMOS电流镜添加到结果中
#     #     curr_mirror_id = 1
#     #     for group in nmos_groups.values():
#     #         mirror_name = f"current_mirror_{curr_mirror_id}"
#     #         for transistor in group:
#     #             current_mirror_results.append({
#     #                 'Node': transistor,
#     #                 'current_mirror': mirror_name
#     #             })
#     #         curr_mirror_id += 1
        
#     #     # ------------- 处理PMOS电流镜 -------------
#     #     pmos_candidates = []
        
#     #     # 找到G和S连到相同外部节点的PMOS
#     #     for pmos_key, nodes in pmos_devices.items():
#     #         g_node = nodes['G']
#     #         s_node = nodes['D']
            
#     #         # 获取G和S连接到的所有节点
#     #         g_connections = set(node for node in self.nodes if self.matrix.at[g_node, node] > 0 and node != g_node)
#     #         s_connections = set(node for node in self.nodes if self.matrix.at[s_node, node] > 0 and node != s_node)
            
#     #         # 排除属于当前晶体管自身的节点
#     #         pmos_self_nodes = set(nodes.values())
#     #         g_external = g_connections - pmos_self_nodes
#     #         s_external = s_connections - pmos_self_nodes
            
#     #         # 检查是否存在共同的外部连接节点
#     #         common_external = g_external & s_external
            
#     #         # if common_external:
#     #         if common_external:
#     #             pmos_candidates.append(pmos_key)
#     #             logger.debug(f"PMOS {pmos_key} 的G和S连接到外部公共节点: {common_external}")
        
#     #     # 根据G端连接分组PMOS候选者
#     #     pmos_groups = {}
#     #     processed_pmos = set()
        
#     #     for pmos_key in pmos_candidates:
#     #         if pmos_key in processed_pmos:
#     #             continue
                
#     #         g_node = pmos_devices[pmos_key]['G']
#     #         current_group = [pmos_key]
#     #         processed_pmos.add(pmos_key)
            
#     #         # 查找所有G端相连的其他PMOS
#     #         for other_key in pmos_candidates:
#     #             if other_key == pmos_key or other_key in processed_pmos:
#     #                 continue
                    
#     #             other_g = pmos_devices[other_key]['G']
                
#     #             # 检查直接连接
#     #             if self.matrix.at[g_node, other_g] > 0:
#     #                 current_group.append(other_key)
#     #                 processed_pmos.add(other_key)
#     #                 continue
                    
#     #             # 检查通过第三节点间接连接
#     #             # g_connections = set(node for node in self.nodes if self.matrix.at[g_node, node] > 0)
#     #             # other_g_connections = set(node for node in self.nodes if self.matrix.at[other_g, node] > 0)
                
#     #             # if g_connections #& other_g_connections:
#     #             #     current_group.append(other_key)
#     #             #     processed_pmos.add(other_key)
            
#     #         # 只有当组中至少有2个晶体管时才视为电流镜
#     #         if len(current_group) >= 2:
#     #             group_key = tuple(sorted(current_group))
#     #             pmos_groups[group_key] = current_group
        
#     #     # 将PMOS电流镜添加到结果中
#     #     for group in pmos_groups.values():
#     #         mirror_name = f"current_mirror_{curr_mirror_id}"
#     #         for transistor in group:
#     #             current_mirror_results.append({
#     #                 'Node': transistor,
#     #                 'current_mirror': mirror_name
#     #             })
#     #         curr_mirror_id += 1
        
#     #     logger.info(f"共识别出 {curr_mirror_id-1} 个电流镜")
#     #     return current_mirror_results
import os
import re
import pandas as pd
import networkx as nx
from collections import defaultdict, Counter
import logging
from typing import Dict, List, Set, Tuple, Optional, Any
from models import TransistorNode
# 配置日志
logging.basicConfig(level=logging.INFO, 
                    format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class CircuitPathAnalyzer:
    """电路路径分析器类"""
    
    def __init__(self, matrix: pd.DataFrame):
        """初始化分析器"""
        self.matrix = matrix
        self.nodes = matrix.index.tolist()
        self.graph = nx.from_pandas_adjacency(matrix)
        
    def find_shortest_paths(self, start_nodes: List[str], target_nodes: List[str]) -> Dict[str, Dict]:
        """从起点到终点寻找最短路径，使用更高效的算法"""
        paths = {}
        
        for start in start_nodes:
            try:
                shortest_paths = nx.single_source_shortest_path(self.graph, start)
                
                for target in target_nodes:
                    if target in shortest_paths:
                        path_key = f"{start}_to_{target}"
                        paths[path_key] = {
                            'start': start,
                            'target': target,
                            'path': shortest_paths[target]
                        }
            except (nx.NetworkXNoPath, nx.NodeNotFound) as e:
                logger.warning(f"路径计算错误: {e} (起点: {start})")
                continue
        
        return paths
    
    def process_path(self, path: List[str], targets: List[str]) -> List[str]:
        """处理路径，优化识别对应晶体管过程"""
        processed = []
        
        target_transistors = {}
        transistor_numbers = defaultdict(set)
        
        for target in targets:
            prefix, number, _ = TransistorNode.extract_info(target)
            if prefix and number:
                target_transistors[(prefix, number)] = target
                transistor_numbers[prefix].add(number)
        
        for node in path:
            prefix, number, _ = TransistorNode.extract_info(node)
            
            if prefix and number and prefix in transistor_numbers and number in transistor_numbers[prefix]:
                new_node = node.replace(f"{prefix}{number}", f"{prefix}")
                processed.append(new_node)
            elif TransistorNode.is_transistor_node(node):
                processed.append(node)
            else:
                processed.append(TransistorNode.strip_digits(node))
        
        return processed
    
    def find_source_nodes(self, source_type: str) -> List[str]:
        """查找特定类型的源节点（VDD/VSS）"""
        if source_type.upper() == "VDD":
            return [n for n in self.nodes if n.upper() == "VDD"]
        elif source_type.upper() == "VSS":
            return [n for n in self.nodes if n.upper() == "VSS"]
        return []
    
    def find_terminal_nodes(self, terminal_suffix: str) -> List[str]:
        """查找特定后缀的晶体管端口节点"""
        target_pattern = f'^(NM|PM)\\d+_{terminal_suffix}$'
        return [n for n in self.nodes if re.match(target_pattern, n)]
    
    def analyze_paths_with_symmetry(self, start_type: str, target_suffix: str) -> Tuple[List[Dict], Set[str]]:
        """分析特定类型的路径并识别对称结构"""
        start_nodes = self.find_source_nodes(start_type)
        if not start_nodes:
            logger.warning(f"未找到{start_type}节点")
            return [], set()
        
        target_nodes = self.find_terminal_nodes(target_suffix)
        if not target_nodes:
            logger.warning(f"未找到晶体管的{target_suffix}端节点")
            return [], set()
        
        paths = self.find_shortest_paths(start_nodes, target_nodes)
        if not paths:
            logger.warning(f"未找到从{start_type}到晶体管{target_suffix}端的路径")
            return [], set()
        
        processed_paths = {}
        for key, path_info in paths.items():
            processed = self.process_path(path_info['path'], target_nodes)
            path_info['processed_path'] = processed
            processed_paths[key] = path_info
        
        path_groups = defaultdict(list)
        for key, path_info in processed_paths.items():
            path_without_last = tuple(path_info['processed_path'][:-1] if path_info['processed_path'] else [])
            if path_without_last:
                path_groups[path_without_last].append(key)
        
        path_info_list = []
        net_id = 1
        symmetric_transistors_set = set()
        
        for path_prefix, keys in path_groups.items():
            group_paths = [processed_paths[k] for k in keys]
            targets = [data['target'] for data in group_paths]
            is_symmetric = len(keys) >= 2
            
            transistor_pairs = []
            for target in targets:
                prefix = TransistorNode.extract_prefix(target)
                if prefix:
                    transistor_pairs.append(prefix)
            
            path_info = {
                'net': f'net{net_id}_{target_suffix}',
                'start': start_type,
                'path_prefix': path_prefix,
                'targets': ', '.join(targets),
                'node_count': len(path_prefix),
                'is_symmetric': is_symmetric,
                'pair': ', '.join(sorted(set(transistor_pairs)))
            }
            
            if is_symmetric:
                transistor_info = []
                for target in targets:
                    prefix, number, node_type = TransistorNode.extract_info(target)
                    if prefix and number:
                        transistor_info.append((prefix, number, node_type))
                
                transistor_numbers = [info[1] for info in transistor_info]
                number_counts = Counter(transistor_numbers)
                
                symmetric_numbers = [num for num, count in number_counts.items() if count >= 2]
                
                symmetric_transistors = [f"{info[0]}{info[1]}" for info in transistor_info 
                                        if info[1] in symmetric_numbers]
                
                symmetric_transistors_set.update(symmetric_transistors)
            
            path_info_list.append(path_info)
            net_id += 1
        
        return path_info_list, symmetric_transistors_set

    def identify_diff_pairs(self, all_paths: List[Dict]) -> List[Dict]:
        """
        识别差分对 (diff pair)
        查找所有 MOS 管的 G、D、S 节点接的最短路径 path_prefix
        将 G、D、S 接的每个最短路径分别都相同的大于等于两个的 MOS 管认为是 diff pair
        返回每个晶体管节点及其所属的差分对编号
        """
        # 按 MOS 管和端口类型组织路径信息
        mos_paths = defaultdict(lambda: defaultdict(list))
        
        for path in all_paths:
            for target in path['targets'].split(', '):
                prefix, number, node_type = TransistorNode.extract_info(target)
                if prefix and number and node_type in ['G', 'D', 'S']:
                    mos_id = f"{prefix}{number}"
                    # 存储该 MOS 管特定端口类型的路径前缀
                    mos_paths[mos_id][node_type].append(tuple(path['path_prefix']))
        
        # 按路径前缀组织 MOS 管
        # 格式: {('G_prefix1', 'D_prefix1', 'S_prefix1'): ['NM1', 'NM3', ...], ...}
        path_groups = defaultdict(list)
        
        for mos_id, node_paths in mos_paths.items():
            # 只处理有 G、D、S 三个端口路径的 MOS 管
            if len(node_paths) == 3 and all(node_type in node_paths for node_type in ['G', 'D', 'S']):
                # 为每个端口选择第一个路径前缀 (通常只有一个)
                g_path = node_paths['G'][0] if node_paths['G'] else None
                d_path = node_paths['D'][0] if node_paths['D'] else None
                s_path = node_paths['S'][0] if node_paths['S'] else None
                
                if g_path and d_path and s_path:
                    # 创建端口路径组合键
                    path_key = (g_path, d_path, s_path)
                    path_groups[path_key].append(mos_id)
        
        # 形成差分对结果（转换为所需的格式）
        diff_pair_nodes = []
        diffpair_counter = 1
        
        for path_key, mos_group in path_groups.items():
            # 只有当组内有至少两个 MOS 管时才认为是差分对
            if len(mos_group) >= 2:
                diffpair_name = f"diffpair_{diffpair_counter}"
                
                # 为每个 MOS 管创建条目
                for mos_id in mos_group:
                    diff_pair_nodes.append({
                        'Node': mos_id,
                        'diffpair': diffpair_name
                    })
                
                diffpair_counter += 1
        
        return diff_pair_nodes
    
    def identify_current_mirrors(self) -> List[Dict]:
        """识别电路中的电流镜结构"""
        logger.info("开始识别电流镜结构...")
        current_mirrors = []
        
        # 提取所有晶体管设备
        nmos_devices = {}
        pmos_devices = {}
        
        # 收集所有NMOS和PMOS节点
        for node in self.nodes:
            prefix, number, node_type = TransistorNode.extract_info(node)
            if not prefix or not number or not node_type:
                continue
            
            transistor_key = f"{prefix}{number}"
            
            if prefix == "NM":
                if transistor_key not in nmos_devices:
                    nmos_devices[transistor_key] = {}
                nmos_devices[transistor_key][node_type] = node
            elif prefix == "PM":
                if transistor_key not in pmos_devices:
                    pmos_devices[transistor_key] = {}
                pmos_devices[transistor_key][node_type] = node
        
        # 检查晶体管数据是否完整
        nmos_keys = list(nmos_devices.keys())
        for key in list(nmos_devices.keys()):
            if not all(port in nmos_devices[key] for port in ['G', 'D', 'S']):
                logger.warning(f"NMOS {key} 缺少必要的端口，将被排除")
                nmos_keys.remove(key)
                del nmos_devices[key]
        
        pmos_keys = list(pmos_devices.keys())
        for key in list(pmos_devices.keys()):
            if not all(port in pmos_devices[key] for port in ['G', 'D', 'S']):
                logger.warning(f"PMOS {key} 缺少必要的端口，将被排除")
                pmos_keys.remove(key)
                del pmos_devices[key]
        
        logger.info(f"发现 {len(nmos_keys)} 个完整的 NMOS 和 {len(pmos_keys)} 个完整的 PMOS")
        
        # 识别NMOS电流镜
        nmos_candidates = []
        nmos_home_key = []
        nmos_sun_key = []
        
        for transistor_key in nmos_keys:
            # 获取G和D端节点
            g_node = nmos_devices[transistor_key]['G']
            d_node = nmos_devices[transistor_key]['D']
            
            # 检查G和D端的连接情况
            g_connections = set(node for node in self.nodes if self.matrix.at[g_node, node] > 0)
            d_connections = set(node for node in self.nodes if self.matrix.at[d_node, node] > 0)
            
            # 去除自身连接
            nmos_self_nodes = {nmos_devices[transistor_key]['G'], 
                            nmos_devices[transistor_key]['D'], 
                            nmos_devices[transistor_key]['S']}
            
            # 计算外部连接
            g_external = g_connections - nmos_self_nodes
            d_external = d_connections - nmos_self_nodes
            
            # 检查是否存在共同的外部连接节点
            common_external = g_external & d_external
            logger.debug(f"NMOS {transistor_key} 的G和D连接到的外部公共节点: {common_external}")
            
            # 根据共同外部节点的数量分类
            if common_external:
                nmos_candidates.append(transistor_key)
                
                if len(common_external) >= 2:
                    nmos_home_key.append(transistor_key)
                    logger.debug(f"NMOS {transistor_key} 是home_key，G和D连接到多个外部公共节点: {common_external}")
                elif len(common_external) >= 1:
                    nmos_sun_key.append(transistor_key)
                    logger.debug(f"NMOS {transistor_key} 是sun_key，G和D连接到单个外部公共节点: {common_external}")
        
        # 根据G端连接分组NMOS候选者
        nmos_groups = {}
        processed_nmos = set()
        
        # 从每个home_key开始形成组
        for home_key in nmos_home_key:
            if home_key in processed_nmos:
                continue
            
            g_node = nmos_devices[home_key]['G']
            current_group = [home_key]
            processed_nmos.add(home_key)
            
            # 查找所有G端相连的其他NMOS
            for other_key in nmos_keys:  # 注意：这里使用 nmos_keys 而不是 nmos_key
                if other_key == home_key or other_key in processed_nmos:
                    continue
                    
                # 确保 other_key 在 nmos_devices 中并有 G 键
                if other_key not in nmos_devices or 'G' not in nmos_devices[other_key]:
                    logger.warning(f"跳过无效的 NMOS 键: {other_key}")
                    continue
                    
                other_g = nmos_devices[other_key]['G']
                
                # 检查直接连接
                if self.matrix.at[g_node, other_g] > 0:
                    current_group.append(other_key)
                    processed_nmos.add(other_key)
                    continue
                    
                # 检查通过第三节点间接连接
                g_connections = set(node for node in self.nodes if self.matrix.at[g_node, node] > 0)
                other_g_connections = set(node for node in self.nodes if self.matrix.at[other_g, node] > 0)
                
                if g_connections & other_g_connections:
                    current_group.append(other_key)
                    processed_nmos.add(other_key)
            
            # 只有当组中至少有2个晶体管时才视为电流镜
            if len(current_group) >= 2:
                group_key = tuple(sorted(current_group))
                nmos_groups[group_key] = current_group
        
        # 将NMOS电流镜添加到结果中
        curr_mirror_id = 1
        for group in nmos_groups.values():
            mirror_name = f"current_mirror_{curr_mirror_id}"
            for transistor in group:
                current_mirrors.append({
                    'transistor': transistor,
                    # 'type': 'NMOS',
                    'group': mirror_name
                })
            curr_mirror_id += 1
                
        # 识别PMOS电流镜（完整实现）
        pmos_candidates = []
        pmos_home_key = []
        pmos_sun_key = []

        for transistor_key in pmos_keys:
            # 获取G和S端节点（PMOS电流镜通常是G和S相连）
            g_node = pmos_devices[transistor_key]['G']
            s_node = pmos_devices[transistor_key]['S']
            
            # 检查G和S端的连接情况
            g_connections = set(node for node in self.nodes if self.matrix.at[g_node, node] > 0)
            s_connections = set(node for node in self.nodes if self.matrix.at[s_node, node] > 0)
            
            # 去除自身连接
            pmos_self_nodes = {pmos_devices[transistor_key]['G'], 
                            pmos_devices[transistor_key]['D'], 
                            pmos_devices[transistor_key]['S']}
            
            # 计算外部连接
            g_external = g_connections - pmos_self_nodes
            s_external = s_connections - pmos_self_nodes
            
            # 检查是否存在共同的外部连接节点
            common_external = g_external & s_external
            logger.debug(f"PMOS {transistor_key} 的G和S连接到的外部公共节点: {common_external}")
            
            # 根据共同外部节点的数量分类
            if common_external:
                pmos_candidates.append(transistor_key)
                
                if len(common_external) >= 2:
                    pmos_home_key.append(transistor_key)
                    logger.debug(f"PMOS {transistor_key} 是home_key，G和S连接到多个外部公共节点: {common_external}")
                elif len(common_external) >= 1:
                    pmos_sun_key.append(transistor_key)
                    logger.debug(f"PMOS {transistor_key} 是sun_key，G和S连接到单个外部公共节点: {common_external}")

        # 根据G端连接分组PMOS候选者
        pmos_groups = {}
        processed_pmos = set()

        # 从每个home_key开始形成组
        for home_key in pmos_home_key:
            if home_key in processed_pmos:
                continue
            
            g_node = pmos_devices[home_key]['G']
            current_group = [home_key]
            processed_pmos.add(home_key)
            
            # 查找所有G端相连的其他PMOS
            for other_key in pmos_keys:
                if other_key == home_key or other_key in processed_pmos:
                    continue
                    
                # 确保other_key在pmos_devices中并有G键
                if other_key not in pmos_devices or 'G' not in pmos_devices[other_key]:
                    logger.warning(f"跳过无效的PMOS键: {other_key}")
                    continue
                    
                other_g = pmos_devices[other_key]['G']
                
                # 检查直接连接
                if self.matrix.at[g_node, other_g] > 0:
                    current_group.append(other_key)
                    processed_pmos.add(other_key)
                    continue
                    
                # 检查通过第三节点间接连接
                g_connections = set(node for node in self.nodes if self.matrix.at[g_node, node] > 0)
                other_g_connections = set(node for node in self.nodes if self.matrix.at[other_g, node] > 0)
                
                if g_connections & other_g_connections:
                    current_group.append(other_key)
                    processed_pmos.add(other_key)
            
            # 只有当组中至少有2个晶体管时才视为电流镜
            if len(current_group) >= 2:
                group_key = tuple(sorted(current_group))
                pmos_groups[group_key] = current_group

        # 将PMOS电流镜添加到结果中
        for group in pmos_groups.values():
            mirror_name = f"current_mirror_{curr_mirror_id}"
            for transistor in group:
                current_mirrors.append({
                    'transistor': transistor,
                    # 'type': 'PMOS',
                    'group': mirror_name
                })
            curr_mirror_id += 1
            
        logger.info(f"共识别出 {len(current_mirrors)} 个晶体管属于电流镜结构")
        return current_mirrors  

    def analyze_ds_to_power_paths(self) -> List[Dict]:
        """
        分析每个晶体管的D和S端到VDD和VSS的路径长度。
        
        返回一个列表，其中每个元素是一个字典，格式如下：
        {
            '器件名': 'NM1',
            'D到VDDnode count': 3,
            'D到VSSnode count': 2,
            'S到VDDnode count': 4,
            'S到VSSnode count': 1
        }
        """
        logger.info("开始分析D/S端到电源的路径...")
        results = []

        # 1. 找到所有晶体管及其D/S节点
        transistors = defaultdict(dict)
        for node in self.nodes:
            prefix, number, node_type = TransistorNode.extract_info(node)
            if prefix and number and node_type in ['D', 'S']:
                transistor_id = f"{prefix}{number}"
                transistors[transistor_id][node_type] = node
        
        # 2. 找到VDD和VSS节点
        vdd_nodes = self.find_source_nodes("VDD")
        vss_nodes = self.find_source_nodes("VSS")

        if not vdd_nodes:
            logger.warning("未在电路中找到VDD节点。")
        if not vss_nodes:
            logger.warning("未在电路中找到VSS节点。")

        # 3. 辅助函数计算最短路径长度
        def get_shortest_path_length(start_node, end_nodes):
            if not end_nodes:
                return 'N/A'
            
            min_len = float('inf')
            path_found = False
            for end_node in end_nodes:
                try:
                    # shortest_path_length返回的是边的数量，节点数 = 边数 + 1
                    length = nx.shortest_path_length(self.graph, source=start_node, target=end_node)
                    min_len = min(min_len, length + 1)
                    path_found = True
                except (nx.NetworkXNoPath, nx.NodeNotFound):
                    continue
            
            return min_len if path_found else 'N/A'

        # 4. 遍历每个晶体管进行分析
        for transistor_id, terminals in sorted(transistors.items()):
            row = {'mos': transistor_id}
            
            # 分析D端
            if 'D' in terminals:
                d_node = terminals['D']
                row['D_VDD'] = get_shortest_path_length(d_node, vdd_nodes)
                row['D_VSS'] = get_shortest_path_length(d_node, vss_nodes)
            else:
                row['D_VDD'] = 'N/A'
                row['D_VSS'] = 'N/A'

            # 分析S端
            if 'S' in terminals:
                s_node = terminals['S']
                row['S_VDD'] = get_shortest_path_length(s_node, vdd_nodes)
                row['S_VSS'] = get_shortest_path_length(s_node, vss_nodes)
            else:
                row['S_VDD'] = 'N/A'
                row['S_VSS'] = 'N/A'
            
            results.append(row)
            
        logger.info(f"完成路径分析，共处理 {len(results)} 个晶体管。")
        return results