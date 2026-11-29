"""Build standalone binary fixtures with no personal details or external assets."""

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.resume_intelligence.fidelity import MAIN, WORD, _package, _zip, render_standard


OLD = 'Built booking API'
NEW = 'Built a booking API'
PHOTO = 'word/media/sample-portrait.png'
IMAGE_REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'


def portrait():
    """Draw a fictional portrait bitmap for picture and crop verification."""
    image = Image.new('RGB', (160, 190), '#cbdde9')
    sketch = ImageDraw.Draw(image)
    sketch.ellipse((27, 101, 132, 222), fill='#263c52')
    sketch.rectangle((68, 97, 92, 128), fill='#aa765d')
    sketch.ellipse((40, 22, 120, 113), fill='#bf886d')
    sketch.pieslice((33, 9, 125, 96), 183, 352, fill='#26252d')
    sketch.ellipse((57, 56, 67, 60), fill='#373331')
    sketch.ellipse((92, 56, 102, 60), fill='#373331')
    sketch.arc((68, 69, 91, 90), 15, 165, fill='#593822', width=3)
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    return buffer.getvalue()


def word_sample():
    parts = _package(render_standard('Sample Resume', 'docx'))
    parts['[Content_Types].xml'] = parts['[Content_Types].xml'].replace(
        b'</Types>', b'<Default Extension="png" ContentType="image/png"/>'
        b'<Override PartName="/word/header1.xml" '
        b'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/></Types>',
    )
    parts['word/_rels/document.xml.rels'] = (
        f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rIdPicture" Type="{IMAGE_REL}/image" Target="media/sample-portrait.png"/>'
        f'<Relationship Id="rIdHeader" Type="{IMAGE_REL}/header" Target="header1.xml"/></Relationships>'
    ).encode()
    parts['word/header1.xml'] = (
        f'<w:hdr xmlns:w="{WORD}"><w:p><w:r><w:t>Portfolio sample</w:t></w:r></w:p></w:hdr>'
    ).encode()
    parts[PHOTO] = portrait()
    drawing = (
        '<w:p><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
        '<wp:extent cx="540000" cy="640000"/><wp:docPr id="1" name="Portrait sample"/>'
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic><pic:nvPicPr><pic:cNvPr id="1" name="portrait.png"/><pic:cNvPicPr/></pic:nvPicPr>'
        '<pic:blipFill><a:blip r:embed="rIdPicture"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="540000" cy="640000"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
        '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
    )
    run_style = '<w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial"/><w:color w:val="1A5668"/><w:sz w:val="22"/></w:rPr>'
    cell = lambda value: (
        '<w:tc><w:tcPr><w:tcW w:w="1900" w:type="dxa"/></w:tcPr>'
        f'<w:p><w:r><w:t>{value}</w:t></w:r></w:p></w:tc>'
    )
    table = (
        '<w:tbl><w:tblPr><w:tblW w:w="3800" w:type="dxa"/><w:tblBorders>'
        '<w:top w:val="single" w:sz="8"/><w:bottom w:val="single" w:sz="8"/>'
        '<w:insideV w:val="single" w:sz="8"/></w:tblBorders></w:tblPr>'
        '<w:tblGrid><w:gridCol w:w="1900"/><w:gridCol w:w="1900"/></w:tblGrid>'
        f'<w:tr>{cell("Python")}{cell("SQL")}</w:tr></w:tbl>'
    )
    parts[MAIN] = (
        f'<w:document xmlns:w="{WORD}" xmlns:r="{IMAGE_REL}" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><w:body>'
        f'<w:p><w:r><w:t>Sample Resume</w:t></w:r></w:p>{drawing}'
        f'<w:p><w:r>{run_style}<w:t xml:space="preserve">Built </w:t></w:r>'
        f'<w:r>{run_style}<w:t>booking API</w:t></w:r></w:p>{table}'
        '<w:p><w:r><w:br w:type="column"/><w:t>Experience notes</w:t></w:r></w:p>'
        '<w:sectPr><w:headerReference w:type="default" r:id="rIdHeader"/>'
        '<w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1100" w:right="900" w:bottom="900" '
        'w:left="900" w:header="500" w:footer="500" w:gutter="0"/><w:cols w:num="2" w:space="720"/>'
        '</w:sectPr></w:body></w:document>'
    ).encode()
    return _zip(parts)


def pdf_sample(sentence=OLD, *, shifted=False, photo=True, pages=1, scan=False):
    buffer = BytesIO()
    document = canvas.Canvas(buffer, pagesize=letter)
    if photo:
        document.drawImage(ImageReader(BytesIO(portrait())), 70, 585, 47, 58)
    if not scan:
        document.setFont('Helvetica', 11)
        document.drawString(70, 725, 'Portfolio sample')
        document.drawString(70, 690, 'Sample Resume')
        document.setFillColorRGB(.1, .34, .41)
        document.drawString(70, 555, sentence)
        document.setFillColorRGB(0, 0, 0)
        document.rect(70, 486, 174, 40)
        document.line(157, 486, 157, 526)
        document.drawString(78, 503, 'Python')
        document.drawString(165, 503, 'SQL')
        document.drawString(340 if shifted else 320, 690, 'Experience notes')
    document.showPage()
    for _ in range(pages - 1):
        document.drawString(75, 680, 'Continuation page')
        document.showPage()
    document.save()
    return buffer.getvalue()


if __name__ == '__main__':
    destination = Path(__file__).parent
    (destination / 'formatted-resume.docx').write_bytes(word_sample())
    (destination / 'photo-columns-table.pdf').write_bytes(pdf_sample())
    (destination / 'image-only-resume.pdf').write_bytes(pdf_sample(scan=True))
