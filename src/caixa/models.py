from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

class ContaBancaria(models.Model):
    class Tipo(models.TextChoices):
        CORRENTE = 'corrente', 'Conta corrente'
        POUPANCA = 'poupanca', 'Poupança'
        CARTEIRA = 'carteira', 'Carteira (dinheiro)'
        CORRETORA = 'corretora', 'Conta de corretora'
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='contas'
    )
    nome = models.CharField('Nome', max_length=100)
    tipo = models.CharField('Tipo', max_length=50, choices=Tipo.choices)
    saldo_atual = models.DecimalField(
        'Saldo', max_digits=12, decimal_places=2, default=Decimal('0.00')
    )

    class Meta:
        db_table = 'contas_bancarias'
        ordering = ['nome']

    def __str__(self):
        return self.nome


class Categoria(models.Model):
    class Natureza(models.TextChoices):
        RECEITA = 'receita', 'Receita'
        DESPESA = 'despesa', 'Despesa'

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='categorias'
    )
    nome = models.CharField('Nome', max_length=100)
    natureza = models.CharField('Natureza', max_length=50, choices=Natureza.choices)

    class Meta:
        db_table = 'categorias'
        ordering = ['nome']

    def __str__(self):
        return f'{self.nome} ({self.get_natureza_display()})'


class Transacao(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='transacoes'
    )
    conta = models.ForeignKey(
        ContaBancaria, on_delete=models.PROTECT, related_name='transacoes'
    )
    categoria = models.ForeignKey(
        Categoria, on_delete=models.PROTECT, related_name='transacoes'
    )
    valor = models.DecimalField(
        'Valor', max_digits=12, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    descricao = models.CharField('Descrição', max_length=200, blank=True)
    data = models.DateTimeField('Data', default=timezone.now)

    class Meta:
        db_table = 'transacoes'
        ordering = ['-data']

    def __str__(self):
        return f'{self.categoria.nome}: {self.valor}'

    @property
    def efeito(self):
        """Quanto esta transação muda o saldo da conta (positivo ou negativo)."""
        if self.categoria.natureza == Categoria.Natureza.RECEITA:
            return self.valor
        return -self.valor
