
from django.contrib.auth.models import Group


# Noms officiels des rôles de la plateforme.
ROLE_ADMINISTRATEUR = "Administrateur"
ROLE_RESPONSABLE = "Responsable"
ROLE_AGENT = "Agent"

ROLES_AUTORISES = (
    ROLE_ADMINISTRATEUR,
    ROLE_RESPONSABLE,
    ROLE_AGENT,
)


def utilisateur_authentifie(user):
    """Vérifie que l'utilisateur est connecté et actif."""
    return (
        user.is_authenticated
        and user.is_active
    )


def utilisateur_a_role(user, role):
    """Vérifie qu'un utilisateur possède un rôle précis."""
    if not utilisateur_authentifie(user):
        return False

    if role not in ROLES_AUTORISES:
        return False

    return user.groups.filter(name=role).exists()


def est_administrateur(user):
    """Vérifie si l'utilisateur possède le rôle Administrateur."""
    return utilisateur_a_role(user, ROLE_ADMINISTRATEUR)


def est_responsable(user):
    """Vérifie si l'utilisateur possède le rôle Responsable."""
    return utilisateur_a_role(user, ROLE_RESPONSABLE)


def est_agent(user):
    """Vérifie si l'utilisateur possède le rôle Agent."""
    return utilisateur_a_role(user, ROLE_AGENT)


def peut_gerer_utilisateurs(user):
    """Seul l'Administrateur peut gérer les comptes."""
    return est_administrateur(user)


def peut_gerer_parametres(user):
    """Seul l'Administrateur peut gérer les paramètres."""
    return est_administrateur(user)


def peut_corriger_classification(user):
    """L'Administrateur et le Responsable peuvent corriger l'IA."""
    return (
        est_administrateur(user)
        or est_responsable(user)
    )


def peut_synchroniser(user):
    """L'Administrateur et le Responsable peuvent synchroniser les AO."""
    return (
        est_administrateur(user)
        or est_responsable(user)
    )


def peut_consulter_activites(user):
    """L'Administrateur et le Responsable peuvent consulter les activités."""
    return (
        est_administrateur(user)
        or est_responsable(user)
    )


def peut_generer_rapports(user):
    """Les trois rôles peuvent générer des rapports."""
    return utilisateur_authentifie(user)
