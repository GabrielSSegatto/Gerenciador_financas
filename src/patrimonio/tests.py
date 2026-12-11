from datetime import date
from decimal import Decimal
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from caixa.models import ContaBancaria
from investimentos import services as inv_services
from investimentos.models import Ativo, ClasseAtivo, OrdemInvestimento, TipoOrdem

from . import services
from .models import HistoricoPatrimonial

SENHA = 'Senha#Forte123'


class PatrimonioTest(TestCase):  # UC08
    def setUp(self):
        Ativo.objects.all().delete()
        self.ana = User.objects.create_user('ana', 'ana@x.com', SENHA)
        self.beto = User.objects.create_user('beto', 'beto@x.com', SENHA)
        self.client.login(username='ana', password=SENHA)

        self.corrente = ContaBancaria.objects.create(
            usuario=self.ana, nome='Nubank', tipo='corrente', saldo_atual=Decimal('2000.00'),
        )
        self.corretora = ContaBancaria.objects.create(
            usuario=self.ana, nome='Clear', tipo='corretora', saldo_atual=Decimal('1000.00'),
        )
        self.petr4 = Ativo.objects.create(
            nome='Petrobras PN', ticker='PETR4', classe=ClasseAtivo.ACAO,
        )
        self.btc = Ativo.objects.create(
            nome='Bitcoin', ticker='BTC', classe=ClasseAtivo.CRIPTO,
            ultimo_preco=Decimal('400000.0000'),
        )

    def test_sem_login_vai_para_o_login(self):
        self.client.logout()
        for nome in ['dashboard', 'historico_patrimonial']:
            resposta = self.client.get(reverse(nome))
            self.assertEqual(resposta.status_code, 302, nome)
            self.assertIn('/login/', resposta['Location'], nome)

    def test_home_redireciona_para_dashboard(self):
        resposta = self.client.get(reverse('home'))
        self.assertRedirects(resposta, reverse('dashboard'))

    def test_consolidar_patrimonio_com_fallback_e_cotacao(self):
        # Compra 10 PETR4 a R$ 30,00 (= R$ 300,00, sem ultimo_preco -> usa preço médio)
        inv_services.registrar_ordem(OrdemInvestimento(
            usuario=self.ana, ativo=self.petr4, conta=self.corretora,
            tipo=TipoOrdem.COMPRA, quantidade=Decimal('10'), preco_unitario=Decimal('30'),
        ))
        # Compra 0.001 BTC a R$ 300.000 (= R$ 300,00; ultimo_preco = 400.000 -> vale R$ 400,00)
        inv_services.registrar_ordem(OrdemInvestimento(
            usuario=self.ana, ativo=self.btc, conta=self.corretora,
            tipo=TipoOrdem.COMPRA, quantidade=Decimal('0.001'), preco_unitario=Decimal('300000'),
        ))

        resumo = services.consolidar_patrimonio(self.ana)
        # Caixa: 2000 + (1000 - 300 - 300) = 2400.00
        self.assertEqual(resumo['total_caixa'], Decimal('2400.00'))
        # Investido: 300 (PETR4 preço médio) + 400 (BTC cotação) = 700.00
        self.assertEqual(resumo['total_investido'], Decimal('700.00'))
        self.assertEqual(resumo['patrimonio_liquido'], Decimal('3100.00'))
        self.assertTrue(resumo['tem_cotacao_offline'])

    def test_dashboard_cria_e_atualiza_snapshot_sem_duplicar_no_dia(self):
        resposta = self.client.get(reverse('dashboard'))
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(HistoricoPatrimonial.objects.filter(usuario=self.ana).count(), 1)
        snap = HistoricoPatrimonial.objects.get(usuario=self.ana, data=timezone.localdate())
        self.assertEqual(snap.total_caixa, Decimal('3000.00'))
        self.assertEqual(snap.total_investido, Decimal('0.00'))

        # Altera saldo e acessa o dashboard de novo no mesmo dia -> atualiza sem duplicar
        self.corrente.saldo_atual = Decimal('2500.00')
        self.corrente.save(update_fields=['saldo_atual'])
        self.client.get(reverse('dashboard'))

        self.assertEqual(HistoricoPatrimonial.objects.filter(usuario=self.ana).count(), 1)
        snap.refresh_from_db()
        self.assertEqual(snap.total_caixa, Decimal('3500.00'))

    def test_comando_gerar_snapshot_para_todos_usuarios(self):
        ContaBancaria.objects.create(
            usuario=self.beto, nome='Inter', tipo='corrente', saldo_atual=Decimal('500.00'),
        )
        saida = StringIO()
        call_command('gerar_snapshot', data='2026-12-09', sem_cotacoes=True, stdout=saida)

        self.assertIn('2 snapshot(s)', saida.getvalue())
        snap_ana = HistoricoPatrimonial.objects.get(usuario=self.ana, data=date(2026, 12, 9))
        snap_beto = HistoricoPatrimonial.objects.get(usuario=self.beto, data=date(2026, 12, 9))
        self.assertEqual(snap_ana.total_caixa, Decimal('3000.00'))
        self.assertEqual(snap_beto.total_caixa, Decimal('500.00'))

    def test_registrar_snapshot_manual_por_post(self):
        resposta = self.client.post(reverse('registrar_snapshot'))
        self.assertRedirects(resposta, reverse('historico_patrimonial'))
        self.assertEqual(HistoricoPatrimonial.objects.filter(usuario=self.ana).count(), 1)

    def test_isolamento_entre_usuarios(self):
        HistoricoPatrimonial.objects.create(
            usuario=self.ana, data=date(2026, 12, 1),
            total_caixa=Decimal('9876.54'), total_investido=Decimal('1000.00'),
        )
        self.client.logout()
        self.client.login(username='beto', password=SENHA)

        resposta_dash = self.client.get(reverse('dashboard'))
        self.assertNotContains(resposta_dash, '9876')
        resposta_hist = self.client.get(reverse('historico_patrimonial'))
        self.assertNotContains(resposta_hist, '9876')


class PopularBancoCommandTest(TestCase):
    def test_popular_banco_cria_tres_usuarios_com_seis_meses_de_historico(self):
        saida = StringIO()
        call_command('popular_banco', stdout=saida)

        self.assertIn('Banco populado com sucesso', saida.getvalue())
        admin = User.objects.get(username='admin')
        lucas = User.objects.get(username='lucas')
        carla = User.objects.get(username='carla')

        self.assertTrue(admin.is_staff)
        self.assertFalse(lucas.is_staff)
        self.assertFalse(carla.is_staff)

        # 6 meses de snapshots para lucas e carla
        self.assertEqual(HistoricoPatrimonial.objects.filter(usuario=lucas).count(), 6)
        self.assertEqual(HistoricoPatrimonial.objects.filter(usuario=carla).count(), 6)

        # Lucas (investidor) tem patrimônio bem maior que Carla (finanças apertadas)
        resumo_lucas = services.consolidar_patrimonio(lucas)
        resumo_carla = services.consolidar_patrimonio(carla)
        self.assertGreater(resumo_lucas['total_investido'], Decimal('15000.00'))
        self.assertGreater(resumo_lucas['patrimonio_liquido'], resumo_carla['patrimonio_liquido'])
        self.assertGreater(resumo_carla['patrimonio_liquido'], Decimal('0.00'))

        # Rodar novamente com --recriar funciona sem erro
        saida2 = StringIO()
        call_command('popular_banco', recriar=True, stdout=saida2)
        self.assertIn('Banco populado com sucesso', saida2.getvalue())
