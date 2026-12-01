import csv

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q, Sum, Count, Case, When, IntegerField
from django.http import HttpResponse
from django.shortcuts import render
from django.utils.dateparse import parse_date

from .models import (
    AppelOffre,
    Secteur,
    TypeProcedure,
    Region,
    District,
)


def _filtrer_appels(request):
    appels = (
        AppelOffre.objects
        .select_related(
            "secteur",
            "type_procedure",
            "district",
            "district__region",
        )
    )

    filtres = {
        "q": request.GET.get("q", "").strip(),
        "date_debut": request.GET.get("date_debut", "").strip(),
        "date_fin": request.GET.get("date_fin", "").strip(),
        "secteur": request.GET.get("secteur", "").strip(),
        "procedure": request.GET.get("procedure", "").strip(),
        "region": request.GET.get("region", "").strip(),
        "district": request.GET.get("district", "").strip(),
        "statut": request.GET.get("statut", "").strip(),
        "source": request.GET.get("source", "").strip(),
        "mode": request.GET.get("mode", "").strip(),
    }

    erreurs = []

    if filtres["q"]:
        recherche = filtres["q"]
        appels = appels.filter(
            Q(titre__icontains=recherche)
            | Q(description__icontains=recherche)
            | Q(autorite_contractante__icontains=recherche)
            | Q(reference_armp__icontains=recherche)
            | Q(numero_armp__icontains=recherche)
        )

    date_debut = parse_date(filtres["date_debut"]) if filtres["date_debut"] else None
    date_fin = parse_date(filtres["date_fin"]) if filtres["date_fin"] else None

    if filtres["date_debut"] and not date_debut:
        erreurs.append("La date de début est invalide.")

    if filtres["date_fin"] and not date_fin:
        erreurs.append("La date de fin est invalide.")

    if date_debut and date_fin and date_debut > date_fin:
        erreurs.append("La date de début doit être antérieure à la date de fin.")

    if date_debut and (not date_fin or date_debut <= date_fin):
        appels = appels.filter(date_publication__gte=date_debut)

    if date_fin and (not date_debut or date_debut <= date_fin):
        appels = appels.filter(date_publication__lte=date_fin)

    if filtres["secteur"]:
        if filtres["secteur"].isdigit():
            appels = appels.filter(secteur_id=int(filtres["secteur"]))
        else:
            appels = appels.none()

    if filtres["procedure"]:
        if filtres["procedure"].isdigit():
            appels = appels.filter(type_procedure_id=int(filtres["procedure"]))
        else:
            appels = appels.none()

    if filtres["region"]:
        appels = appels.filter(
            Q(district__region__nom=filtres["region"])
            | Q(
                region=filtres["region"],
                district__region__isnull=True,
            )
        )

    if filtres["district"]:
        if filtres["district"].isdigit():
            appels = appels.filter(district_id=int(filtres["district"]))
        else:
            appels = appels.none()

    if filtres["statut"]:
        statuts_valides = dict(AppelOffre.STATUT_CHOICES)
        if filtres["statut"] in statuts_valides:
            appels = appels.filter(statut=filtres["statut"])
        else:
            appels = appels.none()

    if filtres["source"]:
        sources_valides = dict(AppelOffre.SOURCE_CHOICES)
        if filtres["source"] in sources_valides:
            appels = appels.filter(source=filtres["source"])
        else:
            appels = appels.none()

    if filtres["mode"]:
        appels = appels.filter(mode_passation=filtres["mode"])

    if erreurs:
        appels = AppelOffre.objects.none()

    return appels.order_by("-date_publication", "-pk"), filtres, erreurs


