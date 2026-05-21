"""
Анализ сердечного ритма
"""


def analyze_rhythm(hr, rr_median, rr_std, waves):
    """
    Анализ ритма сердца.
    """
    rhythm = {}
    
    # ЧСС
    if hr < 60:
        hr_status = 'брадикардия (< 60 уд/мин)'
    elif hr > 90:
        hr_status = 'тахикардия (> 90 уд/мин)'
    else:
        hr_status = 'норма (60-90 уд/мин)'
    
    rhythm['ЧСС'] = {
        'value': hr,
        'status': hr_status,
        'norm': '60-90 уд/мин'
    }
    
    # Регулярность
    if rr_median > 0:
        reg = rr_std / rr_median
        rhythm['Регулярность'] = {
            'value_pct': reg * 100,
            'status': 'регулярный (≤ 10%)' if reg <= 0.1 else 'нерегулярный (> 10%)'
        }
    
    # Водитель ритма
    if 'P' in waves:
        is_sinus = waves['P']['amplitude_mv'] > 0
        rhythm['Водитель ритма'] = {
            'status': 'синусовый' if is_sinus else 'несинусовый',
            'признак': 'P положительный во II отведении' if is_sinus else 'P отрицательный/отсутствует'
        }
    
    return rhythm