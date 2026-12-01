
import json
from collections import Counter
from datetime import timedelta

from django.shortcuts import render, get_object_or_404, redirect
from django.db import transaction
from django.db.models import (
    Sum, Count, Avg, Q, Prefetch, OuterRef, Subquery, FloatField
)
from django.db.models.functions import TruncMonth, TruncYear
from django.http import JsonResponse
from django.core.paginator import Paginator
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.contrib import messages
from django.utils import timezone

from .decorators import (
    correction_autorisee,
    synchronisation_autorisee,
)

from .models import (
    AppelOffre,
    TypeProcedure,
    District,
    Region,
    Secteur,
    ClassificationLog,
    SynchronisationLog,
    Notification,
)
from .permissions import (
    ROLE_ADMINISTRATEUR,
    ROLE_RESPONSABLE,
    ROLE_AGENT,
)


def confiance_moyenne_derniere_prediction():
    """
    Calcule la confiance moyenne en ne retenant que la dernière
    prédiction de chaque appel d'offres.

    Les scores hors de l'intervalle [0, 1] sont exclus.
    """
    derniere_confiance = (
        ClassificationLog.objects
        .filter(appel_offre_id=OuterRef("pk"))
        .order_by("-date_prediction", "-pk")
        .values("confiance")[:1]
    )

    resultat = (
        AppelOffre.objects
        .annotate(
            derniere_confiance=Subquery(
                derniere_confiance,
                output_field=FloatField(),
            )
        )
        .filter(
            derniere_confiance__gte=0,
            derniere_confiance__lte=1,
        )
        .aggregate(moyenne=Avg("derniere_confiance"))
    )

    return resultat["moyenne"]


def repartition_par_secteur(appels):
    """
    Calcule la répartition uniquement parmi les AO classifiés.
    Les AO sans secteur sont comptabilisés séparément.
    """
    total_ao = appels.count()
    total_classes = appels.filter(secteur__isnull=False).count()
    total_non_classes = total_ao - total_classes

    repartition = []

    lignes = (
        appels.exclude(secteur__isnull=True)
        .values("secteur__nom")
        .annotate(nombre=Count("id"))
        .order_by("secteur__nom")
    )

    for ligne in lignes:
        nombre = ligne["nombre"]

        repartition.append({
            "nom": ligne["secteur__nom"],
            "nombre": nombre,
            "pourcentage": (
                round(nombre / total_classes * 100, 1)
                if total_classes else 0
            ),
        })

    return repartition, total_classes, total_non_classes


# ==========================================
# TABLEAU DE BORD
# ==========================================

def dashboard(request):
    appels = AppelOffre.objects.all()

    total_ao = appels.count()
    total_actifs = appels.exclude(
        statut__in=["attribue", "infructueux"]
    ).count()

    montant_total = (
        appels.aggregate(total=Sum("montant"))["total"] or 0
    )

    aujourd_hui = timezone.localdate()
    dans_7_jours = aujourd_hui + timedelta(days=7)

    echeances_proches = appels.filter(
        date_limite__gte=aujourd_hui,
        date_limite__lte=dans_7_jours,
    ).count()

    total_aramp = appels.filter(source="ARMP").count()

    moyenne = confiance_moyenne_derniere_prediction()
    confiance_moyenne = (
        round(moyenne * 100, 1)
        if moyenne is not None else None
    )

    (
        repartition_secteur,
        total_classes,
        total_non_classes,
    ) = repartition_par_secteur(appels)

    derniers_logs = (
        ClassificationLog.objects
        .select_related("secteur_predit")
        .order_by("-date_prediction", "-pk")
    )

    appels_recents = (
        appels
        .select_related("secteur")
        .order_by("-date_publication", "-pk")
        .prefetch_related(
            Prefetch(
                "classifications",
                queryset=derniers_logs,
                to_attr="classifications_prefetched",
            )
        )[:10]
    )

    liste_appels = []

    for ao in appels_recents:
        log = (
            ao.classifications_prefetched[0]
            if ao.classifications_prefetched else None
        )

        liste_appels.append({
            "ao": ao,
            "prediction": (
                log.secteur_predit.nom
                if log and log.secteur_predit else None
            ),
            "confiance": (
                round(log.confiance * 100)
                if log and 0 <= log.confiance <= 1 else None
            ),
        })

    contexte = {
        "total_ao": total_ao,
        "total_actifs": total_actifs,
        "montant_total": montant_total,
        "echeances_proches": echeances_proches,
        "total_aramp": total_aramp,
        "confiance_moyenne": confiance_moyenne,
        "repartition_secteur": repartition_secteur,
        "total_classes": total_classes,
        "total_non_classes": total_non_classes,
        "liste_appels": liste_appels,
    }

    return render(
        request,
        "appels_offres/dashboard.html",
        contexte,
    )


