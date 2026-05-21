from libs.parser import ECGParser
from libs.ecg_plot import ECGPlot

# Парсинг
ecg = ECGParser('6.ecg', speed=10, gain=10, num_channels=3)

# Отрисовка в медицинском формате
plotter = ECGPlot(ecg)
plotter.save_pdf('ecg_report.pdf', layout='3x1', seconds=10)
plotter.save_png('ecg_report.png', layout='6x2', seconds=10)