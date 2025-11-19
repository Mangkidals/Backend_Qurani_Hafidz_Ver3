"""
Audio Stream Monitor

Monitors real-time audio stream quality during WebSocket connection.
Tracks quality history and sends alerts when quality degrades.
"""

import asyncio
from typing import Dict, List, Optional
from collections import deque
import numpy as np


class AudioStreamMonitor:
    """Monitor audio quality in real-time during streaming"""
    
    def __init__(
        self,
        alert_threshold: int = 3,
        history_size: int = 20,
        check_interval_sec: float = 3.0
    ):
        """
        Initialize Audio Stream Monitor
        
        Args:
            alert_threshold: Number of consecutive bad samples before alert
            history_size: Number of quality measurements to keep in history
            check_interval_sec: How often to send metrics updates
        """
        self.alert_threshold = alert_threshold
        self.history_size = history_size
        self.check_interval_sec = check_interval_sec
        
        # State
        self.quality_history = deque(maxlen=history_size)
        self.bad_quality_count = 0
        self.last_alert_time = 0
        self.alert_sent = False
        self.metrics_count = 0
    
    async def monitor_chunk(
        self,
        websocket,
        quality_result: Dict,
        timestamp: Optional[float] = None
    ):
        """
        Monitor a single audio chunk quality
        
        Args:
            websocket: WebSocket connection
            quality_result: Quality analysis result from AudioQualityAnalyzer
            timestamp: Optional timestamp
        """
        if timestamp is None:
            import time
            timestamp = time.time()
        
        # Add to history
        self.quality_history.append({
            "timestamp": timestamp,
            "optimal": quality_result["optimal_for_recognition"],
            "snr_db": quality_result["snr_db"],
            "volume_db": quality_result["volume_db"],
            "clarity_score": quality_result["clarity_score"],
            "primary_issue": quality_result["primary_issue"]
        })
        
        # Track bad quality
        if not quality_result["optimal_for_recognition"]:
            self.bad_quality_count += 1
        else:
            # Reset counter on good quality
            self.bad_quality_count = 0
            self.alert_sent = False
        
        # Send alert if threshold reached
        if self.bad_quality_count >= self.alert_threshold and not self.alert_sent:
            await self._send_quality_alert(websocket, quality_result)
            self.alert_sent = True
            self.last_alert_time = timestamp
        
        # Send periodic metrics update
        self.metrics_count += 1
        if self.metrics_count % 3 == 0:  # Every 3 chunks
            await self._send_metrics_update(websocket, quality_result, timestamp)
    
    async def _send_quality_alert(
        self,
        websocket,
        quality_result: Dict
    ):
        """Send quality alert to frontend"""
        try:
            alert_message = {
                "type": "audio_quality_alert",
                "severity": self._determine_severity(quality_result),
                "issue": quality_result["primary_issue"],
                "message": self._get_alert_message(quality_result["primary_issue"]),
                "metrics": {
                    "snr_db": float(quality_result["snr_db"]),
                    "volume_db": float(quality_result["volume_db"]),
                    "clarity_score": float(quality_result["clarity_score"])
                },
                "recommendations": quality_result["recommendations"],
                "consecutive_bad_samples": int(self.bad_quality_count)
            }
            
            await websocket.send_json(alert_message)
        except Exception as e:
            # Don't crash on send failure
            print(f"[WARN] Failed to send quality alert: {e}")
    
    async def _send_metrics_update(
        self,
        websocket,
        quality_result: Dict,
        timestamp: float
    ):
        """Send periodic metrics update"""
        try:
            # Calculate average metrics from recent history
            if len(self.quality_history) > 0:
                recent_snr = np.mean([h["snr_db"] for h in self.quality_history])
                recent_volume = np.mean([h["volume_db"] for h in self.quality_history])
                recent_clarity = np.mean([h["clarity_score"] for h in self.quality_history])
                optimal_ratio = sum(h["optimal"] for h in self.quality_history) / len(self.quality_history)
            else:
                recent_snr = quality_result["snr_db"]
                recent_volume = quality_result["volume_db"]
                recent_clarity = quality_result["clarity_score"]
                optimal_ratio = 1.0 if quality_result["optimal_for_recognition"] else 0.0
            
            metrics_message = {
                "type": "audio_metrics",
                "timestamp": timestamp,
                "current": {
                    "snr_db": round(quality_result["snr_db"], 2),
                    "volume_db": round(quality_result["volume_db"], 2),
                    "clarity_score": round(quality_result["clarity_score"], 2),
                    "optimal": quality_result["optimal_for_recognition"]
                },
                "average": {
                    "snr_db": round(recent_snr, 2),
                    "volume_db": round(recent_volume, 2),
                    "clarity_score": round(recent_clarity, 2),
                    "optimal_ratio": round(optimal_ratio, 2)
                }
            }
            
            await websocket.send_json(metrics_message)
        except Exception as e:
            # Don't crash on send failure
            pass
    
    def _determine_severity(self, quality_result: Dict) -> str:
        """Determine alert severity based on quality metrics"""
        issue = quality_result["primary_issue"]
        
        if issue == "clipping":
            return "critical"
        
        if issue == "volume_too_low" and quality_result["volume_db"] < -40:
            return "high"
        
        if issue == "background_noise" and quality_result["snr_db"] < 5:
            return "high"
        
        if quality_result["clarity_score"] < 40:
            return "high"
        
        return "medium"
    
    def _get_alert_message(self, issue: str) -> str:
        """Get user-friendly alert message"""
        messages = {
            "clipping": "Audio mengalami distorsi! Kurangi volume mikrofon.",
            "volume_too_low": "Suara terlalu pelan! Dekatkan mikrofon atau bicara lebih keras.",
            "volume_too_high": "Suara terlalu keras! Jauhkan sedikit mikrofon.",
            "background_noise": "Suara latar belakang terlalu keras! Cari tempat lebih tenang.",
            "poor_clarity": "Artikulasi kurang jelas! Bicara lebih pelan dan jelas.",
            "empty_audio": "Audio tidak terdeteksi! Periksa mikrofon Anda."
        }
        
        return messages.get(issue, "Kualitas audio tidak optimal.")
    
    def get_statistics(self) -> Dict:
        """Get summary statistics from monitoring history"""
        if not self.quality_history:
            return {
                "total_samples": 0,
                "optimal_samples": 0,
                "optimal_percentage": 0.0,
                "average_snr_db": 0.0,
                "average_volume_db": 0.0,
                "average_clarity": 0.0
            }
        
        history_list = list(self.quality_history)
        
        return {
            "total_samples": len(history_list),
            "optimal_samples": sum(h["optimal"] for h in history_list),
            "optimal_percentage": round(
                sum(h["optimal"] for h in history_list) / len(history_list) * 100, 2
            ),
            "average_snr_db": round(
                np.mean([h["snr_db"] for h in history_list]), 2
            ),
            "average_volume_db": round(
                np.mean([h["volume_db"] for h in history_list]), 2
            ),
            "average_clarity": round(
                np.mean([h["clarity_score"] for h in history_list]), 2
            ),
            "common_issues": self._get_common_issues(history_list)
        }
    
    def _get_common_issues(self, history: List[Dict]) -> List[str]:
        """Find most common quality issues"""
        issue_counts = {}
        for h in history:
            if not h["optimal"]:
                issue = h["primary_issue"]
                issue_counts[issue] = issue_counts.get(issue, 0) + 1
        
        # Sort by frequency
        sorted_issues = sorted(issue_counts.items(), key=lambda x: x[1], reverse=True)
        
        return [issue for issue, count in sorted_issues[:3]]
    
    def reset(self):
        """Reset monitor state"""
        self.quality_history.clear()
        self.bad_quality_count = 0
        self.alert_sent = False
        self.metrics_count = 0
