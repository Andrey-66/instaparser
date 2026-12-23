import logging
import os

import requests

logger = logging.getLogger(__name__)


def get_story_settings():
    try:
        response = requests.get(
            f'{os.environ["URL"]}/api/story-direct-settings',
            headers={'Authorization': f'Bearer {os.environ["TELEGRAM_TOKEN"]}'},
            timeout=10,
        )
        response.raise_for_status()
        settings = response.json()
        return settings['recipient'], settings['thread_id']
    except (requests.RequestException, ValueError, KeyError):
        logger.warning('Could not load Instagram Direct settings from API')
        return None
