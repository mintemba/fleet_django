from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import HttpResponse
from django.db.models import Sum
from django.utils.timezone import now
from django.conf import settings
from django.utils import timezone
import calendar
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

from .forms import HuileForm
from .models import Huile, SuiviHuile, StockHuile
from .utils import generer_rapport_huile_pdf


def _staff_only(user):
    return user.is_staff


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def ajouter_huile(request):
    if request.method == 'POST':
        form = HuileForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('huile:liste_huile')
    else:
        form = HuileForm()

    return render(request, 'huile/ajouter.html', {'form': form})
@login_required
@user_passes_test(_staff_only, login_url='/login/')
def liste_huile(request):
    error = ''
    low_stock = False
    low_stock_threshold = 10
    if request.method == 'POST':
        month_label = request.POST.get('month_label', '').strip()
        qte_achetee_global = request.POST.get('qte_achetee_global', '').strip()
        ancien_stock_global = request.POST.get('ancien_stock_global', '').strip()
        nouveau_stock_global = request.POST.get('nouveau_stock_global', '').strip()

        rows = zip(
            request.POST.getlist('immatriculation'),
            request.POST.getlist('vidange_reguliere'),
            request.POST.getlist('vidange_reparation'),
            request.POST.getlist('complement_niveau'),
        )
        total_utilise = 0.0
        parsed_rows = []

        def _parse_float(value):
            value = (value or '').strip()
            if value == '':
                return None
            try:
                return float(value.replace(',', '.'))
            except ValueError:
                raise ValueError('Valeur numérique invalide')

        try:
            for (
                immatriculation,
                vidange_reguliere,
                vidange_reparation,
                complement_niveau,
            ) in rows:
                if not (immatriculation or vidange_reguliere or vidange_reparation or complement_niveau or qte_achetee_global or ancien_stock_global or nouveau_stock_global):
                    continue
                vr_val = _parse_float(vidange_reguliere)
                vrep_val = _parse_float(vidange_reparation)
                comp_val = _parse_float(complement_niveau)
                has_litres = (vr_val is not None or vrep_val is not None or comp_val is not None)
                if has_litres and not immatriculation:
                    error = "Immatriculation obligatoire quand des litres sont saisis."
                    break
                row_total = sum(v for v in [vr_val, vrep_val, comp_val] if v is not None)
                total_utilise += row_total
                parsed_rows.append({
                    'immatriculation': immatriculation,
                    'vidange_reguliere': vr_val,
                    'vidange_reparation': vrep_val,
                    'complement_niveau': comp_val,
                    'qte_utilisee': row_total if (vr_val is not None or vrep_val is not None or comp_val is not None) else None,
                })
        except ValueError:
            error = "Saisissez uniquement des litres (ex: 2.5) dans les colonnes de vidange."
            parsed_rows = []

        if error:
            pass
        else:
            try:
                ancien_val = _parse_float(ancien_stock_global) or 0.0
                achetee_val = _parse_float(qte_achetee_global) or 0.0
            except ValueError:
                error = "Saisissez uniquement des litres (ex: 2.5) dans les champs de stock."
                ancien_val = 0.0
                achetee_val = 0.0

            if not error:
                nouveau_calc = ancien_val + achetee_val - total_utilise
                if nouveau_calc < 0:
                    error = "Le nouveau stock ne peut pas être négatif."
                else:
                    StockHuile.objects.create(
                        month_label=month_label or "Mois non défini",
                        qte_achetee=achetee_val if qte_achetee_global else None,
                        ancien_stock=ancien_val if ancien_stock_global else None,
                        nouveau_stock=nouveau_calc,
                    )
                    for item in parsed_rows:
                        SuiviHuile.objects.create(
                            month_label=month_label or "Mois non défini",
                            immatriculation=item['immatriculation'],
                            vidange_reguliere=item['vidange_reguliere'],
                            vidange_reparation=item['vidange_reparation'],
                            complement_niveau=item['complement_niveau'],
                            qte_utilisee=item['qte_utilisee'],
                        )
                    if nouveau_calc < low_stock_threshold:
                        low_stock = True
                    return redirect('huile:liste_huile')
    huiles = Huile.objects.all().order_by('-date')
    selected_month = request.GET.get('month', '').strip()
    suivis_qs = SuiviHuile.objects.all().order_by('-created_at')
    if selected_month:
        suivis_qs = suivis_qs.filter(month_label=selected_month)
    suivis = list(suivis_qs[:200])
    dernier_stock = StockHuile.objects.order_by('-created_at').first()
    stock_map = {}
    for stock in StockHuile.objects.order_by('-created_at'):
        if stock.month_label not in stock_map:
            stock_map[stock.month_label] = stock
    suivis_rows = [
        {'row': row, 'stock': stock_map.get(row.month_label)}
        for row in suivis
    ]

    total_litres = huiles.aggregate(
        total=Sum('quantite_litre')
    )['total'] or 0

    month_labels = [
        'Janvier 2026', 'FÃ©vrier 2026', 'Mars 2026', 'Avril 2026',
        'Mai 2026', 'Juin 2026', 'Juillet 2026', 'AoÃ»t 2026',
        'Septembre 2026', 'Octobre 2026', 'Novembre 2026', 'DÃ©cembre 2026',
    ]
    return render(request, 'huile/liste.html', {
        'huiles': huiles,
        'total_litres': total_litres,
        'suivis': suivis_rows,
        'dernier_stock': dernier_stock,
        'current_month_label': timezone.localdate().strftime('%B %Y').capitalize(),
        'selected_month': selected_month,
        'month_labels': month_labels,
        'error': error,
        'low_stock': low_stock,
        'low_stock_threshold': low_stock_threshold,
    })


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def suivi_export_excel(request):
    month = request.GET.get('month', '').strip()
    qs = SuiviHuile.objects.all().order_by('created_at')
    if month:
        qs = qs.filter(month_label=month)
    return _export_excel_like_template(qs, month)


