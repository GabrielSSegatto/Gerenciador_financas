from django import forms

from caixa.forms import EstiloFormMixin
from caixa.models import ContaBancaria

from .models import Ativo, OrdemInvestimento


class AtivoForm(EstiloFormMixin, forms.ModelForm):
    class Meta:
        model = Ativo
        fields = ['nome', 'ticker', 'classe', 'indexador', 'taxa_rendimento']
        labels = {'taxa_rendimento': 'Taxa de rendimento (%)'}
        widgets = {
            'nome': forms.TextInput(attrs={'placeholder': 'Ex: Petrobras PN'}),
            'ticker': forms.TextInput(attrs={'placeholder': 'Ex: PETR4, BTC'}),
        }


class OrdemForm(EstiloFormMixin, forms.ModelForm):
    class Meta:
        model = OrdemInvestimento
        fields = ['ativo', 'conta', 'tipo', 'quantidade', 'preco_unitario', 'data']
        widgets = {
            'quantidade': forms.NumberInput(attrs={'step': 'any', 'placeholder': 'Ex: 10 ou 0.005'}),
            'preco_unitario': forms.NumberInput(attrs={'step': 'any', 'placeholder': 'Ex: 38.50'}),
            'data': forms.DateTimeInput(
                attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M',
            ),
        }

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['ativo'].queryset = Ativo.objects.all()
        self.fields['conta'].queryset = ContaBancaria.objects.filter(usuario=usuario)
        self.fields['data'].input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%dT%H:%M:%S']
