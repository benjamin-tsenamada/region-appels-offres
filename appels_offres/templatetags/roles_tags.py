
from django import template

from appels_offres.permissions import (
    est_administrateur as utilisateur_est_administrateur,
    peut_synchroniser as utilisateur_peut_synchroniser,
)

register = template.Library()


@register.simple_tag
def role_est_administrateur(user):
    """Vérifie si l'utilisateur possède le rôle Administrateur."""
    return utilisateur_est_administrateur(user)


@register.simple_tag
def role_peut_synchroniser(user):
    """Vérifie si l'utilisateur peut lancer une synchronisation."""
    return utilisateur_peut_synchroniser(user)
