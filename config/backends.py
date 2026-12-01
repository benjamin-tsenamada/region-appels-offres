
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailOrUsernameBackend(ModelBackend):
    """
    Authentification avec adresse e-mail ou nom d'utilisateur.
    Compatible avec les comptes Django existants.
    """

    def authenticate(
        self,
        request,
        username=None,
        password=None,
        **kwargs
    ):
        UserModel = get_user_model()

        if username is None:
            username = kwargs.get(UserModel.USERNAME_FIELD)

        if not username or not password:
            return None

        # Si l'identifiant contient @, rechercher une adresse e-mail.
        if "@" in username:
            users = UserModel.objects.filter(
                email__iexact=username.strip()
            )

            # Refuser les adresses absentes ou partagées par plusieurs comptes.
            if users.count() != 1:
                return None

            user = users.first()

            return super().authenticate(
                request,
                username=user.get_username(),
                password=password,
            )

        # Sinon, conserver la connexion classique par nom d'utilisateur.
        return super().authenticate(
            request,
            username=username,
            password=password,
        )
