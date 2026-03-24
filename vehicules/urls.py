from django.urls import path
from . import views

app_name = 'vehicules'

urlpatterns = [
    path('', views.liste_vehicules, name='liste_vehicules'),
    path('ajouter/', views.ajouter_vehicule, name='ajouter_vehicule'),
    path('<int:pk>/modifier/', views.modifier_vehicule, name='modifier_vehicule'),
    path('<int:pk>/supprimer/', views.supprimer_vehicule, name='supprimer_vehicule'),
]
