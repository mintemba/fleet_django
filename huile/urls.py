from django.urls import path
from . import views

app_name = 'huile'

urlpatterns = [
    path('ajouter/', views.ajouter_huile, name='ajouter_huile'),
    path('liste/', views.liste_huile, name='liste_huile'),
    path('suivi/excel/', views.suivi_export_excel, name='suivi_export_excel'),
    path('suivi/pdf/', views.suivi_export_pdf, name='suivi_export_pdf'),
    path('suivi/<int:pk>/supprimer/', views.suivi_delete, name='suivi_delete'),
    path('<int:pk>/modifier/', views.huile_update, name='huile_update'),
    path('<int:pk>/supprimer/', views.huile_delete, name='huile_delete'),
    path('rapport/pdf/', views.rapport_huile_pdf, name='rapport_huile_pdf'),
]
