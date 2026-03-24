from django.urls import path
from . import views

app_name = 'interventions'

urlpatterns = [
    path('', views.index, name='interventions_index'),
    path('ajouter/', views.ajouter_intervention, name='ajouter_intervention'),
    path('<int:pk>/modifier/', views.modifier_intervention, name='modifier_intervention'),
    path('<int:pk>/supprimer/', views.supprimer_intervention, name='supprimer_intervention'),
]
