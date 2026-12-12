"""通过 Agg 执行上游示例；强制使用随包样式和字体，并导出可独立解码的 PNG。"""
from pathlib import Path

import matplotlib as mpl
from matplotlib import font_manager, style

data = Path(mpl.get_data_path())
sheet = data / 'stylelib/ggplot.mplstyle'
style.use(str(sheet))

import stock_prices

figure = stock_prices.fig
font = font_manager.FontProperties(fname=str(data / 'fonts/ttf/DejaVuSans.ttf'))
title = figure.texts[0]
title.set_fontproperties(font)
figure.savefig('chart.png')
print(mpl.get_backend(), len(stock_prices.ax.lines), len(stock_prices.stock_data))
print(mpl.matplotlib_fname())
print(data)
print(sheet)
print(font_manager.get_font(title.get_fontproperties().get_file()).fname)
