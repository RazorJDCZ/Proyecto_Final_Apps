"""Generate the final OsteriaFlow report with real interface captures."""

from pathlib import Path

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
ASSETS = HERE / "assets"
OUTPUT = PROJECT / "output" / "pdf" / "proyecto.pdf"

BURGUNDY = colors.HexColor("#7B2138")
BURGUNDY_DARK = colors.HexColor("#4B1724")
GOLD = colors.HexColor("#B58A45")
CREAM = colors.HexColor("#F6F1E8")
PALE = colors.HexColor("#FBF9F5")
GREEN = colors.HexColor("#4F6B50")
INK = colors.HexColor("#211D1B")
MUTED = colors.HexColor("#655D58")
LINE = colors.HexColor("#D7CEC3")
WHITE = colors.white


def register_fonts():
    fonts = [
        ("TimesNewRoman", "times.ttf"),
        ("TimesNewRoman-Bold", "timesbd.ttf"),
        ("TimesNewRoman-Italic", "timesi.ttf"),
        ("TimesNewRoman-BoldItalic", "timesbi.ttf"),
    ]
    for name, filename in fonts:
        pdfmetrics.registerFont(TTFont(name, str(Path("C:/Windows/Fonts") / filename)))
    pdfmetrics.registerFontFamily(
        "TimesNewRoman",
        normal="TimesNewRoman",
        bold="TimesNewRoman-Bold",
        italic="TimesNewRoman-Italic",
        boldItalic="TimesNewRoman-BoldItalic",
    )


register_fonts()
TNR = "TimesNewRoman"
TNR_BOLD = "TimesNewRoman-Bold"
TNR_ITALIC = "TimesNewRoman-Italic"

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(
    name="ReportTitle",
    fontName=TNR_BOLD,
    fontSize=28,
    leading=30,
    textColor=BURGUNDY_DARK,
    spaceAfter=3,
))
styles.add(ParagraphStyle(
    name="ReportSubtitle",
    fontName=TNR,
    fontSize=14,
    leading=17,
    textColor=MUTED,
    spaceAfter=5,
))
styles.add(ParagraphStyle(
    name="Meta",
    fontName=TNR,
    fontSize=11,
    leading=13,
    textColor=INK,
    spaceAfter=6,
))
styles.add(ParagraphStyle(
    name="Section",
    fontName=TNR_BOLD,
    fontSize=18,
    leading=21,
    textColor=BURGUNDY_DARK,
    spaceBefore=1,
    spaceAfter=5,
))
styles.add(ParagraphStyle(
    name="Subsection",
    fontName=TNR_BOLD,
    fontSize=13,
    leading=15,
    textColor=BURGUNDY,
    spaceBefore=4,
    spaceAfter=3,
))
styles.add(ParagraphStyle(
    name="Body",
    fontName=TNR,
    fontSize=12,
    leading=18,
    textColor=INK,
    alignment=TA_JUSTIFY,
    firstLineIndent=15,
    spaceAfter=6,
))
styles.add(ParagraphStyle(
    name="BodyNoIndent",
    parent=styles["Body"],
    firstLineIndent=0,
))
styles.add(ParagraphStyle(
    name="Scenario",
    fontName=TNR,
    fontSize=12,
    leading=18,
    textColor=INK,
    alignment=TA_JUSTIFY,
    leftIndent=7,
    borderColor=LINE,
    borderWidth=0,
    borderPadding=0,
    spaceAfter=4,
))
styles.add(ParagraphStyle(
    name="Caption",
    fontName=TNR_ITALIC,
    fontSize=9.5,
    leading=11,
    textColor=MUTED,
    alignment=TA_CENTER,
    spaceBefore=3,
    spaceAfter=5,
))
styles.add(ParagraphStyle(
    name="Callout",
    fontName=TNR,
    fontSize=11.2,
    leading=16.8,
    textColor=BURGUNDY_DARK,
    alignment=TA_LEFT,
))
styles.add(ParagraphStyle(
    name="TableHeader",
    fontName=TNR_BOLD,
    fontSize=6.9,
    leading=7.6,
    textColor=WHITE,
))
styles.add(ParagraphStyle(
    name="TableCell",
    fontName=TNR,
    fontSize=6.8,
    leading=7.5,
    textColor=INK,
))


