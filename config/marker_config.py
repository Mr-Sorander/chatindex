import datetime
from pathlib import Path
today = datetime.date.today().strftime(format="%Y%m%d")

MARKER_CONFIGS = {
    # 监控配置
    "upload_dir": Path(rf"D:\唐之刚\pythonProj\chatindex\data\data_{today}\upload"),  # 用户上传目录
    "marker_dir": Path(rf"D:\唐之刚\pythonProj\chatindex\data\data_{today}\marker"),  # 输出目录

    # Marker API配置
    "marker_host": "139.186.197.154",  # 替换为你的服务器IP
    "marker_port": 9527,


    # 监控配置
    "check_interval": 5,  # 检查间隔（秒）
}