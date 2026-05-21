"""
Измерение клинических интервалов
"""

import numpy as np


def measure_intervals(waves, rr_median, rr_std):
    """
    Измерение интервалов PQ, QRS, QT, RR.
    """
    intervals = {}
    
    # PQ интервал
    if 'P' in waves and 'Q' in waves:
        pq_ms = abs(waves['Q']['position_ms'] - waves['P']['position_ms'])
        intervals['PQ'] = {
            'value_ms': pq_ms,
            'value_sec': pq_ms / 1000,
            'norm': '120-200 мс',
            'status': 'норма' if 120 <= pq_ms <= 200 else 'отклонение'
        }
    
    # QRS комплекс
    if 'Q' in waves and 'S' in waves:
        qrs_ms = abs(waves['S']['position_ms'] - waves['Q']['position_ms'])
        intervals['QRS'] = {
            'value_ms': qrs_ms,
            'value_sec': qrs_ms / 1000,
            'norm': '60-100 мс',
            'status': 'норма' if qrs_ms <= 100 else 'удлинён'
        }
    
    # QT интервал
    if 'Q' in waves and 'T' in waves:
        qt_ms = abs(waves['T']['position_ms'] - waves['Q']['position_ms'])
        intervals['QT'] = {
            'value_ms': qt_ms,
            'value_sec': qt_ms / 1000,
            'norm': '310-400 мс',
            'status': 'норма' if 310 <= qt_ms <= 400 else 'отклонение'
        }
    
    # RR интервал
    intervals['RR'] = {
        'value_ms': rr_median,
        'std_ms': rr_std,
        'norm': '0.62-0.66 с',
        'status': 'регулярный' if rr_median > 0 and rr_std/rr_median < 0.1 else 'нерегулярный'
    }
    
    return intervals


def correct_qt(intervals, rr_median, hr):
    """
    Коррекция QT по трём формулам:
    - Базетта: QTc = QT / √RR
    - Фридериши: QTc = QT / ³√RR
    - Фрамингема: QTc = QT + 0.154×(1-RR)
    """
    if 'QT' not in intervals:
        return None
    
    qt_sec = intervals['QT']['value_sec']
    rr_sec = rr_median / 1000
    
    if rr_sec <= 0:
        return None
    
    qtc = {}
    
    # Базетт
    qtc_bazett = qt_sec / np.sqrt(rr_sec)
    qtc['bazett'] = {
        'value_ms': qtc_bazett * 1000,
        'formula': 'QTcB = QT / √RR',
        'status': 'норма' if 370 <= qtc_bazett*1000 <= 450 else 'отклонение',
        'note': 'Переоценивает при тахикардии'
    }
    
    # Фридериши
    qtc_fridericia = qt_sec / np.cbrt(rr_sec)
    qtc['fridericia'] = {
        'value_ms': qtc_fridericia * 1000,
        'formula': 'QTcF = QT / ³√RR',
        'status': 'норма' if 370 <= qtc_fridericia*1000 <= 450 else 'отклонение',
        'note': 'Рекомендован гайдами, точен при любой ЧСС'
    }
    
    # Фрамингем
    qtc_framingham = qt_sec + 0.154 * (1 - rr_sec)
    qtc['framingham'] = {
        'value_ms': qtc_framingham * 1000,
        'formula': 'QTcFm = QT + 0.154×(1-RR)',
        'status': 'норма' if 370 <= qtc_framingham*1000 <= 450 else 'отклонение',
        'note': 'Стабильная альтернатива'
    }
    
    qtc['norm'] = '370-450 мс (муж), 370-460 мс (жен)'
    
    # Рекомендация
    if hr < 60 or hr > 100:
        qtc['recommendation'] = 'При данной ЧСС рекомендуется формула Фридериши'
    else:
        qtc['recommendation'] = 'Все формулы дают сопоставимые результаты'
    
    return qtc