import numpy as np
from scipy import signal
from scipy.signal import find_peaks
import struct
import os
import sys
sys.path.insert(0, 'libs')
from libs.parser import ECGParser

def test_frequencies(filename):
    """Тестируем разные частоты дискретизации"""
    ecg = ECGParser(filename, speed=10, gain=10, num_channels=3)
    lead_II = ecg.get_channel(1)
    
    print(f"\n{'='*60}")
    print(f" ТЕСТ ЧАСТОТ ДИСКРЕТИЗАЦИИ: {filename}")
    print(f" Пульс в файле: {ecg.pulse} уд/мин")
    print(f" Всего отсчётов: {len(lead_II)}")
    print(f"{'='*60}")
    
    for fs in [250, 200, 125, 100, 50]:
        # Симуляция детекции с разной частотой
        try:
            nyq = fs / 2
            b, a = signal.butter(2, [8/nyq, 35/nyq], btype='band')
            filtered = signal.filtfilt(b, a, lead_II)
        except:
            filtered = lead_II - lead_II.mean()
        
        diff = np.diff(filtered, prepend=filtered[0])
        squared = diff ** 2
        w = max(1, int(0.08*fs))
        integrated = np.convolve(squared, np.ones(w)/w, mode='same')
        
        # Пробуем разные min_dist
        for min_dist_ms in [600, 500, 400, 300, 200]:
            min_dist = max(1, int(min_dist_ms/1000*fs))
            threshold = np.median(integrated) * 0.4
            
            peaks, _ = find_peaks(integrated, distance=min_dist, height=threshold)
            
            r_peaks = []
            sw = max(1, int(0.03*fs))
            for p in peaks:
                s, e = max(0, p-sw), min(len(lead_II), p+sw)
                if e > s:
                    r = s + np.argmax(lead_II[s:e])
                    if lead_II[r] > 80:
                        r_peaks.append(r)
            
            r_peaks = np.array(r_peaks)
            if len(r_peaks) >= 2:
                rr = np.diff(r_peaks) / fs * 1000
                rr = rr[(rr > 400) & (rr < 3000)]
                if len(rr) > 0:
                    hr = 60000 / np.median(rr)
                    duration = len(lead_II) / fs
                    expected_beats = ecg.pulse * duration / 60 if ecg.pulse else 0
                    
                    mark = ""
                    if ecg.pulse and abs(hr - ecg.pulse) < 10:
                        mark = " ✅ СОВПАДАЕТ!"
                    
                    print(f"  FS={fs:3d} Гц, dist={min_dist_ms:3d} мс: "
                          f"ЧСС={hr:5.0f}, пиков={len(r_peaks):3d}, "
                          f"длит={duration:.1f}с, ожид.пиков≈{expected_beats:.0f}{mark}")


if __name__ == "__main__":
    for fname in ['7.ecg', '6.ecg']:
        if os.path.exists(fname):
            test_frequencies(fname)