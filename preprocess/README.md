# circuit-analysis-project/circuit-analysis-project/README.md

# Circuit Analysis Project

该项目旨在分析电路文件，识别电路中晶体管的对称性和路径。通过对电路的邻接矩阵进行分析，用户可以找到电路中不同节点之间的最短路径，并识别出具有对称性的晶体管对。

## 项目结构

```
circuit-analysis-project
├── src
│   ├── analyzers          # 分析器模块
│   │   ├── circuit_path_analyzer.py  # 电路路径分析器
│   │   ├── symmetry_analyzer.py      # 对称性分析器
│   │   └── transistor_analyzer.py    # 晶体管分析器
│   ├── models            # 模型模块
│   │   └── transistor_node.py  # 晶体管节点模型
│   ├── utils             # 工具模块
│   │   ├── file_utils.py  # 文件操作工具
│   │   └── logging_utils.py  # 日志工具
│   └── main.py          # 主程序入口
├── tests                 # 测试模块
│   ├── test_circuit_analyzer.py  # 电路分析器单元测试
│   ├── test_symmetry_analyzer.py  # 对称性分析器单元测试
│   └── test_transistor_node.py    # 晶体管节点单元测试
├── data                  # 数据目录
│   └── sample_circuits   # 示例电路数据
│       ├── circuit1.csv
│       └── circuit2.csv
├── output                # 输出目录
│   └── README.md         # 输出结果文档
├── requirements.txt      # 项目依赖
└── setup.py             # 项目打包配置
```

## 安装依赖

在项目根目录下运行以下命令以安装所需的依赖：

```
pip install -r requirements.txt
```

## 使用说明

1. 将电路数据文件放置在 `data/sample_circuits` 目录中。
2. 运行主程序：

```
python src/main.py
```

3. 分析结果将保存在 `output` 目录中。

## 贡献

欢迎任何形式的贡献！请提交问题或拉取请求。

## 许可证

本项目采用 MIT 许可证，详细信息请查看 LICENSE 文件。