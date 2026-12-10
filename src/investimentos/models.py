from django.core.exceptions import ValidationError
from django.db import models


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