import numpy as np
import torch


class VADService:
    def __init__(self):
        """Simple energy-based VAD with rolling confidence."""
        self.energy_threshold = 0.015
        self.min_band_energy = 0.006
        self.required_hits = 1
        self.rms_history = []
        self.history_size = 8

    def detect_speech(self, audio: np.ndarray, sample_rate: int = 16000) -> bool:
        """Detect voiced activity with multiple heuristics."""
        try:
            if audio.size == 0:
                return False

            audio = audio.astype(np.float32)

            pre_emphasized = np.append(audio[0], audio[1:] - 0.97 * audio[:-1])

            band_energy = np.sqrt(np.mean(pre_emphasized ** 2))
            if band_energy < self.min_band_energy:
                self._push_history(0.0)
                return False

            rms = np.sqrt(np.mean(audio ** 2))
            self._push_history(rms)

            has_energy = rms > self.energy_threshold
            if not has_energy:
                return False

            zcr = np.sum(np.abs(np.diff(np.sign(audio)))) / (2 * len(audio))
            has_valid_zcr = 0.02 < zcr < 0.35
            if not has_valid_zcr:
                return False

            peak = np.max(np.abs(audio))
            avg = np.mean(np.abs(audio)) + 1e-8
            par = peak / avg
            has_speech_dynamics = par > 2.0
            if not has_speech_dynamics:
                return False

            hits = sum(1 for value in self.rms_history[-self.required_hits :] if value > self.energy_threshold)
            if hits < self.required_hits:
                return False

            return True

        except Exception as e:
            print(f"VAD error: {e}")
            return False
    
    def detect_speech_silero(self, audio: np.ndarray, sample_rate: int = 16000) -> bool:
        """
        Advanced VAD using Silero VAD model
        Uncomment and use in production for better accuracy
        """
        # try:
        #     # Load Silero VAD model (load once during initialization)
        #     # model, utils = torch.hub.load(repo_or_dir='snakers4/silero-vad',
        #     #                               model='silero_vad',
        #     #                               force_reload=False)
        #     
        #     # Prepare audio tensor
        #     audio_tensor = torch.from_numpy(audio).float()
        #     
        #     # Get speech probability
        #     speech_prob = model(audio_tensor, sample_rate).item()
        #     
        #     # Threshold for speech detection
        #     return speech_prob > 0.5
        # 
        # except Exception as e:
        #     print(f"Silero VAD error: {e}")
        #     return False
        pass

    def tighten(self, factor: float = 1.02):
        self.energy_threshold *= factor
        self.min_band_energy *= factor

    def relax(self, factor: float = 1.05):
        self.energy_threshold = max(0.012, self.energy_threshold / factor)
        self.min_band_energy = max(0.006, self.min_band_energy / factor)

    def _push_history(self, value: float):
        self.rms_history.append(value)
        if len(self.rms_history) > self.history_size:
            self.rms_history = self.rms_history[-self.history_size :]
