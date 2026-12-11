from decimal import Decimal

from django.db import migrations

# Catálogo inicial com tickers reais da B3 (Brapi), Criptomoedas (CoinGecko) e Renda Fixa.
# PETR4, VALE3, ITUB4 e MGLU3 funcionam na Brapi mesmo sem BRAPI_TOKEN; os demais funcionam com token gratuito.
ATIVOS_INICIAIS = [
    # Ações B3
    {'nome': 'Petrobras PN', 'ticker': 'PETR4', 'classe': 'acao'},
    {'nome': 'Vale ON', 'ticker': 'VALE3', 'classe': 'acao'},
    {'nome': 'Itaú Unibanco PN', 'ticker': 'ITUB4', 'classe': 'acao'},
    {'nome': 'Magazine Luiza ON', 'ticker': 'MGLU3', 'classe': 'acao'},
    {'nome': 'Banco do Brasil ON', 'ticker': 'BBAS3', 'classe': 'acao'},
    {'nome': 'WEG ON', 'ticker': 'WEGE3', 'classe': 'acao'},
    {'nome': 'Ambev ON', 'ticker': 'ABEV3', 'classe': 'acao'},
    {'nome': 'Bradesco PN', 'ticker': 'BBDC4', 'classe': 'acao'},
    {'nome': 'Taesa Unit', 'ticker': 'TAEE11', 'classe': 'acao'},
    # FIIs B3
    {'nome': 'Maxi Renda FII', 'ticker': 'MXRF11', 'classe': 'fii'},
    {'nome': 'CSHG Logística FII', 'ticker': 'HGLG11', 'classe': 'fii'},
    {'nome': 'Kinea Renda Imobiliária FII', 'ticker': 'KNRI11', 'classe': 'fii'},
    {'nome': 'XP Log FII', 'ticker': 'XPLG11', 'classe': 'fii'},
    {'nome': 'Vinci Shopping Centers FII', 'ticker': 'VISC11', 'classe': 'fii'},
    # Criptomoedas (todos mapeados em investimentos.cotacoes.COINGECKO_IDS)
    {'nome': 'Bitcoin', 'ticker': 'BTC', 'classe': 'cripto'},
    {'nome': 'Ethereum', 'ticker': 'ETH', 'classe': 'cripto'},
    {'nome': 'Solana', 'ticker': 'SOL', 'classe': 'cripto'},
    {'nome': 'Tether USD', 'ticker': 'USDT', 'classe': 'cripto'},
    {'nome': 'BNB', 'ticker': 'BNB', 'classe': 'cripto'},
    {'nome': 'Cardano', 'ticker': 'ADA', 'classe': 'cripto'},
    {'nome': 'XRP', 'ticker': 'XRP', 'classe': 'cripto'},
    {'nome': 'Chainlink', 'ticker': 'LINK', 'classe': 'cripto'},
    # Renda Fixa
    {
        'nome': 'Tesouro Selic 2029',
        'ticker': 'TESOURO-SELIC',
        'classe': 'renda_fixa',
        'indexador': 'selic',
        'taxa_rendimento': Decimal('100.0000'),
    },
    {
        'nome': 'CDB Liquidez Diária 100% CDI',
        'ticker': 'CDB-100CDI',
        'classe': 'renda_fixa',
        'indexador': 'cdi',
        'taxa_rendimento': Decimal('100.0000'),
    },
    {
        'nome': 'CDB 110% CDI',
        'ticker': 'CDB-110CDI',
        'classe': 'renda_fixa',
        'indexador': 'cdi',
        'taxa_rendimento': Decimal('110.0000'),
    },
    {
        'nome': 'Tesouro IPCA+ 2035',
        'ticker': 'TESOURO-IPCA',
        'classe': 'renda_fixa',
        'indexador': 'ipca',
        'taxa_rendimento': Decimal('6.2000'),
    },
]


def popular_catalogo_ativos(apps, schema_editor):
    Ativo = apps.get_model('investimentos', 'Ativo')
    for dados in ATIVOS_INICIAIS:
        Ativo.objects.get_or_create(
            ticker=dados['ticker'],
            defaults={
                'nome': dados['nome'],
                'classe': dados['classe'],
                'indexador': dados.get('indexador', ''),
                'taxa_rendimento': dados.get('taxa_rendimento'),
            },
        )


def remover_catalogo_ativos(apps, schema_editor):
    Ativo = apps.get_model('investimentos', 'Ativo')
    tickers = [d['ticker'] for d in ATIVOS_INICIAIS]
    Ativo.objects.filter(ticker__in=tickers, ordens__isnull=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('investimentos', '0002_ativo_ultimo_preco_ativo_ultimo_preco_em_and_more'),
    ]

    operations = [
        migrations.RunPython(popular_catalogo_ativos, remover_catalogo_ativos),
    ]
