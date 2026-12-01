from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import Group
from django import forms

from .permissions import ROLES_AUTORISES

User = get_user_model()


def _role_choices():
    return [(role, role) for role in ROLES_AUTORISES]


class UtilisateurCreationForm(UserCreationForm):
    first_name = forms.CharField(
        label="Prénom",
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    last_name = forms.CharField(
        label="Nom",
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    email = forms.EmailField(
        label="Adresse e-mail",
        required=False,
        widget=forms.EmailInput(attrs={"class": "form-control"}),
    )
    role = forms.ChoiceField(
        label="Rôle",
        choices=_role_choices(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email", "role")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Nom d'utilisateur"
        self.fields["username"].widget.attrs.update({"class": "form-control", "autocomplete": "off"})
        self.fields["password1"].label = "Mot de passe"
        self.fields["password1"].widget.attrs.update({"class": "form-control", "autocomplete": "new-password"})
        self.fields["password2"].label = "Confirmation du mot de passe"
        self.fields["password2"].widget.attrs.update({"class": "form-control", "autocomplete": "new-password"})

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_active = True
        # Le rôle applicatif ne donne jamais automatiquement accès à /admin/.
        user.is_staff = False
        user.is_superuser = False
        if commit:
            user.save()
            user.groups.set([Group.objects.get_or_create(name=self.cleaned_data["role"])[0]])
        return user


class UtilisateurModificationForm(forms.ModelForm):
    role = forms.ChoiceField(
        label="Rôle",
        choices=_role_choices(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "is_active")
        labels = {
            "username": "Nom d'utilisateur",
            "first_name": "Prénom",
            "last_name": "Nom",
            "email": "Adresse e-mail",
            "is_active": "Compte actif",
        }
        widgets = {
            "username": forms.TextInput(attrs={"class": "form-control"}),
            "first_name": forms.TextInput(attrs={"class": "form-control"}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        groupes = list(self.instance.groups.values_list("name", flat=True))
        self.fields["role"].initial = groupes[0] if groupes and groupes[0] in ROLES_AUTORISES else ""

    def clean_role(self):
        role = self.cleaned_data["role"]
        if role not in ROLES_AUTORISES:
            raise forms.ValidationError("Le rôle sélectionné est invalide.")
        return role

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            groupe, _ = Group.objects.get_or_create(name=self.cleaned_data["role"])
            user.groups.set([groupe])
        return user
