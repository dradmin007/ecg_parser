"""
Автоматическая диагностика патологий ЭКГ
"""

import numpy as np
from .norms import DIAGNOSTIC_CRITERIA


class ECGDiagnostics:
    """Диагностика на основе клинических критериев"""
    
    def __init__(self, rhythm, intervals, waves, axis, signal_mv=None, r_peaks=None, fs=None):
        self.rhythm = rhythm
        self.intervals = intervals
        self.waves = waves
        self.axis = axis
        self.hr = rhythm.get('ЧСС', {}).get('value', 75)
        
        # Анализ ST (если передан сигнал)
        self.st_segment = None
        if signal_mv is not None and r_peaks is not None and fs is not None:
            self.st_segment = self._analyze_st(signal_mv, r_peaks, fs)
        
        self.diagnoses = []
        self.urgent_findings = []
        
        self._run()
    
    def _analyze_st(self, signal_mv, r_peaks, fs):
        """Анализ сегмента ST"""
        st_levels = []
        
        for r in r_peaks[1:-1]:
            s_pos = r + int(self.waves.get('S', {}).get('position_ms', 20) / 1000 * fs)
            j_point = s_pos + int(0.02 * fs)
            st_start = j_point + int(0.06 * fs)
            st_end = j_point + int(0.08 * fs)
            
            if st_end < len(signal_mv) and st_start < st_end:
                st_levels.append(np.mean(signal_mv[st_start:st_end]))
        
        if st_levels:
            avg_st = np.median(st_levels)
            return {
                'level_mv': avg_st,
                'level_mm': avg_st * 10,
                'status': 'норма' if abs(avg_st) < 0.1 else 'отклонение'
            }
        return None
    
    def _run(self):
        self._check_rhythm()
        self._check_conduction()
        self._check_ischemia()
        self._check_hypertrophy()
        self._check_arrhythmias()
    
    def _check_rhythm(self):
        if self.hr < 60:
            self.diagnoses.append({
                'category': 'Ритм',
                'diagnosis': 'Синусовая брадикардия',
                'criteria': f'ЧСС = {self.hr:.0f} уд/мин (< 60)',
                'severity': '⚠️' if self.hr < 40 else 'ℹ️'
            })
        elif self.hr > 90:
            self.diagnoses.append({
                'category': 'Ритм',
                'diagnosis': 'Синусовая тахикардия',
                'criteria': f'ЧСС = {self.hr:.0f} уд/мин (> 90)',
                'severity': '⚠️' if self.hr > 120 else 'ℹ️'
            })
    
    def _check_conduction(self):
        if 'PQ' in self.intervals:
            pq = self.intervals['PQ']['value_ms']
            if pq > 300:
                self.diagnoses.append({
                    'category': 'Проводимость',
                    'diagnosis': 'AV-блокада I степени (выраженная)',
                    'criteria': f'PQ = {pq:.0f} мс (> 300 мс)',
                    'severity': '⚠️'
                })
            elif pq > 200:
                self.diagnoses.append({
                    'category': 'Проводимость',
                    'diagnosis': 'AV-блокада I степени',
                    'criteria': f'PQ = {pq:.0f} мс (> 200 мс)',
                    'severity': 'ℹ️'
                })
        
        if 'QRS' in self.intervals:
            qrs = self.intervals['QRS']['value_ms']
            if qrs > 100:
                self.diagnoses.append({
                    'category': 'Проводимость',
                    'diagnosis': 'Внутрижелудочковая блокада',
                    'criteria': f'QRS = {qrs:.0f} мс (> 100 мс)',
                    'severity': '⚠️' if qrs > 120 else 'ℹ️'
                })
    
    def _check_ischemia(self):
        if not self.st_segment:
            return
        
        st_mm = self.st_segment.get('level_mm', 0)
        
        if st_mm < -0.5:
            self.diagnoses.append({
                'category': 'ИБС',
                'diagnosis': 'Ишемия миокарда',
                'criteria': f'Депрессия ST = {st_mm:.1f} мм',
                'severity': '⚠️' if st_mm < -1.0 else 'ℹ️'
            })
        
        if st_mm > 1.0:
            self.diagnoses.append({
                'category': 'ИБС',
                'diagnosis': 'Острый инфаркт миокарда!',
                'criteria': f'Элевация ST = {st_mm:.1f} мм',
                'severity': '🚨 КРИТИЧЕСКАЯ'
            })
            self.urgent_findings.append('🚨 Острый инфаркт миокарда! Немедленная госпитализация!')
    
    def _check_hypertrophy(self):
        if not self.axis:
            return
        
        if self.axis.get('position') == 'отклонение влево':
            self.diagnoses.append({
                'category': 'Гипертрофия',
                'diagnosis': 'Гипертрофия левого желудочка',
                'criteria': f'ЭОС влево ({self.axis.get("angle", "?")}°)',
                'severity': '⚠️'
            })
        
        if self.axis.get('position') == 'отклонение вправо':
            self.diagnoses.append({
                'category': 'Гипертрофия',
                'diagnosis': 'Гипертрофия правого желудочка',
                'criteria': f'ЭОС вправо ({self.axis.get("angle", "?")}°)',
                'severity': '⚠️'
            })
    
    def _check_arrhythmias(self):
        no_p = 'P' not in self.waves or self.waves['P']['amplitude_mv'] < 0.01
        
        irregular = False
        if 'RR' in self.intervals:
            rr_std = self.intervals['RR'].get('std_ms', 0)
            rr_med = self.intervals['RR'].get('value_ms', 800)
            if rr_med > 0:
                irregular = rr_std / rr_med > 0.15
        
        if no_p and irregular:
            self.diagnoses.append({
                'category': 'Аритмия',
                'diagnosis': 'Фибрилляция предсердий',
                'criteria': 'Отсутствие P + нерегулярный RR',
                'severity': '⚠️'
            })
    
    def has_pathology(self):
        return len(self.diagnoses) > 0
    
    def get_urgent(self):
        return self.urgent_findings