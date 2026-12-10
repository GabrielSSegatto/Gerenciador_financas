from django.urls import path

from . import views

urlpatterns = [
    path('ativos/', views.listar_ativos, name='listar_ativos'),
    path('ativos/novo/', views.cadastrar_ativo, name='cadastrar_ativo'),
]