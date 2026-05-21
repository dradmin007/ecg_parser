# ecg_viewer.py — ИСПРАВЛЕННАЯ ВЕРСИЯ (калибровка из парсера)
#!/usr/bin/env python3
"""
Интерактивный просмотрщик ЭКГ с режимом «бумажной ленты»
Версия 4.3 — использует калибровку из парсера (единый источник)

Режимы отображения:
- Бумажный (P): чёрный сигнал на бежевом фоне с красной сеткой
- Экранный (P): синий сигнал на тёмном фоне

Управление:
    P — переключить режим отображения
    W — показать/скрыть разметку зубцов
    B — показать/скрыть изолинию
    G — показать/скрыть сетку
    R — вывести клинический отчёт
    1-3 — переключить канал
    A — показать все каналы
    ← → — сдвиг на 1 сек
    Home/End — начало/конец записи
    S — сохранить скриншот
    E — экспорт CSV
    Esc — выход
"""

import numpy as np
from scipy import signal
import matplotlib
matplotlib.use('TkAgg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import argparse
import os
import sys
import csv

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'libs'))

from libs.parser import ECGParser
from libs.preprocessing import preprocess_ecg
from libs.detector import detect_pt_waves
from libs.intervals import measure_intervals, correct_qt
from libs.rhythm import analyze_rhythm
from libs.axis import determine_axis
from libs.diagnostics import ECGDiagnostics
from libs.report import generate_report, print_report


