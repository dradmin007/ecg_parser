# main.py — ИСПРАВЛЕННАЯ ВЕРСИЯ (калибровка из парсера)
#!/usr/bin/env python3
"""
Клинический анализатор ЭКГ EC12T-01-R-D
Главный модуль запуска

Использует калибровку из парсера (ecg.mv_per_unit).
"""

import argparse
import os
import sys
import csv
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'libs'))

from libs.parser import ECGParser
from libs.preprocessing import preprocess_ecg
from libs.detector import detect_pt_waves
from libs.intervals import measure_intervals, correct_qt
from libs.rhythm import analyze_rhythm
from libs.axis import determine_axis
from libs.diagnostics import ECGDiagnostics
from libs.report import generate_report, print_report


def analyze_ecg(filepath, speed=10, gain=10, lead_system=None, channels=3):
    """Полный анализ ЭКГ файла"""
    print(f"\n{'🔬'*30}")
    print(f" АНАЛИЗ: {os.path.basename(filepath)}")
    print(f"{'🔬'*30}")
    
    # 1. Парсинг (калибровка уже внутри!)
    ecg = ECGParser(filepath, speed=speed, gain=gain,
                    lead_system=lead_system, num_channels=channels)
    ecg.print_info()
    
    if ecg.hr_info is None:
        print("❌ Не удалось определить ЧСС")
        return None
    
    r_peaks = ecg.hr_info['r_peaks']
    hr = ecg.hr_info['hr']
    rr_median = ecg.hr_info['rr_median']
    rr_std = ecg.hr_info['rr_std']
    
    print(f"\n  ЧСС: {hr:.0f} уд/мин | R-пиков: {len(r_peaks)}")
    
    # 2. Предобработка основного канала (только фильтрация!)
    main_ch = ecg.get_channel(1)
    if main_ch is None:
        print("❌ Нет данных в основном канале")
        return None
    
    # preprocess_ecg возвращает сигнал в ОТСЧЁТАХ АЦП
    signal_clean, baseline = preprocess_ecg(
        main_ch, ecg.sample_rate, ecg.gain_mm_mv,
        format_version=ecg.format_version
    )
    
    # Применяем калибровку ИЗ ПАРСЕРА (единый источник!)
    signal_mv = signal_clean * ecg.mv_per_unit
    
    print(f"  R-амплитуда: {signal_mv[r_peaks[len(r_peaks)//2]]:.2f} мВ")
    
    # 3. Детекция зубцов
    waves = detect_pt_waves(signal_mv, r_peaks, ecg.sample_rate)
    
    # 4. Интервалы
    intervals = measure_intervals(waves, rr_median, rr_std)
    qtc = correct_qt(intervals, rr_median, hr)
    if qtc:
        intervals['QTc'] = qtc
    
    # 5. Ритм
    rhythm = analyze_rhythm(hr, rr_median, rr_std, waves)
    
    # 6. ЭОС (только для v1)
    axis = determine_axis(ecg, r_peaks, ecg.gain_mm_mv)
    
    # 7. Диагностика
    diagnostics = ECGDiagnostics(
        rhythm, intervals, waves, axis,
        signal_mv=signal_mv, r_peaks=r_peaks, fs=ecg.sample_rate
    )
    
    # 8. Отчёт
    report = generate_report(ecg, rhythm, intervals, waves, axis, diagnostics)
    print_report(report)
    
    # 9. Сохранение
    output_dir = os.path.join(os.path.dirname(__file__), 'output')
    os.makedirs(output_dir, exist_ok=True)
    basename = os.path.splitext(ecg.filename)[0]
    
    csv_path = os.path.join(output_dir, f'{basename}_data.csv')
    with open(csv_path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Time_sec'] + ecg.lead_names)
        t = ecg.get_time_vector()
        for i in range(len(t)):
            row = [f'{t[i]:.4f}']
            for ch in range(ecg.num_channels):
                row.append(ecg.channels_data[ch][i] if i < len(ecg.channels_data[ch]) else '')
            w.writerow(row)
    print(f"✅ Данные: {csv_path}")
    
    return {
        'ecg': ecg, 'signal_mv': signal_mv, 'baseline': baseline,
        'r_peaks': r_peaks, 'hr': hr, 'waves': waves,
        'intervals': intervals, 'rhythm': rhythm, 'axis': axis,
        'diagnostics': diagnostics
    }


def main():
    parser = argparse.ArgumentParser(description='Клинический анализатор ЭКГ EC12T-01-R-D')
    parser.add_argument('files', nargs='+', help='Файлы .ecg')
    parser.add_argument('--speed', type=float, default=10)
    parser.add_argument('--gain', type=float, default=10)
    parser.add_argument('--leads', type=int, default=None)
    parser.add_argument('--channels', type=int, default=3)
    
    args = parser.parse_args()
    
    for filepath in args.files:
        if not os.path.exists(filepath):
            print(f"⚠️ Файл не найден: {filepath}")
            continue
        try:
            analyze_ecg(filepath, args.speed, args.gain, args.leads, args.channels)
        except Exception as e:
            print(f"❌ Ошибка: {e}")
            import traceback
            traceback.print_exc()
    
    print(f"\n✅ Готово!")


if __name__ == "__main__":
    main()