def p(text, style="Body"):
    return Paragraph(text, styles[style])


def rule(width=7.25 * inch):
    line = Table([[""]], colWidths=[width], rowHeights=[2])
    line.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), 1.2, GOLD),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    return line


def callout(text, width=7.25 * inch):
    box = Table([[p(text, "Callout")]], colWidths=[width])
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CREAM),
        ("LINEBEFORE", (0, 0), (0, -1), 3, BURGUNDY),
        ("LEFTPADDING", (0, 0), (-1, -1), 11),
        ("RIGHTPADDING", (0, 0), (-1, -1), 11),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return box


def screenshot(path, width):
    image = Image(str(path))
    image.drawWidth = width
    image.drawHeight = width * 1050 / 1600
    image.hAlign = "CENTER"
    return image


def operation_table():
    rows = [
        ["Operación", "Garantía", "Mecanismo", "Caída", "Partición", "Costo"],
        ["reset_demo", "Linearizable", "Log Raft", "Espera líder", "Solo mayoría", "1 ronda"],
        ["configure_daily_stock", "Linearizable y atómica", "Una entrada", "Sin plan parcial", "Solo mayoría", "1 ronda + disco"],
        ["set_stock", "Linearizable", "Estado replicado", "Espera líder", "Minoría rechaza", "1 ronda"],
        ["submit_order", "Linearizable y efecto único", "Log + request_id", "Reintenta", "No sobrevende", "1 ronda + reintento"],
        ["fire_course", "Linearizable", "Transición condicional", "No pierde confirmación", "Solo mayoría", "1 ronda"],
        ["mark_item", "Linearizable", "Transición monótona", "Funciona con 2/3", "Solo mayoría", "1 ronda"],
        ["cancel_order", "Linearizable e idempotente", "Devolución única", "Reintenta", "Solo mayoría", "1 ronda"],
        ["dashboard", "Eventual", "Lectura local", "Otra réplica responde", "Puede atrasarse", "0 mensajes"],
        ["availability", "Eventual", "Lectura local", "Otra réplica responde", "Stock puede atrasarse", "0 mensajes"],
        ["get_order", "Eventual", "Lectura local", "Otra réplica responde", "Revisión anterior", "0 mensajes"],
        ["kitchen_queue", "Eventual", "Lectura local", "Otra réplica responde", "Tickets atrasados", "0 mensajes"],
    ]
    converted = []
    for row_index, row in enumerate(rows):
        style = "TableHeader" if row_index == 0 else "TableCell"
        converted.append([p(cell, style) for cell in row])
    result = Table(
        converted,
        colWidths=[1.08*inch, 1.08*inch, 1.22*inch, 1.20*inch, 1.30*inch, 0.94*inch],
        repeatRows=1,
        hAlign="CENTER",
    )
    result.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BURGUNDY_DARK),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE]),
        ("GRID", (0, 0), (-1, -1), 0.35, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 1.8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8),
    ]))
    return result


def add_arrow(drawing, x1, y1, x2, y2, color=BURGUNDY):
    drawing.add(Line(x1, y1, x2, y2, strokeColor=color, strokeWidth=1.4))
    size = 4
    drawing.add(Polygon(
        [x2, y2, x2-size, y2+size/2, x2-size, y2-size/2],
        fillColor=color,
        strokeColor=color,
    ))


