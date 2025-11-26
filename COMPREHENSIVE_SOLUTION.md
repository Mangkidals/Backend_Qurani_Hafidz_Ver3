# 🎯 Comprehensive Solution: VAD Stuck + Whisper Hallucination

## 🎭 Dua Masalah yang Harus Diselesaikan

### Problem 1: **VAD Stuck Setelah Long Silence** 🔇
```
User diam 10 detik → VAD tighten terus → Threshold terlalu tinggi
→ User baca lagi → VAD tidak detect → No transcript
```

### Problem 2: **Whisper Hallucination** 🎪
```
Noise/silence → VAD detect sebagai speech (false positive)
→ Whisper dipanggil → Generate text palsu (hallucination)
→ Text tidak relevan muncul di UI
```

**Kedua masalah ini BERLAWANAN:**
- Fix VAD stuck → Relax VAD → More false positives → More hallucination
- Fix hallucination → Tighten VAD → VAD stuck lagi

**Perlu BALANCED SOLUTION!** ⚖️

---

## 🏗️ Architecture: Multi-Layer Defense

```
Audio Input
    ↓
┌─────────────────────────────────────────────┐
│ Layer 1: ADAPTIVE VAD (Smart Threshold)    │
│  - Auto-adjust based on environment         │
│  - Reset after long silence                 │
│  - Bounded threshold (min/max limits)       │
└─────────────────────────────────────────────┘
    ↓ (speech detected)
┌─────────────────────────────────────────────┐
│ Layer 2: PRE-WHISPER VALIDATION            │
│  - Energy check (too low → skip)            │
│  - Duration check (too short → skip)        │
│  - Pitch analysis (monotone → skip)         │
└─────────────────────────────────────────────┘
    ↓ (valid audio)
┌─────────────────────────────────────────────┐
│ Layer 3: WHISPER TRANSCRIPTION             │
│  - Use with_diagnostics mode                │
│  - Get confidence scores                    │
└─────────────────────────────────────────────┘
    ↓ (got transcript)
┌─────────────────────────────────────────────┐
│ Layer 4: POST-WHISPER VALIDATION           │
│  - Confidence threshold check               │
│  - Arabic ratio check                       │
│  - Repetition check                         │
│  - Quran similarity check                   │
└─────────────────────────────────────────────┘
    ↓ (valid transcript)
┌─────────────────────────────────────────────┐
│ Layer 5: SEMANTIC VALIDATION               │
│  - Match against expected ayahs             │
│  - Contextual plausibility check            │
│  - Reject if too far from expected          │
└─────────────────────────────────────────────┘
    ↓ (accepted)
Emit to Frontend ✅
```

---

## 🔧 Solution 1: Adaptive VAD with Auto-Reset

### Implementation: `vad_service.py`

