"""从命令行指定的只读 DuckDB 数据库生成 UTF-8 销售报表。"""
from pathlib import Path
import sys

from report import render

html = render(sys.argv[1])
Path('report.html').write_text(html, encoding='utf-8')
