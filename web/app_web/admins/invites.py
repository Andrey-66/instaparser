import json
import os
import secrets
from datetime import datetime, timedelta
from hashlib import sha256
from urllib.request import urlopen

from flask import flash, make_response, redirect, request, url_for
from flask_admin import BaseView, expose
from flask_login import current_user
from flask_wtf import FlaskForm

from app_web.db import database
from app_web.models import TelegramInvite


class TelegramInviteView(BaseView):
    def is_accessible(self):
        return current_user.is_authenticated

    def inaccessible_callback(self, name, **kwargs):
        return redirect(url_for('auth.login', next=request.url))

    @expose('/', methods=['GET', 'POST'])
    def index(self):
        form = FlaskForm()
        link = None
        if form.validate_on_submit():
            bot_token = os.environ.get('TOKEN')
            try:
                if not bot_token:
                    raise ValueError('Missing TOKEN')
                with urlopen(f'https://api.telegram.org/bot{bot_token}/getMe', timeout=10) as response:
                    bot_username = json.load(response)['result']['username']
            except (OSError, ValueError, KeyError):
                flash('Не удалось получить имя бота Telegram.', 'error')
            else:
                token = secrets.token_urlsafe(32)
                invite = TelegramInvite(
                    token_hash=sha256(token.encode()).hexdigest(),
                    expires_at=datetime.utcnow() + timedelta(hours=24),
                )
                database.session.add(invite)
                database.session.commit()
                link = f'https://t.me/{bot_username}?start={token}'
        response = make_response(self.render('admin/invites.html', form=form, link=link))
        response.headers['Cache-Control'] = 'no-store'
        return response
