import numpy as np
import torch
from typing import Dict, Optional
import os


class VADService:
    """
    Voice Activity Detection Service with dual-mode support:
    - Energy-based (fast, simple)
    - Silero Neural (accurate, recommended)
    """
    
    def __init__(self, use_silero: bool = True):
        """
        Initialize VAD service.
        
        Args:
            use_silero: If True, use Silero neural VAD (more accurate).
                       If False, use energy-based VAD (faster, less accurate).
        """
        # Energy-based VAD settings
        self.energy_threshold = 0.015
        self.min_band_energy = 0.006
        self.required_hits = 1
        self.rms_history = []
        self.history_size = 8
        
        # Silero VAD settings
        self.use_silero = use_silero
        self.silero_model = None
        self.silero_utils = None
        self.speech_threshold = 0.65  # 🔧 ACCURACY FIX: More lenient for Arabic makharij
        self._silero_initialized = False
        
        # Statistics
        self.stats = {
            'total_calls': 0,
            'speech_detected': 0,
            'silence_detected': 0,
        }
        
        # Initialize Silero if requested
        if use_silero:
            self._init_silero()
    
    def _init_silero(self):
        """Initialize Silero VAD model (lazy loading)"""
        if self._silero_initialized:
            return True
            
        try:
            print("🎤 Loading Silero VAD model...")
            
            # Load Silero VAD model from torch hub
            self.silero_model, self.silero_utils = torch.hub.load(
                repo_or_dir='snakers4/silero-vad',
                model='silero_vad',
                force_reload=False,
                onnx=False,  # Use PyTorch model
                trust_repo=True
            )
            
            # Move to appropriate device
            device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
            self.silero_model = self.silero_model.to(device)
            self.silero_model.eval()
            
            self._silero_initialized = True
            print(f"✅ Silero VAD loaded successfully (device: {device})")
            return True
            
        except Exception as e:
            print(f"⚠️ Failed to load Silero VAD: {e}")
            print("   Falling back to energy-based VAD")
            self.use_silero = False
            return False
    
    def detect_speech(self, audio: np.ndarray, sample_rate: int = 16000) -> bool:
        """
        Detect if audio contains human speech.
        
        Args:
            audio: Audio samples as numpy array
            sample_rate: Sample rate (default 16000)
            
        Returns:
            bool: True if speech detected, False otherwise
        """
        self.stats['total_calls'] += 1
        
        # Use Silero if available and enabled
        if self.use_silero and self._silero_initialized:
            result = self._detect_silero(audio, sample_rate)
        else:
            result = self._detect_energy(audio, sample_rate)
        
        if result:
            self.stats['speech_detected'] += 1
        else:
            self.stats['silence_detected'] += 1
            
        return result
    
    def detect_speech_detailed(self, audio: np.ndarray, sample_rate: int = 16000) -> Dict:
        """
        Detect speech with detailed results.
        
        Returns:
            Dict with:
            - is_speech: bool
            - confidence: float (0.0 - 1.0)
            - method: str ('silero' or 'energy')
            - energy_level: float
        """
        self.stats['total_calls'] += 1
        
        # Calculate energy level
        audio_float = audio.astype(np.float32)
        energy_level = float(np.sqrt(np.mean(audio_float ** 2)))
        
        if self.use_silero and self._silero_initialized:
            confidence = self._get_silero_confidence(audio, sample_rate)
            is_speech = confidence > self.speech_threshold
            method = 'silero'
        else:
            is_speech = self._detect_energy(audio, sample_rate)
            confidence = min(1.0, energy_level / self.energy_threshold) if is_speech else 0.0
            method = 'energy'
        
        if is_speech:
            self.stats['speech_detected'] += 1
        else:
            self.stats['silence_detected'] += 1
        
        return {
            'is_speech': is_speech,
            'confidence': confidence,
            'method': method,
            'energy_level': energy_level
        }
    
    def _detect_silero(self, audio: np.ndarray, sample_rate: int = 16000) -> bool:
        """Detect speech using Silero neural model"""
        try:
            confidence = self._get_silero_confidence(audio, sample_rate)
            return confidence > self.speech_threshold
        except Exception as e:
            print(f"Silero detection error: {e}, falling back to energy")
            return self._detect_energy(audio, sample_rate)
    
    def _get_silero_confidence(self, audio: np.ndarray, sample_rate: int = 16000) -> float:
        """Get speech probability from Silero model"""
        try:
            # Silero requires exactly 512 samples for 16kHz (32ms windows)
            # Process audio in chunks and average the results
            chunk_size = 512 if sample_rate == 16000 else 256
            
            # Prepare audio
            audio_float = audio.astype(np.float32)
            
            # Normalize audio to [-1, 1]
            max_val = np.abs(audio_float).max()
            if max_val > 0:
                audio_float = audio_float / max_val
            
            # If audio is smaller than chunk_size, pad it
            if len(audio_float) < chunk_size:
                audio_float = np.pad(audio_float, (0, chunk_size - len(audio_float)))
            
            # Process in chunks of 512 samples
            speech_probs = []
            device = next(self.silero_model.parameters()).device
            
            for i in range(0, len(audio_float) - chunk_size + 1, chunk_size):
                chunk = audio_float[i:i + chunk_size]
                
                # Convert to tensor with correct shape (batch, samples)
                audio_tensor = torch.from_numpy(chunk).unsqueeze(0).to(device)
                
                # Get speech probability for this chunk
                with torch.no_grad():
                    prob = self.silero_model(audio_tensor, sample_rate).item()
                    speech_probs.append(prob)
                
                # 🔧 FIX: Cleanup tensor to prevent GPU memory leak
                del audio_tensor
            
            # Return average probability (or max for more sensitive detection)
            if speech_probs:
                return max(speech_probs)  # Use max for better speech detection
            return 0.0
            
        except Exception as e:
            # Don't spam logs - just return 0 and fallback to energy-based
            return 0.0
    
    def _detect_energy(self, audio: np.ndarray, sample_rate: int = 16000) -> bool:
        """Detect speech using energy-based heuristics (fallback method)"""
        try:
            if audio.size == 0:
                return False

            audio = audio.astype(np.float32)

            # Pre-emphasis filter
            pre_emphasized = np.append(audio[0], audio[1:] - 0.97 * audio[:-1])

            # Band energy check
            band_energy = np.sqrt(np.mean(pre_emphasized ** 2))
            if band_energy < self.min_band_energy:
                self._push_history(0.0)
                return False

            # RMS energy check
            rms = np.sqrt(np.mean(audio ** 2))
            self._push_history(rms)

            has_energy = rms > self.energy_threshold
            if not has_energy:
                return False

            # Zero crossing rate check
            zcr = np.sum(np.abs(np.diff(np.sign(audio)))) / (2 * len(audio))
            has_valid_zcr = 0.02 < zcr < 0.35
            if not has_valid_zcr:
                return False

            # Peak-to-average ratio check
            peak = np.max(np.abs(audio))
            avg = np.mean(np.abs(audio)) + 1e-8
            par = peak / avg
            has_speech_dynamics = par > 2.0
            if not has_speech_dynamics:
                return False

            # History confirmation
            hits = sum(1 for value in self.rms_history[-self.required_hits:] if value > self.energy_threshold)
            if hits < self.required_hits:
                return False

            return True

        except Exception as e:
            print(f"Energy VAD error: {e}")
            return False
    
    def get_speech_timestamps(self, audio: np.ndarray, sample_rate: int = 16000) -> list:
        """
        Get timestamps where speech occurs (Silero only).
        
        Returns:
            List of dicts: [{'start': ms, 'end': ms}, ...]
        """
        if not (self.use_silero and self._silero_initialized):
            return []
        
        try:
            get_speech_timestamps = self.silero_utils[0]
            
            audio_float = audio.astype(np.float32)
            max_val = np.abs(audio_float).max()
            if max_val > 0:
                audio_float = audio_float / max_val
            
            audio_tensor = torch.from_numpy(audio_float)
            
            timestamps = get_speech_timestamps(
                audio_tensor,
                self.silero_model,
                sampling_rate=sample_rate,
                threshold=self.speech_threshold,
                min_speech_duration_ms=250,
                min_silence_duration_ms=100,
            )
            
            return timestamps
            
        except Exception as e:
            print(f"Speech timestamps error: {e}")
            return []

    def tighten(self, factor: float = 1.02):
        """Make detection more strict (for noisy environments)"""
        self.energy_threshold *= factor
        self.min_band_energy *= factor
        self.speech_threshold = min(0.9, self.speech_threshold + 0.05)

    def relax(self, factor: float = 1.05):
        """Make detection more lenient (for quiet voices)"""
        self.energy_threshold = max(0.012, self.energy_threshold / factor)
        self.min_band_energy = max(0.006, self.min_band_energy / factor)
        self.speech_threshold = max(0.3, self.speech_threshold - 0.05)

    def _push_history(self, value: float):
        """Push value to RMS history"""
        self.rms_history.append(value)
        if len(self.rms_history) > self.history_size:
            self.rms_history = self.rms_history[-self.history_size:]
    
    def get_stats(self) -> Dict:
        """Get VAD statistics"""
        return {
            **self.stats,
            'method': 'silero' if (self.use_silero and self._silero_initialized) else 'energy',
            'speech_ratio': self.stats['speech_detected'] / max(1, self.stats['total_calls'])
        }
    
    def reset_stats(self):
        """Reset statistics"""
        self.stats = {
            'total_calls': 0,
            'speech_detected': 0,
            'silence_detected': 0,
        }


# Global instance with Silero enabled by default
vad_service = VADService(use_silero=True)
