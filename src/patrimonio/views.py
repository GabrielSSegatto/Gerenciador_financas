from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from investimentos import cotacoes

from . import services
from .models import HistoricoPatrimonial


@login_required(login_url='login')
def dashboard(request):
    # UC08 (include UC09/UC10): atualiza cotações B3 e Cripto com cache e fallback seguro
    status_cotacoes = cotacoes.atualizar_cotacoes_usuario(request.user)
    resumo = services.consolidar_patrimonio(request.user)
    # UC08: registra/atualiza o instantâneo diário sem duplicar a data
    services.gerar_snapshot(request.user, resumo=resumo)

    historicos_asc = list(
        HistoricoPatrimonial.objects.filter(usuario=request.user).order_by('data')
    )
    serie_grafico = [
        {
            'data': h.data.strftime('%d/%m/%Y'),
            'total_caixa': float(h.total_caixa),
            'total_investido': float(h.total_investido),
            'patrimonio_liquido': float(h.patrimonio_liquido),
        }
        for h in historicos_asc
    ]

    historicos_recentes = list(reversed(historicos_asc))[:10]

    return render(request, 'patrimonio/dashboard.html', {
        'resumo': resumo,
        'serie_grafico': serie_grafico,
        'historicos_recentes': historicos_recentes,
        'cotacoes_desatualizadas': status_cotacoes['teve_falha'],
    })


@login_required(login_url='login')
def historico(request):
    historicos = HistoricoPatrimonial.objects.filter(usuario=request.user)
    return render(request, 'patrimonio/historico.html', {'historicos': historicos})


@login_required(login_url='login')
@require_POST
def registrar_snapshot(request):
    services.gerar_snapshot(request.user)
    messages.success(request, 'Snapshot patrimonial atualizado para hoje.')
    return redirect('historico_patrimonial')