```python
import numpy as np
import time
from typing import Optional

class AdaptiveVADService:
    def __init__(self):
        # Threshold bounds
        self.base_threshold = 0.50      # Default threshold
        self.min_threshold = 0.35       # Never go below (too loose)
        self.max_threshold = 0.70       # Never go above (too tight)
        self.current_threshold = self.base_threshold
        
        # State tracking
        self.consecutive_silence = 0
        self.consecutive_speech = 0
        self.tighten_count = 0
        self.max_tighten_calls = 3      # Limit tighten calls
        
        # Auto-reset tracking
        self.last_speech_time = time.time()
        self.silence_reset_duration = 15.0  # Reset after 15s silence
        
        # Environment adaptation
        self.noise_floor = 0.1          # Background noise level
        self.adaptation_enabled = True
        
        print(f"🎙️ Adaptive VAD initialized:")
        print(f"  Base threshold: {self.base_threshold}")
        print(f"  Range: [{self.min_threshold}, {self.max_threshold}]")
        print(f"  Auto-reset after: {self.silence_reset_duration}s silence")
    
    def detect_speech(self, audio: np.ndarray, sample_rate: int = 16000) -> bool:
        """
        Adaptive speech detection with auto-reset
        """
        # Check for auto-reset (long silence)
        now = time.time()
        time_since_speech = now - self.last_speech_time
        
        if time_since_speech > self.silence_reset_duration:
            self.auto_reset("Long silence detected")
        
        # Calculate audio energy
        energy = self._calculate_energy(audio)
        
        # Adjust for noise floor
        adjusted_energy = max(0, energy - self.noise_floor)
        
        # Detect speech
        has_speech = adjusted_energy > self.current_threshold
        
        # Update state
        if has_speech:
            self.consecutive_speech += 1
            self.consecutive_silence = 0
            self.last_speech_time = now
            
            # Relax threshold slightly after detecting speech
            if self.consecutive_speech >= 2:
                self.relax(factor=1.02, reason="Consistent speech detected")
        else:
            self.consecutive_silence += 1
            self.consecutive_speech = 0
            
            # Tighten threshold only if within limits
            if self.consecutive_silence >= 4:
                if self.tighten_count < self.max_tighten_calls:
                    self.tighten(factor=1.05, reason="Consecutive silence")
                    self.tighten_count += 1
        
        # Log periodically
        if (self.consecutive_silence + self.consecutive_speech) % 10 == 0:
            print(f"🎙️ VAD State: threshold={self.current_threshold:.3f}, "
                  f"silence={self.consecutive_silence}, speech={self.consecutive_speech}")
        
        return has_speech
    
    def tighten(self, factor: float = 1.05, reason: str = ""):
        """Increase threshold (make VAD more strict)"""
        old = self.current_threshold
        self.current_threshold = min(self.max_threshold, self.current_threshold * factor)
        
        if old != self.current_threshold:
            print(f"🔒 VAD tightened: {old:.3f} → {self.current_threshold:.3f} ({reason})")
    
    def relax(self, factor: float = 1.02, reason: str = ""):
        """Decrease threshold (make VAD more loose)"""
        old = self.current_threshold
        self.current_threshold = max(self.min_threshold, self.current_threshold / factor)
        
        if old != self.current_threshold:
            print(f"🔓 VAD relaxed: {old:.3f} → {self.current_threshold:.3f} ({reason})")
    
    def auto_reset(self, reason: str = ""):
        """Reset to base threshold"""
        old = self.current_threshold
        self.current_threshold = self.base_threshold
        self.consecutive_silence = 0
        self.consecutive_speech = 0
        self.tighten_count = 0
        
        print(f"🔄 VAD auto-reset: {old:.3f} → {self.current_threshold:.3f} ({reason})")
    
    def manual_reset(self):
        """Manual reset (called from frontend or on session start)"""
        self.auto_reset("Manual reset")
        self.last_speech_time = time.time()
    
    def _calculate_energy(self, audio: np.ndarray) -> float:
        """Calculate audio energy (RMS)"""
        return float(np.sqrt(np.mean(audio ** 2)))
    
    def update_noise_floor(self, audio: np.ndarray):
        """Update background noise estimation"""
        energy = self._calculate_energy(audio)
        
        # Exponential moving average
        alpha = 0.1
        self.noise_floor = alpha * energy + (1 - alpha) * self.noise_floor
```

---

## 🛡️ Solution 2: Pre-Whisper Validation

### Check Audio Quality Before Transcription

```python
class AudioQualityChecker:
    def __init__(self):
        self.min_energy = 0.01          # Minimum RMS energy
        self.min_duration = 0.3         # Minimum 0.3 seconds
        self.max_zero_crossing = 0.8    # Max zero-crossing rate
        
    def is_valid_speech(self, audio: np.ndarray, sample_rate: int = 16000) -> dict:
        """
        Validate audio quality before sending to Whisper
        Returns: {"valid": bool, "reason": str, "metrics": dict}
        """
        duration = len(audio) / sample_rate
        
        # Check 1: Duration
        if duration < self.min_duration:
            return {
                "valid": False,
                "reason": "too_short",
                "metrics": {"duration": duration}
            }
        
        # Check 2: Energy (too quiet → likely noise)
        energy = float(np.sqrt(np.mean(audio ** 2)))
        if energy < self.min_energy:
            return {
                "valid": False,
                "reason": "too_quiet",
                "metrics": {"energy": energy}
            }
        
        # Check 3: Zero-crossing rate (monotone/noise detection)
        zero_crossings = np.sum(np.abs(np.diff(np.sign(audio)))) / (2 * len(audio))
        if zero_crossings > self.max_zero_crossing:
            return {
                "valid": False,
                "reason": "high_noise",
                "metrics": {"zero_crossing_rate": zero_crossings}
            }
        
        # Check 4: Dynamic range
        dynamic_range = float(np.max(np.abs(audio)))
        if dynamic_range < 0.01:
            return {
                "valid": False,
                "reason": "low_dynamic_range",
                "metrics": {"dynamic_range": dynamic_range}
            }
        
        # All checks passed
        return {
            "valid": True,
            "reason": "ok",
            "metrics": {
                "duration": duration,
                "energy": energy,
                "zero_crossing_rate": zero_crossings,
                "dynamic_range": dynamic_range
            }
        }
```

