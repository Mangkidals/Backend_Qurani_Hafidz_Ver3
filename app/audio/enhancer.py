"""
Audio Enhancer

Provides multi-stage audio enhancement pipeline including:
- Noise reduction using spectral gating
- Volume normalization (EBU R128 standard)
- High-pass filtering
- Voice band enhancement
"""

import numpy as np
from typing import Optional
import warnings

try:
    import noisereduce as nr
    NOISEREDUCE_AVAILABLE = True
except ImportError:
    NOISEREDUCE_AVAILABLE = False
    warnings.warn("noisereduce not available. Noise reduction will be disabled.")

try:
    import pyloudnorm as pyln
    PYLOUDNORM_AVAILABLE = True
except ImportError:
    PYLOUDNORM_AVAILABLE = False
    warnings.warn("pyloudnorm not available. Volume normalization will use simple scaling.")

try:
    from scipy import signal as sp_signal
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False
    warnings.warn("scipy not available. Filtering features will be limited.")


class AudioEnhancer:
    """Multi-stage audio enhancement for optimal speech recognition"""
    
    def __init__(
        self,
        enable_noise_reduction: bool = True,
        enable_normalization: bool = True,
        enable_highpass: bool = True,
        enable_voice_enhancement: bool = False,
        target_loudness_lufs: float = -23.0,
        highpass_cutoff_hz: float = 80.0
    ):
        """
        Initialize Audio Enhancer
        
        Args:
            enable_noise_reduction: Enable noise reduction stage
            enable_normalization: Enable volume normalization
            enable_highpass: Enable high-pass filter (remove low freq noise)
            enable_voice_enhancement: Enable voice band enhancement (experimental)
            target_loudness_lufs: Target loudness in LUFS (EBU R128 standard: -23)
            highpass_cutoff_hz: High-pass filter cutoff frequency
        """
        self.enable_noise_reduction = enable_noise_reduction and NOISEREDUCE_AVAILABLE
        self.enable_normalization = enable_normalization
        self.enable_highpass = enable_highpass and SCIPY_AVAILABLE
        self.enable_voice_enhancement = enable_voice_enhancement and SCIPY_AVAILABLE
        self.target_loudness_lufs = target_loudness_lufs
        self.highpass_cutoff_hz = highpass_cutoff_hz
    
    def enhance_audio(
        self,
        audio: np.ndarray,
        sr: int = 16000,
        noise_profile: Optional[np.ndarray] = None
    ) -> np.ndarray:
        """
        Apply full enhancement pipeline
        
        Args:
            audio: Input audio signal
            sr: Sample rate
            noise_profile: Optional noise profile for reduction (if None, auto-detected)
            
        Returns:
            Enhanced audio signal
        """
        if audio.size == 0:
            return audio
        
        # Ensure float32
        audio = audio.astype(np.float32)
        enhanced = audio.copy()
        
        # Stage 1: High-pass filter (remove low-freq noise first)
        if self.enable_highpass:
            enhanced = self.apply_highpass_filter(enhanced, sr, self.highpass_cutoff_hz)
        
        # Stage 2: Noise reduction
        if self.enable_noise_reduction:
            enhanced = self.reduce_noise(enhanced, sr, noise_profile)
        
        # Stage 3: Voice band enhancement (optional)
        if self.enable_voice_enhancement:
            enhanced = self.enhance_voice_band(enhanced, sr)
        
        # Stage 4: Volume normalization (last to avoid amplifying noise)
        if self.enable_normalization:
            enhanced = self.normalize_volume(enhanced, sr, self.target_loudness_lufs)
        
        return enhanced
    
    def reduce_noise(
        self,
        audio: np.ndarray,
        sr: int = 16000,
        noise_profile: Optional[np.ndarray] = None
    ) -> np.ndarray:
        """
        Reduce background noise using spectral gating
        
        Args:
            audio: Input audio
            sr: Sample rate
            noise_profile: Optional pre-computed noise profile
            
        Returns:
            Noise-reduced audio
        """
        if not NOISEREDUCE_AVAILABLE:
            return audio
        
        try:
            # Use noisereduce library
            # If noise_profile provided, use it; otherwise auto-detect
            if noise_profile is not None:
                reduced = nr.reduce_noise(
                    y=audio,
                    sr=sr,
                    y_noise=noise_profile,
                    stationary=True,
                    prop_decrease=0.8
                )
            else:
                # Auto mode: estimate noise from beginning/end
                reduced = nr.reduce_noise(
                    y=audio,
                    sr=sr,
                    stationary=False,
                    prop_decrease=0.7
                )
            
            return reduced
        except Exception as e:
            warnings.warn(f"Noise reduction failed: {e}")
            return audio
    
    def normalize_volume(
        self,
        audio: np.ndarray,
        sr: int = 16000,
        target_lufs: float = -23.0
    ) -> np.ndarray:
        """
        Normalize audio loudness to target LUFS
        
        Uses EBU R128 standard if pyloudnorm available,
        otherwise simple peak normalization
        
        Args:
            audio: Input audio
            sr: Sample rate
            target_lufs: Target loudness in LUFS
            
        Returns:
            Normalized audio
        """
        if PYLOUDNORM_AVAILABLE and sr in [16000, 44100, 48000]:
            try:
                meter = pyln.Meter(sr)
                loudness = meter.integrated_loudness(audio)
                
                # Only normalize if loudness is measurable
                if np.isfinite(loudness) and loudness > -100:
                    normalized = pyln.normalize.loudness(audio, loudness, target_lufs)
                    return normalized
            except Exception as e:
                warnings.warn(f"Loudness normalization failed: {e}")
        
        # Fallback: Peak normalization to -3dB
        peak = np.max(np.abs(audio))
        if peak > 1e-6:
            target_peak = 0.7  # -3dB
            normalized = audio * (target_peak / peak)
            return normalized
        
        return audio
    
    def apply_highpass_filter(
        self,
        audio: np.ndarray,
        sr: int = 16000,
        cutoff: float = 80.0,
        order: int = 4
    ) -> np.ndarray:
        """
        Apply high-pass filter to remove low-frequency noise
        
        Removes frequencies below cutoff (typical: 80 Hz)
        Useful for removing:
        - AC hum (50/60 Hz)
        - Traffic rumble
        - Fan noise
        
        Args:
            audio: Input audio
            sr: Sample rate
            cutoff: Cutoff frequency in Hz
            order: Filter order
            
        Returns:
            Filtered audio
        """
        if not SCIPY_AVAILABLE:
            return audio
        
        try:
            # Design Butterworth high-pass filter
            sos = sp_signal.butter(
                order,
                cutoff,
                btype='highpass',
                fs=sr,
                output='sos'
            )
            
            # Apply filter
            filtered = sp_signal.sosfilt(sos, audio)
            
            return filtered.astype(np.float32)
        except Exception as e:
            warnings.warn(f"High-pass filter failed: {e}")
            return audio
    
    def enhance_voice_band(
        self,
        audio: np.ndarray,
        sr: int = 16000,
        boost_db: float = 3.0
    ) -> np.ndarray:
        """
        Enhance voice frequency band (300-3000 Hz)
        
        Applies a gentle boost to the main voice range
        EXPERIMENTAL: May not always improve results
        
        Args:
            audio: Input audio
            sr: Sample rate
            boost_db: Boost amount in dB
            
        Returns:
            Enhanced audio
        """
        if not SCIPY_AVAILABLE:
            return audio
        
        try:
            # Design bandpass filter for voice range
            low_cutoff = 300
            high_cutoff = 3000
            
            sos = sp_signal.butter(
                4,
                [low_cutoff, high_cutoff],
                btype='bandpass',
                fs=sr,
                output='sos'
            )
            
            # Extract voice band
            voice_band = sp_signal.sosfilt(sos, audio)
            
            # Apply boost
            boost_linear = 10 ** (boost_db / 20)
            voice_band_boosted = voice_band * boost_linear
            
            # Mix back with original
            # Simple mixing: original + boosted_voice_band
            enhanced = audio + voice_band_boosted * 0.3  # 30% mix
            
            # Prevent clipping
            peak = np.max(np.abs(enhanced))
            if peak > 1.0:
                enhanced = enhanced / peak * 0.95
            
            return enhanced.astype(np.float32)
        except Exception as e:
            warnings.warn(f"Voice enhancement failed: {e}")
            return audio
    
    def estimate_noise_profile(
        self,
        audio: np.ndarray,
        duration_sec: float = 0.5
    ) -> np.ndarray:
        """
        Estimate noise profile from beginning of audio
        
        Useful for stationary noise reduction
        
        Args:
            audio: Input audio
            duration_sec: Duration to use for noise estimation
            
        Returns:
            Noise profile segment
        """
        # Use first N seconds as noise profile
        num_samples = int(duration_sec * 16000)  # Assume 16kHz
        num_samples = min(num_samples, len(audio) // 4)  # Max 25% of audio
        
        if num_samples < 100:
            num_samples = min(100, len(audio))
        
        noise_profile = audio[:num_samples]
        return noise_profile
