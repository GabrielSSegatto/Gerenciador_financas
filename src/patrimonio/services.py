"""
Regras de consolidação patrimonial e geração de snapshots diários (UC08).

Dependência unidirecional: patrimonio -> investimentos -> caixa -> User.
Este módulo apenas lê dados de caixa e investimentos e grava em HistoricoPatrimonial.
"""
from decimal import Decimal, ROUND_HALF_UP

from django.contrib.auth import get_user_model
from django.db.models import Sum
from django.utils import timezone

from caixa.models import ContaBancaria
from investimentos import services as investimentos_services

from .models import HistoricoPatrimonial

User = get_user_model()
DUAS_CASAS = Decimal('0.01')


def consolidar_patrimonio(usuario):
    """Consolida saldos de caixa, carteira de investimentos e alocação do usuário."""
    total_caixa = (
        ContaBancaria.objects.filter(usuario=usuario)
        .aggregate(total=Sum('saldo_atual'))['total']
        or Decimal('0.00')
    ).quantize(DUAS_CASAS, rounding=ROUND_HALF_UP)

    carteira = investimentos_services.calcular_carteira(usuario)
    total_investido = carteira['total_investido']
    patrimonio_liquido = (total_caixa + total_investido).quantize(
        DUAS_CASAS, rounding=ROUND_HALF_UP,
    )

    # Percentuais de alocação (evita barra distorcida caso o caixa esteja negativo)
    caixa_positivo = max(total_caixa, Decimal('0.00'))
    base_alocacao = caixa_positivo + total_investido
    if base_alocacao > Decimal('0.00'):
        pct_caixa = ((caixa_positivo / base_alocacao) * Decimal('100')).quantize(
            Decimal('0.1'), rounding=ROUND_HALF_UP,
        )
        pct_investido = (Decimal('100.0') - pct_caixa).quantize(
            Decimal('0.1'), rounding=ROUND_HALF_UP,
        )
    else:
        pct_caixa = Decimal('0.0')
        pct_investido = Decimal('0.0')

    # Distribuição dos investimentos por classe de ativo
    totais_classe = {}
    for pos in carteira['posicoes']:
        nome_classe = pos['ativo'].get_classe_display()
        totais_classe[nome_classe] = totais_classe.get(nome_classe, Decimal('0.00')) + pos['valor_atual']

    por_classe = []
    for nome_classe, valor in sorted(totais_classe.items(), key=lambda x: -x[1]):
        pct = (
            ((valor / total_investido) * Decimal('100')).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
            if total_investido > Decimal('0.00')
            else Decimal('0.0')
        )
        por_classe.append({'classe': nome_classe, 'valor': valor, 'percentual': pct})

    return {
        'total_caixa': total_caixa,
        'total_investido': total_investido,
        'patrimonio_liquido': patrimonio_liquido,
        'pct_caixa': pct_caixa,
        'pct_investido': pct_investido,
        'carteira': carteira,
        'por_classe': por_classe,
        'tem_cotacao_offline': carteira['tem_cotacao_offline'],
    }


def gerar_snapshot(usuario, data=None, resumo=None):
    """
    Grava ou atualiza o retrato patrimonial do dia para o usuário.
    Usa update_or_create em (usuario, data) para evitar duplicidade no mesmo dia.
    """
    if resumo is None:
        resumo = consolidar_patrimonio(usuario)

    dia = data or timezone.localdate()
    snapshot, _ = HistoricoPatrimonial.objects.update_or_create(
        usuario=usuario,
        data=dia,
        defaults={
            'total_caixa': resumo['total_caixa'],
            'total_investido': resumo['total_investido'],
        },
    )
    return snapshot


def gerar_snapshots_todos_usuarios(data=None):
    """Gera snapshots diários para todos os usuários ativos (usado pelo comando agendado)."""
    dia = data or timezone.localdate()
    total = 0
    for usuario in User.objects.filter(is_active=True):
        gerar_snapshot(usuario, data=dia)
        total += 1
    return total
