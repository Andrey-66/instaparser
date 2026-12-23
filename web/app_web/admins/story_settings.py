import re

from flask import flash, redirect, request, url_for
from flask_admin import BaseView, expose
from flask_login import current_user
from flask_wtf import FlaskForm
from wtforms import StringField
from wtforms.validators import InputRequired, Regexp, ValidationError

from app_web.db import database
from app_web.models import StoryDirectSettings
from app_web.views.story_settings import get_story_settings


class StorySettingsForm(FlaskForm):
    recipient = StringField('Instagram получателя', filters=[lambda value: value.strip().lstrip('@') if value else value], validators=[
        InputRequired(), Regexp(r'\A[A-Za-z0-9._]{1,30}\Z', message='Введите имя Instagram без ссылки.'),
    ])
    thread_id = StringField('ID или ссылка на переписку Direct', validators=[InputRequired()])

    def validate_thread_id(self, field):
        match = re.fullmatch(r'(?:https://(?:www\.)?instagram\.com/direct/t/)?([0-9]{1,64})/?', field.data.strip())
        if not match:
            raise ValidationError('Введите числовой ID или ссылку на переписку Instagram Direct.')
        field.data = match.group(1)


class StorySettingsView(BaseView):
    def is_accessible(self):
        return current_user.is_authenticated

    def inaccessible_callback(self, name, **kwargs):
        return redirect(url_for('auth.login', next=request.url))

    @expose('/', methods=['GET', 'POST'])
    def index(self):
        form = StorySettingsForm(data=get_story_settings())
        if form.validate_on_submit():
            settings = database.session.get(StoryDirectSettings, 1)
            if settings is None:
                settings = StoryDirectSettings(id=1)
                database.session.add(settings)
            settings.recipient = form.recipient.data
            settings.thread_id = form.thread_id.data
            database.session.commit()
            flash('Настройки Stories сохранены.', 'success')
            return redirect(url_for('.index'))
        return self.render('admin/story_settings.html', form=form)