# ==========================================
# STATISTIQUES
# ==========================================

def statistiques(request):
    appels = AppelOffre.objects.all()

    total_ao = appels.count()

    total_actifs = appels.exclude(
        statut__in=["attribue", "infructueux"]
    ).count()

    total_aramp = appels.filter(source="ARMP").count()

    repartition_regions = []

    toutes_avec_region = (
        appels.exclude(region__isnull=True)
        .exclude(region="")
    )

    total_avec_region = toutes_avec_region.count()

    if total_avec_region:
        compteur = Counter(
            toutes_avec_region.values_list("region", flat=True)
        )

        for region, nb in compteur.most_common():
            repartition_regions.append({
                "nom": region,
                "nb": nb,
                "pourcentage": round(
                    nb / total_avec_region * 100, 1
                ),
            })

    (
        repartition_secteur,
        total_classes,
        total_non_classes,
    ) = repartition_par_secteur(appels)

    moyenne = confiance_moyenne_derniere_prediction()

    confiance_moyenne = (
        round(moyenne * 100, 1)
        if moyenne is not None else None
    )

    appels_dates = appels.filter(
        date_publication__isnull=False
    )

    secteurs_temps = list(
        Secteur.objects.order_by("nom").values_list(
            "nom", flat=True
        )
    )

    publications_par_mois = list(
        appels_dates.annotate(
            mois=TruncMonth("date_publication")
        )
        .values("mois")
        .annotate(total=Count("id"))
        .order_by("mois")
    )

    publications_par_annee = list(
        appels_dates.annotate(
            annee=TruncYear("date_publication")
        )
        .values("annee")
        .annotate(total=Count("id"))
        .order_by("annee")
    )

    publications_mensuelles_par_secteur = list(
        appels_dates.filter(
            secteur__isnull=False
        )
        .annotate(
            mois=TruncMonth("date_publication")
        )
        .values(
            "mois",
            "secteur__nom",
        )
        .annotate(total=Count("id"))
        .order_by("mois", "secteur__nom")
    )

    publications_annuelles_par_secteur = list(
        appels_dates.filter(
            secteur__isnull=False
        )
        .annotate(
            annee=TruncYear("date_publication")
        )
        .values(
            "annee",
            "secteur__nom",
        )
        .annotate(total=Count("id"))
        .order_by("annee", "secteur__nom")
    )

    annees_disponibles = sorted({
        ligne["annee"].year
        for ligne in publications_annuelles_par_secteur
        if ligne["annee"] is not None
    })

    tableau_annuel_par_secteur = []

    for annee in annees_disponibles:
        valeurs = []
        total_general = 0

        for secteur_nom in secteurs_temps:
            nombre = sum(
                ligne["total"]
                for ligne in publications_annuelles_par_secteur
                if ligne["annee"].year == annee
                and ligne["secteur__nom"] == secteur_nom
            )

            valeurs.append({
                "nom": secteur_nom,
                "total": nombre,
            })

            total_general += nombre

        tableau_annuel_par_secteur.append({
            "annee": annee,
            "valeurs": valeurs,
            "total_general": total_general,
        })

    lignes_modes = (
        appels.values("mode_passation")
        .annotate(total=Count("id"))
        .order_by("-total")
    )

    repartition_modes = []

    for ligne in lignes_modes:
        mode = ligne["mode_passation"]

        repartition_modes.append({
            "nom": mode if mode else "Non renseigné",
            "code": mode if mode else "",
            "total": ligne["total"],
        })

    champs_qualite = [
        ("Référence ARMP", "reference_armp"),
        ("Numéro ARMP", "numero_armp"),
        ("Région", "region"),
        ("District", "district"),
        ("Type de procédure", "type_procedure"),
        ("Mode de passation", "mode_passation"),
        ("Montant", "montant"),
        ("Date de publication", "date_publication"),
        ("Date limite", "date_limite"),
    ]

    qualite_donnees = []

    for libelle, champ in champs_qualite:
        if champ in ["district", "type_procedure"]:
            renseignes = appels.filter(
                **{f"{champ}__isnull": False}
            ).count()

        elif champ in [
            "reference_armp",
            "numero_armp",
            "region",
            "mode_passation",
        ]:
            renseignes = (
                appels.exclude(**{f"{champ}__isnull": True})
                .exclude(**{champ: ""})
                .count()
            )

        else:
            renseignes = appels.filter(
                **{f"{champ}__isnull": False}
            ).count()

        manquants = total_ao - renseignes

        pourcentage = (
            round(renseignes / total_ao * 100, 1)
            if total_ao else 0
        )

        qualite_donnees.append({
            "nom": libelle,
            "renseignes": renseignes,
            "manquants": manquants,
            "pourcentage": pourcentage,
        })

    contexte = {
        "total_ao": total_ao,
        "total_actifs": total_actifs,
        "total_aramp": total_aramp,
        "confiance_moyenne": confiance_moyenne,
        "repartition_secteur": repartition_secteur,
        "total_classes": total_classes,
        "total_non_classes": total_non_classes,
        "all_regions": repartition_regions,
        "publications_par_mois": publications_par_mois,
        "publications_par_annee": publications_par_annee,
        "secteurs_temps": secteurs_temps,
        "publications_mensuelles_par_secteur": (
            publications_mensuelles_par_secteur
        ),
        "publications_annuelles_par_secteur": (
            publications_annuelles_par_secteur
        ),
        "tableau_annuel_par_secteur": (
            tableau_annuel_par_secteur
        ),
        "repartition_modes": repartition_modes,
        "qualite_donnees": qualite_donnees,
        "total_avec_region": total_avec_region,
    }

    return render(
        request,
        "appels_offres/statistiques.html",
        contexte,
    )


