import asyncio
import os
from datetime import datetime
from io import BytesIO
from PIL import Image
import img2pdf
import logging
import zipfile
import shutil

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, FSInputFile, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

from sqlalchemy import create_engine, Column, Integer, String, DateTime, Boolean, BigInteger
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session

# PDF manipulation
from PyPDF2 import PdfReader, PdfWriter
from pdf2image import convert_from_path
from reportlab.lib.pagesizes import letter, A4
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image as RLImage
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT

# Document processing
from docx import Document
from openpyxl import load_workbook
from pptx import Presentation
import pdfkit

# Logging sozlamalari
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Bot tokeningizni kiriting
BOT_TOKEN = "7616620058:AAHnlCuvUrPT6pJvlXHqI-eFaNNhCKpDWrQ"
ADMIN_CHANNEL = "@manba_uz_lid"  # Admin kanal usernamesi yoki ID
ADMIN_ID = 6196411524  # Admin ID

# Database sozlamalari
DATABASE_URL = "sqlite:///bot_database.db"
engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


# Database modellari
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(BigInteger, unique=True, index=True)
    username = Column(String, nullable=True)
    full_name = Column(String)
    conversion_count = Column(Integer, default=0)
    is_blocked = Column(Boolean, default=False)
    invited_by = Column(BigInteger, nullable=True)
    invited_count = Column(Integer, default=0)
    registration_date = Column(DateTime, default=datetime.now)
    last_conversion = Column(DateTime, nullable=True)


# Database yaratish
Base.metadata.create_all(bind=engine)


# FSM States
class ConversionState(StatesGroup):
    waiting_for_conversion_type = State()


# Bot va Dispatcher
bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)
router = Router()


# Database funksiyalari
def get_user(db: Session, user_id: int):
    return db.query(User).filter(User.user_id == user_id).first()


def create_user(db: Session, user_id: int, username: str, full_name: str, invited_by: int = None):
    user = User(
        user_id=user_id,
        username=username,
        full_name=full_name,
        invited_by=invited_by
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def increment_conversion(db: Session, user_id: int):
    user = get_user(db, user_id)
    if user:
        user.conversion_count += 1
        user.last_conversion = datetime.now()
        db.commit()
        return user.conversion_count
    return 0


def check_and_block_user(db: Session, user_id: int) -> bool:
    user = get_user(db, user_id)
    if user and user.conversion_count >= 5:
        user.is_blocked = True
        db.commit()
        return True
    return False


def unblock_user(db: Session, user_id: int):
    user = get_user(db, user_id)
    if user:
        user.is_blocked = False
        user.conversion_count = 0
        db.commit()


def add_invited_user(db: Session, inviter_id: int):
    user = get_user(db, inviter_id)
    if user:
        user.invited_count += 1
        db.commit()
        return user.invited_count
    return 0


# ============ TO PDF CONVERSION FUNCTIONS ============

async def image_to_pdf(image_path: str, output_path: str):
    """Rasmni PDF ga o'tkazish"""
    try:
        img = Image.open(image_path)
        if img.mode == 'RGBA':
            img = img.convert('RGB')

        pdf_bytes = img2pdf.convert(image_path)
        with open(output_path, "wb") as f:
            f.write(pdf_bytes)
        return True
    except Exception as e:
        logger.error(f"Image to PDF error: {e}")
        return False


async def docx_to_pdf(doc_path: str, output_path: str):
    """Word dokumentni PDF ga o'tkazish"""
    try:
        doc = Document(doc_path)
        pdf = SimpleDocTemplate(output_path, pagesize=letter)
        styles = getSampleStyleSheet()
        story = []

        # Title style
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            textColor=colors.HexColor('#1a1a1a'),
            spaceAfter=30,
            alignment=TA_CENTER
        )

        # Normal style
        normal_style = ParagraphStyle(
            'CustomNormal',
            parent=styles['Normal'],
            fontSize=11,
            leading=14,
            spaceAfter=12
        )

        for para in doc.paragraphs:
            if para.text.strip():
                # Detect heading vs normal text
                if para.style.name.startswith('Heading'):
                    p = Paragraph(para.text, title_style)
                else:
                    p = Paragraph(para.text, normal_style)
                story.append(p)

        # Add tables if any
        for table in doc.tables:
            data = []
            for row in table.rows:
                row_data = [cell.text for cell in row.cells]
                data.append(row_data)

            if data:
                t = Table(data)
                t.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 10),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black)
                ]))
                story.append(t)
                story.append(Spacer(1, 20))

        pdf.build(story)
        return True
    except Exception as e:
        logger.error(f"DOCX to PDF error: {e}")
        return False