@login_required
def rapports(request):
    appels, filtres, erreurs = _filtrer_appels(request)

    statistiques = appels.aggregate(
        total=Count("id"),
        montant_total=Sum("montant"),
        total_actifs=Count(
            Case(
                When(statut__in=["publie", "en_cours"], then=1),
                output_field=IntegerField(),
            )
        ),
    )

    total_resultats = statistiques["total"] or 0

    comptages = {
        element["statut"]: element["total"]
        for element in (
            appels.values("statut")
            .annotate(total=Count("id"))
        )
    }

    repartition_statuts = []
    for code, libelle in AppelOffre.STATUT_CHOICES:
        total = comptages.get(code, 0)
        repartition_statuts.append({
            "statut": code,
            "libelle": libelle,
            "total": total,
            "pourcentage": round(
                total * 100 / total_resultats, 1
            ) if total_resultats else 0,
        })

    # Pagination : 50 résultats par défaut, avec choix 25, 50 ou 100.
    tailles_autorisees = (25, 50, 100)
    try:
        taille_demandee = int(request.GET.get("per_page", 50))
    except (TypeError, ValueError):
        taille_demandee = 50

    if taille_demandee not in tailles_autorisees:
        taille_demandee = 50

    paginator = Paginator(appels, taille_demandee)
    page_obj = paginator.get_page(request.GET.get("page"))

    # Conserver les filtres lors du changement de page ou de taille.
    pages_pagination = []
    for element in paginator.get_elided_page_range(
        number=page_obj.number,
        on_each_side=2,
        on_ends=1,
    ):
        if isinstance(element, int):
            params = request.GET.copy()
            params["page"] = element
            pages_pagination.append({
                "number": element,
                "url": "?" + params.urlencode(),
                "active": element == page_obj.number,
                "ellipsis": False,
            })
        else:
            pages_pagination.append({
                "ellipsis": True,
            })

    options_pagination = []
    for taille in tailles_autorisees:
        params = request.GET.copy()
        params.pop("page", None)
        params["per_page"] = taille
        options_pagination.append({
            "value": taille,
            "url": "?" + params.urlencode(),
            "active": taille == taille_demandee,
        })

    params_precedente = request.GET.copy()
    params_suivante = request.GET.copy()

    if page_obj.has_previous():
        params_precedente["page"] = page_obj.previous_page_number()

    if page_obj.has_next():
        params_suivante["page"] = page_obj.next_page_number()

    contexte = {
        "appels": page_obj.object_list,
        "page_obj": page_obj,
        "pages_pagination": pages_pagination,
        "options_pagination": options_pagination,
        "page_precedente_url": "?" + params_precedente.urlencode(),
        "page_suivante_url": "?" + params_suivante.urlencode(),
        "debut_resultats": page_obj.start_index(),
        "fin_resultats": page_obj.end_index(),
        "total_resultats": total_resultats,
        "montant_total": statistiques["montant_total"],
        "total_actifs": statistiques["total_actifs"] or 0,
        "repartition_statuts": repartition_statuts,
        "secteurs": Secteur.objects.order_by("nom"),
        "procedures": TypeProcedure.objects.order_by("nom"),
        "regions": Region.objects.order_by("nom"),
        "districts": District.objects.select_related(
            "region"
        ).order_by("region__nom", "nom"),
        "statuts": AppelOffre.STATUT_CHOICES,
        "sources": AppelOffre.SOURCE_CHOICES,
        "modes": (
            AppelOffre.objects
            .exclude(mode_passation__isnull=True)
            .exclude(mode_passation="")
            .order_by()
            .values_list("mode_passation", flat=True)
            .distinct()
        ),
        "filtres": filtres,
        "erreurs": erreurs,
    }

    return render(request, "appels_offres/rapports.html", contexte)


@login_required
def exporter_rapports_csv(request):
    appels, filtres, erreurs = _filtrer_appels(request)

    if erreurs:
        return HttpResponse(
            "Export impossible : " + " ".join(erreurs),
            content_type="text/plain; charset=utf-8",
            status=400,
        )

    reponse = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    reponse["Content-Disposition"] = (
        'attachment; filename="rapport_appels_offres.csv"'
    )

    writer = csv.writer(reponse, delimiter=";")

    writer.writerow([
        "Titre",
        "Autorité contractante",
        "Référence ARMP",
        "Numéro ARMP",
        "Secteur",
        "Procédure",
        "Mode de passation",
        "Région",
        "District",
        "Date de publication",
        "Date limite",
        "Statut",
        "Source",
        "Montant",
        "URL source",
    ])

    statuts = dict(AppelOffre.STATUT_CHOICES)
    sources = dict(AppelOffre.SOURCE_CHOICES)

    for ao in appels.iterator():
        region_nom = (
            ao.district.region.nom
            if ao.district and ao.district.region
            else ao.region or ""
        )

        writer.writerow([
            ao.titre,
            ao.autorite_contractante,
            ao.reference_armp or "",
            ao.numero_armp or "",
            ao.secteur.nom if ao.secteur else "",
            str(ao.type_procedure) if ao.type_procedure else "",
            ao.mode_passation or "",
            region_nom,
            ao.district.nom if ao.district else "",
            ao.date_publication.strftime("%d/%m/%Y") if ao.date_publication else "",
            ao.date_limite.strftime("%d/%m/%Y") if ao.date_limite else "",
            statuts.get(ao.statut, ao.statut),
            sources.get(ao.source, ao.source),
            str(ao.montant) if ao.montant is not None else "",
            ao.url_source or "",
        ])

    return reponse


def a_propos(request):
    return render(request, "appels_offres/a_propos.html")
