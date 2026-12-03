from decimal import Decimal
from django import forms
from .models import Event


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ("title", "location", "starts_at", "allow_guest_invites")
        widgets = {
            "starts_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"},
                format="%Y-%m-%dT%H:%M",
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["starts_at"].input_formats = ["%Y-%m-%dT%H:%M"]
        self.fields["starts_at"].help_text = "Fim do evento: 23:59 do mesmo dia (automático)."

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if not title:
            raise forms.ValidationError("Informe um título.")
        return title

    def clean_location(self):
        location = self.cleaned_data["location"].strip()
        if not location:
            raise forms.ValidationError("Informe um local.")
        return location

class JoinByCodeForm(forms.Form):
    code = forms.CharField(
        label="Código do evento",
        max_length=7,
        widget=forms.TextInput(
            attrs={
                "placeholder": "ABC1D23",
                "maxlength": "7",
                "autocomplete": "off",
                "style": "text-transform: uppercase;",
            }
        ),
    )

    def clean_code(self):
        code = self.cleaned_data["code"].strip().upper()
        if len(code) != 7:
            raise forms.ValidationError("O código deve ter exatamente 7 caracteres.")
        return code

class InviteForm(forms.Form):
    email = forms.EmailField(label="Email do convidado")

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()

class ShoppingItemForm(forms.Form):
    name = forms.CharField(max_length=200, label="Nome")
    description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
        label="Descrição",
    )
    quantity = forms.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01"),
        label="Quantidade",
    )
    unit = forms.CharField(max_length=30, label="Unidade (ex.: kg, un, L)")

class MuralMessageForm(forms.Form):
    content = forms.CharField(
        max_length=150,
        widget=forms.Textarea(attrs={"rows": 2, "maxlength": "150"}),
    )

    def clean_content(self):
        content = self.cleaned_data["content"].strip()
        if not content:
            raise forms.ValidationError("A mensagem não pode ficar vazia.")
        return content