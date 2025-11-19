"""
WebSocket endpoint for Mushaf page sliding and word verification
Tarteel-like sliding experience
"""
import asyncio
import base64
import json
from typing import Dict, Optional
from fastapi import WebSocket, WebSocketDisconnect
import numpy as np

class MushafWebSocketHandler:
    def __init__(self, websocket: WebSocket, whisper_service, text_aligner):
        self.websocket = websocket
        self.whisper_service = whisper_service
        self.text_aligner = text_aligner
        
        # Session state
        self.current_page = 1
        self.current_line = 0
        self.current_word_index = 0
        self.page_data = None
        self.words_list = []  # Flattened list of all words on page
        
        # Audio buffer
        self.audio_buffer = []
        self.sample_rate = 16000
        
    async def handle(self):
        """Main handler for WebSocket connection"""
        try:
            await self.websocket.accept()
            print(f"[Mushaf WS] Client connected")
            
            # Load initial page
            await self.load_page(1)
            
            while True:
                # Receive message from client
                data = await self.websocket.receive_text()
                message = json.loads(data)
                
                await self.handle_message(message)
                
        except WebSocketDisconnect:
            print(f"[Mushaf WS] Client disconnected")
        except Exception as e:
            print(f"[Mushaf WS] Error: {e}")
            await self.send_error(str(e))
    
    async def handle_message(self, message: Dict):
        """Handle incoming messages"""
        msg_type = message.get("type")
        
        if msg_type == "load_page":
            page_num = message.get("page", 1)
            await self.load_page(page_num)
            
        elif msg_type == "audio":
            audio_data = message.get("data")
            await self.process_audio(audio_data)
            
        elif msg_type == "navigate_page":
            direction = message.get("direction", "next")
            await self.navigate_page(direction)
            
        elif msg_type == "reset_page":
            await self.reset_current_page()
            
        elif msg_type == "heartbeat":
            await self.send_message({"type": "pong"})
    
    async def load_page(self, page_number: int):
        """Load Mushaf page data"""
        print(f"[Mushaf WS] Loading page {page_number}")
        
        # Load from database
        page_data = await self.text_aligner.get_mushaf_page(page_number)
        
        if page_data.get('error'):
            await self.send_error(page_data['error'])
            return
        
        self.current_page = page_number
        self.page_data = page_data
        self.current_line = 0
        self.current_word_index = 0
        
        # Flatten words for easy tracking
        self.words_list = []
        for line in page_data.get('lines', []):
            for word in line.get('words', []):
                self.words_list.append(word)
        
        # Send page data to client
        await self.send_message({
            "type": "page_loaded",
            "page_data": page_data
        })
        
        # Prefetch adjacent pages
        adjacent_pages = [page_number - 1, page_number + 1]
        asyncio.create_task(
            self.text_aligner.prefetch_mushaf_pages([p for p in adjacent_pages if 1 <= p <= 604])
        )
        
        print(f"[Mushaf WS] Page {page_number} loaded: {len(self.words_list)} words")
    
    async def process_audio(self, audio_base64: str):
        """Process audio chunk and verify word"""
        try:
            # Decode audio
            audio_bytes = base64.b64decode(audio_base64)
            audio_array = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            
            # Add to buffer
            self.audio_buffer.extend(audio_array)
            
            # Process if buffer has enough data (e.g., 1 second)
            min_samples = self.sample_rate * 1  # 1 second
            if len(self.audio_buffer) >= min_samples:
                await self.verify_current_word()
                
        except Exception as e:
            print(f"[Mushaf WS] Audio processing error: {e}")
            await self.send_error(f"Audio processing failed: {e}")
    
    async def verify_current_word(self):
        """Verify current word against transcription"""
        if not self.words_list or self.current_word_index >= len(self.words_list):
            await self.send_message({
                "type": "page_complete",
                "page": self.current_page
            })
            self.audio_buffer = []
            return
        
        # Get current expected word
        current_word = self.words_list[self.current_word_index]
        expected_text = current_word['text']
        
        # Transcribe audio
        audio_np = np.array(self.audio_buffer)
        result = await self.whisper_service.transcribe_audio(audio_np, self.sample_rate)
        
        if not result or not result.get('text'):
            # Not enough speech detected, keep buffering
            return
        
        transcribed_text = result['text'].strip()
        
        # Compare with expected word
        comparison = self.text_aligner.align_single_word(transcribed_text, expected_text)
        
        status = comparison['status']
        similarity = comparison['similarity']
        
        # Send feedback
        await self.send_message({
            "type": "word_feedback",
            "word_id": current_word['id'],
            "status": status,
            "similarity": similarity,
            "transcribed": transcribed_text,
            "expected": expected_text
        })
        
        # If correct, move to next word
        if status == "correct":
            self.current_word_index += 1
            
            # Send current word update
            if self.current_word_index < len(self.words_list):
                next_word = self.words_list[self.current_word_index]
                await self.send_message({
                    "type": "current_word",
                    "word_id": next_word['id']
                })
        
        # Clear buffer
        self.audio_buffer = []
    
    async def navigate_page(self, direction: str):
        """Navigate to next/previous page"""
        if direction == "next":
            new_page = min(self.current_page + 1, 604)
        else:  # prev
            new_page = max(self.current_page - 1, 1)
        
        if new_page != self.current_page:
            await self.load_page(new_page)
    
    async def reset_current_page(self):
        """Reset verification on current page"""
        self.current_word_index = 0
        self.audio_buffer = []
        
        if self.words_list:
            first_word = self.words_list[0]
            await self.send_message({
                "type": "current_word",
                "word_id": first_word['id']
            })
    
    async def send_message(self, message: Dict):
        """Send message to client"""
        await self.websocket.send_text(json.dumps(message))
    
    async def send_error(self, error_message: str):
        """Send error message to client"""
        await self.send_message({
            "type": "error",
            "message": error_message
        })
