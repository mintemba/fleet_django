from django.urls import path
from . import views

app_name = 'carburant'

urlpatterns = [
    path('liste/', views.carburant_list, name='carburant_list'),
    path('ajouter/', views.carburant_create, name='carburant_create'),
    path('<int:pk>/modifier/', views.carburant_update, name='carburant_update'),
    path('<int:pk>/supprimer/', views.carburant_delete, name='carburant_delete'),
    path('rapport/pdf/', views.rapport_carburant_pdf, name='rapport_carburant_pdf'),
]
