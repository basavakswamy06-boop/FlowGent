import logging
import os

# Set up structured logging for analytics
os.makedirs('logs', exist_ok=True)
analytics_logger = logging.getLogger('analytics')
analytics_logger.setLevel(logging.INFO)
handler = logging.FileHandler('logs/telemetry.log')
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
handler.setFormatter(formatter)
analytics_logger.addHandler(handler)

import json

def track_event(user_id: str, event_type: str, details: dict = None):
    """
    event_type: 'search', 'recommendation', 'swap', 'conversion', 'error'
    """
    event_data = {
        "user_id": user_id,
        "event_type": event_type,
        "details": details or {}
    }
    analytics_logger.info(json.dumps(event_data))
