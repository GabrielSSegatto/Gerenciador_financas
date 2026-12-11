"""
Regras de negócio de investimentos (UC07).

Dependência unidirecional: investimentos -> caixa -> User.
Nenhuma função aqui altera ContaBancaria diretamente; toda mudança de saldo passa
por caixa.services (debitar_conta / creditar_conta) dentro de transaction.atomic.
"""
from decimal import Decimal, ROUND_HALF_UP

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Case, DecimalField, F, Sum, Value, When

from caixa import services as caixa_services

from .models import OrdemInvestimento, TipoOrdem

User = get_user_model()

DUAS_CASAS = Decimal('0.01')
QUATRO_CASAS = Decimal('0.0001')


def formatar_quantidade(valor):
    """Formata quantidade removendo zeros à direita (ex.: 10.00000000 -> '10')."""
    numero = Decimal(valor)
    if numero == 0:
        return '0'
    texto = format(numero.normalize(), 'f')
    if '.' in texto:
        texto = texto.rstrip('0').rstrip('.')
    return texto


def quantidade_em_custodia(usuario, ativo, excluir_ordem_id=None):
    """Retorna a quantidade líquida (compras - vendas) do usuário para um ativo."""
    qs = OrdemInvestimento.objects.filter(usuario=usuario, ativo=ativo)
    if excluir_ordem_id is not None:
        qs = qs.exclude(pk=excluir_ordem_id)

    resultado = qs.aggregate(
        total=Sum(
            Case(
                When(tipo=TipoOrdem.COMPRA, then=F('quantidade')),
                When(tipo=TipoOrdem.VENDA, then=-F('quantidade')),
                default=Value(Decimal('0')),
                output_field=DecimalField(max_digits=18, decimal_places=8),
            )
        )
    )['total']
    return resultado or Decimal('0')


def _custodia_cronologica_valida(usuario, ativo, excluir_ordem_id=None):
    """Garante que a custódia nunca fica negativa ao longo do histórico de ordens."""
    qs = OrdemInvestimento.objects.filter(usuario=usuario, ativo=ativo)
    if excluir_ordem_id is not None:
        qs = qs.exclude(pk=excluir_ordem_id)

    saldo_qtd = Decimal('0')
    for ordem in qs.order_by('data', 'id'):
        if ordem.tipo == TipoOrdem.COMPRA:
            saldo_qtd += ordem.quantidade
        else:
            saldo_qtd -= ordem.quantidade
            if saldo_qtd < Decimal('0'):
                return False
    return True


@transaction.atomic
def registrar_ordem(ordem):
    """
    Valida custódia (na venda), movimenta o saldo da conta no caixa e grava a ordem.
    """
    # Trava o usuário para evitar vendas concorrentes ultrapassarem a custódia
    User.objects.select_for_update().get(pk=ordem.usuario_id)

    if ordem.conta.usuario_id != ordem.usuario_id:
        raise ValidationError('A conta selecionada não pertence ao usuário.')

    valor_total = ordem.valor_total
    if valor_total < DUAS_CASAS:
        raise ValidationError('O valor total da ordem deve ser de pelo menos R$ 0,01.')

    if ordem.tipo == TipoOrdem.VENDA:
        disponivel = quantidade_em_custodia(ordem.usuario, ordem.ativo)
        if ordem.quantidade > disponivel:
            raise ValidationError(
                f'Quantidade insuficiente em custódia. '
                f'Máximo disponível para venda: {formatar_quantidade(disponivel)}.'
            )
        caixa_services.creditar_conta(ordem.conta_id, valor_total)
    else:
        caixa_services.debitar_conta(ordem.conta_id, valor_total)

    ordem.save()
    return ordem


@transaction.atomic
def excluir_ordem(ordem):
    """
    Cancela uma ordem, validando que o histórico de custódia permanece consistente,
    e estorna o valor na conta bancária vinculada.
    """
    User.objects.select_for_update().get(pk=ordem.usuario_id)
    ordem_travada = (
        OrdemInvestimento.objects.select_for_update()
        .select_related('ativo', 'conta')
        .get(pk=ordem.pk)
    )

    if ordem_travada.tipo == TipoOrdem.COMPRA:
        if not _custodia_cronologica_valida(
            ordem_travada.usuario, ordem_travada.ativo, excluir_ordem_id=ordem_travada.pk,
        ):
            raise ValidationError(
                'Não é possível excluir esta compra: parte ou toda a quantidade já foi vendida.'
            )
        caixa_services.creditar_conta(ordem_travada.conta_id, ordem_travada.valor_total)
    else:
        caixa_services.debitar_conta(ordem_travada.conta_id, ordem_travada.valor_total)

    ordem_travada.delete()


