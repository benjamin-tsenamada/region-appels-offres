
from django.urls import path

from . import user_views, views, settings_views, rapports_views

app_name = "appels_offres"

urlpatterns = [
    # Tableau de bord et consultation
    path("", views.dashboard, name="dashboard"),
    path("statistiques/", views.statistiques, name="statistiques"),
    path("appels/", views.liste_appels, name="liste_appels"),
    path("appels/<int:pk>/", views.detail_appel, name="detail_appel"),

    # Classification automatique
    path(
        "classification/<int:classification_id>/corriger/",
        views.corriger_prediction,
        name="corriger_prediction",
    ),
    path("performance-ia/", views.performance_ia, name="performance_ia"),

    # Carte et données géographiques
    path("carte/", views.carte, name="carte"),
    path("api/carte-data/", views.carte_data, name="carte_data"),
    path("api/regions-data/", views.regions_data, name="regions_data"),

    # Synchronisation ARMP
    path("synchronisation/", views.synchronisation, name="synchronisation"),
    path(
        "synchronisation/lancer/",
        views.lancer_synchronisation,
        name="lancer_synchronisation",
    ),

    # Notifications
    path(
        "notifications/",
        views.liste_notifications,
        name="liste_notifications",
    ),
    path(
        "notifications/<int:pk>/lire/",
        views.marquer_notification_lue,
        name="marquer_notification_lue",
    ),
    path(
        "notifications/lire-tout/",
        views.marquer_toutes_notifications_lues,
        name="marquer_toutes_notifications_lues",
    ),
    path(
        "notifications/<int:pk>/ouvrir/",
        views.ouvrir_notification,
        name="ouvrir_notification",
    ),

    # Gestion des utilisateurs
    path(
        "utilisateurs/",
        user_views.gestion_utilisateurs,
        name="gestion_utilisateurs",
    ),
    path(
        "utilisateurs/creer/",
        user_views.creer_utilisateur,
        name="creer_utilisateur",
    ),
    path(
        "utilisateurs/<int:user_id>/modifier/",
        user_views.modifier_utilisateur,
        name="modifier_utilisateur",
    ),
    path(
        "utilisateurs/<int:user_id>/etat/",
        user_views.changer_etat_utilisateur,
        name="changer_etat_utilisateur",
    ),

    # Paramètres : gestion des données de référence
    path(
        "parametres/",
        settings_views.parametres,
        name="parametres",
    ),
    path(
        "parametres/<str:type_element>/creer/",
        settings_views.creer_element_parametre,
        name="creer_element_parametre",
    ),
    path(
        "parametres/<str:type_element>/<int:element_id>/modifier/",
        settings_views.modifier_element_parametre,
        name="modifier_element_parametre",
    ),
    path(
        "parametres/<str:type_element>/<int:element_id>/supprimer/",
        settings_views.supprimer_element_parametre,
        name="supprimer_element_parametre",
    ),

    # Rapports : accessibles aux utilisateurs connectés
    path(
        "rapports/",
        rapports_views.rapports,
        name="rapports",
    ),
    path(
        "rapports/exporter/",
        rapports_views.exporter_rapports_csv,
        name="exporter_rapports_csv",
    ),

    # Présentation de la plateforme : accès public
    path(
        "a-propos/",
        rapports_views.a_propos,
        name="a_propos",
    ),
]
