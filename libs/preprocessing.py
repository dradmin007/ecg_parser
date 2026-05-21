# libs/preprocessing.py — ИСПРАВЛЕННАЯ ВЕРСИЯ
"""
Предобработка сигнала ЭКГ — только фильтрация.
Калибровка в мВ применяется отдельно через ecg.mv_per_unit из парсера.
"""

import numpy as np
from scipy import signal
from scipy.signal import medfilt


def preprocess_ecg(ecg_signal, fs, gain_mm_mv=10, format_version=1):
    """
    Предобработка ЭКГ — ТОЛЬКО фильтрация (ФВЧ + режектор + медиана).
    
    Returns:
        normalized: очищенный сигнал в ОТСЧЁТАХ АЦП
        baseline: изолиния в ОТСЧЁТАХ АЦП
    
    Для получения милливольт: signal_mv = normalized * ecg.mv_per_unit
    """
    nyq = fs / 2
    
    # Шаг 1: ФВЧ 0.5 Гц (удаление дрейфа изолинии)
    try:
        b_hpf, a_hpf = signal.butter(2, 0.5/nyq, btype='high')
        no_drift = signal.filtfilt(b_hpf, a_hpf, ecg_signal)
    except:
        no_drift = ecg_signal - np.mean(ecg_signal)
    
    # Шаг 2: Режекторный фильтр 50 Гц (сетевая наводка)
    try:
        q = 30
        b_notch, a_notch = signal.iirnotch(50, q, fs)
        no_noise = signal.filtfilt(b_notch, a_notch, no_drift)
    except:
        no_noise = no_drift
    
    # Шаг 3: Медианный фильтр для выделения изолинии (окно 200 мс)
    window = max(1, int(0.2 * fs))
    if window % 2 == 0:
        window += 1
    baseline = medfilt(no_noise, kernel_size=window)
    
    # Шаг 4: Нормализация — сигнал относительно изолинии
    normalized = no_noise - baseline
    
    return normalized, baseline