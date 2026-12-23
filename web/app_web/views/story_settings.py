import os
from hmac import compare_digest

from flask import Blueprint, jsonify, request

from app_web.db import database
from app_web.models import StoryDirectSettings

router = Blueprint('story_settings', __name__, url_prefix='/api')


def get_story_settings():
    settings = database.session.get(StoryDirectSettings, 1)
    if settings is None:
        return {'recipient': 'gwawladebola', 'thread_id': '18016020287648589'}
    return {'recipient': settings.recipient, 'thread_id': settings.thread_id}


@router.route('/story-direct-settings', methods=['GET'])
def story_direct_settings():
    token = os.environ.get('TOKEN')
    authorization = request.headers.get('Authorization', '')
    if not token or not compare_digest(authorization.encode(), f'Bearer {token}'.encode()):
        return jsonify({}), 401
    response = jsonify(get_story_settings())
    response.headers['Cache-Control'] = 'no-store'
    return response
