from io import BytesIO
from decimal import Decimal
from datetime import date,datetime
from xml.sax.saxutils import escape
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4,landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle

def excel(title, headers, rows):
    wb=Workbook(); ws=wb.active; ws.title="HBD Report"
    ws.append([title]); ws.merge_cells(start_row=1,start_column=1,end_row=1,end_column=len(headers))
    ws["A1"].font=Font(size=16,bold=True,color="173247")
    ws.append(headers)
    for cell in ws[2]:
        cell.fill=PatternFill("solid",fgColor="173247");cell.font=Font(color="FFFFFF",bold=True)
    for row in rows:
        ws.append([v.replace(tzinfo=None) if isinstance(v,datetime) else float(v) if isinstance(v,Decimal) else v for v in row])
        for cell in ws[ws.max_row]:
            if isinstance(cell.value,str): cell.data_type="s"
            if isinstance(cell.value,(int,float)): cell.number_format='#,##0.00;[Red](#,##0.00)'
            if isinstance(cell.value,date): cell.number_format='dd-mmm-yyyy'
    ws.freeze_panes="A3";ws.auto_filter.ref=f"A2:{get_column_letter(len(headers))}{ws.max_row}"
    for i in range(1,len(headers)+1):
        ws.column_dimensions[get_column_letter(i)].width=min(36,max(14,len(str(headers[i-1]))+3,max((len(str(ws.cell(r,i).value or "")) for r in range(3,min(ws.max_row+1,103))),default=0)+2))
    b=BytesIO();wb.save(b);return b.getvalue()

def pdf(title, subtitle, headers, rows):
    b=BytesIO(); styles=getSampleStyleSheet()
    doc=SimpleDocTemplate(b,pagesize=landscape(A4),leftMargin=24,rightMargin=24,topMargin=24,bottomMargin=28)
    story=[Paragraph("HAYAT BUILDERS &amp; DEVELOPERS",styles["Heading2"]),Paragraph(escape(title),styles["Title"]),Paragraph(escape(subtitle),styles["Normal"]),Spacer(1,12)]
    style=styles["BodyText"].clone("cell"); style.fontSize=8;style.leading=10
    def fmt(v):
        if isinstance(v,Decimal): return f"{v:,.2f}"
        return str(v if v is not None else "")
    def para(v): return Paragraph(escape(fmt(v)),style)
    data=[[para(x) for x in headers]]+[[para(x) for x in row] for row in rows]
    width=(landscape(A4)[0]-48)/len(headers)
    t=Table(data,colWidths=[width]*len(headers),repeatRows=1,hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#DCE9EE")),("VALIGN",(0,0),(-1,-1),"TOP"),("GRID",(0,0),(-1,-1),.25,colors.HexColor("#B8CDD4")),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#F4F8FA")]),("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5)]))
    story.append(t)
    def footer(canvas,doc):
        canvas.setFont("Helvetica",8);canvas.drawRightString(landscape(A4)[0]-24,14,f"Page {doc.page} | PKR")
    doc.build(story,onFirstPage=footer,onLaterPages=footer);return b.getvalue()
