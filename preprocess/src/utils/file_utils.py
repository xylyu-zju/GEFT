def read_csv_file(file_path: str) -> pd.DataFrame:
    """读取CSV文件并返回DataFrame"""
    try:
        return pd.read_csv(file_path, index_col=0)
    except Exception as e:
        logger.error(f"读取文件失败: {file_path} - {e}")
        return pd.DataFrame()  # 返回空的DataFrame以防止后续处理出错


def write_csv_file(data: pd.DataFrame, output_path: str) -> None:
    """将DataFrame写入CSV文件"""
    try:
        data.to_csv(output_path, index=False)
        logger.info(f"数据已保存到: {output_path}")
    except Exception as e:
        logger.error(f"写入文件失败: {output_path} - {e}")


def create_directory(directory: str) -> None:
    """创建目录，如果目录已存在则不执行任何操作"""
    if not os.path.exists(directory):
        os.makedirs(directory)
        logger.info(f"创建目录: {directory}")
    else:
        logger.info(f"目录已存在: {directory}")