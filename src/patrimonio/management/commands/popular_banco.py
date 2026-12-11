from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from rest_framework.authtoken.models import Token

from caixa import services as caixa_services
from caixa.models import Categoria, ContaBancaria, Transacao
from investimentos import services as inv_services
from investimentos.models import Ativo, OrdemInvestimento, TipoOrdem
from patrimonio import services as pat_services

User = get_user_model()

USUARIOS_DEMO = ('admin', 'lucas', 'carla')


def _inicio_do_mes(base: date, deslocamento_meses: int) -> date:
    """Retorna o dia 1 do mês deslocado (ex.: -5 = cinco meses atrás)."""
    total_meses = base.year * 12 + (base.month - 1) + deslocamento_meses
    ano = total_meses // 12
    mes = (total_meses % 12) + 1
    return date(ano, mes, 1)


def _data_no_mes(mes_ref: date, dia: int, hora: int = 10, minuto: int = 0):
    """Cria um datetime timezone-aware em `mes_ref`, limitado até hoje."""
    hoje = timezone.localdate()
    dia_seguro = min(dia, 28)
    d = date(mes_ref.year, mes_ref.month, dia_seguro)
    if d > hoje:
        d = hoje
    return timezone.make_aware(datetime.combine(d, time(hora, minuto)))


def _fim_do_mes_ou_hoje(mes_ref: date) -> date:
    hoje = timezone.localdate()
    proximo = _inicio_do_mes(mes_ref, 1)
    ultimo = proximo - timedelta(days=1)
    return min(ultimo, hoje)


