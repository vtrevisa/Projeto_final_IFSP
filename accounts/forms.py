from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import UserCreationForm
from .models import User

class LoginForm(forms.Form):
    email = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}),
    )
    password = forms.CharField(
        label="Senha",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        email = self.cleaned_data.get("email")
        password = self.cleaned_data.get("password")
        if email and password:
            self.user_cache = authenticate(
                self.request, username=email.lower(), password=password
            )
            if self.user_cache is None:
                raise forms.ValidationError("Email ou senha inválidos.")
            if not self.user_cache.is_active:
                raise forms.ValidationError("Conta inativa.")
        return self.cleaned_data

    def get_user(self):
        return self.user_cache


class SignUpForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("first_name", "email")

    def clean_first_name(self):
        name = self.cleaned_data["first_name"].strip()
        if not name:
            raise forms.ValidationError("Informe seu nome.")
        return name

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()