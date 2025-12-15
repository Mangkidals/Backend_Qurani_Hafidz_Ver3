# app/routers/websocket_router.py
"""
WebSocket Router
Handles WebSocket connections for real-time audio streaming
"""

import json
import time
import base64
from typing import Dict
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import numpy as np

router = APIRouter(tags=["WebSocket"])


class ConnectionManager:
    """Manages WebSocket connections"""
    
    def __init__(self):
        self.active_connections: Dict[str, dict] = {}  # session_id -> data
        self.websocket_sessions: Dict[WebSocket, str] = {}  # websocket -> session_id
    
    async def connect(self, websocket: WebSocket, session_id: str):
        await websocket.accept()
        self.websocket_sessions[websocket] = session_id
        if session_id in self.active_connections:
            self.active_connections[session_id]["websocket"] = websocket
    
    def disconnect(self, websocket: WebSocket):
        if websocket in self.websocket_sessions:
            session_id = self.websocket_sessions[websocket]
            if session_id in self.active_connections:
                self.active_connections[session_id].pop("websocket", None)
            del self.websocket_sessions[websocket]
    
    def get_session(self, session_id: str) -> dict:
        return self.active_connections.get(session_id, {})
    
    def set_session(self, session_id: str, data: dict):
        self.active_connections[session_id] = data
    
    def remove_session(self, session_id: str):
        if session_id in self.active_connections:
            del self.active_connections[session_id]


# Global connection manager instance
manager = ConnectionManager()


def get_manager() -> ConnectionManager:
    """Get the global connection manager"""
    return manager


@router.websocket("/ws/live/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    """WebSocket endpoint for basic live recitation"""
    await manager.connect(websocket, session_id)
    
    # Send connection acknowledgment
    await websocket.send_json({
        "type": "connection_ack",
        "session_id": session_id,
        "message": "WebSocket connected successfully"
    })
    
    try:
        while True:
            # Receive message from client (can be JSON or binary audio data)
            try:
                data = await websocket.receive_text()
                message = json.loads(data)
                msg_type = message.get("type")
            except:
                # Handle binary audio data
                audio_data = await websocket.receive_bytes()
                await _process_audio_binary(websocket, session_id, audio_data)
                continue
            
            if msg_type == "connect":
                # Flutter client connecting
                await websocket.send_json({
                    "type": "session_connected",
                    "session_id": session_id,
                    "message": "Ready for audio"
                })
            
            elif msg_type == "audio_chunk":
                # Process audio chunk
                audio_data = message.get("audio_data")
                if audio_data:
                    await _process_audio_chunk_b64(websocket, session_id, audio_data)
            
            elif msg_type == "heartbeat":
                # Respond to heartbeat
                await websocket.send_json({
                    "type": "heartbeat_ack",
                    "timestamp": time.time()
                })
    
    except WebSocketDisconnect:
        manager.disconnect(websocket)
        print("Client disconnected")
    except Exception as e:
        print(f"Error: {e}")
        await websocket.send_json({
            "type": "error",
            "message": str(e)
        })
        manager.disconnect(websocket)


async def _process_audio_binary(websocket: WebSocket, session_id: str, audio_data: bytes):
    """Process binary audio data from WebSocket"""
    try:
        # Convert audio bytes to numpy array
        audio_array = np.frombuffer(audio_data, dtype=np.int16)
        audio_float = audio_array.astype(np.float32) / 32768.0
        
        # Get session data
        session_data = manager.get_session(session_id)
        if not session_data:
            return
        
        # Add to buffer
        if "audio_buffer" not in session_data:
            session_data["audio_buffer"] = []
        session_data["audio_buffer"].extend(audio_float.tolist())
        
        # Update session
        manager.set_session(session_id, session_data)
        
    except Exception as e:
        print(f"Error processing binary audio: {e}")


async def _process_audio_chunk_b64(websocket: WebSocket, session_id: str, audio_base64: str):
    """Process base64 encoded audio data"""
    try:
        # Decode base64 audio
        audio_bytes = base64.b64decode(audio_base64)
        await _process_audio_binary(websocket, session_id, audio_bytes)
    except Exception as e:
        print(f"Error processing base64 audio: {e}")
