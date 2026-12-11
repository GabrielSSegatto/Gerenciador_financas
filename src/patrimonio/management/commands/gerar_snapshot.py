from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from investimentos import cotacoes
from patrimonio import services


class Command(BaseCommand):
    help = 'Atualiza cotações e gera/atualiza o snapshot patrimonial diário para todos os usuários ativos.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--data',
            type=str,
            default=None,
            help='Data do snapshot no formato YYYY-MM-DD (padrão: hoje).',
        )
        parser.add_argument(
            '--sem-cotacoes',
            action='store_true',
            help='Pula a consulta às APIs externas de cotação antes de gravar os snapshots.',
        )

    def handle(self, *args, **options):
        data_str = options['data']
        if data_str:
            try:
                dia = date.fromisoformat(data_str)
            except ValueError as erro:
                raise CommandError('Data inválida. Use o formato YYYY-MM-DD.') from erro
        else:
            dia = timezone.localdate()

        if not options['sem_cotacoes']:
            cotacoes.atualizar_cotacoes_catalogo()

        total = services.gerar_snapshots_todos_usuarios(data=dia)
        self.stdout.write(
            self.style.SUCCESS(f'{total} snapshot(s) patrimonial(is) gravado(s) para {dia:%d/%m/%Y}.')
        )
