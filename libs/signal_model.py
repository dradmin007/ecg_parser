# libs/signal_model.py — аппроксимация ЭКГ
"""
Моделирование сигнала ЭКГ с помощью линейных и параболических сегментов.
Используется для сглаживания и выделения характерных участков.
"""

import numpy as np
from scipy.optimize import curve_fit
from scipy.signal import find_peaks


class ECGSignalModel:
    """
    Аппроксимация ЭКГ сигнала.
    
    Разбивает сигнал на сегменты:
    - TP, PQ, ST — линейная аппроксимация (изолиния)
    - P, T — параболическая аппроксимация (зубцы)
    - QRS — сохраняется без изменений
    """
    
    def __init__(self, ecg_signal, r_peaks, fs=250):
        """
        Parameters:
        - ecg_signal: сигнал ЭКГ (в мВ)
        - r_peaks: позиции R-пиков
        - fs: частота дискретизации
        """
        self.signal = np.asarray(ecg_signal)
        self.r_peaks = np.asarray(r_peaks)
        self.fs = fs
        self.segments = []
        self.model = np.zeros_like(self.signal)
        
    def build_model(self):
        """
        Построение модели сигнала.
        Разбивает на сегменты и аппроксимирует каждый.
        """
        if len(self.r_peaks) < 2:
            return self.signal
        
        segments = []
        
        for i in range(len(self.r_peaks) - 1):
            r1 = self.r_peaks[i]
            r2 = self.r_peaks[i + 1]
            
            # Определяем границы сегментов
            # P-зубец: 120-200 мс до R (парабола)
            p_start = r1 - int(0.20 * self.fs)
            p_end = r1 - int(0.08 * self.fs)
            
            # PQ сегмент: от конца P до начала Q (линия)
            pq_start = p_end
            pq_end = r1 - int(0.05 * self.fs)
            
            # QRS комплекс: сохраняем без изменений
            qrs_start = r1 - int(0.05 * self.fs)
            qrs_end = r1 + int(0.06 * self.fs)
            
            # ST сегмент: от конца QRS до начала T (линия)
            st_start = qrs_end
            st_end = r1 + int(0.15 * self.fs)
            
            # T-зубец: 150-400 мс после R (парабола)
            t_start = st_end
            t_end = r1 + int(0.40 * self.fs)
            
            # TP сегмент: от конца T до начала P следующего цикла (линия)
            tp_start = t_end
            tp_end = r2 - int(0.20 * self.fs)
            
            # Проверка границ
            p_start = max(0, p_start)
            tp_end = min(len(self.signal), tp_end)
            
            # Аппроксимируем каждый сегмент
            self._fit_linear(pq_start, pq_end)      # PQ — линия
            self._fit_linear(st_start, st_end)      # ST — линия
            self._fit_linear(tp_start, tp_end)      # TP — линия
            self._fit_parabola(p_start, p_end)      # P — парабола
            self._fit_parabola(t_start, t_end)      # T — парабола
            self._keep_original(qrs_start, qrs_end) # QRS — оригинал
        
        return self.model
    
    def _fit_linear(self, start, end):
        """Линейная аппроксимация (изолиния)"""
        if start >= end or start < 0 or end > len(self.signal):
            return
        
        x = np.arange(start, end)
        y = self.signal[start:end]
        
        if len(x) < 2:
            return
        
        # Линейная регрессия: y = ax + b
        a, b = np.polyfit(x, y, 1)
        self.model[start:end] = a * x + b
    
    def _fit_parabola(self, start, end):
        """Параболическая аппроксимация (зубцы P и T)"""
        if start >= end or start < 0 or end > len(self.signal):
            return
        
        x = np.arange(start, end)
        y = self.signal[start:end]
        
        if len(x) < 3:
            return
        
        try:
            # Парабола: y = ax² + bx + c
            coeffs = np.polyfit(x, y, 2)
            self.model[start:end] = np.polyval(coeffs, x)
        except:
            # Fallback: линейная
            self._fit_linear(start, end)
    
    def _keep_original(self, start, end):
        """Сохраняет оригинальный сигнал (QRS)"""
        if start >= end or start < 0 or end > len(self.signal):
            return
        self.model[start:end] = self.signal[start:end]
    
    def get_segments(self):
        """Возвращает словарь с сегментами сигнала"""
        return {
            'pq_segments': self._get_segment_type('pq'),
            'st_segments': self._get_segment_type('st'),
            'tp_segments': self._get_segment_type('tp'),
            'p_waves': self._get_segment_type('p'),
            't_waves': self._get_segment_type('t'),
            'qrs_complexes': self._get_segment_type('qrs'),
        }
    
    def _get_segment_type(self, seg_type):
        """Извлекает сегменты определённого типа"""
        # Заглушка — в реальности нужно хранить метаданные сегментов
        return []


def smooth_ecg_with_model(ecg_signal, r_peaks, fs=250):
    """
    Быстрая функция для сглаживания ЭКГ с помощью модели.
    
    Returns:
    - model: сглаженный сигнал
    - baseline: выделенная изолиния (линейные сегменты)
    """
    modeler = ECGSignalModel(ecg_signal, r_peaks, fs)
    model = modeler.build_model()
    
    # Изолиния = линейные сегменты (PQ + ST + TP)
    baseline = np.zeros_like(model)
    # (упрощённо — можно выделить отдельно)
    
    return model, baseline