#!/usr/bin/env python3
"""
Массовый анализ всех файлов ЭКГ в папке.
Проверяет количество каналов, формат, статистику.
"""

import os
import sys
import numpy as np
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'libs'))
from libs.parser import ECGParser

def analyze_all_files(root_dir='.'):
    """
    Анализирует все файлы .ecg в указанной директории и поддиректориях.
    """
    results = []
    
    # Ищем все файлы .ecg
    ecg_files = []
    for root, dirs, files in os.walk(root_dir):
        # Пропускаем системные папки
        dirs[:] = [d for d in dirs if d not in ['libs', 'output', 'uploads', 'archive', 'logs', '.git', '__pycache__', '.venv']]
        for f in files:
            if f.lower().endswith('.ecg'):
                ecg_files.append(os.path.join(root, f))
    
    print(f"Найдено {len(ecg_files)} файлов .ecg\n")
    print("=" * 110)
    print(f"{'Файл':<25s} {'Формат':<8s} {'Отсчётов':<10s} {'3кан':<10s} {'6кан':<10s} {'12кан':<10s} {'ЧСС':<8s} {'Пульс':<8s} {'Размер':<10s}")
    print("=" * 110)
    
    for filepath in sorted(ecg_files):
        try:
            filename = os.path.basename(filepath)
            
            # Парсим с 3 каналами
            ecg = ECGParser(filepath, speed=10, gain=10, num_channels=3)
            
            # Получаем сырые данные
            with open(filepath, 'rb') as f:
                raw = f.read()
            
            # Ищем маркер и данные
            marker_v1 = b'\x13' * 9
            marker_v2 = bytes(range(1, 12)) + b'\x00'
            
            pos = raw.find(marker_v1)
            if pos == -1:
                pos = raw.find(marker_v2)
            
            if pos == -1:
                continue
            
            data_start = pos + (9 if raw.find(marker_v1) != -1 else 12)
            while data_start < len(raw) and raw[data_start] in (0xFF, 0x00):
                data_start += 1
            
            data = raw[data_start:]
            
            # Распаковка
            import struct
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
            
            # Статистика для разного количества каналов
            stat_3ch = samples[0::3][:1000]
            stat_6ch = samples[0::6][:500]
            stat_12ch = samples[0::12][:250]
            
            hr = ecg.hr_info['hr'] if ecg.hr_info else 0
            pulse = ecg.pulse or 0
            fsize = os.path.getsize(filepath)
            
            print(f"{filename:<25s} v{ecg.format_version:<7d} {total:<10d} "
                  f"{stat_3ch.std():<10.0f} {stat_6ch.std():<10.0f} {stat_12ch.std():<10.0f} "
                  f"{hr:<8.0f} {pulse:<8d} {fsize:<10d}")
            
            results.append({
                'file': filename,
                'format': ecg.format_version,
                'total_samples': total,
                'std_3ch': stat_3ch.std(),
                'std_6ch': stat_6ch.std(),
                'std_12ch': stat_12ch.std(),
                'hr': hr,
                'pulse': pulse,
                'size': fsize,
                'has_doctor': bool(ecg.doctor),
                'has_patient': bool(ecg.patient_fio),
                'has_date': bool(ecg.datetime),
            })
            
        except Exception as e:
            print(f"{os.path.basename(filepath):<25s} ❌ ОШИБКА: {str(e)[:50]}")
    
    # Итоговая статистика
    if results:
        print("\n" + "=" * 110)
        print(" ИТОГОВАЯ СТАТИСТИКА")
        print("=" * 110)
        print(f"  Всего файлов:          {len(results)}")
        print(f"  Формат v1:             {sum(1 for r in results if r['format'] == 1)}")
        print(f"  Формат v2:             {sum(1 for r in results if r['format'] == 2)}")
        print(f"  С врачом:              {sum(1 for r in results if r['has_doctor'])}")
        print(f"  С пациентом:           {sum(1 for r in results if r['has_patient'])}")
        print(f"  С датой:               {sum(1 for r in results if r['has_date'])}")
        print(f"  Средняя ЧСС:           {np.mean([r['hr'] for r in results if r['hr'] > 0]):.0f} уд/мин")
        print(f"  Средний размер файла:  {np.mean([r['size'] for r in results]):.0f} байт")
        
        # Распределение по количеству отсчётов
        samples_counts = [r['total_samples'] for r in results]
        print(f"  Отсчётов: мин={min(samples_counts)}, макс={max(samples_counts)}, "
              f"сред={np.mean(samples_counts):.0f}")
        
        # Если все файлы имеют ~7000-9000 отсчётов — это 3 канала
        # Если бы было 12 каналов — было бы ~28000-36000 отсчётов
        avg_samples = np.mean(samples_counts)
        print(f"\n  При 3 каналах:  длительность = {avg_samples/3/250:.1f} сек")
        print(f"  При 6 каналах:  длительность = {avg_samples/6/250:.1f} сек")
        print(f"  При 12 каналах: длительность = {avg_samples/12/250:.1f} сек")
        print(f"  (Ожидаемая длительность записи: ~10 сек)")


if __name__ == '__main__':
    # Анализируем текущую папку и подпапки
    analyze_all_files('.')