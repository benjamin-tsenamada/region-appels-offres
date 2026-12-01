
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .decorators import parametres_administrateur_requis
from .settings_forms import (
    SecteurForm,
    TypeProcedureForm,
    RegionForm,
    DistrictForm,
)
from .models import (
    Secteur,
    TypeProcedure,
    Region,
    District,
    AppelOffre,
    ClassificationLog,
)


def _element_utilise(type_element, element):
    """Vérifie si un élément est déjà utilisé dans la plateforme."""

    if type_element == "secteur":
        return (
            AppelOffre.objects.filter(secteur=element).exists()
            or ClassificationLog.objects.filter(
                secteur_predit=element
            ).exists()
            or ClassificationLog.objects.filter(
                secteur_reel=element
            ).exists()
        )

    if type_element == "procedure":
        return AppelOffre.objects.filter(
            type_procedure=element
        ).exists()

    if type_element == "region":
        return (
            District.objects.filter(region=element).exists()
            or AppelOffre.objects.filter(
                region__iexact=element.nom
            ).exists()
        )

    if type_element == "district":
        return AppelOffre.objects.filter(
            district=element
        ).exists()

    return False


@parametres_administrateur_requis
def parametres(request):
    """Page principale de gestion des données de référence."""

    contexte = {
        "secteurs": Secteur.objects.order_by("nom"),
        "procedures": TypeProcedure.objects.order_by("nom"),
        "regions": Region.objects.order_by("nom"),
        "districts": District.objects.select_related(
            "region"
        ).order_by("region__nom", "nom"),
    }

    return render(
        request,
        "appels_offres/parametres.html",
        contexte,
    )


@parametres_administrateur_requis
def creer_element_parametre(request, type_element):
    """Ajoute un nouvel élément de référence."""

    configurations = {
        "secteur": (SecteurForm, "secteur", "secteurs"),
        "procedure": (TypeProcedureForm, "type de procédure", "procédures"),
        "region": (RegionForm, "région", "régions"),
        "district": (DistrictForm, "district", "districts"),
    }

    if type_element not in configurations:
        messages.error(request, "Type de paramètre inconnu.")
        return redirect("appels_offres:parametres")

    formulaire, nom, pluriel = configurations[type_element]

    if request.method == "POST":
        form = formulaire(request.POST)

        if form.is_valid():
            with transaction.atomic():
                form.save()

            messages.success(
                request,
                f"Le {nom} a été ajouté avec succès.",
            )
            return redirect("appels_offres:parametres")
    else:
        form = formulaire()

    article = "une" if type_element == "region" else "un"

    return render(
        request,
        "appels_offres/parametre_form.html",
        {
            "form": form,
            "titre_page": f"Ajouter {article} {nom}",
            "texte_bouton": "Ajouter",
            "nom_element": nom,
        },
    )


@parametres_administrateur_requis
def modifier_element_parametre(request, type_element, element_id):
    """Modifie un élément de référence existant."""

    configurations = {
        "secteur": (Secteur, SecteurForm, "secteur"),
        "procedure": (TypeProcedure, TypeProcedureForm, "type de procédure"),
        "region": (Region, RegionForm, "région"),
        "district": (District, DistrictForm, "district"),
    }

    if type_element not in configurations:
        messages.error(request, "Type de paramètre inconnu.")
        return redirect("appels_offres:parametres")

    modele, formulaire, nom = configurations[type_element]
    element = get_object_or_404(modele, pk=element_id)

    if request.method == "POST":
        form = formulaire(request.POST, instance=element)

        if form.is_valid():
            with transaction.atomic():
                form.save()

            messages.success(
                request,
                f"Le {nom} a été modifié avec succès.",
            )
            return redirect("appels_offres:parametres")
    else:
        form = formulaire(instance=element)

    article = "la" if type_element == "region" else "le"

    return render(
        request,
        "appels_offres/parametre_form.html",
        {
            "form": form,
            "titre_page": f"Modifier {article} {nom}",
            "texte_bouton": "Enregistrer les modifications",
            "nom_element": nom,
            "element": element,
        },
    )


@parametres_administrateur_requis
@require_POST
def supprimer_element_parametre(request, type_element, element_id):
    """
    Bloque volontairement toute suppression des données de référence.

    Les secteurs, procédures, régions et districts doivent être conservés,
    même lorsqu'ils ne sont pas encore utilisés.
    """

    configurations = {
        "secteur": (Secteur, "secteur"),
        "procedure": (TypeProcedure, "type de procédure"),
        "region": (Region, "région"),
        "district": (District, "district"),
    }

    if type_element not in configurations:
        messages.error(request, "Type de paramètre inconnu.")
        return redirect("appels_offres:parametres")

    modele, nom = configurations[type_element]

    # Vérifie que l'élément existe, sans le modifier.
    get_object_or_404(modele, pk=element_id)

    messages.error(
        request,
        f"Suppression impossible : les {nom}s font partie "
        "des données de référence de la plateforme. "
        "Ils doivent être conservés pour protéger "
        "l'historique et la cohérence des données.",
    )

    return redirect("appels_offres:parametres")
