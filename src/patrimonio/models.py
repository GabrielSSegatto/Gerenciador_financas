from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class HistoricoPatrimonial(models.Model):
    """Retrato diário consolidado (caixa + investimentos) do patrimônio de um usuário (UC08)."""

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='historicos_patrimoniais',
    )
    data = models.DateField('Data', default=timezone.localdate)
    total_caixa = models.DecimalField(
        'Total em caixa', max_digits=15, decimal_places=2, default=Decimal('0.00'),
    )
    total_investido = models.DecimalField(
        'Total investido', max_digits=15, decimal_places=2, default=Decimal('0.00'),
    )

    class Meta:
        db_table = 'historicos_patrimoniais'
        ordering = ['-data']
        constraints = [
            models.UniqueConstraint(
                fields=['usuario', 'data'],
                name='unique_historico_usuario_data',
            ),
        ]

    def __str__(self):
        return f'{self.usuario} - {self.data:%d/%m/%Y}: R$ {self.patrimonio_liquido:.2f}'

    @property
    def patrimonio_liquido(self):
        return self.total_caixa + self.total_investido