async def pptx_to_pdf(pptx_path: str, output_path: str):
    """PowerPoint ni PDF ga o'tkazish"""
    try:
        prs = Presentation(pptx_path)
        c = canvas.Canvas(output_path, pagesize=letter)
        width, height = letter

        for slide_num, slide in enumerate(prs.slides, 1):
            # Slide title
            c.setFont("Helvetica-Bold", 18)
            c.drawString(50, height - 50, f"Slide {slide_num}")

            y_position = height - 100
            c.setFont("Helvetica", 12)

            # Extract text from shapes
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    text = shape.text.strip()
                    # Wrap text
                    words = text.split()
                    line = ""
                    for word in words:
                        if len(line + word) < 80:
                            line += word + " "
                        else:
                            c.drawString(50, y_position, line)
                            y_position -= 20
                            line = word + " "
                            if y_position < 50:
                                c.showPage()
                                y_position = height - 50

                    if line:
                        c.drawString(50, y_position, line)
                        y_position -= 30

                    if y_position < 50:
                        c.showPage()
                        y_position = height - 50

            # New page for next slide
            if slide_num < len(prs.slides):
                c.showPage()

        c.save()
        return True
    except Exception as e:
        logger.error(f"PPTX to PDF error: {e}")
        return False


async def xlsx_to_pdf(excel_path: str, output_path: str):
    """Excel faylni PDF ga o'tkazish"""
    try:
        wb = load_workbook(excel_path)
        pdf = SimpleDocTemplate(output_path, pagesize=A4)
        elements = []
        styles = getSampleStyleSheet()

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]

            # Sheet title
            title = Paragraph(f"<b>{sheet_name}</b>", styles['Heading1'])
            elements.append(title)
            elements.append(Spacer(1, 20))

            # Get data
            data = []
            for row in ws.iter_rows(values_only=True):
                row_data = [str(cell) if cell is not None else "" for cell in row]
                data.append(row_data)

            if data:
                # Create table
                col_widths = [1.2 * inch] * len(data[0]) if data[0] else []
                table = Table(data, colWidths=col_widths)
                table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 9),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black),
                    ('FONTSIZE', (0, 1), (-1, -1), 8),
                ]))
                elements.append(table)

            elements.append(PageBreak())

        pdf.build(elements)
        return True
    except Exception as e:
        logger.error(f"XLSX to PDF error: {e}")
        return False


async def html_to_pdf(html_path: str, output_path: str):
    """HTML ni PDF ga o'tkazish"""
    try:
        # pdfkit ishlatish (wkhtmltopdf kerak)
        # Alternativa: weasyprint ishlatish mumkin
        options = {
            'page-size': 'A4',
            'encoding': 'UTF-8',
            'enable-local-file-access': None
        }
        pdfkit.from_file(html_path, output_path, options=options)
        return True
    except Exception as e:
        logger.error(f"HTML to PDF error: {e}")
        # Fallback: oddiy usul
        try:
            with open(html_path, 'r', encoding='utf-8') as f:
                html_content = f.read()

            from reportlab.platypus import Paragraph
            from reportlab.lib.styles import getSampleStyleSheet

            pdf = SimpleDocTemplate(output_path, pagesize=letter)
            styles = getSampleStyleSheet()
            story = []

            # HTML teglarini olib tashlash
            import re
            clean_text = re.sub('<[^<]+?>', '', html_content)

            for line in clean_text.split('\n'):
                if line.strip():
                    p = Paragraph(line.strip(), styles['Normal'])
                    story.append(p)
                    story.append(Spacer(1, 12))

            pdf.build(story)
            return True
        except Exception as e2:
            logger.error(f"HTML to PDF fallback error: {e2}")
            return False