def _export_excel_like_template(qs, month_label):
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="suivi_huile_modele.xlsx"'

    wb = Workbook()
    ws = wb.active
    ws.title = month_label or 'Suivi Huile'

    def _normalize_label(label):
        if not label:
            return ''
        fixes = {
            'Ã©': 'é',
            'Ã¨': 'è',
            'Ãª': 'ê',
            'Ã«': 'ë',
            'Ã ': 'à',
            'Ã¢': 'â',
            'Ã®': 'î',
            'Ã¯': 'ï',
            'Ã´': 'ô',
            'Ã»': 'û',
            'Ã§': 'ç',
        }
        for bad, good in fixes.items():
            label = label.replace(bad, good)
        return label

    def _strip_accents(text):
        if not text:
            return ''
        return (text.replace('É', 'E')
                    .replace('È', 'E')
                    .replace('Ê', 'E')
                    .replace('Ë', 'E')
                    .replace('À', 'A')
                    .replace('Â', 'A')
                    .replace('Ä', 'A')
                    .replace('Î', 'I')
                    .replace('Ï', 'I')
                    .replace('Ô', 'O')
                    .replace('Ö', 'O')
                    .replace('Û', 'U')
                    .replace('Ü', 'U')
                    .replace('Ç', 'C')
                    .replace('é', 'e')
                    .replace('è', 'e')
                    .replace('ê', 'e')
                    .replace('ë', 'e')
                    .replace('à', 'a')
                    .replace('â', 'a')
                    .replace('ä', 'a')
                    .replace('î', 'i')
                    .replace('ï', 'i')
                    .replace('ô', 'o')
                    .replace('ö', 'o')
                    .replace('û', 'u')
                    .replace('ü', 'u')
                    .replace('ç', 'c'))

    def _month_context(label):
        label = _normalize_label(label)
        if not label:
            return None
        parts = label.split()
        if len(parts) < 2:
            return None
        month_raw = parts[0].capitalize()
        try:
            year = int(parts[1])
        except (ValueError, TypeError):
            return None
        months = [
            'Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin',
            'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre',
        ]
        month_lookup = {m.lower(): i for i, m in enumerate(months)}
        month_index = month_lookup.get(month_raw.lower())
        if month_index is None and month_raw.lower() == 'aout':
            month_index = month_lookup.get('août')
        if month_index is None:
            return None
        prev_index = (month_index - 1) % 12
        prev_year = year - 1 if month_index == 0 else year
        current_label = f"{months[month_index]} {year}"
        prev_label = f"{months[prev_index]} {prev_year}"
        return {
            'current': current_label,
            'previous': prev_label,
            'month_index': month_index + 1,
            'year': year,
        }

    header_font = Font(bold=True)
    title_font = Font(bold=True, size=12)
    center = Alignment(horizontal='center', vertical='center', wrap_text=True)
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin'),
    )
    fill = PatternFill("solid", fgColor="E8EEF7")
    title_fill = PatternFill("solid", fgColor="D9E2F3")

    title = "SUIVI  DE L'UTILISATION DES HUILES A MOTEUR SUPER & DIESEL"
    ctx = _month_context(month_label)
    if ctx:
        last_day = calendar.monthrange(ctx['year'], ctx['month_index'])[1]
        title = f"{title} DU 01-{ctx['month_index']:02d} AU {last_day:02d}-{ctx['month_index']:02d}-{ctx['year']}"

    ws.merge_cells('B1:I1')
    ws['B1'] = title
    ws['B1'].font = title_font
    ws['B1'].alignment = center
    ws['B1'].fill = title_fill

    ws['B3'] = "N° IMMATRICULATION"
    ws['C3'] = "TYPE DE VIDANGE"
    ws['F3'] = "QTE UTILISEE"
    ws['G3'] = "QTE ACHETEE\nLIVREE"
    if ctx:
        ws['H3'] = f"ANCIEN STOCK\nDE {_strip_accents(ctx['previous']).upper()}"
        ws['I3'] = f"NOUVEAU STOCK\nDE {_strip_accents(ctx['current']).upper()}"
    else:
        ws['H3'] = "ANCIEN STOCK"
        ws['I3'] = "NOUVEAU STOCK"

    ws.merge_cells('C3:E3')
    ws['C4'] = "VIDANGE \nREGULIERE"
    ws['D4'] = "VIDANGE APRES\n REPARATION"
    ws['E4'] = "COMPLEMENT \nDE NIVEAU"

    for cell in ['B3', 'C3', 'F3', 'G3', 'H3', 'I3', 'C4', 'D4', 'E4']:
        ws[cell].font = header_font
        ws[cell].alignment = center
        ws[cell].fill = fill

    ws.merge_cells('B3:B4')
    ws.merge_cells('F3:F4')
    ws.merge_cells('G3:G4')
    ws.merge_cells('H3:H4')
    ws.merge_cells('I3:I4')

    row_start = 5
    min_data_rows = 21
    data_rows = max(min_data_rows, qs.count())
    total_row = row_start + data_rows

    stock = StockHuile.objects.filter(month_label=month_label).order_by('-created_at').first() if month_label else None

    row_idx = row_start
    for entry in qs:
        if row_idx >= total_row:
            break
        ws[f'B{row_idx}'] = entry.immatriculation
        ws[f'C{row_idx}'] = entry.vidange_reguliere
        ws[f'D{row_idx}'] = entry.vidange_reparation
        ws[f'E{row_idx}'] = entry.complement_niveau
        ws[f'F{row_idx}'] = f"=SUM(C{row_idx}:E{row_idx})"
        row_idx += 1

    while row_idx < total_row:
        ws[f'B{row_idx}'] = ''
        ws[f'C{row_idx}'] = ''
        ws[f'D{row_idx}'] = ''
        ws[f'E{row_idx}'] = ''
        ws[f'F{row_idx}'] = f"=SUM(C{row_idx}:E{row_idx})"
        row_idx += 1

    ws.merge_cells(f'G{row_start}:G{total_row - 1}')
    ws.merge_cells(f'H{row_start}:H{total_row - 1}')
    ws.merge_cells(f'I{row_start}:I{total_row - 1}')
    if stock:
        ws[f'G{row_start}'] = stock.qte_achetee
        ws[f'H{row_start}'] = stock.ancien_stock
        ws[f'I{row_start}'] = f"=(G{total_row}+H{row_start})-F{total_row}"

    ws[f'B{total_row}'] = 'TOTAL'
    ws[f'C{total_row}'] = f"=SUM(C{row_start}:C{total_row - 1})"
    ws[f'D{total_row}'] = f"=SUM(D{row_start}:D{total_row - 1})"
    ws[f'E{total_row}'] = f"=SUM(E{row_start}:E{total_row - 1})"
    ws[f'F{total_row}'] = f"=SUM(F{row_start}:F{total_row - 1})"
    ws[f'G{total_row}'] = f"=G{row_start}"
    ws[f'I{total_row}'] = f"=I{row_start}"

    max_row = total_row
    for r in range(3, max_row + 1):
        for c in range(2, 10):
            ws.cell(row=r, column=c).border = border

    for col, width in zip(
        ['B', 'C', 'D', 'E', 'F', 'G', 'H', 'I'],
        [27.45, 16.73, 20.82, 24.0, 18.45, 18.18, 24.54, 22.73],
    ):
        ws.column_dimensions[col].width = width

    wb.save(response)
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def suivi_export_pdf(request):
    month = request.GET.get('month', '').strip()
    qs = SuiviHuile.objects.all().order_by('created_at')
    if month:
        qs = qs.filter(month_label=month)
    stock_map = {}
    for stock in StockHuile.objects.order_by('-created_at'):
        if stock.month_label not in stock_map:
            stock_map[stock.month_label] = stock

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename=\"suivi_huile.pdf\"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    title = "Suivi des huiles Ã  moteur"
    if month:
        title += f" - {month}"
    elements.append(Paragraph(title, styles['Title']))

    data = [[
        'Mois', 'Immatriculation', 'Vidange rÃ©guliÃ¨re', 'Vidange rÃ©paration',
        'ComplÃ©ment niveau', 'QtÃ© utilisÃ©e', 'QtÃ© achetÃ©e', 'Ancien stock',
        'Nouveau stock', 'Saisi le'
    ]]
    for row in qs:
        stock = stock_map.get(row.month_label)
        data.append([
            row.month_label,
            row.immatriculation,
            row.vidange_reguliere,
            row.vidange_reparation,
            row.complement_niveau,
            row.qte_utilisee or '',
            stock.qte_achetee if stock else '',
            stock.ancien_stock if stock else '',
            stock.nouveau_stock if stock else '',
            row.created_at.strftime('%d/%m/%Y %H:%M'),
        ])
    table = Table(data, repeatRows=1)
    elements.append(table)
    doc.build(elements)
    return response
