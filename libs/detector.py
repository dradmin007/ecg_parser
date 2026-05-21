"""
Детекция зубцов и комплексов ЭКГ
"""

import numpy as np
from scipy.signal import find_peaks


def detect_qrs(ecg_mv, fs):
    """
    Детекция QRS-комплексов (алгоритм Пана-Томпкинса, упрощённый).
    
    Returns:
        r_peaks: позиции R-пиков (индексы)
        hr: ЧСС
        rr_median: медианный RR интервал (мс)
        rr_std: стандартное отклонение RR (мс)
    """
    # Производная + квадрат + интеграл
    diff = np.diff(ecg_mv, prepend=ecg_mv[0])
    squared = diff ** 2
    window = max(1, int(0.15 * fs))
    integrated = np.convolve(squared, np.ones(window)/window, mode='same')
    
    # Адаптивный порог
    threshold = np.median(integrated) + 0.5 * np.std(integrated)
    min_dist = max(1, int(0.3 * fs))
    
    peaks, _ = find_peaks(integrated, distance=min_dist, height=threshold)
    
    # Уточнение R-пиков
    r_peaks = []
    sw = max(1, int(0.05 * fs))
    for p in peaks:
        s, e = max(0, p-sw), min(len(ecg_mv), p+sw)
        if e > s:
            r = s + np.argmax(ecg_mv[s:e])
            if ecg_mv[r] > np.std(ecg_mv) * 0.3:
                r_peaks.append(r)
    
    r_peaks = np.array(r_peaks)
    
    if len(r_peaks) >= 2:
        rr = np.diff(r_peaks) / fs * 1000
        rr = rr[(rr > 400) & (rr < 2000)]
        if len(rr) > 0:
            return r_peaks, 60000/np.median(rr), np.median(rr), np.std(rr)
    
    return r_peaks, 75, 800, 100


def detect_pt_waves(ecg_mv, r_peaks, fs):
    """
    Детекция зубцов P, Q, S, T относительно R-пиков.
    
    Returns:
        waves: словарь с параметрами зубцов
    """
    if len(r_peaks) < 2:
        return {}
    
    waves = {}
    p_amps, q_amps, s_amps, t_amps = [], [], [], []
    p_pos, q_pos, s_pos, t_pos = [], [], [], []
    
    for r in r_peaks[1:-1]:
        # P зубец: 80-200 мс до R
        ps, pe = max(0, r - int(0.20*fs)), max(0, r - int(0.08*fs))
        if pe > ps:
            p_region = ecg_mv[ps:pe]
            p_peaks, _ = find_peaks(p_region, height=0.01, distance=max(1, int(0.02*fs)))
            if len(p_peaks) > 0:
                best = p_peaks[np.argmax(p_region[p_peaks])]
                p_pos.append((ps + best - r) / fs * 1000)
                p_amps.append(p_region[best])
        
        # Q зубец: 10-50 мс до R (отрицательный)
        qs, qe = max(0, r - int(0.05*fs)), max(0, r - int(0.01*fs))
        if qe > qs:
            q_region = ecg_mv[qs:qe]
            if np.min(q_region) < -0.01:
                q_idx = np.argmin(q_region)
                q_pos.append((qs + q_idx - r) / fs * 1000)
                q_amps.append(q_region[q_idx])
        
        # S зубец: 10-60 мс после R (отрицательный)
        ss, se = min(len(ecg_mv), r + int(0.01*fs)), min(len(ecg_mv), r + int(0.06*fs))
        if se > ss:
            s_region = ecg_mv[ss:se]
            if np.min(s_region) < -0.01:
                s_idx = np.argmin(s_region)
                s_pos.append((ss + s_idx - r) / fs * 1000)
                s_amps.append(s_region[s_idx])
        
        # T зубец: 150-400 мс после R
        ts, te = min(len(ecg_mv), r + int(0.15*fs)), min(len(ecg_mv), r + int(0.40*fs))
        if te > ts:
            t_region = ecg_mv[ts:te]
            t_peaks, _ = find_peaks(t_region, height=0.01, distance=max(1, int(0.05*fs)))
            if len(t_peaks) > 0:
                best = t_peaks[np.argmax(t_region[t_peaks])]
                t_pos.append((ts + best - r) / fs * 1000)
                t_amps.append(t_region[best])
    
    # Усреднение
    if p_amps:
        waves['P'] = {'amplitude_mv': np.median(p_amps), 'position_ms': np.median(p_pos)}
    if q_amps:
        waves['Q'] = {'amplitude_mv': np.median(q_amps), 'position_ms': np.median(q_pos)}
    if s_amps:
        waves['S'] = {'amplitude_mv': np.median(s_amps), 'position_ms': np.median(s_pos)}
    if t_amps:
        waves['T'] = {'amplitude_mv': np.median(t_amps), 'position_ms': np.median(t_pos)}
    
    # R всегда есть
    r_amps = [ecg_mv[r] for r in r_peaks[1:-1]]
    if r_amps:
        waves['R'] = {'amplitude_mv': np.median(r_amps), 'position_ms': 0}
    
    return waves


def detect_waves(ecg_mv, fs):
    """
    Полная детекция всех зубцов.
    """
    r_peaks, hr, rr_median, rr_std = detect_qrs(ecg_mv, fs)
    waves = detect_pt_waves(ecg_mv, r_peaks, fs)
    
    return {
        'r_peaks': r_peaks,
        'hr': hr,
        'rr_median': rr_median,
        'rr_std': rr_std,
        'waves': waves
    }