def architecture_diagram():
    width, height = 522, 128
    d = Drawing(width, height)

    top_boxes = [
        (6, 92, 112, 28, "MANAGER", "inventario diario"),
        (138, 92, 112, 28, "MESEROS 1-3", "comandas y tiempos"),
        (270, 92, 112, 28, "COCINA", "tickets por estación"),
        (402, 92, 112, 28, "ESPECTADOR", "pruebas narradas"),
    ]
    for x, y, w, h, title, subtitle in top_boxes:
        d.add(Rect(x, y, w, h, rx=6, ry=6, fillColor=CREAM, strokeColor=GOLD, strokeWidth=1))
        d.add(String(x+w/2, y+16, title, fontName=TNR_BOLD, fontSize=9, textAnchor="middle", fillColor=BURGUNDY_DARK))
        d.add(String(x+w/2, y+6, subtitle, fontName=TNR, fontSize=7.5, textAnchor="middle", fillColor=MUTED))

    d.add(Rect(141, 61, 240, 22, rx=6, ry=6, fillColor=BURGUNDY_DARK, strokeColor=BURGUNDY_DARK))
    d.add(String(261, 68, "Cliente HTTP: redirección al líder o lectura local", fontName=TNR_BOLD, fontSize=8.4, textAnchor="middle", fillColor=WHITE))

    for center, target in ((62, 210), (194, 244), (326, 278), (458, 312)):
        add_arrow(d, center, 92, target, 83)

    replica_boxes = [
        (28, 19, 130, 29, "N1", "seguidor"),
        (196, 19, 130, 29, "N2", "líder"),
        (364, 19, 130, 29, "N3", "seguidor"),
    ]
    for x, y, w, h, title, subtitle in replica_boxes:
        fill = colors.HexColor("#F4E7EA") if subtitle == "líder" else PALE
        d.add(Rect(x, y, w, h, rx=6, ry=6, fillColor=fill, strokeColor=BURGUNDY, strokeWidth=1))
        d.add(String(x+42, y+11, title, fontName=TNR_BOLD, fontSize=10, textAnchor="middle", fillColor=BURGUNDY_DARK))
        d.add(String(x+88, y+11, subtitle, fontName=TNR, fontSize=8.4, textAnchor="middle", fillColor=MUTED))

    for center in (93, 261, 429):
        add_arrow(d, 261, 61, center, 48)

    d.add(Line(93, 12, 429, 12, strokeColor=GREEN, strokeWidth=2))
    d.add(String(261, 1, "Raft: log replicado, periodos y mayoría 2/3", fontName=TNR_BOLD, fontSize=8.5, textAnchor="middle", fillColor=GREEN))
    return d


def course_diagram():
    width, height = 522, 92
    d = Drawing(width, height)
    nodes = [
        (8, 44, 84, 34, "COMANDA", "reserva stock"),
        (112, 44, 84, 34, "ENTRADA", "sale primero"),
        (216, 44, 84, 34, "AVISO 1", "mesero libera"),
        (320, 44, 84, 34, "FUERTE", "cocina prepara"),
        (424, 44, 84, 34, "AVISO 2", "libera postre"),
    ]
    for x, y, w, h, title, subtitle in nodes:
        d.add(Rect(x, y, w, h, rx=7, ry=7, fillColor=PALE, strokeColor=BURGUNDY, strokeWidth=1))
        d.add(String(x+w/2, y+20, title, fontName=TNR_BOLD, fontSize=8.5, textAnchor="middle", fillColor=BURGUNDY_DARK))
        d.add(String(x+w/2, y+8, subtitle, fontName=TNR, fontSize=7.2, textAnchor="middle", fillColor=MUTED))
    for x in (92, 196, 300, 404):
        add_arrow(d, x, 61, x+20, 61)

    d.add(Rect(112, 7, 292, 22, rx=6, ry=6, fillColor=GREEN, strokeColor=GREEN))
    d.add(String(258, 14, "Cada cambio se confirma por mayoría antes de mostrarse en otra terminal", fontName=TNR_BOLD, fontSize=8, textAnchor="middle", fillColor=WHITE))
    add_arrow(d, 50, 44, 112, 29, GREEN)
    add_arrow(d, 466, 44, 404, 29, GREEN)
    return d


def footer(canvas, doc):
    canvas.saveState()
    page_width, _ = letter
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.6)
    canvas.line(doc.leftMargin, 29, page_width-doc.rightMargin, 29)
    canvas.setFont(TNR, 9)
    canvas.setFillColor(MUTED)
    canvas.drawString(doc.leftMargin, 16, "Juan Diego Cadena - 329220 - CMP5001")
    canvas.drawRightString(page_width-doc.rightMargin, 16, f"Página {doc.page}")
    canvas.restoreState()


