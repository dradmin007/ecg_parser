# libs/ecg_plot.py — ФИНАЛЬНАЯ ВЕРСИЯ 4.0 (с моделью сигнала)
"""
Рендерер ЭКГ в стандартном медицинском формате.
Версия 4.0 — добавлена аппроксимация сигнала (линейная + параболическая).

Возможности:
- Автокалибровка под целевой размах QRS ~2 мВ
- Линейная аппроксимация изолинии (PQ, ST, TP)
- Параболическая аппроксимация зубцов (P, T)
- Стандартная ЭКГ-сетка 5 мм + 1 мм
- Сохранение в PDF, PNG, SVG, JPG

Раскладки:
- '3x1': 3 строки × 1 столбец (для 3-канальной ЭКГ)
- '6x2': 6 строк × 2 столбца
- '3x4': 3 строки × 4 столбца
- '12x1': 12 строк × 1 столбец
"""

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal
from scipy.signal import medfilt, find_peaks
import os


# ============================================================
# МОДЕЛЬ СИГНАЛА (аппроксимация)
# ============================================================

class ECGSignalModel:
    """
    Аппроксимация ЭКГ сигнала линейными и параболическими сегментами.
    
    Сегменты:
    - TP, PQ, ST — линейная аппроксимация (изолиния)
    - P, T — параболическая аппроксимация (зубцы)
    - QRS — оригинальный сигнал
    """
    
    def __init__(self, ecg_signal, r_peaks, fs=250):
        self.signal = np.asarray(ecg_signal)
        self.r_peaks = np.asarray(r_peaks)
        self.fs = fs
        self.model = np.zeros_like(self.signal)
        self.baseline = np.zeros_like(self.signal)
        
    def build_model(self):
        """Построение модели сигнала"""
        if len(self.r_peaks) < 2:
            return self.signal, self.baseline
        
        for i in range(len(self.r_peaks) - 1):
            r1 = self.r_peaks[i]
            r2 = self.r_peaks[i + 1]
            
            # Границы сегментов (в отсчётах)
            p_start = max(0, r1 - int(0.20 * self.fs))
            p_end = max(0, r1 - int(0.08 * self.fs))
            
            pq_start = p_end
            pq_end = max(0, r1 - int(0.05 * self.fs))
            
            qrs_start = max(0, r1 - int(0.05 * self.fs))
            qrs_end = min(len(self.signal), r1 + int(0.08 * self.fs))
            
            st_start = qrs_end
            st_end = min(len(self.signal), r1 + int(0.15 * self.fs))
            
            t_start = st_end
            t_end = min(len(self.signal), r1 + int(0.40 * self.fs))
            
            tp_start = t_end
            tp_end = max(0, r2 - int(0.20 * self.fs))
            
            # Аппроксимация
            self._fit_linear(pq_start, pq_end, is_baseline=True)
            self._fit_linear(st_start, st_end, is_baseline=True)
            self._fit_linear(tp_start, tp_end, is_baseline=True)
            self._fit_parabola(p_start, p_end)
            self._fit_parabola(t_start, t_end)
            self._keep_original(qrs_start, qrs_end)
        
        return self.model, self.baseline
    
    def _fit_linear(self, start, end, is_baseline=False):
        """Линейная аппроксимация"""
        if start >= end or start < 0 or end > len(self.signal):
            return
        
        x = np.arange(start, end)
        y = self.signal[start:end]
        
        if len(x) < 2:
            return
        
        a, b = np.polyfit(x, y, 1)
        fitted = a * x + b
        
        self.model[start:end] = fitted
        if is_baseline:
            self.baseline[start:end] = fitted
    
    def _fit_parabola(self, start, end):
        """Параболическая аппроксимация"""
        if start >= end or start < 0 or end > len(self.signal):
            return
        
        x = np.arange(start, end)
        y = self.signal[start:end]
        
        if len(x) < 3:
            self._fit_linear(start, end)
            return
        
        try:
            coeffs = np.polyfit(x, y, 2)
            self.model[start:end] = np.polyval(coeffs, x)
        except:
            self._fit_linear(start, end)
    
    def _keep_original(self, start, end):
        """Сохраняет оригинальный сигнал"""
        if start >= end or start < 0 or end > len(self.signal):
            return
        self.model[start:end] = self.signal[start:end]


