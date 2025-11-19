"""
Audio Quality Analyzer

Analyzes audio quality metrics including SNR, volume, clarity, and clipping detection.
Provides recommendations for optimal audio quality for Whisper transcription.
"""

import numpy as np
from typing import Dict, List
import warnings

try:
    import pyloudnorm as pyln
    PYLOUDNORM_AVAILABLE = True
except ImportError:
    PYLOUDNORM_AVAILABLE = False
    warnings.warn("pyloudnorm not available. Volume analysis will use RMS fallback.")


class AudioQualityAnalyzer:
    """Analyzes audio quality for optimal speech recognition"""
    
    def __init__(
        self,
        min_snr_db: float = 10.0,
        min_volume_db: float = -30.0,
        max_volume_db: float = -3.0,
        min_clarity_score: float = 60.0
    ):
        """
        Initialize Audio Quality Analyzer
        
        Args:
            min_snr_db: Minimum acceptable Signal-to-Noise Ratio in dB
            min_volume_db: Minimum acceptable volume in dB
            max_volume_db: Maximum volume before clipping warning
            min_clarity_score: Minimum clarity score (0-100)
        """
        self.min_snr_db = min_snr_db
        self.min_volume_db = min_volume_db
        self.max_volume_db = max_volume_db
        self.min_clarity_score = min_clarity_score
    
    def analyze_quality(self, audio: np.ndarray, sr: int = 16000) -> Dict:
        """
        Perform comprehensive audio quality analysis
        
        Args:
            audio: Audio signal as numpy array (float32, [-1.0, 1.0])
            sr: Sample rate in Hz
            
        Returns:
            Dictionary with quality metrics and recommendations
        """
        if audio.size == 0:
            return self._empty_result()
        
        # Ensure float32
        audio = audio.astype(np.float32)
        
        # Calculate all metrics
        snr_db = self._calculate_snr(audio, sr)
        volume_db = self._calculate_volume(audio, sr)
        clarity_score = self._calculate_clarity(audio, sr)
        clipping_detected = self._detect_clipping(audio)
        noise_level = self._estimate_noise_level(audio, sr)
        
        # Determine if audio is optimal
        optimal = (
            snr_db >= self.min_snr_db and
            self.min_volume_db <= volume_db <= self.max_volume_db and
            clarity_score >= self.min_clarity_score and
            not clipping_detected
        )
        
        # Generate recommendations
        recommendations = self._generate_recommendations(
            snr_db, volume_db, clarity_score, clipping_detected, noise_level
        )
        
        # Determine primary issue
        primary_issue = self._identify_primary_issue(
            snr_db, volume_db, clarity_score, clipping_detected
        )
        
        return {
            "snr_db": round(snr_db, 2),
            "volume_db": round(volume_db, 2),
            "clarity_score": round(clarity_score, 2),
            "clipping_detected": clipping_detected,
            "background_noise_level": round(noise_level, 3),
            "optimal_for_recognition": optimal,
            "recommendations": recommendations,
            "primary_issue": primary_issue
        }
    
    def _calculate_snr(self, audio: np.ndarray, sr: int) -> float:
        """
        Calculate Signal-to-Noise Ratio in dB
        
        Uses spectral subtraction approach:
        - Assumes first/last 10% of audio is primarily noise
        - Measures signal power in middle 80%
        - Returns ratio in dB
        """
        # Estimate noise from beginning and end segments
        noise_duration = int(0.1 * len(audio))  # 10% from each end
        if noise_duration < 100:
            noise_duration = min(100, len(audio) // 4)
        
        noise_segment = np.concatenate([
            audio[:noise_duration],
            audio[-noise_duration:]
        ])
        
        # Signal is the middle portion
        signal_start = noise_duration
        signal_end = len(audio) - noise_duration
        if signal_end <= signal_start:
            signal_segment = audio
        else:
            signal_segment = audio[signal_start:signal_end]
        
        # Calculate power
        signal_power = np.mean(signal_segment ** 2)
        noise_power = np.mean(noise_segment ** 2)
        
        # Avoid division by zero
        if noise_power < 1e-10:
            noise_power = 1e-10
        
        # SNR in dB
        snr = 10 * np.log10(signal_power / noise_power)
        
        # Clamp to reasonable range
        return np.clip(snr, -20, 60)
    
    def _calculate_volume(self, audio: np.ndarray, sr: int) -> float:
        """
        Calculate audio loudness in dB
        
        Uses EBU R128 standard if pyloudnorm available,
        otherwise falls back to RMS calculation
        """
        if PYLOUDNORM_AVAILABLE and sr in [16000, 44100, 48000]:
            try:
                meter = pyln.Meter(sr)
                loudness = meter.integrated_loudness(audio)
                # Handle inf values
                if not np.isfinite(loudness):
                    loudness = -100.0
                return loudness
            except Exception:
                pass  # Fallback to RMS
        
        # Fallback: RMS-based volume
        rms = np.sqrt(np.mean(audio ** 2))
        if rms < 1e-10:
            return -100.0
        
        db = 20 * np.log10(rms)
        return db
    
    def _calculate_clarity(self, audio: np.ndarray, sr: int) -> float:
        """
        Calculate voice clarity score (0-100)
        
        Based on:
        1. Spectral clarity (energy distribution)
        2. Zero-crossing rate
        3. Dynamic range
        """
        scores = []
        
        # 1. Spectral clarity (voice band 300-3000 Hz)
        from scipy import signal as sp_signal
        f, Pxx = sp_signal.welch(audio, sr, nperseg=min(2048, len(audio)))
        
        voice_band_mask = (f >= 300) & (f <= 3000)
        total_band_mask = (f >= 50) & (f <= 8000)
        
        voice_energy = np.sum(Pxx[voice_band_mask])
        total_energy = np.sum(Pxx[total_band_mask])
        
        if total_energy > 0:
            spectral_clarity = (voice_energy / total_energy) * 100
            scores.append(spectral_clarity)
        
        # 2. Zero-crossing rate (should be moderate for speech)
        zcr = np.sum(np.abs(np.diff(np.sign(audio)))) / (2 * len(audio))
        # Optimal ZCR for speech is 0.05-0.20
        zcr_score = 100 * (1 - abs(zcr - 0.125) / 0.125)
        zcr_score = np.clip(zcr_score, 0, 100)
        scores.append(zcr_score)
        
        # 3. Dynamic range (speech should have variation)
        peak = np.max(np.abs(audio))
        rms = np.sqrt(np.mean(audio ** 2))
        if rms > 1e-10:
            crest_factor = peak / rms
            # Good speech has crest factor 4-10
            dynamic_score = 100 * (1 - abs(crest_factor - 6) / 6)
            dynamic_score = np.clip(dynamic_score, 0, 100)
            scores.append(dynamic_score)
        
        # Average all scores
        if scores:
            return np.mean(scores)
        return 50.0  # Neutral score if no metrics available
    
    def _detect_clipping(self, audio: np.ndarray, threshold: float = 0.99) -> bool:
        """
        Detect if audio is clipping (distortion)
        
        Args:
            audio: Audio signal
            threshold: Amplitude threshold for clipping detection
            
        Returns:
            True if clipping detected
        """
        # Count samples near maximum amplitude
        max_val = np.max(np.abs(audio))
        if max_val < threshold:
            return False
        
        # Count how many samples are at max
        clipped_samples = np.sum(np.abs(audio) >= threshold)
        clipped_ratio = clipped_samples / len(audio)
        
        # If more than 0.1% of samples are clipped, consider it clipping
        return clipped_ratio > 0.001
    
    def _estimate_noise_level(self, audio: np.ndarray, sr: int) -> float:
        """
        Estimate background noise level (0-1)
        
        Uses minimum statistics approach
        """
        # Frame the audio
        frame_length = int(0.025 * sr)  # 25ms frames
        hop_length = int(0.010 * sr)    # 10ms hop
        
        if len(audio) < frame_length:
            return np.std(audio)
        
        # Calculate RMS per frame
        frames = []
        for i in range(0, len(audio) - frame_length, hop_length):
            frame = audio[i:i+frame_length]
            frame_rms = np.sqrt(np.mean(frame ** 2))
            frames.append(frame_rms)
        
        if not frames:
            return np.std(audio)
        
        frames = np.array(frames)
        
        # Noise floor is estimated as the 10th percentile
        noise_floor = np.percentile(frames, 10)
        
        return float(noise_floor)
    
    def _generate_recommendations(
        self,
        snr_db: float,
        volume_db: float,
        clarity_score: float,
        clipping_detected: bool,
        noise_level: float
    ) -> List[str]:
        """Generate user-friendly recommendations"""
        recommendations = []
        
        if snr_db < self.min_snr_db:
            recommendations.append("Suara latar belakang terlalu keras. Cari tempat lebih tenang.")
        
        if volume_db < self.min_volume_db:
            recommendations.append("Suara terlalu pelan. Dekatkan mikrofon ke mulut atau bicara lebih keras.")
        
        if volume_db > self.max_volume_db:
            recommendations.append("Suara terlalu keras. Jauhkan sedikit mikrofon atau bicara lebih pelan.")
        
        if clipping_detected:
            recommendations.append("Audio mengalami distorsi. Kurangi volume input mikrofon.")
        
        if clarity_score < self.min_clarity_score:
            recommendations.append("Artikulasi kurang jelas. Bicara lebih pelan dan jelas.")
        
        if noise_level > 0.05:
            recommendations.append("Matikan kipas atau AC jika memungkinkan.")
        
        if not recommendations:
            recommendations.append("Kualitas audio bagus! Lanjutkan.")
        
        return recommendations
    
    def _identify_primary_issue(
        self,
        snr_db: float,
        volume_db: float,
        clarity_score: float,
        clipping_detected: bool
    ) -> str:
        """Identify the most critical issue"""
        if clipping_detected:
            return "clipping"
        
        if volume_db < self.min_volume_db:
            return "volume_too_low"
        
        if volume_db > self.max_volume_db:
            return "volume_too_high"
        
        if snr_db < self.min_snr_db:
            return "background_noise"
        
        if clarity_score < self.min_clarity_score:
            return "poor_clarity"
        
        return "optimal"
    
    def _empty_result(self) -> Dict:
        """Return empty/error result"""
        return {
            "snr_db": 0.0,
            "volume_db": -100.0,
            "clarity_score": 0.0,
            "clipping_detected": False,
            "background_noise_level": 0.0,
            "optimal_for_recognition": False,
            "recommendations": ["Audio kosong atau tidak valid"],
            "primary_issue": "empty_audio"
        }