# ==========================================
# LISTE DES APPELS D'OFFRES
# ==========================================

def liste_appels(request):
    """Affiche les appels d'offres selon la sous-rubrique sélectionnée."""

    rubrique = request.GET.get("rubrique", "tous").strip()

    rubriques_valides = {
        "tous", "secteur", "region", "mode", "statut", "non_classes"
    }

    if rubrique not in rubriques_valides:
        rubrique = "tous"

    appels = (
        AppelOffre.objects
        .select_related(
            "secteur", "type_procedure", "district", "district__region"
        )
    )

    q = request.GET.get("q", "").strip()
    secteur_id = request.GET.get("secteur", "")
    region_nom = request.GET.get("region", "").strip()
    district_id = request.GET.get("district", "")
    mode_passation = request.GET.get("mode", "")
    statut = request.GET.get("statut", "")

    if q:
        appels = appels.filter(
            Q(titre__icontains=q)
            | Q(description__icontains=q)
            | Q(autorite_contractante__icontains=q)
            | Q(reference_armp__icontains=q)
            | Q(numero_armp__icontains=q)
        )

    if rubrique == "non_classes":
        appels = appels.filter(secteur__isnull=True)

    elif secteur_id:
        if secteur_id.isdigit():
            appels = appels.filter(secteur_id=int(secteur_id))
        else:
            appels = appels.none()

    if region_nom:
        appels = appels.filter(
            Q(district__region__nom=region_nom)
            | Q(region=region_nom, district__region__isnull=True)
        )

    if district_id:
        if district_id.isdigit():
            appels = appels.filter(district_id=int(district_id))
        else:
            appels = appels.none()

    if statut:
        statuts_valides = dict(AppelOffre.STATUT_CHOICES)

        if statut in statuts_valides:
            appels = appels.filter(statut=statut)
        else:
            appels = appels.none()

    if mode_passation:
        appels = appels.filter(mode_passation=mode_passation)

    champ_tri = {
        "secteur": "secteur__nom",
        "region": "region",
        "mode": "mode_passation",
        "statut": "statut",
    }.get(rubrique, "region")

    appels = appels.order_by(
        champ_tri,
        "-date_publication",
        "-pk",
    )

    paginator = Paginator(appels, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    choix_statuts = dict(AppelOffre.STATUT_CHOICES)
    groupes = []
    libelle_groupe = "GROUPE"

    for ao in page_obj:

        if rubrique == "secteur":
            nom_groupe = (
                ao.secteur.nom if ao.secteur else "Non classé"
            )
            libelle_groupe = "SECTEUR"

        elif rubrique == "mode":
            nom_groupe = (
                ao.mode_passation or "Non renseigné"
            )
            libelle_groupe = "MODE DE PASSATION"

        elif rubrique == "statut":
            nom_groupe = choix_statuts.get(
                ao.statut,
                ao.statut or "Non renseigné",
            )
            libelle_groupe = "STATUT"

        else:
            nom_groupe = ao.region or "Non renseignée"
            libelle_groupe = "RÉGION"

        if not groupes or groupes[-1]["nom"] != nom_groupe:
            groupes.append({
                "nom": nom_groupe,
                "appels": [],
            })

        groupes[-1]["appels"].append(ao)

    contexte = {
        "page_obj": page_obj,
        "groupes": groupes,
        "libelle_groupe": libelle_groupe,
        "rubrique_active": rubrique,
        "total_tous": AppelOffre.objects.count(),
        "total_non_classes": AppelOffre.objects.filter(
            secteur__isnull=True
        ).count(),
        "secteurs": Secteur.objects.all().order_by("nom"),
        "regions": Region.objects.all().order_by("nom"),
        "districts": (
            District.objects
            .select_related("region")
            .order_by("region__nom", "nom")
        ),
        "statuts": AppelOffre.STATUT_CHOICES,
        "modes": ["AOO", "AOR", "ACO", "AMI", "APQ"],
        "filtres": {
            "q": q,
            "secteur": secteur_id,
            "region": region_nom,
            "district": district_id,
            "statut": statut,
            "mode": mode_passation,
        },
        "total_resultats": appels.count(),
    }

    return render(
        request,
        "appels_offres/liste_appels.html",
        contexte,
    )

# ==========================================
# DETAIL D'UN APPEL D'OFFRES
# ==========================================

def detail_appel(request, pk):
    appel = get_object_or_404(
        AppelOffre.objects.select_related(
            "secteur", "type_procedure", "district"
        ),
        pk=pk,
    )

    classifications = appel.classifications.order_by(
        "-date_prediction", "-pk"
    )

    return render(
        request,
        "appels_offres/detail_appel.html",
        {
            "appel": appel,
            "classifications": classifications,
            "tous_les_secteurs": Secteur.objects.all().order_by("nom"),
        },
    )


# ==========================================
# CORRECTION D'UNE PREDICTION IA
# ==========================================

@correction_autorisee
@require_POST
def corriger_prediction(request, classification_id):
    log = get_object_or_404(
        ClassificationLog,
        pk=classification_id,
    )

    secteur_reel_id = request.POST.get("secteur_reel")

    if secteur_reel_id:
        secteur_reel = Secteur.objects.filter(
            pk=secteur_reel_id
        ).first()

        if secteur_reel is None:
            messages.error(
                request,
                "Le secteur sélectionné est invalide. "
                "Aucune modification effectuée.",
            )

        else:
            log.secteur_reel = secteur_reel
            log.save(update_fields=["secteur_reel"])

            messages.success(
                request,
                "Vérification enregistrée. Merci.",
            )

    return redirect(
        "appels_offres:detail_appel",
        pk=log.appel_offre.pk,
    )


# ==========================================
# PERFORMANCE DE L'IA
# ==========================================

def performance_ia(request):
    """
    Les indicateurs de confiance portent sur la dernière prédiction
    de chaque AO.

    L'évaluation réelle porte uniquement sur les dernières prédictions
    qui ont été vérifiées manuellement.
    """

    total_predictions = ClassificationLog.objects.count()

    moyenne = confiance_moyenne_derniere_prediction()

    confiance_moyenne = (
        round(moyenne * 100, 1)
        if moyenne is not None else None
    )

    dernier_log_par_ao = (
        AppelOffre.objects
        .annotate(
            dernier_log_id=Subquery(
                ClassificationLog.objects
                .filter(appel_offre_id=OuterRef("pk"))
                .order_by("-date_prediction", "-pk")
                .values("pk")[:1]
            )
        )
        .exclude(dernier_log_id__isnull=True)
        .values("dernier_log_id")
    )

    logs_verifies = (
        ClassificationLog.objects
        .filter(
            pk__in=Subquery(dernier_log_par_ao),
            secteur_reel__isnull=False,
            secteur_predit__isnull=False,
        )
    )

    secteurs_list = list(
        Secteur.objects.all().order_by("nom")
    )

    paires = Counter(
        logs_verifies.values_list(
            "secteur_reel_id",
            "secteur_predit_id",
        )
    )

    total_verifiees = sum(paires.values())

    correctes = sum(
        nb
        for (reel, predit), nb in paires.items()
        if reel == predit
    )

    exactitude = (
        round(correctes / total_verifiees * 100, 1)
        if total_verifiees else None
    )

    matrice_data = []

    for s_reel in secteurs_list:
        valeurs = [
            paires.get((s_reel.id, s_pred.id), 0)
            for s_pred in secteurs_list
        ]

        matrice_data.append({
            "nom": s_reel.nom,
            "valeurs": valeurs,
        })

    stats_secteurs = []

    for i, secteur in enumerate(secteurs_list):
        vrais_positifs = matrice_data[i]["valeurs"][i]

        support = sum(
            matrice_data[i]["valeurs"]
        )

        predits = sum(
            ligne["valeurs"][i]
            for ligne in matrice_data
        )

        stats_secteurs.append({
            "nom": secteur.nom,
            "support": support,

            "rappel": (
                round(vrais_positifs / support * 100, 1)
                if support else None
            ),

            "precision": (
                round(vrais_positifs / predits * 100, 1)
                if predits else None
            ),

            "fiable": support >= 5,
        })

    radar_rappel = [
        st["rappel"] for st in stats_secteurs
    ]

    radar_precision = [
        st["precision"] for st in stats_secteurs
    ]

    insights = []

    if exactitude is None:
        insights.append({
            "type": "info",
            "titre": "Évaluation réelle en attente",
            "texte": (
                "Aucune dernière prédiction n'a été vérifiée "
                "manuellement. La confiance moyenne mesure "
                "l'assurance du modèle, pas son exactitude."
            ),
        })

    else:
        insights.append({
            "type": "info",
            "titre": "Exactitude sur les prédictions vérifiées",
            "texte": (
                f"{exactitude} % de prédictions correctes sur "
                f"{total_verifiees} dernières prédictions vérifiées. "
                "La confiance moyenne et l'exactitude sont "
                "deux indicateurs différents."
            ),
        })

        fiables = [
            st for st in stats_secteurs
            if st["fiable"] and st["rappel"] is not None
        ]

        if fiables:
            meilleur = max(
                fiables,
                key=lambda st: st["rappel"],
            )

            pire = min(
                fiables,
                key=lambda st: st["rappel"],
            )

            insights.append({
                "type": "info",
                "titre": "Rappel par secteur",
                "texte": (
                    f"Meilleur rappel : {meilleur['nom']} "
                    f"({meilleur['rappel']} %). "
                    f"Plus faible : {pire['nom']} "
                    f"({pire['rappel']} %)."
                ),
            })

        rares = [
            st["nom"]
            for st in stats_secteurs
            if not st["fiable"]
        ]

        if rares:
            insights.append({
                "type": "warning",
                "titre": "Échantillon insuffisant",
                "texte": (
                    "Moins de 5 exemples vérifiés pour : "
                    + ", ".join(rares)
                    + ". Les résultats par secteur sont fragiles."
                ),
            })

        if total_verifiees < 100:
            insights.append({
                "type": "info",
                "titre": "Échantillon réduit",
                "texte": (
                    f"{total_verifiees} vérifications seulement : "
                    "les résultats restent indicatifs et "
                    "ne permettent pas une conclusion générale."
                ),
            })

    return render(
        request,
        "appels_offres/performance_ia.html",
        {
            "total_predictions": total_predictions,
            "total_verifiees": total_verifiees,
            "correctes": correctes,
            "exactitude": exactitude,
            "confiance_moyenne": confiance_moyenne,
            "secteurs_list": secteurs_list,
            "radar_labels": [s.nom for s in secteurs_list],
            "matrice_data": matrice_data,
            "stats_secteurs": stats_secteurs,
            "radar_rappel": radar_rappel,
            "radar_precision": radar_precision,
            "insights": insights,
        },
    )


# ==========================================
# CARTE
# ==========================================

def carte(request):
    toutes_avec_region = (
        AppelOffre.objects
        .exclude(region__isnull=True)
        .exclude(region="")
    )

    compteur = Counter(
        toutes_avec_region.values_list("region", flat=True)
    )

    total_avec_region = sum(compteur.values())

    repartition_regions = [
        {
            "nom": region,
            "nb": nb,
            "pourcentage": (
                round(nb / total_avec_region * 100, 1)
                if total_avec_region else 0
            ),
        }
        for region, nb in compteur.most_common()
    ]

    nb_regions = len(repartition_regions)

    max_region = (
        repartition_regions[0]["nom"]
        if repartition_regions else "—"
    )

    max_nb = (
        repartition_regions[0]["nb"]
        if repartition_regions else 0
    )

    moyenne_par_region = (
        round(total_avec_region / nb_regions, 1)
        if nb_regions else 0
    )

    return render(
        request,
        "appels_offres/carte.html",
        {
            "repartition_regions": repartition_regions,
            "top_5": repartition_regions[:5],
            "nb_regions": nb_regions,
            "max_region": max_region,
            "max_nb": max_nb,
            "moyenne_par_region": moyenne_par_region,
            "total_avec_region": total_avec_region,
        },
    )


def carte_data(request):
    districts = (
        District.objects
        .exclude(latitude__isnull=True)
        .exclude(longitude__isnull=True)
        .select_related("region")
        .annotate(nb_appels=Count("appels_offre"))
        .order_by("region__nom", "nom")
    )

    data = [
        {
            "id": district.id,
            "nom": district.nom,
            "region": (
                district.region.nom
                if district.region else ""
            ),
            "lat": district.latitude,
            "lng": district.longitude,
            "nb_appels": district.nb_appels,
        }
        for district in districts
    ]

    return JsonResponse(data, safe=False)


def regions_data(request):
    toutes_avec_region = (
        AppelOffre.objects
        .exclude(region__isnull=True)
        .exclude(region="")
    )

    compteur = Counter(
        toutes_avec_region.values_list("region", flat=True)
    )

    data = [
        {"nom": region, "nb": nb}
        for region, nb in compteur.most_common()
    ]

    return JsonResponse(data, safe=False)

# ==========================================
# SYNCHRONISATION ARMP
# ==========================================

@synchronisation_autorisee
def synchronisation(request):
    derniere_sync = (
        SynchronisationLog.objects
        .filter(statut="succes")
        .first()
    )

    historique = SynchronisationLog.objects.all()[:20]

    return render(
        request,
        "appels_offres/synchronisation.html",
        {
            "derniere_sync": derniere_sync,
            "historique": historique,
        },
    )


@synchronisation_autorisee
@require_POST
def lancer_synchronisation(request):
    from datetime import datetime as dt
    from appels_offres.scrapers.armp import extraire_tous_les_ao
    from appels_offres.ml.classifier import predict_secteur

    log_sync = SynchronisationLog.objects.create(
        statut="en_cours"
    )

    debut = dt.now()

    try:
        tous_les_ao = extraire_tous_les_ao()

        if not tous_les_ao:
            raise RuntimeError(
                "Aucun appel d'offres extrait du portail ARMP. "
                "Vérifier le site ou sa structure HTML."
            )

        types_proc = {
            t.code: t
            for t in TypeProcedure.objects.all()
        }

        secteurs_db = {
            s.nom.lower(): s
            for s in Secteur.objects.all()
        }

        numeros_existants = set(
            AppelOffre.objects
            .filter(source="ARMP")
            .exclude(numero_armp__isnull=True)
            .exclude(numero_armp="")
            .values_list("numero_armp", flat=True)
        )

        crees = 0
        ignores = 0
        erreurs_import = 0
        erreurs_ia = 0
        details_erreurs = []

        for ao in tous_les_ao:
            numero = (ao.get("numero") or "").strip()

            # Éviter les doublons ARMP.
            if numero and numero in numeros_existants:
                ignores += 1
                continue

            # Vérifier les dates.
            try:
                date_pub = (
                    dt.strptime(
                        ao["date_debut"], "%Y-%m-%d"
                    ).date()
                    if ao.get("date_debut") else None
                )

                date_lim = (
                    dt.strptime(
                        ao["date_fin"], "%Y-%m-%d"
                    ).date()
                    if ao.get("date_fin") else None
                )

            except (ValueError, TypeError):
                date_pub = None
                date_lim = None

            if not date_pub or not date_lim:
                ignores += 1
                continue

            # 1. Enregistrer d'abord l'appel d'offres.
            # Une erreur IA ne doit pas supprimer le nouvel AO.
            try:
                nouveau = AppelOffre.objects.create(
                    titre=ao.get("objet", "")[:500],
                    description=ao.get("objet", ""),
                    autorite_contractante=ao.get("entite", "")[:255],

                    type_procedure=types_proc.get(
                        ao.get("mode", "")
                    ),

                    date_publication=date_pub,
                    date_limite=date_lim,
                    statut="publie",
                    source="ARMP",

                    region=(
                        ao.get("region_officielle", "")[:150]
                        if ao.get("region_officielle")
                        else None
                    ),

                    reference_armp=(
                        (ao.get("reference") or "")[:255] or None
                    ),

                    numero_armp=(
                        numero[:100] if numero else None
                    ),

                    mode_passation=(
                        (ao.get("mode") or "")[:20] or None
                    ),

                    url_source=(
                        (ao.get("lien_fiche") or "")[:500] or None
                    ),
                )

                crees += 1

                if numero:
                    numeros_existants.add(numero)

            except Exception as erreur:
                erreurs_import += 1
                ignores += 1

                details_erreurs.append(
                    f"Erreur import AO {numero or 'sans numéro'} : "
                    f"{str(erreur)[:250]}"
                )
                continue

            # 2. Effectuer la classification séparément.
            texte = (
                f"{nouveau.titre} {nouveau.description}"
            ).strip()

            secteur_obj = None
            confiance = 0.0

            try:
                secteur_nom, score = predict_secteur(texte)

                if secteur_nom:
                    secteur_obj = secteurs_db.get(
                        secteur_nom.lower()
                    )

                if score is not None:
                    confiance = float(score)

                    if not 0 <= confiance <= 1:
                        confiance = 0.0

                if secteur_obj:
                    nouveau.secteur = secteur_obj
                    nouveau.save(update_fields=["secteur"])

            except Exception as erreur:
                erreurs_ia += 1

                details_erreurs.append(
                    f"Erreur IA AO {numero or nouveau.pk} : "
                    f"{str(erreur)[:250]}"
                )

                secteur_obj = None
                confiance = 0.0

            # 3. Conserver une trace de chaque tentative IA.
            try:
                ClassificationLog.objects.create(
                    appel_offre=nouveau,
                    texte_source=texte[:2000],
                    secteur_predit=secteur_obj,
                    confiance=confiance,
                )

            except Exception as erreur:
                erreurs_ia += 1

                details_erreurs.append(
                    f"Erreur journal IA AO {numero or nouveau.pk} : "
                    f"{str(erreur)[:250]}"
                )

        # 4. Enregistrer le bilan de synchronisation.
        duree = (dt.now() - debut).total_seconds()

        total_erreurs = erreurs_import + erreurs_ia

        log_sync.nb_total_extraits = len(tous_les_ao)
        log_sync.nb_nouveaux = crees
        log_sync.nb_ignores = ignores
        log_sync.duree_secondes = duree

        log_sync.statut = (
            "echec" if total_erreurs else "succes"
        )

        resume = (
            f"Extraits : {len(tous_les_ao)} ; "
            f"créés : {crees} ; "
            f"ignorés : {ignores} ; "
            f"erreurs import : {erreurs_import} ; "
            f"erreurs IA : {erreurs_ia}."
        )

        log_sync.message = (
            resume + "\n" + "\n".join(details_erreurs)
        )[:4000]

        log_sync.save()

                # 5. Envoyer une notification de fin.
        try:
            destinataires = User.objects.filter(
                is_active=True,
                groups__name__in=["Administrateur", "Responsable"],
            ).distinct()

            for destinataire in destinataires:
                Notification.objects.create(
                    utilisateur=destinataire,
                    titre=(
                        "Synchronisation ARMP terminée"
                        if not total_erreurs
                        else "Synchronisation ARMP avec des erreurs"
                    ),
                    message=(
                        f"{crees} nouvel(s) appel(s) ajouté(s), "
                        f"{ignores} ignoré(s), "
                        f"{erreurs_import} erreur(s) d'importation, "
                        f"{erreurs_ia} erreur(s) IA."
                    ),
                    type_notification="synchronisation",
                )
        except Exception as erreur_notification:
            details_erreurs.append(
                f"Erreur notification : {str(erreur_notification)[:250]}"
            )
        if total_erreurs:
            messages.warning(
                request,
                f"Synchronisation terminée avec {total_erreurs} "
                f"erreur(s). {crees} AO ajoutés.",
            )
        else:
            messages.success(
                request,
                f"Synchronisation terminée : "
                f"{crees} nouveaux AO ajoutés.",
            )

    except Exception as erreur:
        log_sync.statut = "echec"
        log_sync.message = (
            f"Erreur générale de synchronisation : "
            f"{str(erreur)[:500]}"
        )
        log_sync.save()

        try:
            Notification.objects.create(
                utilisateur=request.user,
                titre="Échec de la synchronisation ARMP",
                message=str(erreur)[:500],
                type_notification="synchronisation",
            )
        except Exception:
            pass

        messages.error(
            request,
            f"Erreur de synchronisation : {erreur}",
        )

    return redirect("appels_offres:synchronisation")


# ==========================================
# NOTIFICATIONS
# ==========================================

@login_required
def liste_notifications(request):
    notifications = (
        Notification.objects
        .filter(utilisateur=request.user)
        .select_related("appel_offre")
        .order_by("-date_creation")
    )

    total_non_lues = notifications.filter(lue=False).count()

    paginator = Paginator(notifications, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "appels_offres/notifications.html",
        {
            "notifications": page_obj,
            "page_obj": page_obj,
            "total_non_lues": total_non_lues,
        },
    )

@login_required
@require_POST
def marquer_notification_lue(request, pk):
    notification = get_object_or_404(
        Notification,
        pk=pk,
        utilisateur=request.user,
    )

    if not notification.lue:
        notification.lue = True
        notification.save(update_fields=["lue"])

    return redirect("appels_offres:liste_notifications")


@login_required
@require_POST
def marquer_toutes_notifications_lues(request):
    Notification.objects.filter(
        utilisateur=request.user,
        lue=False,
    ).update(lue=True)

    return redirect("appels_offres:liste_notifications")


@login_required
@require_POST
def ouvrir_notification(request, pk):
    notification = get_object_or_404(
        Notification,
        pk=pk,
        utilisateur=request.user,
    )

    if not notification.lue:
        notification.lue = True
        notification.save(update_fields=["lue"])

    if notification.appel_offre_id:
        return redirect(
            "appels_offres:detail_appel",
            pk=notification.appel_offre_id,
        )

    return redirect("appels_offres:liste_notifications")
