from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import ProtectedError, Sum
from django.shortcuts import get_object_or_404, redirect, render

from . import services
from .forms import CategoriaForm, ContaForm, TransacaoForm
from .models import Categoria, ContaBancaria, Transacao

# Contas Bancárias

@login_required(login_url='login')
def listar_contas(request):
    contas = ContaBancaria.objects.filter(usuario=request.user)
    total = contas.aggregate(total=Sum('saldo_atual'))['total'] or 0
    return render(request, 'caixa/listar_contas.html', {'contas': contas, 'total': total})


@login_required(login_url='login')
def cadastrar_conta(request):
    if request.method == 'POST':
        form = ContaForm(request.POST)
        if form.is_valid():
            conta = form.save(commit=False)  # monta o objeto SEM gravar ainda
            conta.usuario = request.user      # preenche o dono
            conta.save()
            messages.success(request, 'Conta criada com sucesso.')
            return redirect('listar_contas')
        messages.error(request, 'Erro no preenchimento do formulário.')
    else:
        form = ContaForm()
    return render(request, 'caixa/form.html', {
        'form': form, 'titulo': 'Nova conta', 'voltar': 'listar_contas',
    })


@login_required(login_url='login')
def alterar_conta(request, id):
    conta = get_object_or_404(ContaBancaria, pk=id, usuario=request.user)
    if request.method == 'POST':
        form = ContaForm(request.POST, instance=conta)
        if form.is_valid():
            form.save()
            messages.success(request, 'Conta alterada com sucesso.')
            return redirect('listar_contas')
        messages.error(request, 'Erro no preenchimento do formulário.')
    else:
        form = ContaForm(instance=conta)
    return render(request, 'caixa/form.html', {
        'form': form, 'titulo': 'Alterar conta', 'voltar': 'listar_contas',
    })


@login_required(login_url='login')
def excluir_conta(request, id):
    conta = get_object_or_404(ContaBancaria, pk=id, usuario=request.user)
    if request.method == 'POST':
        try:
            conta.delete()
            messages.success(request, 'Conta excluída com sucesso.')
        except ProtectedError:  # on_delete=PROTECT: ainda existem transações ou ordens nela
            messages.error(request, 'Não é possível excluir: esta conta tem transações ou ordens vinculadas.')
        return redirect('listar_contas')
    return render(request, 'caixa/excluir.html', {
        'objeto': conta, 'titulo': 'Excluir conta', 'voltar': 'listar_contas',
    })


# Categorias

@login_required(login_url='login')
def listar_categorias(request):
    categorias = Categoria.objects.filter(usuario=request.user)
    return render(request, 'caixa/listar_categorias.html', {'categorias': categorias})


@login_required(login_url='login')
def cadastrar_categoria(request):
    if request.method == 'POST':
        form = CategoriaForm(request.POST, usuario=request.user)
        if form.is_valid():
            categoria = form.save(commit=False)
            categoria.usuario = request.user
            categoria.save()
            messages.success(request, 'Categoria criada com sucesso.')
            return redirect('listar_categorias')
        messages.error(request, 'Erro no preenchimento do formulário.')
    else:
        form = CategoriaForm(usuario=request.user)
    return render(request, 'caixa/form.html', {
        'form': form, 'titulo': 'Nova categoria', 'voltar': 'listar_categorias',
    })


@login_required(login_url='login')
def alterar_categoria(request, id):
    categoria = get_object_or_404(Categoria, pk=id, usuario=request.user)
    if request.method == 'POST':
        form = CategoriaForm(request.POST, instance=categoria, usuario=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Categoria alterada com sucesso.')
            return redirect('listar_categorias')
        messages.error(request, 'Erro no preenchimento do formulário.')
    else:
        form = CategoriaForm(instance=categoria, usuario=request.user)
    return render(request, 'caixa/form.html', {
        'form': form, 'titulo': 'Alterar categoria', 'voltar': 'listar_categorias',
    })


@login_required(login_url='login')
def excluir_categoria(request, id):
    categoria = get_object_or_404(Categoria, pk=id, usuario=request.user)
    if request.method == 'POST':
        try:
            categoria.delete()
            messages.success(request, 'Categoria excluída com sucesso.')
        except ProtectedError:
            messages.error(request, 'Não é possível excluir: esta categoria tem transações.')
        return redirect('listar_categorias')
    return render(request, 'caixa/excluir.html', {
        'objeto': categoria, 'titulo': 'Excluir categoria', 'voltar': 'listar_categorias',
    })


# Transações

@login_required(login_url='login')
def listar_transacoes(request):
    # select_related faz um JOIN e traz conta e categoria na mesma consulta.
    # Sem ele, o template faria 1 consulta extra por linha (o problema "N+1").
    transacoes = Transacao.objects.filter(usuario=request.user).select_related('conta', 'categoria')
    return render(request, 'caixa/listar_transacoes.html', {'transacoes': transacoes})


@login_required(login_url='login')
def cadastrar_transacao(request):
    if request.method == 'POST':
        form = TransacaoForm(request.POST, usuario=request.user)
        if form.is_valid():
            transacao = form.save(commit=False)
            transacao.usuario = request.user
            services.criar_transacao(transacao)  # grava a transação E atualiza o saldo
            messages.success(request, 'Transação registrada com sucesso.')
            return redirect('listar_transacoes')
        messages.error(request, 'Erro no preenchimento do formulário.')
    else:
        form = TransacaoForm(usuario=request.user)
    return render(request, 'caixa/form.html', {
        'form': form, 'titulo': 'Nova transação', 'voltar': 'listar_transacoes',
    })


@login_required(login_url='login')
def alterar_transacao(request, id):
    transacao = get_object_or_404(Transacao, pk=id, usuario=request.user)
    conta_antiga_id = transacao.conta_id
    efeito_antigo = transacao.efeito
    if request.method == 'POST':
        form = TransacaoForm(request.POST, instance=transacao, usuario=request.user)
        if form.is_valid():
            services.alterar_transacao(form.instance, conta_antiga_id, efeito_antigo)
            messages.success(request, 'Transação alterada com sucesso.')
            return redirect('listar_transacoes')
        messages.error(request, 'Erro no preenchimento do formulário.')
    else:
        form = TransacaoForm(instance=transacao, usuario=request.user)
    return render(request, 'caixa/form.html', {
        'form': form, 'titulo': 'Alterar transação', 'voltar': 'listar_transacoes',
    })


@login_required(login_url='login')
def excluir_transacao(request, id):
    transacao = get_object_or_404(Transacao, pk=id, usuario=request.user)
    if request.method == 'POST':
        services.excluir_transacao(transacao)  # apaga E devolve o valor ao saldo
        messages.success(request, 'Transação excluída com sucesso.')
        return redirect('listar_transacoes')
    return render(request, 'caixa/excluir.html', {
        'objeto': transacao, 'titulo': 'Excluir transação', 'voltar': 'listar_transacoes',
    })