@login_required
@user_passes_test(_staff_only, login_url='/login/')
def rapport_huile_pdf(request):
    response = generer_rapport_huile_pdf(request)
    _log_export('huile_pdf', request)
    return response


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def huile_update(request, pk):
    huile = get_object_or_404(Huile, pk=pk)
    if request.method == 'POST':
        form = HuileForm(request.POST, instance=huile)
        if form.is_valid():
            form.save()
            return redirect('huile:liste_huile')
    else:
        form = HuileForm(instance=huile)
    return render(request, 'huile/modifier.html', {'form': form, 'huile': huile})


@login_required
@user_passes_test(_staff_only, login_url='/login/')
@require_POST
def huile_delete(request, pk):
    huile = get_object_or_404(Huile, pk=pk)
    huile.delete()
    return redirect('huile:liste_huile')


@login_required
@user_passes_test(_staff_only, login_url='/login/')
@require_POST
def suivi_delete(request, pk):
    suivi = get_object_or_404(SuiviHuile, pk=pk)
    suivi.delete()
    return redirect('huile:liste_huile')


def _log_export(kind, request):
    try:
        log_path = settings.BASE_DIR / 'export_audit.log'
        line = f"{timezone.now().isoformat()} | {kind} | path={request.path} | params={dict(request.GET)}\n"
        with open(log_path, 'a', encoding='utf-8') as f:
            f.write(line)
    except Exception:
        pass











