from django import forms

from .models import Categoria, ContaBancaria, Transacao


class EstiloFormMixin:
    # O Mixin é como se fosse uma classe abstrata, que não é instanciada, mas serve para outras classes herdarem dela.
    # Cria a classe CSS 'form-control'
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs.setdefault('class', 'form-control')


class ContaForm(EstiloFormMixin, forms.ModelForm):
    class Meta:
        model = ContaBancaria
        fields = ['nome', 'tipo', 'saldo_atual']
        labels = {'saldo_atual': 'Saldo inicial'}
        widgets = {'nome': forms.TextInput(attrs={'placeholder': 'Ex: Nubank, Carteira'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields['saldo_atual'].disabled = True
            self.fields['saldo_atual'].label = 'Saldo atual'


class CategoriaForm(EstiloFormMixin, forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ['nome', 'natureza']
        widgets = {'nome': forms.TextInput(attrs={'placeholder': 'Ex: Alimentação, Salário'})}

    def __init__(self, *args, usuario, **kwargs):
        self.usuario = usuario
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            # Mudar receita<->despesa depois de ter transações deixaria o saldo errado.
            self.fields['natureza'].disabled = True

    def clean(self):
        dados = super().clean()
        nome = dados.get('nome')
        natureza = dados.get('natureza')
        if nome and natureza:
            repetida = Categoria.objects.filter(
                usuario=self.usuario, nome__iexact=nome.strip(), natureza=natureza
            ).exclude(pk=self.instance.pk)  # exclude: na edição, não conta ela mesma
            if repetida.exists():
                self.add_error('nome', 'Você já tem uma categoria com esse nome e natureza.')
        return dados


class TransacaoForm(EstiloFormMixin, forms.ModelForm):
    class Meta:
        model = Transacao
        fields = ['conta', 'categoria', 'valor', 'descricao', 'data']
        widgets = {
            'data': forms.DateTimeInput(
                attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'
            ),
            'descricao': forms.TextInput(attrs={'placeholder': 'Opcional'}),
        }

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['conta'].queryset = ContaBancaria.objects.filter(usuario=usuario)
        self.fields['categoria'].queryset = Categoria.objects.filter(usuario=usuario)
        self.fields['data'].input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%dT%H:%M:%S']
