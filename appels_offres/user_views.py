
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .decorators import administrateur_requis
from .forms import UtilisateurCreationForm, UtilisateurModificationForm
from .permissions import ROLE_ADMINISTRATEUR
from .models import Notification

User = get_user_model()


def _nombre_administrateurs_actifs():
    return User.objects.filter(
        is_active=True,
        groups__name=ROLE_ADMINISTRATEUR,
    ).distinct().count()


@administrateur_requis
def gestion_utilisateurs(request):
    utilisateurs = User.objects.prefetch_related("groups").order_by("username")
    return render(
        request,
        "appels_offres/gestion_utilisateurs.html",
        {"utilisateurs": utilisateurs},
    )


@administrateur_requis
def creer_utilisateur(request):
    if request.method == "POST":
        form = UtilisateurCreationForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                utilisateur = form.save()

                administrateurs = User.objects.filter(
                    is_active=True,
                    groups__name=ROLE_ADMINISTRATEUR,
                ).distinct()

                Notification.objects.bulk_create([
                    Notification(
                        utilisateur=admin,
                        titre="Nouvel utilisateur créé",
                        message=(
                            f"Le compte « {utilisateur.username} » "
                            f"a été créé avec le rôle "
                            f"{form.cleaned_data['role']}."
                        ),
                        type_notification="utilisateur",
                    )
                    for admin in administrateurs
                ])

            messages.success(
                request,
                f"Le compte « {utilisateur.username} » a été créé.",
            )
            return redirect("appels_offres:gestion_utilisateurs")

    else:
        form = UtilisateurCreationForm()

    return render(
        request,
        "appels_offres/utilisateur_form.html",
        {
            "form": form,
            "titre_page": "Créer un utilisateur",
            "texte_bouton": "Créer le compte",
            "creation": True,
        },
    )


@administrateur_requis
def modifier_utilisateur(request, user_id):
    utilisateur = get_object_or_404(User, pk=user_id)

    if request.method == "POST":
        form = UtilisateurModificationForm(request.POST, instance=utilisateur)

        if form.is_valid():
            nouveau_role = form.cleaned_data["role"]
            nouvel_etat = form.cleaned_data["is_active"]

            etait_administrateur_actif = (
                utilisateur.is_active
                and utilisateur.groups.filter(
                    name=ROLE_ADMINISTRATEUR
                ).exists()
            )

            reste_administrateur_actif = (
                nouvel_etat and nouveau_role == ROLE_ADMINISTRATEUR
            )

            if utilisateur.pk == request.user.pk and not reste_administrateur_actif:
                messages.error(
                    request,
                    "Vous ne pouvez pas désactiver votre propre compte "
                    "ni retirer votre propre rôle Administrateur.",
                )

            elif (
                etait_administrateur_actif
                and not reste_administrateur_actif
                and _nombre_administrateurs_actifs() <= 1
            ):
                messages.error(
                    request,
                    "Cette opération est impossible : ce compte est le dernier "
                    "Administrateur actif.",
                )

            else:
                with transaction.atomic():
                    form.save()

                messages.success(
                    request,
                    f"Le compte « {utilisateur.username} » a été modifié.",
                )
                return redirect("appels_offres:gestion_utilisateurs")

    else:
        form = UtilisateurModificationForm(instance=utilisateur)

    return render(
        request,
        "appels_offres/utilisateur_form.html",
        {
            "form": form,
            "titre_page": f"Modifier : {utilisateur.username}",
            "texte_bouton": "Enregistrer les modifications",
            "creation": False,
            "utilisateur": utilisateur,
        },
    )


@administrateur_requis
@require_POST
def changer_etat_utilisateur(request, user_id):
    utilisateur = get_object_or_404(User, pk=user_id)

    if utilisateur.pk == request.user.pk:
        messages.error(
            request,
            "Vous ne pouvez pas désactiver votre propre compte.",
        )
        return redirect("appels_offres:gestion_utilisateurs")

    if utilisateur.is_active:
        est_administrateur_actif = utilisateur.groups.filter(
            name=ROLE_ADMINISTRATEUR
        ).exists()

        if est_administrateur_actif and _nombre_administrateurs_actifs() <= 1:
            messages.error(
                request,
                "Impossible de désactiver le dernier Administrateur actif.",
            )
            return redirect("appels_offres:gestion_utilisateurs")

        utilisateur.is_active = False
        message = f"Le compte « {utilisateur.username} » a été désactivé."

    else:
        utilisateur.is_active = True
        message = f"Le compte « {utilisateur.username} » a été réactivé."

    utilisateur.save(update_fields=["is_active"])
    messages.success(request, message)

    return redirect("appels_offres:gestion_utilisateurs")
