
"""
Commande Django : python manage.py train_classifier

Entraîne le modèle uniquement à partir des classifications
vérifiées par un humain (secteur_reel).
"""

from collections import Counter

from django.core.management.base import BaseCommand
from appels_offres.models import ClassificationLog
from appels_offres.ml.classifier import train_and_save


class Command(BaseCommand):
    help = "Entraîne le modèle uniquement sur les classifications vérifiées"

    def handle(self, *args, **options):
        annotations = (
            ClassificationLog.objects
            .filter(secteur_reel__isnull=False)
            .select_related("appel_offre", "secteur_reel")
            .order_by("appel_offre_id", "-date_prediction")
        )

        # Une seule annotation par appel d'offres :
        # on conserve la plus récente.
        textes_par_ao = {}
        labels_par_ao = {}

        for annotation in annotations:
            ao_id = annotation.appel_offre_id

            if ao_id in textes_par_ao:
                continue

            texte = (
                f"{annotation.appel_offre.titre or ''} "
                f"{annotation.texte_source or ''}"
            ).strip()

            if not texte:
                continue

            textes_par_ao[ao_id] = texte
            labels_par_ao[ao_id] = annotation.secteur_reel.nom

        textes = list(textes_par_ao.values())
        labels = list(labels_par_ao.values())

        total = len(textes)
        repartition = Counter(labels)

        self.stdout.write(self.style.WARNING(
            f"=== Entraînement sur {total} annotations humaines ==="
        ))

        for secteur, nombre in sorted(
            repartition.items(), key=lambda x: -x[1]
        ):
            self.stdout.write(f"  {secteur:30} : {nombre} exemples")

        if total < 10:
            self.stdout.write(self.style.ERROR(
                "Annotations insuffisantes : minimum 10 exemples."
            ))
            return

        if len(repartition) < 2:
            self.stdout.write(self.style.ERROR(
                "Au moins 2 secteurs différents sont nécessaires."
            ))
            return

        # cv=3 exige au moins 3 exemples dans chaque classe.
        classes_insuffisantes = {
            secteur: nombre
            for secteur, nombre in repartition.items()
            if nombre < 3
        }

        if classes_insuffisantes:
            self.stdout.write(self.style.ERROR(
                "Entraînement annulé : chaque secteur doit avoir "
                "au moins 3 annotations pour la validation croisée."
            ))
            return

        self.stdout.write("")
        self.stdout.write("Entraînement du modèle SVM en cours...")

        try:
            train_and_save(textes, labels)
        except Exception as erreur:
            self.stdout.write(self.style.ERROR(
                f"Échec de l'entraînement : {erreur}"
            ))
            return

        self.stdout.write(self.style.SUCCESS(
            f"Modèle entraîné sur {total} annotations humaines "
            f"réparties sur {len(repartition)} secteurs."
        ))
