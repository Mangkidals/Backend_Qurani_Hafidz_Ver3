import gzip
import os
from collections import Counter
from typing import Optional

import numpy as np
import torch
from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor, pipeline

class WhisperService:
    def __init__(self, model_path: str = None):
        """
        Initialize Whisper model with GPU support (with CPU fallback)
        Uses HuggingFace Transformers Whisper for Arabic Quran recognition
        Priority: CUDA GPU > CPU (last resort)
        """
        print("[>] Loading HuggingFace Whisper model...")
        print("="*60)
        
        # [*] Step 1: Detect CUDA availability
        cuda_available = torch.cuda.is_available()
        print(f"[PC]  CUDA Available: {cuda_available}")
        
        if cuda_available:
            try:
                # Test CUDA functionality
                print(f"[+] GPU Device: {torch.cuda.get_device_name(0)}")
                print(f"[DISK] CUDA Memory: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB")
                
                # Use GPU with float16 precision for speed
                self.device = "cuda:0"
                self.device_index = 0
                self.torch_dtype = torch.float16
                print(f"[OK] Using CUDA GPU: {self.device} (float16)")
                
            except Exception as e:
                print(f"[!]  CUDA detected but initialization failed: {e}")
                print("[!]  Falling back to CPU...")
                cuda_available = False
        
        if not cuda_available:
            # [~] Fallback to CPU
            print("[!]  CUDA not available or failed")
            print("[~] Falling back to CPU (slower, but functional)")
            self.device = "cpu"
            self.device_index = -1  # HuggingFace pipeline uses -1 for CPU
            self.torch_dtype = torch.float32  # CPU uses float32
            print(f"[OK] Using CPU: {self.device} (float32)")
            print("[TIME]  Note: CPU inference will be significantly slower than GPU")
        
        print("="*60)
        
        # Resolve model path/id: prefer local directory if provided and contains weights
        local_dir = model_path if (model_path and os.path.isdir(model_path)) else None
        has_safetensors = False
        has_pt = False
        if local_dir:
            has_safetensors = os.path.isfile(os.path.join(local_dir, "model.safetensors"))
            has_pt = os.path.isfile(os.path.join(local_dir, "pytorch_model.bin"))
        
        # 🔴 CRITICAL FIX: Don't silently fallback to whisper-base!
        # If local model path is specified but weights are missing, RAISE ERROR
        if local_dir and not (has_safetensors or has_pt):
            error_msg = (
                f"🚨 CRITICAL: Model weights not found in {local_dir}!\n"
                f"   Expected: model.safetensors or pytorch_model.bin\n"
                f"   Please download the model first using:\n"
                f"   huggingface-cli download tarteel-ai/whisper-large-v3-turbo-ar-quran --local-dir {local_dir}"
            )
            print(error_msg)
            raise RuntimeError(error_msg)
        
        # Use local dir if available, otherwise fallback to MODEL_ID env or default LARGE model
        resolved = local_dir or os.getenv("MODEL_ID", "tarteel-ai/whisper-large-v3-turbo-ar-quran")
        
        self.model_id = resolved
        print("=" * 60)
        print(f"🎯 LOADING MODEL: {self.model_id}")
        if "large" in self.model_id.lower():
            print("✅ Using LARGE model (recommended for accuracy)")
        elif "base" in self.model_id.lower():
            print("⚠️  WARNING: Using BASE model (lower accuracy)")
        print("=" * 60)
        
        # [*] Step 2: Initialize model and processor
        print(f"[DOWN] Loading model from: {self.model_id}")
        
        # Choose use_safetensors based on availability
        use_sft = (not os.path.isdir(resolved)) or has_safetensors
        
        try:
            # Load model with appropriate torch_dtype (float16 for GPU, float32 for CPU)
            self.model = AutoModelForSpeechSeq2Seq.from_pretrained(
                self.model_id,
                torch_dtype=self.torch_dtype,
                low_cpu_mem_usage=True,
                use_safetensors=use_sft,
            )
            print(f"[OK] Model loaded successfully")
            
            # Move model to device
            print(f"[UP] Moving model to {self.device}...")
            self.model = self.model.to(self.device)
            self.model.eval()
            print(f"[OK] Model ready on {self.device}")
            
            # [*] SPEED OPTIMIZATION 1: BetterTransformer (Flash Attention)
            try:
                self.model = self.model.to_bettertransformer()
                print("[SPEED] BetterTransformer enabled (+30% faster)")
            except Exception as bt_err:
                print(f"[INFO] BetterTransformer not available: {bt_err}")
            
            # [*] SPEED OPTIMIZATION 2: torch.compile (PyTorch 2.0+)
            if hasattr(torch, 'compile') and self.device.startswith('cuda'):
                try:
                    self.model = torch.compile(self.model, mode="reduce-overhead")
                    print("[SPEED] torch.compile enabled (+50% faster after warmup)")
                except Exception as compile_err:
                    print(f"[INFO] torch.compile not available: {compile_err}")
            
        except RuntimeError as e:
            if "CUDA" in str(e) or "out of memory" in str(e).lower():
                print(f"[X] CUDA error during model load: {e}")
                print("[~] Attempting CPU fallback...")
                
                # Force CPU fallback
                self.device = "cpu"
                self.device_index = -1
                self.torch_dtype = torch.float32
                
                # Reload model on CPU
                self.model = AutoModelForSpeechSeq2Seq.from_pretrained(
                    self.model_id,
                    torch_dtype=self.torch_dtype,
                    low_cpu_mem_usage=True,
                    use_safetensors=use_sft,
                )
                self.model = self.model.to(self.device)
                self.model.eval()
                print(f"[OK] Model successfully loaded on CPU (fallback)")
            else:
                raise

        self.processor = AutoProcessor.from_pretrained(self.model_id)
        self.tokenizer = self.processor.tokenizer
        self.feature_extractor = self.processor.feature_extractor
        self.sampling_rate = getattr(self.feature_extractor, "sampling_rate", 16000)
        self.forced_decoder_ids = self.processor.get_decoder_prompt_ids(language="arabic", task="transcribe")

        generation_config = self.model.generation_config
        generation_config.forced_decoder_ids = self.forced_decoder_ids
        generation_config.temperature = 0.0
        generation_config.do_sample = False
        generation_config.condition_on_previous_text = False  # 🔧 REVERTED: True causes hallucination
        generation_config.no_repeat_ngram_size = 2
        generation_config.suppress_tokens = self._build_token_suppression_list()

        # [*] SPEED OPTIMIZATION 3: Optimized generation parameters
        self.generation_kwargs = {
            "forced_decoder_ids": self.forced_decoder_ids,
            "max_new_tokens": 64,  # ⚡ Reduced from 128 (faster, sufficient for word-by-word)
            "temperature": 0.0,
            "do_sample": False,
            "no_repeat_ngram_size": 2,
            "condition_on_previous_text": False,  # 🔧 REVERTED: True causes hallucination when silence
            "return_dict_in_generate": True,
            "output_scores": False,  # ⚡ Disabled (saves memory, faster)
        }
        print("[SPEED] Optimized generation parameters applied")

        # [*] Step 3: Create pipeline
        print(f"[+] Creating ASR pipeline on {self.device}...")
        
        # Adjust batch_size based on device (smaller for limited VRAM like RTX 3050)
        batch_size = 16 if self.device.startswith("cuda") else 1  # 🔧 Reduced from 8 for 4GB VRAM

        
        try:
            self.pipe = pipeline(
                "automatic-speech-recognition",
                model=self.model,
                tokenizer=self.tokenizer,
                feature_extractor=self.feature_extractor,
                chunk_length_s=30,
                batch_size=batch_size,
                device=self.device_index,
                generate_kwargs=self.generation_kwargs,
                ignore_warning=True,
            )
            print(f"[OK] Pipeline created (batch_size={batch_size})")
            
        except Exception as e:
            print(f"[X] Pipeline creation error: {e}")
            if self.device != "cpu":
                print("[~] Retrying with CPU...")
                self.device = "cpu"
                self.device_index = -1
                batch_size = 1
                
                self.pipe = pipeline(
                    "automatic-speech-recognition",
                    model=self.model,
                    tokenizer=self.tokenizer,
                    feature_extractor=self.feature_extractor,
                    chunk_length_s=30,
                    batch_size=batch_size,
                    device=self.device_index,
                    generate_kwargs=self.generation_kwargs,
                    ignore_warning=True,
                )
                print(f"[OK] Pipeline created on CPU (fallback)")
            else:
                raise


        self.logprob_threshold = -1.2
        self.compression_ratio_threshold = 3.0  # 🔧 ACCURACY FIX: Arabic tashkeel is more compressible
        self.no_speech_threshold = 0.65          # 🔧 ACCURACY FIX: More lenient - Arabic may have pauses
        self.min_arabic_ratio = 0.5
        self.max_repetition_ratio = 0.65         # 🔧 STRICT: Catch hallucination early
        self.min_token_count = 1                 # 🔧 STRICT: Check repetition for short text
        self.allow_fallback = True
        
        # [*] Final status
        print("="*60)
        if self.device.startswith("cuda"):
            print("[OK] Whisper model loaded successfully on GPU")
            print(f"[DISK] GPU Memory Allocated: {torch.cuda.memory_allocated()/1024**2:.1f} MB")
        else:
            print("[OK] Whisper model loaded successfully on CPU")
            print("[!]  CPU mode: Transcription will be slower")
        print("="*60)
    
    def transcribe_guided(self, audio: np.ndarray, expected_words: list = None, language: str = "ar", return_diagnostics: bool = False):
        """
        🎯 GUIDED TRANSCRIPTION: Transcribe with expected words as prompt hint.
        
        This is similar to Tarteel's approach - give Whisper a hint about what
        vocabulary to expect, improving accuracy for Quran recitation.
        
        Args:
            audio: numpy array of audio samples (float32, 16kHz)
            expected_words: List of expected words (e.g. ["ٱهْدِنَا", "ٱلصِّرَٰطَ"])
            language: language code (default: "ar" for Arabic)
            return_diagnostics: If True, return dict with diagnostics
        
        Returns:
            Transcribed text (str) or dict with diagnostics
        """
        try:
            if audio.dtype != np.float32:
                audio = audio.astype(np.float32)
            
            max_val = np.max(np.abs(audio))
            if max_val > 1.0:
                audio = audio / max_val

            processed = self.processor(audio, sampling_rate=self.sampling_rate, return_tensors="pt")
            features = processed.get("input_features")
            if features is None:
                return self._format_response(None, {"rejected_reason": "no_features"}, return_diagnostics)

            features = features.to(self.device, dtype=self.torch_dtype)
            
            # 🎯 GUIDED: Create prompt from expected words
            generation_kwargs = self.generation_kwargs.copy()
            prompt_used = None
            
            if expected_words and len(expected_words) > 0:
                try:
                    # Use up to 3 upcoming words as context
                    prompt_text = " ".join(expected_words[:3])
                    
                    # 🔧 FIX: Enable guided prompting using decoder_input_ids
                    # This helps Whisper know what vocabulary to expect
                    token_list = self.processor.tokenizer.encode(prompt_text, add_special_tokens=False)
                    if token_list and len(token_list) > 0:
                        # Prepend with decoder_start_token_id for proper generation
                        decoder_start = [self.model.config.decoder_start_token_id] if hasattr(self.model.config, 'decoder_start_token_id') else []
                        full_prompt = decoder_start + token_list
                        prompt_ids = torch.tensor([full_prompt], dtype=torch.long, device=self.device)
                        generation_kwargs["decoder_input_ids"] = prompt_ids
                        print(f"[GUIDED] ✅ Prompting with: '{prompt_text[:30]}...' ({len(token_list)} tokens)")
                    
                    prompt_used = prompt_text
                except Exception as prompt_err:
                    print(f"[GUIDED] ⚠️ Context error (falling back to unprompted): {prompt_err}")

            with torch.no_grad():
                output = self.model.generate(features, **generation_kwargs)

            decoded = self.processor.batch_decode(output.sequences, skip_special_tokens=True)
            text = decoded[0].strip() if decoded else ""

            if not text:
                return self._format_response(None, {"rejected_reason": "empty", "guided": prompt_used is not None}, return_diagnostics)

            # Build diagnostics
            diagnostics = {
                "avg_logprob": self._compute_avg_logprob(output),
                "compression_ratio": self._compute_compression_ratio(text),
                "no_speech_prob": self._compute_no_speech_prob(output),
                "length": len(text),
                "arabic_ratio": self._calc_arabic_ratio(text),
                "repetition_ratio": self._calc_repetition_ratio(text),
                "guided": prompt_used is not None,
                "prompt": prompt_used,
                "rejected_reason": None,
            }

            # Apply standard validation (but more lenient for guided)
            avg_logprob = diagnostics["avg_logprob"]
            guided_logprob_threshold = self.logprob_threshold - 0.3  # More lenient when guided
            if avg_logprob is not None and avg_logprob < guided_logprob_threshold:
                diagnostics["rejected_reason"] = "low_logprob"
                diagnostics["raw_text"] = text
                if self._should_fallback(diagnostics):
                    diagnostics["fallback_used"] = True
                    return self._format_response(text, diagnostics, return_diagnostics)
                return self._format_response(None, diagnostics, return_diagnostics)

            # Compression check (more lenient for Arabic Quran with tashkeel)
            compression_ratio = diagnostics["compression_ratio"]
            if compression_ratio is not None and compression_ratio > 3.5:  # Higher for guided
                diagnostics["rejected_reason"] = "high_compression"
                diagnostics["raw_text"] = text
                return self._format_response(text, diagnostics, return_diagnostics)  # Still return text

            # No speech check
            no_speech_prob = diagnostics["no_speech_prob"]
            if no_speech_prob is not None and no_speech_prob > self.no_speech_threshold:
                diagnostics["rejected_reason"] = "no_speech"
                return self._format_response(None, diagnostics, return_diagnostics)

            # Arabic ratio check (more lenient for guided)
            if diagnostics["arabic_ratio"] < 0.3:  # Lower threshold for guided
                diagnostics["rejected_reason"] = "non_arabic"
                diagnostics["raw_text"] = text
                return self._format_response(text, diagnostics, return_diagnostics)  # Still return

            return self._format_response(text, diagnostics, return_diagnostics)
        
        except Exception as e:
            print(f"[GUIDED] Error: {e}, falling back to regular transcribe")
            return self.transcribe(audio, language, return_diagnostics)
    
    def transcribe_with_word_timestamps(self, audio: np.ndarray, expected_words: list = None, language: str = "ar"):
        """
        🎯 WORD-LEVEL TRANSCRIPTION: Get transcription with word-level timing.
        Uses the pipeline with return_timestamps="word" for precise word alignment.
        
        Args:
            audio: numpy array of audio samples (float32, 16kHz)
            expected_words: List of expected words (for context, not used in pipeline)
            language: language code (default: "ar" for Arabic)
        
        Returns:
            Dict with text, words (with timestamps), and chunks
        """
        try:
            if audio.dtype != np.float32:
                audio = audio.astype(np.float32)
            
            max_val = np.max(np.abs(audio))
            if max_val > 1.0:
                audio = audio / max_val
            
            # Use pipeline with word-level timestamps
            result = self.pipe(audio, return_timestamps="word")
            
            if result and "chunks" in result:
                words_with_timing = []
                for chunk in result["chunks"]:
                    word_text = chunk.get("text", "").strip()
                    timestamp = chunk.get("timestamp", (None, None))
                    
                    if word_text:
                        words_with_timing.append({
                            "text": word_text,
                            "start": timestamp[0] if timestamp else None,
                            "end": timestamp[1] if timestamp else None,
                        })
                
                return {
                    "text": result.get("text", ""),
                    "words": words_with_timing,
                    "chunks": result.get("chunks", []),
                }
            
            return {"text": result.get("text", "") if result else "", "words": [], "chunks": []}
        
        except Exception as e:
            print(f"[WORD_TIMESTAMPS] Error: {e}")
            return {"text": "", "words": [], "chunks": []}



    def transcribe(self, audio: np.ndarray, language: str = "ar", return_diagnostics: bool = False):
        """
        Transcribe audio array to text using HuggingFace Transformers Whisper
        
        Args:
            audio: numpy array of audio samples (float32, 16kHz)
            language: language code (default: "ar" for Arabic)
        
        Returns:
            Transcribed text (str) or None. If return_diagnostics=True, returns dict with text and diagnostics.
        """
        try:
            # Ensure audio is the correct format
            if audio.dtype != np.float32:
                audio = audio.astype(np.float32)
            
            max_val = np.max(np.abs(audio))
            if max_val > 1.0:
                audio = audio / max_val

            processed = self.processor(audio, sampling_rate=self.sampling_rate, return_tensors="pt")
            features = processed.get("input_features")
            if features is None:
                return None

            features = features.to(self.device, dtype=self.torch_dtype)

            with torch.no_grad():
                output = self.model.generate(features, **self.generation_kwargs)

            decoded = self.processor.batch_decode(output.sequences, skip_special_tokens=True)
            text = decoded[0].strip() if decoded else ""

            diagnostics = {
                "avg_logprob": self._compute_avg_logprob(output),
                "compression_ratio": None,
                "no_speech_prob": self._compute_no_speech_prob(output),
                "length": len(text),
                "arabic_ratio": 0.0,
                "repetition_ratio": 0.0,
                "rejected_reason": None,
            }

            if not text:
                diagnostics["rejected_reason"] = "empty_transcription"
                return self._format_response(None, diagnostics, return_diagnostics)

            diagnostics["compression_ratio"] = self._compute_compression_ratio(text)
            diagnostics["arabic_ratio"] = self._calc_arabic_ratio(text)
            diagnostics["repetition_ratio"] = self._calc_repetition_ratio(text)

            avg_logprob = diagnostics["avg_logprob"]
            if avg_logprob is not None and avg_logprob < self.logprob_threshold:
                diagnostics["rejected_reason"] = "low_logprob"
                diagnostics["raw_text"] = text
                if self._should_fallback(diagnostics):
                    diagnostics["fallback_used"] = True
                    return self._format_response(text, diagnostics, return_diagnostics)
                return self._format_response(None, diagnostics, return_diagnostics)

            compression_ratio = diagnostics["compression_ratio"]
            if compression_ratio is not None and compression_ratio > self.compression_ratio_threshold:
                diagnostics["rejected_reason"] = "high_compression"
                diagnostics["raw_text"] = text
                if self._should_fallback(diagnostics):
                    diagnostics["fallback_used"] = True
                    return self._format_response(text, diagnostics, return_diagnostics)
                return self._format_response(None, diagnostics, return_diagnostics)

            no_speech_prob = diagnostics["no_speech_prob"]
            if no_speech_prob is not None and no_speech_prob > self.no_speech_threshold:
                diagnostics["rejected_reason"] = "no_speech"
                diagnostics["raw_text"] = text
                return self._format_response(None, diagnostics, return_diagnostics)

            if diagnostics["arabic_ratio"] < self.min_arabic_ratio:
                diagnostics["rejected_reason"] = "non_arabic"
                diagnostics["raw_text"] = text
                if self._should_fallback(diagnostics):
                    diagnostics["fallback_used"] = True
                    return self._format_response(text, diagnostics, return_diagnostics)
                return self._format_response(None, diagnostics, return_diagnostics)

            if diagnostics["repetition_ratio"] >= self.max_repetition_ratio:
                diagnostics["rejected_reason"] = "repetitive"
                diagnostics["raw_text"] = text
                if self._should_fallback(diagnostics):
                    diagnostics["fallback_used"] = True
                    return self._format_response(text, diagnostics, return_diagnostics)
                return self._format_response(None, diagnostics, return_diagnostics)

            return self._format_response(text, diagnostics, return_diagnostics)
        
        except Exception as e:
            print(f"Transcription error: {e}")
            diagnostics = {"rejected_reason": "exception", "exception": str(e)}
            return self._format_response(None, diagnostics, return_diagnostics)
    
    def transcribe_with_timestamps(self, audio: np.ndarray, language: str = "ar"):
        """
        Transcribe audio with word-level timestamps using HuggingFace Transformers Whisper
        """
        try:
            # Ensure audio is the correct format
            if audio.dtype != np.float32:
                audio = audio.astype(np.float32)
            
            max_val = np.max(np.abs(audio))
            if max_val > 1.0:
                audio = audio / max_val

            return self.pipe(audio, return_timestamps=True)
        
        except Exception as e:
            print(f"Transcription error: {e}")
            return None
    
    def get_model_info(self):
        """
        Get information about the loaded model
        """
        info = {
            "model_type": "HuggingFace Transformers Whisper",
            "model_id": getattr(self, "model_id", None),
            "device": self.device,
            "torch_dtype": str(self.torch_dtype),
            "cuda_available": torch.cuda.is_available(),
        }
        
        if torch.cuda.is_available():
            info["gpu_name"] = torch.cuda.get_device_name(0)
            info["memory_allocated_mb"] = f"{torch.cuda.memory_allocated()/1024**2:.1f}"
            info["memory_reserved_mb"] = f"{torch.cuda.memory_reserved()/1024**2:.1f}"
        else:
            info["gpu_name"] = "N/A (using CPU)"
            info["memory_allocated_mb"] = "N/A"
        
        return info

    def _compute_avg_logprob(self, output) -> Optional[float]:
        try:
            scores = getattr(output, "scores", None)
            sequences = getattr(output, "sequences", None)
            if not scores or sequences is None:
                return None

            seq = sequences[0]
            tokens = []
            offset = seq.shape[0] - len(scores)
            for idx, logits in enumerate(scores):
                token_id = seq[offset + idx]
                logprob = torch.log_softmax(logits.float(), dim=-1)[token_id].item()
                tokens.append(logprob)

            return float(np.mean(tokens)) if tokens else None
        except Exception:
            return None

    def _compute_no_speech_prob(self, output) -> Optional[float]:
        try:
            scores = getattr(output, "scores", None)
            if not scores:
                return None

            no_speech_id = getattr(self.tokenizer, "no_speech_token_id", None)
            if no_speech_id is None:
                return None

            first_logits = scores[0]
            prob = torch.softmax(first_logits.float(), dim=-1)[no_speech_id].item()
            return float(prob)
        except Exception:
            return None

    def _compute_compression_ratio(self, text: str) -> Optional[float]:
        if not text:
            return None

        try:
            encoded = text.encode("utf-8")
            if not encoded:
                return None
            compressed = gzip.compress(encoded)
            return len(compressed) / len(encoded)
        except Exception:
            return None

    def _is_mostly_arabic(self, text: str) -> bool:
        return self._calc_arabic_ratio(text) >= self.min_arabic_ratio

    def _is_repetitive(self, text: str) -> bool:
        return self._calc_repetition_ratio(text) >= self.max_repetition_ratio

    def _build_token_suppression_list(self) -> list[int]:
        suppressed = set()
        vocab = self.tokenizer.get_vocab() if hasattr(self, "tokenizer") else {}

        for token, idx in vocab.items():
            clean = token.replace("▁", "")
            if not clean:
                continue
            if any("A" <= ch <= "Z" or "a" <= ch <= "z" for ch in clean):
                suppressed.add(idx)
            if any(ch.isdigit() for ch in clean):
                suppressed.add(idx)

        for special in getattr(self.tokenizer, "all_special_ids", []):
            suppressed.discard(special)

        return sorted(suppressed)

    def _calc_arabic_ratio(self, text: str) -> float:
        letters = [c for c in text if c.isalpha()]
        if not letters:
            return 0.0

        arabic_letters = [
            c
            for c in letters
            if ("\u0600" <= c <= "\u06FF") or ("\u0750" <= c <= "\u077F") or ("\u08A0" <= c <= "\u08FF")
        ]
        return len(arabic_letters) / len(letters)

    def _calc_repetition_ratio(self, text: str) -> float:
        tokens = [t for t in text.split() if t]
        if len(tokens) < self.min_token_count:
            return 0.0

        counts = Counter(tokens)
        most_common = counts.most_common(1)
        if not most_common:
            return 0.0

        return most_common[0][1] / len(tokens)

    def _format_response(self, text: Optional[str], diagnostics: dict, return_diagnostics: bool):
        self.last_diagnostics = diagnostics
        if return_diagnostics:
            return {"text": text, "diagnostics": diagnostics}
        return text

    def _should_fallback(self, diagnostics: dict) -> bool:
        if not self.allow_fallback:
            return False
        text = diagnostics.get("raw_text")
        if not text:
            return False

        reason = diagnostics.get("rejected_reason")
        if reason == "no_speech":
            return False

        avg_logprob = diagnostics.get("avg_logprob")
        if avg_logprob is not None and avg_logprob < -2.5:
            return False

        arabic_ratio = diagnostics.get("arabic_ratio", 0.0)
        if reason == "non_arabic" and arabic_ratio < 0.35:
            return False

        return True