class InteractiveECGViewer:
    """Интерактивный просмотрщик ЭКГ с правильной калибровкой"""

    def __init__(self, ecg_parser):
        self.ecg = ecg_parser
        self.mv_per_unit = ecg_parser.mv_per_unit  # ЕДИНАЯ калибровка!

        # Анализ
        self.r_peaks = self.ecg.hr_info['r_peaks'] if self.ecg.hr_info else []
        self.hr = self.ecg.hr_info['hr'] if self.ecg.hr_info else 0
        self.rr_median = self.ecg.hr_info['rr_median'] if self.ecg.hr_info else 800
        self.rr_std = self.ecg.hr_info['rr_std'] if self.ecg.hr_info else 100

        # Предобработка ОСНОВНОГО канала (для зубцов)
        main_ch = self.ecg.get_channel(1)
        if main_ch is not None:
            signal_clean, self.baseline = preprocess_ecg(
                main_ch, self.ecg.sample_rate, self.ecg.gain_mm_mv,
                format_version=self.ecg.format_version
            )
            # Калибровка из парсера
            self.signal_mv = signal_clean * self.mv_per_unit
        else:
            self.signal_mv = None
            self.baseline = None

        # Предобработка ВСЕХ каналов (для отображения)
        self.channels_clean = []
        for ch_idx in range(self.ecg.num_channels):
            ch_data = self.ecg.get_channel(ch_idx)
            if ch_data is not None:
                clean_ch, _ = preprocess_ecg(
                    ch_data, self.ecg.sample_rate, self.ecg.gain_mm_mv,
                    format_version=self.ecg.format_version
                )
                # Калибровка из парсера
                self.channels_clean.append(clean_ch * self.mv_per_unit)
            else:
                self.channels_clean.append(None)

        # Детекция зубцов
        if self.signal_mv is not None and len(self.r_peaks) > 0:
            self.waves = detect_pt_waves(self.signal_mv, self.r_peaks, self.ecg.sample_rate)
        else:
            self.waves = {}

        # Интервалы и ритм
        self.intervals = measure_intervals(self.waves, self.rr_median, self.rr_std)
        qtc = correct_qt(self.intervals, self.rr_median, self.hr)
        if qtc:
            self.intervals['QTc'] = qtc
        self.rhythm = analyze_rhythm(self.hr, self.rr_median, self.rr_std, self.waves)
        self.axis = determine_axis(self.ecg, self.r_peaks, self.ecg.gain_mm_mv)
        self.diagnostics = ECGDiagnostics(
            self.rhythm, self.intervals, self.waves, self.axis,
            signal_mv=self.signal_mv, r_peaks=self.r_peaks, fs=self.ecg.sample_rate
        )

        # Состояние
        self.current_channel = 1
        self.show_all_channels = True
        self.show_waves = True
        self.show_baseline = True
        self.show_grid = True
        self.paper_mode = True

        total_time = len(self.ecg.get_time_vector()) / self.ecg.sample_rate
        self.view_start = 0
        self.view_end = min(10, total_time)
        self.total_duration = total_time

        self._drag_start = None
        self._drag_view_start = None
        self._drag_view_end = None

        # Измерение
        self.measure_mode = False
        self.measure_point1 = None
        self.measure_point2 = None
        self.measure_lines = []

        # Фигура
        self.fig = plt.figure(figsize=(18, 12))
        self.fig.canvas.manager.set_window_title(
            f'Просмотр ЭКГ #{self.ecg.ekg_number} — {self.ecg.filename}'
        )

        self.axes = []
        self._create_axes()
        self._do_plot()
        self._connect_events()
        self._print_summary()

    def _print_summary(self):
        print(f"\n  ЭКГ #{self.ecg.ekg_number} | Формат v{self.ecg.format_version}")
        print(f"  ЧСС: {self.hr:.0f} уд/мин | R-пиков: {len(self.r_peaks)}")
        print(f"  Длительность: {self.total_duration:.1f} сек")
        print(f"  R-амплитуда: {self.signal_mv[self.r_peaks[len(self.r_peaks)//2]]:.2f} мВ")
        print(f"  Скорость: {self.ecg.speed_mm_s} мм/с | Усиление: {self.ecg.gain_mm_mv} мм/мВ")
        if self.ecg.pulse:
            print(f"  Пульс (файл): {self.ecg.pulse} уд/мин")
        print(f"\n  P-бумага W-зубцы B-изолиния G-сетка R-отчёт S-сохранить Esc-выход")

    def _create_axes(self):
        n = self.ecg.num_channels if self.show_all_channels else 1
        for i in range(n):
            ax = self.fig.add_subplot(n, 1, i+1)
            self.axes.append(ax)

    def _do_plot(self):
        if self.paper_mode:
            self._do_plot_paper()
        else:
            self._do_plot_dark()

    def _do_plot_paper(self):
        """Бумажный режим"""
        for ax in self.axes:
            ax.clear()
            ax.set_facecolor('#FFF8E7')

        channels = range(self.ecg.num_channels) if self.show_all_channels else [self.current_channel]
        start_idx, end_idx = self._get_indices()
        if start_idx is None:
            return

        time = self.ecg.get_time_vector()

        for i, ch_idx in enumerate(channels):
            ax = self.axes[i] if i < len(self.axes) else self.axes[-1]
            data_mv = self.channels_clean[ch_idx]  # Уже в мВ!
            if data_mv is None:
                continue

            t = time[start_idx:end_idx]
            d = data_mv[start_idx:end_idx]
            if len(d) == 0:
                continue

            # Сетка
            ax.grid(True, color='#E8847B', linestyle='-', linewidth=0.4, alpha=0.8)
            ax.grid(True, color='#F0B8B0', linestyle='-', linewidth=0.2, alpha=0.6, which='minor')
            ax.xaxis.set_major_locator(plt.MultipleLocator(0.5))
            ax.xaxis.set_minor_locator(plt.MultipleLocator(0.1))
            ax.yaxis.set_major_locator(plt.MultipleLocator(0.5))
            ax.yaxis.set_minor_locator(plt.MultipleLocator(0.1))

            # Изолиния
            if self.show_baseline:
                ax.axhline(y=0, color='#999999', linestyle='-', linewidth=0.3, alpha=0.4)

            # Сигнал
            ax.plot(t, d, linewidth=0.7, color='#1A1A1A', alpha=0.95, solid_capstyle='round')

            # Разметка зубцов
            if ch_idx == 1:
                self._draw_waves_paper(ax, ch_idx, start_idx, end_idx, time, data_mv)

            # Подписи
            ax.set_ylabel(self.ecg.lead_names[ch_idx], fontsize=9, fontweight='bold',
                         rotation=0, ha='right', va='center', labelpad=10)
            ax.set_xlim([self.view_start, self.view_end])

            y_max = max(abs(d.min()), abs(d.max())) * 1.3
            y_max = max(0.5, y_max)
            ax.set_ylim([-y_max, y_max])

            ax.tick_params(axis='both', which='both', labelsize=6, colors='#888888')
            if i < len(list(channels)) - 1:
                ax.set_xticklabels([])

            if len(d) > 0:
                stats = f'R: {d.max():.2f} мВ | Размах: {d.max()-d.min():.2f} мВ'
                if ch_idx == 1:
                    stats += f' | ЧСС: {self.hr:.0f}'
                ax.text(0.99, 0.97, stats, transform=ax.transAxes, fontsize=6,
                       ha='right', va='top', color='#888888',
                       bbox=dict(boxstyle='round,pad=0.2', facecolor='#FFF8E7',
                                edgecolor='#cccccc', alpha=0.8))

        self.axes[-1].set_xlabel('Время (сек)', fontsize=8, color='#666666')
        self._set_title_paper()

    def _do_plot_dark(self):
        """Тёмный режим"""
        for ax in self.axes:
            ax.clear()
            ax.set_facecolor('#2c2c2c')

        channels = range(self.ecg.num_channels) if self.show_all_channels else [self.current_channel]
        start_idx, end_idx = self._get_indices()
        if start_idx is None:
            return

        time = self.ecg.get_time_vector()

        for i, ch_idx in enumerate(channels):
            ax = self.axes[i] if i < len(self.axes) else self.axes[-1]
            data_mv = self.channels_clean[ch_idx]
            if data_mv is None:
                continue

            t = time[start_idx:end_idx]
            d = data_mv[start_idx:end_idx]
            if len(d) == 0:
                continue

            if self.show_baseline and ch_idx == 1:
                ax.axhline(y=0, color='#aaaaaa', linestyle='-', linewidth=0.8, alpha=0.6)

            color = '#5b9bd5' if ch_idx == 1 else '#8fb5d5'
            linewidth = 0.6 if ch_idx == 1 else 0.3
            ax.plot(t, d, linewidth=linewidth, color=color, alpha=0.9)

            self._draw_waves(ax, ch_idx, start_idx, end_idx, time, data_mv)
            ax.grid(True, alpha=0.3, linestyle=':', color='#888888')

            ax.set_ylabel(f'{self.ecg.lead_names[ch_idx]} (мВ)', fontsize=8,
                         fontweight='bold' if ch_idx == 1 else 'normal')
            ax.set_xlim([self.view_start, self.view_end])
            ax.set_ylim([-2.5, 2.5])

            if i < len(list(channels)) - 1:
                ax.set_xticklabels([])

        self._set_title()

    def _get_indices(self):
        start_idx = max(0, int(self.view_start * self.ecg.sample_rate))
        end_idx = min(len(self.ecg.get_time_vector()), int(self.view_end * self.ecg.sample_rate))
        if start_idx >= end_idx:
            return None, None
        return start_idx, end_idx

    def _draw_waves(self, ax, ch_idx, start_idx, end_idx, time, data_mv):
        if not self.show_waves or ch_idx != 1 or not self.waves:
            return
        colors = {'P': '#2e7d32', 'Q': '#e65100', 'R': '#c62828', 'S': '#6a1b9a', 'T': '#1565c0'}
        for r_peak in self.r_peaks:
            if start_idx <= r_peak < end_idx:
                ax.plot(time[r_peak], data_mv[r_peak], 'o', color=colors['R'], markersize=6, alpha=0.9)
                for wave_name, wave_data in self.waves.items():
                    if wave_name == 'R':
                        continue
                    offset = int(wave_data.get('position_ms', 0) / 1000 * self.ecg.sample_rate)
                    wave_pos = r_peak + offset
                    if start_idx <= wave_pos < end_idx:
                        ax.plot(time[wave_pos], data_mv[wave_pos], 'o', 
                               color=colors.get(wave_name, 'black'), markersize=4, alpha=0.8)

    def _draw_waves_paper(self, ax, ch_idx, start_idx, end_idx, time, data_mv):
        if not self.show_waves or ch_idx != 1 or not self.waves:
            return
        colors = {'P': '#2E7D32', 'Q': '#E65100', 'R': '#C62828', 'S': '#6A1B9A', 'T': '#1565C0'}
        for r_peak in self.r_peaks:
            if start_idx <= r_peak < end_idx:
                ax.plot(time[r_peak], data_mv[r_peak], 'o', color=colors['R'], markersize=5,
                       alpha=0.9, markeredgecolor='white', markeredgewidth=0.5)
                for wave_name, wave_data in self.waves.items():
                    if wave_name == 'R':
                        continue
                    offset = int(wave_data.get('position_ms', 0) / 1000 * self.ecg.sample_rate)
                    wave_pos = r_peak + offset
                    if start_idx <= wave_pos < end_idx:
                        ax.plot(time[wave_pos], data_mv[wave_pos], 'o', color=colors.get(wave_name, 'black'),
                               markersize=4, alpha=0.8, markeredgecolor='white', markeredgewidth=0.3)

    def _set_title(self):
        title = f'ЭКГ #{self.ecg.ekg_number} — {self.ecg.filename}'
        title += f'\n{self.ecg.speed_mm_s} мм/с | {self.ecg.gain_mm_mv} мм/мВ | ЧСС {self.hr:.0f}'
        self.fig.suptitle(title, fontsize=10, fontweight='bold', y=0.99, family='monospace')
        self.fig.canvas.draw_idle()

    def _set_title_paper(self):
        parts = [f'ЭКГ №{self.ecg.ekg_number}']
        if self.ecg.datetime:
            parts.append(self.ecg.datetime.strftime('%d.%m.%Y %H:%M'))
        parts.append(f'{self.ecg.speed_mm_s} мм/с')
        parts.append(f'{self.ecg.gain_mm_mv} мм/мВ')
        title = '  |  '.join(parts)
        self.fig.suptitle(title, fontsize=9, fontweight='bold', y=0.995,
                         family='monospace', color='#333333',
                         bbox=dict(boxstyle='round,pad=0.3', facecolor='#FFF8E7',
                                  edgecolor='#cccccc', alpha=0.9))
        self.fig.canvas.draw_idle()

    def _connect_events(self):
        self.fig.canvas.mpl_connect('scroll_event', self._on_scroll)
        self.fig.canvas.mpl_connect('button_press_event', self._on_click)
        self.fig.canvas.mpl_connect('button_release_event', self._on_release)
        self.fig.canvas.mpl_connect('motion_notify_event', self._on_motion)
        self.fig.canvas.mpl_connect('key_press_event', self._on_key)

    def _on_scroll(self, event):
        if event.inaxes is None:
            return
        zoom = 0.9 if event.button == 'up' else 1.1
        center = event.xdata
        if center is None:
            return
        half = (self.view_end - self.view_start) / 2 * zoom
        self.view_start = max(0, center - half)
        self.view_end = min(self.total_duration, center + half)
        self._do_plot()

    def _on_click(self, event):
        if event.inaxes is None:
            return
        if event.button == 1:
            self._drag_start = (event.xdata, event.ydata)
            self._drag_view_start = self.view_start
            self._drag_view_end = self.view_end
        elif event.button == 3:
            self._measure_click(event)
        elif event.button == 2:
            self._reset_view()

    def _measure_click(self, event):
        if not self.measure_mode:
            self.measure_mode = True
            self.measure_point1 = event.xdata
            self._clear_measurements()
            for ax in self.axes:
                self.measure_lines.append(ax.axvline(x=event.xdata, color='green', linestyle='--', alpha=0.8, linewidth=1))
            self.fig.canvas.draw_idle()
        else:
            self.measure_point2 = event.xdata
            self.measure_mode = False
            interval = abs(self.measure_point2 - self.measure_point1)
            hr_val = 60 / interval if interval > 0 else 0
            for ax in self.axes:
                self.measure_lines.append(ax.axvline(x=self.measure_point2, color='red', linestyle='--', alpha=0.8, linewidth=1))
                ymin, ymax = ax.get_ylim()
                rect = Rectangle((min(self.measure_point1, self.measure_point2), ymin),
                                interval, ymax - ymin, facecolor='yellow', alpha=0.15)
                ax.add_patch(rect)
                self.measure_lines.append(rect)
                ax.text((self.measure_point1 + self.measure_point2)/2, ymax*0.9,
                       f'Δ={interval:.3f}с\nЧСС≈{hr_val:.0f}',
                       fontsize=8, ha='center', color='darkgreen',
                       bbox=dict(boxstyle='round', facecolor='lightgreen', alpha=0.8))
            self.fig.canvas.draw_idle()
            print(f"\n 📏 {interval:.3f} сек, ЧСС ≈ {hr_val:.0f} уд/мин")

    def _on_release(self, event):
        self._drag_start = None

    def _on_motion(self, event):
        if self._drag_start is None or event.inaxes is None or event.xdata is None:
            return
        dx = event.xdata - self._drag_start[0]
        self.view_start = max(0, self._drag_view_start - dx)
        self.view_end = min(self.total_duration, self._drag_view_end - dx)
        self._do_plot()

    def _on_key(self, event):
        width = self.view_end - self.view_start
        if event.key == 'right':
            self.view_start = min(self.total_duration - width, self.view_start + 1)
        elif event.key == 'left':
            self.view_start = max(0, self.view_start - 1)
        elif event.key == 'home':
            self.view_start = 0
        elif event.key == 'end':
            self.view_start = max(0, self.total_duration - width)
        elif event.key in '123456789':
            ch = int(event.key) - 1
            if ch < self.ecg.num_channels:
                self.current_channel = ch
                self.show_all_channels = False
                self._rebuild()
                return
        elif event.key == 'a':
            self.show_all_channels = True
            self._rebuild()
            return
        elif event.key == 'p':
            self.paper_mode = not self.paper_mode
            print(f"  Режим: {'📄 Бумажный' if self.paper_mode else '🖥️ Экранный'}")
        elif event.key == 'w':
            self.show_waves = not self.show_waves
        elif event.key == 'b':
            self.show_baseline = not self.show_baseline
        elif event.key == 'g':
            self.show_grid = not self.show_grid
        elif event.key == 'r':
            report = generate_report(self.ecg, self.rhythm, self.intervals, self.waves, self.axis, self.diagnostics)
            print_report(report)
            return
        elif event.key == 's':
            fname = f'ecg_{self.ecg.ekg_number}_{"paper" if self.paper_mode else "screen"}.png'
            self.fig.savefig(fname, dpi=150, bbox_inches='tight', facecolor='white')
            print(f"\n✅ {fname}")
            return
        elif event.key == 'e':
            self._export_csv()
            return
        elif event.key == 'escape':
            plt.close('all')
            return
        self.view_end = self.view_start + width
        self._do_plot()

    def _rebuild(self):
        for ax in self.axes:
            ax.remove()
        self.axes = []
        self._create_axes()
        self._do_plot()

    def _reset_view(self):
        self.view_start = 0
        self.view_end = min(10, self.total_duration)
        self._clear_measurements()
        self._do_plot()

    def _clear_measurements(self):
        for obj in self.measure_lines:
            obj.remove()
        self.measure_lines = []
        self.measure_mode = False

    def _export_csv(self):
        basename = os.path.splitext(self.ecg.filename)[0]
        filename = f'{basename}_data.csv'
        with open(filename, 'w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['Time_sec'] + self.ecg.lead_names)
            t = self.ecg.get_time_vector()
            for i in range(len(t)):
                row = [f'{t[i]:.4f}']
                for ch in range(self.ecg.num_channels):
                    row.append(self.ecg.channels_data[ch][i] if i < len(self.ecg.channels_data[ch]) else '')
                w.writerow(row)
        print(f"\n✅ {filename}")

    def show(self):
        plt.show()


def main():
    parser = argparse.ArgumentParser(description='Просмотрщик ЭКГ EC12T-01-R-D')
    parser.add_argument('file', help='Файл .ecg')
    parser.add_argument('--speed', type=float, default=10)
    parser.add_argument('--gain', type=float, default=10)
    parser.add_argument('--leads', type=int, default=None)
    parser.add_argument('--channels', type=int, default=3)
    args = parser.parse_args()

    if not os.path.exists(args.file):
        print(f"❌ Файл не найден: {args.file}")
        return

    print(f"\n{'🔬'*30}")
    print(f" ЗАГРУЗКА: {args.file}")
    print(f"{'🔬'*30}")

    ecg = ECGParser(args.file, speed=args.speed, gain=args.gain,
                    lead_system=args.leads, num_channels=args.channels)
    viewer = InteractiveECGViewer(ecg)
    viewer.show()


if __name__ == "__main__":
    main()