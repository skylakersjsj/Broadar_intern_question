# config.py — 所有业务常量集中管理，修改规格只需改这里

import os
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# 标准板材尺寸（单位：英寸）
SHEET_WIDTH = 48
SHEET_HEIGHT = 96

# 主材厚度
MATERIAL_THICKNESS = 0.75  # 3/4"

# 结构加工参数
RABBET_DEPTH = 0.125   # 1/8" 卡槽深度
CABINET_DEPTH = 12     # 吊柜外深（固定）

# 叠切上限
MAX_STACK = 4          # 同尺寸零件最多叠 4 张同时切

# 模板参数
MIN_TEMPLATE_COPIES = 2   # 满足该数量的签名才能进入模板（支持 2/3/4 张部分模板）
TEMPLATE_MIN_UTIL   = 0.20  # 模板列宽度 / 板宽的最低比例，低于此值不创建模板
