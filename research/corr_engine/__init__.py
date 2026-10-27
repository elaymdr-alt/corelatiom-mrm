# Correlation Engine Package
# Version: 1.1.0
# Author: Generated from Phase-03 Architecture

"""
Correlation Engine Package

This package implements the core correlation engine components for the Correlation Engine EA.
It includes:
- correlation.py: Correlation calculation methods (Pearson, Spearman, Kendall, EWMA, DCC)
- regime.py: Market regime detection
- clustering.py: Symbol clustering algorithms
- validation.py: Validation and testing utilities
"""

from .correlation import CorrelationCalculator
from .regime import RegimeDetector
from .clustering import ClusterEngine
from .validation import ValidationUtils

__all__ = [
    'CorrelationCalculator',
    'RegimeDetector', 
    'ClusterEngine',
    'ValidationUtils'
]

__version__ = "1.1.0"