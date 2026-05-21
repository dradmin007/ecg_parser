#!/usr/bin/env python3
"""
Поиск реального маркера данных в файлах
"""
import struct
import numpy as np
import os


def find_marker(filename):
    """Ищем любой маркер начала данных"""
    with open(filename, 'rb') as f:
        raw = f.read()
    
    print("=" * 70)
    print(f" ПОИСК МАРКЕРА: {filename} ({len(raw)} байт)")
    print("=" * 70)
    
    # Показываем первые 512 байт (заголовок)
    print(f"\n Первые 512 байт (заголовок):")
    for i in range(0, 512, 16):
        hex_str = ' '.join(f'{b:02x}' for b in raw[i:i+16])
        ascii_str = ''.join(chr(b) if 32 <= b < 127 else '.' for b in raw[i:i+16])
        print(f"  {i:04x}: {hex_str:<48s} {ascii_str}")
    
    # Показываем последние 256 байт
    print(f"\n Последние 256 байт:")
    start = max(0, len(raw) - 256)
    for i in range(start, len(raw), 16):
        hex_str = ' '.join(f'{b:02x}' for b in raw[i:i+16])
        ascii_str = ''.join(chr(b) if 32 <= b < 127 else '.' for b in raw[i:i+16])
        print(f"  {i:04x}: {hex_str:<48s} {ascii_str}")
    
    # Ищем характерные последовательности
    patterns = [
        (b'\x13' * 9, "13 13 13 13 13 13 13 13 13"),
        (b'\x13' * 3, "13 13 13"),
        (b'\x00\x01\x02', "00 01 02"),
        (b'\xff\xff', "FF FF"),
        (b'\x00' * 8, "00 00 00 00 00 00 00 00"),
    ]
    
    print(f"\n Поиск известных маркеров:")
    for pattern, desc in patterns:
        pos = raw.find(pattern)
        if pos != -1:
            print(f"   ✅ '{desc}' найден на 0x{pos:04X}")
            # Показываем контекст
            ctx_start = max(0, pos - 8)
            ctx_end = min(len(raw), pos + len(pattern) + 16)
            ctx = raw[ctx_start:ctx_end]
            print(f"      Контекст: {' '.join(f'{b:02x}' for b in ctx)}")
        else:
            print(f"   ❌ '{desc}' не найден")
    
    # Анализ: где заканчиваются нули и начинаются данные?
    print(f"\n Поиск границы заголовок/данные:")
    # Ищем последний блок нулей перед данными
    for i in range(0x100, min(0x500, len(raw)), 16):
        if all(b == 0x00 for b in raw[i:i+16]):
            continue
        # Нашли ненулевой блок — это начало данных?
        if i > 0x200:
            print(f"   Возможное начало данных: 0x{i:04X}")
            print(f"   Первые байты: {' '.join(f'{b:02x}' for b in raw[i:i+32])}")
            break
    
    # Проверяем гипотезу: может, данные без маркера, сразу после заголовка?
    print(f"\n Анализ данных после байта 0xF5 (как в старых файлах):")
    if len(raw) > 0xF5:
        test_data = raw[0xF5:0xF5+60]
        print(f"   {' '.join(f'{b:02x}' for b in test_data)}")
        # Пробуем распаковать как 12-бит
        samples = []
        i = 0
        while i + 2 < len(test_data):
            b0, b1, b2 = test_data[i], test_data[i+1], test_data[i+2]
            val1 = (b0 << 4) | (b1 >> 4)
            val2 = ((b1 & 0x0F) << 8) | b2
            samples.append(val1 - 4096 if val1 >= 2048 else val1)
            samples.append(val2 - 4096 if val2 >= 2048 else val2)
            i += 3
        print(f"   Как 12-бит: {samples[:20]}")
        
        # Статистика
        if len(samples) > 10:
            s = np.array(samples)
            print(f"   Размах: {s.max()-s.min():.0f}, СКО: {s.std():.0f}")


if __name__ == "__main__":
    for fname in ['7.ecg', '6.ecg']:
        if os.path.exists(fname):
            find_marker(fname)
        else:
            print(f"Файл {fname} не найден")