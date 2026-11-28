"""Generate an editable Word version of the OsteriaFlow final report."""

from pathlib import Path
import re

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
ASSETS = HERE / "assets"
OUTPUT = PROJECT / "output" / "docx" / "proyecto.docx"

BURGUNDY = "7B2138"
BURGUNDY_DARK = "4B1724"
GOLD = "B58A45"
CREAM = "F6F1E8"
PALE = "FBF9F5"
GREEN = "4F6B50"
INK = "211D1B"
MUTED = "655D58"
LINE = "D7CEC3"
WHITE = "FFFFFF"


def set_run_font(run, name="Times New Roman", size=12, bold=None, italic=None, color=INK):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), name)
    run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    run.font.color.rgb = RGBColor.from_string(color)


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=90, start=90, bottom=90, end=90):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_cell_border(cell, color=LINE, size=5):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = f"w:{edge}"
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), str(size))
        element.set(qn("w:color"), color)


def remove_table_borders(table):
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "nil")
        borders.append(element)


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def set_keep_with_next(paragraph, value=True):
    paragraph.paragraph_format.keep_with_next = value


def add_rich_text(paragraph, text, size=12, color=INK, italic=False):
    parts = re.split(r"(<b>.*?</b>)", text)
    for part in parts:
        if not part:
            continue
        is_bold = part.startswith("<b>") and part.endswith("</b>")
        clean = re.sub(r"</?b>", "", part)
        run = paragraph.add_run(clean)
        set_run_font(run, size=size, bold=is_bold, italic=italic, color=color)


def add_body(doc, text, style="Body", first_indent=True):
    paragraph = doc.add_paragraph(style=style)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    paragraph.paragraph_format.line_spacing = 1.5
    paragraph.paragraph_format.space_after = Pt(6)
    paragraph.paragraph_format.first_line_indent = Inches(0.2) if first_indent else None
    add_rich_text(paragraph, text, size=12 if style == "Body" else 11.3)
    return paragraph


def add_caption(doc, text):
    paragraph = doc.add_paragraph(style="Caption")
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(3)
    paragraph.paragraph_format.space_after = Pt(8)
    run = paragraph.add_run(text)
    set_run_font(run, size=9.5, italic=True, color=MUTED)
    return paragraph


def add_heading(doc, text, level):
    paragraph = doc.add_heading(text, level=level)
    set_keep_with_next(paragraph)
    return paragraph


def add_picture_with_alt(paragraph, path, width, alt_text):
    run = paragraph.add_run()
    shape = run.add_picture(str(path), width=width)
    doc_pr = shape._inline.docPr
    doc_pr.set("descr", alt_text)
    return shape


def configure_document(doc):
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(0.6)
    section.bottom_margin = Inches(0.65)
    section.left_margin = Inches(0.7)
    section.right_margin = Inches(0.7)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Times New Roman"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Times New Roman")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Times New Roman")
    normal.font.size = Pt(12)
    normal.font.color.rgb = RGBColor.from_string(INK)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(6)

    title = styles["Title"]
    title.font.name = "Times New Roman"
    title._element.rPr.rFonts.set(qn("w:ascii"), "Times New Roman")
    title._element.rPr.rFonts.set(qn("w:hAnsi"), "Times New Roman")
    title.font.size = Pt(28)
    title.font.bold = True
    title.font.color.rgb = RGBColor.from_string(BURGUNDY_DARK)
    title.paragraph_format.space_after = Pt(2)

    for name, size, color in (("Heading 1", 18, BURGUNDY_DARK), ("Heading 2", 13, BURGUNDY)):
        style = styles[name]
        style.font.name = "Times New Roman"
        style._element.rPr.rFonts.set(qn("w:ascii"), "Times New Roman")
        style._element.rPr.rFonts.set(qn("w:hAnsi"), "Times New Roman")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(8 if name == "Heading 1" else 6)
        style.paragraph_format.space_after = Pt(5)
        style.paragraph_format.keep_with_next = True

    body_style = styles.add_style("Body", 1)
    body_style.base_style = normal
    body_style.font.name = "Times New Roman"
    body_style.font.size = Pt(12)
    body_style.paragraph_format.line_spacing = 1.5
    body_style.paragraph_format.space_after = Pt(6)

    scenario_style = styles.add_style("Scenario", 1)
    scenario_style.base_style = normal
    scenario_style.font.name = "Times New Roman"
    scenario_style.font.size = Pt(11.3)
    scenario_style.paragraph_format.line_spacing = 1.5
    scenario_style.paragraph_format.left_indent = Inches(0.1)
    scenario_style.paragraph_format.space_after = Pt(5)

    caption = styles["Caption"]
    caption.font.name = "Times New Roman"
    caption.font.size = Pt(9.5)
    caption.font.italic = True
    caption.font.color.rgb = RGBColor.from_string(MUTED)

    # Materialize the footer relationship. A final normalization pass below
    # removes this temporary table while preserving a stable empty footer part.
    footer = section.footer
    footer_table = footer.add_table(rows=1, cols=1, width=Inches(7.0))
    remove_table_borders(footer_table)
    footer_table.cell(0, 0).paragraphs[0].add_run("OsteriaFlow")

