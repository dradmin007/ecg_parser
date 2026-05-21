#!/usr/bin/env python3
"""
Исправленная диагностика формата данных ЭКГ
"""
import struct
import numpy as np
import os


def deep_diagnose_v2(filename):
    """
    Исправленная диагностика — ищем данные после маркера 13 13 13...
    """
    with open(filename, 'rb') as f:
        raw = f.read()
    
    print("=" * 70)
    print(f" ДИАГНОСТИКА ФОРМАТА v2: {filename}")
    print("=" * 70)
    
    # Находим НАСТОЯЩИЕ данные (после маркера 13 13 13...)
    marker = b'\x13' * 9
    marker_pos = raw.find(marker)
    
    if marker_pos == -1:
        print("❌ Маркер данных не найден!")
        return
    
    print(f"\n Маркер данных найден на: 0x{marker_pos:04X}")
    
    # Пропускаем маркер и нули
    data_start = marker_pos + len(marker)
    while data_start < len(raw) and raw[data_start] in (0xFF, 0x00):
        data_start += 1
    
    real_data = raw[data_start:]
    print(f" Начало реальных данных: 0x{data_start:04X}")
    print(f" Размер данных: {len(real_data)} байт")
    
    # Распаковываем 12-битные отсчёты
    samples = []
    i = 0
    while i + 2 < len(real_data):
        b0, b1, b2 = real_data[i], real_data[i+1], real_data[i+2]
        val1 = (b0 << 4) | (b1 >> 4)
        val2 = ((b1 & 0x0F) << 8) | b2
        samples.append(val1 - 4096 if val1 >= 2048 else val1)
        samples.append(val2 - 4096 if val2 >= 2048 else val2)
        i += 3
    
    samples = np.array(samples)
    
    print(f"\n Первые 30 реальных отсчётов: {samples[:30]}")
    
    # Разделяем на каналы (3 канала)
    ch0 = samples[0::3]
    ch1 = samples[1::3]
    ch2 = samples[2::3]
    
    print(f"\n Статистика по каналам (первые 1000 отсчётов):")
    for name, ch in [("Канал 0 (I)", ch0[:1000]), 
                     ("Канал 1 (II)", ch1[:1000]), 
                     ("Канал 2 (III)", ch2[:1000])]:
        print(f"   {name}: размах={ch.max()-ch.min():.0f}, СКО={ch.std():.0f}, "
              f"мин={ch.min():.0f}, макс={ch.max():.0f}, среднее={ch.mean():.1f}")
    
    # Ищем калибровочный сигнал в начале II отведения
    ch1_first = ch1[:500]
    
    # Ищем резкий перепад (калибровочный импульс)
    diffs = np.abs(np.diff(ch1_first))
    
    # Ищем значимые перепады (>500)
    big_jumps = np.where(diffs > 500)[0]
    
    if len(big_jumps) > 0:
        print(f"\n Калибровочные перепады в II отведении:")
        for idx in big_jumps[:5]:
            print(f"   Позиция {idx}: перепад {diffs[idx]:.0f}, "
                  f"значения: {ch1_first[idx]:.0f} → {ch1_first[idx+1]:.0f}")
    else:
        print(f"\n Значимых перепадов (>500) не найдено в первых 500 отсчётах")
        print(f" Максимальный перепад: {diffs.max():.0f} на позиции {diffs.argmax()}")
    
    # Оценка реального усиления
    print(f"\n Оценка усиления:")
    print(f"   12 бит = 4096 уровней")
    print(f"   Типичный размах QRS в мВ: 1-2 мВ")
    print(f"   Типичный размах QRS в отсчётах: ~2000 (судя по СКО ~1170)")
    print(f"   Если 2000 отсчётов = 2 мВ, то 1 мВ = 1000 отсчётов")
    print(f"   Усиление = 1000 отсч/мВ / 40 отсч/мм = 25 мм/мВ")
    print(f"   НО стандартное усиление = 10 мм/мВ!")
    print(f"   Значит, либо размах QRS = 0.5 мВ (низковольтажная ЭКГ),")
    print(f"   либо калибровка 12 бит = ±2.5 мВ НЕВЕРНА!")
    
    # Проверяем, не перепутан ли порядок каналов
    print(f"\n Корреляция между каналами:")
    corr_01 = np.corrcoef(ch0[:500], ch1[:500])[0, 1]
    corr_02 = np.corrcoef(ch0[:500], ch2[:500])[0, 1]
    corr_12 = np.corrcoef(ch1[:500], ch2[:500])[0, 1]
    print(f"   Каналы 0-1: {corr_01:.3f}")
    print(f"   Каналы 0-2: {corr_02:.3f}")
    print(f"   Каналы 1-2: {corr_12:.3f}")
    print(f"   (Низкая корреляция = каналы разные, высокая = возможно дубликат)")
    
    # Дополнительно: смотрим на фактические значения в милливольтах
    print(f"\n Если перевести в мВ (делением на 400):")
    mv_per_unit = 1.0 / 400  # 400 отсчётов = 1 мВ (при усилении 10 мм/мВ)
    for name, ch in [("Канал 0 (I)", ch0[:10]), 
                     ("Канал 1 (II)", ch1[:10]), 
                     ("Канал 2 (III)", ch2[:10])]:
        print(f"   {name}: {ch * mv_per_unit} мВ")
    
    # Проверяем ST сегмент вручную
    print(f"\n Ручная проверка ST (ищем смещение после QRS):")
    # Ищем R-пики во II отведении
    from scipy.signal import find_peaks
    fs = 250  # Примерная частота
    peaks, _ = find_peaks(ch1[:1000], distance=int(0.3*fs), height=500)
    
    if len(peaks) > 2:
        # Для каждого R-пика измеряем ST (через 80 мс после пика)
        st_values = []
        for r in peaks[1:-1]:
            st_pos = r + int(0.08 * fs)
            if st_pos < len(ch1[:1000]):
                st_values.append(ch1[st_pos])
        
        if st_values:
            avg_st = np.mean(st_values)
            print(f"   R-пиков найдено: {len(peaks)}")
            print(f"   Среднее значение через 80 мс после R: {avg_st:.0f} отсчётов")
            print(f"   В мВ: {avg_st * mv_per_unit:.3f} мВ")
            print(f"   В мм: {avg_st * mv_per_unit * 10:.2f} мм")
            print(f"   Норма ST: 0±0.1 мВ (0±1 мм)")


if __name__ == "__main__":
    for fname in ['7.ecg', '6.ecg']:
        if os.path.exists(fname):
            deep_diagnose_v2(fname)
        else:
            print(f"Файл {fname} не найден")