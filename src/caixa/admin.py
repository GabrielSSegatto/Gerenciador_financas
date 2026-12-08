from django.contrib import admin

from .models import Categoria, ContaBancaria, Transacao


@admin.register(ContaBancaria)
class ContaBancariaAdmin(admin.ModelAdmin):
    list_display = ('nome', 'tipo', 'saldo_atual', 'usuario')
    list_filter = ('tipo',)
    search_fields = ('nome', 'usuario__username')
    readonly_fields = ('saldo_atual',)


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ('nome', 'natureza', 'usuario')
    list_filter = ('natureza',)
    search_fields = ('nome', 'usuario__username')


@admin.register(Transacao)
class TransacaoAdmin(admin.ModelAdmin):
    list_display = ('data', 'usuario', 'conta', 'categoria', 'valor')
    list_select_related = ('usuario', 'conta', 'categoria')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