---

## 🎪 Solution 3: Whisper Hallucination Detection

### Multi-Layer Post-Whisper Validation

```python
class HallucinationDetector:
    def __init__(self):
        # Thresholds
        self.min_confidence = 0.55          # Minimum avg logprob
        self.min_arabic_ratio = 0.70        # Minimum 70% Arabic characters
        self.max_repetition = 0.40          # Max 40% repeated words
        self.max_compression_ratio = 2.5    # Whisper compression check
        
        # Common hallucination patterns
        self.hallucination_patterns = [
            "شكرا",           # Thank you (common hallucination)
            "السلام عليكم",   # Salam (common in noise)
            "الحمد لله",      # Alhamdulillah (repetitive)
            "اشترك",          # Subscribe (YouTube influence!)
            "لايك",           # Like (YouTube influence!)
        ]
        
        # Suspicious short phrases
        self.suspicious_short = ["ا", "لا", "في", "من", "إلى"]
        
    def is_hallucination(self, text: str, diagnostics: dict) -> dict:
        """
        Detect if transcript is likely hallucination
        Returns: {"is_hallucination": bool, "reason": str, "confidence": float}
        """
        if not text or len(text.strip()) == 0:
            return {"is_hallucination": True, "reason": "empty", "confidence": 1.0}
        
        # Check 1: Confidence too low
        avg_logprob = diagnostics.get("avg_logprob", 0)
        if avg_logprob < self.min_confidence:
            return {
                "is_hallucination": True,
                "reason": "low_confidence",
                "confidence": 0.8,
                "avg_logprob": avg_logprob
            }
        
        # Check 2: Arabic ratio too low
        arabic_ratio = self._calculate_arabic_ratio(text)
        if arabic_ratio < self.min_arabic_ratio:
            return {
                "is_hallucination": True,
                "reason": "non_arabic",
                "confidence": 0.9,
                "arabic_ratio": arabic_ratio
            }
        
        # Check 3: Too repetitive
        repetition_ratio = self._calculate_repetition(text)
        if repetition_ratio > self.max_repetition:
            return {
                "is_hallucination": True,
                "reason": "repetitive",
                "confidence": 0.85,
                "repetition_ratio": repetition_ratio
            }
        
        # Check 4: Common hallucination patterns
        text_lower = text.lower()
        for pattern in self.hallucination_patterns:
            if pattern in text_lower:
                return {
                    "is_hallucination": True,
                    "reason": f"hallucination_pattern: {pattern}",
                    "confidence": 0.95
                }
        
        # Check 5: Suspicious short text
        words = text.split()
        if len(words) <= 2:
            if any(word in self.suspicious_short for word in words):
                return {
                    "is_hallucination": True,
                    "reason": "suspicious_short",
                    "confidence": 0.7
                }
        
        # Check 6: Compression ratio (Whisper internal check)
        compression_ratio = diagnostics.get("compression_ratio", 1.0)
        if compression_ratio > self.max_compression_ratio:
            return {
                "is_hallucination": True,
                "reason": "high_compression",
                "confidence": 0.75,
                "compression_ratio": compression_ratio
            }
        
        # Passed all checks
        return {
            "is_hallucination": False,
            "reason": "valid",
            "confidence": 0.0
        }
    
    def _calculate_arabic_ratio(self, text: str) -> float:
        """Calculate ratio of Arabic characters"""
        arabic_chars = sum(1 for c in text if '\u0600' <= c <= '\u06FF')
        total_chars = len([c for c in text if c.isalpha()])
        return arabic_chars / total_chars if total_chars > 0 else 0.0
    
    def _calculate_repetition(self, text: str) -> float:
        """Calculate word repetition ratio"""
        words = text.split()
        if len(words) == 0:
            return 0.0
        
        from collections import Counter
        word_counts = Counter(words)
        most_common = word_counts.most_common(1)
        
        if most_common:
            return most_common[0][1] / len(words)
        return 0.0
```

