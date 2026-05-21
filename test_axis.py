# test_axis.py — проверка функции _get_qrs_amplitudes
import sys
sys.path.insert(0, 'libs')

# Принудительно перезагружаем модуль
import libs.axis
import importlib
importlib.reload(libs.axis)
from libs.axis import _get_qrs_amplitudes

# Выводим исходный код функции
import inspect
print(inspect.getsource(_get_qrs_amplitudes))