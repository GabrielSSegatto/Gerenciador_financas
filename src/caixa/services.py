"""
Regras de negócio do caixa.

Por que um arquivo separado? Criar, alterar e excluir uma transação mexe em DUAS
tabelas (a transação e o saldo da conta). A view só chama estas funções e não
precisa saber desse detalhe.

Garantia importante do projeto: "saldo e histórico não podem ficar inconsistentes".
- transaction.atomic(): tudo dentro do bloco acontece junto ou nada acontece.
  Se der erro no meio, o Django desfaz (rollback) o que já tinha sido gravado.
- select_for_update(): trava a linha da conta no banco até o bloco terminar, para
  dois pedidos ao mesmo tempo não lerem o mesmo saldo e um sobrescrever o outro.
"""
from django.db import transaction

from .models import ContaBancaria


@transaction.atomic
def criar_transacao(transacao):
    conta = ContaBancaria.objects.select_for_update().get(pk=transacao.conta_id)
    conta.saldo_atual += transacao.efeito
    conta.save(update_fields=['saldo_atual'])
    transacao.save()


@transaction.atomic
def alterar_transacao(transacao, conta_antiga_id, efeito_antigo):
    """
    A transação pode mudar de valor, de categoria (receita vira despesa) e de conta.
    Por isso: desfaz o efeito antigo na conta antiga e aplica o novo na conta nova.
    """
    ids = sorted({conta_antiga_id, transacao.conta_id})  # ordem fixa evita deadlock
    contas = {
        c.pk: c
        for c in ContaBancaria.objects.select_for_update().filter(pk__in=ids).order_by('pk')
    }
    contas[conta_antiga_id].saldo_atual -= efeito_antigo
    contas[transacao.conta_id].saldo_atual += transacao.efeito
    for conta in contas.values():
        conta.save(update_fields=['saldo_atual'])
    transacao.save()


@transaction.atomic
def excluir_transacao(transacao):
    conta = ContaBancaria.objects.select_for_update().get(pk=transacao.conta_id)
    conta.saldo_atual -= transacao.efeito
    conta.save(update_fields=['saldo_atual'])
    transacao.delete()
