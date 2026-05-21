# test_channels.py
import struct
import numpy as np
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'libs'))
from libs.parser import ECGParser

def test_channels(filename):
    """Тестирует разное количество каналов"""
    print(f"\n{'='*60}")
    print(f" ТЕСТ КАНАЛОВ: {filename}")
    print(f"{'='*60}")
    
    ecg = ECGParser(filename, speed=10, gain=10, num_channels=3)
    
    # Получаем ВСЕ отсчёты (до разделения на каналы)
    with open(filename, 'rb') as f:
        raw = f.read()
    
    # Находим начало данных
    marker_v1 = b'\x13' * 9
    marker_v2 = bytes(range(1, 12)) + b'\x00'
    
    pos = raw.find(marker_v1)
    if pos == -1:
        pos = raw.find(marker_v2)
    
    if pos == -1:
        print("Маркер данных не найден!")
        return
    
    data_start = pos + len(marker_v1 if pos == raw.find(marker_v1) else marker_v2)
    while data_start < len(raw) and raw[data_start] in (0xFF, 0x00):
        data_start += 1
    
    data = raw[data_start:]
    
    # Распаковка
    samples = []
    i = 0
    while i + 2 < len(data):
        b0, b1, b2 = data[i], data[i+1], data[i+2]
        val1 = (b0 << 4) | (b1 >> 4)
        val2 = ((b1 & 0x0F) << 8) | b2
        samples.append(val1 - 4096 if val1 >= 2048 else val1)
        samples.append(val2 - 4096 if val2 >= 2048 else val2)
        i += 3
    
    samples = np.array(samples)
    total = len(samples)
    
    print(f"Всего отсчётов: {total}")
    print(f"Размер файла: {len(raw)} байт")
    print(f"Размер данных: {len(data)} байт")
    
    # Проверяем для разного количества каналов
    for num_ch in [3, 6, 12]:
        per_ch = total // num_ch
        print(f"\n--- {num_ch} каналов (по {per_ch} отсчётов на канал) ---")
        
        # Показываем первые 20 отсчётов каждого канала
        for ch in range(min(num_ch, 6)):
            ch_data = samples[ch::num_ch][:100]
            print(f"  Канал {ch+1}: мин={ch_data.min():.0f}, макс={ch_data.max():.0f}, "
                  f"СКО={ch_data.std():.0f}, сред={ch_data.mean():.0f}")
        
        # Проверяем, есть ли периодичность во втором канале
        ch1 = samples[1::num_ch][:2000]
        ch1 = ch1 - ch1.mean()
        
        # Простая автокорреляция
        acorr = np.correlate(ch1, ch1, mode='same')
        acorr = acorr[len(acorr)//2:]
        if acorr[0] != 0:
            acorr = acorr / acorr[0]
        
        # Ищем пики
        peaks = []
        for j in range(30, min(500, len(acorr)-1)):
            if acorr[j] > 0.1 and acorr[j] > acorr[j-1] and acorr[j] > acorr[j+1]:
                if len(peaks) == 0 or j - peaks[-1] > 20:
                    peaks.append(j)
        
        print(f"  Пиков ACF: {len(peaks)} на канале 2")


if __name__ == '__main__':
    for fname in ['3.ecg', '6.ecg']:
        if os.path.exists(fname):
            test_channels(fname)
        else:
            print(f"Файл {fname} не найден")