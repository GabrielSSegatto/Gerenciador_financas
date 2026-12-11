from django.contrib import admin

from .models import HistoricoPatrimonial


@admin.register(HistoricoPatrimonial)
class HistoricoPatrimonialAdmin(admin.ModelAdmin):
    list_display = ('data', 'usuario', 'total_caixa', 'total_investido', 'patrimonio_liquido')
    list_filter = ('data',)
    search_fields = ('usuario__username',)
    list_select_related = ('usuario',)
