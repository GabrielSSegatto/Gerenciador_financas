"""
Views da API REST do MoneyFlow (pensada para integrações futuras como bot do Telegram).

Reaproveita diretamente os services de caixa, investimentos e patrimonio,
sem duplicar regras de negócio.
"""
from datetime import date

from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from caixa import services as caixa_services
from caixa.models import Categoria, ContaBancaria, Transacao
from investimentos import cotacoes
from investimentos import services as investimentos_services
from patrimonio import services as patrimonio_services
from patrimonio.models import HistoricoPatrimonial

from .serializers import (
    CarteiraResumoSerializer,
    CategoriaSerializer,
    ContaBancariaSerializer,
    PatrimonioResumoSerializer,
    TransacaoSerializer,
)


@extend_schema(tags=['Caixa'], summary='Listar contas bancárias e saldos')
class ContaListAPIView(generics.ListAPIView):
    """Lista todas as contas bancárias e saldos do usuário autenticado."""

    serializer_class = ContaBancariaSerializer

    def get_queryset(self):
        return ContaBancaria.objects.filter(usuario=self.request.user)


@extend_schema(
    tags=['Caixa'],
    summary='Listar categorias',
    parameters=[
        OpenApiParameter(
            name='natureza',
            type=OpenApiTypes.STR,
            enum=['receita', 'despesa'],
            description='Filtra por natureza da categoria.',
        ),
    ],
)
class CategoriaListAPIView(generics.ListAPIView):
    """Lista as categorias do usuário (com filtro opcional ?natureza=receita|despesa)."""

    serializer_class = CategoriaSerializer

    def get_queryset(self):
        qs = Categoria.objects.filter(usuario=self.request.user)
        natureza = self.request.query_params.get('natureza')
        if natureza in (Categoria.Natureza.RECEITA, Categoria.Natureza.DESPESA):
            qs = qs.filter(natureza=natureza)
        return qs