def calcular_carteira(usuario):
    """
    Calcula as posições atuais da carteira do usuário a partir das ordens registradas.

    Quando o ativo ainda não possui `ultimo_preco` (APIs UC09/UC10 ainda não integradas
    ou indisponíveis), utiliza o preço médio de aquisição como fallback.
    """
    ordens = (
        OrdemInvestimento.objects.filter(usuario=usuario)
        .select_related('ativo')
        .order_by('data', 'id')
    )

    acumulado = {}
    for ordem in ordens:
        item = acumulado.setdefault(
            ordem.ativo_id,
            {'ativo': ordem.ativo, 'quantidade': Decimal('0'), 'custo_total': Decimal('0')},
        )
        if ordem.tipo == TipoOrdem.COMPRA:
            item['quantidade'] += ordem.quantidade
            item['custo_total'] += ordem.quantidade * ordem.preco_unitario
        else:
            if item['quantidade'] > Decimal('0'):
                preco_medio_atual = item['custo_total'] / item['quantidade']
                item['quantidade'] -= ordem.quantidade
                if item['quantidade'] <= Decimal('0'):
                    item['quantidade'] = Decimal('0')
                    item['custo_total'] = Decimal('0')
                else:
                    item['custo_total'] -= ordem.quantidade * preco_medio_atual

    posicoes = []
    total_custo = Decimal('0.00')
    total_investido = Decimal('0.00')

    for item in acumulado.values():
        qtd = item['quantidade']
        if qtd <= Decimal('0'):
            continue

        ativo = item['ativo']
        custo_total = item['custo_total'].quantize(DUAS_CASAS, rounding=ROUND_HALF_UP)
        preco_medio = (item['custo_total'] / qtd).quantize(QUATRO_CASAS, rounding=ROUND_HALF_UP)

        usando_preco_medio = ativo.ultimo_preco is None
        preco_atual = preco_medio if usando_preco_medio else ativo.ultimo_preco
        valor_atual = (qtd * preco_atual).quantize(DUAS_CASAS, rounding=ROUND_HALF_UP)
        resultado = valor_atual - custo_total

        if custo_total > Decimal('0.00'):
            rentabilidade_pct = ((resultado / custo_total) * Decimal('100')).quantize(
                DUAS_CASAS, rounding=ROUND_HALF_UP,
            )
        else:
            rentabilidade_pct = Decimal('0.00')

        total_custo += custo_total
        total_investido += valor_atual

        posicoes.append({
            'ativo': ativo,
            'quantidade': qtd,
            'quantidade_fmt': formatar_quantidade(qtd),
            'preco_medio': preco_medio,
            'custo_total': custo_total,
            'preco_atual': preco_atual,
            'usando_preco_medio': usando_preco_medio,
            'valor_atual': valor_atual,
            'resultado': resultado,
            'rentabilidade_pct': rentabilidade_pct,
        })

    posicoes.sort(key=lambda p: (-p['valor_atual'], p['ativo'].ticker))

    resultado_total = total_investido - total_custo
    if total_custo > Decimal('0.00'):
        rentabilidade_total_pct = ((resultado_total / total_custo) * Decimal('100')).quantize(
            DUAS_CASAS, rounding=ROUND_HALF_UP,
        )
    else:
        rentabilidade_total_pct = Decimal('0.00')

    return {
        'posicoes': posicoes,
        'total_custo': total_custo,
        'total_investido': total_investido,
        'resultado_total': resultado_total,
        'rentabilidade_total_pct': rentabilidade_total_pct,
        'tem_cotacao_offline': any(p['usando_preco_medio'] for p in posicoes),
    }


def total_investido_usuario(usuario):
    """Atalho usado pelo app patrimonio para obter o total investido da carteira."""
    return calcular_carteira(usuario)['total_investido']