def add_operation_table(doc):
    header = ["Operación", "Garantía", "Mecanismo", "Caída", "Partición", "Costo"]
    rows = [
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
    widths = [1.05, 1.05, 1.15, 1.15, 1.25, 0.85]

    for group_index, group in enumerate((rows[:6], rows[6:])):
        data_rows = [header, *group]
        table = doc.add_table(rows=len(data_rows), cols=6)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        for row_index, data in enumerate(data_rows):
            row = table.rows[row_index]
            if row_index == 0:
                set_repeat_table_header(row)
            for column, text in enumerate(data):
                cell = row.cells[column]
                cell.width = Inches(widths[column])
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                set_cell_margins(cell, 70, 55, 70, 55)
                set_cell_border(cell)
                set_cell_shading(cell, BURGUNDY_DARK if row_index == 0 else (PALE if row_index % 2 == 0 else WHITE))
                paragraph = cell.paragraphs[0]
                paragraph.paragraph_format.line_spacing = 1.05
                paragraph.paragraph_format.space_after = Pt(0)
                run = paragraph.add_run(text)
                set_run_font(run, size=7.2, bold=row_index == 0, color=WHITE if row_index == 0 else INK)
        if group_index == 0:
            spacer = doc.add_paragraph()
            spacer.paragraph_format.space_after = Pt(3)


def add_architecture_diagram(doc):
    top = doc.add_table(rows=1, cols=4)
    top.alignment = WD_TABLE_ALIGNMENT.CENTER
    labels = [
        ("MANAGER", "inventario diario"),
        ("MESEROS 1-3", "comandas y tiempos"),
        ("COCINA", "tickets por estación"),
        ("ESPECTADOR", "pruebas narradas"),
    ]
    for index, (title, subtitle) in enumerate(labels):
        cell = top.cell(0, index)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        set_cell_shading(cell, CREAM)
        set_cell_border(cell, GOLD, 7)
        set_cell_margins(cell, 100, 65, 100, 65)
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_after = Pt(0)
        set_run_font(paragraph.add_run(title + "\n"), size=8.5, bold=True, color=BURGUNDY_DARK)
        set_run_font(paragraph.add_run(subtitle), size=7.5, color=MUTED)

    client = doc.add_paragraph()
    client.alignment = WD_ALIGN_PARAGRAPH.CENTER
    client.paragraph_format.space_before = Pt(5)
    client.paragraph_format.space_after = Pt(5)
    set_run_font(client.add_run("↓  Cliente HTTP: redirección al líder o lectura local  ↓"), size=9, bold=True, color=BURGUNDY_DARK)

    replicas = doc.add_table(rows=1, cols=3)
    replicas.alignment = WD_TABLE_ALIGNMENT.CENTER
    for index, (name, role) in enumerate((("N1", "seguidor"), ("N2", "líder"), ("N3", "seguidor"))):
        cell = replicas.cell(0, index)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        set_cell_shading(cell, "F4E7EA" if role == "líder" else PALE)
        set_cell_border(cell, BURGUNDY, 7)
        set_cell_margins(cell, 90, 70, 90, 70)
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_after = Pt(0)
        set_run_font(paragraph.add_run(f"{name}  "), size=10, bold=True, color=BURGUNDY_DARK)
        set_run_font(paragraph.add_run(role), size=8.5, color=MUTED)

    consensus = doc.add_paragraph()
    consensus.alignment = WD_ALIGN_PARAGRAPH.CENTER
    consensus.paragraph_format.space_before = Pt(4)
    consensus.paragraph_format.space_after = Pt(4)
    set_run_font(consensus.add_run("Raft: log replicado, periodos y mayoría 2/3"), size=9, bold=True, color=GREEN)


def add_course_diagram(doc):
    table = doc.add_table(rows=1, cols=5)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    nodes = [
        ("COMANDA", "reserva stock"),
        ("ENTRADA", "sale primero"),
        ("AVISO 1", "mesero libera"),
        ("FUERTE", "cocina prepara"),
        ("AVISO 2", "libera postre"),
    ]
    for index, (title, subtitle) in enumerate(nodes):
        cell = table.cell(0, index)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        set_cell_shading(cell, PALE)
        set_cell_border(cell, BURGUNDY, 7)
        set_cell_margins(cell, 95, 55, 95, 55)
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_after = Pt(0)
        set_run_font(paragraph.add_run(title + "\n"), size=8.2, bold=True, color=BURGUNDY_DARK)
        set_run_font(paragraph.add_run(subtitle), size=7.2, color=MUTED)
    note = doc.add_paragraph()
    note.alignment = WD_ALIGN_PARAGRAPH.CENTER
    note.paragraph_format.space_before = Pt(4)
    note.paragraph_format.space_after = Pt(4)
    set_run_font(note.add_run("Cada cambio se confirma por mayoría antes de mostrarse en otra terminal"), size=8.5, bold=True, color=GREEN)


def add_image_pair(doc):
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    remove_table_borders(table)
    images = [
        (ASSETS / "waiter.png", "Terminal de mesero con carta italiana y comanda interactiva"),
        (ASSETS / "kitchen.png", "Pase de cocina con tickets por estación y estado"),
    ]
    for index, (path, alt_text) in enumerate(images):
        cell = table.cell(0, index)
        set_cell_margins(cell, 0, 30, 0, 30)
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_picture_with_alt(paragraph, path, Inches(2.45), alt_text)


def build():
    for required in (ASSETS / "manager.png", ASSETS / "waiter.png", ASSETS / "kitchen.png"):
        if not required.is_file():
            raise FileNotFoundError(f"Falta la captura {required}")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()
    configure_document(doc)
    doc.core_properties.title = "OsteriaFlow Proyecto final"
    doc.core_properties.subject = "Sistema distribuido de comandas e inventario limitado"
    doc.core_properties.author = "Juan Diego Cadena"
    doc.core_properties.keywords = "OsteriaFlow, sistemas distribuidos, Raft"

    title = doc.add_paragraph(style="Title")
    set_run_font(title.add_run("OsteriaFlow"), size=28, bold=True, color=BURGUNDY_DARK)
    subtitle = doc.add_paragraph()
    subtitle.paragraph_format.space_after = Pt(4)
    set_run_font(subtitle.add_run("Sistema distribuido de comandas e inventario limitado"), size=14, color=MUTED)
    meta = doc.add_paragraph()
    meta.paragraph_format.space_after = Pt(10)
    set_run_font(meta.add_run("Juan Diego Cadena"), size=11, bold=True, color=INK)
    set_run_font(meta.add_run("   Código 329220   CMP5001 - Aplicaciones Distribuidas   27 de noviembre de 2026"), size=11, color=INK)

    add_heading(doc, "1 Planteamiento de la aplicación", 1)
    add_body(doc,
        "OsteriaFlow parte de una situación real de servicio: el manager publica al inicio del turno cuántas unidades "
        "hay de platos estacionales, vinos y botellas especiales; tres terminales de sala construyen comandas; y cocina "
        "recibe las preparaciones en el momento correcto. Bebidas y entradas se liberan al confirmar la orden, mientras "
        "platos fuertes y postres permanecen retenidos hasta que el mesero avisa que la mesa está lista. El alcance se "
        "concentra en inventario, comandas y coordinación por tiempos; no incluye pagos, facturación, reservas ni división de cuentas."
    )
    manager = doc.add_paragraph()
    manager.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_picture_with_alt(manager, ASSETS / "manager.png", Inches(5.25), "Vista del Manager de OsteriaFlow con inventario limitado y estado del clúster")
    add_caption(doc, "Figura 1. Vista real del Manager: publicación del turno, inventario limitado, estado del clúster y comandas abiertas.")
    doc.add_page_break()
    add_heading(doc, "Operaciones y garantías", 2)
    add_operation_table(doc)

    add_heading(doc, "2 Diseño distribuido", 1)
    add_body(doc,
        "El despliegue representa nueve servicios: tres réplicas independientes, una terminal de Manager, tres terminales "
        "de mesero, una vista de Cocina y una interfaz de Espectador para narrar las pruebas. Cada interfaz habla por HTTP "
        "con el clúster; si una escritura llega a un seguidor, el cliente descubre al líder y reintenta. Las lecturas "
        "eventuales, en cambio, pueden responder desde cualquier copia sincronizada."
    )
    add_architecture_diagram(doc)
    add_caption(doc, "Figura 2. Arquitectura de OsteriaFlow y relación entre terminales, líder y mayoría de réplicas.")
    add_heading(doc, "Modelo del sistema y estado de cada réplica", 2)
    add_body(doc,
        "Se supone una red asíncrona, capaz de retrasar, perder o reordenar mensajes; fallas crash-stop; y ausencia de reloj "
        "global. Los relojes locales solo sirven para los timeouts de elección. Con tres réplicas, dos forman mayoría y el "
        "sistema tolera una caída simultánea. Una réplica puede regresar con su disco o vacía, pero no se declara lista hasta "
        "recuperar el log comprometido. Las fallas bizantinas y la pérdida permanente de los discos de una mayoría quedan fuera del modelo."
    )
    add_body(doc,
        "Cada nodo persiste <b>term</b> y <b>voted_for</b> en O(1), un log O(n), y los índices <b>commit_index</b> y "
        "<b>last_applied</b>. La máquina de estados conserva mapas de inventario y plan diario O(p), comandas, líneas y eventos "
        "O(o + l + e), y una tabla de deduplicación O(r) que relaciona cada request_id con su respuesta. El líder agrega "
        "next_index y match_index O(N) para seguir el avance de cada réplica."
    )
    add_image_pair(doc)
    add_caption(doc, "Figura 3. Terminal de sala y pase de cocina usando el mismo estado replicado.")
    add_heading(doc, "Por qué se eligió Raft", 2)
    add_body(doc,
        "El líder persiste cada modificación, la replica y responde únicamente después de que una mayoría la almacena y la "
        "máquina determinista la aplica. Los periodos impiden aceptar mensajes de líderes antiguos. Después de una elección, "
        "el nuevo líder agrega un no-op de su periodo para confirmar de forma segura entradas heredadas. Los reintentos conservan "
        "el mismo request_id, de modo que una operación aplicada no vuelve a descontar inventario."
    )
    add_heading(doc, "3 Pruebas costos y límites", 1)
    add_body(doc,
        "La validación final ejecutó doce pruebas unitarias y cinco escenarios distribuidos. check.py revisó cada historial: "
        "todas las operaciones fuertes fueron linearizables, las tres réplicas terminaron iguales y nunca aparecieron dos "
        "líderes en el mismo periodo. El siguiente flujo resume la coordinación que se ejercita durante una comanda."
    )
    add_body(doc,
        "Un contador CRDT con gossip sería más disponible, pero dos particiones podrían vender la última botella antes de "
        "converger. ABD funciona para registros independientes, no para reservar varias líneas de una comanda en una sola "
        "transición. Si submit_order fuera eventual habría sobreventa; si availability fuera linearizable, la minoría dejaría "
        "de leer y cada consulta pagaría una ronda de consenso."
    )
    add_course_diagram(doc)
    add_caption(doc, "Figura 4. Ciclo de una comanda y puntos en los que el mesero libera el siguiente tiempo.")
    add_heading(doc, "Escenarios ejecutados", 2)
    scenarios = [
        "<b>Operación normal.</b> Se ejecutaron las 11 operaciones. Una comanda con bebida, entrada, plato fuerte y postre terminó completed; una segunda se canceló y devolvió el stock exactamente una vez. Hubo 25 respuestas correctas y las réplicas terminaron en revisión 20.",
        "<b>Caída de réplica.</b> Se detuvo un seguidor, se confirmaron una comanda y un nuevo tiempo, y el nodo volvió sin disco. Antes de responder copió el log completo y las tres copias finalizaron en revisión 4.",
        "<b>Caída del líder.</b> Dos clientes disputaron simultáneamente la última botella de Barolo. El líder cayó con ambas escrituras en curso; tras la elección, exactamente una comanda fue aceptada y la otra se rechazó por falta de stock. La revisión final fue 4.",
        "<b>Partición.</b> La mayoría confirmó una comanda mientras la minoría siguió ofreciendo una lectura local atrasada. Al sanar la red, las tres réplicas convergieron en revisión 3.",
        "<b>Límite del modelo.</b> Con dos réplicas caídas, submit_order no recibió respuesta. Al recuperar el quórum, la entrada puede confirmarse o descartarse; en la ejecución Docker final no llegó a confirmarse y las réplicas convergieron en revisión 2. Esto demuestra que un timeout no significa fracaso ni descarte: para el cliente, el resultado queda desconocido hasta consultar o reintentar con el mismo request_id.",
    ]
    for text in scenarios:
        add_body(doc, text, style="Scenario", first_indent=False)
    add_heading(doc, "Costo observado", 2)
    add_body(doc,
        "<b>Resultado.</b> En Docker, las lecturas locales dashboard, get_order y kitchen_queue tuvieron medianas de 4 a 20 ms, frente a "
        "34 ms para submit_order en operación normal. Durante una partición, availability respondió en 3 ms y submit_order "
        "tardó 29 ms en la mayoría. Con failover, submit_order subió a 511 ms por detección, elección y reintento. Sin mayoría no hubo respuesta.",
        first_indent=False,
    )
    add_heading(doc, "Límites y conclusión", 2)
    add_body(doc,
        "Sin mayoría no hay disponibilidad de escritura y una lectura eventual puede quedar atrasada durante una partición. "
        "El log y la tabla de deduplicación crecen porque esta versión no implementa snapshots ni compactación. Tampoco se "
        "modelan corrupción deliberada, autenticación ni fallas bizantinas. Dentro de esas fronteras, la evidencia coincide "
        "con el diseño: OsteriaFlow conserva inventario, orden de servicio y efectos únicos ante caída de réplica, cambio de "
        "líder y partición, usando consenso solo donde un conflicto sería irreversible."
    )
    add_caption(doc, "Evidencia reproducible: historiales/validacion-final contiene los cinco historiales, las cinco salidas de check.py, los roles de las réplicas y el resumen global sin violaciones.")

    doc.save(OUTPUT)
    normalized = Document(OUTPUT)
    footer_element = normalized.sections[0].footer._element
    for child in list(footer_element):
        if child.tag == qn("w:tbl"):
            footer_element.remove(child)
    normalized.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    build()
