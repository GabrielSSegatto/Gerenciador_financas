from datetime import timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
import requests

from caixa.models import ContaBancaria

from . import cotacoes, services
from .models import Ativo, ClasseAtivo, OrdemInvestimento, TipoOrdem

SENHA = 'Senha#Forte123'


class CatalogoInicialTest(TestCase):  # garante que a data migration 0003 já vem populada
    def test_catalogo_inicial_tem_acoes_fiis_cripto_e_renda_fixa(self):
        self.assertGreaterEqual(Ativo.objects.count(), 20)
        for ticker in ['PETR4', 'VALE3', 'ITUB4', 'MXRF11', 'BTC', 'ETH', 'SOL', 'TESOURO-SELIC']:
            self.assertTrue(Ativo.objects.filter(ticker=ticker).exists(), ticker)


class AtivoModelTest(TestCase):  # regras do UC06 no model
    def setUp(self):
        Ativo.objects.all().delete()
    def test_ticker_e_padronizado_e_unico(self):
        a = Ativo(nome='Petrobras', ticker=' petr4 ', classe=ClasseAtivo.ACAO)
        a.full_clean()
        a.save()
        self.assertEqual(a.ticker, 'PETR4')

        repetido = Ativo(nome='Outra', ticker='petr4', classe=ClasseAtivo.ACAO)
        with self.assertRaises(ValidationError) as erro:
            repetido.full_clean()
        self.assertIn('Este ticker já está cadastrado.', str(erro.exception))

    def test_renda_fixa_exige_indexador_e_taxa(self):
        sem = Ativo(nome='CDB X', ticker='CDBX', classe=ClasseAtivo.RENDA_FIXA)
        with self.assertRaises(ValidationError):
            sem.full_clean()
        com = Ativo(nome='CDB X', ticker='CDBX', classe=ClasseAtivo.RENDA_FIXA,
                    indexador='cdi', taxa_rendimento=Decimal('110'))
        com.full_clean()

    def test_outras_classes_ignoram_indexador_e_taxa(self):
        a = Ativo(nome='Bitcoin', ticker='btc', classe=ClasseAtivo.CRIPTO,
                  indexador='cdi', taxa_rendimento=Decimal('5'))
        a.full_clean()
        self.assertEqual(a.indexador, '')
        self.assertIsNone(a.taxa_rendimento)