def build():
    for required in (ASSETS / "manager.png", ASSETS / "waiter.png", ASSETS / "kitchen.png"):
        if not required.is_file():
            raise FileNotFoundError(f"Falta la captura {required}")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc = BaseDocTemplate(
        str(OUTPUT),
        pagesize=letter,
        leftMargin=0.62*inch,
        rightMargin=0.62*inch,
        topMargin=0.48*inch,
        bottomMargin=0.52*inch,
        title="OsteriaFlow - Proyecto final",
        author="Juan Diego Cadena",
        subject="Sistema distribuido de comandas e inventario limitado",
        creator="Juan Diego Cadena",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="body")
    doc.addPageTemplates(PageTemplate(id="report", frames=frame, onPage=footer))

    manager_figure = screenshot(ASSETS / "manager.png", 6.25*inch)
    waiter_figure = screenshot(ASSETS / "waiter.png", 3.45*inch)
    kitchen_figure = screenshot(ASSETS / "kitchen.png", 3.45*inch)
    image_pair = Table([[waiter_figure, kitchen_figure]], colWidths=[3.55*inch, 3.55*inch])
    image_pair.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))

    story = [
        p("OsteriaFlow", "ReportTitle"),
        p("Sistema distribuido de comandas e inventario limitado", "ReportSubtitle"),
        p("<b>Juan Diego Cadena</b> &nbsp;&nbsp; Código 329220 &nbsp;&nbsp; CMP5001 - Aplicaciones Distribuidas &nbsp;&nbsp; 27 de noviembre de 2026", "Meta"),
        rule(),
        Spacer(1, 7),
        p("1. Planteamiento de la aplicación", "Section"),
        p(
            "OsteriaFlow parte de una situación real de servicio: el manager publica al inicio del turno cuántas unidades "
            "hay de platos estacionales, vinos y botellas especiales; tres terminales de sala construyen comandas; y cocina "
            "recibe las preparaciones en el momento correcto. Bebidas y entradas se liberan al confirmar la orden, mientras "
            "platos fuertes y postres permanecen retenidos hasta que el mesero avisa que la mesa está lista. El alcance se "
            "concentra en inventario, comandas y coordinación por tiempos; no incluye pagos, facturación, reservas ni división de cuentas.",
        ),
        manager_figure,
        p("Figura 1. Vista real del Manager: publicación del turno, inventario limitado, estado del clúster y comandas abiertas.", "Caption"),
        p("Operaciones y garantías", "Subsection"),
        operation_table(),
        PageBreak(),

        p("2. Diseño distribuido", "Section"),
        p(
            "El despliegue representa nueve servicios: tres réplicas independientes, una terminal de Manager, tres terminales "
            "de mesero, una vista de Cocina y una interfaz de Espectador para narrar las pruebas. Cada interfaz habla por HTTP con el clúster; si una escritura llega a un seguidor, "
            "el cliente descubre al líder y reintenta. Las lecturas eventuales, en cambio, pueden responder desde cualquier copia sincronizada.",
        ),
        architecture_diagram(),
        p("Figura 2. Arquitectura de OsteriaFlow y relación entre terminales, líder y mayoría de réplicas.", "Caption"),
        p("Modelo del sistema y estado de cada réplica", "Subsection"),
        p(
            "Se supone una red asíncrona, capaz de retrasar, perder o reordenar mensajes; fallas crash-stop; y ausencia de reloj "
            "global. Los relojes locales solo sirven para los timeouts de elección. Con tres réplicas, dos forman mayoría y el "
            "sistema tolera una caída simultánea. Una réplica puede regresar con su disco o vacía, pero no se declara lista hasta "
            "recuperar el log comprometido. Las fallas bizantinas y la pérdida permanente de los discos de una mayoría quedan fuera del modelo.",
        ),
        p(
            "Cada nodo persiste <b>term</b> y <b>voted_for</b> en O(1), un log O(n), y los índices "
            "<b>commit_index</b> y <b>last_applied</b>. La máquina de estados conserva mapas de inventario y plan diario O(p), "
            "comandas, líneas y eventos O(o + l + e), y una tabla de deduplicación O(r) que relaciona cada request_id con su "
            "respuesta. El líder agrega next_index y match_index O(N) para seguir el avance de cada réplica.",
        ),
        image_pair,
        p("Figura 3. Terminal de sala y pase de cocina usando el mismo estado replicado.", "Caption"),
        p("Por qué se eligió Raft", "Subsection"),
        p(
            "El líder persiste cada modificación, la replica y responde únicamente después de que una mayoría la almacena y "
            "la máquina determinista la aplica. Los periodos impiden aceptar mensajes de líderes antiguos. Después de una elección, "
            "el nuevo líder agrega un no-op de su periodo para confirmar de forma segura entradas heredadas. Los reintentos conservan "
            "el mismo request_id, de modo que una operación aplicada no vuelve a descontar inventario.",
        ),
        Spacer(1, 7),

        p("3. Pruebas, costos y límites", "Section"),
        p(
            "La validación final ejecutó doce pruebas unitarias y cinco escenarios distribuidos. check.py revisó cada historial: "
            "todas las operaciones fuertes fueron linearizables, las tres réplicas terminaron iguales y nunca aparecieron dos "
            "líderes en el mismo periodo. El siguiente flujo resume la coordinación que se ejercita durante una comanda.",
        ),
        p(
            "Un contador CRDT con gossip sería más disponible, pero dos particiones podrían vender la última botella antes de "
            "converger. ABD funciona para registros independientes, no para reservar varias líneas de una comanda en una sola "
            "transición. Si submit_order fuera eventual habría sobreventa; si availability fuera linearizable, la minoría dejaría "
            "de leer y cada consulta pagaría una ronda de consenso.",
        ),
        course_diagram(),
        p("Figura 4. Ciclo de una comanda y puntos en los que el mesero libera el siguiente tiempo.", "Caption"),
        p("Escenarios ejecutados", "Subsection"),
        p("<b>Operación normal.</b> Se ejecutaron las 11 operaciones. Una comanda con bebida, entrada, plato fuerte y postre terminó completed; una segunda se canceló y devolvió el stock exactamente una vez. Hubo 25 respuestas correctas y las réplicas terminaron en revisión 20.", "Scenario"),
        p("<b>Caída de réplica.</b> Se detuvo un seguidor, se confirmaron una comanda y un nuevo tiempo, y el nodo volvió sin disco. Antes de responder copió el log completo y las tres copias finalizaron en revisión 4.", "Scenario"),
        PageBreak(),
        p("<b>Caída del líder.</b> Dos clientes disputaron simultáneamente la última botella de Barolo. El líder cayó con ambas escrituras en curso; tras la elección, exactamente una comanda fue aceptada y la otra se rechazó por falta de stock. La revisión final fue 4.", "Scenario"),
        p("<b>Partición.</b> La mayoría confirmó una comanda mientras la minoría siguió ofreciendo una lectura local atrasada. Al sanar la red, las tres réplicas convergieron en revisión 3.", "Scenario"),
        p("<b>Límite del modelo.</b> Con dos réplicas caídas, submit_order no recibió respuesta. Al recuperar el quórum, la entrada puede confirmarse o descartarse; en la ejecución Docker final no llegó a confirmarse y las réplicas convergieron en revisión 2. Esto demuestra que un timeout no significa fracaso ni descarte: para el cliente, el resultado queda desconocido hasta consultar o reintentar con el mismo request_id.", "Scenario"),
        p("Costo observado", "Subsection"),
        callout(
            "En Docker, las lecturas locales dashboard, get_order y kitchen_queue tuvieron medianas de <b>4 a 20 ms</b>, frente a "
            "<b>34 ms</b> para submit_order en operación normal. Durante una partición, availability respondió en 3 ms y "
            "submit_order tardó 29 ms en la mayoría. Con failover, submit_order subió a <b>511 ms</b> por detección, "
            "elección y reintento. Sin mayoría no hubo respuesta."
        ),
        Spacer(1, 5),
        p("Límites y conclusión", "Subsection"),
        p(
            "Sin mayoría no hay disponibilidad de escritura y una lectura eventual puede quedar atrasada durante una partición. "
            "El log y la tabla de deduplicación crecen porque esta versión no implementa snapshots ni compactación. Tampoco se "
            "modelan corrupción deliberada, autenticación ni fallas bizantinas. Dentro de esas fronteras, la evidencia coincide "
            "con el diseño: OsteriaFlow conserva inventario, orden de servicio y efectos únicos ante caída de réplica, cambio de "
            "líder y partición, usando consenso solo donde un conflicto sería irreversible.",
        ),
        p("Evidencia reproducible: historiales/validacion-final contiene los cinco historiales, las cinco salidas de check.py, los roles de las réplicas y el resumen global sin violaciones.", "Caption"),
    ]

    doc.build(story)
    print(OUTPUT)


if __name__ == "__main__":
    build()
