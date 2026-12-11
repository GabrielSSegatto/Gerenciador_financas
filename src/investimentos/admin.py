from django.contrib import admin

from .models import Ativo, OrdemInvestimento


@admin.register(Ativo)
class AtivoAdmin(admin.ModelAdmin):
    list_display = ('ticker', 'nome', 'classe', 'ultimo_preco', 'ultimo_preco_em')
    list_filter = ('classe',)
    search_fields = ('ticker', 'nome')


@admin.register(OrdemInvestimento)
class OrdemInvestimentoAdmin(admin.ModelAdmin):
    list_display = ('data', 'usuario', 'tipo', 'ativo', 'quantidade', 'preco_unitario', 'conta')
    list_filter = ('tipo',)
    list_select_related = ('usuario', 'ativo', 'conta')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