# ============ FROM PDF CONVERSION FUNCTIONS ============

async def pdf_to_images(pdf_path: str, output_folder: str):
    """PDF dan rasmlar yaratish"""
    try:
        os.makedirs(output_folder, exist_ok=True)
        images = convert_from_path(pdf_path, dpi=200)

        image_paths = []
        for i, image in enumerate(images):
            image_path = os.path.join(output_folder, f'page_{i + 1}.jpg')
            image.save(image_path, 'JPEG')
            image_paths.append(image_path)

        return image_paths
    except Exception as e:
        logger.error(f"PDF to images error: {e}")
        return None


async def pdf_to_docx(pdf_path: str, output_path: str):
    """PDF dan Word yaratish"""
    try:
        from pdf2docx import Converter
        cv = Converter(pdf_path)
        cv.convert(output_path)
        cv.close()
        return True
    except Exception as e:
        logger.error(f"PDF to DOCX error: {e}")
        return False


async def pdf_to_pptx(pdf_path: str, output_path: str):
    """PDF dan PowerPoint yaratish"""
    try:
        # PDF'dan rasmlar olish
        images = convert_from_path(pdf_path, dpi=150)

        # PowerPoint yaratish
        prs = Presentation()
        prs.slide_width = 9144000  # 10 inches
        prs.slide_height = 6858000  # 7.5 inches

        for i, image in enumerate(images):
            # Rasmni saqlash
            img_path = f'temp_slide_{i}.png'
            image.save(img_path, 'PNG')

            # Slide qo'shish
            blank_slide_layout = prs.slide_layouts[6]  # Blank layout
            slide = prs.slides.add_slide(blank_slide_layout)

            # Rasmni slide ga qo'shish
            left = top = 0
            slide.shapes.add_picture(img_path, left, top,
                                     width=prs.slide_width,
                                     height=prs.slide_height)

            # Temp faylni o'chirish
            os.remove(img_path)

        prs.save(output_path)
        return True
    except Exception as e:
        logger.error(f"PDF to PPTX error: {e}")
        return False


async def pdf_to_xlsx(pdf_path: str, output_path: str):
    """PDF dan Excel yaratish"""
    try:
        # PDF'dan matnni o'qish
        reader = PdfReader(pdf_path)

        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "PDF Content"

        row = 1
        for page_num, page in enumerate(reader.pages, 1):
            text = page.extract_text()
            ws.cell(row=row, column=1, value=f"=== Sahifa {page_num} ===")
            row += 1

            for line in text.split('\n'):
                if line.strip():
                    ws.cell(row=row, column=1, value=line.strip())
                    row += 1

            row += 1  # Bo'sh qator

        wb.save(output_path)
        return True
    except Exception as e:
        logger.error(f"PDF to XLSX error: {e}")
        return False


async def pdf_to_pdfa(pdf_path: str, output_path: str):
    """PDF dan PDF/A yaratish"""
    try:
        reader = PdfReader(pdf_path)
        writer = PdfWriter()

        # Barcha sahifalarni ko'chirish
        for page in reader.pages:
            writer.add_page(page)

        # Metadata qo'shish (PDF/A uchun)
        writer.add_metadata({
            '/Title': 'PDF/A Document',
            '/Author': 'PDF Converter Bot',
            '/Subject': 'Converted to PDF/A',
            '/Creator': 'PDF Converter Bot',
            '/Producer': 'PDF Converter Bot',
        })

        # Saqlash
        with open(output_path, 'wb') as f:
            writer.write(f)

        return True
    except Exception as e:
        logger.error(f"PDF to PDF/A error: {e}")
        return False


# ============ KEYBOARD HELPERS ============

