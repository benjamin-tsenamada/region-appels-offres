
from django.contrib import admin

from .models import (
    AppelOffre,
    TypeProcedure,
    District,
    Region,
    Secteur,
    ClassificationLog,
    SynchronisationLog,
)


# ==================================================
# PERSONNALISATION DE L'ADMINISTRATION
# ==================================================

admin.site.site_header = "Région Atsimo-Andrefana"
admin.site.site_title = "Région Atsimo-Andrefana"
admin.site.index_title = "Gestion des appels d'offres publics"


# ==================================================
# CLASSE DE BASE : PROTECTION CONTRE LA SUPPRESSION
# ==================================================

class SuppressionProtegeeAdmin(admin.ModelAdmin):
    """Autorise l'ajout et la modification, mais interdit la suppression."""

    def has_delete_permission(self, request, obj=None):
        return False


# ==================================================
# APPELS D'OFFRES
# ==================================================

@admin.register(AppelOffre)
class AppelOffreAdmin(SuppressionProtegeeAdmin):
    list_display = (
        "titre",
        "autorite_contractante",
        "region",
        "date_limite",
        "statut",
    )

    list_filter = (
        "statut",
        "region",
        "secteur",
    )

    search_fields = (
        "titre",
        "autorite_contractante",
        "reference_armp",
    )


# ==================================================
# RÉGIONS
# ==================================================

@admin.register(Region)
class RegionAdmin(SuppressionProtegeeAdmin):
    list_display = ("nom",)
    search_fields = ("nom",)


# ==================================================
# DISTRICTS
# ==================================================

@admin.register(District)
class DistrictAdmin(SuppressionProtegeeAdmin):
    list_display = ("nom", "region")
    list_filter = ("region",)
    search_fields = ("nom",)


# ==================================================
# SECTEURS
# ==================================================

@admin.register(Secteur)
class SecteurAdmin(SuppressionProtegeeAdmin):
    list_display = ("nom",)
    search_fields = ("nom",)


# ==================================================
# TYPES DE PROCÉDURES
# ==================================================

@admin.register(TypeProcedure)
class TypeProcedureAdmin(SuppressionProtegeeAdmin):
    list_display = ("code", "nom")
    search_fields = ("code", "nom")


# ==================================================
# JOURNAUX EN LECTURE SEULE
# ==================================================

class ConsultationSeuleAdmin(admin.ModelAdmin):
    """
    Autorise uniquement la consultation des journaux.
    Aucun ajout, aucune modification et aucune suppression.
    """

    actions = None

    def get_readonly_fields(self, request, obj=None):
        return tuple(
            field.name
            for field in self.model._meta.fields
        )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return super().has_view_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False


# ==================================================
# HISTORIQUE DES CLASSIFICATIONS IA
# ==================================================

@admin.register(ClassificationLog)
class ClassificationLogAdmin(ConsultationSeuleAdmin):
    list_display = (
        "appel_offre",
        "secteur_predit",
        "confiance",
        "date_prediction",
    )

    list_filter = ("secteur_predit",)

    search_fields = ("appel_offre__titre",)


# ==================================================
# HISTORIQUE DES SYNCHRONISATIONS ARMP
# ==================================================

@admin.register(SynchronisationLog)
class SynchronisationLogAdmin(ConsultationSeuleAdmin):
    list_display = (
        "date_sync",
        "statut",
        "nb_nouveaux",
        "message",
    )

    list_filter = ("statut",)
