from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import cotacoes, services
from .forms import AtivoForm, OrdemForm
from .models import Ativo, OrdemInvestimento


# Ativos (UC06)

@login_required(login_url='login')
def listar_ativos(request):
    # O catálogo é de todos os usuários
    ativos = Ativo.objects.all()
    return render(request, 'investimentos/listar_ativos.html', {'ativos': ativos})


@login_required(login_url='login')
def cadastrar_ativo(request):
    # Só administradores cadastram ativos (o catálogo é de todos os usuários).
    if not request.user.is_staff:
        messages.error(request, 'Apenas administradores podem cadastrar ativos.')
        return redirect('listar_ativos')

    if request.method == 'POST':
        form = AtivoForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Ativo cadastrado com sucesso.')
            return redirect('listar_ativos')
        messages.error(request, 'Erro no preenchimento do formulário.')
    else:
        form = AtivoForm()
    # da pra aproveitar o form generico do caixa
    return render(request, 'caixa/form.html', {
        'form': form, 'titulo': 'Novo ativo', 'voltar': 'listar_ativos',
    })


# Carteira e Ordens de Investimento (UC07)

@login_required(login_url='login')
def carteira(request):
    status_cotacoes = cotacoes.atualizar_cotacoes_usuario(request.user)
    resumo = services.calcular_carteira(request.user)
    ordens_recentes = (
        OrdemInvestimento.objects.filter(usuario=request.user)
        .select_related('ativo', 'conta')[:10]
    )
    return render(request, 'investimentos/carteira.html', {
        'resumo': resumo,
        'ordens_recentes': ordens_recentes,
        'cotacoes_desatualizadas': status_cotacoes['teve_falha'],
    })


@login_required(login_url='login')
@require_POST
def atualizar_cotacoes(request):
    status = cotacoes.atualizar_cotacoes_usuario(request.user, forcar=True)
    if not status['consultou_api']:
        messages.warning(request, 'Você não possui ativos de renda variável ou cripto em custódia para atualizar.')
    elif status['teve_falha'] and not status['atualizados']:
        messages.warning(
            request,
            'Aviso: Cotações de mercado desatualizadas por instabilidade no provedor de dados.',
        )
    elif status['teve_falha']:
        messages.warning(
            request,
            f'Cotações atualizadas parcialmente ({", ".join(status["atualizados"])}). '
            f'Falha em: {", ".join(status["falhas"])}.',
        )
    else:
        messages.success(
            request,
            f'Cotações atualizadas com sucesso ({", ".join(status["atualizados"])}).',
        )
    return redirect('carteira')


@login_required(login_url='login')
def listar_ordens(request):
    ordens = (
        OrdemInvestimento.objects.filter(usuario=request.user)
        .select_related('ativo', 'conta')
    )
    return render(request, 'investimentos/listar_ordens.html', {'ordens': ordens})


@login_required(login_url='login')
def cadastrar_ordem(request):
    initial = {}
    ativo_id = request.GET.get('ativo')
    if ativo_id and Ativo.objects.filter(pk=ativo_id).exists():
        initial['ativo'] = ativo_id

    if request.method == 'POST':
        form = OrdemForm(request.POST, usuario=request.user)
        if form.is_valid():
            ordem = form.save(commit=False)
            ordem.usuario = request.user
            try:
                services.registrar_ordem(ordem)
            except ValidationError as erro:
                form.add_error(None, erro)
                messages.error(request, 'Não foi possível registrar a ordem.')
            else:
                messages.success(request, 'Ordem registrada com sucesso.')
                return redirect('carteira')
        else:
            messages.error(request, 'Erro no preenchimento do formulário.')
    else:
        form = OrdemForm(usuario=request.user, initial=initial)

    return render(request, 'caixa/form.html', {
        'form': form, 'titulo': 'Nova ordem de investimento', 'voltar': 'carteira',
    })


@login_required(login_url='login')
def excluir_ordem(request, id):
    ordem = get_object_or_404(OrdemInvestimento, pk=id, usuario=request.user)
    if request.method == 'POST':
        try:
            services.excluir_ordem(ordem)
        except ValidationError as erro:
            messages.error(request, ' '.join(erro.messages))
        else:
            messages.success(request, 'Ordem excluída e saldo da conta estornado.')
        return redirect('listar_ordens')
    return render(request, 'caixa/excluir.html', {
        'objeto': ordem, 'titulo': 'Excluir ordem', 'voltar': 'listar_ordens',
    })
