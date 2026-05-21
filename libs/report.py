"""
Формирование врачебного заключения
"""


def generate_report(ecg, rhythm, intervals, waves, axis, diagnostics):
    """Генерирует структурированный отчёт"""
    report = {
        'patient': {
            'name': ecg.patient_fio or '—',
            'code': ecg.patient_code or '—',
            'birth_date': str(ecg.patient_birth_date) if ecg.patient_birth_date else '—',
            'sex': ecg.patient_sex or '—',
            'height': ecg.patient_height,
            'weight': ecg.patient_weight,
            'bp': f"{ecg.patient_bp_sys}/{ecg.patient_bp_dia}" if ecg.patient_bp_sys else '—',
        },
        'record': {
            'device': ecg.device,
            'ekg_number': ecg.ekg_number,
            'datetime': ecg.datetime.strftime('%d.%m.%Y %H:%M:%S') if ecg.datetime else '—',
            'doctor': ecg.doctor or '—',
            'institution': ecg.institution or '—',
            'speed': f"{ecg.speed_mm_s} мм/с",
            'gain': f"{ecg.gain_mm_mv} мм/мВ",
            'lead_system': ecg.LEAD_SYSTEMS.get(ecg.lead_system_code, '—'),
            'channels': ecg.num_channels,
            'duration': f"{len(ecg.channels_data[0])/ecg.sample_rate:.1f} сек",
        },
        'rhythm': rhythm,
        'intervals': intervals,
        'waves': waves,
        'axis': axis,
        'diagnostics': diagnostics,
    }
    return report


def print_report(report):
    """Вывод отчёта в консоль"""
    print("\n" + "=" * 65)
    print("  ЭЛЕКТРОКАРДИОГРАФИЧЕСКОЕ ЗАКЛЮЧЕНИЕ")
    print("=" * 65)
    
    # Пациент
    p = report['patient']
    print(f"\n  Пациент: {p['name']}")
    if p['birth_date'] != '—':
        print(f"  Дата рождения: {p['birth_date']}")
    if p['sex'] != '—':
        print(f"  Пол: {p['sex']}")
    
    # Запись
    r = report['record']
    print(f"\n  ЭКГ №{r['ekg_number']} от {r['datetime']}")
    print(f"  Врач: {r['doctor']}")
    print(f"  Скорость: {r['speed']}, Усиление: {r['gain']}")
    print(f"  Система отведений: {r['lead_system']}")
    print(f"  Длительность: {r['duration']}")
    
    # Ритм
    rhythm = report['rhythm']
    print(f"\n  РИТМ:")
    for key, val in rhythm.items():
        print(f"  {key}: {val['status']}")
    
    # Интервалы
    intervals = report['intervals']
    print(f"\n  ИНТЕРВАЛЫ:")
    for name in ['PQ', 'QRS', 'QT', 'RR']:
        if name in intervals:
            inv = intervals[name]
            print(f"  {name}: {inv['value_ms']:.0f} мс (норма: {inv['norm']}) — {inv['status']}")
    
    # QTc
    if 'QTc' in intervals:
        qtc = intervals['QTc']
        print(f"\n  КОРРИГИРОВАННЫЙ QT (норма: {qtc['norm']}):")
        for method in ['bazett', 'fridericia', 'framingham']:
            m = qtc[method]
            print(f"  {m['formula']}: {m['value_ms']:.0f} мс — {m['status']}")
        print(f"  💡 {qtc['recommendation']}")
    
    # ЭОС
    axis = report['axis']
    if axis and axis.get('angle') is not None:
        print(f"\n  ЭОС: {axis['status']}")
        print(f"  Угол альфа: {axis['angle']}° ({axis['position']})")
    
    # Зубцы
    waves = report['waves']
    if waves:
        print(f"\n  ЗУБЦЫ (амплитуды):")
        for name in ['P', 'Q', 'R', 'S', 'T']:
            if name in waves:
                w = waves[name]
                print(f"  {name}: {w['amplitude_mv']:.2f} мВ", end="")
                if 'position_ms' in w:
                    print(f" (позиция {w['position_ms']:.0f} мс от R)", end="")
                print()
    
    # Диагностика
    diag = report['diagnostics']
    if diag.urgent_findings:
        print(f"\n  🚨 КРИТИЧЕСКИЕ НАХОДКИ:")
        for f in diag.urgent_findings:
            print(f"  {f}")
    
    if diag.diagnoses:
        print(f"\n  ДИАГНОСТИЧЕСКОЕ ЗАКЛЮЧЕНИЕ:")
        for d in diag.diagnoses:
            print(f"  {d['severity']} [{d['category']}] {d['diagnosis']}")
            print(f"     Критерий: {d['criteria']}")
    else:
        print(f"\n  ✅ Патологических признаков не выявлено")
    
    print("\n" + "─" * 65)
    print("  НОРМЫ: PQ 120-200 мс | QRS 60-100 мс | QT 310-400 мс")
    print("  ЧСС 60-90 уд/мин | Ритм синусовый | ЭОС 30-70°")
    print("  ВАЖНО: Заключение носит предварительный характер.")
    print("=" * 65)