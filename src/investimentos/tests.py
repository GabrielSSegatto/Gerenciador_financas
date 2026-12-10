from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from .models import Ativo, ClasseAtivo

SENHA = 'Senha#Forte123'


class AtivoModelTest(TestCase):  # regras do UC06 no model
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