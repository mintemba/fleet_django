from django.urls import path
from . import views

app_name = 'rapports'

urlpatterns = [
    path('', views.rapports_index, name='rapports_index'),
    path('pdf/', views.rapports_pdf, name='rapports_pdf'),
    path('csv/', views.rapports_csv, name='rapports_csv'),
    path('carburant/pdf/', views.rapport_carburant_pdf, name='rapport_carburant_pdf'),
    path('interventions/pdf/', views.interventions_pdf, name='interventions_pdf'),
    path('interventions/csv/', views.interventions_csv, name='interventions_csv'),
    path('carburant/csv/', views.carburant_csv, name='carburant_csv'),
    path('huile/csv/', views.huile_csv, name='huile_csv'),
    path('huile/pdf/', views.huile_pdf, name='huile_pdf'),
]
