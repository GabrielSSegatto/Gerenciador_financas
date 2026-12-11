from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from caixa.models import Categoria, ContaBancaria, Transacao
from investimentos import services as inv_services
from investimentos.models import Ativo, ClasseAtivo, OrdemInvestimento, TipoOrdem

SENHA = 'Senha#Forte123'


class ApiRestTest(TestCase):
    def setUp(self):
        self.ana = User.objects.create_user('ana', 'ana@x.com', SENHA)
        self.beto = User.objects.create_user('beto', 'beto@x.com', SENHA)

        self.token_ana = Token.objects.create(user=self.ana)
        self.token_beto = Token.objects.create(user=self.beto)

        self.nubank = ContaBancaria.objects.create(
            usuario=self.ana, nome='Nubank', tipo='corrente', saldo_atual=Decimal('1000.00'),
        )
        self.mercado = Categoria.objects.create(
            usuario=self.ana, nome='Mercado', natureza=Categoria.Natureza.DESPESA,
        )
        self.salario = Categoria.objects.create(
            usuario=self.ana, nome='Salário', natureza=Categoria.Natureza.RECEITA,
        )
        self.conta_beto = ContaBancaria.objects.create(
            usuario=self.beto, nome='Inter', tipo='corrente', saldo_atual=Decimal('500.00'),
        )
        self.cat_beto = Categoria.objects.create(
            usuario=self.beto, nome='Lazer', natureza=Categoria.Natureza.DESPESA,
        )

        self.api = APIClient()

    def _autenticar(self, token):
        self.api.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')

    def test_endpoints_exigem_autenticacao(self):
        for nome in ['api_contas', 'api_categorias', 'api_transacoes', 'api_patrimonio', 'api_carteira']:
            resp = self.api.get(reverse(nome))
            self.assertEqual(resp.status_code, 401, nome)

    def test_obter_token_com_credenciais_validas_e_invalidas(self):
        resp_ok = self.api.post(
            reverse('api_token'),
            {'username': 'ana', 'password': SENHA},
            format='json',
        )
        self.assertEqual(resp_ok.status_code, 200)
        self.assertEqual(resp_ok.data['token'], self.token_ana.key)

        resp_erro = self.api.post(
            reverse('api_token'),
            {'username': 'ana', 'password': 'errada'},
            format='json',
        )
        self.assertEqual(resp_erro.status_code, 400)

    def test_listar_contas_e_categorias_com_isolamento_e_filtro(self):
        self._autenticar(self.token_ana)

        resp_contas = self.api.get(reverse('api_contas'))
        self.assertEqual(resp_contas.status_code, 200)
        self.assertEqual(len(resp_contas.data), 1)
        self.assertEqual(resp_contas.data[0]['nome'], 'Nubank')

        resp_cats = self.api.get(reverse('api_categorias'), {'natureza': 'despesa'})
        self.assertEqual(resp_cats.status_code, 200)
        self.assertEqual(len(resp_cats.data), 1)
        self.assertEqual(resp_cats.data[0]['nome'], 'Mercado')

    def test_lancar_gasto_e_receita_via_api_atualiza_saldo_atomicamente(self):
        self._autenticar(self.token_ana)

        resp = self.api.post(
            reverse('api_transacoes'),
            {
                'conta': self.nubank.pk,
                'categoria': self.mercado.pk,
                'valor': '125.50',
                'descricao': 'Almoço via Telegram',
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data['conta_nome'], 'Nubank')
        self.assertEqual(resp.data['categoria_nome'], 'Mercado')
        self.assertEqual(resp.data['saldo_atual_conta'], '874.50')

        self.nubank.refresh_from_db()
        self.assertEqual(self.nubank.saldo_atual, Decimal('874.50'))

    def test_nao_lanca_transacao_em_conta_ou_categoria_de_outro_usuario(self):
        self._autenticar(self.token_beto)

        resp = self.api.post(
            reverse('api_transacoes'),
            {
                'conta': self.nubank.pk,
                'categoria': self.mercado.pk,
                'valor': '50.00',
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 400)
        self.nubank.refresh_from_db()
        self.assertEqual(self.nubank.saldo_atual, Decimal('1000.00'))

    def test_filtrar_e_excluir_transacao_com_estorno(self):
        self._autenticar(self.token_ana)

        r1 = self.api.post(
            reverse('api_transacoes'),
            {'conta': self.nubank.pk, 'categoria': self.mercado.pk, 'valor': '100.00'},
            format='json',
        )
        self.api.post(
            reverse('api_transacoes'),
            {'conta': self.nubank.pk, 'categoria': self.salario.pk, 'valor': '500.00'},
            format='json',
        )

        # Filtro por natureza
        lista_despesas = self.api.get(reverse('api_transacoes'), {'natureza': 'despesa'})
        self.assertEqual(len(lista_despesas.data), 1)

        # Beto não consegue deletar transação da Ana
        self._autenticar(self.token_beto)
        resp_beto = self.api.delete(reverse('api_transacao_detalhe', args=[r1.data['id']]))
        self.assertEqual(resp_beto.status_code, 404)

        # Ana deleta a despesa de R$ 100 -> saldo volta de 1400 para 1500
        self._autenticar(self.token_ana)
        resp_del = self.api.delete(reverse('api_transacao_detalhe', args=[r1.data['id']]))
        self.assertEqual(resp_del.status_code, 204)
        self.nubank.refresh_from_db()
        self.assertEqual(self.nubank.saldo_atual, Decimal('1500.00'))
        self.assertEqual(Transacao.objects.filter(usuario=self.ana).count(), 1)

    @patch('investimentos.cotacoes.atualizar_cotacoes_usuario')
    def test_patrimonio_e_carteira_somente_leitura(self, mock_cotacoes):
        mock_cotacoes.return_value = {
            'atualizados': [], 'falhas': [], 'teve_falha': False, 'consultou_api': False,
        }
        petr4, _ = Ativo.objects.get_or_create(
            ticker='PETR4',
            defaults={'nome': 'Petrobras PN', 'classe': ClasseAtivo.ACAO},
        )
        petr4.ultimo_preco = Decimal('40.0000')
        petr4.save(update_fields=['ultimo_preco'])
        inv_services.registrar_ordem(OrdemInvestimento(
            usuario=self.ana, ativo=petr4, conta=self.nubank,
            tipo=TipoOrdem.COMPRA, quantidade=Decimal('10'), preco_unitario=Decimal('30'),
        ))

        self._autenticar(self.token_ana)

        # Patrimônio: caixa 700 + investido 400 = 1100
        resp_pat = self.api.get(reverse('api_patrimonio'))
        self.assertEqual(resp_pat.status_code, 200)
        self.assertEqual(resp_pat.data['total_caixa'], '700.00')
        self.assertEqual(resp_pat.data['total_investido'], '400.00')
        self.assertEqual(resp_pat.data['patrimonio_liquido'], '1100.00')

        # Carteira somente leitura
        resp_cart = self.api.get(reverse('api_carteira'))
        self.assertEqual(resp_cart.status_code, 200)
        self.assertEqual(resp_cart.data['total_investido'], '400.00')
        self.assertEqual(resp_cart.data['posicoes'][0]['ticker'], 'PETR4')

        # Não aceita escrita em carteira pela API
        resp_post = self.api.post(reverse('api_carteira'), {}, format='json')
        self.assertEqual(resp_post.status_code, 405)

    def test_swagger_e_schema_abrem_sem_login(self):
        resp_schema = self.api.get(reverse('api_schema'))
        self.assertEqual(resp_schema.status_code, 200)
        self.assertContains(resp_schema, '/api/transacoes/')
        self.assertContains(resp_schema, '/api/patrimonio/')

        resp_docs = self.api.get(reverse('api_docs'))
        self.assertEqual(resp_docs.status_code, 200)

        resp_redoc = self.api.get(reverse('api_redoc'))
        self.assertEqual(resp_redoc.status_code, 200)
