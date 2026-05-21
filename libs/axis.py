# libs/axis.py — ФИНАЛЬНАЯ ВЕРСИЯ 3.0
"""
Определение электрической оси сердца.
Для формата v2 (нет стандартных I, II, III) — не определяется.
"""

import numpy as np


def determine_axis(ecg_parser, r_peaks, gain_mm_mv=10):
    """
    Определение электрической оси сердца.
    
    Для формата v1 (стандартные отведения I, II, III):
    - Измеряет QRS в I и III отведениях
    - Вычисляет угол альфа по шестиосевой системе Бейли
    
    Для формата v2 (усиленные отведения):
    - Возвращает сообщение о невозможности определения
    """
    # Формат v2 не имеет стандартных отведений
    if ecg_parser.format_version == 2:
        return {
            'angle': None,
            'position': 'не определяется',
            'status': '— (нет стандартных отведений I, II, III)',
            'sum_I_mm': 0, 'sum_II_mm': 0, 'sum_III_mm': 0,
            'r_I_mm': 0, 'r_II_mm': 0, 'r_III_mm': 0,
            'r_ratio': '',
            'method': '—'
        }
    
    lead_I = ecg_parser.get_channel(0)
    lead_II = ecg_parser.get_channel(1)
    lead_III = ecg_parser.get_channel(2)
    
    if lead_I is None or lead_II is None or lead_III is None:
        return _empty("Нет данных отведений")
    if len(r_peaks) < 2:
        return _empty("Недостаточно R-пиков")
    
    mv_per_unit = ecg_parser.mv_per_unit
    to_mm = mv_per_unit * gain_mm_mv
    fs = ecg_parser.sample_rate
    
    q_I, r_I, s_I = _get_qrs_amplitudes(lead_I, r_peaks[1:-1], to_mm, fs)
    q_II, r_II, s_II = _get_qrs_amplitudes(lead_II, r_peaks[1:-1], to_mm, fs)
    q_III, r_III, s_III = _get_qrs_amplitudes(lead_III, r_peaks[1:-1], to_mm, fs)
    
    # Проверка минимальной амплитуды R
    if r_I < 1.0 or r_III < 0.5:
        return {
            'angle': None,
            'position': 'не определяется',
            'status': '— (низкая амплитуда R в I или III)',
            'sum_I_mm': round(r_I - abs(q_I) - abs(s_I), 1),
            'sum_II_mm': round(r_II - abs(q_II) - abs(s_II), 1),
            'sum_III_mm': round(r_III - abs(q_III) - abs(s_III), 1),
            'r_I_mm': round(r_I, 1), 'r_II_mm': round(r_II, 1), 'r_III_mm': round(r_III, 1),
            'r_ratio': _check_r_ratio(r_I, r_II, r_III),
            'method': '—'
        }
    
    sum_I = r_I - abs(q_I) - abs(s_I)
    sum_II = r_II - abs(q_II) - abs(s_II)
    sum_III = r_III - abs(q_III) - abs(s_III)
    
    angle = _calculate_angle(sum_I, sum_II, sum_III)
    position, status = _classify_axis(angle)
    
    return {
        'angle': angle,
        'position': position,
        'status': status,
        'sum_I_mm': round(sum_I, 1),
        'sum_II_mm': round(sum_II, 1),
        'sum_III_mm': round(sum_III, 1),
        'r_I_mm': round(r_I, 1), 'r_II_mm': round(r_II, 1), 'r_III_mm': round(r_III, 1),
        'r_ratio': _check_r_ratio(r_I, r_II, r_III),
        'method': 'Шестиосевая система Бейли'
    }


def _empty(reason):
    return {
        'angle': None, 'position': 'не определена', 'status': f'— ({reason})',
        'sum_I_mm': 0, 'sum_II_mm': 0, 'sum_III_mm': 0,
        'r_I_mm': 0, 'r_II_mm': 0, 'r_III_mm': 0,
        'r_ratio': '', 'method': '—'
    }


def _get_qrs_amplitudes(lead_data, r_peaks, to_mm, fs):
    """Измерение Q, R, S относительно глобальной медианы"""
    global_iso = np.median(lead_data)
    q_amps, r_amps, s_amps = [], [], []
    
    for r in r_peaks:
        r_amp = lead_data[r] - global_iso
        
        qs, qe = max(0, r - int(0.05*fs)), max(0, r - int(0.01*fs))
        q_amp = np.min(lead_data[qs:qe]) - global_iso if qe > qs else 0
        
        ss, se = min(len(lead_data), r + int(0.01*fs)), min(len(lead_data), r + int(0.06*fs))
        s_amp = np.min(lead_data[ss:se]) - global_iso if se > ss else 0
        
        q_amps.append(q_amp * to_mm)
        r_amps.append(r_amp * to_mm)
        s_amps.append(s_amp * to_mm)
    
    return (
        np.median(q_amps) if q_amps else 0,
        np.median(r_amps) if r_amps else 0,
        np.median(s_amps) if s_amps else 0
    )


def _calculate_angle(sum_I, sum_II, sum_III):
    """Вычисление угла альфа"""
    max_val = max(abs(sum_I), abs(sum_II), abs(sum_III))
    thr = max_val * 0.1 if max_val > 0 else 0.01
    
    pI, nI = sum_I > thr, sum_I < -thr
    pII, nII = sum_II > thr, sum_II < -thr
    pIII, nIII = sum_III > thr, sum_III < -thr
    
    if pI and pII and pIII:
        return 50 if sum_I > sum_III else 70
    if pI and pII and nIII:
        return 30
    if pI and nII and nIII:
        return 15 if sum_I > abs(sum_III) else -15
    if nI and pII and pIII:
        return 80
    if nI and pII and nIII:
        return 120
    if nI and nII and pIII:
        return 150
    if nI and nII and nIII:
        return 180
    
    avf = (sum_II + sum_III) / 2
    if abs(sum_I) > 0.001 or abs(avf) > 0.001:
        return round(np.degrees(np.arctan2(avf, sum_I)))
    return 60


def _classify_axis(angle):
    if angle is None:
        return 'не определена', '—'
    if 30 <= angle <= 70:
        return 'нормальное', '✅ Норма (30-70°)'
    elif 0 <= angle < 30:
        return 'горизонтальное', '✅ Горизонтальное (вариант нормы)'
    elif 70 < angle <= 90:
        return 'вертикальное', '✅ Вертикальное (вариант нормы)'
    elif 90 < angle <= 120:
        return 'отклонение вправо', '⚠️ Отклонение вправо'
    elif angle > 120:
        return 'выраженное отклонение вправо', '⚠️ Выраженное отклонение вправо'
    elif -30 <= angle < 0:
        return 'отклонение влево', '⚠️ Отклонение влево'
    elif angle < -30:
        return 'выраженное отклонение влево', '⚠️ Выраженное отклонение влево'
    return 'не определена', '—'


def _check_r_ratio(r_I, r_II, r_III):
    if r_II > r_I > r_III:
        return f"RII ({r_II:.1f}) > RI ({r_I:.1f}) > RIII ({r_III:.1f}) — норма"
    return f"RI={r_I:.1f}, RII={r_II:.1f}, RIII={r_III:.1f} мм"