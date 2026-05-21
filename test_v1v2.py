#!/usr/bin/env python3
"""
Сравнение отображения ЭКГ форматов v1 и v2
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'libs'))

from libs.parser import ECGParser
from libs.ecg_plot import ECGPlot

# Тестируем файл v1 (пользовательские отведения)
print("=" * 60)
print(" ТЕСТ ФОРМАТА v1")
print("=" * 60)

try:
    ecg_v1 = ECGParser('3.ecg', speed=10, gain=10, num_channels=3)
    plotter_v1 = ECGPlot(ecg_v1)
    
    title = f'ЭКГ №{ecg_v1.ekg_number} (v1) | {ecg_v1.speed_mm_s} мм/с | {ecg_v1.gain_mm_mv} мм/мВ'
    if ecg_v1.datetime:
        title += f' | {ecg_v1.datetime.strftime("%d.%m.%Y %H:%M")}'
    
    plotter_v1.save_png('ecg_v1_test.png', layout='3x1', seconds=10, title=title)
    print("✅ v1 сохранён: ecg_v1_test.png")
except Exception as e:
    print(f"❌ Ошибка v1: {e}")

# Тестируем файл v2 (стандартные отведения)
print("\n" + "=" * 60)
print(" ТЕСТ ФОРМАТА v2")
print("=" * 60)

try:
    ecg_v2 = ECGParser('6.ecg', speed=10, gain=10, num_channels=3)
    plotter_v2 = ECGPlot(ecg_v2)
    
    title = f'ЭКГ №{ecg_v2.ekg_number} (v2) | {ecg_v2.speed_mm_s} мм/с | {ecg_v2.gain_mm_mv} мм/мВ'
    
    plotter_v2.save_png('ecg_v2_test.png', layout='3x1', seconds=10, title=title)
    print("✅ v2 сохранён: ecg_v2_test.png")
except Exception as e:
    print(f"❌ Ошибка v2: {e}")

print("\nГотово! Сравни ecg_v1_test.png и ecg_v2_test.png")