def get_conversion_keyboard():
    """Konvertatsiya turini tanlash uchun klaviatura"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📄 TO PDF", callback_data="mode_to_pdf"),
            InlineKeyboardButton(text="📤 FROM PDF", callback_data="mode_from_pdf")
        ]
    ])
    return keyboard


def get_to_pdf_keyboard():
    """TO PDF konvertatsiya variantlari"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🖼 JPG → PDF", callback_data="conv_jpg_pdf")],
        [InlineKeyboardButton(text="📝 WORD → PDF", callback_data="conv_word_pdf")],
        [InlineKeyboardButton(text="📊 POWERPOINT → PDF", callback_data="conv_ppt_pdf")],
        [InlineKeyboardButton(text="📈 EXCEL → PDF", callback_data="conv_excel_pdf")],
        [InlineKeyboardButton(text="🌐 HTML → PDF", callback_data="conv_html_pdf")],
        [InlineKeyboardButton(text="🔙 Orqaga", callback_data="back_to_main")]
    ])
    return keyboard


def get_from_pdf_keyboard():
    """FROM PDF konvertatsiya variantlari"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📷 PDF → JPG", callback_data="conv_pdf_jpg")],
        [InlineKeyboardButton(text="📝 PDF → WORD", callback_data="conv_pdf_word")],
        [InlineKeyboardButton(text="📊 PDF → POWERPOINT", callback_data="conv_pdf_ppt")],
        [InlineKeyboardButton(text="📈 PDF → EXCEL", callback_data="conv_pdf_excel")],
        [InlineKeyboardButton(text="📋 PDF → PDF/A", callback_data="conv_pdf_pdfa")],
        [InlineKeyboardButton(text="🔙 Orqaga", callback_data="back_to_main")]
    ])
    return keyboard


# ============ HANDLERS ============

@router.message(CommandStart())
async def start_handler(message: Message):
    db = SessionLocal()
    try:
        user = get_user(db, message.from_user.id)

        # Referal link tekshirish
        args = message.text.split()
        invited_by = None
        if len(args) > 1 and args[1].startswith('ref'):
            try:
                invited_by = int(args[1][3:])
            except:
                pass

        if not user:
            create_user(
                db,
                message.from_user.id,
                message.from_user.username,
                message.from_user.full_name,
                invited_by
            )

            # Agar kimdir taklif qilgan bo'lsa
            if invited_by:
                count = add_invited_user(db, invited_by)
                inviter = get_user(db, invited_by)

                # Agar 2 ta do'st taklif qilgan bo'lsa - unblock
                if inviter and inviter.is_blocked and count >= 2:
                    unblock_user(db, invited_by)
                    await bot.send_message(
                        invited_by,
                        "🎉 Tabriklaymiz! Siz 2 ta do'stingizni taklif qildingiz.\n"
                        "Endi botdan qayta foydalanishingiz mumkin!"
                    )

        welcome_text = (
            "👋 Assalomu alaykum!\n\n"
            "🤖 Men Professional File Converter Bot'man!\n\n"
            "📋 Men quyidagi konvertatsiyalarni amalga oshiraman:\n\n"
            "📥 <b>TO PDF:</b>\n"
            "• 🖼 JPG → PDF\n"
            "• 📝 WORD → PDF\n"
            "• 📊 POWERPOINT → PDF\n"
            "• 📈 EXCEL → PDF\n"
            "• 🌐 HTML → PDF\n\n"
            "📤 <b>FROM PDF:</b>\n"
            "• 📷 PDF → JPG\n"
            "• 📝 PDF → WORD\n"
            "• 📊 PDF → POWERPOINT\n"
            "• 📈 PDF → EXCEL\n"
            "• 📋 PDF → PDF/A\n\n"
            "❗️ <b>Muhim:</b> 5 marta konvertatsiyadan keyin "
            "2 ta do'stingizni taklif qilishingiz kerak!\n\n"
            "Konvertatsiya turini tanlang 👇"
        )

        await message.answer(welcome_text, reply_markup=get_conversion_keyboard(), parse_mode="HTML")
    finally:
        db.close()


@router.callback_query(F.data == "mode_to_pdf")
async def to_pdf_mode(callback: CallbackQuery):
    await callback.message.edit_text(
        "📥 <b>TO PDF Konvertatsiya</b>\n\n"
        "Qaysi formatdan PDF ga o'tkazmoqchisiz?\n"
        "Tanlang 👇",
        reply_markup=get_to_pdf_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "mode_from_pdf")
async def from_pdf_mode(callback: CallbackQuery):
    await callback.message.edit_text(
        "📤 <b>FROM PDF Konvertatsiya</b>\n\n"
        "PDF ni qaysi formatga o'tkazmoqchisiz?\n"
        "Tanlang 👇",
        reply_markup=get_from_pdf_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "back_to_main")
async def back_to_main(callback: CallbackQuery):
    await callback.message.edit_text(
        "🔄 Konvertatsiya turini tanlang:",
        reply_markup=get_conversion_keyboard()
    )
    await callback.answer()


@router.callback_query(F.data.startswith("conv_"))
async def conversion_type_selected(callback: CallbackQuery, state: FSMContext):
    conversion_type = callback.data.replace("conv_", "")
    await state.update_data(conversion_type=conversion_type)
    await state.set_state(ConversionState.waiting_for_conversion_type)

    # Conversion type bo'yicha xabar
    messages = {
        "jpg_pdf": "🖼 JPG rasmni yuboring, men uni PDF ga aylantirib beraman!",
        "word_pdf": "📝 WORD faylni yuboring (.docx)",
        "ppt_pdf": "📊 POWERPOINT faylni yuboring (.pptx)",
        "excel_pdf": "📈 EXCEL faylni yuboring (.xlsx)",
        "html_pdf": "🌐 HTML faylni yuboring (.html)",
        "pdf_jpg": "📷 PDF faylni yuboring, men uni JPG rasmlar ga aylantirib beraman!",
        "pdf_word": "📝 PDF faylni yuboring, men uni WORD ga aylantirib beraman!",
        "pdf_ppt": "📊 PDF faylni yuboring, men uni POWERPOINT ga aylantirib beraman!",
        "pdf_excel": "📈 PDF faylni yuboring, men uni EXCEL ga aylantirib beraman!",
        "pdf_pdfa": "📋 PDF faylni yuboring, men uni PDF/A formatiga aylantirib beraman!"
    }

    await callback.message.edit_text(messages.get(conversion_type, "Faylni yuboring!"))
    await callback.answer()


@router.message(ConversionState.waiting_for_conversion_type)
async def process_conversion(message: Message, state: FSMContext):
    db = SessionLocal()
    try:
        user = get_user(db, message.from_user.id)

        if not user:
            create_user(
                db,
                message.from_user.id,
                message.from_user.username,
                message.from_user.full_name
            )
            user = get_user(db, message.from_user.id)

        # Foydalanuvchi bloklangan bo'lsa
        if user.is_blocked:
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="📢 Kanalga obuna bo'lish",
                    url=f"https://t.me/{ADMIN_CHANNEL.replace('@', '')}"
                )],
                [InlineKeyboardButton(
                    text="✅ Obunani tekshirish",
                    callback_data="check_subscription"
                )]
            ])

            await message.answer(
                f"⚠️ Siz limitingizni tugattdingiz!\n\n"
                f"📢 Iltimos, avval {ADMIN_CHANNEL} kanaliga obuna bo'ling va "
                f"2 ta do'stingizni botga taklif qiling.\n\n"
                f"👥 Sizning referal linkingiz:\n"
                f"https://t.me/{(await bot.get_me()).username}?start=ref{message.from_user.id}\n\n"
                f"Taklif qilganlar: {user.invited_count}/2",
                reply_markup=keyboard
            )
            await state.clear()
            return

        # Fayl tekshirish
        if not message.document and not message.photo:
            await message.answer("❌ Iltimos, fayl yuboring!")
            return

        # State dan conversion type olish
        data = await state.get_data()
        conversion_type = data.get('conversion_type')

        if not conversion_type:
            await message.answer("❌ Xatolik! Iltimos, /start dan boshlang.")
            await state.clear()
            return

        # Status xabari
        status_msg = await message.answer("⏳ Fayl yuklab olinmoqda...")

        # Fayl yuklab olish
        file_id = message.document.file_id if message.document else message.photo[-1].file_id
        file = await bot.get_file(file_id)

        # Fayl nomini aniqlash
        if message.document:
            original_name = message.document.file_name
        else:
            original_name = f"photo_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"

        # Fayllarni saqlash
        input_path = f"downloads/{message.from_user.id}_{original_name}"
        os.makedirs("downloads", exist_ok=True)
        await bot.download_file(file.file_path, input_path)

        await status_msg.edit_text("🔄 Konvertatsiya qilinmoqda...")

        # Konvertatsiya
        success = False
        output_files = []

        if conversion_type == "jpg_pdf":
            output_path = f"downloads/{message.from_user.id}_output.pdf"
            success = await image_to_pdf(input_path, output_path)
            output_files = [output_path]

        elif conversion_type == "word_pdf":
            output_path = f"downloads/{message.from_user.id}_output.pdf"
            success = await docx_to_pdf(input_path, output_path)
            output_files = [output_path]

        elif conversion_type == "ppt_pdf":
            output_path = f"downloads/{message.from_user.id}_output.pdf"
            success = await pptx_to_pdf(input_path, output_path)
            output_files = [output_path]

        elif conversion_type == "excel_pdf":
            output_path = f"downloads/{message.from_user.id}_output.pdf"
            success = await xlsx_to_pdf(input_path, output_path)
            output_files = [output_path]

        elif conversion_type == "html_pdf":
            output_path = f"downloads/{message.from_user.id}_output.pdf"
            success = await html_to_pdf(input_path, output_path)
            output_files = [output_path]

        elif conversion_type == "pdf_jpg":
            output_folder = f"downloads/{message.from_user.id}_images"
            image_paths = await pdf_to_images(input_path, output_folder)
            if image_paths:
                success = True
                output_files = image_paths

        elif conversion_type == "pdf_word":
            output_path = f"downloads/{message.from_user.id}_output.docx"
            success = await pdf_to_docx(input_path, output_path)
            output_files = [output_path]

        elif conversion_type == "pdf_ppt":
            output_path = f"downloads/{message.from_user.id}_output.pptx"
            success = await pdf_to_pptx(input_path, output_path)
            output_files = [output_path]

        elif conversion_type == "pdf_excel":
            output_path = f"downloads/{message.from_user.id}_output.xlsx"
            success = await pdf_to_xlsx(input_path, output_path)
            output_files = [output_path]

        elif conversion_type == "pdf_pdfa":
            output_path = f"downloads/{message.from_user.id}_output_pdfa.pdf"
            success = await pdf_to_pdfa(input_path, output_path)
            output_files = [output_path]

        if success and output_files:
            await status_msg.edit_text("📤 Konvertatsiya muvaffaqiyatli! Fayl yuborilmoqda...")

            # Konvertatsiya sonini oshirish
            new_count = increment_conversion(db, message.from_user.id)

            # Agar bir nechta fayl bo'lsa (PDF -> JPG)
            if len(output_files) > 1:
                # ZIP yaratish
                zip_path = f"downloads/{message.from_user.id}_images.zip"
                with zipfile.ZipFile(zip_path, 'w') as zipf:
                    for img_path in output_files:
                        zipf.write(img_path, os.path.basename(img_path))

                # ZIP faylni yuborish
                await message.answer_document(
                    FSInputFile(zip_path),
                    caption=f"✅ Konvertatsiya muvaffaqiyatli!\n"
                            f"📊 Sizning konvertatsiyalar soni: {new_count}/5"
                )

                # Temp fayllarni tozalash
                os.remove(zip_path)
                shutil.rmtree(output_folder, ignore_errors=True)

            else:
                # Bitta faylni yuborish
                await message.answer_document(
                    FSInputFile(output_files[0]),
                    caption=f"✅ Konvertatsiya muvaffaqiyatli!\n"
                            f"📊 Sizning konvertatsiyalar soni: {new_count}/5"
                )

            # Agar 5 marta konvertatsiya bo'lsa, bloklash
            if new_count >= 5:
                check_and_block_user(db, message.from_user.id)

                # Kanal linkini yuborish
                keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(
                        text="📢 Kanalga obuna bo'lish",
                        url=f"https://t.me/{ADMIN_CHANNEL.replace('@', '')}"
                    )],
                    [InlineKeyboardButton(
                        text="👥 Do'stlarni taklif qilish",
                        callback_data="invite_friends"
                    )]
                ])

                await message.answer(
                    f"⚠️ Siz 5 marta konvertatsiya qildingiz!\n\n"
                    f"📢 Iltimos, {ADMIN_CHANNEL} kanaliga obuna bo'ling va "
                    f"2 ta do'stingizni botga taklif qiling.\n\n"
                    f"👥 Sizning referal linkingiz:\n"
                    f"https://t.me/{(await bot.get_me()).username}?start=ref{message.from_user.id}\n\n"
                    f"Taklif qilganlar: {user.invited_count}/2",
                    reply_markup=keyboard
                )

            # Temp fayllarni tozalash
            for file_path in output_files + [input_path]:
                if os.path.exists(file_path):
                    os.remove(file_path)

        else:
            await status_msg.edit_text("❌ Konvertatsiya muvaffaqiyatsiz! Iltimos, boshqa fayl yuboring.")

        await state.clear()

    except Exception as e:
        logger.error(f"Conversion error: {e}")
        await message.answer("❌ Xatolik yuz berdi! Iltimos, qaytadan urinib ko'ring.")
        await state.clear()
    finally:
        db.close()


@router.callback_query(F.data == "check_subscription")
async def check_subscription(callback: CallbackQuery):
    db = SessionLocal()
    try:
        user = get_user(db, callback.from_user.id)

        if not user:
            await callback.answer("Xatolik! /start ni bosing.")
            return

        # Kanalga obuna bo'lganligini tekshirish
        try:
            member = await bot.get_chat_member(ADMIN_CHANNEL, callback.from_user.id)
            is_subscribed = member.status in ['member', 'administrator', 'creator']
        except:
            is_subscribed = False

        if is_subscribed and user.invited_count >= 2:
            unblock_user(db, callback.from_user.id)
            await callback.message.edit_text(
                "🎉 Tabriklaymiz! Siz kanalga obuna bo'ldingiz va 2 ta do'stingizni taklif qildingiz.\n\n"
                "✅ Endi botdan qayta foydalanishingiz mumkin!",
                reply_markup=get_conversion_keyboard()
            )
        else:
            await callback.answer(
                f"❌ Siz hali kanalga obuna bo'lmagansiz yoki 2 ta do'stingizni taklif qilmagansiz!\n"
                f"Taklif qilganlar: {user.invited_count}/2",
                show_alert=True
            )

    finally:
        db.close()


@router.callback_query(F.data == "invite_friends")
async def invite_friends(callback: CallbackQuery):
    db = SessionLocal()
    try:
        user = get_user(db, callback.from_user.id)

        if not user:
            await callback.answer("Xatolik! /start ni bosing.")
            return

        bot_username = (await bot.get_me()).username
        referral_link = f"https://t.me/{bot_username}?start=ref{callback.from_user.id}"

        invite_text = (
            f"👋 Do'stlaringizni taklif qiling!\n\n"
            f"📎 Sizning taklif havolangiz:\n"
            f"<code>{referral_link}</code>\n\n"
            f"📊 Joriy holat: {user.invited_count}/2 ta do'st taklif qilgansiz\n\n"
            f"✅ 2 ta do'stingiz botga kirgandan so'ng, siz qayta foydalana olasiz!"
        )

        await callback.message.edit_text(
            invite_text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📤 Havolani ulashish", url=f"tg://msg_url?text={referral_link}")],
                [InlineKeyboardButton(text="🔄 Holatni tekshirish", callback_data="check_subscription")],
                [InlineKeyboardButton(text="🔙 Bosh menyu", callback_data="back_to_main")]
            ]),
            parse_mode="HTML"
        )

    finally:
        db.close()


@router.message(Command("stats"))
async def stats_command(message: Message):
    """Admin statistikasi"""
    if message.from_user.id != ADMIN_ID:
        await message.answer("❌ Sizda bu buyruqni ishlatish huquqi yo'q!")
        return

    db = SessionLocal()
    try:
        total_users = db.query(User).count()
        active_today = db.query(User).filter(
            User.last_conversion >= datetime.now().date()
        ).count()
        total_conversions = db.query(User.conversion_count).scalar() or 0
        blocked_users = db.query(User).filter(User.is_blocked == True).count()

        stats_text = (
            "📊 <b>Bot Statistikasi</b>\n\n"
            f"👥 Jami foydalanuvchilar: {total_users}\n"
            f"📈 Bugun faol: {active_today}\n"
            f"🔄 Jami konvertatsiyalar: {total_conversions}\n"
            f"🚫 Bloklanganlar: {blocked_users}\n"
            f"📅 Hisobot vaqti: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )

        await message.answer(stats_text, parse_mode="HTML")

    finally:
        db.close()


@router.message(Command("broadcast"))
async def broadcast_command(message: Message):
    """Xabar yuborish (admin uchun)"""
    if message.from_user.id != ADMIN_ID:
        await message.answer("❌ Sizda bu buyruqni ishlatish huquqi yo'q!")
        return

    if not message.reply_to_message:
        await message.answer("❌ Iltimos, yubormoqchi bo'lgan xabaringizni reply qiling!")
        return

    db = SessionLocal()
    try:
        users = db.query(User).all()
        total = len(users)
        success = 0
        failed = 0

        status_msg = await message.answer(f"📤 Xabar yuborilmoqda... 0/{total}")

        for user in users:
            try:
                await bot.copy_message(
                    user.user_id,
                    message.chat.id,
                    message.reply_to_message.message_id
                )
                success += 1
            except Exception as e:
                logger.error(f"Broadcast error for user {user.user_id}: {e}")
                failed += 1

            if (success + failed) % 10 == 0:
                await status_msg.edit_text(
                    f"📤 Xabar yuborilmoqda... {success + failed}/{total}\n"
                    f"✅ Muvaffaqiyatli: {success}\n"
                    f"❌ Xatolik: {failed}"
                )

        await status_msg.edit_text(
            f"✅ Xabar yuborish yakunlandi!\n"
            f"📊 Natijalar:\n"
            f"• Jami: {total}\n"
            f"• ✅ Muvaffaqiyatli: {success}\n"
            f"• ❌ Xatolik: {failed}"
        )

    finally:
        db.close()


# Fayl formatlarini tekshirish
SUPPORTED_EXTENSIONS = {
    'jpg': ['jpg', 'jpeg', 'png', 'bmp', 'gif', 'tiff'],
    'docx': ['docx', 'doc'],
    'pptx': ['pptx', 'ppt'],
    'xlsx': ['xlsx', 'xls'],
    'html': ['html', 'htm'],
    'pdf': ['pdf']
}


def get_file_extension(filename: str) -> str:
    return filename.lower().split('.')[-1] if '.' in filename else ''


def is_supported_format(filename: str, conversion_type: str) -> bool:
    ext = get_file_extension(filename)

    format_checks = {
        'jpg_pdf': ext in SUPPORTED_EXTENSIONS['jpg'],
        'word_pdf': ext in SUPPORTED_EXTENSIONS['docx'],
        'ppt_pdf': ext in SUPPORTED_EXTENSIONS['pptx'],
        'excel_pdf': ext in SUPPORTED_EXTENSIONS['xlsx'],
        'html_pdf': ext in SUPPORTED_EXTENSIONS['html'],
        'pdf_jpg': ext in SUPPORTED_EXTENSIONS['pdf'],
        'pdf_word': ext in SUPPORTED_EXTENSIONS['pdf'],
        'pdf_ppt': ext in SUPPORTED_EXTENSIONS['pdf'],
        'pdf_excel': ext in SUPPORTED_EXTENSIONS['pdf'],
        'pdf_pdfa': ext in SUPPORTED_EXTENSIONS['pdf']
    }

    return format_checks.get(conversion_type, False)


# Error handlers
@router.errors()
async def error_handler(update, exception):
    logger.error(f"Update {update} caused error {exception}")
    return True


async def main():
    # Routerlarni qo'shish
    dp.include_router(router)

    # Botni ishga tushirish
    await dp.start_polling(bot)


if __name__ == "__main__":
    # Kerakli papkalarni yaratish
    os.makedirs("downloads", exist_ok=True)

    # Botni ishga tushirish
    asyncio.run(main())
