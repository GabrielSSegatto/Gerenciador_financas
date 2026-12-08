from django.urls import path

from . import views

urlpatterns = [
    path('contas/', views.listar_contas, name='listar_contas'),
    path('contas/nova/', views.cadastrar_conta, name='cadastrar_conta'),
    path('contas/<int:id>/editar/', views.alterar_conta, name='alterar_conta'),
    path('contas/<int:id>/excluir/', views.excluir_conta, name='excluir_conta'),

    path('categorias/', views.listar_categorias, name='listar_categorias'),
    path('categorias/nova/', views.cadastrar_categoria, name='cadastrar_categoria'),
    path('categorias/<int:id>/editar/', views.alterar_categoria, name='alterar_categoria'),
    path('categorias/<int:id>/excluir/', views.excluir_categoria, name='excluir_categoria'),

    path('transacoes/', views.listar_transacoes, name='listar_transacoes'),
    path('transacoes/nova/', views.cadastrar_transacao, name='cadastrar_transacao'),
    path('transacoes/<int:id>/editar/', views.alterar_transacao, name='alterar_transacao'),
    path('transacoes/<int:id>/excluir/', views.excluir_transacao, name='excluir_transacao'),
]
