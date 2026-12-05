"""
Authentication backends for the accounts application.

The custom user model authenticates by email (``USERNAME_FIELD = 'email'``)
but the login form accepts a username or an email address. Django's default
``ModelBackend`` resolves the submitted identity against ``USERNAME_FIELD``
only, so it can never match a username. This backend accepts either
identifier, preferring an exact email match when both exist.
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailOrUsernameModelBackend(ModelBackend):
    """Authenticate by case-insensitive email or username."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        User = get_user_model()
        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)
        if username is None or password is None:
            return None

        user = self._resolve_user(User, username)
        if user is None:
            User().set_password(password)
            return None

        if self.user_can_authenticate(user) and user.check_password(password):
            return user
        return None

    @staticmethod
    def _resolve_user(User, username):
        try:
            return User.objects.get(email__iexact=username)
        except User.DoesNotExist:
            pass
        except User.MultipleObjectsReturned:
            return None

        try:
            return User.objects.get(username__iexact=username)
        except (User.DoesNotExist, User.MultipleObjectsReturned):
            return None
