"""
Библиотека для анализа ЭКГ прибора EC12T-01-R-D
"""

from .parser import ECGParser
from .norms import ECG_NORMS
from .preprocessing import preprocess_ecg
from .detector import detect_waves
from .intervals import measure_intervals, correct_qt
from .rhythm import analyze_rhythm
from .axis import determine_axis
from .diagnostics import ECGDiagnostics
from .report import generate_report

