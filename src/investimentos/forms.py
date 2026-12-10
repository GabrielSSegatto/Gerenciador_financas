from django import forms

from caixa.forms import EstiloFormMixin

from .models import Ativo


class AtivoForm(EstiloFormMixin, forms.ModelForm):
    class Meta:
        model = Ativo
        fields = ['nome', 'ticker', 'classe', 'indexador', 'taxa_rendimento']
        labels = {'taxa_rendimento': 'Taxa de rendimento (%)'}
        widgets = {
            'nome': forms.TextInput(attrs={'placeholder': 'Ex: Petrobras PN'}),
            'ticker': forms.TextInput(attrs={'placeholder': 'Ex: PETR4, BTC'}),
        }