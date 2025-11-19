"""
Makharij Analyzer

Analyzes pronunciation points (Makharij) for Arabic letters.
Each letter has specific frequency characteristics based on where it's pronounced:
- Throat letters (ء، ه، ع، ح، غ، خ): Low frequencies
- Tongue base (ق، ك): Mid frequencies
- Tongue middle (ج، ش، ي): Mid-high frequencies
- Tongue tip (ل، ن، ر): High frequencies
- Lips (ف، ب، م، و): Low-mid frequencies
- Teeth/gums (ظ، ذ، ث، ز، س، ص، ض، ط، د، ت): High frequencies
"""

import numpy as np
from typing import Dict, List, Optional
import warnings

try:
    from scipy import signal as sp_signal
    from scipy.fft import fft, fftfreq
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False
    warnings.warn("scipy not available. Makharij analysis will not work.")

try:
    import parselmouth
    from parselmouth.praat import call
    PRAAT_AVAILABLE = True
except ImportError:
    PRAAT_AVAILABLE = False
    warnings.warn("parselmouth (Praat) not available. Formant analysis will be limited.")


class MakhrijAnalyzer:
    """Analyze pronunciation points for Arabic letters"""
    
    def __init__(self):
        """Initialize Makharij Analyzer with letter groups and frequency ranges"""
        self.makharij_groups = {
            "throat": {
                "name": "Huruf Halqi (dari tenggorokan)",
                "letters": ["ء", "ه", "ع", "ح", "غ", "خ"],
                "freq_range_hz": (150, 400),
                "formant1_range": (300, 600)
            },
            "tongue_base": {
                "name": "Huruf Lisan (pangkal lidah)",
                "letters": ["ق", "ك"],
                "freq_range_hz": (800, 1500),
                "formant1_range": (600, 900),
                "formant2_range": (1200, 1800)
            },
            "tongue_middle": {
                "name": "Huruf Syajari (tengah lidah)",
                "letters": ["ج", "ش", "ي"],
                "freq_range_hz": (1500, 3000),
                "formant1_range": (300, 500),
                "formant2_range": (2000, 2800)
            },
            "tongue_tip": {
                "name": "Huruf Nit'i (ujung lidah)",
                "letters": ["ل", "ن", "ر"],
                "freq_range_hz": (2000, 4000),
                "formant1_range": (350, 550),
                "formant2_range": (1500, 2200)
            },
            "lips": {
                "name": "Huruf Syafawi (bibir)",
                "letters": ["ف", "ب", "م", "و"],
                "freq_range_hz": (200, 800),
                "formant1_range": (300, 600),
                "formant2_range": (800, 1200)
            },
            "teeth_gums": {
                "name": "Huruf Asnani/Litsawi (gigi/gusi)",
                "letters": ["ظ", "ذ", "ث", "ز", "س", "ص", "ض", "ط", "د", "ت"],
                "freq_range_hz": (3000, 8000),
                "formant1_range": (300, 600),
                "formant2_range": (1800, 2800)
            }
        }
        
        # Create reverse mapping: letter -> group
        self.letter_to_group = {}
        for group_name, group_info in self.makharij_groups.items():
            for letter in group_info["letters"]:
                self.letter_to_group[letter] = group_name
    
    def analyze_makharij(
        self,
        audio: np.ndarray,
        transcription: str,
        sr: int = 16000
    ) -> Dict:
        """
        Analyze Makharij (pronunciation points) for transcribed text
        
        Args:
            audio: Audio signal
            transcription: Transcribed Arabic text
            sr: Sample rate
            
        Returns:
            Dictionary with Makharij analysis results
        """
        if not SCIPY_AVAILABLE:
            return self._minimal_result()
        
        if audio.size == 0 or not transcription:
            return self._minimal_result()
        
        # Simplified: Analyze overall audio for now
        # Real implementation would need audio-text alignment per letter
        
        results = {
            "total_letters": len(transcription),
            "analyzed_letters": 0,
            "correct_makharij": 0,
            "incorrect_makharij": 0,
            "accuracy_percentage": 0.0,
            "details": [],
            "group_summary": {}
        }
        
        # Analyze audio spectral characteristics
        dominant_freq = self._get_dominant_frequency(audio, sr)
        formants = self._extract_formants(audio, sr) if PRAAT_AVAILABLE else []
        
        # Analyze each letter in transcription
        for i, letter in enumerate(transcription):
            # Skip diacritics and non-letters
            if letter in [" ", "ّ", "ْ", "َ", "ِ", "ُ", "ً", "ٍ", "ٌ", "ٰ", "ٓ", "ٔ", "\u200c", "\u200d"]:
                continue
            
            makharij_group = self._find_makharij_group(letter)
            if not makharij_group:
                continue
            
            results["analyzed_letters"] += 1
            
            # Check if dominant frequency matches expected range
            is_correct = self._validate_frequency(
                dominant_freq,
                makharij_group,
                formants
            )
            
            if is_correct:
                results["correct_makharij"] += 1
            else:
                results["incorrect_makharij"] += 1
            
            # Add detail
            results["details"].append({
                "letter": letter,
                "position": i,
                "makharij_group": makharij_group["name"],
                "expected_freq_range_hz": makharij_group["freq_range_hz"],
                "measured_freq_hz": round(dominant_freq, 2),
                "is_correct": is_correct,
                "feedback": self._generate_feedback(letter, is_correct, makharij_group)
            })
            
            # Group summary
            group_name = self._get_group_name_by_letter(letter)
            if group_name not in results["group_summary"]:
                results["group_summary"][group_name] = {"correct": 0, "total": 0}
            results["group_summary"][group_name]["total"] += 1
            if is_correct:
                results["group_summary"][group_name]["correct"] += 1
        
        # Calculate accuracy
        if results["analyzed_letters"] > 0:
            results["accuracy_percentage"] = round(
                (results["correct_makharij"] / results["analyzed_letters"]) * 100, 2
            )
        
        return results
    
    def _find_makharij_group(self, letter: str) -> Optional[Dict]:
        """Find which Makharij group a letter belongs to"""
        group_name = self.letter_to_group.get(letter)
        if group_name:
            return self.makharij_groups[group_name]
        return None
    
    def _get_group_name_by_letter(self, letter: str) -> str:
        """Get group name for a letter"""
        return self.letter_to_group.get(letter, "unknown")
    
    def _get_dominant_frequency(self, audio: np.ndarray, sr: int) -> float:
        """
        Find dominant frequency using FFT
        
        Args:
            audio: Audio signal
            sr: Sample rate
            
        Returns:
            Dominant frequency in Hz
        """
        if not SCIPY_AVAILABLE:
            return 0.0
        
        # Apply window
        window = np.hanning(len(audio))
        audio_windowed = audio * window
        
        # FFT
        spectrum = np.abs(fft(audio_windowed))
        freqs = fftfreq(len(audio), 1/sr)
        
        # Only positive frequencies
        positive_mask = freqs > 0
        freqs = freqs[positive_mask]
        spectrum = spectrum[positive_mask]
        
        # Find peak in speech range (100-8000 Hz)
        speech_mask = (freqs >= 100) & (freqs <= 8000)
        if not np.any(speech_mask):
            return 0.0
        
        speech_freqs = freqs[speech_mask]
        speech_spectrum = spectrum[speech_mask]
        
        if len(speech_spectrum) == 0:
            return 0.0
        
        dominant_idx = np.argmax(speech_spectrum)
        dominant_freq = speech_freqs[dominant_idx]
        
        return float(dominant_freq)
    
    def _extract_formants(self, audio: np.ndarray, sr: int) -> List[float]:
        """
        Extract formants using Praat
        
        Formants are resonant frequencies of the vocal tract
        Important for identifying vowels and some consonants
        
        Args:
            audio: Audio signal
            sr: Sample rate
            
        Returns:
            List of formant frequencies [F1, F2, F3, ...]
        """
        if not PRAAT_AVAILABLE:
            return []
        
        try:
            # Create Praat Sound object
            sound = parselmouth.Sound(audio, sampling_frequency=sr)
            
            # Extract formants
            formant = sound.to_formant_burg()
            
            # Get formants at middle of audio
            time_point = sound.duration / 2
            
            formants = []
            for i in range(1, 4):  # F1, F2, F3
                f = formant.get_value_at_time(i, time_point)
                if f is not None and not np.isnan(f):
                    formants.append(f)
            
            return formants
        except Exception as e:
            warnings.warn(f"Formant extraction failed: {e}")
            return []
    
    def _validate_frequency(
        self,
        measured_freq: float,
        makharij_group: Dict,
        formants: List[float]
    ) -> bool:
        """
        Validate if measured frequency matches expected range
        
        Args:
            measured_freq: Measured dominant frequency
            makharij_group: Expected Makharij group info
            formants: Extracted formants (if available)
            
        Returns:
            True if frequency is within acceptable range
        """
        expected_range = makharij_group["freq_range_hz"]
        
        # Check dominant frequency
        if expected_range[0] <= measured_freq <= expected_range[1]:
            return True
        
        # If formants available, check formant ranges
        if formants and len(formants) >= 2:
            f1_range = makharij_group.get("formant1_range")
            f2_range = makharij_group.get("formant2_range")
            
            if f1_range and f1_range[0] <= formants[0] <= f1_range[1]:
                return True
            
            if f2_range and len(formants) >= 2 and f2_range[0] <= formants[1] <= f2_range[1]:
                return True
        
        # Tolerance: allow ±30% deviation
        tolerance = 0.3
        lower_bound = expected_range[0] * (1 - tolerance)
        upper_bound = expected_range[1] * (1 + tolerance)
        
        return lower_bound <= measured_freq <= upper_bound
    
    def _generate_feedback(
        self,
        letter: str,
        is_correct: bool,
        makharij_group: Dict
    ) -> str:
        """Generate user-friendly feedback"""
        if is_correct:
            return f"Bagus! Huruf '{letter}' diucapkan dengan benar dari {makharij_group['name']}"
        else:
            return f"Perhatikan pengucapan '{letter}'. Pastikan dari {makharij_group['name']}"
    
    def _minimal_result(self) -> Dict:
        """Return minimal result when libraries not available"""
        return {
            "total_letters": 0,
            "analyzed_letters": 0,
            "correct_makharij": 0,
            "incorrect_makharij": 0,
            "accuracy_percentage": 0.0,
            "details": [],
            "group_summary": {},
            "message": "Makharij analysis tidak tersedia (libraries not installed)"
        }
    
    def get_letter_info(self, letter: str) -> Optional[Dict]:
        """
        Get Makharij information for a specific letter
        
        Args:
            letter: Arabic letter
            
        Returns:
            Dictionary with letter's Makharij info
        """
        makharij_group = self._find_makharij_group(letter)
        if not makharij_group:
            return None
        
        return {
            "letter": letter,
            "group": self._get_group_name_by_letter(letter),
            "group_name": makharij_group["name"],
            "letters_in_group": makharij_group["letters"],
            "expected_freq_range_hz": makharij_group["freq_range_hz"],
            "formant1_range": makharij_group.get("formant1_range"),
            "formant2_range": makharij_group.get("formant2_range")
        }
