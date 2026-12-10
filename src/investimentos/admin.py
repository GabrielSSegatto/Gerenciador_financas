from django.contrib import admin

from .models import Ativo


@admin.register(Ativo)
class AtivoAdmin(admin.ModelAdmin):
    list_display = ('ticker', 'nome', 'classe')
    list_filter = ('classe',)
    search_fields = ('ticker', 'nome')