from datetime import timedelta
import csv
import json
import os
import hashlib
import secrets
import io
import zipfile

from django.shortcuts import render, redirect
from django.urls import reverse
from django.http import HttpResponse, JsonResponse
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import A4
from django.conf import settings
from django.http import HttpResponseForbidden
from django.core.mail import send_mail
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.http import require_POST
from django.db.models import Sum, Count, Avg, F
from django.utils import timezone
from vehicules.models import Vehicule
from interventions.models import Intervention
from carburant.models import Carburant
from huile.models import Huile
from .models import Tracker, Position, TrackingAccess
from .forms import TrackerForm
from django.views.decorators.csrf import csrf_exempt


def _staff_only(user):
    return user.is_staff

@login_required
@user_passes_test(_staff_only, login_url='/login/')
def dashboard(request):
    type_filter = request.GET.get('type')
    type_choices = dict(Intervention.TYPE_CHOICES)
    interventions_qs = Intervention.objects.all()
    if type_filter in type_choices:
        interventions_qs = interventions_qs.filter(type_intervention=type_filter)
    recent_interventions = interventions_qs.order_by('-date_intervention')[:5]
    vehicule_filter = request.GET.get('vehicule', '').strip()
    if vehicule_filter:
        interventions_qs = interventions_qs.filter(vehicule__immatriculation=vehicule_filter)
        recent_interventions = interventions_qs.order_by('-date_intervention')[:5]

    today = timezone.localdate()
    start_day = today - timedelta(days=6)
    daily_counts = (
        interventions_qs
        .filter(date_intervention__gte=start_day)
        .annotate(day=F('date_intervention'))
        .values('day')
        .annotate(count=Count('id'))
        .order_by('day')
    )
    count_map = {row['day']: row['count'] for row in daily_counts}
    counts = [count_map.get(start_day + timedelta(days=i), 0) for i in range(7)]
    max_count = max(counts) if counts else 0
    width = 180
    height = 48
    step = width / 6 if len(counts) > 1 else width
    points = []
    for idx, value in enumerate(counts):
        x = idx * step
        if max_count == 0:
            y = height / 2
        else:
            y = height - (value / max_count) * (height - 6) - 3
        points.append(f"{x:.0f},{y:.0f}")

    raw_type_stats = (
        Intervention.objects
        .values('type_intervention')
        .annotate(total=Count('id'))
        .order_by('-total')
    )
    max_type_total = max([row['total'] for row in raw_type_stats], default=0)
    type_label_map = dict(Intervention.TYPE_CHOICES)
    type_stats = [
        {
            'code': row['type_intervention'],
            'label': type_label_map.get(row['type_intervention'], row['type_intervention']),
            'total': row['total'],
            'percent': int((row['total'] / max_type_total) * 100) if max_type_total else 0,
        }
        for row in raw_type_stats
    ]

    carburant_qs = Carburant.objects.all()
    huile_qs = Huile.objects.all()
    carburant_total = carburant_qs.aggregate(total=Sum('quantite_litre'))['total'] or 0
    huile_total = huile_qs.aggregate(total=Sum('quantite_litre'))['total'] or 0
    carburant_by_type = (
        carburant_qs
        .values('type_carburant')
        .annotate(total=Sum('quantite_litre'))
        .order_by('-total')
    )
    huile_by_motif = (
        huile_qs
        .values('motif')
        .annotate(total=Sum('quantite_litre'))
        .order_by('-total')
    )
    carburant_stats = [
        {
            'label': row['type_carburant'],
            'total': row['total'] or 0,
            'percent': int((row['total'] / carburant_total) * 100) if carburant_total else 0,
        }
        for row in carburant_by_type
    ]
    huile_stats = [
        {
            'label': dict(Huile._meta.get_field('motif').choices).get(row['motif'], row['motif']),
            'total': row['total'] or 0,
            'percent': int((row['total'] / huile_total) * 100) if huile_total else 0,
        }
        for row in huile_by_motif
    ]

    type_label_map = dict(Intervention.TYPE_CHOICES)
    top_types_raw = (
        interventions_qs
        .values('type_intervention')
        .annotate(total=Count('id'))
        .order_by('-total')[:5]
    )
    top_types = [
        {
            'label': type_label_map.get(row['type_intervention'], row['type_intervention']),
            'total': row['total'],
        }
        for row in top_types_raw
    ]

    context = {
        'total_vehicules': Vehicule.objects.count(),
        'total_interventions': interventions_qs.count(),
        'total_carburant': Carburant.objects.aggregate(total=Sum('quantite_litre'))['total'] or 0,
        'total_huile': Huile.objects.aggregate(total=Sum('quantite_litre'))['total'] or 0,
        'vehicules': Vehicule.objects.all(),
        'recent_vehicules': Vehicule.objects.order_by('-id')[:5],
        'recent_interventions': recent_interventions,
        'type_filter': type_filter if type_filter in type_choices else '',
        'vehicule_filter': vehicule_filter,
        'vehicules_filter_list': list(
            Intervention.objects.values_list('vehicule__immatriculation', flat=True)
            .distinct()
            .order_by('vehicule__immatriculation')
        ),
        'type_choices': type_choices,
        'spark_points': " ".join(points),
        'spark_max': max_count,
        'top_vehicules': (
            Intervention.objects
            .values('vehicule__immatriculation')
            .annotate(total=Count('id'))
            .order_by('-total')[:5]
        ),
        'type_stats': type_stats,
        'max_type_total': max_type_total,
        'carburant_stats': carburant_stats,
        'huile_stats': huile_stats,
        'total_cout': interventions_qs.aggregate(total=Sum('cout'))['total'] or 0,
        'total_cout_all': Intervention.objects.aggregate(total=Sum('cout'))['total'] or 0,
    }
    return render(request, 'dashboard/dashboard.html', context)


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def autocomplete_vehicules(request):
    q = request.GET.get('q', '').strip()
    qs = Vehicule.objects.all()
    if q:
        qs = qs.filter(immatriculation__icontains=q)
    data = list(qs.values_list('immatriculation', flat=True)[:10])
    return HttpResponse(json.dumps(data, ensure_ascii=False), content_type='application/json')


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def analyse(request):
    period = request.GET.get('period')
    start = request.GET.get('start')
    end = request.GET.get('end')
    seuil = request.GET.get('seuil')

    def parse_date(value):
        if not value:
            return None
        try:
            return timezone.datetime.strptime(value, '%Y-%m-%d').date()
        except ValueError:
            return None

    start_date = parse_date(start)
    end_date = parse_date(end)
    today = timezone.localdate()
    if period == 'month':
        start_date = today - timedelta(days=30)
        end_date = today
    elif period == 'year':
        start_date = today - timedelta(days=365)
        end_date = today

    interventions = Intervention.objects.all()
    if start_date:
        interventions = interventions.filter(date_intervention__gte=start_date)
    if end_date:
        interventions = interventions.filter(date_intervention__lte=end_date)

    type_label_map = dict(Intervention.TYPE_CHOICES)
    type_breakdown = (
        interventions
        .values('type_intervention')
        .annotate(total=Count('id'), cout=Sum('cout'))
        .order_by('-total')
    )
    type_rows = [
        {
            'label': type_label_map.get(row['type_intervention'], row['type_intervention']),
            'total': row['total'],
            'cout': row['cout'] or 0,
        }
        for row in type_breakdown
    ]

    cout_total = interventions.aggregate(total=Sum('cout'))['total'] or 0
    cout_moyen = interventions.aggregate(avg=Avg('cout'))['avg'] or 0

    top_cout = (
        interventions
        .order_by('-cout')
        .select_related('vehicule')
        .first()
    )

    try:
        seuil_value = int(seuil) if seuil else 500000
    except ValueError:
        seuil_value = 500000

    cout_alerte = interventions.filter(cout__gte=seuil_value).order_by('-cout')[:5]
    cout_par_vehicule = (
        interventions
        .values('vehicule__immatriculation')
        .annotate(total=Sum('cout'))
        .order_by('-total')[:5]
    )

    context = {
        'total_vehicules': Vehicule.objects.count(),
        'total_interventions': interventions.count(),
        'cout_total': cout_total,
        'cout_moyen': cout_moyen,
        'type_rows': type_rows,
        'top_cout': top_cout,
        'period': period or '',
        'start': start or '',
        'end': end or '',
        'cout_alerte': cout_alerte,
        'seuil': seuil_value,
        'couts_7j': _costs_last_7_days(interventions),
        'cout_par_vehicule': cout_par_vehicule,
    }
    return render(request, 'dashboard/analyse.html', context)


