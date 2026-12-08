from decimal import Decimal
 
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
 
from .models import Categoria, ContaBancaria, Transacao
 
SENHA = 'Senha#Forte123'
 
 
class CaixaBaseTest(TestCase):
    """Prepara o cenário: dois usuários (ana e beto) e dados da ana."""
 
    def setUp(self):
        self.ana = User.objects.create_user('ana', 'ana@x.com', SENHA)
        self.beto = User.objects.create_user('beto', 'beto@x.com', SENHA)
        self.client.login(username='ana', password=SENHA)
 
        self.nubank = ContaBancaria.objects.create(
            usuario=self.ana, nome='Nubank', tipo='corrente', saldo_atual=Decimal('100.00'))
        self.carteira = ContaBancaria.objects.create(
            usuario=self.ana, nome='Carteira', tipo='carteira', saldo_atual=Decimal('0.00'))
        self.salario = Categoria.objects.create(usuario=self.ana, nome='Salário', natureza='receita')
        self.mercado = Categoria.objects.create(usuario=self.ana, nome='Mercado', natureza='despesa')
 
    def dados_transacao(self, **extra):
        dados = {
            'conta': self.nubank.pk, 'categoria': self.mercado.pk,
            'valor': '80.50', 'descricao': '', 'data': '2026-12-08T10:00',
        }
        dados.update(extra)
        return dados
 
    def saldo(self, conta):
        conta.refresh_from_db()
        return conta.saldo_atual
 
 
class AcessoTest(CaixaBaseTest):
    def test_sem_login_vai_para_o_login(self):
        self.client.logout()
        for nome in ['listar_contas', 'listar_categorias', 'listar_transacoes',
                     'cadastrar_conta', 'cadastrar_categoria', 'cadastrar_transacao']:
            resposta = self.client.get(reverse(nome))
            self.assertEqual(resposta.status_code, 302, nome)
            self.assertIn('/login/', resposta['Location'], nome)
 
    def test_paginas_abrem_logado(self):
        for nome in ['listar_contas', 'listar_categorias', 'listar_transacoes',
                     'cadastrar_conta', 'cadastrar_categoria', 'cadastrar_transacao']:
            self.assertEqual(self.client.get(reverse(nome)).status_code, 200, nome)
 
 
class ContaTest(CaixaBaseTest):  # UC03
    def test_criar_conta_fica_com_o_dono(self):
        self.client.post(reverse('cadastrar_conta'),
                         {'nome': 'Poupança', 'tipo': 'poupanca', 'saldo_atual': '50'})
        conta = ContaBancaria.objects.get(nome='Poupança')
        self.assertEqual(conta.usuario, self.ana)
        self.assertEqual(conta.saldo_atual, Decimal('50.00'))
 
    def test_editar_muda_o_nome_mas_nao_o_saldo(self):
        self.client.post(reverse('alterar_conta', args=[self.nubank.pk]),
                         {'nome': 'Nubank 2', 'tipo': 'corrente', 'saldo_atual': '99999'})
        self.nubank.refresh_from_db()
        self.assertEqual(self.nubank.nome, 'Nubank 2')
        self.assertEqual(self.nubank.saldo_atual, Decimal('100.00'))
 
    def test_exclui_conta_sem_transacoes(self):
        self.client.post(reverse('excluir_conta', args=[self.carteira.pk]))
        self.assertFalse(ContaBancaria.objects.filter(pk=self.carteira.pk).exists())
 
    def test_nao_exclui_conta_com_transacoes(self):
        self.client.post(reverse('cadastrar_transacao'), self.dados_transacao())
        resposta = self.client.post(reverse('excluir_conta', args=[self.nubank.pk]), follow=True)
        self.assertTrue(ContaBancaria.objects.filter(pk=self.nubank.pk).exists())
        self.assertContains(resposta, 'tem transações')
 
 
class CategoriaTest(CaixaBaseTest):  # UC04
    def test_criar_categoria(self):
        self.client.post(reverse('cadastrar_categoria'), {'nome': 'Lazer', 'natureza': 'despesa'})
        self.assertTrue(Categoria.objects.filter(usuario=self.ana, nome='Lazer').exists())
 
    def test_categoria_duplicada_e_bloqueada(self):
        self.client.post(reverse('cadastrar_categoria'), {'nome': 'mercado', 'natureza': 'despesa'})
        self.assertEqual(Categoria.objects.filter(usuario=self.ana, nome__iexact='mercado').count(), 1)
 
    def test_natureza_nao_muda_na_edicao(self):
        self.client.post(reverse('alterar_categoria', args=[self.mercado.pk]),
                         {'nome': 'Mercado', 'natureza': 'receita'})
        self.mercado.refresh_from_db()
        self.assertEqual(self.mercado.natureza, 'despesa')
 
    def test_nao_exclui_categoria_com_transacoes(self):
        self.client.post(reverse('cadastrar_transacao'), self.dados_transacao())
        self.client.post(reverse('excluir_categoria', args=[self.mercado.pk]))
        self.assertTrue(Categoria.objects.filter(pk=self.mercado.pk).exists())
 
 
