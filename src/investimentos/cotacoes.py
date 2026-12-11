"""
Integração com APIs externas de cotações (UC09 Brapi e UC10 CoinGecko).

Características:
- Timeout curto (padrão 3s, configurável via COTACOES_TIMEOUT).
- Cache baseado em Ativo.ultimo_preco_em (padrão 10 min) para evitar rate-limit.
- Execução paralela das requisições HTTP (B3 + Cripto) com ThreadPoolExecutor,
  gravando no banco na thread principal para manter compatibilidade transacional.
- Fallback seguro: qualquer erro de rede/HTTP/parsing é registrado e mantém o
  último preço salvo no banco sem derrubar a aplicação.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import logging

from django.conf import settings
from django.utils import timezone
import requests

from .models import Ativo, ClasseAtivo

logger = logging.getLogger(__name__)

BRAPI_URL = 'https://brapi.dev/api/quote/{ticker}'
COINGECKO_URL = 'https://api.coingecko.com/api/v3/simple/price'

QUATRO_CASAS = Decimal('0.0001')

# Mapeamento de tickers comuns para os IDs usados pela API da CoinGecko
COINGECKO_IDS = {
    'BTC': 'bitcoin',
    'ETH': 'ethereum',
    'SOL': 'solana',
    'USDT': 'tether',
    'USDC': 'usd-coin',
    'BNB': 'binancecoin',
    'XRP': 'ripple',
    'ADA': 'cardano',
    'DOGE': 'dogecoin',
    'MATIC': 'matic-network',
    'POL': 'matic-network',
    'DOT': 'polkadot',
    'LTC': 'litecoin',
    'AVAX': 'avalanche-2',
    'LINK': 'chainlink',
    'TRX': 'tron',
}


def _timeout():
    return getattr(settings, 'COTACOES_TIMEOUT', 3)


def _precisa_atualizar(ativo, agora, forcar=False):
    if forcar or ativo.ultimo_preco is None or ativo.ultimo_preco_em is None:
        return True
    ttl = timedelta(minutes=getattr(settings, 'COTACOES_CACHE_MINUTOS', 10))
    return (agora - ativo.ultimo_preco_em) >= ttl


def _para_decimal_preco(valor):
    if valor is None:
        return None
    try:
        dec = Decimal(str(valor)).quantize(QUATRO_CASAS, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError):
        return None
    return dec if dec > Decimal('0') else None


def _buscar_brapi_http(tickers):
    """Consulta a Brapi para uma lista de tickers B3 (UC09). Retorna (precos, falhas)."""
    precos = {}
    falhas = []
    if not tickers:
        return precos, falhas

    token = getattr(settings, 'BRAPI_TOKEN', '')
    params = {'token': token} if token else {}
    timeout = _timeout()

    for ticker in tickers:
        try:
            resp = requests.get(
                BRAPI_URL.format(ticker=ticker),
                params=params,
                timeout=timeout,
            )
            resp.raise_for_status()
            dados = resp.json()
            resultados = dados.get('results') or []
            preco = _para_decimal_preco(resultados[0].get('regularMarketPrice')) if resultados else None
            if preco is not None:
                precos[ticker] = preco
            else:
                falhas.append(ticker)
        except (requests.RequestException, ValueError, KeyError, IndexError) as erro:
            logger.warning('Falha ao consultar Brapi para %s: %s', ticker, erro)
            falhas.append(ticker)

    return precos, falhas


def _buscar_coingecko_http(tickers):
    """Consulta a CoinGecko em lote para criptomoedas em BRL (UC10). Retorna (precos, falhas)."""
    precos = {}
    falhas = []
    if not tickers:
        return precos, falhas

    mapa_ticker_id = {
        t: COINGECKO_IDS.get(t.upper(), t.strip().lower())
        for t in tickers
    }
    ids_unicos = sorted(set(mapa_ticker_id.values()))

    try:
        resp = requests.get(
            COINGECKO_URL,
            params={'ids': ','.join(ids_unicos), 'vs_currencies': 'brl'},
            timeout=_timeout(),
        )
        resp.raise_for_status()
        dados = resp.json()
    except (requests.RequestException, ValueError) as erro:
        logger.warning('Falha ao consultar CoinGecko (%s): %s', ','.join(tickers), erro)
        return precos, list(tickers)

    for ticker, coin_id in mapa_ticker_id.items():
        preco = _para_decimal_preco((dados.get(coin_id) or {}).get('brl'))
        if preco is not None:
            precos[ticker] = preco
        else:
            falhas.append(ticker)

    return precos, falhas


def atualizar_cotacoes_ativos(ativos, forcar=False):
    """
    Atualiza as cotações (B3 e Cripto em paralelo) de um conjunto de Ativos.
    Persiste `ultimo_preco` e `ultimo_preco_em` no banco apenas para os que responderam.
    """
    agora = timezone.now()
    ativos_b3 = []
    ativos_cripto = []

    for ativo in ativos:
        if not _precisa_atualizar(ativo, agora, forcar=forcar):
            continue
        if ativo.classe in (ClasseAtivo.ACAO, ClasseAtivo.FII):
            ativos_b3.append(ativo)
        elif ativo.classe == ClasseAtivo.CRIPTO:
            ativos_cripto.append(ativo)

    tickers_b3 = [a.ticker for a in ativos_b3]
    tickers_cripto = [a.ticker for a in ativos_cripto]

    if not tickers_b3 and not tickers_cripto:
        return {
            'atualizados': [],
            'falhas': [],
            'teve_falha': False,
            'consultou_api': False,
        }

    # Executa consultas B3 e Cripto em paralelo (requisito especial UC08)
    if tickers_b3 and tickers_cripto:
        with ThreadPoolExecutor(max_workers=2) as pool:
            fut_b3 = pool.submit(_buscar_brapi_http, tickers_b3)
            fut_cripto = pool.submit(_buscar_coingecko_http, tickers_cripto)
            precos_b3, falhas_b3 = fut_b3.result()
            precos_cripto, falhas_cripto = fut_cripto.result()
    elif tickers_b3:
        precos_b3, falhas_b3 = _buscar_brapi_http(tickers_b3)
        precos_cripto, falhas_cripto = {}, []
    else:
        precos_b3, falhas_b3 = {}, []
        precos_cripto, falhas_cripto = _buscar_coingecko_http(tickers_cripto)

    precos_obtidos = {**precos_b3, **precos_cripto}
    falhas = falhas_b3 + falhas_cripto

    atualizados = []
    for ativo in ativos_b3 + ativos_cripto:
        novo_preco = precos_obtidos.get(ativo.ticker)
        if novo_preco is not None:
            ativo.ultimo_preco = novo_preco
            ativo.ultimo_preco_em = agora
            ativo.save(update_fields=['ultimo_preco', 'ultimo_preco_em'])
            atualizados.append(ativo.ticker)

    return {
        'atualizados': atualizados,
        'falhas': falhas,
        'teve_falha': bool(falhas),
        'consultou_api': True,
    }


def atualizar_cotacoes_b3(ativos, forcar=False):
    """UC09: atualiza somente Ações e FIIs na Brapi."""
    b3 = [a for a in ativos if a.classe in (ClasseAtivo.ACAO, ClasseAtivo.FII)]
    return atualizar_cotacoes_ativos(b3, forcar=forcar)


def atualizar_cotacoes_cripto(ativos, forcar=False):
    """UC10: atualiza somente Criptomoedas na CoinGecko."""
    cripto = [a for a in ativos if a.classe == ClasseAtivo.CRIPTO]
    return atualizar_cotacoes_ativos(cripto, forcar=forcar)


def atualizar_cotacoes_usuario(usuario, forcar=False):
    """
    Identifica os ativos atualmente em custódia do usuário e atualiza suas cotações.
    Se o usuário não possuir ativos B3/Cripto em custódia, não faz chamadas de rede.
    """
    from .services import calcular_carteira

    posicoes = calcular_carteira(usuario)['posicoes']
    ativos_carteira = [p['ativo'] for p in posicoes]
    return atualizar_cotacoes_ativos(ativos_carteira, forcar=forcar)


def atualizar_cotacoes_catalogo(forcar=False):
    """Atualiza todos os ativos B3 e Cripto cadastrados no catálogo."""
    ativos = list(
        Ativo.objects.filter(
            classe__in=[ClasseAtivo.ACAO, ClasseAtivo.FII, ClasseAtivo.CRIPTO]
        )
    )
    return atualizar_cotacoes_ativos(ativos, forcar=forcar)