---

## 🎯 Solution 4: Semantic Validation (Quran Context)

### Validate Against Expected Ayahs

```python
class SemanticValidator:
    def __init__(self):
        self.min_similarity = 0.30      # Minimum similarity to any ayah in window
        self.expected_boost = 0.10      # Boost for expected ayah
        
    def validate_transcript(
        self, 
        transcript: str, 
        expected_ayah: int, 
        verses: list,
        window_size: int = 5
    ) -> dict:
        """
        Validate transcript against Quran context
        Returns: {"valid": bool, "reason": str, "best_match": int, "score": float}
        """
        # Define search window
        search_start = max(1, expected_ayah - window_size)
        search_end = min(len(verses), expected_ayah + window_size)
        
        # Find best match in window
        best_score = 0.0
        best_ayah = expected_ayah
        
        for verse in verses:
            ayah_num = verse.get("number", 0)
            if ayah_num < search_start or ayah_num > search_end:
                continue
            
            ref_text = verse.get("text", "")
            similarity = self._calculate_similarity(transcript, ref_text)
            
            # Boost expected ayah slightly
            if ayah_num == expected_ayah:
                similarity += self.expected_boost
            
            if similarity > best_score:
                best_score = similarity
                best_ayah = ayah_num
        
        # Validate
        if best_score < self.min_similarity:
            return {
                "valid": False,
                "reason": "no_match_in_window",
                "best_match": best_ayah,
                "score": best_score,
                "threshold": self.min_similarity
            }
        
        # Check if match is too far from expected (possible hallucination)
        jump = abs(best_ayah - expected_ayah)
        if jump > window_size and best_score < 0.60:
            return {
                "valid": False,
                "reason": "implausible_jump",
                "best_match": best_ayah,
                "score": best_score,
                "jump": jump
            }
        
        # Valid!
        return {
            "valid": True,
            "reason": "ok",
            "best_match": best_ayah,
            "score": best_score
        }
    
    def _calculate_similarity(self, text1: str, text2: str) -> float:
        """Calculate text similarity (use existing text_aligner)"""
        from .text_alignment import TextAligner
        aligner = TextAligner()
        return aligner.calculate_similarity(text1, text2)
```

---

## 🔄 Solution 5: Integrated Pipeline

### Complete Flow dengan All Protections

