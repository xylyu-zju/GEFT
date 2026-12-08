class TransistorAnalyzer:
    """晶体管分析器类"""
    
    def __init__(self, paths: List[Dict]):
        """初始化分析器"""
        self.paths = paths

    def find_final_pairs(self) -> List[Dict]:
        """查找最终对称对"""
        final_pairs = []
        path_groups = defaultdict(list)

        # 按路径前缀分组
        for path in self.paths:
            path_prefix = tuple(path['processed_path'][:-1])  # 去掉最后一个节点
            if path_prefix:
                path_groups[path_prefix].append(path)

        # 检查每组路径
        for path_prefix, grouped_paths in path_groups.items():
            if len(grouped_paths) >= 2:  # 至少两个路径
                # 检查每个路径的G、D、S节点
                g_nodes = set()
                d_nodes = set()
                s_nodes = set()

                for path in grouped_paths:
                    for node in path['processed_path']:
                        if node.endswith('_G'):
                            g_nodes.add(node)
                        elif node.endswith('_D'):
                            d_nodes.add(node)
                        elif node.endswith('_S'):
                            s_nodes.add(node)

                # 如果G、D、S节点都存在，记录为final pair
                if g_nodes and d_nodes and s_nodes:
                    final_pairs.append({
                        'path_prefix': path_prefix,
                        'g_nodes': list(g_nodes),
                        'd_nodes': list(d_nodes),
                        's_nodes': list(s_nodes)
                    })

        return final_pairs