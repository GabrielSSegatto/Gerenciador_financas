from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .forms import AtivoForm
from .models import Ativo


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