```python
async def process_audio_with_protection(audio_chunk: np.ndarray, session: dict):
    """
    Complete audio processing pipeline with multi-layer protection
    """
    sample_rate = 16000
    
    # Layer 1: Adaptive VAD
    vad = session.get("vad_service")  # AdaptiveVADService instance
    has_speech = vad.detect_speech(audio_chunk, sample_rate)
    
    if not has_speech:
        print(f"🔇 No speech detected (threshold: {vad.current_threshold:.3f})")
        
        # Update noise floor during silence
        vad.update_noise_floor(audio_chunk)
        
        return None
    
    # Layer 2: Pre-Whisper Audio Quality Check
    quality_checker = AudioQualityChecker()
    quality_result = quality_checker.is_valid_speech(audio_chunk, sample_rate)
    
    if not quality_result["valid"]:
        print(f"⚠️ Poor audio quality: {quality_result['reason']}")
        print(f"   Metrics: {quality_result['metrics']}")
        return None
    
    # Layer 3: Whisper Transcription (with diagnostics)
    whisper = session.get("whisper_service")
    result = whisper.transcribe(audio_chunk, language="ar", return_diagnostics=True)
    
    if isinstance(result, dict):
        transcript = result.get("text")
        diagnostics = result.get("diagnostics", {})
    else:
        transcript = result
        diagnostics = {}
    
    if not transcript:
        print(f"❌ Whisper returned empty (reason: {diagnostics.get('rejected_reason')})")
        return None
    
    # Layer 4: Hallucination Detection
    hallucination_detector = HallucinationDetector()
    hallucination_check = hallucination_detector.is_hallucination(transcript, diagnostics)
    
    if hallucination_check["is_hallucination"]:
        print(f"🎪 Hallucination detected: {hallucination_check['reason']}")
        print(f"   Text: '{transcript}'")
        print(f"   Confidence: {hallucination_check['confidence']:.2f}")
        return None
    
    # Layer 5: Semantic Validation
    semantic_validator = SemanticValidator()
    validation = semantic_validator.validate_transcript(
        transcript=transcript,
        expected_ayah=session["expected_ayah"],
        verses=session["verses"],
        window_size=session.get("window_size", 5)
    )
    
    if not validation["valid"]:
        print(f"❌ Semantic validation failed: {validation['reason']}")
        print(f"   Best match: Ayah {validation['best_match']} (score: {validation['score']:.2f})")
        return None
    
    # ALL CHECKS PASSED! ✅
    print(f"✅ Valid transcript: '{transcript}'")
    print(f"   Matched to: Ayah {validation['best_match']} (score: {validation['score']:.2f})")
    
    return {
        "transcript": transcript,
        "ayah": validation["best_match"],
        "score": validation["score"],
        "diagnostics": diagnostics,
        "quality_metrics": quality_result["metrics"]
    }
```

---

## 📊 Configuration: Balance Sensitivity vs Accuracy

### Preset Profiles:

```python
class AudioProcessingProfile:
    """Predefined profiles for different use cases"""
    
    STRICT = {
        # Best for quiet environment, minimize false positives
        "vad_base_threshold": 0.55,
        "vad_max_threshold": 0.75,
        "min_confidence": 0.60,
        "min_arabic_ratio": 0.75,
        "min_similarity": 0.40,
        "window_size": 3,
        "confirmation_threshold": 3,
    }
    
    BALANCED = {
        # Default: Balance between accuracy and responsiveness
        "vad_base_threshold": 0.50,
        "vad_max_threshold": 0.70,
        "min_confidence": 0.55,
        "min_arabic_ratio": 0.70,
        "min_similarity": 0.30,
        "window_size": 5,
        "confirmation_threshold": 2,
    }
    
    LENIENT = {
        # For noisy environment, maximize detection
        "vad_base_threshold": 0.40,
        "vad_max_threshold": 0.60,
        "min_confidence": 0.45,
        "min_arabic_ratio": 0.60,
        "min_similarity": 0.25,
        "window_size": 7,
        "confirmation_threshold": 2,
    }
```

---

## 🎯 Summary: Complete Protection Stack

| Layer | Protection Against | Action if Failed |
|-------|-------------------|------------------|
| **1. Adaptive VAD** | Noise, False positives, Stuck threshold | Skip Whisper |
| **2. Audio Quality** | Too quiet, Too short, Monotone noise | Skip Whisper |
| **3. Whisper** | Empty output, Low confidence | Reject |
| **4. Hallucination** | Common patterns, Non-Arabic, Repetitive | Reject |
| **5. Semantic** | Out of context, Implausible jumps | Reject |

**Result:** 
- ✅ Real speech dengan text valid → Accepted
- ❌ Noise/hallucination → Rejected di multiple layers
- 🔄 Long silence → Auto-reset VAD threshold
- ⚖️ Balanced: Not too sensitive, not too strict

---

## 🛠️ Implementation Priority:

1. **HIGH**: Adaptive VAD dengan auto-reset (Fix VAD stuck)
2. **HIGH**: Hallucination detector (Fix false transcripts)
3. **MEDIUM**: Pre-Whisper audio quality check (Reduce unnecessary Whisper calls)
4. **MEDIUM**: Semantic validator (Ensure contextual relevance)
5. **LOW**: Profile system (For user configuration)

**Mau saya implementasikan sekarang?** 🚀
