from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from bs4 import BeautifulSoup

from appels_offres.models import AppelOffre, Secteur, ClassificationLog, Region, District
from appels_offres.scrapers.armp import extraire_ao_depuis_ligne, normaliser_region


class ModelTests(TestCase):
    def setUp(self):
        self.secteur = Secteur.objects.create(nom="Travaux")
        self.ao = AppelOffre.objects.create(
            titre="Réhabilitation de route", description="Travaux routiers",
            autorite_contractante="Région", date_publication="2026-01-01",
            date_limite="2026-02-01", statut="publie", numero_armp="12345",
        )

    def test_creation_ao(self):
        self.assertEqual(self.ao.titre, "Réhabilitation de route")

    def test_numero_armp_est_recherchable(self):
        self.assertEqual(AppelOffre.objects.get(numero_armp="12345"), self.ao)

    def test_classification_log(self):
        log = ClassificationLog.objects.create(
            appel_offre=self.ao, texte_source=self.ao.description,
            secteur_predit=self.secteur, confiance=0.95,
        )
        self.assertEqual(log.appel_offre, self.ao)
        self.assertGreaterEqual(log.confiance, 0)
        self.assertLessEqual(log.confiance, 1)


class ScraperTests(TestCase):
    def test_extraction_ligne_armp(self):
        html = (
            "<tr><td>Direction Régionale<br>Ref: REF-123<br>Mode: AOO<br>N° 2026-001</td>"
            "<td>Travaux de réhabilitation d'une route en béton</td>"
            "<td>Du: 2026-01-01 Au: 2026-02-01</td>"
            "<td><a href='/fiche/1'>Fiche</a></td></tr>"
        )
        row = BeautifulSoup(html, "html.parser").find("tr")
        result = extraire_ao_depuis_ligne(row, "REGION : ATSIMO-ANDREFANA")
        self.assertIsNotNone(result)
        self.assertEqual(result["entite"], "Direction Régionale")
        self.assertEqual(result["reference"], "REF-123")
        self.assertEqual(result["mode"], "AOO")
        self.assertEqual(result["numero"], "2026-001")
        self.assertEqual(result["date_debut"], "2026-01-01")
        self.assertEqual(result["date_fin"], "2026-02-01")
        self.assertEqual(result["region_officielle"], "Atsimo-Andrefana")
        self.assertTrue(result["lien_fiche"].endswith("/fiche/1"))

    def test_normalisation_region(self):
        self.assertEqual(normaliser_region("REGION : ATSIMO-ANDREFANA (25 avis)"), "Atsimo-Andrefana")
        self.assertIsNone(normaliser_region(""))


class ViewTests(TestCase):
    def creer_utilisateur_avec_role(self, username, role):
        user = get_user_model().objects.create_user(
            username=username,
            password="test-password",
        )
        groupe, _ = Group.objects.get_or_create(name=role)
        user.groups.add(groupe)
        return user

    def test_pages_publiques_accessibles(self):
        pages = ["dashboard", "liste_appels", "performance_ia", "statistiques", "carte"]
        for page in pages:
            with self.subTest(page=page):
                response = self.client.get(reverse(f"appels_offres:{page}"))
                self.assertEqual(response.status_code, 200)

    def test_synchronisation_reservee_au_personnel(self):
        response = self.client.get(reverse("appels_offres:synchronisation"))
        self.assertEqual(response.status_code, 302)

    def test_lancement_sync_refuse_get(self):
        user = self.creer_utilisateur_avec_role("responsable_sync", "Responsable")
        self.client.force_login(user)
        response = self.client.get(reverse("appels_offres:lancer_synchronisation"))
        self.assertEqual(response.status_code, 405)

    def test_correction_prediction_reservee_au_personnel(self):
        ao = AppelOffre.objects.create(
            titre="AO à vérifier", description="Travaux", autorite_contractante="Commune",
            date_publication="2026-01-01", date_limite="2026-02-01",
        )
        secteur = Secteur.objects.create(nom="Services")
        log = ClassificationLog.objects.create(
            appel_offre=ao, texte_source="Travaux", secteur_predit=secteur, confiance=0.8,
        )
        url = reverse("appels_offres:corriger_prediction", args=[log.pk])

        response = self.client.post(url, {"secteur_reel": secteur.pk})
        self.assertEqual(response.status_code, 302)
        log.refresh_from_db()
        self.assertIsNone(log.secteur_reel_id)

        user = self.creer_utilisateur_avec_role("correcteur", "Responsable")
        self.client.force_login(user)
        response = self.client.post(url, {"secteur_reel": secteur.pk})
        self.assertEqual(response.status_code, 302)
        log.refresh_from_db()
        self.assertEqual(log.secteur_reel_id, secteur.pk)

    def test_carte_fournit_indicateurs_et_api_district(self):
        region = Region.objects.create(nom="Atsimo-Andrefana")
        district = District.objects.create(
            nom="Sakaraha", region=region, latitude=-22.9167, longitude=44.5333
        )
        AppelOffre.objects.create(
            titre="AO cartographie", description="Travaux", autorite_contractante="Commune",
            date_publication="2026-01-01", date_limite="2026-02-01",
            district=district, region=region.nom,
        )
        response = self.client.get(reverse("appels_offres:carte"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["nb_regions"], 1)
        self.assertEqual(response.context["max_nb"], 1)

        api_response = self.client.get(reverse("appels_offres:carte_data"))
        self.assertEqual(api_response.status_code, 200)
        self.assertEqual(api_response.json()[0]["nb_appels"], 1)
        self.assertEqual(api_response.json()[0]["id"], district.pk)

    def test_filtre_district(self):
        region = Region.objects.create(nom="Atsimo-Andrefana")
        district = District.objects.create(nom="Sakaraha", region=region)
        AppelOffre.objects.create(
            titre="AO Sakaraha", description="Travaux", autorite_contractante="Commune",
            date_publication="2026-01-01", date_limite="2026-02-01",
            district=district, region=region.nom,
        )
        response = self.client.get(reverse("appels_offres:liste_appels"), {"district": district.pk})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "AO Sakaraha")