class Command(BaseCommand):
    help = (
        'Popula o banco com 3 usuários de demonstração (admin, lucas investidor e '
        'carla com finanças apertadas) simulando 6 meses de histórico.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--recriar',
            action='store_true',
            help='Remove e recria apenas os 3 usuários de demonstração (admin, lucas, carla).',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        ativos = {a.ticker: a for a in Ativo.objects.all()}
        tickers_necessarios = [
            'PETR4', 'VALE3', 'ITUB4', 'WEGE3', 'MXRF11', 'HGLG11',
            'BTC', 'ETH', 'SOL', 'TESOURO-SELIC', 'CDB-100CDI', 'CDB-110CDI',
        ]
        faltando = [t for t in tickers_necessarios if t not in ativos]
        if faltando:
            raise CommandError(
                f'Catálogo inicial de ativos incompleto ({", ".join(faltando)}). '
                'Rode "python manage.py migrate" antes de executar este comando.'
            )

        existentes = list(User.objects.filter(username__in=USUARIOS_DEMO))
        if existentes:
            if not options['recriar']:
                nomes = ', '.join(u.username for u in existentes)
                self.stdout.write(
                    self.style.WARNING(
                        f'Usuários de demonstração já existem ({nomes}). '
                        'Use --recriar para apagar e gerar novamente.'
                    )
                )
                return
            for u in existentes:
                # Limpa ordens e transações antes de apagar o usuário (contas usam PROTECT)
                OrdemInvestimento.objects.filter(usuario=u).delete()
                Transacao.objects.filter(usuario=u).delete()
                u.delete()

        hoje = timezone.localdate()
        meses = [_inicio_do_mes(hoje, offset) for offset in range(-5, 1)]

        admin_user = self._criar_admin()
        lucas_user = self._criar_lucas_investidor(meses, ativos)
        carla_user = self._criar_carla_apertada(meses, ativos)

        tokens = {
            u.username: Token.objects.get_or_create(user=u)[0].key
            for u in (admin_user, lucas_user, carla_user)
        }

        self.stdout.write(self.style.SUCCESS('Banco populado com sucesso (6 meses de histórico)!'))
        self.stdout.write('')
        self.stdout.write('Usuários criados:')
        self.stdout.write(f'  - admin  (Administrador)        | senha: admin123     | token: {tokens["admin"]}')
        self.stdout.write(f'  - lucas  (Perfil investidor)    | senha: moneyflow123 | token: {tokens["lucas"]}')
        self.stdout.write(f'  - carla  (Finanças apertadas)   | senha: moneyflow123 | token: {tokens["carla"]}')

    def _criar_admin(self):
        admin = User.objects.create_superuser(
            username='admin',
            email='admin@moneyflow.com',
            password='admin123',
        )
        ContaBancaria.objects.create(
            usuario=admin,
            nome='Conta Principal',
            tipo=ContaBancaria.Tipo.CORRENTE,
            saldo_atual=Decimal('1500.00'),
        )
        Categoria.objects.create(usuario=admin, nome='Salário', natureza=Categoria.Natureza.RECEITA)
        Categoria.objects.create(usuario=admin, nome='Despesas Gerais', natureza=Categoria.Natureza.DESPESA)
        pat_services.gerar_snapshot(admin)
        return admin

    def _criar_lucas_investidor(self, meses, ativos):
        lucas = User.objects.create_user(
            username='lucas',
            email='lucas@moneyflow.com',
            password='moneyflow123',
        )

        nubank = ContaBancaria.objects.create(
            usuario=lucas, nome='Nubank', tipo=ContaBancaria.Tipo.CORRENTE, saldo_atual=Decimal('3200.00'),
        )
        xp = ContaBancaria.objects.create(
            usuario=lucas, nome='XP Investimentos', tipo=ContaBancaria.Tipo.CORRETORA, saldo_atual=Decimal('4500.00'),
        )
        reserva = ContaBancaria.objects.create(
            usuario=lucas, nome='Reserva de Emergência', tipo=ContaBancaria.Tipo.POUPANCA, saldo_atual=Decimal('10000.00'),
        )

        cat_salario = Categoria.objects.create(usuario=lucas, nome='Salário', natureza=Categoria.Natureza.RECEITA)
        cat_dividendos = Categoria.objects.create(usuario=lucas, nome='Dividendos', natureza=Categoria.Natureza.RECEITA)
        cat_freelance = Categoria.objects.create(usuario=lucas, nome='Freelance', natureza=Categoria.Natureza.RECEITA)

        cat_aluguel = Categoria.objects.create(usuario=lucas, nome='Moradia', natureza=Categoria.Natureza.DESPESA)
        cat_alimentacao = Categoria.objects.create(usuario=lucas, nome='Alimentação', natureza=Categoria.Natureza.DESPESA)
        cat_transporte = Categoria.objects.create(usuario=lucas, nome='Transporte', natureza=Categoria.Natureza.DESPESA)
        cat_lazer = Categoria.objects.create(usuario=lucas, nome='Lazer', natureza=Categoria.Natureza.DESPESA)
        cat_assinaturas = Categoria.objects.create(usuario=lucas, nome='Assinaturas', natureza=Categoria.Natureza.DESPESA)

        # Planejamento mensal realista ao longo de 6 meses
        despesas_mensais = [
            # (alimentacao, transporte, lazer, dividendos, freelance_extra, aporte_corretora)
            (Decimal('1150.00'), Decimal('380.00'), Decimal('420.00'), Decimal('85.00'), Decimal('0.00'), Decimal('2400.00')),
            (Decimal('1220.00'), Decimal('410.00'), Decimal('510.00'), Decimal('102.50'), Decimal('1400.00'), Decimal('3200.00')),
            (Decimal('1090.00'), Decimal('360.00'), Decimal('390.00'), Decimal('118.00'), Decimal('0.00'), Decimal('2600.00')),
            (Decimal('1280.00'), Decimal('430.00'), Decimal('580.00'), Decimal('134.80'), Decimal('0.00'), Decimal('2500.00')),
            (Decimal('1180.00'), Decimal('395.00'), Decimal('460.00'), Decimal('152.40'), Decimal('1800.00'), Decimal('3500.00')),
            (Decimal('1050.00'), Decimal('350.00'), Decimal('340.00'), Decimal('168.90'), Decimal('0.00'), Decimal('2200.00')),
        ]

        ordens_por_mes = [
            # Mês 1: base da carteira (ações + FII + renda fixa + BTC)
            [
                ('PETR4', TipoOrdem.COMPRA, Decimal('40'), Decimal('36.20'), 8),
                ('MXRF11', TipoOrdem.COMPRA, Decimal('120'), Decimal('10.15'), 10),
                ('TESOURO-SELIC', TipoOrdem.COMPRA, Decimal('1'), Decimal('1500.00'), 12),
                ('BTC', TipoOrdem.COMPRA, Decimal('0.00300000'), Decimal('365000.00'), 15),
            ],
            # Mês 2: diversificação com Vale, Itaú e ETH
            [
                ('VALE3', TipoOrdem.COMPRA, Decimal('25'), Decimal('60.40'), 9),
                ('ITUB4', TipoOrdem.COMPRA, Decimal('35'), Decimal('33.80'), 11),
                ('ETH', TipoOrdem.COMPRA, Decimal('0.06000000'), Decimal('17500.00'), 14),
            ],
            # Mês 3: mais FIIs e CDB
            [
                ('HGLG11', TipoOrdem.COMPRA, Decimal('8'), Decimal('161.50'), 8),
                ('CDB-110CDI', TipoOrdem.COMPRA, Decimal('1'), Decimal('1200.00'), 12),
                ('SOL', TipoOrdem.COMPRA, Decimal('0.80000000'), Decimal('820.00'), 18),
            ],
            # Mês 4: reforço em WEG, PETR4 e BTC
            [
                ('WEGE3', TipoOrdem.COMPRA, Decimal('20'), Decimal('49.50'), 9),
                ('PETR4', TipoOrdem.COMPRA, Decimal('20'), Decimal('37.80'), 14),
                ('BTC', TipoOrdem.COMPRA, Decimal('0.00200000'), Decimal('390000.00'), 19),
            ],
            # Mês 5: realiza parte de PETR4 com lucro e aporta em FII + Tesouro
            [
                ('PETR4', TipoOrdem.VENDA, Decimal('15'), Decimal('41.50'), 7),
                ('MXRF11', TipoOrdem.COMPRA, Decimal('150'), Decimal('10.05'), 11),
                ('TESOURO-SELIC', TipoOrdem.COMPRA, Decimal('1'), Decimal('2000.00'), 16),
            ],
            # Mês 6: último aporte recente
            [
                ('ITUB4', TipoOrdem.COMPRA, Decimal('25'), Decimal('35.40'), 4),
                ('ETH', TipoOrdem.COMPRA, Decimal('0.05000000'), Decimal('18900.00'), 6),
            ],
        ]

        for idx, mes_ref in enumerate(meses):
            alim, transp, lazer, div, freela, aporte_xp = despesas_mensais[idx]

            # Receitas do mês
            caixa_services.criar_transacao(Transacao(
                usuario=lucas, conta=nubank, categoria=cat_salario,
                valor=Decimal('7800.00'), descricao='Salário mensal',
                data=_data_no_mes(mes_ref, 5, 9, 0),
            ))
            caixa_services.criar_transacao(Transacao(
                usuario=lucas, conta=xp, categoria=cat_dividendos,
                valor=div, descricao='Proventos e dividendos da carteira',
                data=_data_no_mes(mes_ref, 15, 11, 0),
            ))
            if freela > Decimal('0.00'):
                caixa_services.criar_transacao(Transacao(
                    usuario=lucas, conta=nubank, categoria=cat_freelance,
                    valor=freela, descricao='Projeto freelance',
                    data=_data_no_mes(mes_ref, 20, 16, 0),
                ))

            # Despesas do mês
            caixa_services.criar_transacao(Transacao(
                usuario=lucas, conta=nubank, categoria=cat_aluguel,
                valor=Decimal('1950.00'), descricao='Aluguel e condomínio',
                data=_data_no_mes(mes_ref, 6, 10, 0),
            ))
            caixa_services.criar_transacao(Transacao(
                usuario=lucas, conta=nubank, categoria=cat_alimentacao,
                valor=alim, descricao='Supermercado e refeições',
                data=_data_no_mes(mes_ref, 12, 18, 30),
            ))
            caixa_services.criar_transacao(Transacao(
                usuario=lucas, conta=nubank, categoria=cat_transporte,
                valor=transp, descricao='Combustível e transporte',
                data=_data_no_mes(mes_ref, 16, 14, 0),
            ))
            caixa_services.criar_transacao(Transacao(
                usuario=lucas, conta=nubank, categoria=cat_lazer,
                valor=lazer, descricao='Restaurantes e lazer',
                data=_data_no_mes(mes_ref, 22, 20, 0),
            ))
            caixa_services.criar_transacao(Transacao(
                usuario=lucas, conta=nubank, categoria=cat_assinaturas,
                valor=Decimal('149.90'), descricao='Streaming, nuvem e academia',
                data=_data_no_mes(mes_ref, 10, 8, 0),
            ))

            # Transferência mensal (Nubank -> XP e Reserva) via débito/crédito atômico
            caixa_services.debitar_conta(nubank.pk, aporte_xp)
            caixa_services.creditar_conta(xp.pk, aporte_xp)
            caixa_services.debitar_conta(nubank.pk, Decimal('500.00'))
            caixa_services.creditar_conta(reserva.pk, Decimal('500.00'))

            # Ordens de investimento do mês
            for ticker, tipo, qtd, preco, dia in ordens_por_mes[idx]:
                inv_services.registrar_ordem(OrdemInvestimento(
                    usuario=lucas,
                    ativo=ativos[ticker],
                    conta=xp,
                    tipo=tipo,
                    quantidade=qtd,
                    preco_unitario=preco,
                    data=_data_no_mes(mes_ref, dia, 14, 30),
                ))

            # Snapshot patrimonial no fechamento de cada mês
            pat_services.gerar_snapshot(lucas, data=_fim_do_mes_ou_hoje(mes_ref))

        return lucas

    def _criar_carla_apertada(self, meses, ativos):
        carla = User.objects.create_user(
            username='carla',
            email='carla@moneyflow.com',
            password='moneyflow123',
        )

        inter = ContaBancaria.objects.create(
            usuario=carla, nome='Inter', tipo=ContaBancaria.Tipo.CORRENTE, saldo_atual=Decimal('520.00'),
        )
        carteira = ContaBancaria.objects.create(
            usuario=carla, nome='Carteira', tipo=ContaBancaria.Tipo.CARTEIRA, saldo_atual=Decimal('140.00'),
        )
        nuinvest = ContaBancaria.objects.create(
            usuario=carla, nome='NuInvest', tipo=ContaBancaria.Tipo.CORRETORA, saldo_atual=Decimal('320.00'),
        )

        cat_salario = Categoria.objects.create(usuario=carla, nome='Salário', natureza=Categoria.Natureza.RECEITA)
        cat_extra = Categoria.objects.create(usuario=carla, nome='Renda Extra', natureza=Categoria.Natureza.RECEITA)

        cat_aluguel = Categoria.objects.create(usuario=carla, nome='Aluguel', natureza=Categoria.Natureza.DESPESA)
        cat_mercado = Categoria.objects.create(usuario=carla, nome='Mercado', natureza=Categoria.Natureza.DESPESA)
        cat_delivery = Categoria.objects.create(usuario=carla, nome='Delivery', natureza=Categoria.Natureza.DESPESA)
        cat_transporte = Categoria.objects.create(usuario=carla, nome='Transporte', natureza=Categoria.Natureza.DESPESA)
        cat_cartao = Categoria.objects.create(usuario=carla, nome='Parcelas Cartão', natureza=Categoria.Natureza.DESPESA)
        cat_lazer = Categoria.objects.create(usuario=carla, nome='Lazer', natureza=Categoria.Natureza.DESPESA)

        # Vida financeira ruim pra média: sempre no limite, um mês no vermelho leve e depois estabiliza apertada
        cenarios = [
            # (mercado, delivery, transporte, cartao, lazer, extra)
            (Decimal('780.00'), Decimal('340.00'), Decimal('310.00'), Decimal('590.00'), Decimal('260.00'), Decimal('0.00')),
            (Decimal('820.00'), Decimal('410.00'), Decimal('320.00'), Decimal('680.00'), Decimal('310.00'), Decimal('300.00')),
            (Decimal('850.00'), Decimal('460.00'), Decimal('340.00'), Decimal('790.00'), Decimal('330.00'), Decimal('0.00')),
            (Decimal('760.00'), Decimal('290.00'), Decimal('300.00'), Decimal('620.00'), Decimal('180.00'), Decimal('450.00')),
            (Decimal('810.00'), Decimal('370.00'), Decimal('315.00'), Decimal('650.00'), Decimal('240.00'), Decimal('0.00')),
            (Decimal('740.00'), Decimal('260.00'), Decimal('290.00'), Decimal('540.00'), Decimal('190.00'), Decimal('250.00')),
        ]

        for idx, mes_ref in enumerate(meses):
            mercado, delivery, transp, cartao, lazer, extra = cenarios[idx]

            caixa_services.criar_transacao(Transacao(
                usuario=carla, conta=inter, categoria=cat_salario,
                valor=Decimal('3450.00'), descricao='Salário líquido',
                data=_data_no_mes(mes_ref, 5, 9, 0),
            ))
            if extra > Decimal('0.00'):
                caixa_services.criar_transacao(Transacao(
                    usuario=carla, conta=inter, categoria=cat_extra,
                    valor=extra, descricao='Trabalho extra / venda desapego',
                    data=_data_no_mes(mes_ref, 18, 17, 0),
                ))

            caixa_services.criar_transacao(Transacao(
                usuario=carla, conta=inter, categoria=cat_aluguel,
                valor=Decimal('1250.00'), descricao='Aluguel',
                data=_data_no_mes(mes_ref, 6, 10, 0),
            ))
            caixa_services.criar_transacao(Transacao(
                usuario=carla, conta=inter, categoria=cat_mercado,
                valor=mercado, descricao='Compras do mês',
                data=_data_no_mes(mes_ref, 11, 19, 0),
            ))
            caixa_services.criar_transacao(Transacao(
                usuario=carla, conta=inter, categoria=cat_delivery,
                valor=delivery, descricao='iFood e lanches',
                data=_data_no_mes(mes_ref, 15, 21, 0),
            ))
            caixa_services.criar_transacao(Transacao(
                usuario=carla, conta=inter, categoria=cat_transporte,
                valor=transp, descricao='Passagem e apps de corrida',
                data=_data_no_mes(mes_ref, 17, 13, 0),
            ))
            caixa_services.criar_transacao(Transacao(
                usuario=carla, conta=inter, categoria=cat_cartao,
                valor=cartao, descricao='Fatura parcelada do cartão',
                data=_data_no_mes(mes_ref, 20, 11, 0),
            ))
            caixa_services.criar_transacao(Transacao(
                usuario=carla, conta=inter, categoria=cat_lazer,
                valor=lazer, descricao='Saídas de fim de semana',
                data=_data_no_mes(mes_ref, 23, 22, 0),
            ))

            # Poucos investimentos: tenta começar no mês 1, mas resgata parte no mês 3 mais apertado
            if idx == 0:
                inv_services.registrar_ordem(OrdemInvestimento(
                    usuario=carla, ativo=ativos['CDB-100CDI'], conta=nuinvest,
                    tipo=TipoOrdem.COMPRA, quantidade=Decimal('1'), preco_unitario=Decimal('200.00'),
                    data=_data_no_mes(mes_ref, 9, 15, 0),
                ))
                inv_services.registrar_ordem(OrdemInvestimento(
                    usuario=carla, ativo=ativos['MXRF11'], conta=nuinvest,
                    tipo=TipoOrdem.COMPRA, quantidade=Decimal('10'), preco_unitario=Decimal('10.20'),
                    data=_data_no_mes(mes_ref, 10, 15, 0),
                ))
            elif idx == 2:
                # Mês apertado: vende parte do FII para ajudar no caixa
                inv_services.registrar_ordem(OrdemInvestimento(
                    usuario=carla, ativo=ativos['MXRF11'], conta=nuinvest,
                    tipo=TipoOrdem.VENDA, quantidade=Decimal('6'), preco_unitario=Decimal('10.10'),
                    data=_data_no_mes(mes_ref, 24, 15, 0),
                ))
            elif idx == 4:
                # Tenta guardar um pouco em renda fixa de novo
                caixa_services.debitar_conta(inter.pk, Decimal('150.00'))
                caixa_services.creditar_conta(nuinvest.pk, Decimal('150.00'))
                inv_services.registrar_ordem(OrdemInvestimento(
                    usuario=carla, ativo=ativos['CDB-100CDI'], conta=nuinvest,
                    tipo=TipoOrdem.COMPRA, quantidade=Decimal('1'), preco_unitario=Decimal('150.00'),
                    data=_data_no_mes(mes_ref, 12, 14, 0),
                ))

            pat_services.gerar_snapshot(carla, data=_fim_do_mes_ou_hoje(mes_ref))

        return carla
