import os
import pandas as pd
from analyzers.circuit_path_analyzer import CircuitPathAnalyzer
from analyzers.symmetry_analyzer import SymmetryAnalyzer
from utils.logging_utils import setup_logging

def main():
    """主函数，初始化电路分析过程"""
    setup_logging()
    
    # 指定数据目录和输出目录
    # data_dir = os.path.join(os.path.dirname(__file__), '../../data/try3_common')
    data_dir = os.path.join(os.path.dirname(__file__), '/home/xylv@iaclab.ic/python_code/try_compress/AnalogGenie/Dataset') 
    output_dir = os.path.join(os.path.dirname(__file__), '/home/xylv@iaclab.ic/python_code/try_compress/AnalogGenie/Dataset2')
    
    # 获取所有电路文件（包括子文件夹中的文件）
    circuit_files = []
    for root, _, files in os.walk(data_dir):
        for file in files:
            if file.endswith('.csv') and not file.endswith(('_symmetry.csv', '_paths.csv', '_final.csv', '_sym_summary.csv', '_annotation.csv','_current_mirrors.csv','detected_current_mirrors_annotation.csv','current_mirrors_result.csv','_currmirror.csv','current_mirror_analysis.csv','_diffpair.csv','current_mirrors_result_annotation1.csv')):
                circuit_files.append(os.path.join(root, file))
    
    if not circuit_files:
        print("未找到电路文件。")
        return
    
    for circuit_file in circuit_files:
        print(f"处理电路文件: {circuit_file}")
        
        # 读取邻接矩阵
        try:
            matrix = pd.read_csv(circuit_file, index_col=0)
        except Exception as e:
            print(f"读取文件失败: {e}")
            continue
        
        # 创建分析器实例
        analyzer = CircuitPathAnalyzer(matrix)
        
        # 分析路径
        all_paths = []
        terminal_types = ['D', 'S', 'G']
        source_types = ['VDD', 'VSS']
        
        for source in source_types:
            for terminal in terminal_types:
                print(f"分析{source}到晶体管{terminal}端路径的对称结构...")
                paths, _ = analyzer.analyze_paths_with_symmetry(source, terminal)
                all_paths.extend(paths)
        
        # 准备输出路径
        relative_path = os.path.relpath(circuit_file, data_dir)
        os.makedirs(os.path.dirname(os.path.join(output_dir, relative_path)), exist_ok=True)
        
        # 如果找到路径，进行深入分析
        if all_paths:
            print("分析三端口共同的对称晶体管...")
            all_paths = SymmetryAnalyzer.analyze_final_pairs(all_paths)
            
            # 识别差分对
            print("识别差分对 (diff pair)...")
            diff_pairs = analyzer.identify_diff_pairs(all_paths)
            
            # 保存详细路径分析结果
            output_file = os.path.join(output_dir, f"{os.path.splitext(relative_path)[0]}_symmetry.csv")
            pd.DataFrame(all_paths).to_csv(output_file, index=False)
            
            # 保存差分对结果
            diff_pair_file = os.path.join(output_dir, f"{os.path.splitext(relative_path)[0]}_diff_pairs.csv")
            pd.DataFrame(diff_pairs).to_csv(diff_pair_file, index=False)
            
            print(f"对称性分析结果已保存到: {output_file}")
        else:
            print("未找到任何有效路径")
        
        # 识别电流镜
        print("识别电流镜 (current mirrors)...")
        current_mirrors = analyzer.identify_current_mirrors()
        
        if current_mirrors:
            # 保存电流镜结果
            current_mirror_file = os.path.join(output_dir, f"{os.path.splitext(relative_path)[0]}_current_mirrors.csv")
            pd.DataFrame(current_mirrors).to_csv(current_mirror_file, index=False)
            print(f"电流镜识别结果已保存到: {current_mirror_file}")
            # print(f"共识别出 {len(set(cm['group'] for cm in current_mirrors))} 个电流镜")
        else:
            print("未找到任何电流镜")
    
        print("分析D/S端到电源的路径长度...")
        ds_path_results = analyzer.analyze_ds_to_power_paths()
        
        if ds_path_results:
            # 保存D/S路径分析结果
            ds_path_file = os.path.join(output_dir, f"{os.path.splitext(relative_path)[0]}_ds_paths.csv")
            pd.DataFrame(ds_path_results).to_csv(ds_path_file, index=False)
            print(f"D/S路径分析结果已保存到: {ds_path_file}")
        else:
            print("未生成D/S路径分析结果。")

if __name__ == '__main__':
    main()