@extend_schema(tags=['Caixa'])
class TransacaoListCreateAPIView(generics.ListCreateAPIView):
    """
    GET: lista transações do usuário com filtros opcionais.
    POST: registra nova receita/despesa de forma atômica via caixa.services.criar_transacao
          e devolve o saldo atualizado da conta.
    """

    serializer_class = TransacaoSerializer

    @extend_schema(
        summary='Listar transações com filtros',
        parameters=[
            OpenApiParameter('conta', OpenApiTypes.INT, description='Filtra pelo ID da conta bancária.'),
            OpenApiParameter('categoria', OpenApiTypes.INT, description='Filtra pelo ID da categoria.'),
            OpenApiParameter('natureza', OpenApiTypes.STR, enum=['receita', 'despesa'], description='Filtra por receita ou despesa.'),
            OpenApiParameter('data_inicio', OpenApiTypes.DATE, description='Data inicial (YYYY-MM-DD).'),
            OpenApiParameter('data_fim', OpenApiTypes.DATE, description='Data final (YYYY-MM-DD).'),
            OpenApiParameter('limite', OpenApiTypes.INT, description='Quantidade máxima de registros (até 200).'),
        ],
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(summary='Lançar nova receita ou despesa')
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def get_queryset(self):
        qs = (
            Transacao.objects.filter(usuario=self.request.user)
            .select_related('conta', 'categoria')
        )
        params = self.request.query_params

        conta_id = params.get('conta')
        if conta_id and conta_id.isdigit():
            qs = qs.filter(conta_id=int(conta_id))

        categoria_id = params.get('categoria')
        if categoria_id and categoria_id.isdigit():
            qs = qs.filter(categoria_id=int(categoria_id))

        natureza = params.get('natureza')
        if natureza in (Categoria.Natureza.RECEITA, Categoria.Natureza.DESPESA):
            qs = qs.filter(categoria__natureza=natureza)

        data_inicio = params.get('data_inicio')
        if data_inicio:
            try:
                qs = qs.filter(data__date__gte=date.fromisoformat(data_inicio))
            except ValueError:
                pass

        data_fim = params.get('data_fim')
        if data_fim:
            try:
                qs = qs.filter(data__date__lte=date.fromisoformat(data_fim))
            except ValueError:
                pass

        limite = params.get('limite')
        if limite and limite.isdigit():
            qs = qs[:min(int(limite), 200)]

        return qs

    def perform_create(self, serializer):
        transacao = Transacao(usuario=self.request.user, **serializer.validated_data)
        caixa_services.criar_transacao(transacao)
        # Recarrega a conta atualizada para devolver o novo saldo já na resposta do POST
        transacao.conta.refresh_from_db(fields=['saldo_atual'])
        serializer.instance = transacao


@extend_schema(tags=['Caixa'])
class TransacaoDetailAPIView(APIView):
    """GET e DELETE de uma transação específica do usuário (estorna saldo via service)."""

    def _get_transacao(self, request, pk):
        return get_object_or_404(
            Transacao.objects.select_related('conta', 'categoria'),
            pk=pk,
            usuario=request.user,
        )

    @extend_schema(summary='Detalhar transação', responses=TransacaoSerializer)
    def get(self, request, pk):
        transacao = self._get_transacao(request, pk)
        serializer = TransacaoSerializer(transacao, context={'request': request})
        return Response(serializer.data)

    @extend_schema(summary='Excluir transação e estornar saldo', responses={204: None})
    def delete(self, request, pk):
        transacao = self._get_transacao(request, pk)
        caixa_services.excluir_transacao(transacao)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PatrimonioResumoAPIView(APIView):
    """Retorna o resumo patrimonial consolidado (caixa + investimentos + histórico recente)."""

    @extend_schema(
        tags=['Patrimônio e Investimentos'],
        summary='Consultar resumo patrimonial consolidado',
        responses=PatrimonioResumoSerializer,
    )
    def get(self, request):
        status_cotacoes = cotacoes.atualizar_cotacoes_usuario(request.user)
        resumo = patrimonio_services.consolidar_patrimonio(request.user)
        historicos = (
            HistoricoPatrimonial.objects.filter(usuario=request.user)
            .order_by('-data')[:10]
        )

        return Response({
            'data_consulta': timezone.localdate().isoformat(),
            'total_caixa': f'{resumo["total_caixa"]:.2f}',
            'total_investido': f'{resumo["total_investido"]:.2f}',
            'patrimonio_liquido': f'{resumo["patrimonio_liquido"]:.2f}',
            'percentual_caixa': f'{resumo["pct_caixa"]:.1f}',
            'percentual_investido': f'{resumo["pct_investido"]:.1f}',
            'cotacoes_desatualizadas': status_cotacoes['teve_falha'],
            'usando_preco_medio': resumo['tem_cotacao_offline'],
            'historico_recente': [
                {
                    'data': h.data.isoformat(),
                    'total_caixa': f'{h.total_caixa:.2f}',
                    'total_investido': f'{h.total_investido:.2f}',
                    'patrimonio_liquido': f'{h.patrimonio_liquido:.2f}',
                }
                for h in historicos
            ],
        })


class CarteiraResumoAPIView(APIView):
    """Consulta somente leitura da carteira de investimentos do usuário."""

    @extend_schema(
        tags=['Patrimônio e Investimentos'],
        summary='Consultar carteira de investimentos (somente leitura)',
        responses=CarteiraResumoSerializer,
    )
    def get(self, request):
        status_cotacoes = cotacoes.atualizar_cotacoes_usuario(request.user)
        carteira = investimentos_services.calcular_carteira(request.user)

        return Response({
            'total_custo': f'{carteira["total_custo"]:.2f}',
            'total_investido': f'{carteira["total_investido"]:.2f}',
            'resultado_total': f'{carteira["resultado_total"]:.2f}',
            'rentabilidade_total_pct': f'{carteira["rentabilidade_total_pct"]:.2f}',
            'cotacoes_desatualizadas': status_cotacoes['teve_falha'],
            'usando_preco_medio': carteira['tem_cotacao_offline'],
            'posicoes': [
                {
                    'ticker': p['ativo'].ticker,
                    'nome': p['ativo'].nome,
                    'classe': p['ativo'].classe,
                    'classe_display': p['ativo'].get_classe_display(),
                    'quantidade': p['quantidade_fmt'],
                    'preco_medio': f'{p["preco_medio"]:.4f}',
                    'preco_atual': f'{p["preco_atual"]:.4f}',
                    'usando_preco_medio': p['usando_preco_medio'],
                    'valor_atual': f'{p["valor_atual"]:.2f}',
                    'resultado': f'{p["resultado"]:.2f}',
                    'rentabilidade_pct': f'{p["rentabilidade_pct"]:.2f}',
                }
                for p in carteira['posicoes']
            ],
        })
