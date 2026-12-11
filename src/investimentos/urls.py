from django.urls import path

from . import views

urlpatterns = [
    path('ativos/', views.listar_ativos, name='listar_ativos'),
    path('ativos/novo/', views.cadastrar_ativo, name='cadastrar_ativo'),

    path('carteira/', views.carteira, name='carteira'),
    path('cotacoes/atualizar/', views.atualizar_cotacoes, name='atualizar_cotacoes'),
    path('ordens/', views.listar_ordens, name='listar_ordens'),
    path('ordens/nova/', views.cadastrar_ordem, name='cadastrar_ordem'),
    path('ordens/<int:id>/excluir/', views.excluir_ordem, name='excluir_ordem'),
]
