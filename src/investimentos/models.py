from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class ClasseAtivo(models.TextChoices):
    # Como se fosse um enum
    # primeiro valor = o que vai para o banco; segundo = o que aparece na tela
    ACAO = 'acao', 'Ação'
    FII = 'fii', 'FII'
    CRIPTO = 'cripto', 'Criptomoeda'
    RENDA_FIXA = 'renda_fixa', 'Renda Fixa'


class Indexador(models.TextChoices):
    CDI = 'cdi', 'CDI'
    SELIC = 'selic', 'Selic'
    IPCA = 'ipca', 'IPCA'


class Ativo(models.Model):
    """Catálogo de ativos. É de todos os usuários (não tem dono), por isso o ticker é único."""

    nome = models.CharField(max_length=100)
    ticker = models.CharField(
        max_length=20,
        unique=True,
        error_messages={'unique': 'Este ticker já está cadastrado.'},
    )
    classe = models.CharField(max_length=50, choices=ClasseAtivo.choices)
    # Só para renda fixa (ex.: 110% do CDI)
    indexador = models.CharField(max_length=50, choices=Indexador.choices, blank=True)
    taxa_rendimento = models.DecimalField(
        max_digits=10, decimal_places=4, blank=True, null=True,
    )
    # Campos preparados para as APIs de cotação (UC09/UC10); quando vazios, o sistema usa o preço médio
    ultimo_preco = models.DecimalField(
        'Último preço',
        max_digits=12,
        decimal_places=4,
        blank=True,
        null=True,
        validators=[MinValueValidator(Decimal('0.0001'))],
    )
    ultimo_preco_em = models.DateTimeField('Atualizado em', blank=True, null=True)

    class Meta:
        db_table = 'ativos'
        ordering = ['nome']

    def __str__(self):
        return f'{self.nome} ({self.ticker}) - {self.get_classe_display()}'

    def clean(self):
        # padroniza o ticker antes da checagem de unicidade (petr4 vira PETR4)
        self.ticker = (self.ticker or '').strip().upper()

        if self.classe == ClasseAtivo.RENDA_FIXA:
            if not self.indexador or self.taxa_rendimento is None:
                raise ValidationError('Renda fixa precisa de indexador e taxa de rendimento.')
        else:
            # indexador e taxa só fazem sentido na renda fixa
            self.indexador = ''
            self.taxa_rendimento = None


class TipoOrdem(models.TextChoices):
    COMPRA = 'compra', 'Compra'
    VENDA = 'venda', 'Venda'


class OrdemInvestimento(models.Model):
    """Ordem de compra ou venda de um ativo executada por um usuário (UC07)."""

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ordens',
    )
    ativo = models.ForeignKey(
        Ativo, on_delete=models.PROTECT, related_name='ordens',
    )
    conta = models.ForeignKey(
        'caixa.ContaBancaria', on_delete=models.PROTECT, related_name='ordens',
    )
    tipo = models.CharField('Tipo', max_length=50, choices=TipoOrdem.choices)
    quantidade = models.DecimalField(
        'Quantidade',
        max_digits=16,
        decimal_places=8,
        validators=[MinValueValidator(Decimal('0.00000001'))],
    )
    preco_unitario = models.DecimalField(
        'Preço unitário',
        max_digits=12,
        decimal_places=4,
        validators=[MinValueValidator(Decimal('0.0001'))],
    )
    data = models.DateTimeField('Data', default=timezone.now)

    class Meta:
        db_table = 'ordens_investimento'
        ordering = ['-data', '-id']

    def __str__(self):
        return f'{self.get_tipo_display()} de {self.ativo.ticker} ({self.quantidade.normalize():f})'

    @property
    def valor_total(self):
        """Valor financeiro total da ordem em reais (arredondado em 2 casas)."""
        if self.quantidade is None or self.preco_unitario is None:
            return Decimal('0.00')
        return (self.quantidade * self.preco_unitario).quantize(
            Decimal('0.01'), rounding=ROUND_HALF_UP,
        )

    def clean(self):
        if self.quantidade is not None and self.preco_unitario is not None:
            if self.valor_total < Decimal('0.01'):
                raise ValidationError('O valor total da ordem deve ser de pelo menos R$ 0,01.')