class AtivoViewsTest(TestCase):  # telas do UC06 (só o administrador cadastra)
    def setUp(self):
        Ativo.objects.all().delete()
        User.objects.create_user('adm', 'adm@x.com', SENHA, is_staff=True)
        User.objects.create_user('ana', 'ana@x.com', SENHA)  # usuária comum
        self.client.login(username='adm', password=SENHA)

    def dados(self, **extra):
        dados = {'nome': 'Petrobras PN', 'ticker': 'petr4', 'classe': 'acao',
                 'indexador': '', 'taxa_rendimento': ''}
        dados.update(extra)
        return dados

    def test_sem_login_vai_para_o_login(self):
        self.client.logout()
        for nome in ['listar_ativos', 'cadastrar_ativo']:
            resposta = self.client.get(reverse(nome))
            self.assertEqual(resposta.status_code, 302, nome)
            self.assertIn('/login/', resposta['Location'], nome)

    def test_paginas_abrem_para_o_admin(self):
        for nome in ['listar_ativos', 'cadastrar_ativo']:
            self.assertEqual(self.client.get(reverse(nome)).status_code, 200, nome)

    def test_usuario_comum_nao_cadastra_ativo(self):
        self.client.logout()
        self.client.login(username='ana', password=SENHA)
        resposta = self.client.get(reverse('cadastrar_ativo'))
        self.assertRedirects(resposta, reverse('listar_ativos'))
        self.client.post(reverse('cadastrar_ativo'), self.dados())
        self.assertEqual(Ativo.objects.count(), 0)

    def test_botao_novo_ativo_so_aparece_para_admin(self):
        self.assertContains(self.client.get(reverse('listar_ativos')), 'Novo ativo')
        self.client.logout()
        self.client.login(username='ana', password=SENHA)
        resposta = self.client.get(reverse('listar_ativos'))
        self.assertNotContains(resposta, 'Novo ativo')
        self.assertContains(resposta, 'Peça a um administrador')

    def test_admin_cadastra_ativo_com_ticker_em_maiusculas(self):
        resposta = self.client.post(reverse('cadastrar_ativo'), self.dados())
        self.assertRedirects(resposta, reverse('listar_ativos'))
        self.assertTrue(Ativo.objects.filter(ticker='PETR4').exists())

    def test_ticker_repetido_e_recusado(self):
        self.client.post(reverse('cadastrar_ativo'), self.dados())
        resposta = self.client.post(reverse('cadastrar_ativo'), self.dados(nome='Outro', ticker='PETR4'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Este ticker já está cadastrado.')
        self.assertEqual(Ativo.objects.count(), 1)

    def test_renda_fixa_sem_indexador_e_recusada(self):
        resposta = self.client.post(reverse('cadastrar_ativo'),
                                    self.dados(nome='CDB X', ticker='CDBX', classe='renda_fixa'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Renda fixa precisa de indexador e taxa de rendimento.')
        self.assertEqual(Ativo.objects.count(), 0)

    def test_renda_fixa_completa_e_salva(self):
        self.client.post(reverse('cadastrar_ativo'),
                         self.dados(nome='CDB X', ticker='CDBX', classe='renda_fixa',
                                    indexador='cdi', taxa_rendimento='110'))
        ativo = Ativo.objects.get(ticker='CDBX')
        self.assertEqual(ativo.indexador, 'cdi')
        self.assertEqual(ativo.taxa_rendimento, Decimal('110'))

    def test_catalogo_e_visto_por_usuario_comum(self):
        self.client.post(reverse('cadastrar_ativo'), self.dados())
        self.client.logout()
        self.client.login(username='ana', password=SENHA)
        self.assertContains(self.client.get(reverse('listar_ativos')), 'PETR4')


class OrdemECarteiraTest(TestCase):  # UC07
    def setUp(self):
        Ativo.objects.all().delete()
        self.ana = User.objects.create_user('ana', 'ana@x.com', SENHA)
        self.beto = User.objects.create_user('beto', 'beto@x.com', SENHA)
        self.client.login(username='ana', password=SENHA)

        self.corretora = ContaBancaria.objects.create(
            usuario=self.ana, nome='Clear', tipo='corretora', saldo_atual=Decimal('5000.00'),
        )
        self.petr4 = Ativo.objects.create(
            nome='Petrobras PN', ticker='PETR4', classe=ClasseAtivo.ACAO,
        )
        self.btc = Ativo.objects.create(
            nome='Bitcoin', ticker='BTC', classe=ClasseAtivo.CRIPTO,
        )

    def dados_ordem(self, **extra):
        dados = {
            'ativo': self.petr4.pk,
            'conta': self.corretora.pk,
            'tipo': TipoOrdem.COMPRA,
            'quantidade': '10',
            'preco_unitario': '35.00',
            'data': '2026-12-10T10:00',
        }
        dados.update(extra)
        return dados

    def saldo(self, conta):
        conta.refresh_from_db()
        return conta.saldo_atual

    def test_telas_exigem_login(self):
        self.client.logout()
        for nome in ['carteira', 'listar_ordens', 'cadastrar_ordem']:
            resposta = self.client.get(reverse(nome))
            self.assertEqual(resposta.status_code, 302, nome)
            self.assertIn('/login/', resposta['Location'], nome)

    def test_compra_debita_conta_e_grava_ordem(self):
        resposta = self.client.post(reverse('cadastrar_ordem'), self.dados_ordem())
        self.assertRedirects(resposta, reverse('carteira'))
        self.assertEqual(OrdemInvestimento.objects.count(), 1)
        self.assertEqual(self.saldo(self.corretora), Decimal('4650.00'))

    def test_compra_cripto_com_fracoes_precisas(self):
        self.client.post(
            reverse('cadastrar_ordem'),
            self.dados_ordem(ativo=self.btc.pk, quantidade='0.00500000', preco_unitario='350000.00'),
        )
        self.assertEqual(self.saldo(self.corretora), Decimal('3250.00'))
        self.assertEqual(services.quantidade_em_custodia(self.ana, self.btc), Decimal('0.005'))

    def test_venda_com_custodia_credita_conta(self):
        self.client.post(reverse('cadastrar_ordem'), self.dados_ordem(quantidade='10', preco_unitario='35'))
        self.client.post(
            reverse('cadastrar_ordem'),
            self.dados_ordem(tipo=TipoOrdem.VENDA, quantidade='4', preco_unitario='40', data='2026-12-10T11:00'),
        )
        # 5000 - 350 + 160 = 4810
        self.assertEqual(self.saldo(self.corretora), Decimal('4810.00'))
        self.assertEqual(services.quantidade_em_custodia(self.ana, self.petr4), Decimal('6'))

    def test_venda_acima_da_custodia_e_bloqueada_com_maximo_disponivel(self):
        self.client.post(reverse('cadastrar_ordem'), self.dados_ordem(quantidade='5', preco_unitario='30'))
        resposta = self.client.post(
            reverse('cadastrar_ordem'),
            self.dados_ordem(tipo=TipoOrdem.VENDA, quantidade='8', preco_unitario='40'),
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Máximo disponível para venda: 5')
        self.assertEqual(OrdemInvestimento.objects.filter(tipo=TipoOrdem.VENDA).count(), 0)
        self.assertEqual(self.saldo(self.corretora), Decimal('4850.00'))

    def test_excluir_compra_estorna_saldo(self):
        self.client.post(reverse('cadastrar_ordem'), self.dados_ordem(quantidade='10', preco_unitario='30'))
        ordem = OrdemInvestimento.objects.get()
        self.client.post(reverse('excluir_ordem', args=[ordem.pk]))
        self.assertFalse(OrdemInvestimento.objects.exists())
        self.assertEqual(self.saldo(self.corretora), Decimal('5000.00'))

    def test_nao_exclui_compra_se_ja_vendeu_o_ativo(self):
        self.client.post(reverse('cadastrar_ordem'), self.dados_ordem(quantidade='10', preco_unitario='30'))
        compra = OrdemInvestimento.objects.get()
        self.client.post(
            reverse('cadastrar_ordem'),
            self.dados_ordem(tipo=TipoOrdem.VENDA, quantidade='4', preco_unitario='40', data='2026-12-10T11:00'),
        )
        resposta = self.client.post(reverse('excluir_ordem', args=[compra.pk]), follow=True)
        self.assertContains(resposta, 'já foi vendida')
        self.assertTrue(OrdemInvestimento.objects.filter(pk=compra.pk).exists())

    def test_conta_com_ordem_nao_pode_ser_excluida(self):
        self.client.post(reverse('cadastrar_ordem'), self.dados_ordem())
        resposta = self.client.post(reverse('excluir_conta', args=[self.corretora.pk]), follow=True)
        self.assertTrue(ContaBancaria.objects.filter(pk=self.corretora.pk).exists())
        self.assertContains(resposta, 'tem transações ou ordens')

    def test_carteira_usa_preco_medio_e_depois_ultimo_preco(self):
        # 10 a R$ 30 + 10 a R$ 40 => 20 ações, preço médio R$ 35, custo R$ 700
        self.client.post(reverse('cadastrar_ordem'), self.dados_ordem(quantidade='10', preco_unitario='30'))
        self.client.post(
            reverse('cadastrar_ordem'),
            self.dados_ordem(quantidade='10', preco_unitario='40', data='2026-12-10T11:00'),
        )

        resumo_sem_api = services.calcular_carteira(self.ana)
        self.assertTrue(resumo_sem_api['tem_cotacao_offline'])
        self.assertEqual(resumo_sem_api['total_investido'], Decimal('700.00'))
        self.assertEqual(resumo_sem_api['posicoes'][0]['preco_medio'], Decimal('35.0000'))

        # Quando a cotação for gravada (UC09/UC10), passa a refletir o valor de mercado
        self.petr4.ultimo_preco = Decimal('42.0000')
        self.petr4.save(update_fields=['ultimo_preco'])

        resumo_com_cotacao = services.calcular_carteira(self.ana)
        self.assertFalse(resumo_com_cotacao['tem_cotacao_offline'])
        self.assertEqual(resumo_com_cotacao['total_investido'], Decimal('840.00'))
        self.assertEqual(resumo_com_cotacao['resultado_total'], Decimal('140.00'))

    def test_isolamento_entre_usuarios(self):
        self.client.post(reverse('cadastrar_ordem'), self.dados_ordem())
        ordem = OrdemInvestimento.objects.get()

        self.client.logout()
        self.client.login(username='beto', password=SENHA)

        self.assertNotContains(self.client.get(reverse('carteira')), 'PETR4')
        self.assertNotContains(self.client.get(reverse('listar_ordens')), 'PETR4')
        self.assertEqual(self.client.get(reverse('excluir_ordem', args=[ordem.pk])).status_code, 404)
        # Beto não consegue lançar ordem na conta da Ana
        self.client.post(reverse('cadastrar_ordem'), self.dados_ordem())
        self.assertEqual(OrdemInvestimento.objects.filter(usuario=self.beto).count(), 0)


class CotacoesTest(TestCase):  # UC09 (Brapi) e UC10 (CoinGecko)
    def setUp(self):
        Ativo.objects.all().delete()
        self.ana = User.objects.create_user('ana', 'ana@x.com', SENHA)
        self.client.login(username='ana', password=SENHA)
        self.corretora = ContaBancaria.objects.create(
            usuario=self.ana, nome='Clear', tipo='corretora', saldo_atual=Decimal('10000.00'),
        )
        self.petr4 = Ativo.objects.create(
            nome='Petrobras PN', ticker='PETR4', classe=ClasseAtivo.ACAO,
        )
        self.btc = Ativo.objects.create(
            nome='Bitcoin', ticker='BTC', classe=ClasseAtivo.CRIPTO,
        )

    def _mock_response(self, payload, status_code=200):
        resp = MagicMock()
        resp.status_code = status_code
        resp.json.return_value = payload
        if status_code >= 400:
            resp.raise_for_status.side_effect = requests.HTTPError(f'HTTP {status_code}')
        else:
            resp.raise_for_status.return_value = None
        return resp

    @patch('investimentos.cotacoes.requests.get')
    def test_nao_chama_api_quando_usuario_nao_tem_custodia(self, mock_get):
        status = cotacoes.atualizar_cotacoes_usuario(self.ana)
        self.assertFalse(status['consultou_api'])
        self.assertFalse(status['teve_falha'])
        mock_get.assert_not_called()

    @patch('investimentos.cotacoes.requests.get')
    def test_brapi_e_coingecko_atualizam_em_paralelo(self, mock_get):
        services.registrar_ordem(OrdemInvestimento(
            usuario=self.ana, ativo=self.petr4, conta=self.corretora,
            tipo=TipoOrdem.COMPRA, quantidade=Decimal('10'), preco_unitario=Decimal('30'),
        ))
        services.registrar_ordem(OrdemInvestimento(
            usuario=self.ana, ativo=self.btc, conta=self.corretora,
            tipo=TipoOrdem.COMPRA, quantidade=Decimal('0.01'), preco_unitario=Decimal('300000'),
        ))

        def fake_get(url, params=None, timeout=None):
            if 'brapi.dev' in url:
                return self._mock_response({'results': [{'regularMarketPrice': 41.25}]})
            return self._mock_response({'bitcoin': {'brl': 450000.5}})

        mock_get.side_effect = fake_get

        status = cotacoes.atualizar_cotacoes_usuario(self.ana)
        self.assertTrue(status['consultou_api'])
        self.assertFalse(status['teve_falha'])
        self.assertCountEqual(status['atualizados'], ['PETR4', 'BTC'])

        self.petr4.refresh_from_db()
        self.btc.refresh_from_db()
        self.assertEqual(self.petr4.ultimo_preco, Decimal('41.2500'))
        self.assertEqual(self.btc.ultimo_preco, Decimal('450000.5000'))
        self.assertIsNotNone(self.petr4.ultimo_preco_em)

    @patch('investimentos.cotacoes.requests.get')
    def test_cache_evita_chamada_repetida_e_forcar_ignora_cache(self, mock_get):
        services.registrar_ordem(OrdemInvestimento(
            usuario=self.ana, ativo=self.petr4, conta=self.corretora,
            tipo=TipoOrdem.COMPRA, quantidade=Decimal('5'), preco_unitario=Decimal('30'),
        ))
        mock_get.return_value = self._mock_response({'results': [{'regularMarketPrice': 38.0}]})

        cotacoes.atualizar_cotacoes_usuario(self.ana)
        self.assertEqual(mock_get.call_count, 1)

        # Segunda chamada dentro do TTL usa cache (não chama requests.get)
        status_cache = cotacoes.atualizar_cotacoes_usuario(self.ana)
        self.assertFalse(status_cache['consultou_api'])
        self.assertEqual(mock_get.call_count, 1)

        # Com forcar=True consulta novamente
        status_forcado = cotacoes.atualizar_cotacoes_usuario(self.ana, forcar=True)
        self.assertTrue(status_forcado['consultou_api'])
        self.assertEqual(mock_get.call_count, 2)

    @patch('investimentos.cotacoes.requests.get')
    def test_fallback_mantem_ultimo_preco_e_exibe_aviso_quando_api_cai(self, mock_get):
        self.petr4.ultimo_preco = Decimal('36.5000')
        self.petr4.ultimo_preco_em = timezone.now() - timedelta(hours=2)
        self.petr4.save(update_fields=['ultimo_preco', 'ultimo_preco_em'])

        services.registrar_ordem(OrdemInvestimento(
            usuario=self.ana, ativo=self.petr4, conta=self.corretora,
            tipo=TipoOrdem.COMPRA, quantidade=Decimal('10'), preco_unitario=Decimal('30'),
        ))
        mock_get.side_effect = requests.Timeout('tempo esgotado')

        resposta = self.client.get(reverse('carteira'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Cotações de mercado desatualizadas')
        self.petr4.refresh_from_db()
        self.assertEqual(self.petr4.ultimo_preco, Decimal('36.5000'))

    @patch('investimentos.cotacoes.requests.get')
    def test_post_atualizar_cotacoes_redireciona_para_carteira(self, mock_get):
        services.registrar_ordem(OrdemInvestimento(
            usuario=self.ana, ativo=self.btc, conta=self.corretora,
            tipo=TipoOrdem.COMPRA, quantidade=Decimal('0.01'), preco_unitario=Decimal('300000'),
        ))
        mock_get.return_value = self._mock_response({'bitcoin': {'brl': 420000}})

        resposta = self.client.post(reverse('atualizar_cotacoes'), follow=True)
        self.assertRedirects(resposta, reverse('carteira'))
        self.assertContains(resposta, 'Cotações atualizadas com sucesso')
        self.btc.refresh_from_db()
        self.assertEqual(self.btc.ultimo_preco, Decimal('420000.0000'))