# ============================================================
# ОСНОВНОЙ КЛАСС
# ============================================================

class ECGPlot:
    """
    Рендерер ЭКГ в медицинском формате с автокалибровкой и моделью сигнала.
    
    Использование:
        from libs.ecg_plot import ECGPlot
        plotter = ECGPlot(ecg_parser, use_model=True)
        plotter.save('ecg.png', layout='3x1', seconds=10)
    """
    
    TARGET_QRS_RANGE_MV = 2.0  # Целевой размах QRS в мВ
    
    def __init__(self, ecg_parser, use_model=True):
        """
        Parameters:
        - ecg_parser: экземпляр ECGParser
        - use_model: использовать аппроксимацию сигнала
        """
        self.ecg = ecg_parser
        self.fs = ecg_parser.sample_rate
        self.format_version = ecg_parser.format_version
        self.use_model = use_model
        
        self.lead_names = ecg_parser.lead_names
        self.num_channels = ecg_parser.num_channels
        
        # R-пики из парсера
        self.r_peaks = ecg_parser.hr_info['r_peaks'] if ecg_parser.hr_info else []
        
        # Подготовка данных с авто-калибровкой
        self.leads_data = {}
        self.calibration_factor = 1.0
        
        # Первый проход: вычисляем калибровку
        all_ranges = []
        base_mv_per_unit = 5.0 / 4096 if self.format_version == 1 else 0.5 / 4096
        
        for i in range(self.num_channels):
            data = ecg_parser.get_channel(i)
            if data is not None:
                clean, _ = self._preprocess_raw(data)
                qrs_range = np.percentile(clean, 95) - np.percentile(clean, 5)
                all_ranges.append(qrs_range)
        
        if all_ranges:
            median_range = np.median(all_ranges)
            current_range_mv = median_range * base_mv_per_unit
            if current_range_mv > 0:
                self.calibration_factor = self.TARGET_QRS_RANGE_MV / current_range_mv
            print(f"[ECGPlot] Размах: {current_range_mv:.2f} мВ → коррекция ×{self.calibration_factor:.2f}")
        
        # Второй проход: сохраняем данные
        for i in range(self.num_channels):
            data = ecg_parser.get_channel(i)
            name = self.lead_names[i]
            if data is not None:
                clean, baseline_raw = self._preprocess_raw(data)
                
                # Калибровка
                signal_mv = clean * base_mv_per_unit * self.calibration_factor
                
                # Модель сигнала
                model_mv = None
                baseline_mv = None
                
                if use_model and len(self.r_peaks) > 2:
                    modeler = ECGSignalModel(signal_mv, self.r_peaks, self.fs)
                    model_mv, baseline_mv = modeler.build_model()
                
                self.leads_data[name] = {
                    'signal': signal_mv,
                    'model': model_mv,
                    'baseline': baseline_mv,
                }
        
        self.lead_order = self.lead_names.copy()
    
    def _preprocess_raw(self, ecg_signal):
        """
        Предобработка: ФВЧ 0.8 Гц + режектор 50 Гц + медианный фильтр.
        """
        fs = self.fs
        nyq = fs / 2
        
        # ФВЧ 0.8 Гц
        try:
            b, a = signal.butter(2, 0.8/nyq, btype='high')
            no_drift = signal.filtfilt(b, a, ecg_signal)
        except:
            no_drift = ecg_signal - np.mean(ecg_signal)
        
        # Режектор 50 Гц
        try:
            q = 30
            b, a = signal.iirnotch(50, q, fs)
            no_noise = signal.filtfilt(b, a, no_drift)
        except:
            no_noise = no_drift
        
        # Медианный фильтр (200 мс)
        window = max(1, int(0.2 * fs))
        if window % 2 == 0:
            window += 1
        baseline = medfilt(no_noise, kernel_size=window)
        
        normalized = no_noise - baseline
        
        return normalized, baseline
    
    def draw(self, layout='3x1', seconds=10, minor_grid=True,
             show_lead_names=True, show_baseline=True, title=None,
             show_model=True):
        """
        Отрисовка ЭКГ.
        
        Parameters:
        - layout: раскладка отведений
        - seconds: длительность (сек)
        - minor_grid: мелкая сетка 1 мм
        - show_lead_names: подписи отведений
        - show_baseline: изолиния
        - title: заголовок
        - show_model: показывать модель сигнала (если use_model=True)
        """
        layouts = {'3x1': (3, 1), '6x2': (6, 2), '3x4': (3, 4), '12x1': (12, 1)}
        
        if layout not in layouts:
            layout = '3x1'
        
        rows, cols = layouts[layout]
        n_leads = min(rows * cols, len(self.lead_order))
        
        print(f"\n[ECGPlot] Отведений: {len(self.leads_data)}, "
              f"Раскладка: {layout} ({rows}×{cols}), "
              f"Модель: {'вкл' if self.use_model else 'выкл'}")
        
        fig_width = 11.7
        fig_height = 8.3
        
        fig, axes = plt.subplots(rows, cols, figsize=(fig_width, fig_height))
        fig.patch.set_facecolor('white')
        
        if rows == 1 and cols == 1:
            axes = np.array([[axes]])
        elif rows == 1:
            axes = axes.reshape(1, -1)
        elif cols == 1:
            axes = axes.reshape(-1, 1)
        
        samples_to_show = int(seconds * self.fs)
        
        for i in range(n_leads):
            row = i // cols
            col = i % cols
            ax = axes[row][col]
            ax.set_facecolor('#FFF8E7')
            
            lead_name = self.lead_order[i]
            
            if lead_name not in self.leads_data:
                ax.set_visible(False)
                continue
            
            lead = self.leads_data[lead_name]
            
            # Выбор сигнала для отображения
            if show_model and self.use_model and lead['model'] is not None:
                display_signal = lead['model']
                baseline_signal = lead['baseline']
            else:
                display_signal = lead['signal']
                baseline_signal = None
            
            segment = display_signal[:min(samples_to_show, len(display_signal))]
            
            if len(segment) == 0:
                ax.set_visible(False)
                continue
            
            time_vec = np.arange(len(segment)) / self.fs
            
            # Сетка
            self._draw_grid(ax, seconds, minor_grid)
            
            # Изолиния
            if show_baseline:
                # Основная изолиния (ноль)
                ax.axhline(y=0, color='#999999', linestyle='-', linewidth=0.3, alpha=0.5)
                
                # Изолиния модели (если есть)
                if baseline_signal is not None:
                    bl_segment = baseline_signal[:min(samples_to_show, len(baseline_signal))]
                    if len(bl_segment) > 0:
                        ax.plot(time_vec, bl_segment, color='#cccccc', 
                               linewidth=0.5, alpha=0.7, linestyle='--')
            
            # Сигнал
            ax.plot(time_vec, segment, color='#1A1A1A', linewidth=0.6,
                   alpha=0.95, solid_capstyle='round')
            
            # Подпись
            if show_lead_names:
                range_val = segment.max() - segment.min()
                ax.text(0.01, 0.97, lead_name, transform=ax.transAxes,
                       fontsize=8, fontweight='bold', va='top',
                       bbox=dict(boxstyle='round,pad=0.2', facecolor='#FFF8E7',
                                edgecolor='#cccccc', alpha=0.9))
                ax.text(0.99, 0.97, f'{range_val:.2f} мВ', transform=ax.transAxes,
                       fontsize=6, ha='right', va='top', color='#888888',
                       bbox=dict(boxstyle='round,pad=0.2', facecolor='#FFF8E7',
                                edgecolor='#cccccc', alpha=0.8))
            
            ax.set_xlim([0, seconds])
            
            y_max = max(abs(segment.min()), abs(segment.max())) * 1.3
            y_max = max(0.5, y_max)
            ax.set_ylim([-y_max, y_max])
            
            ax.set_xticks([])
            ax.set_yticks([])
            
            print(f"  ✅ {lead_name}: размах={segment.max()-segment.min():.2f} мВ")
        
        # Скрыть пустые
        for i in range(n_leads, rows * cols):
            axes[i // cols][i % cols].set_visible(False)
        
        if title:
            fig.suptitle(title, fontsize=10, fontweight='bold', y=0.995,
                        family='monospace', color='#333333')
        
        plt.tight_layout(pad=1.0)
        return fig
    
    def _draw_grid(self, ax, seconds, minor_grid=True):
        """Стандартная ЭКГ-сетка"""
        for y in np.arange(-5.0, 5.1, 0.5):
            ax.axhline(y=y, color='#E8847B', linestyle='-', linewidth=0.3, alpha=0.8)
        for x in np.arange(0, seconds + 0.5, 0.5):
            ax.axvline(x=x, color='#E8847B', linestyle='-', linewidth=0.3, alpha=0.8)
        
        if minor_grid:
            for y in np.arange(-5.0, 5.1, 0.1):
                ax.axhline(y=y, color='#F0B8B0', linestyle='-', linewidth=0.1, alpha=0.5)
            for x in np.arange(0, seconds + 0.1, 0.1):
                ax.axvline(x=x, color='#F0B8B0', linestyle='-', linewidth=0.1, alpha=0.5)
    
    def save(self, filename, layout='3x1', **kwargs):
        """Сохранить в файл"""
        fig = self.draw(layout=layout, **kwargs)
        
        ext = os.path.splitext(filename)[1].lower()
        dpi = 300 if ext in ['.png', '.jpg'] else 150
        
        fig.savefig(filename, dpi=dpi, bbox_inches='tight', facecolor='white')
        plt.close(fig)
        print(f"\n✅ Сохранено: {filename}")
        return filename
    
    def save_pdf(self, filename=None, layout='3x1', **kwargs):
        if filename is None:
            filename = f'ecg_{self.ecg.ekg_number}.pdf'
        return self.save(filename, layout=layout, **kwargs)
    
    def save_png(self, filename=None, layout='3x1', **kwargs):
        if filename is None:
            filename = f'ecg_{self.ecg.ekg_number}.png'
        return self.save(filename, layout=layout, **kwargs)


# ============================================================
# ТЕСТ
# ============================================================
if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
    from libs.parser import ECGParser
    
    for fname in ['3.ecg', '6.ecg']:
        if not os.path.exists(fname):
            continue
        
        print(f"\n{'='*60}")
        print(f" ТЕСТ: {fname}")
        print(f"{'='*60}")
        
        ecg = ECGParser(fname, speed=10, gain=10, num_channels=3)
        
        # С моделью
        plotter = ECGPlot(ecg, use_model=True)
        title = f'ЭКГ №{ecg.ekg_number} (с моделью) | {ecg.speed_mm_s} мм/с | {ecg.gain_mm_mv} мм/мВ'
        plotter.save_png(f'ecg_{os.path.splitext(fname)[0]}_model.png', 
                        layout='3x1', seconds=10, title=title)
        
        # Без модели
        plotter2 = ECGPlot(ecg, use_model=False)
        title2 = f'ЭКГ №{ecg.ekg_number} (без модели) | {ecg.speed_mm_s} мм/с | {ecg.gain_mm_mv} мм/мВ'
        plotter2.save_png(f'ecg_{os.path.splitext(fname)[0]}_raw.png',
                         layout='3x1', seconds=10, title=title2)