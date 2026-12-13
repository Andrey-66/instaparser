import logging
import os

import click
from dotenv import load_dotenv
from flask.cli import with_appcontext

from app_web.db import database
from app_web.models import AdminUser

logger = logging.getLogger(__name__)

def create_initilal_admin(app, username='admin'):
    load_dotenv()
    password = os.getenv('INITIAL_ADMIN_PASSWORD')
    if not password:
        logger.error('Environment variable INITIAL_ADMIN_PASSWORD for admin is empty')
        return None
    with app.app_context():
        if AdminUser.query.first():
            return None
        if not password:
            return None
        admin = AdminUser(
            username=username,
        )
        admin.set_password(password)
        database.session.add(admin)
        database.session.commit()
        logger.info('Admin user created')
        return admin


@click.command('set-admin-password')
@click.argument('username', default='admin')
@with_appcontext
def set_admin_password(username):
    """Change the password of an existing Flask admin."""
    admin = AdminUser.query.filter_by(username=username).one_or_none()
    if admin is None:
        raise click.ClickException(f'Admin {username!r} not found.')

    password = click.prompt('New password', hide_input=True, confirmation_prompt=True)
    if not password.strip():
        raise click.ClickException('The password cannot be blank.')

    admin.set_password(password)
    database.session.commit()
    click.echo(f'Password updated for {username!r}.')
