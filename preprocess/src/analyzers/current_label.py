import os
import re
import pandas as pd
from collections import defaultdict

def extract_transistors(file_path):
    """从单个.cir文件中提取晶体管信息"""
    nmos_list = []  # 存储NMOS晶体管
    pmos_list = []  # 存储PMOS晶体管
    
    try:
        with open(file_path, 'r') as f:
            lines = f.readlines()
        
        for line in lines:
            line = line.strip()
            # 检查是否是晶体管行(以M开头)
            if line.startswith('M'):
                # 提取晶体管标识符
                parts = line.split()
                if parts:
                    transistor_id = parts[0]  # 如MM8, MM7等
                
                # 提取括号内的内容
                match = re.search(r'\((.*?)\)', line)
                if match:
                    pins_str = match.group(1)
                    pins = pins_str.split()
                    
                    if len(pins) >= 4:
                        d, g, s, b = pins
                        
                        # 判断是NMOS还是PMOS
                        if 'nmos4' in line:
                            nmos_list.append({
                                'id': transistor_id,
                                'D': d, 'G': g, 'S': s, 'B': b,
                                # 'original': line  # 保存原始行
                            })
                        elif 'pmos4' in line:
                            pmos_list.append({
                                'id': transistor_id,
                                'D': d, 'G': g, 'S': s, 'B': b,
                                # 'original': line  # 保存原始行
                            })
    except Exception as e:
        print(f"处理文件 {file_path} 时出错: {str(e)}")
    
    return nmos_list, pmos_list

def identify_nmos_current_mirrors(nmos_list):
    """识别NMOS电流镜"""
    current_mirrors = []
    processed = set()
    
    for i, nmos in enumerate(nmos_list):
        if i in processed:
            continue
        
        # 检查D和G是否相同(电流镜特征)
        if nmos['D'] == nmos['G']:
            gate_value = nmos['G']
            mirror_group = [i]
            
            # 查找相同G端的其他NMOS
            for j, other_nmos in enumerate(nmos_list):
                if j != i and j not in processed and other_nmos['G'] == gate_value:
                    mirror_group.append(j)
            
            # 至少两个晶体管才构成电流镜
            if len(mirror_group) > 1:
                current_mirrors.append(mirror_group)
                processed.update(mirror_group)
    
    return current_mirrors

def identify_pmos_current_mirrors(pmos_list):
    """识别PMOS电流镜"""
    current_mirrors = []
    processed = set()
    
    for i, pmos in enumerate(pmos_list):
        if i in processed:
            continue
        
        # 检查D和S是否相连
        if pmos['D'] == pmos['G']:
            gate_value = pmos['G']
            mirror_group = [i]
            
            # 查找相同G端的其他PMOS
            for j, other_pmos in enumerate(pmos_list):
                if j != i and j not in processed and other_pmos['G'] == gate_value:
                    mirror_group.append(j)
            
            if len(mirror_group) > 1:
                current_mirrors.append(mirror_group)
                processed.update(mirror_group)
    
    return current_mirrors

def create_result_table(nmos_list, pmos_list, nmos_mirrors, pmos_mirrors):
    """创建结果表格"""
    results = []
    
    # 添加NMOS电流镜到结果
    for mirror_idx, mirror_group in enumerate(nmos_mirrors, 1):
        for idx in mirror_group:
            nmos = nmos_list[idx]
            results.append({
                'Node': f"NM{idx+1}",
                # 'Original': nmos['original'],
                'CurrentMirror': f"mirror_{mirror_idx}"
            })
    
    # 添加PMOS电流镜到结果
    for mirror_idx, mirror_group in enumerate(pmos_mirrors, 1):
        for idx in mirror_group:
            pmos = pmos_list[idx]
            results.append({
                'Node': f"PM{idx+1}",
                # 'Original': pmos['original'],
                'CurrentMirror': f"mirror_{mirror_idx}"
            })
    
    # 创建DataFrame
    df = pd.DataFrame(results)
    if not df.empty:
        df = df[['Node', 'CurrentMirror']]  # 调整列顺序
    return df

def process_file(file_path):
    """处理单个文件并返回结果表格"""
    nmos_list, pmos_list = extract_transistors(file_path)
    nmos_mirrors = identify_nmos_current_mirrors(nmos_list)
    pmos_mirrors = identify_pmos_current_mirrors(pmos_list)
    
    result_table = create_result_table(nmos_list, pmos_list, nmos_mirrors, pmos_mirrors)
    return result_table, len(nmos_list), len(pmos_list), len(nmos_mirrors), len(pmos_mirrors)

def main():
    base_path = "/data/xylv/try_compress/AnalogGenie/data/try1"
    
    print("开始处理文件...")
    total_nmos = 0
    total_pmos = 0
    total_nmos_mirrors = 0
    total_pmos_mirrors = 0
    
    # 递归查找所有.cir文件
    for root, _, files in os.walk(base_path):
        for file in files:
            if file.endswith('.cir'):
                file_path = os.path.join(root, file)
                print(f"处理文件: {file_path}")
                
                result_table, num_nmos, num_pmos, num_nmos_mirrors, num_pmos_mirrors = process_file(file_path)
                total_nmos += num_nmos
                total_pmos += num_pmos
                total_nmos_mirrors += num_nmos_mirrors
                total_pmos_mirrors += num_pmos_mirrors
                
                if not result_table.empty:
                    # 保存结果到文件所在目录
                    output_file = os.path.join(root, f"{os.path.splitext(file)[0]}_current_mirrors.csv")
                    result_table.to_csv(output_file, index=False)
                    print(f"结果已保存至: {output_file}")
    
    print(f"\n总计: {total_nmos} 个NMOS晶体管和 {total_pmos} 个PMOS晶体管")
    print(f"识别出 {total_nmos_mirrors} 组NMOS电流镜和 {total_pmos_mirrors} 组PMOS电流镜")

if __name__ == "__main__":
    main()