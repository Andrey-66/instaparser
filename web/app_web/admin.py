from flask import redirect, url_for
from flask_admin import Admin
from app_web.views_registry import SecureAdminIndexView
from flask_admin.menu import MenuLink
from flask_login import logout_user, login_required

def admin_logout():
    logout_user()
    return redirect(url_for('auth.login'))


def setup_admin():
    """Минимальная админка без циклических импортов."""
    from . import app
    from .db import database
    admin = Admin(
        app,
        name='Admin',
        index_view=SecureAdminIndexView(),
        template_mode='bootstrap3'
    )
    app.add_url_rule('/admin/logout', 'admin_logout', login_required(admin_logout))
    admin.add_link(MenuLink(name='Выйти', endpoint='admin_logout'))

    from app_web.admins.base import BaseAdminView
    from app_web.models import Profile
    admin.add_view(BaseAdminView(Profile, database.session))
    from app_web.models import Subscription
    admin.add_view(BaseAdminView(Subscription, database.session))
    from app_web.models import Post
    from app_web.admins.post import PostAdminView
    admin.add_view(PostAdminView(Post, database.session))
    from app_web.models import TelegramUser
    admin.add_view(BaseAdminView(TelegramUser, database.session))
    from app_web.admins.invites import TelegramInviteView
    admin.add_view(TelegramInviteView(name='Приглашения', endpoint='telegram_invites'))
    from app_web.admins.story_settings import StorySettingsView
    admin.add_view(StorySettingsView(name='Настройки Stories', endpoint='story_direct_admin'))
