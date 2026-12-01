import re
from datetime import date

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.utils.text import slugify

from .models import UserProfile


def _clean_gmail(value):
    email = (value or "").strip().lower()
    if email and not email.endswith("@gmail.com"):
        raise forms.ValidationError("L'adresse électronique doit être une adresse @gmail.com.")
    return email


def _clean_phone_8(value):
    phone = (value or "").strip()
    if phone and not re.fullmatch(r"\d{8}", phone):
        raise forms.ValidationError("Le numéro de téléphone doit contenir exactement 8 chiffres.")
    return phone


def _clean_dob(dob):
    if dob:
        today = date.today()
        if dob > today:
            raise forms.ValidationError("La date de naissance ne peut pas être dans le futur.")
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        if age < 13:
            raise forms.ValidationError("Vous devez avoir au moins 13 ans.")
        if dob.year < 1900:
            raise forms.ValidationError("Veuillez saisir une date de naissance valide.")
    return dob


def _unique_username(first_name, last_name):
    User = get_user_model()
    base = slugify(f"{first_name}.{last_name}").replace("-", ".") or "citoyen"
    base = base[:140]
    candidate = base
    n = 2
    while User.objects.filter(username__iexact=candidate).exists():
        candidate = f"{base}{n}"
        n += 1
    return candidate


class ProfileForm(forms.ModelForm):
    first_name = forms.CharField(label="Prénom", max_length=150)
    last_name = forms.CharField(label="Nom", max_length=150)
    email = forms.EmailField(
        label="Adresse électronique",
        widget=forms.EmailInput(attrs={"placeholder": "exemple@gmail.com", "autocomplete": "email"}),
    )
    phone_number = forms.CharField(
        label="Téléphone",
        max_length=8,
        required=False,
        widget=forms.TextInput(
            attrs={
                "type": "tel",
                "inputmode": "numeric",
                "maxlength": "8",
                "pattern": "[0-9]{8}",
                "placeholder": "Ex : 12345678",
                "autocomplete": "tel",
            }
        ),
    )
    date_of_birth = forms.DateField(
        label="Date de naissance",
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "autocomplete": "bday"}),
    )
    address = forms.CharField(
        label="Adresse complète",
        max_length=255,
        required=False,
    )
    city = forms.CharField(
        label="Ville / Commune",
        max_length=120,
        required=False,
    )

    class Meta:
        model = get_user_model()
        fields = ["first_name", "last_name", "email"]

    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user")
        super().__init__(*args, **kwargs)
        self.user_profile, _ = UserProfile.objects.get_or_create(user=user)
        self.fields["phone_number"].initial = self.user_profile.phone_number
        self.fields["date_of_birth"].initial = self.user_profile.date_of_birth
        self.fields["date_of_birth"].widget.attrs["max"] = date.today().isoformat()
        self.fields["address"].initial = self.user_profile.address
        self.fields["city"].initial = self.user_profile.city

    def clean_email(self):
        return _clean_gmail(self.cleaned_data.get("email"))

    def clean_phone_number(self):
        return _clean_phone_8(self.cleaned_data.get("phone_number"))

    def clean_date_of_birth(self):
        return _clean_dob(self.cleaned_data.get("date_of_birth"))

    def save(self, commit=True):
        user = super().save(commit=commit)
        self.user_profile.phone_number = self.cleaned_data["phone_number"]
        self.user_profile.date_of_birth = self.cleaned_data["date_of_birth"]
        self.user_profile.address = self.cleaned_data["address"]
        self.user_profile.city = self.cleaned_data["city"]
        if commit:
            self.user_profile.save()
        return user


class SignUpForm(UserCreationForm):
    first_name = forms.CharField(label="Prénom", max_length=150)
    last_name = forms.CharField(label="Nom", max_length=150)
    email = forms.EmailField(
        label="Adresse électronique",
        widget=forms.EmailInput(attrs={"placeholder": "exemple@gmail.com", "autocomplete": "email"}),
    )
    phone_number = forms.CharField(
        label="Téléphone",
        max_length=8,
        required=False,
        widget=forms.TextInput(
            attrs={
                "type": "tel",
                "inputmode": "numeric",
                "maxlength": "8",
                "pattern": "[0-9]{8}",
                "placeholder": "Ex : 12345678",
                "autocomplete": "tel",
            }
        ),
    )
    date_of_birth = forms.DateField(
        label="Date de naissance",
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "autocomplete": "bday"}),
    )
    address = forms.CharField(
        label="Adresse complète",
        max_length=255,
        required=False,
    )
    city = forms.CharField(
        label="Ville / Commune",
        max_length=120,
        required=False,
    )

    class Meta:
        model = get_user_model()
        fields = ["first_name", "last_name", "email", "phone_number", "date_of_birth", "address", "city", "password1", "password2"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["date_of_birth"].widget.attrs["max"] = date.today().isoformat()

    def clean_email(self):
        email = _clean_gmail(self.cleaned_data.get("email"))
        if email and get_user_model().objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Un compte utilise déjà cette adresse électronique.")
        return email

    def clean_phone_number(self):
        return _clean_phone_8(self.cleaned_data.get("phone_number"))

    def clean_date_of_birth(self):
        return _clean_dob(self.cleaned_data.get("date_of_birth"))

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = _unique_username(self.cleaned_data["first_name"], self.cleaned_data["last_name"])
        user.first_name = self.cleaned_data["first_name"].strip()
        user.last_name = self.cleaned_data["last_name"].strip()
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
            UserProfile.objects.update_or_create(
                user=user,
                defaults={
                    "phone_number": self.cleaned_data["phone_number"],
                    "date_of_birth": self.cleaned_data["date_of_birth"],
                    "address": self.cleaned_data["address"],
                    "city": self.cleaned_data["city"],
                },
            )
        return user


class LoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Adresse électronique ou identifiant",
        widget=forms.TextInput(attrs={"autofocus": True, "placeholder": "exemple@gmail.com", "autocomplete": "username"}),
    )

    def clean(self):
        identifier = (self.cleaned_data.get("username") or "").strip()
        if identifier and "@" in identifier:
            User = get_user_model()
            matched = User.objects.filter(email__iexact=identifier).first()
            if matched:
                self.cleaned_data["username"] = matched.get_username()
        return super().clean()


class PasswordResetRequestForm(forms.Form):
    email = forms.EmailField(
        label="Adresse électronique",
        widget=forms.EmailInput(attrs={"autofocus": True, "placeholder": "exemple@gmail.com", "autocomplete": "email"}),
    )

    def clean_email(self):
        return (self.cleaned_data.get("email") or "").strip().lower()


class PasswordResetCodeForm(forms.Form):
    code = forms.CharField(
        label="Code de vérification (6 chiffres)",
        max_length=6,
        widget=forms.TextInput(
            attrs={
                "autofocus": True,
                "inputmode": "numeric",
                "maxlength": "6",
                "pattern": "[0-9]{6}",
                "placeholder": "000000",
                "autocomplete": "one-time-code",
            }
        ),
    )

    def clean_code(self):
        code = (self.cleaned_data.get("code") or "").strip()
        if not re.fullmatch(r"\d{6}", code):
            raise forms.ValidationError("Veuillez saisir le code à 6 chiffres reçu par e-mail.")
        return code
