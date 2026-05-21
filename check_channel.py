# Проверка реального количества отведений
def check_channels(filename):
    with open(filename, 'rb') as f:
        raw = f.read()
    
    # Находим данные
    marker = b'\x13' * 9
    data_start = raw.find(marker) + len(marker)
    while data_start < len(raw) and raw[data_start] in (0xFF, 0x00):
        data_start += 1
    
    data = raw[data_start:]
    
    # Распаковываем 12-бит
    samples = []
    i = 0
    while i + 2 < len(data):
        b0, b1, b2 = data[i], data[i+1], data[i+2]
        val1 = (b0 << 4) | (b1 >> 4)
        val2 = ((b1 & 0x0F) << 8) | b2
        samples.append(val1 - 4096 if val1 >= 2048 else val1)
        samples.append(val2 - 4096 if val2 >= 2048 else val2)
        i += 3
    
    samples = np.array(samples)
    
    # Проверяем для разного количества каналов
    for num_ch in [3, 6, 12]:
        ch_size = len(samples) // num_ch
        print(f"\n{num_ch} каналов:")
        for ch in range(min(num_ch, 6)):
            ch_data = samples[ch::num_ch][:1000]
            print(f"  Канал {ch}: размах={ch_data.max()-ch_data.min():.0f}, "
                  f"СКО={ch_data.std():.0f}, среднее={ch_data.mean():.0f}")
    
    # Автокорреляция для определения периодичности
    for num_ch in [3, 6, 12]:
        ch_data = samples[1::num_ch][:2000]
        ch_data = ch_data - ch_data.mean()
        acorr = np.correlate(ch_data, ch_data, mode='full')
        acorr = acorr[len(acorr)//2:]
        acorr = acorr / acorr[0] if acorr[0] != 0 else acorr
        
        # Ищем пики
        peaks, _ = find_peaks(acorr[50:500], height=0.1, distance=30)
        print(f"\n{num_ch} каналов: найдено {len(peaks)} пиков ACF")