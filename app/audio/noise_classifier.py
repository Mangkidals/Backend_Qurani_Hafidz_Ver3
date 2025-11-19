"""
Noise Classifier

Classifies different types of background noise to provide specific recommendations.
Identifies:
- Fan/AC noise (constant low-frequency hum)
- Traffic noise (low-frequency rumble)
- Background voices (multiple formants)
- Background music
- Wind noise
"""

import numpy as np
from typing import Dict
import warnings

try:
    from scipy import signal as sp_signal
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False
    warnings.warn("scipy not available. Noise classification will be limited.")


class NoiseClassifier:
    """Classify background noise types for specific user feedback"""
    
    def __init__(self):
        """Initialize Noise Classifier"""
        self.noise_types = {
            "fan_ac": "Suara kipas atau AC",
            "traffic": "Suara kendaraan/jalanan",
            "voices": "Suara orang lain berbicara",
            "music": "Musik latar belakang",
            "wind": "Suara angin/desisan",
            "unknown": "Noise tidak teridentifikasi"
        }
    
    def classify_noise(self, audio: np.ndarray, sr: int = 16000) -> Dict:
        """
        Classify background noise types
        
        Args:
            audio: Audio signal
            sr: Sample rate
            
        Returns:
            Dictionary with noise type scores and recommendations
        """
        if not SCIPY_AVAILABLE or audio.size == 0:
            return self._empty_result()
        
        # Calculate scores for each noise type
        scores = {
            "fan_ac": self._detect_fan_noise(audio, sr),
            "traffic": self._detect_traffic_noise(audio, sr),
            "voices": self._detect_background_voices(audio, sr),
            "music": self._detect_music(audio, sr),
            "wind": self._detect_wind_noise(audio, sr)
        }
        
        # Find dominant noise type
        dominant_noise = max(scores.items(), key=lambda x: x[1])
        dominant_type = dominant_noise[0] if dominant_noise[1] > 0.3 else "unknown"
        
        # Generate recommendation
        recommendation = self._generate_recommendation(dominant_type, scores)
        
        return {
            "noise_types": scores,
            "dominant_noise": dominant_type,
            "dominant_noise_name": self.noise_types[dominant_type],
            "confidence": round(dominant_noise[1], 3),
            "recommendation": recommendation
        }
    
    def _detect_fan_noise(self, audio: np.ndarray, sr: int) -> float:
        """
        Detect fan/AC noise (constant low-frequency hum around 50-120 Hz)
        
        Characteristics:
        - Strong narrow-band energy at 50-120 Hz
        - Very consistent over time (low variance)
        - Often harmonics at multiples (100Hz, 150Hz)
        """
        try:
            # Compute spectrogram
            f, t, Sxx = sp_signal.spectrogram(audio, sr, nperseg=2048)
            
            # Focus on low-frequency band (50-120 Hz)
            low_freq_mask = (f >= 50) & (f <= 120)
            low_freq_energy = np.mean(Sxx[low_freq_mask, :], axis=0)
            
            # Check consistency (fan noise is very steady)
            if len(low_freq_energy) > 0:
                consistency = 1.0 - (np.std(low_freq_energy) / (np.mean(low_freq_energy) + 1e-6))
                consistency = np.clip(consistency, 0, 1)
            else:
                consistency = 0
            
            # Check relative energy in low-freq band
            total_energy = np.mean(Sxx)
            low_freq_avg = np.mean(low_freq_energy)
            relative_energy = low_freq_avg / (total_energy + 1e-6)
            
            # Combine metrics
            score = 0.6 * consistency + 0.4 * np.clip(relative_energy * 5, 0, 1)
            
            return float(score)
        except Exception:
            return 0.0
    
    def _detect_traffic_noise(self, audio: np.ndarray, sr: int) -> float:
        """
        Detect traffic noise (low-frequency rumble, somewhat variable)
        
        Characteristics:
        - Broad low-frequency energy (50-300 Hz)
        - Moderate variability (unlike fan)
        - No clear harmonic structure
        """
        try:
            f, t, Sxx = sp_signal.spectrogram(audio, sr, nperseg=2048)
            
            # Traffic noise band (50-300 Hz)
            traffic_mask = (f >= 50) & (f <= 300)
            traffic_energy = np.mean(Sxx[traffic_mask, :], axis=0)
            
            # Check variability (traffic varies more than fan)
            if len(traffic_energy) > 0:
                variability = np.std(traffic_energy) / (np.mean(traffic_energy) + 1e-6)
                # Traffic has moderate variability (0.2-0.8)
                variability_score = 1.0 - abs(variability - 0.5) / 0.5
                variability_score = np.clip(variability_score, 0, 1)
            else:
                variability_score = 0
            
            # Check energy level
            total_energy = np.mean(Sxx)
            traffic_avg = np.mean(traffic_energy)
            relative_energy = traffic_avg / (total_energy + 1e-6)
            
            score = 0.5 * variability_score + 0.5 * np.clip(relative_energy * 4, 0, 1)
            
            return float(score)
        except Exception:
            return 0.0
    
    def _detect_background_voices(self, audio: np.ndarray, sr: int) -> float:
        """
        Detect background voices (multiple formants, speech-like patterns)
        
        Characteristics:
        - Energy in voice band (300-3000 Hz)
        - Multiple formants (peaks)
        - Moderate temporal variation
        """
        try:
            f, t, Sxx = sp_signal.spectrogram(audio, sr, nperseg=1024)
            
            # Voice frequency band
            voice_mask = (f >= 300) & (f <= 3000)
            voice_energy = Sxx[voice_mask, :]
            
            # Count formant-like peaks in spectrum
            avg_spectrum = np.mean(voice_energy, axis=1)
            if len(avg_spectrum) > 10:
                # Find peaks
                from scipy.signal import find_peaks
                peaks, _ = find_peaks(avg_spectrum, height=np.max(avg_spectrum) * 0.3)
                num_peaks = len(peaks)
                
                # Speech typically has 2-4 formants
                peak_score = min(num_peaks / 3.0, 1.0)
            else:
                peak_score = 0
            
            # Check temporal variation (voices have rhythm)
            voice_energy_time = np.mean(voice_energy, axis=0)
            if len(voice_energy_time) > 0:
                variation = np.std(voice_energy_time) / (np.mean(voice_energy_time) + 1e-6)
                variation_score = np.clip(variation, 0, 1)
            else:
                variation_score = 0
            
            score = 0.6 * peak_score + 0.4 * variation_score
            
            return float(score)
        except Exception:
            return 0.0
    
    def _detect_music(self, audio: np.ndarray, sr: int) -> float:
        """
        Detect background music
        
        Characteristics:
        - Harmonic structure (regular frequency patterns)
        - Broad frequency range
        - Rhythmic temporal pattern
        """
        try:
            f, t, Sxx = sp_signal.spectrogram(audio, sr, nperseg=2048)
            
            # Music spans wide frequency range
            low_band = (f >= 100) & (f <= 500)
            mid_band = (f >= 500) & (f <= 2000)
            high_band = (f >= 2000) & (f <= 8000)
            
            low_energy = np.mean(Sxx[low_band, :])
            mid_energy = np.mean(Sxx[mid_band, :])
            high_energy = np.mean(Sxx[high_band, :])
            
            # Music has energy across all bands
            total = low_energy + mid_energy + high_energy
            if total > 1e-10:
                balance = 1.0 - np.std([low_energy, mid_energy, high_energy]) / total
                balance = np.clip(balance, 0, 1)
            else:
                balance = 0
            
            # Check rhythmic pattern (music has regular tempo)
            energy_time = np.mean(Sxx, axis=0)
            if len(energy_time) > 10:
                # Autocorrelation to detect rhythm
                autocorr = np.correlate(energy_time, energy_time, mode='same')
                autocorr = autocorr[len(autocorr)//2:]
                if len(autocorr) > 1:
                    rhythm_score = (np.max(autocorr[1:]) / autocorr[0]) if autocorr[0] > 0 else 0
                    rhythm_score = np.clip(rhythm_score, 0, 1)
                else:
                    rhythm_score = 0
            else:
                rhythm_score = 0
            
            score = 0.5 * balance + 0.5 * rhythm_score
            
            return float(score)
        except Exception:
            return 0.0
    
    def _detect_wind_noise(self, audio: np.ndarray, sr: int) -> float:
        """
        Detect wind/breath noise (wideband, chaotic)
        
        Characteristics:
        - Wideband noise (no clear peaks)
        - High variability
        - Strong high-frequency component
        """
        try:
            f, t, Sxx = sp_signal.spectrogram(audio, sr, nperseg=1024)
            
            # Wind noise is wideband
            high_freq_mask = (f >= 2000) & (f <= 8000)
            high_freq_energy = np.mean(Sxx[high_freq_mask, :])
            
            total_energy = np.mean(Sxx)
            if total_energy > 1e-10:
                high_freq_ratio = high_freq_energy / total_energy
            else:
                high_freq_ratio = 0
            
            # Check spectral flatness (wind is flat/noisy)
            avg_spectrum = np.mean(Sxx, axis=1)
            if len(avg_spectrum) > 0 and np.max(avg_spectrum) > 1e-10:
                flatness = np.min(avg_spectrum) / np.max(avg_spectrum)
            else:
                flatness = 0
            
            score = 0.6 * high_freq_ratio * 3 + 0.4 * flatness
            score = np.clip(score, 0, 1)
            
            return float(score)
        except Exception:
            return 0.0
    
    def _generate_recommendation(self, dominant_type: str, scores: Dict) -> str:
        """Generate specific recommendation based on noise type"""
        recommendations = {
            "fan_ac": "Matikan kipas atau AC jika memungkinkan, atau pindah ke ruangan lain.",
            "traffic": "Tutup jendela atau pindah ke ruangan yang lebih jauh dari jalan.",
            "voices": "Cari tempat lebih sepi, atau minta orang lain untuk diam sebentar.",
            "music": "Matikan musik latar belakang.",
            "wind": "Pindah ke tempat tertutup, atau lindungi mikrofon dari angin.",
            "unknown": "Cari tempat lebih tenang untuk rekaman optimal."
        }
        
        return recommendations.get(dominant_type, recommendations["unknown"])
    
    def _empty_result(self) -> Dict:
        """Return empty result"""
        return {
            "noise_types": {
                "fan_ac": 0.0,
                "traffic": 0.0,
                "voices": 0.0,
                "music": 0.0,
                "wind": 0.0
            },
            "dominant_noise": "unknown",
            "dominant_noise_name": "Tidak terdeteksi",
            "confidence": 0.0,
            "recommendation": "Pastikan lingkungan tenang untuk hasil terbaik."
        }
