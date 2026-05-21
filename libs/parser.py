# libs/parser.py — ОБНОВЛЁННАЯ ВЕРСИЯ (правильная калибровка)
"""
Парсер файлов .ecg прибора EC12T-01-R-D

Поддерживаемые форматы:
- v1: пользовательские отведения, маркер 13 13 13..., 250 Гц
- v2: стандартные отведения, маркер 01 02...0b 00, 250 Гц

КАЛИБРОВКА (обновлена по результатам тестирования):
- v1: 10.0 / 4096 (R ~1.0 мВ)
- v2: 2.0 / 4096  (R ~1.0 мВ)
"""

import struct
import numpy as np
from scipy import signal
from scipy.signal import find_peaks
from datetime import datetime, date
import os


class ECGParser:
    """Парсер ЭКГ для прибора EC12T-01-R-D"""
    
    LEAD_SYSTEMS = {
        0: "Стандартные отведения (I, II, III)",
        1: "Отведения по Карбера",
        2: "Отведения по Нэбу",
        3: "Отведения по Франку",
        4: "Набор пользователя"
    }
    
    # Калибровка: мВ на единицу АЦП (обновлено!)
    # v1: R должен быть ~1.0 мВ → 10.0/4096
    # v2: R должен быть ~1.0 мВ → 2.0/4096
    CALIBRATION = {
        1: 10.0 / 4096,   # v1: ±5.0 мВ полный размах
        2: 2.0 / 4096,    # v2: ±1.0 мВ полный размах
    }
    
    def __init__(self, filepath, speed=10, gain=10, lead_system=None, num_channels=3):
        with open(filepath, 'rb') as f:
            self.raw = f.read()
        
        self.filename = os.path.basename(filepath)
        self.filepath = filepath
        self.speed_mm_s = speed
        self.gain_mm_mv = gain
        self.num_channels = num_channels
        
        # Частота дискретизации: 250 Гц для всех форматов
        self.sample_rate = 250
        
        # Определение формата
        self.format_version = self._detect_format()
        
        # Калибровка
        self.mv_per_unit = self.CALIBRATION.get(self.format_version, 10.0 / 4096)
        
        # Система отведений
        if lead_system is None:
            self.lead_system_code = 4 if self.format_version == 1 else 0
        else:
            self.lead_system_code = lead_system
        
        # Метаданные
        self.ekg_number = None
        self.device = ""
        self.doctor = ""
        self.institution = ""
        self.datetime = None
        self.pulse = None
        self.patient_fio = ""
        self.patient_code = ""
        self.patient_birth_date = None
        self.patient_sex = ""
        self.patient_height = None
        self.patient_weight = None
        self.patient_bp_sys = None
        self.patient_bp_dia = None
        
        # Данные
        self.channels_data = []
        self.lead_names = []
        self.hr_info = None
        
        self._parse()
    
    def _detect_format(self):
        """Определение формата по маркеру"""
        if self.raw.find(b'\x13' * 9) != -1:
            return 1
        if self.raw.find(bytes(range(1, 12)) + b'\x00') != -1:
            return 2
        return 1
    
    def _find_data_start(self):
        """Поиск начала данных ЭКГ"""
        if self.format_version == 1:
            marker = b'\x13' * 9
        else:
            marker = bytes(range(1, 12)) + b'\x00'
        
        pos = self.raw.find(marker)
        data_start = pos + len(marker) if pos != -1 else 0xF5
        
        while data_start < len(self.raw) and self.raw[data_start] in (0xFF, 0x00):
            data_start += 1
        
        return data_start
    
    def _dec(self, data, offset, max_len, encoding):
        """Безопасное декодирование"""
        end = min(offset + max_len, len(data))
        block = data[offset:end]
        null_pos = block.find(b'\x00')
        if null_pos != -1:
            block = block[:null_pos]
        try:
            return block.decode(encoding, errors='ignore').strip()
        except:
            return ""
    
    def _parse(self):
        """Полный разбор файла"""
        h = self.raw[:512]
        
        print(f"\n  Формат: v{self.format_version} "
              f"({self.LEAD_SYSTEMS.get(self.lead_system_code, 'Неизв.')}), "
              f"{self.sample_rate} Гц, "
              f"калибровка: {self.mv_per_unit:.6f} мВ/ед")
        
        # Прибор (0x08)
        self.device = self._dec(h, 0x08, 24, 'ascii')
        
        # Номер ЭКГ (0x28)
        self.ekg_number = h[0x28] if 0x28 < len(h) else 0
        
        # Дата (0x2C-0x32)
        d, m = h[0x2C], h[0x2D]
        y = struct.unpack('<H', h[0x2E:0x30])[0]
        if not (h[0x2C] == 0x08 and h[0x2D] in (0x00, 0x04)):
            try:
                self.datetime = datetime(y, m, d, h[0x30], h[0x31], h[0x32])
            except:
                pass
        
        # Врач и учреждение (только v1)
        if self.format_version == 1:
            self.doctor = self._dec(h, 0x33, 16, 'cp1251')
            self.institution = self._dec(h, 0x43, 16, 'cp1251')
        
        # Пациент: текст (только v1)
        if self.format_version == 1:
            texts = []
            for off in range(0x53, 0xB0):
                if off < len(h) and h[off] not in (0x00, 0x20, 0xFF):
                    if off == 0x53 or h[off-1] == 0x00:
                        start, end = off, off
                        while end < 0xB0 and h[end] != 0x00:
                            end += 1
                        text = self._dec(h, start, end-start, 'cp1251')
                        if text:
                            texts.append(text)
            if texts:
                self.patient_fio = texts[0]
            if len(texts) > 1:
                self.patient_code = texts[1]
        
        # Числовые данные (0xB0-0xBF)
        if 0xC0 <= len(h):
            for off, attr, (lo, hi) in [
                (0xB0, 'patient_height', (50, 250)),
                (0xB2, 'patient_weight', (30, 200)),
                (0xB4, 'patient_bp_sys', (60, 250)),
                (0xB6, 'patient_bp_dia', (30, 150)),
            ]:
                val = struct.unpack('<H', h[off:off+2])[0]
                if lo <= val <= hi:
                    setattr(self, attr, val)
            
            val = struct.unpack('<H', h[0xBA:0xBC])[0]
            if 30 <= val <= 300:
                self.pulse = val
        
        # Дата рождения и пол (только v1)
        if self.format_version == 1:
            if 0xAE <= len(h):
                bd, bm = h[0xAC], h[0xAD]
                by = struct.unpack('<H', h[0xB8:0xBA])[0]
                if 1 <= bd <= 31 and 1 <= bm <= 12 and 1900 <= by <= 2100:
                    try:
                        self.patient_birth_date = date(by, bm, bd)
                    except:
                        pass
            
            for off in range(0x53, 0xB0):
                if off < len(h) and h[off] in (0xCC, 0xC6):
                    prev_b = h[off-1] if off > 0 else 0
                    next_b = h[off+1] if off+1 < len(h) else 0
                    if prev_b in (0x00, 0x20) and next_b in (0x00, 0x20):
                        self.patient_sex = "Мужской" if h[off] == 0xCC else "Женский"
                        break
        
        # Распаковка данных
        self._unpack()
        
        # Имена отведений
        self._set_lead_names()
        
        # Расчёт ЧСС
        self.hr_info = self._calculate_hr()
    
    def _unpack(self):
        """Распаковка 12-битных отсчётов"""
        data_start = self._find_data_start()
        raw = self.raw[data_start:]
        
        samples = []
        i = 0
        while i + 2 < len(raw):
            b0, b1, b2 = raw[i], raw[i+1], raw[i+2]
            val1 = (b0 << 4) | (b1 >> 4)
            val2 = ((b1 & 0x0F) << 8) | b2
            samples.append(val1 - 4096 if val1 >= 2048 else val1)
            samples.append(val2 - 4096 if val2 >= 2048 else val2)
            i += 3
        
        total = len(samples)
        self.channels_data = [[] for _ in range(self.num_channels)]
        
        sync = 0
        for i in range(min(200, total)):
            if abs(samples[i]) < 500:
                sync = i
                break
        
        for i in range(sync, total - self.num_channels, self.num_channels):
            for ch in range(self.num_channels):
                self.channels_data[ch].append(samples[i + ch])
    
    def _set_lead_names(self):
        """Установка названий отведений"""
        if self.lead_system_code == 4:
            self.lead_names = [f'Отв.{i+1}' for i in range(self.num_channels)]
        elif self.format_version == 2:
            self.lead_names = ['I', 'II', 'III']
        elif self.num_channels == 3:
            self.lead_names = ['I', 'II', 'III']
        elif self.num_channels == 6:
            self.lead_names = ['I', 'II', 'III', 'aVR', 'aVL', 'aVF']
        elif self.num_channels == 12:
            self.lead_names = ['I', 'II', 'III', 'aVR', 'aVL', 'aVF',
                              'V1', 'V2', 'V3', 'V4', 'V5', 'V6']
        else:
            self.lead_names = [f'Ch{i+1}' for i in range(self.num_channels)]
    
    def _calculate_hr(self):
        """
        Детекция QRS и расчёт ЧСС.
        Адаптивные параметры в зависимости от пульса в файле.
        """
        ecg = self.get_channel(1) if len(self.channels_data) > 1 else self.get_channel(0)
        if ecg is None or len(ecg) < self.sample_rate:
            return None
        
        fs = self.sample_rate
        
        # Полосовая фильтрация
        try:
            nyq = fs / 2
            b, a = signal.butter(2, [8/nyq, 35/nyq], btype='band')
            filtered = signal.filtfilt(b, a, ecg)
        except:
            filtered = ecg - ecg.mean()
        
        # Выделение QRS
        diff = np.diff(filtered, prepend=filtered[0])
        squared = diff ** 2
        w = max(1, int(0.08 * fs))
        integrated = np.convolve(squared, np.ones(w)/w, mode='same')
        
        # Адаптивные параметры
        if self.pulse and self.pulse < 60:
            min_dist = max(1, int(0.7 * fs))    # 700 мс
            threshold_factor = 0.5
        elif self.pulse and self.pulse > 100:
            min_dist = max(1, int(0.35 * fs))   # 350 мс
            threshold_factor = 0.3
        else:
            min_dist = max(1, int(0.5 * fs))    # 500 мс
            threshold_factor = 0.4
        
        threshold = np.median(integrated) * threshold_factor
        
        peaks, _ = find_peaks(integrated, distance=min_dist, height=threshold)
        
        r_peaks = []
        sw = max(1, int(0.03 * fs))
        for p in peaks:
            s, e = max(0, p-sw), min(len(ecg), p+sw)
            if e > s:
                r = s + np.argmax(ecg[s:e])
                if ecg[r] > 80:
                    r_peaks.append(r)
        
        r_peaks = np.array(r_peaks)
        
        if len(r_peaks) >= 2:
            rr = np.diff(r_peaks) / fs * 1000
            rr = rr[(rr > 400) & (rr < 3000)]
            if len(rr) > 0:
                return {
                    'hr': 60000 / np.median(rr),
                    'rr_median': np.median(rr),
                    'rr_std': np.std(rr),
                    'r_peaks': r_peaks,
                    'num_beats': len(r_peaks)
                }
        return None
    
    def get_channel(self, idx):
        """Получить данные канала"""
        return np.array(self.channels_data[idx]) if idx < len(self.channels_data) else None
    
    def get_time_vector(self):
        """Вектор времени"""
        if self.channels_data and self.channels_data[0]:
            return np.arange(len(self.channels_data[0])) / self.sample_rate
        return np.array([])
    
    def get_signal_mv(self, channel_idx=1):
        """Сигнал в милливольтах"""
        raw = self.get_channel(channel_idx)
        if raw is None:
            return None
        return raw * self.mv_per_unit
    
    def print_info(self):
        """Вывод информации"""
        print(f"\n  Файл: {self.filename}")
        print(f"  Формат: v{self.format_version}")
        print(f"  Частота дискр.: {self.sample_rate} Гц")
        print(f"  Калибровка: {self.mv_per_unit:.6f} мВ/ед")
        print(f"  Прибор: {self.device}")
        print(f"  Номер ЭКГ: {self.ekg_number}")
        if self.datetime:
            print(f"  Дата: {self.datetime.strftime('%d.%m.%Y %H:%M:%S')}")
        if self.doctor:
            print(f"  Врач: {self.doctor}")
        if self.patient_fio:
            print(f"  Пациент: {self.patient_fio}")
        if self.pulse:
            print(f"  Пульс (из файла): {self.pulse} уд/мин")
        if self.hr_info:
            print(f"  ЧСС (расчётная): {self.hr_info['hr']:.0f} уд/мин")
        print(f"  Каналов: {self.num_channels}")
        dur = len(self.channels_data[0]) / self.sample_rate if self.channels_data[0] else 0
        print(f"  Длительность: {dur:.1f} сек")