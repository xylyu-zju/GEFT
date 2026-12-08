import logging

def setup_logging(log_file: str = 'circuit_analysis.log', level: int = logging.INFO) -> None:
    """设置日志配置"""
    logging.basicConfig(
        filename=log_file,
        filemode='a',  # 追加模式
        level=level,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    console_handler.setFormatter(formatter)
    logging.getLogger().addHandler(console_handler)