def _costs_last_7_days(qs):
    today = timezone.localdate()
    start_day = today - timedelta(days=6)
    daily = (
        qs.filter(date_intervention__gte=start_day)
        .annotate(day=F('date_intervention'))
        .values('day')
        .annotate(total=Sum('cout'))
        .order_by('day')
    )
    map_day = {row['day']: row['total'] or 0 for row in daily}
    values = [map_day.get(start_day + timedelta(days=i), 0) for i in range(7)]
    max_value = max(values) if values else 0
    return {
        'values': values,
        'max': max_value,
    }


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def analyse_pdf(request):
    period = request.GET.get('period')
    start = request.GET.get('start')
    end = request.GET.get('end')
    seuil = request.GET.get('seuil')

    def parse_date(value):
        if not value:
            return None
        try:
            return timezone.datetime.strptime(value, '%Y-%m-%d').date()
        except ValueError:
            return None

    start_date = parse_date(start)
    end_date = parse_date(end)
    today = timezone.localdate()
    if period == 'month':
        start_date = today - timedelta(days=30)
        end_date = today
    elif period == 'year':
        start_date = today - timedelta(days=365)
        end_date = today

    interventions = Intervention.objects.all()
    if start_date:
        interventions = interventions.filter(date_intervention__gte=start_date)
    if end_date:
        interventions = interventions.filter(date_intervention__lte=end_date)

    type_label_map = dict(Intervention.TYPE_CHOICES)
    type_breakdown = (
        interventions
        .values('type_intervention')
        .annotate(total=Count('id'), cout=Sum('cout'))
        .order_by('-total')
    )

    cout_total = interventions.aggregate(total=Sum('cout'))['total'] or 0
    cout_moyen = interventions.aggregate(avg=Avg('cout'))['avg'] or 0

    try:
        seuil_value = int(seuil) if seuil else 500000
    except ValueError:
        seuil_value = 500000

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="analyse.pdf"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>ANALYSE FLOTTES</b>", styles['Title']))
    elements.append(Paragraph(f"Période : {start_date or '-'} → {end_date or '-'}", styles['Normal']))
    elements.append(Paragraph(f"Coût total : {cout_total}", styles['Normal']))
    elements.append(Paragraph(f"Coût moyen : {cout_moyen}", styles['Normal']))
    elements.append(Paragraph(f"Seuil alerte : {seuil_value}", styles['Normal']))

    data = [['Type', 'Interventions', 'Coût total']]
    for row in type_breakdown:
        data.append([
            type_label_map.get(row['type_intervention'], row['type_intervention']),
            str(row['total']),
            str(row['cout'] or 0),
        ])

    table = Table(data)
    elements.append(table)

    doc.build(elements)
    _log_export('analyse_pdf', request)
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def analyse_csv(request):
    period = request.GET.get('period')
    start = request.GET.get('start')
    end = request.GET.get('end')
    seuil = request.GET.get('seuil')

    def parse_date(value):
        if not value:
            return None
        try:
            return timezone.datetime.strptime(value, '%Y-%m-%d').date()
        except ValueError:
            return None

    start_date = parse_date(start)
    end_date = parse_date(end)
    today = timezone.localdate()
    if period == 'month':
        start_date = today - timedelta(days=30)
        end_date = today
    elif period == 'year':
        start_date = today - timedelta(days=365)
        end_date = today

    interventions = Intervention.objects.all()
    if start_date:
        interventions = interventions.filter(date_intervention__gte=start_date)
    if end_date:
        interventions = interventions.filter(date_intervention__lte=end_date)

    try:
        seuil_value = int(seuil) if seuil else 500000
    except ValueError:
        seuil_value = 500000

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="analyse.csv"'

    writer = csv.writer(response)
    writer.writerow(['Type', 'Interventions', 'Coût total'])

    type_label_map = dict(Intervention.TYPE_CHOICES)
    type_breakdown = (
        interventions
        .values('type_intervention')
        .annotate(total=Count('id'), cout=Sum('cout'))
        .order_by('-total')
    )

    for row in type_breakdown:
        writer.writerow([
            type_label_map.get(row['type_intervention'], row['type_intervention']),
            row['total'],
            row['cout'] or 0,
        ])

    writer.writerow([])
    writer.writerow(['Seuil alerte', seuil_value])

    _log_export('analyse_csv', request)
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def historique(request):
    q = request.GET.get('q', '').strip()
    period = request.GET.get('period')
    start = request.GET.get('start')
    end = request.GET.get('end')
    sort = request.GET.get('sort', 'desc')
    type_filter = request.GET.get('type', '').strip()

    def parse_date(value):
        if not value:
            return None
        try:
            return timezone.datetime.strptime(value, '%Y-%m-%d').date()
        except ValueError:
            return None

    start_date = parse_date(start)
    end_date = parse_date(end)
    today = timezone.localdate()
    if period == 'month':
        start_date = today - timedelta(days=30)
        end_date = today
    elif period == 'year':
        start_date = today - timedelta(days=365)
        end_date = today

    def paginate(qs, page_param):
        page = request.GET.get(page_param, '1')
        try:
            page_num = max(int(page), 1)
        except ValueError:
            page_num = 1
        per_page = 10
        total_count = qs.count()
        total_pages = max((total_count + per_page - 1) // per_page, 1)
        if page_num > total_pages:
            page_num = total_pages
        start_idx = (page_num - 1) * per_page
        end_idx = start_idx + per_page
        return qs[start_idx:end_idx], page_num, total_pages

    order_interv = 'date_intervention' if sort == 'asc' else '-date_intervention'
    order_carbu = 'date_utilisation' if sort == 'asc' else '-date_utilisation'
    order_huile = 'date' if sort == 'asc' else '-date'

    interventions_qs = Intervention.objects.all().order_by(order_interv)
    carburant_qs = Carburant.objects.all().order_by(order_carbu)
    huile_qs = Huile.objects.all().order_by(order_huile)

    if type_filter:
        interventions_qs = interventions_qs.filter(type_intervention=type_filter)

    if q:
        interventions_qs = interventions_qs.filter(
            vehicule__immatriculation__icontains=q
        )
        carburant_qs = carburant_qs.filter(type_carburant__icontains=q)
        huile_qs = huile_qs.filter(vehicule__icontains=q)
    if start_date:
        interventions_qs = interventions_qs.filter(date_intervention__gte=start_date)
        carburant_qs = carburant_qs.filter(date_utilisation__gte=start_date)
        huile_qs = huile_qs.filter(date__gte=start_date)
    if end_date:
        interventions_qs = interventions_qs.filter(date_intervention__lte=end_date)
        carburant_qs = carburant_qs.filter(date_utilisation__lte=end_date)
        huile_qs = huile_qs.filter(date__lte=end_date)

    interventions_page, page_num_i, total_pages_i = paginate(interventions_qs, 'page_i')
    carburants_page, page_num_c, total_pages_c = paginate(carburant_qs, 'page_c')
    huiles_page, page_num_h, total_pages_h = paginate(huile_qs, 'page_h')

    interventions_daily = (
        interventions_qs
        .annotate(day=F('date_intervention'))
        .values('day')
        .annotate(total=Count('id'), cout=Sum('cout'))
        .order_by('day')
    )
    carburant_daily = (
        carburant_qs
        .annotate(day=F('date_utilisation'))
        .values('day')
        .annotate(total=Sum('quantite_litre'))
        .order_by('day')
    )
    huile_daily = (
        huile_qs
        .annotate(day=F('date'))
        .values('day')
        .annotate(total=Sum('quantite_litre'))
        .order_by('day')
    )

    def series_map(rows, field):
        values = [r[field] or 0 for r in rows]
        max_value = max(values) if values else 0
        return [
            {
                'label': r['day'].strftime('%d/%m'),
                'value': r[field] or 0,
                'percent': int(((r[field] or 0) / max_value) * 100) if max_value else 0,
            }
            for r in rows
        ]

    def to_map(rows, field):
        return {r['day']: r[field] or 0 for r in rows}

    type_label_map = dict(Intervention.TYPE_CHOICES)
    top_types_raw = (
        interventions_qs
        .values('type_intervention')
        .annotate(total=Count('id'))
        .order_by('-total')[:5]
    )
    top_types = [
        {
            'label': type_label_map.get(row['type_intervention'], row['type_intervention']),
            'total': row['total'],
        }
        for row in top_types_raw
    ]

    context = {
        'interventions': interventions_page,
        'carburants': carburants_page,
        'huiles': huiles_page,
        'page_num_i': page_num_i,
        'total_pages_i': total_pages_i,
        'page_num_c': page_num_c,
        'total_pages_c': total_pages_c,
        'page_num_h': page_num_h,
        'total_pages_h': total_pages_h,
        'q': q,
        'period': period or '',
        'start': start or '',
        'end': end or '',
        'sort': sort,
        'chart_interventions': series_map(interventions_daily, 'total'),
        'chart_interventions_cout': series_map(interventions_daily, 'cout'),
        'chart_carburant': series_map(carburant_daily, 'total'),
        'chart_huile': series_map(huile_daily, 'total'),
        'total_interventions_hist': interventions_qs.count(),
        'total_carburant_hist': carburant_qs.aggregate(total=Sum('quantite_litre'))['total'] or 0,
        'total_huile_hist': huile_qs.aggregate(total=Sum('quantite_litre'))['total'] or 0,
        'type_filter': type_filter,
        'chart_combined': _combined_series(
            to_map(interventions_daily, 'total'),
            to_map(carburant_daily, 'total'),
            to_map(huile_daily, 'total'),
        ),
        'top_types': top_types,
    }
    return render(request, 'dashboard/historique.html', context)


def _combined_series(interventions_map, carburant_map, huile_map):
    days = sorted(set(interventions_map) | set(carburant_map) | set(huile_map))
    i_values = [interventions_map.get(d, 0) for d in days]
    c_values = [carburant_map.get(d, 0) for d in days]
    h_values = [huile_map.get(d, 0) for d in days]
    max_i = max(i_values) if i_values else 0
    max_c = max(c_values) if c_values else 0
    max_h = max(h_values) if h_values else 0

    rows = []
    for idx, day in enumerate(days):
        rows.append({
            'label': day.strftime('%d/%m'),
            'interventions': i_values[idx],
            'carburant': c_values[idx],
            'huile': h_values[idx],
            'interventions_pct': int((i_values[idx] / max_i) * 100) if max_i else 0,
            'carburant_pct': int((c_values[idx] / max_c) * 100) if max_c else 0,
            'huile_pct': int((h_values[idx] / max_h) * 100) if max_h else 0,
        })
    return rows


def historique_csv(request):
    q = request.GET.get('q', '').strip()
    type_filter = request.GET.get('type', '').strip()
    qs = Intervention.objects.all().order_by('-date_intervention')
    if type_filter:
        qs = qs.filter(type_intervention=type_filter)
    if q:
        qs = qs.filter(vehicule__immatriculation__icontains=q)

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="historique_interventions.csv"'

    writer = csv.writer(response)
    writer.writerow(['Véhicule', 'Type', 'Date', 'Coût'])
    for i in qs:
        writer.writerow([
            i.vehicule.immatriculation,
            i.get_type_intervention_display(),
            i.date_intervention.strftime('%d/%m/%Y'),
            f"{i.cout}",
        ])
    _log_export('historique_csv', request)
    return response


def historique_pdf(request):
    q = request.GET.get('q', '').strip()
    type_filter = request.GET.get('type', '').strip()
    period = request.GET.get('period')
    start = request.GET.get('start')
    end = request.GET.get('end')

    def parse_date(value):
        if not value:
            return None
        try:
            return timezone.datetime.strptime(value, '%Y-%m-%d').date()
        except ValueError:
            return None

    start_date = parse_date(start)
    end_date = parse_date(end)
    today = timezone.localdate()
    if period == 'month':
        start_date = today - timedelta(days=30)
        end_date = today
    elif period == 'year':
        start_date = today - timedelta(days=365)
        end_date = today

    interventions = Intervention.objects.all().order_by('-date_intervention')
    if type_filter:
        interventions = interventions.filter(type_intervention=type_filter)
    if q:
        interventions = interventions.filter(vehicule__immatriculation__icontains=q)
    if start_date:
        interventions = interventions.filter(date_intervention__gte=start_date)
    if end_date:
        interventions = interventions.filter(date_intervention__lte=end_date)

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="historique.pdf"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>HISTORIQUE - INTERVENTIONS</b>", styles['Title']))
    elements.append(Paragraph(f"Période : {start_date or '-'} → {end_date or '-'}", styles['Normal']))
    elements.append(Paragraph(f"Recherche : {q or 'Aucune'}", styles['Normal']))

    data = [['Véhicule', 'Type', 'Date', 'Coût']]
    for i in interventions:
        data.append([
            i.vehicule.immatriculation,
            i.get_type_intervention_display(),
            i.date_intervention.strftime('%d/%m/%Y'),
            f"{i.cout}",
        ])

    table = Table(data)
    elements.append(table)

    doc.build(elements)
    _log_export('historique_pdf', request)
    return response


def historique_carburant_pdf(request):
    q = request.GET.get('q', '').strip()
    period = request.GET.get('period')
    start = request.GET.get('start')
    end = request.GET.get('end')

    def parse_date(value):
        if not value:
            return None
        try:
            return timezone.datetime.strptime(value, '%Y-%m-%d').date()
        except ValueError:
            return None

    start_date = parse_date(start)
    end_date = parse_date(end)
    today = timezone.localdate()
    if period == 'month':
        start_date = today - timedelta(days=30)
        end_date = today
    elif period == 'year':
        start_date = today - timedelta(days=365)
        end_date = today

    carburants = Carburant.objects.all().order_by('-date_utilisation')
    if q:
        carburants = carburants.filter(type_carburant__icontains=q)
    if start_date:
        carburants = carburants.filter(date_utilisation__gte=start_date)
    if end_date:
        carburants = carburants.filter(date_utilisation__lte=end_date)

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="historique_carburant.pdf"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>HISTORIQUE - CARBURANT</b>", styles['Title']))
    elements.append(Paragraph(f"Période : {start_date or '-'} → {end_date or '-'}", styles['Normal']))
    elements.append(Paragraph(f"Recherche : {q or 'Aucune'}", styles['Normal']))

    data = [['Type carburant', 'Date', 'Litres']]
    for c in carburants:
        data.append([
            c.type_carburant,
            c.date_utilisation.strftime('%d/%m/%Y'),
            f"{c.quantite_litre}",
        ])

    table = Table(data)
    elements.append(table)

    doc.build(elements)
    _log_export('historique_carburant_pdf', request)
    return response


def historique_huile_pdf(request):
    q = request.GET.get('q', '').strip()
    period = request.GET.get('period')
    start = request.GET.get('start')
    end = request.GET.get('end')

    def parse_date(value):
        if not value:
            return None
        try:
            return timezone.datetime.strptime(value, '%Y-%m-%d').date()
        except ValueError:
            return None

    start_date = parse_date(start)
    end_date = parse_date(end)
    today = timezone.localdate()
    if period == 'month':
        start_date = today - timedelta(days=30)
        end_date = today
    elif period == 'year':
        start_date = today - timedelta(days=365)
        end_date = today

    huiles = Huile.objects.all().order_by('-date')
    if q:
        huiles = huiles.filter(vehicule__icontains=q)
    if start_date:
        huiles = huiles.filter(date__gte=start_date)
    if end_date:
        huiles = huiles.filter(date__lte=end_date)

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="historique_huile.pdf"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>HISTORIQUE - HUILE</b>", styles['Title']))
    elements.append(Paragraph(f"Période : {start_date or '-'} → {end_date or '-'}", styles['Normal']))
    elements.append(Paragraph(f"Recherche : {q or 'Aucune'}", styles['Normal']))

    data = [['Véhicule', 'Motif', 'Date', 'Litres']]
    for h in huiles:
        data.append([
            h.vehicule,
            h.get_motif_display(),
            h.date.strftime('%d/%m/%Y'),
            f"{h.quantite_litre}",
        ])

    table = Table(data)
    elements.append(table)

    doc.build(elements)
    _log_export('historique_huile_pdf', request)
    return response


def historique_global_pdf(request):
    q = request.GET.get('q', '').strip()
    type_filter = request.GET.get('type', '').strip()
    period = request.GET.get('period')
    start = request.GET.get('start')
    end = request.GET.get('end')

    def parse_date(value):
        if not value:
            return None
        try:
            return timezone.datetime.strptime(value, '%Y-%m-%d').date()
        except ValueError:
            return None

    start_date = parse_date(start)
    end_date = parse_date(end)
    today = timezone.localdate()
    if period == 'month':
        start_date = today - timedelta(days=30)
        end_date = today
    elif period == 'year':
        start_date = today - timedelta(days=365)
        end_date = today

    interventions = Intervention.objects.all().order_by('-date_intervention')
    carburants = Carburant.objects.all().order_by('-date_utilisation')
    huiles = Huile.objects.all().order_by('-date')

    if type_filter:
        interventions = interventions.filter(type_intervention=type_filter)
    if q:
        interventions = interventions.filter(vehicule__immatriculation__icontains=q)
        carburants = carburants.filter(type_carburant__icontains=q)
        huiles = huiles.filter(vehicule__icontains=q)
    if start_date:
        interventions = interventions.filter(date_intervention__gte=start_date)
        carburants = carburants.filter(date_utilisation__gte=start_date)
        huiles = huiles.filter(date__gte=start_date)
    if end_date:
        interventions = interventions.filter(date_intervention__lte=end_date)
        carburants = carburants.filter(date_utilisation__lte=end_date)
        huiles = huiles.filter(date__lte=end_date)

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="historique_global.pdf"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>HISTORIQUE GLOBAL</b>", styles['Title']))
    elements.append(Paragraph(f"Période : {start_date or '-'} → {end_date or '-'}", styles['Normal']))
    elements.append(Paragraph(f"Recherche : {q or 'Aucune'}", styles['Normal']))

    elements.append(Paragraph("<b>Interventions</b>", styles['Heading3']))
    data_i = [['Véhicule', 'Type', 'Date', 'Coût']]
    for i in interventions:
        data_i.append([
            i.vehicule.immatriculation,
            i.get_type_intervention_display(),
            i.date_intervention.strftime('%d/%m/%Y'),
            f"{i.cout}",
        ])
    elements.append(Table(data_i))

    elements.append(Paragraph("<b>Carburant</b>", styles['Heading3']))
    data_c = [['Type carburant', 'Date', 'Litres']]
    for c in carburants:
        data_c.append([
            c.type_carburant,
            c.date_utilisation.strftime('%d/%m/%Y'),
            f"{c.quantite_litre}",
        ])
    elements.append(Table(data_c))

    elements.append(Paragraph("<b>Huile</b>", styles['Heading3']))
    data_h = [['Véhicule', 'Motif', 'Date', 'Litres']]
    for h in huiles:
        data_h.append([
            h.vehicule,
            h.get_motif_display(),
            h.date.strftime('%d/%m/%Y'),
            f"{h.quantite_litre}",
        ])
    elements.append(Table(data_h))

    doc.build(elements)
    _log_export('historique_global_pdf', request)
    return response


def historique_zip(request):
    q = request.GET.get('q', '').strip()
    type_filter = request.GET.get('type', '').strip()
    period = request.GET.get('period')
    start = request.GET.get('start')
    end = request.GET.get('end')

    def parse_date(value):
        if not value:
            return None
        try:
            return timezone.datetime.strptime(value, '%Y-%m-%d').date()
        except ValueError:
            return None

    start_date = parse_date(start)
    end_date = parse_date(end)
    today = timezone.localdate()
    if period == 'month':
        start_date = today - timedelta(days=30)
        end_date = today
    elif period == 'year':
        start_date = today - timedelta(days=365)
        end_date = today

    interventions = Intervention.objects.all().order_by('-date_intervention')
    carburants = Carburant.objects.all().order_by('-date_utilisation')
    huiles = Huile.objects.all().order_by('-date')

    if type_filter:
        interventions = interventions.filter(type_intervention=type_filter)
    if q:
        interventions = interventions.filter(vehicule__immatriculation__icontains=q)
        carburants = carburants.filter(type_carburant__icontains=q)
        huiles = huiles.filter(vehicule__icontains=q)
    if start_date:
        interventions = interventions.filter(date_intervention__gte=start_date)
        carburants = carburants.filter(date_utilisation__gte=start_date)
        huiles = huiles.filter(date__gte=start_date)
    if end_date:
        interventions = interventions.filter(date_intervention__lte=end_date)
        carburants = carburants.filter(date_utilisation__lte=end_date)
        huiles = huiles.filter(date__lte=end_date)

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        i_csv = io.StringIO()
        writer = csv.writer(i_csv)
        writer.writerow(['Véhicule', 'Type', 'Date', 'Coût'])
        for i in interventions:
            writer.writerow([
                i.vehicule.immatriculation,
                i.get_type_intervention_display(),
                i.date_intervention.strftime('%d/%m/%Y'),
                f"{i.cout}",
            ])
        zf.writestr('interventions.csv', i_csv.getvalue())

        c_csv = io.StringIO()
        writer = csv.writer(c_csv)
        writer.writerow(['Type carburant', 'Date', 'Litres'])
        for c in carburants:
            writer.writerow([
                c.type_carburant,
                c.date_utilisation.strftime('%d/%m/%Y'),
                f"{c.quantite_litre}",
            ])
        zf.writestr('carburant.csv', c_csv.getvalue())

        h_csv = io.StringIO()
        writer = csv.writer(h_csv)
        writer.writerow(['Véhicule', 'Motif', 'Date', 'Litres'])
        for h in huiles:
            writer.writerow([
                h.vehicule,
                h.get_motif_display(),
                h.date.strftime('%d/%m/%Y'),
                f"{h.quantite_litre}",
            ])
        zf.writestr('huile.csv', h_csv.getvalue())

    response = HttpResponse(zip_buffer.getvalue(), content_type='application/zip')
    response['Content-Disposition'] = 'attachment; filename="historique.zip"'
    _log_export('historique_zip', request)
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def historique_carburant_csv(request):
    q = request.GET.get('q', '').strip()
    period = request.GET.get('period')
    start = request.GET.get('start')
    end = request.GET.get('end')

    def parse_date(value):
        if not value:
            return None
        try:
            return timezone.datetime.strptime(value, '%Y-%m-%d').date()
        except ValueError:
            return None

    start_date = parse_date(start)
    end_date = parse_date(end)
    today = timezone.localdate()
    if period == 'month':
        start_date = today - timedelta(days=30)
        end_date = today
    elif period == 'year':
        start_date = today - timedelta(days=365)
        end_date = today

    qs = Carburant.objects.all().order_by('-date_utilisation')
    if q:
        qs = qs.filter(type_carburant__icontains=q)
    if start_date:
        qs = qs.filter(date_utilisation__gte=start_date)
    if end_date:
        qs = qs.filter(date_utilisation__lte=end_date)

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="historique_carburant.csv"'

    writer = csv.writer(response)
    writer.writerow(['Type carburant', 'Date', 'Litres'])
    for c in qs:
        writer.writerow([
            c.type_carburant,
            c.date_utilisation.strftime('%d/%m/%Y'),
            f"{c.quantite_litre}",
        ])
    _log_export('historique_carburant_csv', request)
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def historique_huile_csv(request):
    q = request.GET.get('q', '').strip()
    period = request.GET.get('period')
    start = request.GET.get('start')
    end = request.GET.get('end')

    def parse_date(value):
        if not value:
            return None
        try:
            return timezone.datetime.strptime(value, '%Y-%m-%d').date()
        except ValueError:
            return None

    start_date = parse_date(start)
    end_date = parse_date(end)
    today = timezone.localdate()
    if period == 'month':
        start_date = today - timedelta(days=30)
        end_date = today
    elif period == 'year':
        start_date = today - timedelta(days=365)
        end_date = today

    qs = Huile.objects.all().order_by('-date')
    if q:
        qs = qs.filter(vehicule__icontains=q)
    if start_date:
        qs = qs.filter(date__gte=start_date)
    if end_date:
        qs = qs.filter(date__lte=end_date)

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="historique_huile.csv"'

    writer = csv.writer(response)
    writer.writerow(['Véhicule', 'Motif', 'Date', 'Litres'])
    for h in qs:
        writer.writerow([
            h.vehicule,
            h.get_motif_display(),
            h.date.strftime('%d/%m/%Y'),
            f"{h.quantite_litre}",
        ])
    _log_export('historique_huile_csv', request)
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def historique_combined_pdf(request):
    q = request.GET.get('q', '').strip()
    type_filter = request.GET.get('type', '').strip()
    period = request.GET.get('period')
    start = request.GET.get('start')
    end = request.GET.get('end')

    def parse_date(value):
        if not value:
            return None
        try:
            return timezone.datetime.strptime(value, '%Y-%m-%d').date()
        except ValueError:
            return None

    start_date = parse_date(start)
    end_date = parse_date(end)
    today = timezone.localdate()
    if period == 'month':
        start_date = today - timedelta(days=30)
        end_date = today
    elif period == 'year':
        start_date = today - timedelta(days=365)
        end_date = today

    interventions = Intervention.objects.all()
    carburants = Carburant.objects.all()
    huiles = Huile.objects.all()

    if type_filter:
        interventions = interventions.filter(type_intervention=type_filter)
    if q:
        interventions = interventions.filter(vehicule__immatriculation__icontains=q)
        carburants = carburants.filter(type_carburant__icontains=q)
        huiles = huiles.filter(vehicule__icontains=q)
    if start_date:
        interventions = interventions.filter(date_intervention__gte=start_date)
        carburants = carburants.filter(date_utilisation__gte=start_date)
        huiles = huiles.filter(date__gte=start_date)
    if end_date:
        interventions = interventions.filter(date_intervention__lte=end_date)
        carburants = carburants.filter(date_utilisation__lte=end_date)
        huiles = huiles.filter(date__lte=end_date)

    i_daily = (
        interventions
        .annotate(day=F('date_intervention'))
        .values('day')
        .annotate(total=Count('id'))
        .order_by('day')
    )
    c_daily = (
        carburants
        .annotate(day=F('date_utilisation'))
        .values('day')
        .annotate(total=Sum('quantite_litre'))
        .order_by('day')
    )
    h_daily = (
        huiles
        .annotate(day=F('date'))
        .values('day')
        .annotate(total=Sum('quantite_litre'))
        .order_by('day')
    )

    combined = _combined_series(
        {r['day']: r['total'] or 0 for r in i_daily},
        {r['day']: r['total'] or 0 for r in c_daily},
        {r['day']: r['total'] or 0 for r in h_daily},
    )

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="historique_combine.pdf"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>HISTORIQUE - COMBINÉ</b>", styles['Title']))
    elements.append(Paragraph(f"Période : {start_date or '-'} → {end_date or '-'}", styles['Normal']))
    elements.append(Paragraph(f"Recherche : {q or 'Aucune'}", styles['Normal']))

    data = [['Jour', 'Interventions', 'Carburant (L)', 'Huile (L)']]
    for row in combined:
        data.append([
            row['label'],
            str(row['interventions']),
            f"{row['carburant']}",
            f"{row['huile']}",
        ])

    elements.append(Table(data))
    doc.build(elements)
    _log_export('historique_combined_pdf', request)
    return response


def _log_export(kind, request):
    try:
        log_path = settings.BASE_DIR / 'export_audit.log'
        line = f"{timezone.now().isoformat()} | {kind} | path={request.path} | params={dict(request.GET)}\n"
        with open(log_path, 'a', encoding='utf-8') as f:
            f.write(line)
    except Exception:
        pass


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def exports_log(request):
    type_filter = request.GET.get('type', '').strip()
    date_filter = request.GET.get('date', '').strip()
    page = request.GET.get('page', '1')
    try:
        page_num = max(int(page), 1)
    except ValueError:
        page_num = 1
    lines = []
    log_path = settings.BASE_DIR / 'export_audit.log'
    total_lines = 0
    file_size = 0
    if log_path.exists():
        file_size = os.path.getsize(log_path)
        with open(log_path, 'r', encoding='utf-8') as f:
            all_lines = f.readlines()
            total_lines = len(all_lines)
            for line in all_lines[-500:]:
                parts = [p.strip() for p in line.split('|')]
                if len(parts) < 4:
                    continue
                ts = parts[0]
                kind = parts[1]
                path = parts[2].replace('path=', '')
                params = parts[3].replace('params=', '')
                params = _mask_params(params)
                if type_filter and type_filter != kind:
                    continue
                if date_filter and not ts.startswith(date_filter):
                    continue
                lines.append({
                    'ts': ts,
                    'kind': kind,
                    'path': path,
                    'params': params,
                })

    total_count = len(lines)
    per_page = 20
    total_pages = max((total_count + per_page - 1) // per_page, 1)
    if page_num > total_pages:
        page_num = total_pages
    start = (page_num - 1) * per_page
    end = start + per_page
    paged_lines = lines[start:end]

    types = sorted({row['kind'] for row in lines}) if lines else []

    status = request.GET.get('status', '')
    error = request.GET.get('error', '')
    generated = request.GET.get('generated', '')
    read_only = getattr(settings, 'EXPORT_LOG_READ_ONLY', False)

    context = {
        'logs': paged_lines,
        'type_filter': type_filter,
        'date_filter': date_filter,
        'types': types,
        'page_num': page_num,
        'total_pages': total_pages,
        'total_lines': total_lines,
        'file_size': file_size,
        'status': status,
        'error': error,
        'generated': generated,
        'read_only': read_only,
    }
    return render(request, 'dashboard/exports_log.html', context)


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def exports_purge_log(request):
    date_filter = request.GET.get('date', '').strip()
    type_filter = request.GET.get('type', '').strip()
    user_filter = request.GET.get('user', '').strip()
    page = request.GET.get('page', '1')
    try:
        page_num = max(int(page), 1)
    except ValueError:
        page_num = 1

    lines = []
    log_path = settings.BASE_DIR / 'export_purge.log'
    if log_path.exists():
        with open(log_path, 'r', encoding='utf-8') as f:
            for line in f.readlines()[-500:]:
                parts = [p.strip() for p in line.split('|')]
                if len(parts) < 5:
                    continue
                ts = parts[0]
                kind = parts[1]
                user = parts[2].replace('user=', '')
                path = parts[3].replace('path=', '')
                params = parts[4].replace('params=', '')
                if type_filter and type_filter != kind:
                    continue
                if user_filter and user_filter not in user:
                    continue
                if date_filter and not ts.startswith(date_filter):
                    continue
                lines.append({
                    'ts': ts,
                    'kind': kind,
                    'user': user,
                    'path': path,
                    'params': params,
                })

    total_count = len(lines)
    per_page = 20
    total_pages = max((total_count + per_page - 1) // per_page, 1)
    if page_num > total_pages:
        page_num = total_pages
    start_idx = (page_num - 1) * per_page
    end_idx = start_idx + per_page
    paged_lines = lines[start_idx:end_idx]

    types = sorted({row['kind'] for row in lines}) if lines else []
    users = sorted({row['user'] for row in lines}) if lines else []

    context = {
        'logs': paged_lines,
        'date_filter': date_filter,
        'type_filter': type_filter,
        'user_filter': user_filter,
        'types': types,
        'users': users,
        'page_num': page_num,
        'total_pages': total_pages,
    }
    return render(request, 'dashboard/exports_purge_log.html', context)


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def exports_log_download(request):
    log_path = settings.BASE_DIR / 'export_audit.log'
    response = HttpResponse(content_type='text/plain')
    response['Content-Disposition'] = 'attachment; filename="export_audit.log"'
    if log_path.exists():
        with open(log_path, 'r', encoding='utf-8') as f:
            response.write(f.read())
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def exports_log_csv(request):
    type_filter = request.GET.get('type', '').strip()
    date_filter = request.GET.get('date', '').strip()
    log_path = settings.BASE_DIR / 'export_audit.log'

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="export_audit.csv"'

    writer = csv.writer(response)
    writer.writerow(['Date/Heure', 'Type', 'Chemin', 'Paramètres'])

    if log_path.exists():
        with open(log_path, 'r', encoding='utf-8') as f:
            for line in f.readlines():
                parts = [p.strip() for p in line.split('|')]
                if len(parts) < 4:
                    continue
                ts = parts[0]
                kind = parts[1]
                path = parts[2].replace('path=', '')
                params = parts[3].replace('params=', '')
                if type_filter and type_filter != kind:
                    continue
                if date_filter and not ts.startswith(date_filter):
                    continue
                writer.writerow([ts, kind, path, params])

    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def exports_log_purge(request):
    if getattr(settings, 'EXPORT_LOG_READ_ONLY', False):
        return redirect(f"{reverse('dashboard:exports_log')}?error=read_only")
    token = request.POST.get('token', '')
    token_hash = getattr(settings, 'EXPORT_LOG_TOKEN_HASH', '')
    if not token_hash:
        return redirect(f"{reverse('dashboard:exports_log')}?error=token_not_configured")
    computed = hashlib.sha256(token.encode('utf-8')).hexdigest()
    if computed != token_hash:
        return redirect(f"{reverse('dashboard:exports_log')}?error=token_invalid")

    log_path = settings.BASE_DIR / 'export_audit.log'
    max_lines = 10000
    if log_path.exists():
        with open(log_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        if len(lines) > max_lines:
            lines = lines[-max_lines:]
            with open(log_path, 'w', encoding='utf-8') as f:
                f.writelines(lines)
    _log_purge_action('purge_trim', request)
    return redirect(f"{reverse('dashboard:exports_log')}?status=purged")


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def exports_log_json(request):
    type_filter = request.GET.get('type', '').strip()
    date_filter = request.GET.get('date', '').strip()
    log_path = settings.BASE_DIR / 'export_audit.log'
    rows = []
    if log_path.exists():
        with open(log_path, 'r', encoding='utf-8') as f:
            for line in f.readlines():
                parts = [p.strip() for p in line.split('|')]
                if len(parts) < 4:
                    continue
                ts = parts[0]
                kind = parts[1]
                path = parts[2].replace('path=', '')
                params = parts[3].replace('params=', '')
                if type_filter and type_filter != kind:
                    continue
                if date_filter and not ts.startswith(date_filter):
                    continue
                rows.append({
                    'ts': ts,
                    'kind': kind,
                    'path': path,
                    'params': params,
                })
    return HttpResponse(json.dumps(rows, ensure_ascii=False), content_type='application/json')


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def exports_log_purge_all(request):
    if getattr(settings, 'EXPORT_LOG_READ_ONLY', False):
        return redirect(f"{reverse('dashboard:exports_log')}?error=read_only")
    token = request.POST.get('token', '')
    confirm = request.POST.get('confirm', '')
    code = request.POST.get('code', '').strip()
    token_hash = getattr(settings, 'EXPORT_LOG_TOKEN_HASH', '')
    if not token_hash:
        return redirect(f"{reverse('dashboard:exports_log')}?error=token_not_configured")
    computed = hashlib.sha256(token.encode('utf-8')).hexdigest()
    if computed != token_hash:
        return redirect(f"{reverse('dashboard:exports_log')}?error=token_invalid")
    if confirm != "DELETE":
        return redirect(f"{reverse('dashboard:exports_log')}?error=confirm_invalid")

    session_code = request.session.get('purge_code')
    session_ts = request.session.get('purge_code_ts')
    if not session_code or not session_ts:
        return redirect(f"{reverse('dashboard:exports_log')}?error=code_missing")
    try:
        ts = timezone.datetime.fromisoformat(session_ts)
    except ValueError:
        return redirect(f"{reverse('dashboard:exports_log')}?error=code_invalid")
    if timezone.now() - ts > timedelta(minutes=10):
        return redirect(f"{reverse('dashboard:exports_log')}?error=code_expired")
    if code != session_code:
        return redirect(f"{reverse('dashboard:exports_log')}?error=code_invalid")

    log_path = settings.BASE_DIR / 'export_audit.log'
    if log_path.exists():
        with open(log_path, 'w', encoding='utf-8') as f:
            f.write("")
    _log_purge_action('purge_all', request)
    return redirect(f"{reverse('dashboard:exports_log')}?status=purged_all")


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def exports_log_generate_token(request):
    new_token = request.POST.get('new_token', '')
    if not new_token:
        return redirect(f"{reverse('dashboard:exports_log')}?error=token_empty")
    token_hash = hashlib.sha256(new_token.encode('utf-8')).hexdigest()
    return redirect(f"{reverse('dashboard:exports_log')}?generated={token_hash}")


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def exports_log_send_code(request):
    if getattr(settings, 'EXPORT_LOG_READ_ONLY', False):
        return redirect(f"{reverse('dashboard:exports_log')}?error=read_only")
    user = request.user
    if not user.email:
        return redirect(f"{reverse('dashboard:exports_log')}?error=no_email")

    code = f"{secrets.randbelow(1000000):06d}"
    request.session['purge_code'] = code
    request.session['purge_code_ts'] = timezone.now().isoformat()

    try:
        send_mail(
            subject="Code de confirmation - Purge exports",
            message=f"Votre code de confirmation est : {code}",
            from_email=None,
            recipient_list=[user.email],
            fail_silently=False,
        )
    except Exception:
        return redirect(f"{reverse('dashboard:exports_log')}?error=email_failed")

    return redirect(f"{reverse('dashboard:exports_log')}?status=code_sent")


def _log_purge_action(kind, request):
    try:
        log_path = settings.BASE_DIR / 'export_purge.log'
        line = f"{timezone.now().isoformat()} | {kind} | user={request.user} | path={request.path} | params={dict(request.GET)}\n"
        with open(log_path, 'a', encoding='utf-8') as f:
            f.write(line)
    except Exception:
        pass


def _mask_params(params):
    lowered = params.lower()
    if 'token' not in lowered and 'password' not in lowered:
        return params
    parts = []
    for item in params.split(','):
        if 'token' in item.lower() or 'password' in item.lower():
            key = item.split(':')[0] if ':' in item else 'secret'
            parts.append(f"{key}: ***")
        else:
            parts.append(item)
    return ','.join(parts)


def _public_token_valid(request):
    expected = getattr(settings, 'PUBLIC_DASHBOARD_TOKEN', '')
    token = request.GET.get('token', '').strip()
    if not expected:
        return False
    return secrets.compare_digest(token, expected)


def public_status(request):
    if not _public_token_valid(request):
        return HttpResponseForbidden("Acces refuse.")

    token = request.GET.get('token', '').strip()
    vehicules = Vehicule.objects.all()
    interventions = Intervention.objects.all()
    today = timezone.localdate()
    interventions_actives = interventions.filter(date_intervention__gte=today)
    type_filter = request.GET.get('type', '').strip()
    date_filter = request.GET.get('date', '').strip()
    parsed_date = None
    start_filter = request.GET.get('start', '').strip()
    end_filter = request.GET.get('end', '').strip()
    start_date = None
    end_date = None
    if date_filter:
        try:
            parsed_date = timezone.datetime.strptime(date_filter, '%Y-%m-%d').date()
        except ValueError:
            parsed_date = None
    if start_filter:
        try:
            start_date = timezone.datetime.strptime(start_filter, '%Y-%m-%d').date()
        except ValueError:
            start_date = None
    if end_filter:
        try:
            end_date = timezone.datetime.strptime(end_filter, '%Y-%m-%d').date()
        except ValueError:
            end_date = None
    if type_filter in dict(Intervention.TYPE_CHOICES):
        interventions_actives = interventions_actives.filter(type_intervention=type_filter)
    if parsed_date:
        interventions_actives = interventions_actives.filter(date_intervention=parsed_date)
    else:
        if start_date:
            interventions_actives = interventions_actives.filter(date_intervention__gte=start_date)
        if end_date:
            interventions_actives = interventions_actives.filter(date_intervention__lte=end_date)

    vehicules_maintenance = vehicules.filter(
        interventions__type_intervention='Maintenance',
        interventions__date_intervention__gte=today,
    ).distinct()
    vehicules_panne = vehicules.filter(
        interventions__type_intervention='Reparation',
        interventions__date_intervention__gte=today,
    ).distinct()
    vehicules_disponibles = vehicules.exclude(
        interventions__type_intervention__in=['Maintenance', 'Reparation'],
        interventions__date_intervention__gte=today,
    ).distinct()

    interventions_prevues = interventions_actives.order_by('date_intervention')[:50]
    urgent_limit = today + timedelta(days=2)
    urgent_ids = set(
        interventions_actives.filter(date_intervention__lte=urgent_limit).values_list('id', flat=True)
    )

    public_link = request.build_absolute_uri()

    context = {
        'vehicules_disponibles': vehicules_disponibles,
        'vehicules_maintenance': vehicules_maintenance,
        'vehicules_panne': vehicules_panne,
        'interventions_prevues': interventions_prevues,
        'type_choices': Intervention.TYPE_CHOICES,
        'selected_type': type_filter,
        'selected_date': date_filter,
        'selected_start': start_filter,
        'selected_end': end_filter,
        'public_link': public_link,
        'is_tv': request.GET.get('tv', '').strip() == '1',
        'urgent_ids': urgent_ids,
    }
    return render(request, 'dashboard/public_status.html', context)


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def public_link(request):
    token = getattr(settings, 'PUBLIC_DASHBOARD_TOKEN', '')
    if not token:
        return JsonResponse({'error': 'token_not_configured'}, status=400)
    url = request.build_absolute_uri(reverse('dashboard:public_status'))
    return JsonResponse({'url': f"{url}?token={token}"})


def public_qr(request):
    expected = getattr(settings, 'PUBLIC_DASHBOARD_TOKEN', '')
    token = request.GET.get('token', '').strip()
    if not expected or not token or not secrets.compare_digest(token, expected):
        return HttpResponseForbidden("Acces refuse.")
    target = request.GET.get('target', '').strip()
    if not target:
        base_url = request.build_absolute_uri(reverse('dashboard:public_status'))
        target = f"{base_url}?token={token}"
    try:
        import qrcode
        from qrcode.image.svg import SvgImage
    except Exception:
        return HttpResponse("QRCode indisponible (dependance manquante).", status=503)
    img = qrcode.make(target, image_factory=SvgImage)
    response = HttpResponse(content_type='image/svg+xml')
    img.save(response)
    return response


def public_status_pdf(request):
    if not _public_token_valid(request):
        return HttpResponseForbidden("Acces refuse.")

    token = request.GET.get('token', '').strip()
    interventions = Intervention.objects.all()
    today = timezone.localdate()
    interventions_actives = interventions.filter(date_intervention__gte=today)
    type_filter = request.GET.get('type', '').strip()
    date_filter = request.GET.get('date', '').strip()
    parsed_date = None
    start_filter = request.GET.get('start', '').strip()
    end_filter = request.GET.get('end', '').strip()
    start_date = None
    end_date = None
    if date_filter:
        try:
            parsed_date = timezone.datetime.strptime(date_filter, '%Y-%m-%d').date()
        except ValueError:
            parsed_date = None
    if start_filter:
        try:
            start_date = timezone.datetime.strptime(start_filter, '%Y-%m-%d').date()
        except ValueError:
            start_date = None
    if end_filter:
        try:
            end_date = timezone.datetime.strptime(end_filter, '%Y-%m-%d').date()
        except ValueError:
            end_date = None
    if type_filter in dict(Intervention.TYPE_CHOICES):
        interventions_actives = interventions_actives.filter(type_intervention=type_filter)
    if parsed_date:
        interventions_actives = interventions_actives.filter(date_intervention=parsed_date)
    else:
        if start_date:
            interventions_actives = interventions_actives.filter(date_intervention__gte=start_date)
        if end_date:
            interventions_actives = interventions_actives.filter(date_intervention__lte=end_date)

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="etat_flotte_public.pdf"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>ETAT FLOTTE - PUBLIC</b>", styles['Title']))
    elements.append(Paragraph(f"Date export : {timezone.now().strftime('%d/%m/%Y %H:%M')}", styles['Normal']))
    elements.append(Paragraph(f"Filtre type : {type_filter or 'Tous'}", styles['Normal']))
    elements.append(Paragraph(f"Date exacte : {date_filter or '-'}", styles['Normal']))
    elements.append(Paragraph(f"Periode : {start_filter or '-'} -> {end_filter or '-'}", styles['Normal']))

    data = [['Vehicule', 'Type', 'Date', 'Description']]
    for i in interventions_actives.order_by('date_intervention')[:200]:
        data.append([
            i.vehicule.immatriculation,
            i.get_type_intervention_display(),
            i.date_intervention.strftime('%d/%m/%Y'),
            i.description,
        ])
    elements.append(Table(data))
    doc.build(elements)
    return response


def _get_tracking_access():
    access = TrackingAccess.objects.first()
    if not access:
        access = TrackingAccess.objects.create(
            share_token=secrets.token_urlsafe(24),
            allow_shared_view=False,
        )
    return access


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def tracking_map(request):
    access = _get_tracking_access()
    form = TrackerForm()
    if request.method == 'POST':
        form = TrackerForm(request.POST)
        if form.is_valid():
            tracker = form.save(commit=False)
            tracker.token = secrets.token_urlsafe(24)
            tracker.save()
            return redirect('dashboard:tracking_map')

    trackers = Tracker.objects.select_related('vehicule').order_by('name')
    tracker_rows = []
    for tracker in trackers:
        pos = tracker.positions.order_by('-recorded_at', '-id').first()
        tracker_rows.append({
            'tracker': tracker,
            'position': pos,
        })

    share_link = request.build_absolute_uri(
        reverse('dashboard:tracking_map_shared')
    ) + f"?token={access.share_token}"
    device_base = request.build_absolute_uri(reverse('dashboard:tracking_device'))

    context = {
        'trackers': trackers,
        'tracker_rows': tracker_rows,
        'form': form,
        'share_link': share_link,
        'share_enabled': access.allow_shared_view,
        'device_base': device_base,
    }
    return render(request, 'dashboard/tracking_map.html', context)


def tracking_map_shared(request):
    access = _get_tracking_access()
    token = request.GET.get('token', '').strip()
    if not access.allow_shared_view or not token or not secrets.compare_digest(token, access.share_token):
        return HttpResponseForbidden("Acces refuse.")
    return render(request, 'dashboard/tracking_map_shared.html', {
        'share_token': token,
    })


@login_required
@user_passes_test(_staff_only, login_url='/login/')
@require_POST
def tracking_share_toggle(request):
    access = _get_tracking_access()
    access.allow_shared_view = not access.allow_shared_view
    access.save(update_fields=['allow_shared_view', 'updated_at'])
    return redirect('dashboard:tracking_map')


@csrf_exempt
@require_POST
def tracking_ping(request):
    token = request.POST.get('token') or request.headers.get('X-Tracker-Token') or ''
    token = token.strip()
    if not token:
        return JsonResponse({'error': 'token_required'}, status=400)
    tracker = Tracker.objects.filter(token=token).first()
    if not tracker or not tracker.is_active:
        return JsonResponse({'error': 'invalid_token'}, status=403)

    def _get_float(key):
        value = request.POST.get(key)
        if value is None:
            return None
        try:
            return float(value)
        except ValueError:
            return None

    lat = _get_float('lat')
    lon = _get_float('lon')
    if lat is None or lon is None:
        return JsonResponse({'error': 'lat_lon_required'}, status=400)

    accuracy = _get_float('accuracy')
    speed = _get_float('speed')
    heading = _get_float('heading')
    ts = request.POST.get('timestamp')
    recorded_at = timezone.now()
    if ts:
        try:
            recorded_at = timezone.datetime.fromisoformat(ts)
            if timezone.is_naive(recorded_at):
                recorded_at = timezone.make_aware(recorded_at)
        except ValueError:
            recorded_at = timezone.now()

    Position.objects.create(
        tracker=tracker,
        latitude=lat,
        longitude=lon,
        accuracy=accuracy,
        speed=speed,
        heading=heading,
        recorded_at=recorded_at,
    )
    return JsonResponse({'status': 'ok'})


def _positions_payload():
    payload = []
    for tracker in Tracker.objects.select_related('vehicule').order_by('name'):
        pos = tracker.positions.order_by('-recorded_at', '-id').first()
        payload.append({
            'id': tracker.id,
            'name': tracker.name,
            'vehicule': tracker.vehicule.immatriculation,
            'lat': pos.latitude if pos else None,
            'lon': pos.longitude if pos else None,
            'accuracy': pos.accuracy if pos else None,
            'speed': pos.speed if pos else None,
            'heading': pos.heading if pos else None,
            'recorded_at': pos.recorded_at.isoformat() if pos else None,
            'is_active': tracker.is_active,
        })
    return payload


def tracking_positions(request):
    access = _get_tracking_access()
    token = request.GET.get('token', '').strip()
    if request.user.is_authenticated and request.user.is_staff:
        return JsonResponse({'trackers': _positions_payload()})
    if access.allow_shared_view and token and secrets.compare_digest(token, access.share_token):
        return JsonResponse({'trackers': _positions_payload()})
    return JsonResponse({'error': 'forbidden'}, status=403)


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def tracking_history(request):
    tracker_id = request.GET.get('tracker_id')
    if not tracker_id:
        return JsonResponse({'error': 'tracker_id_required'}, status=400)
    try:
        tracker_id = int(tracker_id)
    except ValueError:
        return JsonResponse({'error': 'tracker_id_invalid'}, status=400)

    start = request.GET.get('start', '').strip()
    end = request.GET.get('end', '').strip()
    qs = Position.objects.filter(tracker_id=tracker_id)
    if start:
        try:
            start_dt = timezone.datetime.strptime(start, '%Y-%m-%d').date()
            qs = qs.filter(recorded_at__date__gte=start_dt)
        except ValueError:
            pass
    if end:
        try:
            end_dt = timezone.datetime.strptime(end, '%Y-%m-%d').date()
            qs = qs.filter(recorded_at__date__lte=end_dt)
        except ValueError:
            pass

    qs = qs.order_by('-recorded_at')[:300]
    points = [
        {
            'lat': p.latitude,
            'lon': p.longitude,
            'recorded_at': p.recorded_at.isoformat(),
            'speed': p.speed,
            'accuracy': p.accuracy,
        }
        for p in qs
    ]
    return JsonResponse({'points': points})


def tracking_device(request):
    token = request.GET.get('token', '').strip()
    tracker = Tracker.objects.filter(token=token, is_active=True).select_related('vehicule').first()
    if not tracker:
        return HttpResponseForbidden("Acces refuse.")
    return render(request, 'dashboard/tracking_device.html', {
        'tracker': tracker,
        'token': token,
    })
