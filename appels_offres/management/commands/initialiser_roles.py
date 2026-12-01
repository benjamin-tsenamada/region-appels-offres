
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    help = "Initialise les groupes de rôles de la plateforme."

    def add_arguments(self, parser):
        parser.add_argument(
            "--admin-username",
            default="admin",
            help="Nom d'utilisateur du compte administrateur.",
        )

        parser.add_argument(
            "--database",
            default="default",
            help="Alias de la base de données à utiliser.",
        )

    def handle(self, *args, **options):
        admin_username = options["admin_username"]
        database = options["database"]

        User = get_user_model()

        try:
            administrateur = User.objects.using(database).get(
                username=admin_username
            )
        except User.DoesNotExist:
            raise CommandError(
                f"Le compte administrateur '{admin_username}' est introuvable."
            )

        if not administrateur.is_active:
            raise CommandError(
                "Le compte administrateur est désactivé."
            )

        if not administrateur.is_staff or not administrateur.is_superuser:
            raise CommandError(
                "Le compte doit déjà être staff et superutilisateur."
            )

        noms_groupes = [
            "Administrateur",
            "Responsable",
            "Agent",
        ]

        with transaction.atomic(using=database):
            groupes = {}

            for nom in noms_groupes:
                groupe, cree = Group.objects.using(database).get_or_create(
                    name=nom
                )
                groupes[nom] = groupe

                if cree:
                    self.stdout.write(
                        self.style.SUCCESS(f"Groupe créé : {nom}")
                    )
                else:
                    self.stdout.write(
                        f"Groupe déjà existant : {nom}"
                    )

            groupe_admin = groupes["Administrateur"]

            if administrateur.groups.filter(
                name="Administrateur"
            ).exists():
                self.stdout.write(
                    "Le compte admin possède déjà le rôle Administrateur."
                )
            else:
                administrateur.groups.add(groupe_admin)
                self.stdout.write(
                    self.style.SUCCESS(
                        "Rôle Administrateur attribué au compte admin."
                    )
                )

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(
                "Initialisation des rôles terminée avec succès."
            )
        )
        self.stdout.write(
            "Aucun compte utilisateur n'a été créé ou supprimé."
        )
