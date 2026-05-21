# test_qrs.py — поиск правильной калибровки QRS
import sys
import os
import numpy as np
sys.path.insert(0, 'libs')
from libs.parser import ECGParser

def test_qrs_shape(filename):
    """Тестирует разные параметры для правильной формы QRS"""
    
    with open(filename, 'rb') as f:
        raw = f.read()
    
    # Находим данные
    marker = bytes(range(1, 12)) + b'\x00'
    pos = raw.find(marker)
    if pos == -1:
        marker = b'\x13' * 9
        pos = raw.find(marker)
    
    data_start = pos + len(marker)
    while data_start < len(raw) and raw[data_start] in (0xFF, 0x00):
        data_start += 1
    
    data = raw[data_start:]
    
    # Варианты распаковки
    variants = {
        'LE стандарт': lambda b0, b1, b2: (
            (b0 << 4) | (b1 >> 4),
            ((b1 & 0x0F) << 8) | b2
        ),
        'LE обратный': lambda b0, b1, b2: (
            (b1 << 4) | (b0 >> 4),
            ((b0 & 0x0F) << 8) | b2
        ),
    }
    
    # Варианты калибровки (мВ/единицу)
    calibrations = [0.000122, 0.0005, 0.001, 0.002, 0.005]
    
    print(f"\n{'='*70}")
    print(f" ТЕСТ QRS: {filename}")
    print(f"{'='*70}")
    
    for var_name, unpack_fn in variants.items():
        # Распаковка
        samples = []
        i = 0
        while i + 2 < len(data):
            b0, b1, b2 = data[i], data[i+1], data[i+2]
            v1, v2 = unpack_fn(b0, b1, b2)
            samples.append(v1 - 4096 if v1 >= 2048 else v1)
            samples.append(v2 - 4096 if v2 >= 2048 else v2)
            i += 3
        
        samples = np.array(samples)
        ch1 = samples[1::3][:2000]  # II отведение
        
        print(f"\n{var_name}:")
        print(f"  Диапазон: {ch1.min():.0f} ... {ch1.max():.0f}")
        
        for cal in calibrations:
            ch_mv = ch1 * cal
            r_peak = ch_mv.max()
            q_min = ch_mv.min()
            range_mv = ch_mv.max() - ch_mv.min()
            
            # Нормальный QRS: R = 0.5-2.0 мВ, размах 0.5-3.0 мВ
            status = '✅' if 0.5 <= r_peak <= 2.0 else '⚠️' if r_peak < 0.5 else '🔴'
            
            print(f"  ×{cal:.4f}: R={r_peak:.2f} мВ, размах={range_mv:.2f} мВ {status}")


if __name__ == '__main__':
    for fname in ['6.ecg', '7.ecg']:
        if os.path.exists(fname):
            test_qrs_shape(fname)