class TransacaoTest(CaixaBaseTest):  # UC05
    def test_receita_soma_no_saldo(self):
        self.client.post(reverse('cadastrar_transacao'),
                         self.dados_transacao(categoria=self.salario.pk, valor='500.00'))
        self.assertEqual(self.saldo(self.nubank), Decimal('600.00'))
 
    def test_despesa_subtrai_do_saldo(self):
        self.client.post(reverse('cadastrar_transacao'), self.dados_transacao())
        self.assertEqual(self.saldo(self.nubank), Decimal('19.50'))
 
    def test_valor_zero_ou_negativo_e_recusado(self):
        for valor in ['0', '-5']:
            self.client.post(reverse('cadastrar_transacao'), self.dados_transacao(valor=valor))
        self.assertEqual(Transacao.objects.count(), 0)
        self.assertEqual(self.saldo(self.nubank), Decimal('100.00'))
 
    def test_alterar_valor_reajusta_o_saldo(self):
        self.client.post(reverse('cadastrar_transacao'), self.dados_transacao())
        t = Transacao.objects.get()
        self.client.post(reverse('alterar_transacao', args=[t.pk]), self.dados_transacao(valor='100.00'))
        self.assertEqual(self.saldo(self.nubank), Decimal('0.00'))
 
    def test_alterar_trocando_de_conta(self):
        self.client.post(reverse('cadastrar_transacao'), self.dados_transacao(valor='100.00'))
        t = Transacao.objects.get()
        self.client.post(reverse('alterar_transacao', args=[t.pk]),
                         self.dados_transacao(valor='100.00', conta=self.carteira.pk))
        self.assertEqual(self.saldo(self.nubank), Decimal('100.00'))
        self.assertEqual(self.saldo(self.carteira), Decimal('-100.00'))
 
    def test_alterar_trocando_de_despesa_para_receita(self):
        self.client.post(reverse('cadastrar_transacao'), self.dados_transacao(valor='100.00'))
        t = Transacao.objects.get()
        self.client.post(reverse('alterar_transacao', args=[t.pk]),
                         self.dados_transacao(valor='100.00', categoria=self.salario.pk))
        self.assertEqual(self.saldo(self.nubank), Decimal('200.00'))
 
    def test_excluir_devolve_o_saldo(self):
        self.client.post(reverse('cadastrar_transacao'), self.dados_transacao())
        t = Transacao.objects.get()
        self.client.post(reverse('excluir_transacao', args=[t.pk]))
        self.assertFalse(Transacao.objects.exists())
        self.assertEqual(self.saldo(self.nubank), Decimal('100.00'))
 
 
class IsolamentoTest(CaixaBaseTest):
    """O beto não pode enxergar nem mexer nos dados da ana."""
 
    def setUp(self):
        super().setUp()
        self.client.post(reverse('cadastrar_transacao'), self.dados_transacao())
        self.transacao = Transacao.objects.get()
        self.client.logout()
        self.client.login(username='beto', password=SENHA)
 
    def test_beto_recebe_404_nos_dados_da_ana(self):
        urls = [
            reverse('alterar_conta', args=[self.nubank.pk]),
            reverse('excluir_conta', args=[self.nubank.pk]),
            reverse('alterar_categoria', args=[self.mercado.pk]),
            reverse('alterar_transacao', args=[self.transacao.pk]),
            reverse('excluir_transacao', args=[self.transacao.pk]),
        ]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 404, url)
 
    def test_listas_do_beto_nao_mostram_dados_da_ana(self):
        self.assertNotContains(self.client.get(reverse('listar_contas')), 'Nubank')
        self.assertNotContains(self.client.get(reverse('listar_transacoes')), 'Mercado')
 
    def test_beto_nao_lanca_transacao_na_conta_da_ana(self):
        self.client.post(reverse('cadastrar_transacao'), self.dados_transacao(valor='10'))
        self.assertEqual(Transacao.objects.filter(usuario=self.beto).count(), 0)
 