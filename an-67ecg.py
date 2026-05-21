#!/usr/bin/env python3
"""
Диагностика формата данных ЭКГ
"""
import struct
import numpy as np
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'libs'))
from libs.parser import ECGParser


def deep_diagnose(filename):
    """
    Глубокий анализ формата данных.
    Проверяет:
    1. Реальное количество бит на отсчёт
    2. Правильность калибровки
    3. Наличие калибровочного сигнала
    4. Реальный размах сигнала в мВ
    """
    with open(filename, 'rb') as f:
        raw = f.read()
    
    print("=" * 70)
    print(f" ГЛУБОКАЯ ДИАГНОСТИКА ФОРМАТА: {filename}")
    print("=" * 70)
    
    # 1. Находим данные
    marker = b'\x13' * 9
    data_start = raw.find(marker) + len(marker)
    while data_start < len(raw) and raw[data_start] in (0xFF, 0x00):
        data_start += 1
    
    data = raw[data_start:]
    print(f"\n 1. РАЗМЕР ДАННЫХ: {len(data)} байт")
    
    # 2. Проверяем разные форматы распаковки
    print(f"\n 2. ПРОВЕРКА ФОРМАТОВ РАСПАКОВКИ:")
    
    # 12-бит (текущий)
    samples_12 = []
    i = 0
    while i + 2 < len(data):
        b0, b1, b2 = data[i], data[i+1], data[i+2]
        val1 = (b0 << 4) | (b1 >> 4)
        val2 = ((b1 & 0x0F) << 8) | b2
        samples_12.append(val1 - 4096 if val1 >= 2048 else val1)
        samples_12.append(val2 - 4096 if val2 >= 2048 else val2)
        i += 3
    samples_12 = np.array(samples_12[:5000])
    
    # 10-бит
    samples_10 = []
    i = 0
    while i + 4 < len(data):
        # 5 байт = 4 отсчёта по 10 бит
        b0, b1, b2, b3, b4 = data[i], data[i+1], data[i+2], data[i+3], data[i+4]
        v1 = (b0 << 2) | (b1 >> 6)
        v2 = ((b1 & 0x3F) << 4) | (b2 >> 4)
        v3 = ((b2 & 0x0F) << 6) | (b3 >> 2)
        v4 = ((b3 & 0x03) << 8) | b4
        for v in [v1, v2, v3, v4]:
            samples_10.append(v - 1024 if v >= 512 else v)
        i += 5
    samples_10 = np.array(samples_10[:5000])
    
    # 16-бит (прямой)
    samples_16 = []
    i = 0
    while i + 1 < len(data):
        val = struct.unpack('<h', data[i:i+2])[0]
        samples_16.append(val)
        i += 2
    samples_16 = np.array(samples_16[:5000])
    
    # Статистика по каждому
    for name, samples in [("12-бит (текущий)", samples_12), 
                          ("10-бит", samples_10),
                          ("16-бит LE", samples_16)]:
        print(f"\n   {name}:")
        print(f"     Диапазон: {samples.min():.0f} ... {samples.max():.0f}")
        print(f"     Размах: {samples.max()-samples.min():.0f}")
        print(f"     Среднее: {samples.mean():.1f}")
        print(f"     СКО: {samples.std():.1f}")
        print(f"     Уникальных значений: {len(set(samples))}")
        
        # Проверка на реалистичность ЭКГ
        zero_crossings = np.sum(np.diff(np.signbit(samples - samples.mean())))
        print(f"     Пересечений нуля: {zero_crossings}")
    
    # 3. Анализ первых байтов данных
    print(f"\n 3. ПЕРВЫЕ 60 БАЙТ ДАННЫХ:")
    for i in range(0, 60, 12):
        hex_str = ' '.join(f'{b:02x}' for b in data[i:i+12])
        print(f"     {hex_str}")
    
    # 4. Поиск калибровочного сигнала
    print(f"\n 4. ПОИСК КАЛИБРОВОЧНОГО СИГНАЛА:")
    # Калибровочный сигнал обычно: 1 мВ прямоугольный импульс
    # Ищем плоские участки в начале записи
    
    # Берём первые 500 отсчётов 12-битного формата
    first_500 = samples_12[:500]
    # Ищем участки с низкой вариацией (плоский сигнал)
    for start in range(0, 400, 50):
        segment = first_500[start:start+50]
        if segment.std() < 50:  # Почти плоский
            print(f"     Плоский участок на {start}-{start+50}: среднее={segment.mean():.0f}, СКО={segment.std():.1f}")
    
    # 5. Оценка реального усиления
    print(f"\n 5. ОЦЕНКА УСИЛЕНИЯ:")
    # Если есть калибровочный импульс 1 мВ, его амплитуда в отсчётах = усиление
    # Стандартно: 1 мВ = 10 мм, при 12 битах 1 мм ≈ 40 отсчётов
    # Значит 1 мВ ≈ 400 отсчётов
    
    # Ищем резкий перепад в начале (калибровочный импульс)
    diffs = np.abs(np.diff(first_500))
    max_diff_idx = np.argmax(diffs)
    max_diff = diffs[max_diff_idx]
    
    print(f"     Максимальный перепад: {max_diff:.0f} на позиции {max_diff_idx}")
    print(f"     Если это калибровочный импульс 1 мВ:")
    print(f"       1 мВ = {max_diff:.0f} отсчётов")
    print(f"       Усиление ≈ {max_diff/40:.1f} мм/мВ (при 40 отсч/мм)")
    
    # 6. Проверка на DICOM
    print(f"\n 6. ПРОВЕРКА НА DICOM:")
    if raw[:4] == b'DICM':
        print("     ❌ Файл имеет сигнатуру DICOM (это не наш формат)")
    elif raw[128:132] == b'DICM':
        print("     ❌ Файл имеет сигнатуру DICOM на смещении 128")
    else:
        print("     ✅ Файл НЕ является DICOM (сигнатура не найдена)")
    
    # Наша сигнатура
    print(f"     Сигнатура файла: {' '.join(f'{b:02x}' for b in raw[:8])}")
    print(f"     Ожидаемая:       f7 00 00 fa 00 00 01 02")


if __name__ == "__main__":
    for fname in ['7.ecg', '6.ecg']:
        if os.path.exists(fname):
            deep_diagnose(fname)
        else:
            print(f"Файл {fname} не найден")