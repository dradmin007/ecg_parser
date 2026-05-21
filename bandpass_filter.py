# В __init__, после получения main_ch:
# Применяем фильтр для визуализации
from scipy.signal import butter, filtfilt

def bandpass_filter(data, lowcut=0.5, highcut=35, fs=250, order=2):
    """Полосовой фильтр для очистки ЭКГ"""
    nyq = fs / 2
    low = lowcut / nyq
    high = highcut / nyq
    if low <= 0 or high >= 1:
        return data
    try:
        b, a = butter(order, [low, high], btype='band')
        return filtfilt(b, a, data)
    except:
        return data

# Применить к signal_mv
self.signal_mv_filtered = bandpass_filter(self.signal_mv, fs=self.ecg.sample_rate)