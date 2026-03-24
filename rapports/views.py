import csv
from datetime import timedelta

from django.http import HttpResponse
from django.conf import settings
from django.shortcuts import render
from django.contrib.auth.decorators import login_required, user_passes_test
from django.utils import timezone
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import A4

from interventions.models import Intervention
from carburant.models import Carburant
from huile.models import Huile


def _staff_only(user):
    return user.is_staff


def _parse_date(value):
    if not value:
        return None
    try:
        return timezone.datetime.strptime(value, '%Y-%m-%d').date()
    except ValueError:
        return None


def _apply_period_filter(qs, date_field, request):
    period = request.GET.get('period')
    start = _parse_date(request.GET.get('start'))
    end = _parse_date(request.GET.get('end'))
    today = timezone.localdate()

    if period == 'month':
        start = today - timedelta(days=30)
        end = today
    elif period == 'year':
        start = today - timedelta(days=365)
        end = today

    if start:
        qs = qs.filter(**{f'{date_field}__gte': start})
    if end:
        qs = qs.filter(**{f'{date_field}__lte': end})
    return qs


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def rapports_index(request):
    vehicule_filter = request.GET.get('vehicule', '').strip()
    vehicule_list = list(Intervention.objects.values_list('vehicule__immatriculation', flat=True).distinct().order_by('vehicule__immatriculation'))
    context = {
        'period': request.GET.get('period', ''),
        'start': request.GET.get('start', ''),
        'end': request.GET.get('end', ''),
        'vehicule': vehicule_filter,
        'vehicules': vehicule_list,
    }
    return render(request, 'rapports/index.html', context)


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def rapports_pdf(request):
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="rapports.pdf"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    period = request.GET.get('period') or 'Personnalisé'
    start = request.GET.get('start') or '-'
    end = request.GET.get('end') or '-'
    vehicule = request.GET.get('vehicule') or 'Tous'

    elements.append(Paragraph("<b>RAPPORTS - SYNTHÈSE</b>", styles['Title']))
    elements.append(Paragraph(f"Période : {period}", styles['Normal']))
    elements.append(Paragraph(f"Début : {start} | Fin : {end}", styles['Normal']))
    elements.append(Paragraph(f"Véhicule : {vehicule}", styles['Normal']))

    elements.append(Paragraph("<b>Exports disponibles</b>", styles['Heading3']))
    data = [
        ['Type', 'Description'],
        ['Interventions', 'CSV / PDF filtrables par période et véhicule'],
        ['Carburant', 'CSV / PDF filtrables par période'],
        ['Huile', 'CSV / PDF filtrables par période'],
    ]
    table = Table(data)
    elements.append(table)

    doc.build(elements)
    _log_export('rapports_pdf', request)
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def rapports_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="rapports.csv"'

    period = request.GET.get('period') or 'Personnalisé'
    start = request.GET.get('start') or '-'
    end = request.GET.get('end') or '-'
    vehicule = request.GET.get('vehicule') or 'Tous'

    writer = csv.writer(response)
    writer.writerow(['Synthèse Rapports'])
    writer.writerow(['Période', period])
    writer.writerow(['Début', start])
    writer.writerow(['Fin', end])
    writer.writerow(['Véhicule', vehicule])
    writer.writerow([])
    writer.writerow(['Exports disponibles'])
    writer.writerow(['Interventions', 'CSV / PDF filtrables par période et véhicule'])
    writer.writerow(['Carburant', 'CSV / PDF filtrables par période'])
    writer.writerow(['Huile', 'CSV / PDF filtrables par période'])

    _log_export('rapports_csv', request)
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def rapport_carburant_pdf(request):
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="carburant.pdf"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>RAPPORT CARBURANT</b>", styles['Title']))

    qs = _apply_period_filter(
        Carburant.objects.order_by('-date_utilisation'),
        'date_utilisation',
        request,
    )

    data = [['ID', 'Type carburant', 'Date', 'Litres']]
    for c in qs:
        data.append([
            str(c.id),
            c.type_carburant,
            c.date_utilisation.strftime('%d/%m/%Y'),
            f"{c.quantite_litre}",
        ])

    table = Table(data)
    elements.append(table)

    doc.build(elements)
    _log_export('rapport_carburant_pdf', request)
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def interventions_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="interventions.csv"'

    writer = csv.writer(response)
    writer.writerow(['ID', 'Véhicule', 'Type', 'Date', 'Coût', 'Description'])

    qs = _apply_period_filter(
        Intervention.objects.order_by('-date_intervention'),
        'date_intervention',
        request,
    )
    vehicule_filter = request.GET.get('vehicule', '').strip()
    if vehicule_filter:
        qs = qs.filter(vehicule__immatriculation=vehicule_filter)
    for i in qs:
        writer.writerow([
            i.id,
            i.vehicule.immatriculation,
            i.get_type_intervention_display(),
            i.date_intervention.strftime('%d/%m/%Y'),
            f"{i.cout}",
            i.description,
        ])

    _log_export('interventions_csv', request)
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def interventions_pdf(request):
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="interventions.pdf"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>RAPPORT INTERVENTIONS</b>", styles['Title']))

    qs = _apply_period_filter(
        Intervention.objects.order_by('-date_intervention'),
        'date_intervention',
        request,
    )
    vehicule_filter = request.GET.get('vehicule', '').strip()
    if vehicule_filter:
        qs = qs.filter(vehicule__immatriculation=vehicule_filter)

    data = [['ID', 'Véhicule', 'Type', 'Date', 'Coût']]
    for i in qs:
        data.append([
            str(i.id),
            i.vehicule.immatriculation,
            i.get_type_intervention_display(),
            i.date_intervention.strftime('%d/%m/%Y'),
            f"{i.cout}",
        ])

    table = Table(data)
    elements.append(table)

    doc.build(elements)
    _log_export('interventions_pdf', request)
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def carburant_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="carburant.csv"'

    writer = csv.writer(response)
    writer.writerow(['ID', 'Type carburant', 'Date', 'Litres'])

    qs = _apply_period_filter(
        Carburant.objects.order_by('-date_utilisation'),
        'date_utilisation',
        request,
    )
    for c in qs:
        writer.writerow([
            c.id,
            c.type_carburant,
            c.date_utilisation.strftime('%d/%m/%Y'),
            f"{c.quantite_litre}",
        ])

    _log_export('carburant_csv', request)
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def huile_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="huile.csv"'

    writer = csv.writer(response)
    writer.writerow(['ID', 'Véhicule', 'Motif', 'Date', 'Litres'])

    qs = _apply_period_filter(
        Huile.objects.order_by('-date'),
        'date',
        request,
    )
    for h in qs:
        writer.writerow([
            h.id,
            h.vehicule,
            h.get_motif_display(),
            h.date.strftime('%d/%m/%Y'),
            f"{h.quantite_litre}",
        ])

    _log_export('huile_csv', request)
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def huile_pdf(request):
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="huile.pdf"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>RAPPORT HUILE</b>", styles['Title']))

    qs = _apply_period_filter(
        Huile.objects.order_by('-date'),
        'date',
        request,
    )

    data = [['ID', 'Véhicule', 'Motif', 'Date', 'Litres']]
    for h in qs:
        data.append([
            str(h.id),
            h.vehicule,
            h.get_motif_display(),
            h.date.strftime('%d/%m/%Y'),
            f"{h.quantite_litre}",
        ])

    table = Table(data)
    elements.append(table)

    doc.build(elements)
    _log_export('huile_pdf', request)
    return response


def _log_export(kind, request):
    try:
        log_path = settings.BASE_DIR / 'export_audit.log'
        line = f"{timezone.now().isoformat()} | {kind} | path={request.path} | params={dict(request.GET)}\n"
        with open(log_path, 'a', encoding='utf-8') as f:
            f.write(line)
    except Exception:
        pass
