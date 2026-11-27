from django.urls import path

from . import views

app_name = 'tienda'

urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('comprar/<int:producto_id>/', views.comprar, name='comprar'),
    path('bolsa/', views.ver_bolsa, name='bolsa'),
    path('bolsa/finalizar/', views.finalizar_pedido, name='finalizar_pedido'),
    path(
        'bolsa/eliminar/<int:producto_id>/<str:talla>/',
        views.eliminar_de_bolsa,
        name='eliminar_de_bolsa',
    ),
    path('login/', views.login_usuario, name='login'),
    path('registro/', views.registro, name='registro'),
    path('logout/', views.logout_usuario, name='logout'),
    path('administrar/login/', views.administrar_login, name='administrar_login'),
    path('administrar/', views.administrar, name='administrar'),
]
