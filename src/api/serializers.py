from rest_framework import serializers

from caixa.models import Categoria, ContaBancaria, Transacao


class ContaBancariaSerializer(serializers.ModelSerializer):
    tipo_display = serializers.CharField(source='get_tipo_display', read_only=True)

    class Meta:
        model = ContaBancaria
        fields = ['id', 'nome', 'tipo', 'tipo_display', 'saldo_atual']
        read_only_fields = fields


class CategoriaSerializer(serializers.ModelSerializer):
    natureza_display = serializers.CharField(source='get_natureza_display', read_only=True)

    class Meta:
        model = Categoria
        fields = ['id', 'nome', 'natureza', 'natureza_display']
        read_only_fields = fields


class TransacaoSerializer(serializers.ModelSerializer):
    conta_nome = serializers.CharField(source='conta.nome', read_only=True)
    categoria_nome = serializers.CharField(source='categoria.nome', read_only=True)
    natureza = serializers.CharField(source='categoria.natureza', read_only=True)
    saldo_atual_conta = serializers.DecimalField(
        source='conta.saldo_atual', max_digits=12, decimal_places=2, read_only=True,
    )

    class Meta:
        model = Transacao
        fields = [
            'id',
            'conta',
            'conta_nome',
            'categoria',
            'categoria_nome',
            'natureza',
            'valor',
            'descricao',
            'data',
            'saldo_atual_conta',
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            self.fields['conta'].queryset = ContaBancaria.objects.filter(usuario=request.user)
            self.fields['categoria'].queryset = Categoria.objects.filter(usuario=request.user)
        else:
            self.fields['conta'].queryset = ContaBancaria.objects.none()
            self.fields['categoria'].queryset = Categoria.objects.none()

    def validate_conta(self, conta):
        request = self.context.get('request')
        if request and conta.usuario_id != request.user.id:
            raise serializers.ValidationError('A conta selecionada não pertence ao usuário.')
        return conta

    def validate_categoria(self, categoria):
        request = self.context.get('request')
        if request and categoria.usuario_id != request.user.id:
            raise serializers.ValidationError('A categoria selecionada não pertence ao usuário.')
        return categoria


class HistoricoItemSerializer(serializers.Serializer):
    data = serializers.DateField()
    total_caixa = serializers.CharField()
    total_investido = serializers.CharField()
    patrimonio_liquido = serializers.CharField()


class PatrimonioResumoSerializer(serializers.Serializer):
    data_consulta = serializers.DateField()
    total_caixa = serializers.CharField()
    total_investido = serializers.CharField()
    patrimonio_liquido = serializers.CharField()
    percentual_caixa = serializers.CharField()
    percentual_investido = serializers.CharField()
    cotacoes_desatualizadas = serializers.BooleanField()
    usando_preco_medio = serializers.BooleanField()
    historico_recente = HistoricoItemSerializer(many=True)


class PosicaoCarteiraSerializer(serializers.Serializer):
    ticker = serializers.CharField()
    nome = serializers.CharField()
    classe = serializers.CharField()
    classe_display = serializers.CharField()
    quantidade = serializers.CharField()
    preco_medio = serializers.CharField()
    preco_atual = serializers.CharField()
    usando_preco_medio = serializers.BooleanField()
    valor_atual = serializers.CharField()
    resultado = serializers.CharField()
    rentabilidade_pct = serializers.CharField()


class CarteiraResumoSerializer(serializers.Serializer):
    total_custo = serializers.CharField()
    total_investido = serializers.CharField()
    resultado_total = serializers.CharField()
    rentabilidade_total_pct = serializers.CharField()
    cotacoes_desatualizadas = serializers.BooleanField()
    usando_preco_medio = serializers.BooleanField()
    posicoes = PosicaoCarteiraSerializer(many=True)

