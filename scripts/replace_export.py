from pathlib import Path
path = Path(r"D:\fleet_django\huile\views.py")
text = path.read_text(encoding='utf-8', errors='ignore')
start = text.find('def suivi_export_excel')
end = text.find('def suivi_export_pdf', start)
if start == -1 or end == -1:
    raise SystemExit('function markers not found')

new_block = '''def suivi_export_excel(request):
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

    title = "SUIVI  DE L'UTILISATION DES HUILES A MOTEUR SUPER & DIESEL"
    if month_label:
        title = f"{title} DU MOIS DE {month_label.upper()}"

    ws.merge_cells('B1:I1')
    ws['B1'] = title
    ws['B1'].font = title_font
    ws['B1'].alignment = center

    ws['B3'] = "N° IMMATRICULATION"
    ws['C3'] = "TYPE DE VIDANGE"
    ws['F3'] = "QTE UTILISEE"
    ws['G3'] = "QTE ACHETEE\nLIVREE"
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
    row_idx = row_start

    stock = StockHuile.objects.filter(month_label=month_label).order_by('-created_at').first() if month_label else None

    for entry in qs:
        ws[f'B{row_idx}'] = entry.immatriculation
        ws[f'C{row_idx}'] = entry.vidange_reguliere
        ws[f'D{row_idx}'] = entry.vidange_reparation
        ws[f'E{row_idx}'] = entry.complement_niveau
        ws[f'F{row_idx}'] = entry.qte_utilisee
        ws[f'G{row_idx}'] = stock.qte_achetee if stock else None
        ws[f'H{row_idx}'] = stock.ancien_stock if stock else None
        ws[f'I{row_idx}'] = stock.nouveau_stock if stock else None
        row_idx += 1

    max_row = max(row_idx - 1, row_start)
    for r in range(3, max_row + 1):
        for c in range(2, 10):
            ws.cell(row=r, column=c).border = border

    for col, width in zip(['B', 'C', 'D', 'E', 'F', 'G', 'H', 'I'], [22, 16, 18, 18, 12, 16, 16, 16]):
        ws.column_dimensions[col].width = width

    wb.save(response)
    return response


'''

text = text[:start] + new_block + text[end:]
path.write_text(text, encoding='utf-8')
print('updated')
