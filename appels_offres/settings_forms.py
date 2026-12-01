
from django import forms

from .models import Secteur, TypeProcedure, Region, District


class FormulaireBase(forms.ModelForm):
    """Style commun aux formulaires de configuration."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for champ in self.fields.values():
            if isinstance(champ.widget, forms.Select):
                champ.widget.attrs.update({"class": "form-select"})
            else:
                champ.widget.attrs.update({"class": "form-control"})


class SecteurForm(FormulaireBase):
    class Meta:
        model = Secteur
        fields = ["nom"]
        labels = {"nom": "Nom du secteur"}
        widgets = {
            "nom": forms.TextInput(attrs={
                "placeholder": "Ex. : Travaux"
            })
        }


class TypeProcedureForm(FormulaireBase):
    class Meta:
        model = TypeProcedure
        fields = ["nom", "code"]
        labels = {
            "nom": "Nom de la procédure",
            "code": "Code de la procédure",
        }
        widgets = {
            "nom": forms.TextInput(attrs={
                "placeholder": "Nom de la procédure"
            }),
            "code": forms.TextInput(attrs={
                "placeholder": "Code"
            }),
        }


class RegionForm(FormulaireBase):
    class Meta:
        model = Region
        fields = ["nom"]
        labels = {"nom": "Nom de la région"}
        widgets = {
            "nom": forms.TextInput(attrs={
                "placeholder": "Nom de la région"
            })
        }


class DistrictForm(FormulaireBase):
    class Meta:
        model = District
        fields = ["nom", "region", "latitude", "longitude"]
        labels = {
            "nom": "Nom du district",
            "region": "Région de rattachement",
            "latitude": "Latitude GPS",
            "longitude": "Longitude GPS",
        }
        widgets = {
            "nom": forms.TextInput(attrs={
                "placeholder": "Nom du district"
            }),
            "region": forms.Select(),
            "latitude": forms.NumberInput(attrs={
                "step": "any",
                "placeholder": "Ex. : -23.3500"
            }),
            "longitude": forms.NumberInput(attrs={
                "step": "any",
                "placeholder": "Ex. : 43.6667"
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["region"].queryset = Region.objects.order_by("nom")
        self.fields["region"].required = False

    def clean(self):
        donnees = super().clean()

        nom = donnees.get("nom")
        region = donnees.get("region")

        if nom:
            doublons = District.objects.filter(nom__iexact=nom)

            if region:
                doublons = doublons.filter(region=region)
            else:
                doublons = doublons.filter(region__isnull=True)

            if self.instance.pk:
                doublons = doublons.exclude(pk=self.instance.pk)

            if doublons.exists():
                self.add_error(
                    "nom",
                    "Ce district existe déjà dans cette région."
                )

        return donnees
