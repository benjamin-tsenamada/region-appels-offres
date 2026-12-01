
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from appels_offres.permissions import (
    peut_consulter_activites,
    peut_corriger_classification,
    peut_gerer_parametres,
    peut_gerer_utilisateurs,
    peut_synchroniser,
)


def role_requis(test_permission):
    """
    Protège une vue selon une règle de permission.

    - Utilisateur non connecté : redirection vers la connexion.
    - Utilisateur connecté sans autorisation : réponse HTTP 403.
    """
    def decorateur(vue):
        @wraps(vue)
        @login_required
        def vue_protegee(request, *args, **kwargs):
            if not test_permission(request.user):
                raise PermissionDenied(
                    "Vous ne disposez pas des autorisations nécessaires."
                )

            return vue(request, *args, **kwargs)

        return vue_protegee

    return decorateur


# Administrateur uniquement.
administrateur_requis = role_requis(
    peut_gerer_utilisateurs
)

parametres_administrateur_requis = role_requis(
    peut_gerer_parametres
)


# Administrateur ou Responsable.
correction_autorisee = role_requis(
    peut_corriger_classification
)

synchronisation_autorisee = role_requis(
    peut_synchroniser
)

consultation_activites_autorisee = role_requis(
    peut_consulter_activites
)
