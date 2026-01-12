from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, make_response, send_file
import mysql.connector
import json
import os
import csv
import io
import re
import unicodedata
from io import BytesIO
import random
import re
from datetime import datetime, date, time, timedelta
from collections import defaultdict, Counter
from openpyxl import load_workbook
from werkzeug.utils import secure_filename

try:
	from reportlab.lib import colors as _rl_colors
	from reportlab.lib.pagesizes import A4 as _rl_A4, landscape as _rl_landscape
	from reportlab.platypus import SimpleDocTemplate as _rl_SimpleDocTemplate, Table as _rl_Table, TableStyle as _rl_TableStyle, Paragraph as _rl_Paragraph, Spacer as _rl_Spacer
	from reportlab.lib.styles import getSampleStyleSheet as _rl_getSampleStyleSheet
	from reportlab.lib.units import cm as _rl_cm
	_REPORTLAB_AVAILABLE = True
except ImportError:  # ReportLab yüklü değilse PDF ızgara dışa aktarma devre dışı kalır
	_REPORTLAB_AVAILABLE = False

try:
	import xlrd  # .xls dosyalarını okumak için
except ImportError:
	xlrd = None


app = Flask(__name__)
app.secret_key = "super-secret-key"  # Uygulamanın oturum anahtarını tanımlar

# MySQL bağlantı ayarları (JSON dosyasından)

CONFIG_FILE = os.path.join(os.path.dirname(__file__), "db_config.json")

with open(CONFIG_FILE, "r", encoding="utf-8") as f:
	db_config = json.load(f)


def get_connection():
	"""MySQL veritabanına yeni bir bağlantı döndürür."""
	return mysql.connector.connect(**db_config)


def init_db():
	"""Veritabanını ve örnek kullanıcıları oluşturur (yoksa)."""
	db_name = db_config["database"]

	# Veritabanı server'ına bağlan (veritabanı ismi olmadan)
	conn = mysql.connector.connect(
		host=db_config["host"],
		user=db_config["user"],
		password=db_config["password"],
	)
	cur = conn.cursor()

	# Veritabanı yoksa oluştur
	cur.execute(
		f"CREATE DATABASE IF NOT EXISTS {db_name} "
		"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
	)
	cur.close()
	conn.close()

	# Oluşturulan/verili veritabanına bağlan
	conn = get_connection()
	cur = conn.cursor()

	# ----------------------
	# TEMEL KULLANICI TABLOSU
	# ----------------------
	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS users (
			id INT AUTO_INCREMENT PRIMARY KEY,
			username VARCHAR(50) UNIQUE NOT NULL,
			password VARCHAR(100) NOT NULL,
			role ENUM('admin','bolum_yetkilisi','ogretim_uyesi','ogrenci') NOT NULL,
			full_name VARCHAR(100)
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	# ----------------------
	# KULLANICI ONBOARDING / TANITIM DURUMLARI
	# ----------------------
	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS user_onboarding (
			user_id INT PRIMARY KEY,
			admin_intro_state ENUM('pending','completed','declined') NOT NULL DEFAULT 'pending',
			admin_intro_updated_at DATETIME NULL,
			dept_head_intro_state ENUM('pending','completed','declined') NOT NULL DEFAULT 'pending',
			dept_head_intro_updated_at DATETIME NULL,
			instructor_intro_state ENUM('pending','completed','declined') NOT NULL DEFAULT 'pending',
			instructor_intro_updated_at DATETIME NULL,
			student_intro_state ENUM('pending','completed','declined') NOT NULL DEFAULT 'pending',
			student_intro_updated_at DATETIME NULL,
			FOREIGN KEY (user_id) REFERENCES users(id)
				ON DELETE CASCADE ON UPDATE CASCADE
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)
	# Eski veritabanlarında kolon eksikse ekle / genişlet
	try:
		cur.execute("ALTER TABLE user_onboarding ADD COLUMN admin_intro_state ENUM('pending','completed','declined') NOT NULL DEFAULT 'pending'")
	except mysql.connector.Error:
		pass
	try:
		cur.execute("ALTER TABLE user_onboarding ADD COLUMN admin_intro_updated_at DATETIME NULL")
	except mysql.connector.Error:
		pass
	try:
		cur.execute("ALTER TABLE user_onboarding ADD COLUMN dept_head_intro_state ENUM('pending','completed','declined') NOT NULL DEFAULT 'pending'")
	except mysql.connector.Error:
		pass
	try:
		cur.execute("ALTER TABLE user_onboarding ADD COLUMN dept_head_intro_updated_at DATETIME NULL")
	except mysql.connector.Error:
		pass
	try:
		cur.execute("ALTER TABLE user_onboarding ADD COLUMN instructor_intro_state ENUM('pending','completed','declined') NOT NULL DEFAULT 'pending'")
	except mysql.connector.Error:
		pass
	try:
		cur.execute("ALTER TABLE user_onboarding ADD COLUMN instructor_intro_updated_at DATETIME NULL")
	except mysql.connector.Error:
		pass
	try:
		cur.execute("ALTER TABLE user_onboarding ADD COLUMN student_intro_state ENUM('pending','completed','declined') NOT NULL DEFAULT 'pending'")
	except mysql.connector.Error:
		pass
	try:
		cur.execute("ALTER TABLE user_onboarding ADD COLUMN student_intro_updated_at DATETIME NULL")
	except mysql.connector.Error:
		pass
	
	# Mevcut users tablosuna full_name kolonu ekle (eğer yoksa)
	try:
		cur.execute("ALTER TABLE users ADD COLUMN full_name VARCHAR(100)")
	except mysql.connector.Error:
		pass  # Kolon zaten varsa hata verme

	# ----------------------
	# FAKÜLTE / BÖLÜM
	# ----------------------
	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS faculties (
			id INT AUTO_INCREMENT PRIMARY KEY,
			name VARCHAR(255) NOT NULL
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	# Mevcut veritabanlarında name kolonu daha kısa ise genişlet
	try:
		cur.execute(
			"""
			ALTER TABLE faculties
			MODIFY COLUMN name VARCHAR(255) NOT NULL
			"""
		)
	except mysql.connector.Error:
		pass

	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS departments (
			id INT AUTO_INCREMENT PRIMARY KEY,
			faculty_id INT NOT NULL,
			name VARCHAR(255) NOT NULL,
			FOREIGN KEY (faculty_id) REFERENCES faculties(id)
				ON DELETE CASCADE ON UPDATE CASCADE
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	# Mevcut veritabanlarında name kolonu daha kısa ise genişlet
	try:
		cur.execute(
			"""
			ALTER TABLE departments
			MODIFY COLUMN name VARCHAR(255) NOT NULL
			"""
		)
	except mysql.connector.Error:
		pass

	# Varsayılan fakülteleri ekle (yoksa)
	for default_faculty in [
		"MÜHENDİSLİK VE DOĞA BİLİMLERİ FAKÜLTESİ",
		"SOSYAL VE BEŞERİ BİLİMLER FAKÜLTESİ",
		"AVRUPA MESLEK YÜKSEKOKULU",
	]:
		_ensure_faculty(conn, default_faculty)

	# ----------------------
	# DERSLİKLER
	# ----------------------
	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS classrooms (
			id INT AUTO_INCREMENT PRIMARY KEY,
			name VARCHAR(50) NOT NULL,
			capacity INT NOT NULL,
			is_available TINYINT(1) NOT NULL DEFAULT 1,
			near_info VARCHAR(255) NULL
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	# Yeni kolonlar: blok ve yakın derslikler (ileride kullanılacak)
	try:
		cur.execute("ALTER TABLE classrooms ADD COLUMN block VARCHAR(20) NULL")
	except mysql.connector.Error:
		pass
	try:
		cur.execute("ALTER TABLE classrooms ADD COLUMN nearby_classrooms TEXT NULL")
	except mysql.connector.Error:
		pass

	# ----------------------
	# ÖĞRETİM ÜYELERİ
	# ----------------------
	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS instructors (
			id INT AUTO_INCREMENT PRIMARY KEY,
			user_id INT NULL,
			department_id INT NULL,
			full_name VARCHAR(100) NOT NULL,
			is_virtual TINYINT(1) NOT NULL DEFAULT 0,
			FOREIGN KEY (user_id) REFERENCES users(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (department_id) REFERENCES departments(id)
				ON DELETE CASCADE ON UPDATE CASCADE
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	# Mevcut veritabanlarında sanal gözetmen desteği için kolon/nullable migrasyonları
	try:
		cur.execute("ALTER TABLE instructors ADD COLUMN is_virtual TINYINT(1) NOT NULL DEFAULT 0")
	except mysql.connector.Error:
		pass
	try:
		cur.execute("ALTER TABLE instructors MODIFY user_id INT NULL")
	except mysql.connector.Error:
		pass
	try:
		cur.execute("ALTER TABLE instructors MODIFY department_id INT NULL")
	except mysql.connector.Error:
		pass

	# Çoklu bölüm desteği için ilişki tablosu: bir instructor birden fazla bölümde olabilir
	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS instructor_departments (
			id INT AUTO_INCREMENT PRIMARY KEY,
			instructor_id INT NOT NULL,
			department_id INT NOT NULL,
			UNIQUE KEY uq_inst_dept (instructor_id, department_id),
			FOREIGN KEY (instructor_id) REFERENCES instructors(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (department_id) REFERENCES departments(id)
				ON DELETE CASCADE ON UPDATE CASCADE
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	# ----------------------
	# DERSLER
	# ----------------------
	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS courses (
			id INT AUTO_INCREMENT PRIMARY KEY,
			name VARCHAR(255) NOT NULL,
			department_id INT NOT NULL,
			instructor_id INT NOT NULL,
			student_count INT NOT NULL DEFAULT 0,
			exam_duration VARCHAR(10) DEFAULT '60',
			exam_type ENUM('yazili','uygulama','proje','diger') DEFAULT 'yazili',
			exam_exists TINYINT(1) NOT NULL DEFAULT 1,
			special_notes TEXT NULL,
			assigned_classroom_id INT NULL,
			FOREIGN KEY (assigned_classroom_id) REFERENCES classrooms(id)
				ON DELETE SET NULL ON UPDATE CASCADE,
			FOREIGN KEY (department_id) REFERENCES departments(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (instructor_id) REFERENCES instructors(id)
				ON DELETE CASCADE ON UPDATE CASCADE
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	# Mevcut veritabanlarında name kolonu daha kısa ise genişlet
	try:
		cur.execute(
			"""
			ALTER TABLE courses
			MODIFY COLUMN name VARCHAR(255) NOT NULL
			"""
		)
	except mysql.connector.Error:
		pass

	# exam_duration alanını serbest dakika değeri tutacak şekilde VARCHAR olarak kullanır
	try:
		cur.execute(
			"""
			ALTER TABLE courses
			MODIFY COLUMN exam_duration VARCHAR(10) DEFAULT '60'
			"""
		)
	except mysql.connector.Error:
		pass

	# assigned_classroom_id kolonu yoksa ekle.
	try:
		cur.execute("ALTER TABLE courses ADD COLUMN assigned_classroom_id INT NULL")
		cur.execute("ALTER TABLE courses ADD CONSTRAINT fk_courses_assigned_classroom FOREIGN KEY (assigned_classroom_id) REFERENCES classrooms(id) ON DELETE SET NULL ON UPDATE CASCADE")
	except mysql.connector.Error:
		pass

	# ----------------------
	# ÖĞRENCİLER
	# ----------------------
	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS students (
			id INT AUTO_INCREMENT PRIMARY KEY,
			user_id INT NOT NULL,
			department_id INT NOT NULL,
			full_name VARCHAR(100) NOT NULL,
			FOREIGN KEY (user_id) REFERENCES users(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (department_id) REFERENCES departments(id)
				ON DELETE CASCADE ON UPDATE CASCADE
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS student_courses (
			id INT AUTO_INCREMENT PRIMARY KEY,
			student_id INT NOT NULL,
			course_id INT NOT NULL,
			note TEXT NULL,
			FOREIGN KEY (student_id) REFERENCES students(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (course_id) REFERENCES courses(id)
				ON DELETE CASCADE ON UPDATE CASCADE
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	# Mevcut veritabanlarında note kolonu yoksa ekle
	try:
		cur.execute(
			"""
			ALTER TABLE student_courses
			ADD COLUMN note TEXT NULL
			"""
		)
	except mysql.connector.Error:
		pass

	# Öğrenci ders kaydı değişince dersin öğrenci sayısını otomatik güncelleyen tetikleyiciler
	# (Her başlangıçta var olan tetikleyiciler düşürülür, sonra yeniden oluşturulur.)
	cur.execute("DROP TRIGGER IF EXISTS trg_student_courses_after_insert")
	cur.execute(
		"""
		CREATE TRIGGER trg_student_courses_after_insert
		AFTER INSERT ON student_courses
		FOR EACH ROW
			UPDATE courses
			SET student_count = student_count + 1
			WHERE id = NEW.course_id
		"""
	)
	cur.execute("DROP TRIGGER IF EXISTS trg_student_courses_after_delete")
	cur.execute(
		"""
		CREATE TRIGGER trg_student_courses_after_delete
		AFTER DELETE ON student_courses
		FOR EACH ROW
			UPDATE courses
			SET student_count = GREATEST(student_count - 1, 0)
			WHERE id = OLD.course_id
		"""
	)

	# ----------------------
	# BÖLÜM YETKİLİLERİ
	# ----------------------
	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS department_officials (
			id INT AUTO_INCREMENT PRIMARY KEY,
			user_id INT NOT NULL,
			department_id INT NOT NULL,
			FOREIGN KEY (user_id) REFERENCES users(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (department_id) REFERENCES departments(id)
				ON DELETE CASCADE ON UPDATE CASCADE
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	# ----------------------
	# ÖĞRETİM ÜYESİ MÜSAİTLİKLERİ
	# ----------------------
	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS instructor_availabilities (
			id INT AUTO_INCREMENT PRIMARY KEY,
			instructor_id INT NOT NULL,
			day_of_week ENUM('Pazartesi','Salı','Çarşamba','Perşembe','Cuma','Cumartesi','Pazar') NOT NULL,
			start_time TIME NOT NULL,
			end_time TIME NOT NULL,
			FOREIGN KEY (instructor_id) REFERENCES instructors(id)
				ON DELETE CASCADE ON UPDATE CASCADE
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	# ----------------------
	# SINAVLAR VE DERSLİK ATAMALARI
	# ----------------------
	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS exams (
			id INT AUTO_INCREMENT PRIMARY KEY,
			course_id INT NOT NULL,
			exam_date DATE NOT NULL,
			start_time TIME NOT NULL,
			end_time TIME NOT NULL,
			exam_type ENUM('yazili','uygulama','proje','diger') DEFAULT 'yazili',
			FOREIGN KEY (course_id) REFERENCES courses(id)
				ON DELETE CASCADE ON UPDATE CASCADE
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS exam_classrooms (
			id INT AUTO_INCREMENT PRIMARY KEY,
			exam_id INT NOT NULL,
			classroom_id INT NOT NULL,
			assigned_student_count INT NOT NULL DEFAULT 0,
			FOREIGN KEY (exam_id) REFERENCES exams(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (classroom_id) REFERENCES classrooms(id)
				ON DELETE CASCADE ON UPDATE CASCADE
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	# Öğrencilerin sınav için atandığı derslikleri tutan tablo
	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS exam_student_classrooms (
			id INT AUTO_INCREMENT PRIMARY KEY,
			exam_id INT NOT NULL,
			student_id INT NOT NULL,
			classroom_id INT NOT NULL,
			FOREIGN KEY (exam_id) REFERENCES exams(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (student_id) REFERENCES students(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (classroom_id) REFERENCES classrooms(id)
				ON DELETE CASCADE ON UPDATE CASCADE
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	# Gözetmen öğretim üyeleri (sınav başına birden fazla öğretim üyesi atanabilir)
	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS exam_invigilators (
			id INT AUTO_INCREMENT PRIMARY KEY,
			exam_id INT NOT NULL,
			instructor_id INT NOT NULL,
			classroom_id INT NULL,
			FOREIGN KEY (exam_id) REFERENCES exams(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (instructor_id) REFERENCES instructors(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (classroom_id) REFERENCES classrooms(id)
				ON DELETE CASCADE ON UPDATE CASCADE
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	# ----------------------
	# EK GÖZETMEN TALEPLERİ (Öğretim üyesi -> Bölüm yetkilisi)
	# ----------------------
	cur.execute(
		"""
		CREATE TABLE IF NOT EXISTS additional_invigilator_requests (
			id INT AUTO_INCREMENT PRIMARY KEY,
			exam_id INT NOT NULL,
			classroom_id INT NOT NULL,
			requested_by_instructor_id INT NOT NULL,
			department_id INT NOT NULL,
			status ENUM('pending','assigned','rejected') NOT NULL DEFAULT 'pending',
			assigned_instructor_id INT NULL,
			created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
			resolved_at DATETIME NULL,
			FOREIGN KEY (exam_id) REFERENCES exams(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (classroom_id) REFERENCES classrooms(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (requested_by_instructor_id) REFERENCES instructors(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (department_id) REFERENCES departments(id)
				ON DELETE CASCADE ON UPDATE CASCADE,
			FOREIGN KEY (assigned_instructor_id) REFERENCES instructors(id)
				ON DELETE SET NULL ON UPDATE CASCADE
		) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
		"""
	)

	# Mevcut veritabanlarında classroom_id kolonu yoksa ekle
	try:
		cur.execute(
			"""
			ALTER TABLE exam_invigilators
			ADD COLUMN classroom_id INT NULL,
			ADD CONSTRAINT fk_exam_invigilators_classroom
				FOREIGN KEY (classroom_id) REFERENCES classrooms(id)
				ON DELETE CASCADE ON UPDATE CASCADE
			"""
		)
	except mysql.connector.Error:
		pass

	# additional_invigilator_requests için eski veritabanlarında kolon/migrasyon gerekirse uyumlu kalalım
	try:
		cur.execute("ALTER TABLE additional_invigilator_requests ADD COLUMN resolved_at DATETIME NULL")
	except mysql.connector.Error:
		pass

	# ----------------------
	# ADMIN KULLANICISI (Sadece admin1 otomatik eklenir)
	# ----------------------
	cur.execute("SELECT id FROM users WHERE username=%s", ("admin1",))
	if cur.fetchone() is None:
		cur.execute(
			"INSERT INTO users (username, password, role, full_name) VALUES (%s, %s, %s, %s)",
			("admin1", "1234", "admin", "Sistem Yöneticisi"),
		)

	# Mevcut instructor kayıtlarını çoklu bölüm yapısına uyarlayan migrasyonu çalıştır
	migrate_instructors_to_multi_departments()

	conn.commit()
	cur.close()
	conn.close()


def _norm_header(value: str) -> str:
	"""Başlık hücresi metnini eşleştirmeye uygun şekilde normalize eder."""
	text = str(value or "").strip().lower()
	text = text.replace("İ", "i").replace("I", "i")
	# Türkçe karakterleri basitçe Latin karşılıklarına indirgeme
	text = (
		text.replace("ş", "s")
		.replace("ğ", "g")
		.replace("ü", "u")
		.replace("ö", "o")
		.replace("ç", "c")
		.replace("ı", "i")
	)
	text = re.sub(r"\s+", " ", text)
	return text


def _norm_classroom_key(value: str) -> str:
	"""Derslik adlarını esnek eşleştirme için normalize eder.

	Örnekler:
	- 'AMFİ A' == 'AMFİA'
	- Türkçe i/İ/ı dönüşümleri ve aksan işaretleri yönetilir
	"""
	text = str(value or "").strip()
	# Unicode normalizasyondan önce Türkçe i/İ/ı durumunu ele al
	text = text.replace("ı", "i").replace("İ", "I")
	text = unicodedata.normalize("NFKD", text)
	text = "".join(ch for ch in text if not unicodedata.combining(ch))
	text = text.lower()
	# Boşluk/noktalama kaldır; sadece a-z0-9 bırak
	text = re.sub(r"[^0-9a-z]+", "", text)
	return text


def _read_xlsx_first_sheet_rows(file_bytes: bytes):
	"""İlk XLSX sayfasından (başlıklar, satırlar) döndürür."""
	try:
		from openpyxl import load_workbook
	except Exception as e:
		raise RuntimeError(
			"XLSX içe aktarma için openpyxl gereklidir. Kurulum: pip install openpyxl"
		) from e

	wb = load_workbook(filename=BytesIO(file_bytes), data_only=True)
	ws = wb.worksheets[0]
	all_rows = []
	for row in ws.iter_rows(values_only=True):
		all_rows.append(list(row))
	if not all_rows:
		return [], []
	headers = [str(c).strip() if c is not None else "" for c in all_rows[0]]
	return headers, all_rows[1:]


def _resolve_column_indexes(headers, required_keys):
	"""Başlıklara göre kolon indekslerini bulur; bulunamazsa ilk N kolona düşer."""
	norm_headers = [_norm_header(h) for h in headers]
	idx = {}
	for key, aliases in required_keys.items():
		found = None
		for a in aliases:
			alias = _norm_header(a)
			for i, h in enumerate(norm_headers):
				if not h:
					continue
				# Tam eşleşme veya içeriyor eşleşmesi
				if h == alias or alias in h:
					found = i
					break
				if found is not None:
					break
			if found is not None:
				break
			if found is not None:
				break
		idx[key] = found
	# Geri dönüş: ilk kolonlar
	if any(idx[k] is None for k in required_keys.keys()):
		ordered = list(required_keys.keys())
		for i, key in enumerate(ordered):
			if idx[key] is None:
				idx[key] = i
	return idx


# ----------------------
# XLS SINIF LİSTESİ İÇE AKTARMA YARDIMCILARI
# ----------------------


def _normalize_text(val):
	"""Excel'den gelen metinleri sadeleştirir (trim + tek boşluk)."""
	if val is None:
		return ""
	text = str(val).strip()
	# Birden fazla boşluğu teke indir
	return re.sub(r"\s+", " ", text)


def _ensure_faculty(conn, faculty_name):
	"""Verilen fakülte adının `faculties` tablosunda var olmasını garanti eder ve fakülte id döndürür."""
	faculty_name = _normalize_text(faculty_name)
	if not faculty_name:
		return None
	cur = conn.cursor(dictionary=True)
	cur.execute("SELECT id FROM faculties WHERE name=%s", (faculty_name,))
	row = cur.fetchone()
	if row:
		cur.close()
		return row["id"]
	cur.execute("INSERT INTO faculties (name) VALUES (%s)", (faculty_name,))
	conn.commit()
	fid = cur.lastrowid
	cur.close()
	return fid


# Sabit fakülte/bölüm eşleştirmeleri (adı -> fakülte adı).
_DEPARTMENT_TO_FACULTY = {
	# MÜHENDİSLİK VE DOĞA BİLİMLERİ FAKÜLTESİ
	"BİLGİSAYAR MÜHENDİSLİĞİ": "MÜHENDİSLİK VE DOĞA BİLİMLERİ FAKÜLTESİ",
	"YAZILIM MÜHENDİSLİĞİ": "MÜHENDİSLİK VE DOĞA BİLİMLERİ FAKÜLTESİ",
	# SOSYAL VE BEŞERİ BİLİMLER FAKÜLTESİ
	"PSİKOLOJİ": "SOSYAL VE BEŞERİ BİLİMLER FAKÜLTESİ",
	# AVRUPA MESLEK YÜKSEKOKULU
	"AĞIZ VE DİŞ SAĞLIĞI PR.": "AVRUPA MESLEK YÜKSEKOKULU",
	"BİLGİSAYAR TEKNOLOJİSİ": "AVRUPA MESLEK YÜKSEKOKULU",
	"BİLGİSAYAR PROGRAMCILIĞI PR.": "AVRUPA MESLEK YÜKSEKOKULU",
	"FİZYOTERAPİ PR.": "AVRUPA MESLEK YÜKSEKOKULU",
	"ANESTEZİ PR.": "AVRUPA MESLEK YÜKSEKOKULU",
	"HEMŞİRELİK": "AVRUPA MESLEK YÜKSEKOKULU",
	"TIBBİ LABORATUVAR TEKNİKLERİ PR.": "AVRUPA MESLEK YÜKSEKOKULU",
	"TIBBİ GÖRÜNTÜLEME TEKNİKLERİ PR.": "AVRUPA MESLEK YÜKSEKOKULU",
	"TIBBİ LABORATUVAR TEKNİKLERİ PR. (İÖ)": "AVRUPA MESLEK YÜKSEKOKULU",
	"TIBBİ DOKÜMANTASYON VE SEKRETERLİK PR.": "AVRUPA MESLEK YÜKSEKOKULU",
	"OPTİSYENLİK PR.": "AVRUPA MESLEK YÜKSEKOKULU",
	"HİBRİD VE ELEKTRİKLİ TAŞITLAR TEKNOLOJİSİ": "AVRUPA MESLEK YÜKSEKOKULU",
}


def _normalize_key(s):
	"""Fakülte/bölüm isimlerini eşleştirmede kullanılacak anahtar normalizasyonu."""
	text = _normalize_text(s)
	# Büyük-küçük farkını kaldır
	text = text.upper()
	# Türkçe karakterleri Latin'e çevirerek eşleştirme toleransını artır
	tr_map = str.maketrans(
		"ÇĞİÖŞÜçğıöşü",
		"CGIOSUcgiosu",
	)
	text = text.translate(tr_map)
	return text


def _extract_faculty_name_from_header(line):
	"""Üst bilgi satırından sadece fakülte adını ayıklar.

	Örnek satır:
	"MÜHENDİSLİK VE DOĞA BİLİMLERİ FAKÜLTESİ 1 BİLGİSAYAR MÜHENDİSLİĞİ"
	veya
	"Kocaeli Sağlık ve Teknoloji Üniversitesi 2025-2026 1-Güz MÜHENDİSLİK VE DOĞA BİLİMLERİ FAKÜLTESİ 1 BİLGİSAYAR MÜHENDİSLİĞİ"
	Bu fonksiyon sadece
	"MÜHENDİSLİK VE DOĞA BİLİMLERİ FAKÜLTESİ" kısmını döndürmeye çalışır.
	"""
	tokens = _normalize_text(line).split()
	if not tokens:
		return ""

	# "FAKÜLTESİ" veya "YÜKSEKOKULU" geçen son kelimenin indeksini bul
	KEYWORDS = ["FAKÜLTES", "FAKULTES", "YÜKSEKOKUL", "YUKSEKOKUL"]
	f_idx = None
	for i, tok in enumerate(tokens):
		up = tok.upper()
		if any(k in up for k in KEYWORDS):
			f_idx = i
	if f_idx is None:
		# Güvenli tarafta kal: orijinal satırı döndür
		return " ".join(tokens)

	# FAKÜLTE kelimesinden geriye doğru giderek, rakam içeren
	# veya "ÜNİVERSİTE" geçen kısımlardan sonrasını başlangıç al.
	s_idx = 0
	for i in range(f_idx - 1, -1, -1):
		tok = tokens[i]
		up = tok.upper()
		if any(ch.isdigit() for ch in tok) or "ÜNİVERSİTE" in up or "UNIVERSITE" in up:
			# Başlangıç bir sonrasındaki kelime olsun
			s_idx = i + 1
			break
		else:
			s_idx = i

	return " ".join(tokens[s_idx : f_idx + 1])


def _extract_department_name_from_header(line):
	"""Üst bilgi satırında fakülte adından SONRA gelen bölüm adını ayıklar.

	Örnek:
	"AVRUPA MESLEK YÜKSEKOKULU 0 Fakülte Ortak" -> "Fakülte Ortak"
	"MÜHENDİSLİK VE DOĞA BİLİMLERİ FAKÜLTESİ 1 BİLGİSAYAR MÜHENDİSLİĞİ" -> "BİLGİSAYAR MÜHENDİSLİĞİ"
	"""
	tokens = _normalize_text(line).split()
	if not tokens:
		return ""

	KEYWORDS = ["FAKÜLTES", "FAKULTES", "YÜKSEKOKUL", "YUKSEKOKUL"]
	f_idx = None
	for i, tok in enumerate(tokens):
		up = tok.upper()
		if any(k in up for k in KEYWORDS):
			f_idx = i
	if f_idx is None or f_idx >= len(tokens) - 1:
		return ""

	# Fakülte kelimesinden SONRA gelen sayıları (0/1/2 vb.) atla,
	# ilk iki kelimeyi bölüm adı kabul et.
	start = None
	for i in range(f_idx + 1, len(tokens)):
		if re.fullmatch(r"[0-9]+", tokens[i]):
			continue
		start = i
		break

	if start is None:
		return ""

	dept_tokens = []
	for i in range(start, len(tokens)):
		if len(dept_tokens) >= 2:
			break
		tok = tokens[i]
		if re.fullmatch(r"[0-9]+", tok):
			continue
		dept_tokens.append(tok)

	if not dept_tokens:
		return ""

	return " ".join(dept_tokens)


def _ensure_department(conn, faculty_id, department_name):
	"""Verilen bölüm adının `departments` tablosunda var olmasını garanti eder ve bölüm id döndürür."""
	department_name = _normalize_text(department_name)
	if not department_name:
		return None
	cur = conn.cursor(dictionary=True)
	cur.execute(
		"SELECT id FROM departments WHERE name=%s AND faculty_id=%s",
		(department_name, faculty_id),
	)
	row = cur.fetchone()
	if row:
		cur.close()
		return row["id"]
	# Yoksa oluştur
	cur.execute(
		"INSERT INTO departments (name, faculty_id) VALUES (%s, %s)",
		(department_name, faculty_id),
	)
	conn.commit()
	did = cur.lastrowid
	cur.close()
	return did


def _generate_username_base_from_name(full_name, prefix):
	"""İsim-soyisimden kullanıcı adı üretir.

	Örnek: "Dr. Öğr. Üyesi Elif Pınar HACIBEYOĞLU" -> "elif.pinar.hacibeyoglu"
	Aynı kullanıcı adı varsa sonuna 1,2,.. eklenecek; bu kısım
	_generate_unique_username tarafından halledilir.
	"""
	text = _normalize_text(full_name)
	# Türkçe karakterleri Latin'e çevir
	tr_map = str.maketrans(
		"çğıöşüÇĞİÖŞÜ",
		"cgiosuCGIOSU",
	)
	text = text.translate(tr_map)

	# Kelimelere ayır ve unvanları at
	raw_tokens = text.split()
	title_tokens = {
		"DR", "DR.", "OGRETM", "OGRETIM", "OGR", "OGR.", "OGRENCI",
		"OĞR", "ÖĞR", "ÖĞR.", "UYESI", "ÜYESI", "PROF", "PROF.", "DOC", "DOC.",
		"DOCENT", "YRD", "YRD.", "ARŞ.", "ARS.", "GOREVLI", "GOREVLISI", "GOREV", "GOR", "GOR.", "GÖR", "GÖR.",
	}
	title_prefixes = ["DR", "OGR", "OGRENCI", "GOR", "PROF", "DOC", "YRD", "ARS"]
	name_tokens = []
	for tok in raw_tokens:
		clean = re.sub(r"[^A-Za-z]", "", tok)
		if not clean:
			continue
		up = clean.upper()
		if up in title_tokens or any(up.startswith(p) for p in title_prefixes):
			continue
		name_tokens.append(clean.lower())

	if not name_tokens:
		# Eski, güvenli formata geri dön
		base = _normalize_text(full_name).lower()
		base = re.sub(r"[^a-z0-9]+", "_", base)
		base = base.strip("_") or prefix
		return f"{prefix}_{base}"

	# Genelde son 2-3 kelime ad + soyad olur; son 3'ü al
	if len(name_tokens) >= 3:
		selected = name_tokens[-3:]
	else:
		selected = name_tokens

	return ".".join(selected)


def _generate_unique_username(conn, base):
	"""Verilen kullanıcı adı tabanı için, veritabanında benzersiz bir kullanıcı adı üretir."""
	cur = conn.cursor()
	username = base
	index = 1
	while True:
		cur.execute("SELECT id FROM users WHERE username=%s", (username,))
		if cur.fetchone() is None:
			break
		username = f"{base}{index}"
		index += 1
	cur.close()
	return username


def _ensure_instructor(conn, department_id, instructor_line):
	"""Başlıktaki satırdan öğretim üyesi adını çıkarır ve instructors tablosunda garanti eder.

	Excel sınıf listelerinde öğretim üyesi satırı genellikle unvan + ad soyad
	şeklindedir ("Dr. Öğr. Üyesi CÜNEYT YAZICI", "Öğr.Gör. Ali Veli" vb.).
	Kullanıcı isteğine göre bu satırın TAMAMINI, hiçbir parçalama yapmadan
	`full_name` olarak saklarız.
	"""
	if not instructor_line:
		return None
	# Sadece gereksiz boşlukları sadeleştir, metnin tamamını kullan
	full_name = _normalize_text(instructor_line)

	cur = conn.cursor(dictionary=True)
	# 1) Zaten bu isimle bir öğretim üyesi varsa (herhangi bir bölümde) direkt onu kullan
	cur.execute(
		"SELECT id, user_id FROM instructors WHERE full_name=%s ORDER BY id LIMIT 1",
		(full_name,),
	)
	row = cur.fetchone()
	if row:
		inst_id = row["id"]
		_ensure_instructor_department_link(conn, inst_id, department_id)
		cur.close()
		return inst_id

	# 2) Aynı isimde bir ogretim_uyesi kullanıcısı varsa onu kullan, yoksa yeni kullanıcı oluştur
	cur.execute(
		"SELECT id FROM users WHERE full_name=%s AND role='ogretim_uyesi' LIMIT 1",
		(full_name,),
	)
	row = cur.fetchone()
	if row:
		user_id = row["id"]
	else:
		username_base = _generate_username_base_from_name(full_name, "inst")
		username = _generate_unique_username(conn, username_base)
		cur.execute(
			"INSERT INTO users (username, password, role, full_name) VALUES (%s, %s, %s, %s)",
			(username, "1234", "ogretim_uyesi", full_name),
		)
		user_id = cur.lastrowid

	# 3) Tek bir instructors kaydı oluştur (department_id alanı ilk görülen bölüm için kullanılır)
	cur.execute(
		"INSERT INTO instructors (user_id, department_id, full_name) VALUES (%s, %s, %s)",
		(user_id, department_id, full_name),
	)
	inst_id = cur.lastrowid
	_ensure_instructor_department_link(conn, inst_id, department_id)

	# Yeni oluşturulan öğretim üyesi için varsayılan olarak
	# haftanın tüm günlerini tam gün (00:00-23:59) müsait yap.
	for day_name in TURKISH_WEEKDAYS:
		cur.execute(
			"""
			INSERT INTO instructor_availabilities (instructor_id, day_of_week, start_time, end_time)
			VALUES (%s, %s, %s, %s)
			""",
			(inst_id, day_name, "00:00:00", "23:59:59"),
		)

	conn.commit()
	cur.close()
	return inst_id


def _ensure_student(conn, department_id, student_no, full_name):
	"""Öğrenci kullanıcı/öğrenci kaydını bulur ya da oluşturur; student id döndürür."""
	student_no = _normalize_text(student_no)
	full_name = _normalize_text(full_name)
	if not student_no or not full_name:
		return None

	cur = conn.cursor(dictionary=True)
	# Kullanıcıyı (username=öğrenci no) bul/oluştur
	cur.execute("SELECT id, role FROM users WHERE username=%s", (student_no,))
	row = cur.fetchone()
	if row:
		user_id = row["id"]
	else:
		cur.execute(
			"INSERT INTO users (username, password, role, full_name) VALUES (%s, %s, %s, %s)",
			(student_no, "1234", "ogrenci", full_name),
		)
		user_id = cur.lastrowid

	# Öğrenci kaydını bul/oluştur
	cur.execute("SELECT id FROM students WHERE user_id=%s", (user_id,))
	row = cur.fetchone()
	if row:
		student_id = row["id"]
		# Bölüm veya isim değişmişse güncelle
		cur.execute(
			"UPDATE students SET department_id=%s, full_name=%s WHERE id=%s",
			(department_id, full_name, student_id),
		)
	else:
		cur.execute(
			"INSERT INTO students (user_id, department_id, full_name) VALUES (%s, %s, %s)",
			(user_id, department_id, full_name),
		)
		student_id = cur.lastrowid

	conn.commit()
	cur.close()
	return student_id


def _ensure_course(conn, department_id, instructor_id, course_line):
	"""Başlıktaki ders satırından ders adını çıkarır ve courses tablosunda garanti eder."""
	if not course_line:
		return None
	line = _normalize_text(course_line)
	name = line
	cur = conn.cursor(dictionary=True)
	cur.execute(
		"""
		SELECT id FROM courses
		WHERE name=%s AND department_id=%s AND instructor_id=%s
		""",
		(name, department_id, instructor_id),
	)
	row = cur.fetchone()
	if row:
		cur.close()
		return row["id"]

	cur.execute(
		"""
		INSERT INTO courses
		(name, department_id, instructor_id, student_count, exam_duration, exam_type, exam_exists)
		VALUES (%s, %s, %s, %s, %s, %s, %s)
		""",
		(name, department_id, instructor_id, 0, "60", "yazili", 1),
	)
	conn.commit()
	course_id = cur.lastrowid
	cur.close()
	return course_id


def _import_single_class_list_sheet(conn, sheet, filename, stats=None):
	"""Verilen xlrd sheet'inden tek bir sınıf listesini içe aktarır.

	Başlık satırı ve zorunlu kolanlar bulunamazsa False döner,
	başarılı içe aktarımlarda True döner.
	İsteğe bağlı stats sözlüğüne, oluşturulan/güncellenen kayıt sayıları
	(en azından öğrenci-ders kayıtları için) eklenir.
	"""
	# Önce tablo başlığını bul (#, Bölüm, Öğrenci no, Adı Soyadı, Açıklama)
	header_row = None
	col_bolum = col_no = col_name = col_desc = None
	for r in range(sheet.nrows):
		values = [str(sheet.cell_value(r, c)).strip() for c in range(sheet.ncols)]
		lower_vals = [v.lower() for v in values]
		if ("bölüm" in lower_vals or "bolum" in lower_vals) and any(
			"öğrenci" in v or "ogrenci" in v for v in lower_vals
		) and any("ad" in v and "soy" in v for v in lower_vals):
			header_row = r
			for c, v in enumerate(lower_vals):
				if v.startswith("bölüm") or v.startswith("bolum"):
					col_bolum = c
				elif "öğrenci" in v or "ogrenci" in v:
					col_no = c
				elif ("adı" in v or "adi" in v) and "soy" in v:
					col_name = c
				elif "açıklama" in v or "aciklama" in v:
					col_desc = c
			break

	if header_row is None or col_bolum is None or col_no is None or col_name is None:
		return False

	# Üst taraftan fakülte / bölüm / ders / hoca bilgilerini tahmin et
	faculty_name = None
	department_name = None
	course_line = None
	instructor_line = None
	pattern_course_code = re.compile(r"[A-Z]{3}\d{3}")
	# Başlıktan önceki TÜM satırlarda (0..header_row-1) meta bilgiyi tara.
	# Tek bir hücre içinde birden çok satır ("\n" ile) olabildiği için,
	# her hücreyi satırlara bölerek ayrı ayrı değerlendir.
	for r in range(0, header_row):
		row_vals = [str(sheet.cell_value(r, c)).strip() for c in range(sheet.ncols)]
		row_text = " ".join([v for v in row_vals if v])
		if not row_text:
			continue
		for raw_line in row_text.splitlines():
			line = raw_line.strip()
			if not line:
				continue
			upper = line.upper()
			if faculty_name is None and ("FAKÜLTES" in upper or "FAKULTES" in upper or "YÜKSEKOKUL" in upper or "YUKSEKOKUL" in upper):
				faculty_name = _extract_faculty_name_from_header(line)
				# Eğer aynı satırda fakülteden sonra bölüm adı da geçiyorsa onu da al
				if department_name is None:
					maybe_dep = _extract_department_name_from_header(line)
					if maybe_dep:
						department_name = maybe_dep
			if department_name is None and "MÜHENDİSLİ" in upper and "FAKÜLTES" not in upper:
				department_name = line
			if course_line is None and pattern_course_code.search(upper):
				course_line = line
			# Öğretim üyesi satırını seç: "Dr.", "Öğr.", "Öğr.Gör." vb. içeren,
			# ancak "Sınıf Listesi" gibi ifadeleri içermeyen satırlar.
			has_title = bool(
				re.search(
					r"\b(DR\.?|PROF\.?|DOC\.?|DOÇ\.?|YRD\.?|ÖĞR\.?|OGR\.?|ARŞ\.?|ARS\.?|GÖR\.?|GOR\.?)\b",
					upper,
				)
			)
			is_instructor_candidate = (
				has_title
				and "LİSTE" not in upper
				and "LISTE" not in upper
			)
			if instructor_line is None and is_instructor_candidate:
				instructor_line = line

	# Eğer bölüm adı satırlardaki "Bölüm" kolonunda sabitse oradan da çekebiliriz.
	# Bu bölüm bilgisi sadece ders/instructor için kullanılacak; öğrenciler satır bazında
	# kendi satırlarındaki "Bölüm" değerine göre yerleştirilecektir.
	if department_name is None:
		for r in range(header_row + 1, min(sheet.nrows, header_row + 20)):
			cell_val = _normalize_text(sheet.cell_value(r, col_bolum))
			if cell_val:
				department_name = cell_val
				break

	# Başlıkta yakalanan bölüm adı biliniyorsa, sabit haritadan fakültesini
	# tespit etmeye çalış (dersin ait olduğu fakülte için).
	if department_name is not None:
		key = _normalize_key(department_name)
		for dep_label, fac_label in _DEPARTMENT_TO_FACULTY.items():
			if _normalize_key(dep_label) == key:
				faculty_name = fac_label
				break

	if faculty_name is None:
		faculty_name = "Bilinmeyen Fakülte"

	faculty_id = _ensure_faculty(conn, faculty_name)
	course_department_name = department_name or "Bilinmeyen Bölüm"
	course_department_id = _ensure_department(conn, faculty_id, course_department_name)
	# Eğer üst bilgi satırlarında öğretim üyesi bulunamazsa,
	# dersin bölümüne bağlı "Bilinmeyen Öğretim Üyesi" isimli bir kullanıcı oluştur.
	if instructor_line is None:
		instructor_id = _ensure_instructor(conn, course_department_id, "Bilinmeyen Öğretim Üyesi")
	else:
		instructor_id = _ensure_instructor(conn, course_department_id, instructor_line)
	course_id = _ensure_course(conn, course_department_id, instructor_id, course_line or "Bilinmeyen Ders")

	# Veri satırlarını işle: her öğrenciyi, satırındaki "Bölüm" bilgisine göre
	# ilgili fakülte/bölüme yerleştir.
	cur_sc = conn.cursor()
	for r in range(header_row + 1, sheet.nrows):
		row_vals = [sheet.cell_value(r, c) for c in range(sheet.ncols)]
		student_no = _normalize_text(row_vals[col_no]) if col_no is not None else ""
		student_name = _normalize_text(row_vals[col_name]) if col_name is not None else ""
		note = _normalize_text(row_vals[col_desc]) if col_desc is not None and col_desc < len(row_vals) else ""
		# Satırdaki bölüm bilgisi (öğrencinin kendi bölümü)
		row_department_name = _normalize_text(row_vals[col_bolum]) if col_bolum is not None else ""
		if not student_no or not student_name:
			continue

		# Öğrencinin bölümü boşsa, dersin bölümünü kullanarak devam et
		effective_dep_name = row_department_name or course_department_name

		# Öğrencinin bölümü için uygun fakülteyi, sabit haritadan bulmaya çalış
		row_faculty_name = None
		if effective_dep_name:
			dep_key = _normalize_key(effective_dep_name)
			for dep_label, fac_label in _DEPARTMENT_TO_FACULTY.items():
				if _normalize_key(dep_label) == dep_key:
					row_faculty_name = fac_label
					break

		# Haritada bulunamazsa, başlıkta tespit edilen fakülteye ata
		if row_faculty_name is None:
			row_faculty_name = faculty_name or "Bilinmeyen Fakülte"

		row_faculty_id = _ensure_faculty(conn, row_faculty_name)
		row_department_id = _ensure_department(conn, row_faculty_id, effective_dep_name)

		student_id = _ensure_student(conn, row_department_id, student_no, student_name)
		if student_id is None:
			continue

		# Öğrenci-ders kaydını bul/oluştur
		cur_sc.execute(
			"SELECT id FROM student_courses WHERE student_id=%s AND course_id=%s",
			(student_id, course_id),
		)
		row = cur_sc.fetchone()
		if row:
			cur_sc.execute(
				"UPDATE student_courses SET note=%s WHERE id=%s",
				(note or None, row[0]),
			)
			if stats is not None:
				stats["enrollments_updated"] = stats.get("enrollments_updated", 0) + 1
		else:
			cur_sc.execute(
				"INSERT INTO student_courses (student_id, course_id, note) VALUES (%s, %s, %s)",
				(student_id, course_id, note or None),
			)
			if stats is not None:
				stats["enrollments_created"] = stats.get("enrollments_created", 0) + 1

	conn.commit()
	cur_sc.close()
	return True


def import_class_lists_from_folder(folder_name="sinif_listeleri"):
	"""Belirtilen klasördeki tüm .xls dosyalarını okuyup öğrenci-ders kayıtlarını içe aktarır.

	Klasör, proje kök dizininde (app.py ile aynı klasörde) olmalıdır.
	Her .xls dosyasında aşağıdaki kolon başlıkları beklenir (örnek):
	- "Bölüm"
	- "Öğrenci no" veya "Ogrenci no"
	- "Adı Soyadı" veya benzeri
	- "Açıklama" (opsiyonel)

	Ayrıca dosyanın üst kısmından fakülte, bölüm, ders adı ve öğretim üyesi bilgisi
	çıkarılmaya çalışılır.
	"""

	if xlrd is None:
		raise RuntimeError("xlrd kütüphanesi yüklü değil. Lütfen 'pip install xlrd==1.2.0' komutunu çalıştırın.")

	base_dir = os.path.dirname(__file__)
	folder_path = os.path.join(base_dir, folder_name)
	if not os.path.isdir(folder_path):
		raise FileNotFoundError(f"Klasör bulunamadı: {folder_path}")

	conn = get_connection()
	imported_files = []
	stats = {}

	for filename in os.listdir(folder_path):
		if not filename.lower().endswith(".xls"):
			continue
		full_path = os.path.join(folder_path, filename)

		book = xlrd.open_workbook(full_path)
		sheet = book.sheet_by_index(0)
		if _import_single_class_list_sheet(conn, sheet, filename, stats):
			imported_files.append(filename)

	conn.close()
	return imported_files


def _ensure_instructor_department_link(conn, instructor_id, department_id):
	"""instructor_departments tablosunda (instructor_id, department_id) satırını garanti eder."""
	cur = conn.cursor()
	try:
		cur.execute(
			"SELECT id FROM instructor_departments WHERE instructor_id=%s AND department_id=%s",
			(instructor_id, department_id),
		)
		if cur.fetchone() is None:
			cur.execute(
				"INSERT INTO instructor_departments (instructor_id, department_id) VALUES (%s, %s)",
				(instructor_id, department_id),
			)
			conn.commit()
	finally:
		cur.close()


def migrate_instructors_to_multi_departments():
	"""Aynı user_id için birden fazla instructor satırını tek id'de toplayıp
	instructor_departments tablosuna taşır.

	- Her user_id için en küçük instructor.id "kanonik" kabul edilir.
	- Tüm bölümler instructor_departments ile bu kanonik id'ye bağlanır.
	- courses, instructor_availabilities ve exam_invigilators tablolarındaki
	  instructor_id referansları kanonik id'ye güncellenir.
	- Eski, artık kullanılmayan instructor satırları silinir.
	Bu fonksiyon idempotent tasarlanmıştır; tekrar çalıştırılması sorun oluşturmaz.
	"""
	conn = get_connection()
	cur = conn.cursor(dictionary=True)
	try:
		cur.execute(
			"""
			SELECT id, user_id, department_id, full_name
			FROM instructors
			WHERE user_id IS NOT NULL
			ORDER BY user_id, id
			"""
		)
		rows = cur.fetchall()
		if not rows:
			cur.close()
			conn.close()
			return

		# user_id -> instructor satırları listesi
		from collections import defaultdict

		user_map = defaultdict(list)
		for r in rows:
			if r.get("user_id") is None:
				continue
			user_map[r["user_id"]].append(r)

		for user_id, inst_list in user_map.items():
			# Kanonik instructor id
			inst_list.sort(key=lambda r: r["id"])
			canonical = inst_list[0]
			canonical_id = canonical["id"]

			# Her instructor satırı için bölüm ilişkisini ilişki tablosuna yaz
			for r in inst_list:
				dept_id = r["department_id"]
				if dept_id is not None:
					_ensure_instructor_department_link(conn, canonical_id, dept_id)

				# Kanonik olmayan instructor id'leri için referansları güncelle ve satırı sil
				inst_id = r["id"]
				if inst_id == canonical_id:
					continue

				cur_upd = conn.cursor()
				# dersler
				cur_upd.execute(
					"UPDATE courses SET instructor_id=%s WHERE instructor_id=%s",
					(canonical_id, inst_id),
				)
				# müsaitlikler
				cur_upd.execute(
					"UPDATE instructor_availabilities SET instructor_id=%s WHERE instructor_id=%s",
					(canonical_id, inst_id),
				)
				# gözetmenlikler
				cur_upd.execute(
					"UPDATE exam_invigilators SET instructor_id=%s WHERE instructor_id=%s",
					(canonical_id, inst_id),
				)
				# eski instructor satırını sil
				cur_upd.execute("DELETE FROM instructors WHERE id=%s", (inst_id,))
				cur_upd.close()

		conn.commit()
	finally:
		cur.close()
		conn.close()


def ensure_instructor_department_records_from_courses():
	"""courses tablosundaki her (instructor_id, department_id) çifti için
	instructor_departments tablosunda ilişki satırını garanti eder.

	Yeni instructor satırı OLUŞTURMAZ; sadece mevcut instructor id'lerini
	mevcut bölümlerine bağlar. Böylece tek instructor.id, birden fazla
	bölüme sahip olabilir ve instructor paneli tutarlı kalır.
	"""

	conn = get_connection()
	cur = conn.cursor(dictionary=True)
	created_count = 0

	try:
		# courses tablosundaki tüm (instructor_id, department_id) çiftlerini çek
		cur.execute(
			"""
			SELECT DISTINCT instructor_id, department_id
			FROM courses
			"""
		)
		pairs = cur.fetchall()
		for pair in pairs:
			inst_id = pair["instructor_id"]
			dept_id = pair["department_id"]
			if inst_id is None or dept_id is None:
				continue
			# İlişki tablosunda kayıt yoksa ekle
			cur_check = conn.cursor()
			cur_check.execute(
				"SELECT id FROM instructor_departments WHERE instructor_id=%s AND department_id=%s",
				(inst_id, dept_id),
			)
			row = cur_check.fetchone()
			cur_check.close()
			if row:
				continue
			cur_ins = conn.cursor()
			cur_ins.execute(
				"INSERT INTO instructor_departments (instructor_id, department_id) VALUES (%s, %s)",
				(inst_id, dept_id),
			)
			cur_ins.close()
			created_count += 1

		conn.commit()
		return created_count

	except mysql.connector.Error:
		conn.rollback()
		raise

	finally:
		cur.close()
		conn.close()


def reset_class_data():
	"""Sınıf listeleri yeniden içe aktarılmadan önce ilgili verileri temizler.

	Aşağıdakileri sıfırlar:
	- Öğrenciler, öğretim üyeleri, dersler ve bunlara bağlı tüm sınav/veri tabloları
	- Rolü "ogrenci" veya "ogretim_uyesi" olan kullanıcı hesapları

	Aşağıdakilere dokunmaz:
	- Bölüm yetkilisi kullanıcı hesapları (role='bolum_yetkilisi')
	- Derslikler
	- Admin kullanıcıları
	"""
	conn = get_connection()
	cur = conn.cursor()
	try:
		# 1) Sınav ve sınavla ilgili tüm atamaları temizle
		cur.execute("DELETE FROM exam_student_classrooms")
		cur.execute("DELETE FROM exam_invigilators")
		cur.execute("DELETE FROM exam_classrooms")
		cur.execute("DELETE FROM exams")

		# 1b) Derslikler
		cur.execute("DELETE FROM classrooms")

		# 2) Öğrenci-ders kayıtları
		cur.execute("DELETE FROM student_courses")

		# 3) Öğrenciler
		cur.execute("DELETE FROM students")

		# 4) Dersler
		cur.execute("DELETE FROM courses")

		# 5) Öğretim üyesi müsaitlikleri ve öğretim üyeleri
		cur.execute("DELETE FROM instructor_availabilities")
		cur.execute("DELETE FROM instructors")

		# 6) Sadece öğrenci ve öğretim üyesi kullanıcı hesaplarını sil
		# (Bölüm yetkilileri ve adminler korunur.)
		cur.execute(
			"""
			DELETE FROM users
			WHERE role IN ('ogrenci', 'ogretim_uyesi')
			"""
		)

		# 7) Fakülteleri sil; bağlı bölümler ve onlara bağlı tüm kayıtlar
		# (bölümler, dersler, öğrenciler, sınavlar vb.) ON DELETE CASCADE ile silinir
		cur.execute("DELETE FROM faculties")

		conn.commit()
	except mysql.connector.Error:
		conn.rollback()
		raise
	finally:
		cur.close()
		conn.close()


# ----------------------
# YARDIMCI FONKSİYONLAR
# ----------------------

def login_required(roles=None):
		"""Basit role-based decorator benzeri kontrol fonksiyonu."""

		def wrapper(view_func):
				"""View fonksiyonunu oturum/rol kontrolü ile sarmalar."""
				def inner(*args, **kwargs):
						"""Oturumu doğrular ve yetkisi varsa view fonksiyonunu çalıştırır."""
						if "username" not in session:
								flash("Lütfen önce giriş yapın.")
								return redirect(url_for("login"))

						if roles is not None and session.get("role") not in roles:
								flash("Bu sayfaya erişim yetkiniz yok.")
								return redirect(url_for("login"))

						return view_func(*args, **kwargs)

				# Flask için gerekli
				inner.__name__ = view_func.__name__
				return inner

		return wrapper


# ----------------------
# ADMIN: DERSLİK XLSX İÇE AKTARMA
# ----------------------


@app.route("/api/admin/classrooms/import_meta", methods=["POST"])
@login_required(roles=["admin"])
def api_admin_import_classrooms_meta():
	"""XLSX'ten derslik blok + yakın derslik bilgisi içe aktarır."""
	if "file" not in request.files:
		return jsonify({"message": "Dosya bulunamadı."}), 400
	f = request.files["file"]
	file_bytes = f.read() if f else b""
	if not file_bytes:
		return jsonify({"message": "Dosya boş."}), 400

	headers, rows = _read_xlsx_first_sheet_rows(file_bytes)
	col_idx = _resolve_column_indexes(
		headers,
		{
			"block": ["blok", "block"],
			"name": ["derslik", "sinif", "sınıf"],
			"nearby": ["yakin derslik", "yakın derslik", "yakin derslikler", "yakın derslikler"],
		},
	)

	conn = get_connection()
	cur = conn.cursor()
	cur.execute("SELECT id, name FROM classrooms")
	existing = cur.fetchall() or []
	key_to_id = {}
	for classroom_id, classroom_name in existing:
		k = _norm_classroom_key(classroom_name)
		if k and k not in key_to_id:
			key_to_id[k] = classroom_id

	processed = 0
	inserted = 0
	updated = 0
	skipped = 0

	for r in rows:
		def getv(i):
			"""Satırdan verilen indeksteki hücre değerini güvenli şekilde döndürür."""
			return r[i] if i is not None and i < len(r) else None

		block = str(getv(col_idx["block"]) or "").strip() or None
		name = _normalize_text(getv(col_idx["name"]))
		nearby = str(getv(col_idx["nearby"]) or "").strip() or None
		if not name:
			skipped += 1
			continue
		key = _norm_classroom_key(name)
		if not key:
			skipped += 1
			continue
		processed += 1
		classroom_id = key_to_id.get(key)
		if classroom_id is not None:
			cur.execute(
				"UPDATE classrooms SET block=%s, nearby_classrooms=%s WHERE id=%s",
				(block, nearby, classroom_id),
			)
			updated += 1
		else:
			cur.execute(
				"INSERT INTO classrooms (name, capacity, is_available, near_info, block, nearby_classrooms) VALUES (%s, %s, %s, %s, %s, %s)",
				(name, 0, 1, None, block, nearby),
			)
			classroom_id = cur.lastrowid
			key_to_id[key] = classroom_id
			inserted += 1

	conn.commit()
	cur.close()
	conn.close()
	return jsonify(
		{
			"message": "Derslik blok/yakın derslik bilgileri içe aktarıldı.",
			"processed": processed,
			"inserted": inserted,
			"updated": updated,
			"skipped": skipped,
		}
	)


@app.route("/api/admin/classrooms/import_capacity", methods=["POST"])
@login_required(roles=["admin"])
def api_admin_import_classrooms_capacity():
	"""XLSX'ten derslik kapasite (kontenjan) bilgisi içe aktarır."""
	if "file" not in request.files:
		return jsonify({"message": "Dosya bulunamadı."}), 400
	f = request.files["file"]
	file_bytes = f.read() if f else b""
	if not file_bytes:
		return jsonify({"message": "Dosya boş."}), 400

	headers, rows = _read_xlsx_first_sheet_rows(file_bytes)
	col_idx = _resolve_column_indexes(
		headers,
		{
			"name": ["sinif", "sınıf", "derslik"],
			"capacity": ["kontenjan", "capacity"],
		},
	)

	conn = get_connection()
	cur = conn.cursor()
	cur.execute("SELECT id, name FROM classrooms")
	existing = cur.fetchall() or []
	key_to_id = {}
	for classroom_id, classroom_name in existing:
		k = _norm_classroom_key(classroom_name)
		if k and k not in key_to_id:
			key_to_id[k] = classroom_id

	processed = 0
	updated = 0
	inserted = 0
	skipped = 0

	for r in rows:
		def getv(i):
			"""Satırdan verilen indeksteki hücre değerini güvenli şekilde döndürür."""
			return r[i] if i is not None and i < len(r) else None

		name = str(getv(col_idx["name"]) or "").strip()
		cap_raw = getv(col_idx["capacity"])
		if not name:
			skipped += 1
			continue
		key = _norm_classroom_key(name)
		if not key:
			skipped += 1
			continue
		classroom_id = key_to_id.get(key)
		try:
			capacity = int(float(cap_raw)) if cap_raw is not None and str(cap_raw).strip() != "" else None
		except (TypeError, ValueError):
			capacity = None
		if capacity is None:
			skipped += 1
			continue
		processed += 1

		if classroom_id is None:
			# Derslik yoksa, blok ve yakın derslik bilgileri boş olacak şekilde oluştur
			cur.execute(
				"INSERT INTO classrooms (name, capacity, is_available, near_info, block, nearby_classrooms) VALUES (%s, %s, %s, %s, %s, %s)",
				(name, capacity, 1, None, None, None),
			)
			classroom_id = cur.lastrowid
			key_to_id[key] = classroom_id
			inserted += 1
		else:
			cur.execute("UPDATE classrooms SET capacity=%s WHERE id=%s", (capacity, classroom_id))
			updated += 1

	conn.commit()
	cur.close()
	conn.close()
	return jsonify(
		{
			"message": "Derslik kapasite bilgileri güncellendi.",
			"processed": processed,
			"updated": updated,
			"inserted": inserted,
			"skipped": skipped,
		}
	)
# Otomatik planlama yardımcıları


TURKISH_WEEKDAYS = [
		"Pazartesi",
		"Salı",
		"Çarşamba",
		"Perşembe",
		"Cuma",
		"Cumartesi",
		"Pazar",
]

SLOT_START_TIMES = [
		"09:00",
		"11:00",
		"13:00",
		"15:00",
]


def select_classrooms_min_rooms(free_rooms, required_students):
		"""Verilen derslik listesinden, gereken öğrenci sayısını
		karşılayacak şekilde *en az sayıda* derslik seçer.

		Aynı sayıda derslik kullanan birden fazla kombinasyon varsa,
		toplam kapasitesi en küçük (yani en az boşa giden) kombinasyon tercih edilir.
		Derslikler, free_rooms içindeki sözlüklerdir ve "capacity" alanı kullanılır.
		Yeterli toplam kapasite yoksa None döner.
		"""

		total_capacity = sum(r["capacity"] for r in free_rooms)
		if total_capacity < required_students:
				return None

		max_sum = total_capacity
		INF = 10**9
		dp = [INF] * (max_sum + 1)  # dp[s] = tam s kapasite için gereken minimum derslik sayısı
		prev = [None] * (max_sum + 1)  # prev[s] = (onceki_toplam, kullanilan_derslik_indexi)
		dp[0] = 0

		for idx, room in enumerate(free_rooms):
				cap = room["capacity"]
				# Her dersliği en fazla bir kez kullanmak için sondan başa doğru ilerle
				for s in range(max_sum - cap, -1, -1):
						if dp[s] == INF:
								continue
						new_count = dp[s] + 1
						new_sum = s + cap
						if new_count < dp[new_sum]:
								dp[new_sum] = new_count
								prev[new_sum] = (s, idx)

		best_room_count = INF
		best_sum = None
		for s in range(required_students, max_sum + 1):
				if dp[s] < best_room_count:
						best_room_count = dp[s]
						best_sum = s
				elif dp[s] == best_room_count and best_sum is not None and s < best_sum:
						# Aynı sayıda derslik ile daha küçük toplam kapasiteyi tercih et
						best_sum = s

		if best_sum is None or best_room_count == INF:
				return None

		# Seçilen derslikleri geri izleyerek bul
		chosen_indices = []
		s = best_sum
		while s > 0:
				step = prev[s]
				if step is None:
						break
				prev_s, idx = step
				chosen_indices.append(idx)
				s = prev_s

		chosen_indices.reverse()
		return [free_rooms[i] for i in chosen_indices]


def _parse_nearby_classrooms(value):
	"""Komşu derslikler alanını listeye çevirir (virgül/noktalı virgül/yeni satır ayracı destekler)."""
	if not value:
		return []
	text = str(value)
	# Virgül / noktalı virgül / yeni satır ile ayrılmış değerleri destekle
	parts = re.split(r"[\n,;]+", text)
	return [p.strip() for p in parts if p and p.strip()]


def _build_neighbor_components(rooms):
	"""`nearby_classrooms` ilişkisine göre dersliklerin bağlantılı bileşenlerini çıkarır.

	`rooms` elemanları en azından `name` ve `nearby_classrooms` alanlarını içeren sözlüklerdir.
	Kenarlar yönsüz kabul edilir (A, B'yi yazarsa veya B, A'yı yazarsa bağlı sayılır).
	"""
	key_to_room = {}
	for r in rooms:
		k = _norm_classroom_key(r.get("name"))
		if k:
			key_to_room[k] = r

	adj = {k: set() for k in key_to_room.keys()}
	for k, r in key_to_room.items():
		near_list = _parse_nearby_classrooms(r.get("nearby_classrooms"))
		for n in near_list:
			nk = _norm_classroom_key(n)
			if not nk or nk == k:
				continue
			if nk in key_to_room:
				adj[k].add(nk)
				adj[nk].add(k)

	visited = set()
	components = []
	for k in adj.keys():
		if k in visited:
			continue
		stack = [k]
		visited.add(k)
		comp_keys = []
		while stack:
			cur = stack.pop()
			comp_keys.append(cur)
			for nb in adj[cur]:
				if nb not in visited:
					visited.add(nb)
					stack.append(nb)
		components.append([key_to_room[ck] for ck in comp_keys])
	return components


def _min_rooms_needed_by_capacity(rooms, required_students):
	"""Sadece kapasiteye bakarak, gerekli öğrenci sayısına ulaşmak için gereken minimum derslik sayısını döndürür."""
	if required_students <= 0:
		return 0
	ordered = sorted(rooms, key=lambda r: r.get("capacity", 0), reverse=True)
	total = 0
	count = 0
	for r in ordered:
		total += int(r.get("capacity") or 0)
		count += 1
		if total >= required_students:
			return count
	return None


def select_classrooms_prefer_neighbors(free_rooms, required_students):
	"""Birden fazla derslik gerektiğinde mümkün olduğunca komşu derslikleri tercih ederek seçim yapar.

	Kurallar:
	- Öncelik her zaman minimum derslik sayısıdır.
	- Derslik sayısı aynıysa toplam kapasitesi daha düşük olan (daha az israf) tercih edilir.
	- Mümkünse seçilen dersliklerin aynı komşuluk bileşeninde kalması hedeflenir.
	- Tek bir bileşen kapasiteyi karşılayamıyorsa önce en iyi bileşen seçilir,
	  kalan kapasite kapasiteye duyarlı (ama rastgelelik içerebilen) bir sırayla tamamlanır.
	"""
	if required_students is None:
		return None
	try:
		required_students = int(required_students)
	except (TypeError, ValueError):
		required_students = 0
	if required_students <= 0:
		return []

	total_capacity = sum(int(r.get("capacity") or 0) for r in free_rooms)
	if total_capacity < required_students:
		return None

	# Tek bir derslik yeterliyse komşuluk tercihinin önemi yoktur.
	if any(int(r.get("capacity") or 0) >= required_students for r in free_rooms):
		return select_classrooms_min_rooms(free_rooms, required_students)

	components = _build_neighbor_components(free_rooms)
	if not components:
		return select_classrooms_min_rooms(free_rooms, required_students)

	min_rooms_needed = _min_rooms_needed_by_capacity(free_rooms, required_students)
	if min_rooms_needed is None:
		return None

	def _best_connected_subset_in_component(comp, required, k):
		"""Bir bileşen içinde, boyutu k olan ve kapasiteyi sağlayan en iyi (en düşük toplam kapasite) bağlı alt kümeyi bulur.

		Bağlılık yaklaşık olarak; her eklenen düğümün seçili kümeye komşu olmasıyla sağlanır.
		Başarılıysa derslik sözlüklerinden oluşan liste, değilse None döner.
		"""
		if not comp or k <= 0 or len(comp) < k:
			return None
		# Bu bileşen içinde indeks tabanlı komşuluk yapısını oluştur
		keys = [_norm_classroom_key(r.get("name")) for r in comp]
		idx_by_key = {kk: i for i, kk in enumerate(keys) if kk}
		adj = [set() for _ in comp]
		for i, r in enumerate(comp):
			for n in _parse_nearby_classrooms(r.get("nearby_classrooms")):
				nk = _norm_classroom_key(n)
				j = idx_by_key.get(nk)
				if j is not None and j != i:
					adj[i].add(j)
					adj[j].add(i)

		caps = [int(r.get("capacity") or 0) for r in comp]
		n = len(comp)
		best_indices = None
		best_sum = None
		max_states = 75000
		state_count = 0

		def internal_edges(chosen_set):
			"""Seçili düğümler arasında kalan iç komşuluk kenar sayısını döndürür."""
			s = 0
			for i in chosen_set:
				for j in adj[i]:
					if j in chosen_set and j > i:
						s += 1
			return s

		def dfs(chosen, frontier, cap_sum):
			"""Bağlı alt küme adaylarını DFS ile gezip en iyi çözümü arar."""
			nonlocal best_indices, best_sum, state_count
			state_count += 1
			if state_count > max_states:
				return
			if best_sum is not None and cap_sum >= best_sum:
				return
			if len(chosen) == k:
				if cap_sum >= required:
					if best_indices is None:
						best_indices = list(chosen)
						best_sum = cap_sum
					else:
						# Toplam kapasite eşitse, daha sıkı (daha fazla komşuluk kenarı) olanı tercih et
						if cap_sum < best_sum:
							best_indices = list(chosen)
							best_sum = cap_sum
						elif cap_sum == best_sum:
							if internal_edges(set(chosen)) > internal_edges(set(best_indices)):
								best_indices = list(chosen)
				return
			if not frontier:
				return

			chosen_set = set(chosen)
			# İsrafı azaltmak için daha küçük derslikleri önce dene
			for cand in sorted(frontier, key=lambda i: caps[i]):
				if cand in chosen_set:
					continue
				new_chosen = chosen + [cand]
				new_frontier = set(frontier)
				new_frontier.discard(cand)
				for nb in adj[cand]:
					if nb not in chosen_set:
						new_frontier.add(nb)
				dfs(new_chosen, new_frontier, cap_sum + caps[cand])

		for start in range(n):
			dfs([start], set(adj[start]), caps[start])
			if state_count > max_states:
				break

		if best_indices is None:
			return None
		return [comp[i] for i in best_indices]

	# 1) Eğer tek bir komşuluk bileşeni kapasiteyi karşılıyorsa, çözümün tamamen o bileşen içinde kalmasını tercih et.
	sufficient_components = [c for c in components if sum(int(r.get("capacity") or 0) for r in c) >= required_students]
	if sufficient_components:
		best = None
		best_sum = None
		k = min_rooms_needed
		if k <= 6:
			for comp in sufficient_components:
				cand = _best_connected_subset_in_component(comp, required_students, k)
				if not cand:
					continue
				s = sum(int(r.get("capacity") or 0) for r in cand)
				if best is None or s < best_sum:
					best = cand
					best_sum = s
			if best is not None:
				return best

		# Bileşen içi DP: tek bir bileşen içinde kalarak derslik sayısını ve israfı minimize et.
		for comp in sufficient_components:
			sol = select_classrooms_min_rooms(comp, required_students)
			if not sol:
				continue
			if len(sol) != min_rooms_needed:
				continue
			s = sum(int(r.get("capacity") or 0) for r in sol)
			if best is None or len(sol) < len(best) or (len(sol) == len(best) and s < best_sum):
				best = sol
				best_sum = s
		if best is not None:
			return best

	# 2) Hiçbir bileşen tek başına yetmiyorsa: önce en büyük bileşeni seç, kalanı diğer dersliklerle tamamla.
	best_comp = max(components, key=lambda c: sum(int(r.get("capacity") or 0) for r in c))
	chosen = []
	remaining = required_students
	for r in sorted(best_comp, key=lambda x: int(x.get("capacity") or 0), reverse=True):
		if remaining <= 0:
			break
		chosen.append(r)
		remaining -= int(r.get("capacity") or 0)

	if remaining <= 0:
		return chosen

	chosen_ids = {r.get("id") for r in chosen}
	other_rooms = [r for r in free_rooms if r.get("id") not in chosen_ids]
	# Kapasiteye duyarlı rastgele doldurma: aynı kapasitedekileri karıştır, sonra büyük kapasiteden başlayarak al.
	buckets = {}
	for r in other_rooms:
		cap = int(r.get("capacity") or 0)
		buckets.setdefault(cap, []).append(r)
	for cap in buckets.keys():
		random.shuffle(buckets[cap])
	for cap in sorted(buckets.keys(), reverse=True):
		for r in buckets[cap]:
			if remaining <= 0:
				break
			chosen.append(r)
			remaining -= cap
		if remaining <= 0:
			break

	return chosen


from collections import defaultdict, Counter
from datetime import date, datetime, time, timedelta
import re

def schedule_exams(start_date: date, end_date: date, exam_kind: str = "donem_sonu", debug: bool = False, dry_run: bool = False):
	"""Normalize edilmiş ders isimleri üzerinden senkronize planlama yapan,
	tüm akademik kısıtlamaları içeren sınav planlama fonksiyonu.
	"""
	if not exam_kind or exam_kind not in ("donem_sonu", "ara_sinav"):
		exam_kind = "donem_sonu"

	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)

	# Sanal gözetmen sayacı (Her program başında 1'den başlar)
	virtual_supervisor_counter = 1

	# --- YARDIMCI: DERS İSMİNİ TEMİZLEME (YZM332 ALGORİTMA -> ALGORİTMA) ---
	def normalize_name(raw_name):
		"""Ders adını grup anahtarına çevirmek için normalize eder (kod kısmını ayıklar)."""
		if not raw_name:
			return ""
		parts = raw_name.split(maxsplit=1)
		if len(parts) > 1 and any(char.isdigit() for char in parts[0]):
			return parts[1].strip().upper()
		return raw_name.strip().upper()

	# --- YARDIMCI: HOCA MÜSAİT Mİ? ---
	def is_inst_available(inst_id, day_name, s_t, e_t):
		"""Öğretim üyesinin belirtilen gün/saat aralığında müsait olup olmadığını kontrol eder."""
		avails = avail_map.get(inst_id, [])
		if not avails:
			return True
		s_min = s_t.hour * 60 + s_t.minute
		e_min = e_t.hour * 60 + e_t.minute
		for av in avails:
			if av["day_of_week"] == day_name:
				st_val = av["start_time"]
				et_val = av["end_time"]
				st_min = (st_val.seconds // 60) if isinstance(st_val, timedelta) else (st_val.hour * 60 + st_val.minute)
				et_min = (et_val.seconds // 60) if isinstance(et_val, timedelta) else (et_val.hour * 60 + et_val.minute)
				if st_min <= s_min and et_min >= e_min:
					return True
		return False

	# --- YARDIMCI: O SAATTEKİ MEŞGUL HOCALAR ---
	def get_busy_staff_ids(ex_date, s_t, e_t):
		"""Belirtilen tarih ve saat aralığında meşgul olan öğretim üyesi id'lerini döndürür."""
		cur.execute(
			"""
			SELECT DISTINCT c.instructor_id FROM exams e JOIN courses c ON c.id = e.course_id
			WHERE e.exam_date=%s AND NOT(e.end_time<=%s OR e.start_time>=%s)
			""",
			(ex_date, s_t, e_t),
		)
		busy = {r["instructor_id"] for r in cur.fetchall() if r["instructor_id"]}
		cur.execute(
			"""
			SELECT DISTINCT ei.instructor_id FROM exam_invigilators ei JOIN exams e ON e.id=ei.exam_id
			WHERE e.exam_date=%s AND NOT(e.end_time<=%s OR e.start_time>=%s)
			""",
			(ex_date, s_t, e_t),
		)
		busy.update({r["instructor_id"] for r in cur.fetchall() if r["instructor_id"]})
		return busy

	# 1. Derslikleri Kapasiteye Göre Al
	cur.execute("SELECT id, name, capacity, nearby_classrooms, is_available FROM classrooms ORDER BY capacity ASC")
	all_classrooms = cur.fetchall()
	# Otomatik dağıtım havuzu için sadece uygun olanları filtrele
	classrooms = [r for r in all_classrooms if r['is_available']]

	# Derslik komşuluk haritası (id -> set(id))
	# Not: `nearby_classrooms` alanı isim tabanlı tutulduğu için önce isim->id eşleştiririz.
	_room_key_to_id = {}
	for _r in classrooms:
		_k = _norm_classroom_key(_r.get("name"))
		if _k:
			_room_key_to_id[_k] = _r.get("id")

	_neighbors_by_id = {int(r.get("id")): set() for r in classrooms if r.get("id") is not None}
	for _r in classrooms:
		_rid = _r.get("id")
		if _rid is None:
			continue
		_rid = int(_rid)
		for _n in _parse_nearby_classrooms(_r.get("nearby_classrooms")):
			_nk = _norm_classroom_key(_n)
			_nid = _room_key_to_id.get(_nk)
			if _nid is None or int(_nid) == _rid:
				continue
			_nid = int(_nid)
			_neighbors_by_id.setdefault(_rid, set()).add(_nid)
			_neighbors_by_id.setdefault(_nid, set()).add(_rid)

	def _select_rooms_with_adj_preference(
		avail_rooms,
		required_students,
		preferred_room_ids=None,
		random_when_no_preferred=False,
	):
		"""Derslik seçimini yapar.

		- `preferred_room_ids` verilirse ve bu havuzdan seçim yapılabiliyorsa, önce oradan seçmeyi dener.
		- Eğer havuz boş/uygunsuzsa ve `random_when_no_preferred` True ise, mevcut derslikleri karıştırarak
		  rastgelelik ekler ("komşu kalmadı" senaryosu).
		"""
		preferred_room_ids = set(preferred_room_ids or [])
		if preferred_room_ids:
			preferred_rooms = [r for r in avail_rooms if r.get("id") in preferred_room_ids]
			if preferred_rooms:
				picked = select_classrooms_prefer_neighbors(preferred_rooms, required_students)
				if picked:
					return picked

		if random_when_no_preferred:
			# Tek derslik yeterliyse, uygun dersliklerden rastgele seç.
			try:
				req = int(required_students or 0)
			except (TypeError, ValueError):
				req = 0
			if req > 0:
				single_candidates = [r for r in avail_rooms if int(r.get("capacity") or 0) >= req]
				if single_candidates:
					return [random.choice(single_candidates)]

			shuffled = list(avail_rooms)
			random.shuffle(shuffled)
			picked = select_classrooms_prefer_neighbors(shuffled, required_students)
			if picked:
				return picked

		return select_classrooms_prefer_neighbors(avail_rooms, required_students)

	# 2. Planlanacak Dersleri Al
	cur.execute(
		"""
		SELECT c.*, i.full_name AS instructor_name, d.name AS department_name, f.id AS faculty_id
		FROM courses c
		JOIN instructors i ON c.instructor_id = i.id
		JOIN departments d ON c.department_id = d.id
		JOIN faculties f ON d.faculty_id = f.id
		WHERE c.exam_exists = 1
		  AND NOT EXISTS (SELECT 1 FROM exams e WHERE e.course_id = c.id)
		"""
	)
	courses = cur.fetchall()
	if not courses:
		cur.close()
		conn.close()
		return {"scheduled": [], "unscheduled": ["Planlanacak ders bulunamadı."], "unscheduled_details": []}

	# 2.b Öğrenci listesi (student_courses) var mı? Toplu sayım yap.
	def _chunked(iterable, size=500):
		for i in range(0, len(iterable), size):
			yield iterable[i : i + size]

	student_list_counts = {}
	course_ids = [c.get("id") for c in courses if c.get("id") is not None]
	for chunk in _chunked(course_ids, size=500):
		placeholders = ",".join(["%s"] * len(chunk))
		cur.execute(
			f"SELECT course_id, COUNT(*) AS cnt FROM student_courses WHERE course_id IN ({placeholders}) GROUP BY course_id",
			tuple(chunk),
		)
		for row in cur.fetchall():
			student_list_counts[int(row["course_id"])] = int(row["cnt"] or 0)

	# 3. Hoca Müsaitlik Haritası
	cur.execute("SELECT * FROM instructor_availabilities")
	avail_map = defaultdict(list)
	for r in cur.fetchall():
		avail_map[r["instructor_id"]].append(r)

	# 4. Gözetmen Havuzu (Gerçek Hocalar)
	cur.execute("SELECT i.id, i.full_name FROM instructors i WHERE COALESCE(i.is_virtual, 0) = 0")
	all_real_instructors = cur.fetchall()

	# 5. GRUPLAMA (Normalize edilmiş isimlere göre)
	course_groups = defaultdict(list)
	for c in courses:
		norm_name = normalize_name(c["name"])
		course_groups[norm_name].append(c)

	sorted_group_names = sorted(
		course_groups.keys(),
		key=lambda n: sum(x["student_count"] or 0 for x in course_groups[n]),
		reverse=True,
	)
	results_scheduled = []
	results_unscheduled = []
	results_unscheduled_details = []

	# Genel derslik kapasitesi (en azından kaba bir "imkânsız" kontrolü için)
	total_capacity = 0
	try:
		total_capacity = sum(int(r.get("capacity") or 0) for r in classrooms)
	except Exception:
		total_capacity = 0

	# --- ANA DÖNGÜ ---
	for norm_name in sorted_group_names:
		group = course_groups[norm_name]
		placed = False

		# Bu grup için daha anlaşılır hata/uyarı toplama
		group_issues = []
		seen_issue_keys = set()

		def add_issue(course_row, severity, code, message):
			"""Ders bazlı ve tekrarsız issue ekler (UI için)."""
			if not course_row:
				return
			cid = course_row.get("id")
			key = (cid, code)
			if key in seen_issue_keys:
				return
			seen_issue_keys.add(key)
			if len(group_issues) >= 40:
				return
			group_issues.append(
				{
					"course_id": cid,
					"course": course_row.get("name"),
					"department": course_row.get("department_name"),
					"severity": severity,
					"code": code,
					"message": message,
				}
			)

		# --- Ön kontroller: kullanıcıya net sebepler verelim ---
		blocking_precheck = False
		for c in group:
			try:
				expected_students = int(c.get("student_count") or 0)
			except (TypeError, ValueError):
				expected_students = 0
			actual_students = int(student_list_counts.get(int(c.get("id")), 0) or 0)

			# Öğrenci sayısı 0 ve listede de öğrenci yoksa bu ders için sınav oluşturmak anlamlı değil.
			# (Kullanıcıya net sebep gösterelim; diğer kısıtları denemeyelim.)
			if expected_students <= 0 and actual_students == 0:
				add_issue(
					c,
					"error",
					"no_students",
					"Bu ders için öğrenci bulunmuyor (öğrenci sayısı 0 / liste boş). Öğrenci listesi yükleyin veya dersin öğrenci sayısını güncelleyin.",
				)
				blocking_precheck = True
				continue

			# Sınıf/öğrenci listesi yoksa (student_courses kaydı yok), bu ders sağlıklı planlanamaz.
			if expected_students > 0 and actual_students == 0:
				add_issue(
					c,
					"error",
					"missing_student_list",
					"Bu ders için öğrenci/sınıf listesi bulunamadı (liste yüklenmemiş). Lütfen ilgili dersin sınıf listesini içe aktarın.",
				)
				blocking_precheck = True

			# Öğrenci sayısı ile liste sayısı tutarsızsa uyarı verelim (bloklamadan).
			if expected_students == 0 and actual_students > 0:
				add_issue(
					c,
					"warning",
					"student_count_zero",
					f"Dersin öğrenci sayısı 0 görünüyor ancak listede {actual_students} öğrenci var. Kapasite hesabı hatalı olabilir.",
				)
			elif expected_students > 0 and actual_students > 0 and expected_students != actual_students:
				add_issue(
					c,
					"warning",
					"student_count_mismatch",
					f"Dersin kayıtlı öğrenci sayısı {expected_students}, listede {actual_students} öğrenci var. Kapasite/derslik hesabı etkilenebilir.",
				)

			if total_capacity and expected_students > total_capacity:
				add_issue(
					c,
					"error",
					"insufficient_total_capacity",
					f"Bu dersin öğrenci sayısı ({expected_students}), toplam kullanılabilir derslik kapasitesinden ({total_capacity}) fazla.",
				)
				blocking_precheck = True

		if blocking_precheck:
			results_unscheduled.append(f"{norm_name} grubu: bazı derslerde temel veri eksik olduğu için planlanamadı.")
			results_unscheduled_details.append(
				{"group": norm_name, "courses": [c.get("name") for c in group], "issues": group_issues}
			)
			continue

		def _weekday_dates_in_range():
			"""Başlangıç-bitiş aralığında (hafta içi) tüm tarihleri döndürür."""
			dates = []
			days = (end_date - start_date).days + 1
			for off in range(days):
				d = start_date + timedelta(days=off)
				if d.weekday() >= 5:
					continue
				dates.append(d)
			return dates

		def _dept_limit_full_for_range(course_row):
			"""Bu dersin bölümünde, seçilen tarih aralığındaki tüm günlerde bölüm limiti dolu mu?"""
			limit = 1 if exam_kind == "donem_sonu" else 3
			dept_id = course_row.get("department_id")
			if not dept_id:
				return False
			for d in _weekday_dates_in_range():
				cur.execute(
					"""
					SELECT COUNT(*) as cnt FROM exams e JOIN courses c2 ON c2.id = e.course_id
					WHERE e.exam_date = %s AND c2.department_id = %s AND c2.name NOT LIKE %s
					""",
					(d, dept_id, f"%{norm_name}%"),
				)
				if cur.fetchone()["cnt"] < limit:
					return False
			return True

		def _has_conflict_free_slot(course_row):
			"""Bu ders için tarih aralığında öğrenci çakışması olmayan en az bir slot var mı?"""
			try:
				duration = int(course_row.get("exam_duration") or 60)
			except (TypeError, ValueError):
				duration = 60
			cid = course_row.get("id")
			if not cid:
				return True
			for d in _weekday_dates_in_range():
				for slot_str in SLOT_START_TIMES:
					start_h, start_m = map(int, slot_str.split(":"))
					if start_h == 12:
						continue
					start_t = time(start_h, start_m)
					end_t = (datetime.combine(date.today(), start_t) + timedelta(minutes=duration)).time()
					# öğle arası
					if start_t < time(13, 0) and end_t > time(12, 0):
						continue
					cur.execute(
						"""
						SELECT COUNT(sc1.student_id) as cnt FROM student_courses sc1
						JOIN student_courses sc2 ON sc1.student_id = sc2.student_id
						JOIN exams e ON e.course_id = sc2.course_id
						WHERE sc1.course_id = %s AND e.exam_date = %s
						AND NOT(e.end_time <= %s OR e.start_time >= %s)
						""",
						(cid, d, start_t, end_t),
					)
					if cur.fetchone()["cnt"] == 0:
						return True
			return False

		def _refine_group_issues(raw_issues):
			"""Planlanamayan gruplarda, kullanıcıyı yanıltan (slot'a bağlı) sebepleri filtreler."""
			issues_by_course = defaultdict(list)
			for iss in raw_issues or []:
				try:
					cid = int(iss.get("course_id") or 0)
				except Exception:
					cid = 0
				issues_by_course[cid].append(iss)

			refined = []
			dominant = {"no_students", "missing_student_list", "insufficient_total_capacity"}
			for course_row in group:
				cid = int(course_row.get("id") or 0)
				c_issues = list(issues_by_course.get(cid, []))
				if not c_issues:
					continue
				codes = {i.get("code") for i in c_issues}

				# 1) Temel veri/kapasite problemleri her zaman birincil.
				if codes & dominant:
					refined.extend([i for i in c_issues if i.get("code") in dominant or i.get("severity") == "warning"])
					continue

				# 2) Bölüm günlük limiti tüm aralık boyunca doluysa, diğer slot-bağımlı sebepleri gösterme.
				if "department_daily_limit" in codes and _dept_limit_full_for_range(course_row):
					refined.extend([i for i in c_issues if i.get("code") == "department_daily_limit" or i.get("severity") == "warning"])
					continue

				# 3) Öğrenci çakışması, eğer aralıkta hiç çakışmasız slot yoksa anlamlıdır.
				if "student_conflict" in codes:
					if _has_conflict_free_slot(course_row):
						c_issues = [i for i in c_issues if i.get("code") != "student_conflict"]
				refined.extend(c_issues)

			# Stabil sırayla tekilleştir.
			out = []
			seen = set()
			for iss in refined:
				k = (iss.get("course_id"), iss.get("code"), iss.get("message"))
				if k in seen:
					continue
				seen.add(k)
				out.append(iss)
			return out

		# Aynı isimli dersler farklı bölümlerdeyse, derslikleri mümkün olduğunca komşu seçmeye çalış.
		_group_has_multiple_departments = len({int(c.get("department_id") or 0) for c in group}) > 1

		day_range = (end_date - start_date).days + 1
		for day_offset in range(day_range):
			if placed:
				break
			curr_date = start_date + timedelta(days=day_offset)
			if curr_date.weekday() >= 5:
				continue
			day_name = TURKISH_WEEKDAYS[curr_date.weekday()]

			for slot_str in SLOT_START_TIMES:
				if placed:
					break

				# --- KISIT: ÖĞLE ARASI (12:00-13:00) ---
				start_h, start_m = map(int, slot_str.split(":"))
				if start_h == 12:
					continue

				start_t = time(start_h, start_m)
				duration = int(group[0]["exam_duration"] or 60)
				end_t = (datetime.combine(date.today(), start_t) + timedelta(minutes=duration)).time()

				if start_t < time(13, 0) and end_t > time(12, 0):
					continue

				# --- VALIDASYON ---
				busy_staff = get_busy_staff_ids(curr_date, start_t, end_t)
				group_possible = True
				temp_used_rooms = set()

				cur.execute(
					"""
					SELECT ec.classroom_id FROM exams e JOIN exam_classrooms ec ON e.id=ec.exam_id
					WHERE e.exam_date=%s AND NOT(e.end_time<=%s OR e.start_time>=%s)
					""",
					(curr_date, start_t, end_t),
				)
				global_busy_rooms = {r["classroom_id"] for r in cur.fetchall()}

				# VALIDASYON sırasında da aynı derslik seçim mantığını uygula ki doğrulama ile yerleştirme tutarlı kalsın.
				_temp_group_assigned_room_ids = set()
				for c in group:
					# Öğrenci çakışması
					cur.execute(
						"""
						SELECT COUNT(sc1.student_id) as cnt FROM student_courses sc1
						JOIN student_courses sc2 ON sc1.student_id = sc2.student_id
						JOIN exams e ON e.course_id = sc2.course_id
						WHERE sc1.course_id = %s AND e.exam_date = %s
						AND NOT(e.end_time <= %s OR e.start_time >= %s)
						""",
						(c["id"], curr_date, start_t, end_t),
					)
					if cur.fetchone()["cnt"] > 0:
						add_issue(
							c,
							"error",
							"student_conflict",
							"Öğrenci çakışması var: Bu dersin öğrencilerinden bazıları aynı saat aralığında başka bir sınava giriyor.",
						)
						group_possible = False
						break

					# Hoca müsaitliği
					if not is_inst_available(c["instructor_id"], day_name, start_t, end_t) or c["instructor_id"] in busy_staff:
						add_issue(
							c,
							"error",
							"instructor_unavailable",
							"Dersin öğretim elemanı bu gün/saat aralığında müsait değil veya aynı anda başka bir sınavda görevli.",
						)
						group_possible = False
						break

					# Bölüm günlük limit
					cur.execute(
						"""
						SELECT COUNT(*) as cnt FROM exams e JOIN courses c2 ON c2.id = e.course_id
						WHERE e.exam_date = %s AND c2.department_id = %s AND c2.name NOT LIKE %s
						""",
						(curr_date, c["department_id"], f"%{norm_name}%"),
					)
					limit = 1 if exam_kind == "donem_sonu" else 3
					if cur.fetchone()["cnt"] >= limit:
						add_issue(
							c,
							"error",
							"department_daily_limit",
							f"Bölümün günlük sınav limiti dolu (limit: {limit}). Daha geniş tarih aralığı deneyin veya programı seyrekleştirin.",
						)
						group_possible = False
						break

					# Derslik kapasitesi (select_classrooms_prefer_neighbors kullanılıyor)
					available_now = [
						r for r in classrooms if r["id"] not in global_busy_rooms and r["id"] not in temp_used_rooms
					]

					assigned_room_id = c.get("assigned_classroom_id")
					needed_rooms = None

					if assigned_room_id:
						# Ders için özel atanmış bir derslik varsa onu kullanmaya çalış
						target_room = next((r for r in all_classrooms if r["id"] == assigned_room_id), None)
						if not target_room:
							add_issue(c, "error", "assigned_room_unavailable", f"Atanan derslik (ID: {assigned_room_id}) sistemde mevcut değil veya sınav için uygun değil.")
							group_possible = False
							break
						
						if target_room["id"] in global_busy_rooms or target_room["id"] in temp_used_rooms:
							# Derslik dolu
							group_possible = False
							break
						
						needed_rooms = [target_room]
					else:
						preferred_ids = None
						random_fallback = False
						if _group_has_multiple_departments and _temp_group_assigned_room_ids:
							preferred_ids = set()
							for _aid in _temp_group_assigned_room_ids:
								preferred_ids.update(_neighbors_by_id.get(int(_aid), set()))
							preferred_ids.difference_update(global_busy_rooms)
							preferred_ids.difference_update(temp_used_rooms)
							random_fallback = not bool(preferred_ids)

						needed_rooms = _select_rooms_with_adj_preference(
							available_now,
							c["student_count"] or 0,
							preferred_room_ids=preferred_ids,
							random_when_no_preferred=random_fallback,
						)
				
					if not needed_rooms:
						try:
							required_students = int(c.get("student_count") or 0)
						except (TypeError, ValueError):
							required_students = 0

						if required_students <= 0:
							add_issue(
								c,
								"error",
								"no_students",
								"Bu ders için öğrenci sayısı 0 olduğu için sınav derslik ataması yapılamadı. Öğrenci listesi yükleyin veya öğrenci sayısını güncelleyin.",
							)
							group_possible = False
							break

						try:
							avail_capacity = sum(int(r.get("capacity") or 0) for r in available_now)
						except Exception:
							avail_capacity = 0
						add_issue(
							c,
							"error",
							"no_available_classroom",
							f"Bu saat aralığında yeterli boş derslik bulunamadı (gereken öğrenci: {required_students}, uygun derslik toplam kapasite: {avail_capacity}).",
						)
						group_possible = False
						break

					for r in needed_rooms:
						temp_used_rooms.add(r["id"])
					_temp_group_assigned_room_ids.update(r["id"] for r in needed_rooms)

				# --- YERLEŞTİRME VE GÖZETMEN ATAMA ---
				if group_possible:
					group_assignments = {}
					total_classes_in_group = 0
					current_rooms_in_group = set(global_busy_rooms)

					# Aynı isimli dersler farklı bölümlerdeyse, derslikleri gruplaştırmak için büyük ihtiyaçtan küçüğe.
					_group_for_room_selection = list(group)
					if _group_has_multiple_departments:
						_group_for_room_selection.sort(key=lambda x: int(x.get("student_count") or 0), reverse=True)

					_group_assigned_room_ids = set()

					# Önce tüm derslikleri belirle
					for c in _group_for_room_selection:
						assigned_room_id = c.get("assigned_classroom_id")
						assigned = None

						if assigned_room_id:
							# Özel atanmış derslik varsa onu kullan (all_classrooms içinde ara çünkü is_available=0 olabilir)
							target_room = next((r for r in all_classrooms if r["id"] == assigned_room_id), None)
							if target_room:
								assigned = [target_room]

						if not assigned:
							avail_rooms = [r for r in classrooms if r["id"] not in current_rooms_in_group]

							preferred_ids = None
							random_fallback = False
							if _group_has_multiple_departments and _group_assigned_room_ids:
								preferred_ids = set()
								for _aid in _group_assigned_room_ids:
									preferred_ids.update(_neighbors_by_id.get(int(_aid), set()))
								preferred_ids.difference_update(current_rooms_in_group)
								random_fallback = not bool(preferred_ids)

							assigned = _select_rooms_with_adj_preference(
								avail_rooms,
								c["student_count"] or 0,
								preferred_room_ids=preferred_ids,
								random_when_no_preferred=random_fallback,
							)
						group_assignments[c["id"]] = assigned
						total_classes_in_group += len(assigned)
						for r in assigned:
							current_rooms_in_group.add(r["id"])
						_group_assigned_room_ids.update(r["id"] for r in assigned)

					# Şimdi veritabanına yaz ve gözetmenleri ata
					for c in group:
						cur.execute(
							"INSERT INTO exams (course_id, exam_date, start_time, end_time, exam_type) VALUES (%s,%s,%s,%s,%s)",
							(c["id"], curr_date, start_t, end_t, c["exam_type"]),
						)
						ex_id = cur.lastrowid

						assigned = group_assignments[c["id"]]

						cur.execute(
							"SELECT student_id FROM student_courses WHERE course_id = %s ORDER BY student_id",
							(c["id"],),
						)
						students = [r["student_id"] for r in cur.fetchall()]
						s_idx = 0

						for rm in assigned:
							cap = rm["capacity"]
							cnt = min(cap, len(students) - s_idx)
							cur.execute(
								"INSERT INTO exam_classrooms (exam_id, classroom_id, assigned_student_count) VALUES (%s,%s,%s)",
								(ex_id, rm["id"], cnt),
							)
							for _ in range(cnt):
								cur.execute(
									"INSERT INTO exam_student_classrooms (exam_id, student_id, classroom_id) VALUES (%s,%s,%s)",
									(ex_id, students[s_idx], rm["id"]),
								)
								s_idx += 1

							# --- GÖZETMEN ATAMA MANTIĞI ---
							if total_classes_in_group == 1:
								inv_id = c["instructor_id"]
							else:
								potential = [
									i
									for i in all_real_instructors
									if i["id"] != c["instructor_id"] and i["id"] not in busy_staff and is_inst_available(i["id"], day_name, start_t, end_t)
								]
								if potential:
									inv_id = potential[0]["id"]
									busy_staff.add(inv_id)
								else:
									v_name = f"Gözetmen{virtual_supervisor_counter}"
									virtual_supervisor_counter += 1
									cur.execute(
										"INSERT INTO instructors (full_name, is_virtual) VALUES (%s, 1)",
										(v_name,),
									)
									inv_id = cur.lastrowid

							cur.execute(
								"INSERT INTO exam_invigilators (exam_id, instructor_id, classroom_id) VALUES (%s,%s,%s)",
								(ex_id, inv_id, rm["id"]),
							)

						results_scheduled.append(
							{"course": c["name"], "dept": c["department_name"], "date": curr_date.isoformat(), "time": slot_str}
						)

					if not dry_run:
						conn.commit()
					placed = True

		if not placed:
			refined_issues = _refine_group_issues(group_issues)

			def _ensure_all_courses_have_issue(issues):
				"""Bazı gruplarda ilk derste failure yakalanınca break olur; diğer dersler issue'suz kalır.
				UI'da hepsi görünsün diye her ders için en az bir kök-sebep issue üretir.
				"""
				out = list(issues or [])
				have = set()
				for iss in out:
					cid = iss.get("course_id")
					if cid is not None:
						have.add(cid)

				limit = 1 if exam_kind == "donem_sonu" else 3
				for course_row in group:
					cid = course_row.get("id")
					if cid is None or cid in have:
						continue

					# Öncelik: aralık boyunca bölüm limiti doluysa bunu göster.
					if _dept_limit_full_for_range(course_row):
						out.append(
							{
								"course_id": cid,
								"course": course_row.get("name"),
								"department": course_row.get("department_name"),
								"severity": "error",
								"code": "department_daily_limit",
								"message": f"Bölümün günlük sınav limiti dolu (limit: {limit}). Daha geniş tarih aralığı deneyin veya programı seyrekleştirin.",
							}
						)
						have.add(cid)
						continue

					# İkincil: aralıkta hiç çakışmasız slot yoksa öğrenci çakışmasını göster.
					if not _has_conflict_free_slot(course_row):
						out.append(
							{
								"course_id": cid,
								"course": course_row.get("name"),
								"department": course_row.get("department_name"),
								"severity": "error",
								"code": "student_conflict",
								"message": "Öğrenci çakışması var: Seçilen tarih aralığında bu ders için çakışmasız uygun bir sınav saati bulunamadı.",
							}
						)
						have.add(cid)
						continue

					# Son çare: genel mesaj.
					out.append(
						{
							"course_id": cid,
							"course": course_row.get("name"),
							"department": course_row.get("department_name"),
							"severity": "error",
							"code": "unspecified",
							"message": "Bu ders için uygun gün/saat bulunamadı. Tarih aralığını genişletin veya kısıtları gözden geçirin.",
						}
					)
					have.add(cid)

				# Stabil sırayla tekilleştir.
				final = []
				seen = set()
				for iss in out:
					k = (iss.get("course_id"), iss.get("code"), iss.get("message"))
					if k in seen:
						continue
					seen.add(k)
					final.append(iss)
				return final

			refined_issues = _ensure_all_courses_have_issue(refined_issues)
			# Daha okunur bir özet üretelim
			summary = f"{norm_name} grubu yerleştirilemedi."
			if refined_issues:
				examples = []
				for iss in refined_issues[:3]:
					course_label = (iss.get("course") or "").strip() or "(Ders)"
					msg = (iss.get("message") or "").strip()
					if msg:
						examples.append(f"{course_label}: {msg}")
				if examples:
					summary = f"{norm_name} grubu yerleştirilemedi: " + " | ".join(examples)

			results_unscheduled.append(summary)
			results_unscheduled_details.append(
				{"group": norm_name, "courses": [c.get("name") for c in group], "issues": refined_issues}
			)

	cur.close()
	conn.close()
	return {"scheduled": results_scheduled, "unscheduled": results_unscheduled, "unscheduled_details": results_unscheduled_details}

# ----------------------
# ROUTE'LAR
# ----------------------


@app.route("/", methods=["GET", "POST"])
def login():
		"""Giriş sayfasını döndürür."""
		return render_template("login.html")


@app.route("/api/auth/login", methods=["POST"])
def api_login():
		"""Kullanıcı doğrulaması yapar ve oturum bilgilerini oluşturur."""
		data = request.get_json(silent=True) or {}
		username = data.get("username")
		password = data.get("password")

		if not username or not password:
				return jsonify({"message": "Kullanıcı adı ve şifre zorunlu."}), 400

		conn = get_connection()
		cur = conn.cursor(dictionary=True, buffered=True)
		cur.execute(
				"SELECT * FROM users WHERE username=%s AND password=%s",
				(username, password),
		)
		user = cur.fetchone()
		cur.close()
		conn.close()

		if not user:
				return jsonify({"message": "Kullanıcı adı veya şifre hatalı."}), 401

		# Oturum bilgilerini kaydet
		session["user_id"] = user["id"]
		session["username"] = user["username"]
		session["role"] = user["role"]

		# Veritabanı rolünü frontend'in beklediği Türkçe role çevir
		role_map = {
				"admin": "Admin",
				"bolum_yetkilisi": "Bölüm Başkanı",
				"ogretim_uyesi": "Öğretim Üyesi",
				"ogrenci": "Öğrenci",
		}
		frontend_role = role_map.get(user["role"], user["role"])

		return jsonify({
				"user": {
						"username": user["username"],
						"role": frontend_role,
				}
		})


@app.route("/api/auth/me", methods=["GET"])
def api_auth_me():
		"""Oturumdaki kullanıcının bilgilerini JSON olarak döner.

		Frontend'in beklediği gibi rol isimleri Türkçe döndürülür.
		"""
		user_id = session.get("user_id")
		username = session.get("username")
		role = session.get("role")

		if not user_id or not username or not role:
				return jsonify({"message": "Oturum bulunamadı."}), 401

		role_map = {
				"admin": "Admin",
				"bolum_yetkilisi": "Bölüm Başkanı",
				"ogretim_uyesi": "Öğretim Üyesi",
				"ogrenci": "Öğrenci",
		}
		frontend_role = role_map.get(role, role)

		# Varsayılan olarak kullanıcı adını kullan
		full_name = username

		# Tüm kullanıcılar için users tablosundan full_name'i al, yoksa ilgili tablolardan
		try:
			conn = get_connection()
			cur = conn.cursor(dictionary=True)
			
			# Önce users tablosundan full_name'i kontrol et
			cur.execute("SELECT full_name FROM users WHERE id=%s", (user_id,))
			row = cur.fetchone()
			if row and row.get("full_name"):
				full_name = row["full_name"]
			# Eğer users'da yoksa ve ogretim_uyesi veya ogrenci ise ilgili tablodan al
			elif role == "ogretim_uyesi":
				cur.execute("SELECT full_name FROM instructors WHERE user_id=%s", (user_id,))
				row = cur.fetchone()
				if row and row.get("full_name"):
					full_name = row["full_name"]
			elif role == "ogrenci":
				cur.execute("SELECT full_name FROM students WHERE user_id=%s", (user_id,))
				row = cur.fetchone()
				if row and row.get("full_name"):
					full_name = row["full_name"]
		finally:
			try:
				cur.close()
				conn.close()
			except Exception:
				pass

		# React panelleri /api/auth/me sonucunda doğrudan
		# { username, role, full_name } yapısını bekliyor.
		return jsonify({
			"username": username,
			"role": frontend_role,
			"full_name": full_name,
		})


@app.route("/api/onboarding/admin-intro", methods=["GET"])
@login_required(roles=["admin"])
def api_onboarding_admin_intro_status():
	"""Admin için ilk giriş tanıtımı durumunu döndürür.

	state:
	- pending: ilk girişte sorulacak
	- completed: tanıtım tamamlandı
	- declined: kullanıcı hayır dedi
	"""
	user_id = session.get("user_id")
	if not user_id:
		return jsonify({"message": "Oturum bulunamadı."}), 401

	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)
	try:
		# Satır yoksa oluştur (ilk giriş)
		cur.execute("INSERT IGNORE INTO user_onboarding (user_id) VALUES (%s)", (user_id,))
		conn.commit()
		cur.execute("SELECT admin_intro_state FROM user_onboarding WHERE user_id=%s", (user_id,))
		row = cur.fetchone() or {}
		state = row.get("admin_intro_state") or "pending"
		return jsonify({"state": state, "show_prompt": state == "pending"})
	finally:
		try:
			cur.close()
			conn.close()
		except Exception:
			pass


@app.route("/api/onboarding/admin-intro", methods=["POST"])
@login_required(roles=["admin"])
def api_onboarding_admin_intro_update():
	"""Admin tanıtımı durumunu günceller.

	Body: { action: 'complete' | 'decline' }
	"""
	user_id = session.get("user_id")
	if not user_id:
		return jsonify({"message": "Oturum bulunamadı."}), 401

	data = request.get_json(silent=True) or {}
	action = (data.get("action") or "").strip().lower()
	if action not in ("complete", "decline"):
		return jsonify({"message": "Geçersiz action. 'complete' veya 'decline' bekleniyor."}), 400

	new_state = "completed" if action == "complete" else "declined"

	conn = get_connection()
	cur = conn.cursor(buffered=True)
	try:
		cur.execute("INSERT IGNORE INTO user_onboarding (user_id) VALUES (%s)", (user_id,))
		cur.execute(
			"""
			UPDATE user_onboarding
			SET admin_intro_state=%s, admin_intro_updated_at=NOW()
			WHERE user_id=%s
			""",
			(new_state, user_id),
		)
		conn.commit()
		return jsonify({"state": new_state})
	except Exception:
		conn.rollback()
		raise
	finally:
		try:
			cur.close()
			conn.close()
		except Exception:
			pass


@app.route("/api/onboarding/department-head-intro", methods=["GET"])
@login_required(roles=["bolum_yetkilisi"])
def api_onboarding_department_head_intro_status():
	"""Bölüm Yetkilisi (Bölüm Başkanı paneli) için ilk giriş tanıtımı durumunu döndürür."""
	user_id = session.get("user_id")
	if not user_id:
		return jsonify({"message": "Oturum bulunamadı."}), 401

	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)
	try:
		cur.execute("INSERT IGNORE INTO user_onboarding (user_id) VALUES (%s)", (user_id,))
		conn.commit()
		cur.execute("SELECT dept_head_intro_state FROM user_onboarding WHERE user_id=%s", (user_id,))
		row = cur.fetchone() or {}
		state = row.get("dept_head_intro_state") or "pending"
		return jsonify({"state": state, "show_prompt": state == "pending"})
	finally:
		try:
			cur.close()
			conn.close()
		except Exception:
			pass


@app.route("/api/onboarding/department-head-intro", methods=["POST"])
@login_required(roles=["bolum_yetkilisi"])
def api_onboarding_department_head_intro_update():
	"""Bölüm Yetkilisi tanıtımı durumunu günceller.

	Body: { action: 'complete' | 'decline' }
	"""
	user_id = session.get("user_id")
	if not user_id:
		return jsonify({"message": "Oturum bulunamadı."}), 401

	data = request.get_json(silent=True) or {}
	action = (data.get("action") or "").strip().lower()
	if action not in ("complete", "decline"):
		return jsonify({"message": "Geçersiz action. 'complete' veya 'decline' bekleniyor."}), 400

	new_state = "completed" if action == "complete" else "declined"

	conn = get_connection()
	cur = conn.cursor(buffered=True)
	try:
		cur.execute("INSERT IGNORE INTO user_onboarding (user_id) VALUES (%s)", (user_id,))
		cur.execute(
			"""
			UPDATE user_onboarding
			SET dept_head_intro_state=%s, dept_head_intro_updated_at=NOW()
			WHERE user_id=%s
			""",
			(new_state, user_id),
		)
		conn.commit()
		return jsonify({"state": new_state})
	except Exception:
		conn.rollback()
		raise
	finally:
		try:
			cur.close()
			conn.close()
		except Exception:
			pass


@app.route("/api/onboarding/instructor-intro", methods=["GET"])
@login_required(roles=["ogretim_uyesi"])
def api_onboarding_instructor_intro_status():
	"""Öğretim Üyesi için ilk giriş tanıtımı durumunu döndürür."""
	user_id = session.get("user_id")
	if not user_id:
		return jsonify({"message": "Oturum bulunamadı."}), 401

	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)
	try:
		cur.execute("INSERT IGNORE INTO user_onboarding (user_id) VALUES (%s)", (user_id,))
		conn.commit()
		cur.execute("SELECT instructor_intro_state FROM user_onboarding WHERE user_id=%s", (user_id,))
		row = cur.fetchone() or {}
		state = row.get("instructor_intro_state") or "pending"
		return jsonify({"state": state, "show_prompt": state == "pending"})
	finally:
		try:
			cur.close()
			conn.close()
		except Exception:
			pass


@app.route("/api/onboarding/instructor-intro", methods=["POST"])
@login_required(roles=["ogretim_uyesi"])
def api_onboarding_instructor_intro_update():
	"""Öğretim Üyesi tanıtımı durumunu günceller.

	Body: { action: 'complete' | 'decline' }
	"""
	user_id = session.get("user_id")
	if not user_id:
		return jsonify({"message": "Oturum bulunamadı."}), 401

	data = request.get_json(silent=True) or {}
	action = (data.get("action") or "").strip().lower()
	if action not in ("complete", "decline"):
		return jsonify({"message": "Geçersiz action. 'complete' veya 'decline' bekleniyor."}), 400

	new_state = "completed" if action == "complete" else "declined"

	conn = get_connection()
	cur = conn.cursor(buffered=True)
	try:
		cur.execute("INSERT IGNORE INTO user_onboarding (user_id) VALUES (%s)", (user_id,))
		cur.execute(
			"""
			UPDATE user_onboarding
			SET instructor_intro_state=%s, instructor_intro_updated_at=NOW()
			WHERE user_id=%s
			""",
			(new_state, user_id),
		)
		conn.commit()
		return jsonify({"state": new_state})
	except Exception:
		conn.rollback()
		raise
	finally:
		try:
			cur.close()
			conn.close()
		except Exception:
			pass


@app.route("/api/onboarding/student-intro", methods=["GET"])
@login_required(roles=["ogrenci"])
def api_onboarding_student_intro_status():
	"""Öğrenci için ilk giriş tanıtımı durumunu döndürür."""
	user_id = session.get("user_id")
	if not user_id:
		return jsonify({"message": "Oturum bulunamadı."}), 401

	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)
	try:
		cur.execute("INSERT IGNORE INTO user_onboarding (user_id) VALUES (%s)", (user_id,))
		conn.commit()
		cur.execute("SELECT student_intro_state FROM user_onboarding WHERE user_id=%s", (user_id,))
		row = cur.fetchone() or {}
		state = row.get("student_intro_state") or "pending"
		return jsonify({"state": state, "show_prompt": state == "pending"})
	finally:
		try:
			cur.close()
			conn.close()
		except Exception:
			pass


@app.route("/api/onboarding/student-intro", methods=["POST"])
@login_required(roles=["ogrenci"])
def api_onboarding_student_intro_update():
	"""Öğrenci tanıtımı durumunu günceller.

	Body: { action: 'complete' | 'decline' }
	"""
	user_id = session.get("user_id")
	if not user_id:
		return jsonify({"message": "Oturum bulunamadı."}), 401

	data = request.get_json(silent=True) or {}
	action = (data.get("action") or "").strip().lower()
	if action not in ("complete", "decline"):
		return jsonify({"message": "Geçersiz action. 'complete' veya 'decline' bekleniyor."}), 400

	new_state = "completed" if action == "complete" else "declined"

	conn = get_connection()
	cur = conn.cursor(buffered=True)
	try:
		cur.execute("INSERT IGNORE INTO user_onboarding (user_id) VALUES (%s)", (user_id,))
		cur.execute(
			"""
			UPDATE user_onboarding
			SET student_intro_state=%s, student_intro_updated_at=NOW()
			WHERE user_id=%s
			""",
			(new_state, user_id),
		)
		conn.commit()
		return jsonify({"state": new_state})
	except Exception:
		conn.rollback()
		raise
	finally:
		try:
			cur.close()
			conn.close()
		except Exception:
			pass
@app.route("/logout")
def logout():
		"""Oturumu kapatır ve giriş sayfasına yönlendirir."""
		session.clear()
		flash("Başarıyla çıkış yapıldı.")
		return redirect(url_for("login"))


@app.route("/api/auth/logout", methods=["POST"])
def api_auth_logout():
		"""JSON tabanlı çıkış endpoint'i (React paneller için)."""
		session.clear()
		return jsonify({"message": "Çıkış yapıldı."})


@app.route("/admin")
@login_required(roles=["admin"])
def admin_panel():
		"""Admin panel sayfasını döndürür."""
		return render_template("admin_panel.html", title="Admin Paneli")


@app.route("/admin/schedule", methods=["POST"])
@login_required(roles=["admin"])
def run_schedule():
		"""Admin panelinden gelen tarih aralığı ile sınav planlamayı çalıştırır."""
		start_date_str = request.form.get("start_date")
		end_date_str = request.form.get("end_date")

		if not start_date_str or not end_date_str:
				flash("Başlangıç ve bitiş tarihleri zorunludur.")
				return redirect(url_for("admin_panel"))

		try:
				start_date = datetime.strptime(start_date_str, "%Y-%m-%d").date()
				end_date = datetime.strptime(end_date_str, "%Y-%m-%d").date()
		except ValueError:
				flash("Tarih formatı geçersiz.")
				return redirect(url_for("admin_panel"))

		if end_date < start_date:
				flash("Bitiş tarihi başlangıç tarihinden önce olamaz.")
				return redirect(url_for("admin_panel"))

		# Mevcut sınav programını temizler
		conn = get_connection()
		cur = conn.cursor()
		try:
				# Önce ilişki tablolarını, sonra sınavları sil
				cur.execute("DELETE FROM exam_student_classrooms")
				cur.execute("DELETE FROM exam_classrooms")
				cur.execute("DELETE FROM exam_invigilators")
				cur.execute("DELETE FROM exams")
				# Sanal gözetmenleri temizle (ders vermeyenler)
				cur.execute("DELETE i FROM instructors i LEFT JOIN courses c ON i.id = c.instructor_id WHERE i.is_virtual = 1 AND c.id IS NULL")
				conn.commit()
		except Exception:
				conn.rollback()
		finally:
				cur.close()
				conn.close()

		# Varsayılan sınav türünü dönem sonu olarak kabul eder
		result = schedule_exams(start_date, end_date, exam_kind="donem_sonu")
		scheduled = result.get("scheduled", [])
		unscheduled = result.get("unscheduled", [])

		# Tüm dersler yerleşemediyse kullanıcıya uyarı ver
		if unscheduled:
				flash("Bazı dersler sınav programına eklenemedi. Ayrıntıları listede görebilirsiniz.")

		if not scheduled and not unscheduled:
				flash("Planlanacak ders bulunamadı.")

		return render_template(
				"admin_panel.html",
				title="Admin Paneli",
				scheduled=scheduled,
				unscheduled=unscheduled,
		)


@app.route("/api/admin/schedule/conflicts", methods=["GET"])
@login_required(roles=["admin"])
def api_admin_schedule_conflicts():
		"""Mevcut sınav programında öğretim elemanı çakışmalarını tespit eder.

		Çakışma: Aynı öğretim üyesinin aynı tarihte, saatleri çakışan iki farklı sınavda
		dersin hocası veya gözetmen olarak görev almasıdır.
		"""
		from datetime import time as _Time, timedelta as _Timedelta

		def _to_minutes(val):
			"""time/timedelta değerini dakika cinsine çevirir; çevrilemiyorsa None döndürür."""
			if isinstance(val, _Time):
				return val.hour * 60 + val.minute
			if isinstance(val, _Timedelta):
				return val.seconds // 60
			return None

		def _overlaps(a_start, a_end, b_start, b_end):
			"""İki zaman aralığının çakışıp çakışmadığını döndürür."""
			return not (a_end <= b_start or a_start >= b_end)

		conn = get_connection()
		cur = conn.cursor(dictionary=True, buffered=True)
		try:
			# Sınavlarda öğretim üyesi ilişkilerini topla (dersin hocası + gözetmen)
			cur.execute(
				"""
				SELECT
					e.id AS exam_id,
					e.exam_date,
					e.start_time,
					e.end_time,
					c.id AS course_id,
					c.name AS course_name,
					c.instructor_id AS instructor_id,
					i.full_name AS instructor_name,
					'course_instructor' AS role
				FROM exams e
				JOIN courses c ON c.id = e.course_id
				JOIN instructors i ON i.id = c.instructor_id
				"""
			)
			assignments = cur.fetchall() or []

			cur.execute(
				"""
				SELECT
					ei.exam_id AS exam_id,
					e.exam_date,
					e.start_time,
					e.end_time,
					c.id AS course_id,
					c.name AS course_name,
					ei.instructor_id AS instructor_id,
					i.full_name AS instructor_name,
					'invigilator' AS role
				FROM exam_invigilators ei
				JOIN exams e ON e.id = ei.exam_id
				JOIN courses c ON c.id = e.course_id
				JOIN instructors i ON i.id = ei.instructor_id
				WHERE ei.instructor_id IS NOT NULL
				"""
			)
			assignments.extend(cur.fetchall() or [])

			# Normalize et ve öğretim üyesi + tarih bazında grupla
			by_key = {}
			for a in assignments:
				start_m = _to_minutes(a.get("start_time"))
				end_m = _to_minutes(a.get("end_time"))
				if start_m is None or end_m is None:
					continue
				instructor_id = a.get("instructor_id")
				exam_date = a.get("exam_date")
				if instructor_id is None or exam_date is None:
					continue
				a["_start_m"] = start_m
				a["_end_m"] = end_m
				by_key.setdefault((instructor_id, str(exam_date)), []).append(a)

			conflicts = []
			seen_pairs = set()
			for (instructor_id, exam_date_str), items in by_key.items():
				# Başlangıca göre sırala (erken kırılma için)
				items.sort(key=lambda x: (x.get("_start_m", 0), x.get("_end_m", 0), x.get("exam_id", 0)))
				n = len(items)
				for i in range(n):
					ai = items[i]
					for j in range(i + 1, n):
						aj = items[j]
						# Başlangıca göre sıralı olduğundan, sıradaki sınav mevcut bitişten sonra başlıyorsa artık çakışma yoktur
						if aj["_start_m"] >= ai["_end_m"]:
							break
						if ai.get("exam_id") == aj.get("exam_id"):
							continue
						if not _overlaps(ai["_start_m"], ai["_end_m"], aj["_start_m"], aj["_end_m"]):
							continue
						pair_key = (instructor_id, exam_date_str, min(ai["exam_id"], aj["exam_id"]), max(ai["exam_id"], aj["exam_id"]), ai.get("role"), aj.get("role"))
						if pair_key in seen_pairs:
							continue
						seen_pairs.add(pair_key)
						conflicts.append(
							{
								"exam_date": exam_date_str,
								"instructor_id": instructor_id,
								"instructor_name": ai.get("instructor_name") or aj.get("instructor_name"),
								"a": {
									"exam_id": ai.get("exam_id"),
									"course_id": ai.get("course_id"),
									"course_name": ai.get("course_name"),
									"start_time": ai.get("start_time").strftime("%H:%M") if hasattr(ai.get("start_time"), "strftime") else str(ai.get("start_time")),
									"end_time": ai.get("end_time").strftime("%H:%M") if hasattr(ai.get("end_time"), "strftime") else str(ai.get("end_time")),
									"role": ai.get("role"),
								},
								"b": {
									"exam_id": aj.get("exam_id"),
									"course_id": aj.get("course_id"),
									"course_name": aj.get("course_name"),
									"start_time": aj.get("start_time").strftime("%H:%M") if hasattr(aj.get("start_time"), "strftime") else str(aj.get("start_time")),
									"end_time": aj.get("end_time").strftime("%H:%M") if hasattr(aj.get("end_time"), "strftime") else str(aj.get("end_time")),
									"role": aj.get("role"),
								},
							}
						)

			return jsonify({"count": len(conflicts), "conflicts": conflicts})
		finally:
			try:
				cur.close()
				conn.close()
			except Exception:
				pass


@app.route("/admin/structure")
@login_required(roles=["admin"])
def admin_structure():
		"""Admin yapılandırma isteğini admin paneline yönlendirir."""
		# Bu route isteği admin paneline yönlendirir
		return redirect(url_for("admin_panel"))


@app.route("/admin/faculties/add", methods=["POST"])
@login_required(roles=["admin"])
def admin_add_faculty():
		"""Fakülte ekleme formundan gelen veriyi kaydeder."""
		name = request.form.get("name")
		if not name:
				flash("Fakülte adı zorunludur.")
				return redirect(url_for("admin_structure"))

		conn = get_connection()
		cur = conn.cursor()
		cur.execute("INSERT INTO faculties (name) VALUES (%s)", (name,))
		conn.commit()
		cur.close()
		conn.close()
		flash("Fakülte eklendi.")
		return redirect(url_for("admin_structure"))


@app.route("/admin/departments/add", methods=["POST"])
@login_required(roles=["admin"])
def admin_add_department():
		"""Bölüm ekleme formundan gelen veriyi kaydeder."""
		name = request.form.get("name")
		faculty_id = request.form.get("faculty_id", type=int)
		if not name or not faculty_id:
				flash("Bölüm adı ve fakülte zorunludur.")
				return redirect(url_for("admin_structure"))

		conn = get_connection()
		cur = conn.cursor()
		cur.execute(
				"INSERT INTO departments (faculty_id, name) VALUES (%s, %s)",
				(faculty_id, name),
		)
		conn.commit()
		cur.close()
		conn.close()
		flash("Bölüm eklendi.")
		return redirect(url_for("admin_structure"))


@app.route("/admin/departments/assign_official", methods=["POST"])
@login_required(roles=["admin"])
def admin_assign_department_official():
		"""Bir bölüm için yetkili kullanıcı atamasını günceller."""
		department_id = request.form.get("department_id", type=int)
		user_id = request.form.get("user_id", type=int)
		if not department_id or not user_id:
				flash("Bölüm ve kullanıcı seçilmelidir.")
				return redirect(url_for("admin_structure"))

		conn = get_connection()
		cur = conn.cursor()
		# Önce mevcut atamayı sil
		cur.execute(
				"DELETE FROM department_officials WHERE department_id=%s", (department_id,)
		)
		# Yeni atamayı ekle
		cur.execute(
				"INSERT INTO department_officials (user_id, department_id) VALUES (%s, %s)",
				(user_id, department_id),
		)
		conn.commit()
		cur.close()
		conn.close()
		flash("Bölüm yetkilisi ataması güncellendi.")
		return redirect(url_for("admin_structure"))


@app.route("/admin/instructors")
@login_required(roles=["admin"])
def admin_instructors():
		"""Öğretim üyesi yönetimi için kullanıcıyı admin paneline yönlendirir."""
		# Öğretim üyesi atamalarının bölüm yetkilisi panelinden yönetildiğini belirtir
		flash("Öğretim üyesi atamaları bölüm yetkilisi panelinden yapılmaktadır.")
		return redirect(url_for("admin_panel"))


@app.route("/bolum")
@login_required(roles=["bolum_yetkilisi"])
def bolum_panel():
		"""Bölüm yetkilisi paneli verilerini hazırlayıp sayfayı döndürür."""
		user_id = session.get("user_id")
		conn = get_connection()
		cur = conn.cursor(dictionary=True, buffered=True)

		# Bölüm yetkilisinin bölümü
		cur.execute(
				"SELECT department_id FROM department_officials WHERE user_id=%s",
				(user_id,),
		)
		row = cur.fetchone()
		if not row:
				cur.close()
				conn.close()
				flash("Bu kullanıcıya bağlı bir bölüm yetkilisi kaydı bulunamadı.")
				return redirect(url_for("login"))

		department_id = row["department_id"]

		# Ders listesi (sadece kendi bölümü)
		cur.execute(
				"""
				SELECT c.id, c.name, c.student_count, c.exam_duration, c.exam_type,
					   d.name AS department_name,
					   i.full_name AS instructor_name,
					   c.exam_exists
				FROM courses c
				JOIN departments d ON c.department_id = d.id
				JOIN instructors i ON c.instructor_id = i.id
				WHERE c.department_id = %s
				ORDER BY c.id DESC
				""",
				(department_id,),
		)
		courses = cur.fetchall()

		# Bölümler ve öğretim üyeleri (yeni ders ekleme formu için) – sadece kendi bölümü
		cur.execute("SELECT id, name FROM departments WHERE id=%s", (department_id,))
		departments = cur.fetchall()
		# Bu bölümle ilişkili tüm öğretim üyeleri (ilişki tablosu üzerinden)
		cur.execute(
				"""
				SELECT DISTINCT i.id, i.full_name
				FROM instructors i
				JOIN instructor_departments idp ON idp.instructor_id = i.id
				WHERE idp.department_id = %s
				ORDER BY i.full_name
				""",
				(department_id,),
			)
		instructors = cur.fetchall()

		cur.close()
		conn.close()

		return render_template(
				"bolum_panel.html",
				title="Bölüm Yetkilisi Paneli",
				courses=courses,
				departments=departments,
				instructors=instructors,
		)


@app.route("/exams/schedule")
@login_required(roles=["admin", "bolum_yetkilisi"])
def exam_schedule():
		"""Kullanıcının rolüne göre ilgili panele yönlendirir."""
		# Bu route isteği ilgili panele yönlendirir
		if session.get("role") == "admin":
				return redirect(url_for("admin_panel"))
		else:
				return redirect(url_for("bolum_panel"))


@app.route("/exams/schedule/export")
@login_required(roles=["admin", "bolum_yetkilisi"])
def export_exam_schedule():
		"""Sınav programını isteğe bağlı fakülte/bölüm filtresiyle dışa aktarır."""
		faculty_id = request.args.get("faculty_id", type=int)
		department_id = request.args.get("department_id", type=int)

		conn = get_connection()
		cur = conn.cursor(dictionary=True)

		query = """
		SELECT e.exam_date, e.start_time, e.end_time, e.exam_type,
			   c.name AS course_name,
			   GROUP_CONCAT(DISTINCT COALESCE(i2.full_name, i.full_name) SEPARATOR ', ') AS instructor_name,
			   d.name AS department_name,
			   f.name AS faculty_name,
			   GROUP_CONCAT(DISTINCT cl.name SEPARATOR ', ') AS classroom_names
		FROM exams e
		JOIN courses c ON e.course_id = c.id
		JOIN instructors i ON c.instructor_id = i.id
		JOIN departments d ON c.department_id = d.id
		JOIN faculties f ON d.faculty_id = f.id
		LEFT JOIN exam_classrooms ec ON e.id = ec.exam_id
		LEFT JOIN classrooms cl ON ec.classroom_id = cl.id
		LEFT JOIN exam_invigilators ei ON e.id = ei.exam_id
		LEFT JOIN instructors i2 ON ei.instructor_id = i2.id
		"""

		conditions = []
		params = []
		if faculty_id:
				conditions.append("f.id = %s")
				params.append(faculty_id)
		if department_id:
				conditions.append("d.id = %s")
				params.append(department_id)

		if conditions:
				query += " WHERE " + " AND ".join(conditions)

		query += (
				" GROUP BY e.id, e.exam_date, e.start_time, e.end_time, e.exam_type, "
				"c.name, d.name, f.name "
				"ORDER BY e.exam_date, e.start_time, f.name, d.name"
		)

		cur.execute(query, params)
		exams = cur.fetchall()

		cur.close()
		conn.close()

		output = io.StringIO()
		writer = csv.writer(output)
		writer.writerow([
				"Tarih",
				"Başlangıç Saati",
				"Bitiş Saati",
				"Fakülte",
				"Bölüm",
				"Ders",
				"Öğretim Üyesi",
				"Derslikler",
				"Sınav Türü",
		])

		for e in exams:
				writer.writerow([
						str(e["exam_date"]),
						e["start_time"].strftime("%H:%M") if e["start_time"] else "",
						e["end_time"].strftime("%H:%M") if e["end_time"] else "",
						e["faculty_name"],
						e["department_name"],
						e["course_name"],
						e["instructor_name"],
						e.get("classroom_names") or "",
						e["exam_type"],
				])

		response = make_response(output.getvalue())
		response.headers["Content-Type"] = "text/csv; charset=utf-8"
		response.headers["Content-Disposition"] = "attachment; filename=sinav_programi.csv"
		return response


# Sınav programı PDF (ızgara) dışa aktarma (ReportLab)


WEEKDAYS_TR = [
	("PAZARTESİ", 0),
	("SALI", 1),
	("ÇARŞAMBA", 2),
	("PERŞEMBE", 3),
	("CUMA", 4),
]

TIME_SLOTS = [
	("09:00", "10:00"),
	("10:00", "11:00"),
	("11:00", "12:00"),
	("12:00", "13:00"),
	("13:00", "14:00"),
	("14:00", "15:00"),
	("15:00", "16:00"),
	("16:00", "17:00"),
	("17:00", "18:00"),
]


def _minutes_from_hhmm(hhmm: str) -> int:
	"""HH:MM formatındaki metni dakika cinsine çevirir."""
	try:
		parts = hhmm.split(":")
		return int(parts[0]) * 60 + int(parts[1])
	except Exception:
		return 0


def _normalize_time_value(v):
	"""Veritabanından gelen TIME/TIMEDelta/string değeri datetime.time'a çevirir."""
	if isinstance(v, time):
		return v
	if isinstance(v, timedelta):
		seconds = int(v.total_seconds())
		hours, rem = divmod(seconds, 3600)
		minutes, _ = divmod(rem, 60)
		return time(hour=hours, minute=minutes)
	if isinstance(v, str):
		try:
			parts = v.split(":")
			return time(hour=int(parts[0]), minute=int(parts[1]))
		except Exception:
			return None
	return None


def _build_exam_timetable_pdf_bytes(exams, header_lines=None) -> bytes:
	"""Sınav listesinden haftalık grid PDF oluşturur ve bytes döner."""
	if not _REPORTLAB_AVAILABLE:
		raise RuntimeError("ReportLab yüklü değil")

	buffer = io.BytesIO()
	doc = _rl_SimpleDocTemplate(
		buffer,
		pagesize=_rl_landscape(_rl_A4),
		leftMargin=20,
		rightMargin=20,
		topMargin=20,
		bottomMargin=20,
	)

	styles = _rl_getSampleStyleSheet()
	title_style = styles["Heading2"]
	title_style.fontName = "Helvetica-Bold"
	title_style.fontSize = 12
	title_style.leading = 14
	title_style.alignment = 1

	subtitle_style = styles["Normal"]
	subtitle_style.fontName = "Helvetica-Bold"
	subtitle_style.fontSize = 10
	subtitle_style.leading = 12
	subtitle_style.alignment = 1

	cell_style = styles["Normal"]
	cell_style.fontName = "Helvetica"
	cell_style.fontSize = 8
	cell_style.leading = 9
	cell_style.alignment = 1

	elements = []

	# Üst başlıklar
	header_lines = header_lines or [
		"SINAV PROGRAMI",
	]
	if header_lines:
		for line in header_lines[:-1]:
			elements.append(_rl_Paragraph(line, title_style))
	if header_lines:
		elements.append(_rl_Paragraph(header_lines[-1], subtitle_style))
	else:
		elements.append(_rl_Paragraph("SINAV PROGRAMI", subtitle_style))

	elements.append(_rl_Spacer(1, 12))

	# Günleri ve tarihleri çıkar
	days_map = {idx: None for _, idx in WEEKDAYS_TR}
	for e in exams:
		exam_date = e.get("date")
		if isinstance(exam_date, datetime):
			exam_date = exam_date.date()
		if not isinstance(exam_date, date):
			continue
		wd = exam_date.weekday()  # 0 = Pazartesi
		if wd in days_map:
			if days_map[wd] is None or exam_date < days_map[wd]:
				days_map[wd] = exam_date

	ordered_days = []
	for name, idx in WEEKDAYS_TR:
		d = days_map[idx]
		if d is not None:
			label = f"{name}\n{d.strftime('%d.%m.%Y')}"
		else:
			label = name
		ordered_days.append((name, label, idx))

	# Tablo verisini hazırla
	header_row = ["", *[f"{s}-{e}" for s, e in TIME_SLOTS]]
	data = [header_row]

	for _, label, _ in ordered_days:
		row = [label] + ["" for _ in TIME_SLOTS]
		data.append(row)

	spans = []

	# Sınavları tabloya yerleştir
	for exam in exams:
		exam_date = exam.get("date")
		if isinstance(exam_date, datetime):
			exam_date = exam_date.date()
		if not isinstance(exam_date, date):
			continue

		wd = exam_date.weekday()
		day_index = None
		for i, (_, _, idx) in enumerate(ordered_days):
			if idx == wd:
				day_index = i
				break
		if day_index is None:
			continue

		row_idx = 1 + day_index

		start_time_val = _normalize_time_value(exam.get("start"))
		end_time_val = _normalize_time_value(exam.get("end"))
		if not start_time_val or not end_time_val:
			continue

		start_str = start_time_val.strftime("%H:%M")
		end_str = end_time_val.strftime("%H:%M")
		start_min = _minutes_from_hhmm(start_str)
		end_min = _minutes_from_hhmm(end_str)

		slot_start_idx = None
		slot_end_idx = None
		for i, (s, e) in enumerate(TIME_SLOTS):
			s_min = _minutes_from_hhmm(s)
			e_min = _minutes_from_hhmm(e)
			if slot_start_idx is None and start_min >= s_min and start_min < e_min:
				slot_start_idx = i
			if end_min <= e_min and end_min > s_min:
				slot_end_idx = i
				break

		if slot_start_idx is None:
			continue
		if slot_end_idx is None:
			slot_end_idx = slot_start_idx

		col_start = 1 + slot_start_idx
		col_end = 1 + slot_end_idx

		text_lines = []
		course_name = exam.get("course") or exam.get("course_name") or ""
		instructor_name = exam.get("instructor") or exam.get("instructor_name") or ""
		room = exam.get("room") or exam.get("classroom_names") or ""
		if course_name:
			text_lines.append(course_name)
		if instructor_name:
			text_lines.append(instructor_name)
		if room:
			text_lines.append(room)
		cell_text = "<br/>".join(text_lines)

		data[row_idx][col_start] = _rl_Paragraph(cell_text, cell_style)
		if col_end > col_start:
			spans.append(((col_start, row_idx), (col_end, row_idx)))

	# Sütun genişlikleri: gün sütunu daha geniş, diğerleri eşit
	total_width = doc.width
	first_col_width = 90
	slot_count = len(TIME_SLOTS)
	remaining_width = max(total_width - first_col_width, 0)
	other_col_width = remaining_width / slot_count if slot_count else remaining_width
	col_widths = [first_col_width] + [other_col_width] * slot_count

	table = _rl_Table(data, repeatRows=1, colWidths=col_widths)

	style_cmds = [
		("GRID", (0, 0), (-1, -1), 1.0, _rl_colors.black),
		("BOX", (0, 0), (-1, -1), 1.5, _rl_colors.black),
		("ALIGN", (0, 0), (-1, -1), "CENTER"),
		("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
		("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
		("FONTSIZE", (0, 0), (-1, 0), 8),
		("BACKGROUND", (0, 0), (-1, 0), _rl_colors.whitesmoke),
		("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
		("FONTSIZE", (0, 1), (0, -1), 8),
	]

	for (c1, r1), (c2, r2) in spans:
		style_cmds.append(("SPAN", (c1, r1), (c2, r2)))

	table.setStyle(_rl_TableStyle(style_cmds))
	elements.append(table)
	doc.build(elements)
	buffer.seek(0)
	return buffer.getvalue()


@app.route("/exams/schedule/export-pdf-grid")
@login_required(roles=["admin", "bolum_yetkilisi"])
def export_exam_schedule_pdf_grid():
	"""Sınav programını ızgara PDF formatında dışa aktarır."""
	if not _REPORTLAB_AVAILABLE:
		return "ReportLab kütüphanesi yüklü değil. Lütfen 'pip install reportlab' ile yükleyin.", 500

	faculty_id = request.args.get("faculty_id", type=int)
	department_id = request.args.get("department_id", type=int)

	conn = get_connection()
	cur = conn.cursor(dictionary=True)

	query = """
	SELECT e.exam_date, e.start_time, e.end_time, e.exam_type,
		   c.name AS course_name,
		   GROUP_CONCAT(DISTINCT COALESCE(i2.full_name, i.full_name) SEPARATOR ', ') AS instructor_name,
		   d.name AS department_name,
		   f.name AS faculty_name,
		   GROUP_CONCAT(DISTINCT cl.name SEPARATOR ', ') AS classroom_names
	FROM exams e
	JOIN courses c ON e.course_id = c.id
	JOIN instructors i ON c.instructor_id = i.id
	JOIN departments d ON c.department_id = d.id
	JOIN faculties f ON d.faculty_id = f.id
	LEFT JOIN exam_classrooms ec ON e.id = ec.exam_id
	LEFT JOIN classrooms cl ON ec.classroom_id = cl.id
	LEFT JOIN exam_invigilators ei ON e.id = ei.exam_id
	LEFT JOIN instructors i2 ON ei.instructor_id = i2.id
	"""

	conditions = []
	params = []
	if faculty_id:
		conditions.append("f.id = %s")
		params.append(faculty_id)
	if department_id:
		conditions.append("d.id = %s")
		params.append(department_id)

	if conditions:
		query += " WHERE " + " AND ".join(conditions)

	query += (
		" GROUP BY e.id, e.exam_date, e.start_time, e.end_time, e.exam_type, "
		"c.name, d.name, f.name "
		"ORDER BY e.exam_date, e.start_time, f.name, d.name"
	)

	cur.execute(query, params)
	rows = cur.fetchall()
	cur.close()
	conn.close()

	exams = []
	for r in rows:
		exam_date = r.get("exam_date")
		if isinstance(exam_date, datetime):
			exam_date = exam_date.date()
		elif not isinstance(exam_date, date) and exam_date is not None:
			# Tarih string geldiyse parse etmeye çalış
			try:
				exam_date = datetime.fromisoformat(str(exam_date)).date()
			except Exception:
				exam_date = None

		start_val = _normalize_time_value(r.get("start_time"))
		end_val = _normalize_time_value(r.get("end_time"))

		exams.append(
			{
				"date": exam_date,
				"start": start_val,
				"end": end_val,
				"course": r.get("course_name"),
				"instructor": r.get("instructor_name"),
				"room": r.get("classroom_names"),
				"faculty_name": r.get("faculty_name"),
				"department_name": r.get("department_name"),
			}
		)

	# Başlık satırları: üniversite sabit olabilir, fakülte/bölüm dinamik
	faculty_name = rows[0]["faculty_name"] if rows else ""
	department_name = rows[0]["department_name"] if rows else ""
	header_lines = [
		"KOCAELİ SAĞLIK VE TEKNOLOJİ ÜNİVERSİTESİ",
		"MÜHENDİSLİK VE DOĞA BİLİMLERİ FAKÜLTESİ" if not faculty_name else faculty_name.upper(),
		"BİLGİSAYAR MÜHENDİSLİĞİ" if not department_name else department_name.upper(),
		"SINAV PROGRAMI",
	]

	pdf_bytes = _build_exam_timetable_pdf_bytes(exams, header_lines=header_lines)
	response = make_response(pdf_bytes)
	response.headers["Content-Type"] = "application/pdf"
	response.headers["Content-Disposition"] = "attachment; filename=sinav_programi_grid.pdf"
	return response


@app.route("/bolum/course/add", methods=["POST"])
@login_required(roles=["bolum_yetkilisi"])
def add_course():
		"""Bölüm yetkilisi panelinden yeni ders kaydı oluşturur."""
		user_id = session.get("user_id")
		name = request.form.get("name")
		instructor_id = request.form.get("instructor_id")
		# Yeni sistemde öğrenci sayısı formdan alınmaz; başlangıçta 0 ve otomatik güncellenir
		# Dersin öğrenci sayısı başlangıçta 0'dır ve tetikleyicilerle otomatik güncellenir
		student_count = 0
		exam_duration = request.form.get("exam_duration") or "60"
		exam_type = request.form.get("exam_type") or "yazili"
		exam_exists = 1 if request.form.get("exam_exists") == "on" else 0
		special_notes = request.form.get("special_notes") or None

		if not name or not instructor_id:
				flash("Ders adı ve öğretim üyesi zorunludur.")
				return redirect(url_for("bolum_panel"))

		conn = get_connection()
		cur = conn.cursor(dictionary=True)

		# Bölüm yetkilisinin bölümü
		cur.execute(
				"SELECT department_id FROM department_officials WHERE user_id=%s",
				(user_id,),
		)
		row = cur.fetchone()
		if not row:
				cur.close()
				conn.close()
				flash("Bu kullanıcıya bağlı bir bölüm yetkilisi kaydı bulunamadı.")
				return redirect(url_for("login"))

		department_id = row["department_id"]

		cur = conn.cursor()
		cur.execute(
				"""
				INSERT INTO courses
				(name, department_id, instructor_id, student_count, exam_duration, exam_type, exam_exists, special_notes)
				VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
				""",
				(name, department_id, instructor_id, student_count, exam_duration, exam_type, exam_exists, special_notes),
		)
		conn.commit()
		cur.close()
		conn.close()

		flash("Ders başarıyla eklendi.")
		return redirect(url_for("bolum_panel"))


@app.route("/bolum/course/delete/<int:course_id>", methods=["POST"])
@login_required(roles=["bolum_yetkilisi"])
def delete_course(course_id):
		"""Bölüm yetkilisi panelinden seçilen dersi siler."""
		conn = get_connection()
		cur = conn.cursor()
		cur.execute("DELETE FROM courses WHERE id=%s", (course_id,))
		conn.commit()
		cur.close()
		conn.close()

		flash("Ders silindi.")
		return redirect(url_for("bolum_panel"))


# ----------------------
# DERSLİK YÖNETİMİ (BÖLÜM YETKİLİSİ)
# ----------------------


@app.route("/bolum/classrooms")
@login_required(roles=["bolum_yetkilisi", "admin"])
def manage_classrooms():
		"""Derslik listesini JSON formatında döner."""
		conn = get_connection()
		cur = conn.cursor(dictionary=True)
		cur.execute("SELECT id, name, capacity, is_available, near_info, block, nearby_classrooms FROM classrooms WHERE NOT (capacity = 1000 AND is_available = 0) ORDER BY name")
		classrooms = cur.fetchall()
		cur.close()
		conn.close()
		return jsonify(classrooms)


@app.route("/bolum/classrooms/add", methods=["POST"])
@login_required(roles=["bolum_yetkilisi", "admin"])
def add_classroom():
		"""Derslik ekler (form veya JSON isteği)."""
		name = request.form.get("name")
		capacity = request.form.get("capacity") or 0
		is_available = 1 if request.form.get("is_available") == "on" else 0
		near_info = request.form.get("near_info") or None

		if not name:
				flash("Derslik adı zorunludur.")
				return redirect(url_for("manage_classrooms"))

		try:
				capacity = int(capacity)
		except ValueError:
				capacity = 0

		conn = get_connection()
		cur = conn.cursor()
		cur.execute(
				"INSERT INTO classrooms (name, capacity, is_available, near_info) VALUES (%s, %s, %s, %s)",
				(name, capacity, is_available, near_info),
		)
		conn.commit()
		cur.close()
		conn.close()
		# Hem JSON isteklerine hem form gönderimlerine uygun yanıt döner
		if request.accept_mimetypes.best == "application/json" or request.is_json:
				return jsonify({"message": "Derslik eklendi."}), 201
		flash("Derslik eklendi.")
		return redirect(url_for("manage_classrooms"))


@app.route("/bolum/classrooms/delete/<int:classroom_id>", methods=["POST"])
@login_required(roles=["bolum_yetkilisi", "admin"])
def delete_classroom(classroom_id):
		"""Derslik siler (form veya JSON isteği)."""
		conn = get_connection()
		cur = conn.cursor()
		cur.execute("DELETE FROM classrooms WHERE id=%s", (classroom_id,))
		conn.commit()
		cur.close()
		conn.close()
		if request.accept_mimetypes.best == "application/json" or request.is_json:
				return jsonify({"message": "Derslik silindi."})
		flash("Derslik silindi.")
		return redirect(url_for("manage_classrooms"))


@app.route("/api/classrooms", methods=["GET", "POST"])
@login_required(roles=["bolum_yetkilisi", "admin"])
def api_classrooms():
		"""Derslikler için JSON tabanlı listeleme/ekleme API'si."""
		if request.method == "GET":
			conn = get_connection()
			cur = conn.cursor(dictionary=True)
			cur.execute(
				"SELECT id, name, capacity, is_available, near_info, block, nearby_classrooms FROM classrooms WHERE NOT (capacity = 1000 AND is_available = 0) ORDER BY name"
			)
			rows = cur.fetchall()
			cur.close()
			conn.close()
			return jsonify(rows)

		# POST
		data = request.get_json(silent=True) or {}
		name = data.get("name")
		capacity = data.get("capacity") or 0
		is_available = 1 if data.get("is_available", True) else 0
		near_info = data.get("near_info") or None
		block = data.get("block") or None
		nearby_classrooms = data.get("nearby_classrooms") or None

		if not name:
				return jsonify({"message": "Derslik adı zorunludur."}), 400

		try:
				capacity = int(capacity)
		except (TypeError, ValueError):
				capacity = 0

		conn = get_connection()
		cur = conn.cursor()
		cur.execute(
				"INSERT INTO classrooms (name, capacity, is_available, near_info, block, nearby_classrooms) VALUES (%s, %s, %s, %s, %s, %s)",
				(name, capacity, is_available, near_info, block, nearby_classrooms),
		)
		conn.commit()
		new_id = cur.lastrowid
		cur.close()
		conn.close()
		return jsonify(
				{
						"id": new_id,
						"name": name,
						"capacity": capacity,
						"is_available": bool(is_available),
						"near_info": near_info,
						"block": block,
						"nearby_classrooms": nearby_classrooms,
				}
		), 201


@app.route("/api/classrooms/<int:classroom_id>", methods=["PUT", "DELETE"])
@login_required(roles=["bolum_yetkilisi", "admin"])
def api_classroom_detail(classroom_id):
		"""Derslik guncelleme / silme için JSON API."""
		conn = get_connection()
		if request.method == "DELETE":
				cur = conn.cursor()
				try:
						cur.execute("DELETE FROM classrooms WHERE id=%s", (classroom_id,))
						conn.commit()
				except mysql.connector.Error as e:
						try:
								conn.rollback()
						except Exception:
								pass
						return jsonify({"message": f"Derslik silinemedi: {str(e)}"}), 400
				finally:
						try:
								cur.close()
						except Exception:
								pass
						try:
								conn.close()
						except Exception:
								pass
				return jsonify({"message": "Derslik silindi."})

		# PUT - güncelle
		cur = conn.cursor(dictionary=True)
		cur.execute(
				"SELECT id, name, capacity, is_available, near_info, block, nearby_classrooms FROM classrooms WHERE id=%s",
				(classroom_id,),
		)
		existing = cur.fetchone() or {}

		data = request.get_json(silent=True) or {}
		name = data.get("name")
		capacity = data.get("capacity") if "capacity" in data else existing.get("capacity", 0)
		is_available = 1 if data.get("is_available", bool(existing.get("is_available", True))) else 0
		near_info = data.get("near_info") if "near_info" in data else existing.get("near_info")
		block = data.get("block") if "block" in data else existing.get("block")
		nearby_classrooms = (
				data.get("nearby_classrooms") if "nearby_classrooms" in data else existing.get("nearby_classrooms")
		)

		if not name:
				cur.close()
				conn.close()
				return jsonify({"message": "Derslik adı zorunludur."}), 400

		try:
				capacity = int(capacity)
		except (TypeError, ValueError):
				capacity = 0

		cur.execute(
				"UPDATE classrooms SET name=%s, capacity=%s, is_available=%s, near_info=%s, block=%s, nearby_classrooms=%s WHERE id=%s",
				(name, capacity, is_available, near_info, block, nearby_classrooms, classroom_id),
		)
		conn.commit()
		cur.close()
		conn.close()
		return jsonify(
				{
						"id": classroom_id,
						"name": name,
						"capacity": capacity,
						"is_available": bool(is_available),
						"near_info": near_info,
						"block": block,
						"nearby_classrooms": nearby_classrooms,
				}
		)


# ----------------------
# JSON API: FAKÜLTE / BÖLÜM YÖNETİMİ
# ----------------------


@app.route("/api/admin/faculties", methods=["GET", "POST"])
@login_required(roles=["admin"])
def api_admin_faculties():
	"""Fakülte listeleme ve ekleme."""
	if request.method == "GET":
		conn = get_connection()
		cur = conn.cursor(dictionary=True)
		cur.execute("SELECT id, name FROM faculties ORDER BY name")
		rows = cur.fetchall()
		cur.close()
		conn.close()
		return jsonify(rows)

	# POST
	data = request.get_json(silent=True) or {}
	name = data.get("name")
	if not name:
		return jsonify({"message": "Fakülte adı zorunludur."}), 400

	conn = get_connection()
	cur = conn.cursor()
	cur.execute("INSERT INTO faculties (name) VALUES (%s)", (name,))
	conn.commit()
	new_id = cur.lastrowid
	cur.close()
	conn.close()
	return jsonify({"message": "Fakülte eklendi.", "id": new_id, "name": name}), 201


@app.route("/api/admin/faculties/<int:faculty_id>", methods=["PUT", "DELETE"])
@login_required(roles=["admin"])
def api_admin_faculty_detail(faculty_id):
	"""Tek bir fakültenin adını güncelle veya fakülteyi sil."""
	if request.method == "DELETE":
		conn = get_connection()
		cur = conn.cursor()
		cur.execute("DELETE FROM faculties WHERE id=%s", (faculty_id,))
		conn.commit()
		cur.close()
		conn.close()
		return jsonify({"message": "Fakülte silindi."})

	data = request.get_json(silent=True) or {}
	name = data.get("name")
	if not name:
		return jsonify({"message": "Fakülte adı zorunludur."}), 400

	conn = get_connection()
	cur = conn.cursor()
	cur.execute("UPDATE faculties SET name=%s WHERE id=%s", (name, faculty_id))
	conn.commit()
	cur.close()
	conn.close()
	return jsonify({"message": "Fakülte güncellendi.", "id": faculty_id, "name": name})


@app.route("/api/admin/departments", methods=["GET", "POST"])
@login_required(roles=["admin"])
def api_admin_departments():
	"""Bölüm listeleme ve ekleme."""
	if request.method == "GET":
		conn = get_connection()
		cur = conn.cursor(dictionary=True)
		cur.execute(
			"""
			SELECT d.id, d.name AS department_name, d.faculty_id, f.name AS faculty_name,
				   u.username AS official_username
			FROM departments d
			JOIN faculties f ON d.faculty_id = f.id
			LEFT JOIN department_officials dof ON dof.department_id = d.id
			LEFT JOIN users u ON dof.user_id = u.id
			ORDER BY f.name, d.name
			"""
		)
		rows = cur.fetchall()
		cur.close()
		conn.close()
		return jsonify(rows)

	# POST
	data = request.get_json(silent=True) or {}
	name = data.get("name")
	faculty_id = data.get("faculty_id")
	if not name or not faculty_id:
		return jsonify({"message": "Bölüm adı ve fakülte zorunludur."}), 400

	conn = get_connection()
	cur = conn.cursor()
	cur.execute(
		"INSERT INTO departments (faculty_id, name) VALUES (%s, %s)",
		(faculty_id, name),
	)
	conn.commit()
	new_id = cur.lastrowid
	cur.close()
	conn.close()
	return jsonify({"id": new_id, "name": name, "faculty_id": faculty_id}), 201


@app.route("/api/admin/departments/<int:department_id>", methods=["PUT", "DELETE"])
@login_required(roles=["admin"])
def api_admin_department_detail(department_id):
	"""Tek bir bölümün adını/fakültesini güncelle veya bölümü sil."""
	if request.method == "DELETE":
		conn = get_connection()
		cur = conn.cursor()
		cur.execute("DELETE FROM departments WHERE id=%s", (department_id,))
		conn.commit()
		cur.close()
		conn.close()
		return jsonify({"message": "Bölüm silindi."})

	data = request.get_json(silent=True) or {}
	name = data.get("name")
	faculty_id = data.get("faculty_id")
	if not name or not faculty_id:
		return jsonify({"message": "Bölüm adı ve fakülte zorunludur."}), 400

	conn = get_connection()
	cur = conn.cursor()
	cur.execute(
		"UPDATE departments SET name=%s, faculty_id=%s WHERE id=%s",
		(name, faculty_id, department_id),
	)
	conn.commit()
	cur.close()
	conn.close()
	return jsonify({"message": "Bölüm güncellendi.", "id": department_id, "name": name, "faculty_id": faculty_id})


@app.route("/api/admin/department_officials", methods=["GET", "POST"])
@app.route("/api/admin/officials", methods=["GET", "POST"])
@login_required(roles=["admin"])
def api_admin_department_officials():
	"""Bölüm yetkilisi atamaları."""
	if request.method == "GET":
		conn = get_connection()
		cur = conn.cursor(dictionary=True)
		
		# Bölüm Başkanı rolündeki kullanıcıları listele
		cur.execute(
			"SELECT id, username, full_name FROM users WHERE role='bolum_yetkilisi' ORDER BY full_name, username"
		)
		users = cur.fetchall()
		
		# Mevcut atamaları da getir (officials listesi için)
		cur.execute(
			"""
			SELECT dof.id, d.name, d.faculty_id, f.name AS faculty_name,
				   u.full_name AS user_name
			FROM department_officials dof
			JOIN departments d ON dof.department_id = d.id
			JOIN faculties f ON d.faculty_id = f.id
			LEFT JOIN users u ON dof.user_id = u.id
			ORDER BY f.name, d.name
			"""
		)
		officials = cur.fetchall()
		
		cur.close()
		conn.close()
		return jsonify({"users": users, "officials": officials})

	# POST: Bölüm yetkilisi ata
	data = request.get_json(silent=True) or {}
	department_id = data.get("department_id")
	user_id = data.get("user_id")
	if not department_id or not user_id:
		return jsonify({"message": "Bölüm ve kullanıcı seçilmelidir."}), 400

	conn = get_connection()
	cur = conn.cursor()
	# Önce mevcut atamayı sil
	cur.execute("DELETE FROM department_officials WHERE department_id=%s", (department_id,))
	# Yeni atamayı ekle
	cur.execute(
		"INSERT INTO department_officials (user_id, department_id) VALUES (%s, %s)",
		(user_id, department_id),
	)
	conn.commit()
	cur.close()
	conn.close()
	return jsonify({"message": "Bölüm yetkilisi ataması güncellendi."})


@app.route("/api/admin/users", methods=["POST"])
@login_required(roles=["admin"])
def api_admin_create_user():
	"""Admin paneli: Yeni kullanıcı oluştur."""
	data = request.get_json(silent=True) or {}
	username = data.get("username", "").strip()
	password = data.get("password", "").strip()
	full_name = data.get("full_name", "").strip()
	department_id = data.get("department_id")
	role = data.get("role", "").strip()
	
	# Bölüm yetkilisi için department_id gerekmez, diğerleri için gerekli
	if not username or not password or not full_name or not role:
		return jsonify({"message": "Kullanıcı adı, şifre, ad soyad ve rol zorunludur."}), 400
	
	if role in ["ogretim_uyesi", "ogrenci"] and not department_id:
		return jsonify({"message": "Öğretim üyesi ve öğrenci için bölüm seçimi zorunludur."}), 400
	
	if role not in ["bolum_yetkilisi", "ogretim_uyesi", "ogrenci"]:
		return jsonify({"message": "Geçersiz rol."}), 400

	conn = get_connection()
	cur = conn.cursor()
	
	try:
		# 1. Kullanıcı adının mevcut olup olmadığını kontrol et
		cur.execute("SELECT id FROM users WHERE username=%s", (username,))
		if cur.fetchone():
			cur.close()
			conn.close()
			return jsonify({"message": "Bu kullanıcı adı zaten kullanılıyor."}), 400
		
		# 2. Yeni kullanıcı oluştur
		cur.execute(
			"INSERT INTO users (username, password, role, full_name) VALUES (%s, %s, %s, %s)",
			(username, password, role, full_name),
		)
		user_id = cur.lastrowid
		
		# 3. Role göre ek tablolara kayıt ekle
		# Bölüm yetkilisi için department_officials'a ekleme yapılmaz, sadece users'a eklenir
		# Admin bölüm ataması yaptığında department_officials'a eklenecek
		if role == "ogretim_uyesi":
			# İlk instructor kaydını oluştur ve ilişki tablosuna ekle
			cur.execute(
				"INSERT INTO instructors (user_id, department_id, full_name) VALUES (%s, %s, %s)",
				(user_id, department_id, full_name),
			)
			inst_id = cur.lastrowid
			_ensure_instructor_department_link(conn, inst_id, department_id)
		elif role == "ogrenci":
			# Seçilen bölüme ata
			cur.execute(
				"INSERT INTO students (user_id, department_id, full_name) VALUES (%s, %s, %s)",
				(user_id, department_id, full_name),
			)
		
		conn.commit()
		cur.close()
		conn.close()
		role_names = {
			"bolum_yetkilisi": "Bölüm Yetkilisi",
			"ogretim_uyesi": "Öğretim Üyesi",
			"ogrenci": "Öğrenci"
		}
		return jsonify({"message": f"{role_names[role]} başarıyla oluşturuldu."})
	except mysql.connector.Error as e:
		conn.rollback()
		cur.close()
		conn.close()
		return jsonify({"message": f"Hata: {str(e)}"}), 500


@app.route("/api/admin/import_class_lists", methods=["POST"])
@login_required(roles=["admin"])
def api_admin_import_class_lists():
	"""Sınıf listelerini, istemcinin yüklediği .xls dosyalarından içe aktarır.

	Bu uç nokta klasör taraması yapmaz; yalnızca HTTP üzerinden yüklenen dosyalarla çalışır.
	"""

	try:
		if not request.files:
			return jsonify({"message": "Lütfen en az bir .xls dosyası yükleyin."}), 400

		# Hem "files" listesi hem de tekil "file" alanını destekle
		uploaded_files = request.files.getlist("files") or []
		if not uploaded_files:
			single = request.files.get("file")
			if single is not None:
				uploaded_files = [single]

		valid_files = [
			f for f in uploaded_files
			if f and f.filename and f.filename.lower().endswith(".xls")
		]
		if not valid_files:
			return jsonify({"message": "Yalnızca .xls uzantılı dosyalar kabul edilir."}), 400

		if xlrd is None:
			return jsonify({"message": "xlrd kütüphanesi yüklü değil. Lütfen 'pip install xlrd==1.2.0' komutunu çalıştırın."}), 400
		# Mevcut verileri silmeden, yeni sınıf listelerini mevcut yapıya ekle
		conn = get_connection()
		imported_files = []
		stats = {}
		try:
			for f in valid_files:
				filename = secure_filename(f.filename)
				if not filename.lower().endswith(".xls"):
					continue
				file_bytes = f.read() if f else b""
				if not file_bytes:
					continue
				book = xlrd.open_workbook(file_contents=file_bytes)
				sheet = book.sheet_by_index(0)
				if _import_single_class_list_sheet(conn, sheet, filename, stats):
					imported_files.append(filename)
		finally:
			conn.close()

		files = imported_files
		created_count = stats.get("enrollments_created", 0)
		updated_count = stats.get("enrollments_updated", 0)

		# Sınıf listeleri yüklendikten sonra, derslerden gelen
		# (ogretim_uyesi, bolum) eşleşmelerine göre ilişki tablosunu güncelle.
		created_links = ensure_instructor_department_records_from_courses()
		# Olası eski veriler için tekrar migrasyon çalıştır (çok-bölüm desteği).
		migrate_instructors_to_multi_departments()

		base_message = "Uygun XLS dosyası bulunamadı." if not files else f"{len(files)} dosya yüklendi."
		stats_message = f" Yeni kayıt: {created_count}, güncellenen: {updated_count}."
		response_payload = {
			"files": files if files else [],
			"created_links": created_links,
			"stats": {
				"enrollments_created": created_count,
				"enrollments_updated": updated_count,
			},
		}
		response_payload["message"] = base_message + stats_message
		return jsonify(response_payload), 200
	except FileNotFoundError as e:
		return jsonify({"message": str(e)}), 400
	except RuntimeError as e:
		# Örn. xlrd yüklü değilse
		return jsonify({"message": str(e)}), 400
	except Exception as e:
		return jsonify({"message": f"Sınıf listeleri yüklenirken hata oluştu: {str(e)}"}), 500


def _extract_class_list_course_department_name(sheet):
	"""Sınıf listesi sheet'inden dersin/belgenin ait olduğu bölüm adını çıkarmaya çalışır.

	Bu, `_import_single_class_list_sheet` içindeki meta çıkarım mantığıyla uyumlu olacak
	şekilde tasarlanmıştır; sadece doğrulama için kullanılır ve veritabanına yazmaz.
	"""
	# Önce tablo başlığını bul (#, Bölüm, Öğrenci no, Adı Soyadı, Açıklama)
	header_row = None
	col_bolum = col_no = col_name = None
	for r in range(sheet.nrows):
		values = [str(sheet.cell_value(r, c)).strip() for c in range(sheet.ncols)]
		lower_vals = [v.lower() for v in values]
		if ("bölüm" in lower_vals or "bolum" in lower_vals) and any(
			"öğrenci" in v or "ogrenci" in v for v in lower_vals
		) and any("ad" in v and "soy" in v for v in lower_vals):
			header_row = r
			for c, v in enumerate(lower_vals):
				if v.startswith("bölüm") or v.startswith("bolum"):
					col_bolum = c
				elif "öğrenci" in v or "ogrenci" in v:
					col_no = c
				elif ("adı" in v or "adi" in v) and "soy" in v:
					col_name = c
			break

	if header_row is None or col_bolum is None or col_no is None or col_name is None:
		return None

	department_name = None
	pattern_course_code = re.compile(r"[A-Z]{3}\d{3}")

	# Başlıktan önceki satırlarda meta bilgiyi tara
	for r in range(0, header_row):
		row_vals = [str(sheet.cell_value(r, c)).strip() for c in range(sheet.ncols)]
		row_text = " ".join([v for v in row_vals if v])
		if not row_text:
			continue
		for raw_line in row_text.splitlines():
			line = raw_line.strip()
			if not line:
				continue
			upper = line.upper()
			# `_import_single_class_list_sheet` ile aynı basit bölüm yakalama heuristiği
			if department_name is None and "MÜHENDİSLİ" in upper and "FAKÜLTES" not in upper:
				department_name = line
			# Bazı dosyalarda bölüm satırı fakülte satırıyla birlikte gelebiliyor
			if department_name is None:
				maybe_dep = _extract_department_name_from_header(line)
				if maybe_dep:
					department_name = maybe_dep
			# Ders kodu bulunan satırlar genelde ders satırıdır; bazı formatlarda bölüm adı
			# bu satırda yer alabilir ama burada güvenli şekilde çözümleyemeyiz.
			_ = pattern_course_code.search(upper)

	# Bulunamadıysa, tablodaki "Bölüm" kolonundan ilk dolu değeri al
	if department_name is None:
		for r in range(header_row + 1, min(sheet.nrows, header_row + 20)):
			cell_val = _normalize_text(sheet.cell_value(r, col_bolum))
			if cell_val:
				department_name = cell_val
				break

	return _normalize_text(department_name) if department_name else None


@app.route("/api/bolum/import_class_lists", methods=["POST"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_import_class_lists():
	"""Bölüm yetkilisi için sınıf listesi yükleme.

	Kısıt: Bölüm yetkilisi yalnızca kendi bölümüne ait sınıf listelerini içe aktarır.
	Yüklemede başka bölümlere ait dosyalar varsa bunlar reddedilir (atlanır) ve
	mesajda bildirilir; ancak kendi bölümüne ait dosyalar varsa içe aktarım devam eder.
	"""
	try:
		if not request.files:
			return jsonify({"message": "Lütfen en az bir .xls dosyası yükleyin."}), 400

		uploaded_files = request.files.getlist("files") or []
		if not uploaded_files:
			single = request.files.get("file")
			if single is not None:
				uploaded_files = [single]

		valid_files = [
			f for f in uploaded_files
			if f and f.filename and f.filename.lower().endswith(".xls")
		]
		if not valid_files:
			return jsonify({"message": "Yalnızca .xls uzantılı dosyalar kabul edilir."}), 400

		if xlrd is None:
			return jsonify({"message": "xlrd kütüphanesi yüklü değil. Lütfen 'pip install xlrd==1.2.0' komutunu çalıştırın."}), 400

		user_id = session.get("user_id")
		conn = get_connection()
		cur = conn.cursor(dictionary=True)
		cur.execute(
			"SELECT d.id AS department_id, d.name AS department_name "
			"FROM department_officials dof JOIN departments d ON dof.department_id=d.id "
			"WHERE dof.user_id=%s",
			(user_id,),
		)
		row = cur.fetchone()
		cur.close()
		conn.close()
		if not row:
			return jsonify({"message": "Bu kullanıcıya bağlı bir bölüm yetkilisi kaydı bulunamadı."}), 400

		official_department_name = row.get("department_name") or ""
		official_key = _normalize_key(official_department_name)

		# Ön doğrulama: Dosyaların ait olduğu bölümü tespit et
		mismatches = []
		unreadable = []
		file_payloads = []  # (filename, bytes)
		for f in valid_files:
			filename = secure_filename(f.filename)
			file_bytes = f.read() if f else b""
			if not file_bytes:
				unreadable.append(filename or "(isimsiz)")
				continue
			try:
				book = xlrd.open_workbook(file_contents=file_bytes)
				sheet = book.sheet_by_index(0)
				dep_name = _extract_class_list_course_department_name(sheet)
				if not dep_name:
					unreadable.append(filename)
					continue
				if _normalize_key(dep_name) != official_key:
					mismatches.append({"file": filename, "department": dep_name})
					continue
				file_payloads.append((filename, file_bytes))
			except Exception:
				unreadable.append(filename)

		# Hiç kendi bölümüne ait dosya yoksa (hepsi farklı bölüm/okunamadı/boş) hata dön
		if not file_payloads:
			if mismatches:
				bad_files = ", ".join([f"{m['file']} ({m['department']})" for m in mismatches])
				return jsonify({
					"message": (
						"Bu bölüm yetkilisi yalnızca kendi bölümüne ait sınıf listelerini yükleyebilir. "
						f"Beklenen bölüm: {official_department_name}. Bu yüklemede kendi bölümünüze ait dosya bulunamadı. "
						f"Atlanan dosyalar: {bad_files}."
					),
					"mismatches": mismatches,
				}), 400
			return jsonify({"message": "Yüklenen dosyalardan bölüm bilgisi okunamadı veya dosyalar boş."}), 400

		# İçe aktarım
		conn = get_connection()
		imported_files = []
		stats = {}
		try:
			for filename, file_bytes in file_payloads:
				book = xlrd.open_workbook(file_contents=file_bytes)
				sheet = book.sheet_by_index(0)
				if _import_single_class_list_sheet(conn, sheet, filename, stats):
					imported_files.append(filename)
		finally:
			conn.close()

		created_count = stats.get("enrollments_created", 0)
		updated_count = stats.get("enrollments_updated", 0)

		created_links = ensure_instructor_department_records_from_courses()
		migrate_instructors_to_multi_departments()

		base_message = "Uygun XLS dosyası bulunamadı." if not imported_files else f"{len(imported_files)} dosya yüklendi."
		stats_message = f" Yeni kayıt: {created_count}, güncellenen: {updated_count}."
		response_payload = {
			"files": imported_files if imported_files else [],
			"mismatches": mismatches,
			"created_links": created_links,
			"stats": {
				"enrollments_created": created_count,
				"enrollments_updated": updated_count,
			},
		}
		msg_parts = [base_message + stats_message]
		if mismatches:
			skipped_files = ", ".join([f"{m['file']} ({m['department']})" for m in mismatches])
			msg_parts.append(f" {len(mismatches)} dosya farklı bölüm olduğu için atlandı: {skipped_files}.")
		if unreadable:
			response_payload["unreadable_files"] = unreadable
			msg_parts.append(" Bazı dosyalar okunamadı.")
		response_payload["message"] = "".join(msg_parts)
		return jsonify(response_payload), 200
	except RuntimeError as e:
		return jsonify({"message": str(e)}), 400
	except Exception as e:
		return jsonify({"message": f"Sınıf listeleri yüklenirken hata oluştu: {str(e)}"}), 500


# Kullanıcı Listeleri API (Bölüm Yetkilileri, Öğretim Üyeleri, Öğrenciler)
@app.route("/api/admin/user-tables")
@login_required(roles=["admin"])
def api_admin_user_tables():
	"""Admin paneli için kullanıcı listelerini (yetkili/öğretim üyesi/öğrenci) döndürür."""
	conn = get_connection()
	cur = conn.cursor(dictionary=True)
	# Bölüm yetkilileri
	cur.execute(
		"""
		SELECT dof.id, u.full_name, u.username, d.name AS department
		FROM department_officials dof
		JOIN users u ON dof.user_id = u.id
		JOIN departments d ON dof.department_id = d.id
		"""
	)
	officials = cur.fetchall()
	# Öğretim üyeleri: kullanıcı bazlı grupla, bölümleri sonradan birleştir
	cur.execute(
		"""
		SELECT i.id, i.user_id, u.full_name, u.username
		FROM instructors i
		JOIN users u ON i.user_id = u.id
		ORDER BY u.full_name, i.id
		"""
	)
	rows = cur.fetchall()

	# Aynı kullanıcıya ait birden fazla instructor kaydını tek satırda toplamak için
	instructors_by_user = {}
	for row in rows:
		uid = row["user_id"]
		entry = instructors_by_user.get(uid)
		if entry is None:
			entry = {
				"id": row["id"],  # admin.js bu id ile güncelle/sil işlemi yapıyor
				"user_id": uid,
				"full_name": row["full_name"],
				"username": row["username"],
			}
			instructors_by_user[uid] = entry
		else:
			# Daha küçük bir instructor.id varsa onu tercih et (deterministik olsun)
			if row["id"] < entry["id"]:
				entry["id"] = row["id"]

	# Bölüm bilgilerini instructor_departments (otorite), instructors ve courses tablolarından topla
	# Not: Eğer instructor_departments'ta kayıt varsa, courses'tan bölüm eklemeyiz.
	dept_map = {}
	has_explicit_memberships = set()
	# 1) instructor_departments tablosundan (çoklu bölüm üyelikleri)
	cur.execute(
		"""
		SELECT i.user_id AS user_id, d.name AS department_name
		FROM instructor_departments idp
		JOIN instructors i ON idp.instructor_id = i.id
		JOIN departments d ON idp.department_id = d.id
		"""
	)
	for row in cur.fetchall():
		uid = row["user_id"]
		name = row["department_name"]
		has_explicit_memberships.add(uid)
		dept_map.setdefault(uid, set()).add(name)

	# 2) instructors tablosundaki birincil department_id (yedek)
	cur.execute(
		"""
		SELECT i.user_id AS user_id, d.name AS department_name
		FROM instructors i
		JOIN departments d ON i.department_id = d.id
		"""
	)
	for row in cur.fetchall():
		uid = row["user_id"]
		name = row["department_name"]
		dept_map.setdefault(uid, set()).add(name)

	# 3) courses tablosundan (ders verdikleri diğer bölümler)
	# Sadece instructor_departments'ta hiç kayıt yoksa ekle (geriye dönük doldurma davranışı)
	cur.execute(
		"""
		SELECT DISTINCT i.user_id AS user_id, d.name AS department_name
		FROM courses c
		JOIN instructors i ON c.instructor_id = i.id
		JOIN departments d ON c.department_id = d.id
		"""
	)
	for row in cur.fetchall():
		uid = row["user_id"]
		if uid in has_explicit_memberships:
			continue
		name = row["department_name"]
		dept_map.setdefault(uid, set()).add(name)

	# Son tablo: her kullanıcı için bölümleri virgülle birleştir
	instructors = []
	for uid, base in instructors_by_user.items():
		departments = sorted(dept_map.get(uid, []))
		base["department"] = ", ".join(departments)
		instructors.append(base)

	# Görüntüleme için id'ye göre sıralayalım
	instructors.sort(key=lambda x: x["id"])
	# Öğrenciler
	cur.execute(
		"""
		SELECT s.id, s.full_name, u.username, d.name AS department
		FROM students s
		JOIN departments d ON s.department_id = d.id
		JOIN users u ON s.user_id = u.id
		"""
	)
	students = cur.fetchall()
	cur.close()
	conn.close()
	return jsonify(
		{
			"officials": officials,
			"instructors": instructors,
			"students": students,
		}
	)


@app.route("/api/admin/fix_instructor_departments", methods=["POST"])
@login_required(roles=["admin"])
def api_admin_fix_instructor_departments():
	"""Admin: Dersler uzerinden eksik ogretim uyesi-bolum kayitlarini tamamla.

	Bu endpoint, courses tablosundaki instructor_id / department_id
	eslesmelerini tarar ve ayni user_id icin instructors tablosunda
	bu bolumde kayit yoksa otomatik olarak olusturur. Yeni olusan her
	instructor icin tum gunler icin varsayilan musaitlik kayitlari da
	eklendigi icin, programin diger bolumleri bu kayitlari sorunsuz
	kullanabilir.
	"""
	try:
		# Önce derslere göre ilişki tablosunu güncelle, sonra migrasyonu çalıştır
		created_links = ensure_instructor_department_records_from_courses()
		migrate_instructors_to_multi_departments()
		return jsonify({
			"message": f"{created_links} yeni öğretim üyesi-bölüm ilişkisi oluşturuldu ve instructor kayıtları senkronize edildi.",
			"created_links": created_links,
		}), 200
	except mysql.connector.Error as e:
		return jsonify({"message": f"Hata: {str(e)}"}), 500


@app.route("/api/admin/instructors/<int:instructor_id>", methods=["PUT", "DELETE"])
@login_required(roles=["admin"])
def api_admin_update_instructor(instructor_id):
	"""Admin: Öğretim üyesi güncelleme veya silme."""
	if request.method == "DELETE":
		conn = get_connection()
		cur = conn.cursor(dictionary=True)
		cur.execute("SELECT user_id FROM instructors WHERE id=%s", (instructor_id,))
		row = cur.fetchone()
		if not row:
			cur.close()
			conn.close()
			return jsonify({"message": "Kayıt bulunamadı."}), 404
		user_id = row["user_id"]
		cur.close()
		cur = conn.cursor()
		# Kullanıcıyı silmek, ilgili instructor ve ilişkili kayıtları da kaldırır (ON DELETE CASCADE)
		cur.execute("DELETE FROM users WHERE id=%s", (user_id,))
		conn.commit()
		cur.close()
		conn.close()
		return jsonify({"message": "Öğretim üyesi ve ilişkili kullanıcı silindi."})

	data = request.get_json(silent=True) or {}
	full_name = (data.get("full_name") or "").strip()
	department_ids = data.get("department_ids")
	department_id = data.get("department_id")

	# department_ids (çoklu) veya department_id (tekli) kabul et
	dept_list = []
	if isinstance(department_ids, list):
		dept_list = department_ids
	elif isinstance(department_ids, str):
		# "1,2,3" gibi gelenleri de kabul et
		dept_list = [p.strip() for p in department_ids.split(",") if p.strip()]
	elif department_id is not None:
		dept_list = [department_id]

	# Normalize et / doğrula
	try:
		dept_list = [int(x) for x in dept_list]
	except (TypeError, ValueError):
		dept_list = []
	dept_list = [d for d in dept_list if d > 0]
	# deterministik ve tekrarları kaldır
	dept_list = sorted(set(dept_list))

	if not full_name or not dept_list:
		return jsonify({"message": "Ad soyad ve en az 1 bölüm zorunludur."}), 400

	primary_department_id = dept_list[0]

	conn = get_connection()
	cur = conn.cursor(dictionary=True)
	cur.execute("SELECT user_id FROM instructors WHERE id=%s", (instructor_id,))
	row = cur.fetchone()
	if not row:
		cur.close()
		conn.close()
		return jsonify({"message": "Kayıt bulunamadı."}), 404
	user_id = row["user_id"]
	cur.close()
	cur = conn.cursor()
	# Not: Admin panelindeki listede ad soyad users.full_name üzerinden gösteriliyor.
	# Bu yüzden instructors.full_name yanında users.full_name'i de senkronize ediyoruz.
	cur.execute("UPDATE users SET full_name=%s WHERE id=%s", (full_name, user_id))
	# Aynı kullanıcıya ait birden fazla instructor kaydı olabilir; ad-soyadı hepsinde güncelle.
	cur.execute("UPDATE instructors SET full_name=%s WHERE user_id=%s", (full_name, user_id))
	# instructors tablosundaki department_id: "birincil" bölüm olarak tutulur
	cur.execute(
		"UPDATE instructors SET department_id=%s WHERE id=%s",
		(primary_department_id, instructor_id),
	)
	# Çoklu bölüm ilişkilerini senkronize et
	cur.execute("DELETE FROM instructor_departments WHERE instructor_id=%s", (instructor_id,))
	for dept_id in dept_list:
		cur.execute(
			"INSERT IGNORE INTO instructor_departments (instructor_id, department_id) VALUES (%s, %s)",
			(instructor_id, dept_id),
		)
	conn.commit()
	cur.close()
	conn.close()
	return jsonify({"message": "Öğretim üyesi güncellendi.", "department_ids": dept_list, "primary_department_id": primary_department_id})


@app.route("/api/admin/students/<int:student_id>", methods=["PUT", "DELETE"])
@login_required(roles=["admin"])
def api_admin_update_student(student_id):
	"""Admin: Öğrenci güncelleme veya silme."""
	if request.method == "DELETE":
		conn = get_connection()
		cur = conn.cursor(dictionary=True)
		cur.execute("SELECT user_id FROM students WHERE id=%s", (student_id,))
		row = cur.fetchone()
		if not row:
			cur.close()
			conn.close()
			return jsonify({"message": "Kayıt bulunamadı."}), 404
		user_id = row["user_id"]
		cur.close()
		cur = conn.cursor()
		cur.execute("DELETE FROM users WHERE id=%s", (user_id,))
		conn.commit()
		cur.close()
		conn.close()
		return jsonify({"message": "Öğrenci ve ilişkili kullanıcı silindi."})

	data = request.get_json(silent=True) or {}
	full_name = (data.get("full_name") or "").strip()
	department_id = data.get("department_id")
	if not full_name or not department_id:
		return jsonify({"message": "Ad soyad ve bölüm zorunludur."}), 400

	conn = get_connection()
	cur = conn.cursor()
	cur.execute(
		"UPDATE students SET full_name=%s, department_id=%s WHERE id=%s",
		(full_name, department_id, student_id),
	)
	conn.commit()
	cur.close()
	conn.close()
	return jsonify({"message": "Öğrenci güncellendi."})


@app.route("/api/admin/officials/<int:official_id>", methods=["PUT", "DELETE"])
@login_required(roles=["admin"])
def api_admin_update_official(official_id):
	"""Admin: Bölüm yetkilisi güncelleme veya silme."""
	conn = get_connection()
	cur = conn.cursor(dictionary=True)

	# İlgili kullanıcıyı bul
	cur.execute(
		"SELECT user_id FROM department_officials WHERE id=%s",
		(official_id,),
	)
	row = cur.fetchone()
	if not row:
		cur.close()
		conn.close()
		return jsonify({"message": "Kayıt bulunamadı."}), 404

	user_id = row["user_id"]

	if request.method == "DELETE":
		cur.close()
		cur = conn.cursor()
		# Kullanıcıyı sil, bölüm yetkilisi kaydı da ON DELETE CASCADE ile silinir
		cur.execute("DELETE FROM users WHERE id=%s", (user_id,))
		conn.commit()
		cur.close()
		conn.close()
		return jsonify({"message": "Bölüm yetkilisi ve ilişkili kullanıcı silindi."})

	data = request.get_json(silent=True) or {}
	full_name = (data.get("full_name") or "").strip()  # burada username olarak tutuluyor
	department_id = data.get("department_id")
	if not full_name or not department_id:
		cur.close()
		conn.close()
		return jsonify({"message": "Ad soyad/kullanıcı adı ve bölüm zorunludur."}), 400

	cur.close()
	cur = conn.cursor()
	try:
		# Kullanıcının ad soyad bilgisini güncelle (username değil, full_name)
		cur.execute("UPDATE users SET full_name=%s WHERE id=%s", (full_name, user_id))
		# Bölüm yetkilisinin bölümünü güncelle
		cur.execute(
			"UPDATE department_officials SET department_id=%s WHERE id=%s",
			(department_id, official_id),
		)
		conn.commit()
	except mysql.connector.Error as e:
		conn.rollback()
		cur.close()
		conn.close()
		return jsonify({"message": f"Hata: {str(e)}"}), 500

	cur.close()
	conn.close()
	return jsonify({"message": "Bölüm yetkilisi güncellendi."})


# Bölüm Yetkilisi: Öğretim Üyesi / Öğrenci Kullanıcı Oluşturma
@app.route("/api/bolum/users", methods=["POST"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_create_user():
	"""Bölüm yetkilisi paneli: Kendi bölümü için öğretim üyesi veya öğrenci kullanıcı oluştur."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)

	# Bölüm yetkilisinin bölümü
	cur.execute(
		"SELECT department_id FROM department_officials WHERE user_id=%s",
		(user_id,),
	)
	row = cur.fetchone()
	if not row:
		cur.close()
		conn.close()
		return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403

	department_id = row["department_id"]

	data = request.get_json(silent=True) or {}
	username = (data.get("username") or "").strip()
	password = (data.get("password") or "").strip()
	full_name = (data.get("full_name") or "").strip()
	role = (data.get("role") or "").strip()

	if not username or not password or not full_name or not role:
		cur.close()
		conn.close()
		return jsonify({"message": "Kullanıcı adı, şifre, ad soyad ve rol zorunludur."}), 400

	if role not in ["ogretim_uyesi", "ogrenci"]:
		cur.close()
		conn.close()
		return jsonify({"message": "Bu panelden sadece öğretim üyesi veya öğrenci oluşturabilirsiniz."}), 400

	# Kullanıcı adının benzersiz olduğunu kontrol et
	cur.execute("SELECT id FROM users WHERE username=%s", (username,))
	if cur.fetchone():
		cur.close()
		conn.close()
		return jsonify({"message": "Bu kullanıcı adı zaten kullanılıyor."}), 400

	# Yeni kullanıcıyı ve bağlı kaydı oluştur
	cur_write = conn.cursor()
	try:
		cur_write.execute(
			"INSERT INTO users (username, password, role, full_name) VALUES (%s, %s, %s, %s)",
			(username, password, role, full_name),
		)
		user_new_id = cur_write.lastrowid

		if role == "ogretim_uyesi":
			# Aynı user için instructor var mı? Varsa onu kullan, yoksa oluştur.
			cur_write.execute(
				"SELECT id FROM instructors WHERE user_id=%s ORDER BY id LIMIT 1",
				(user_new_id,),
			)
			row_inst = cur_write.fetchone()
			if row_inst:
				instructor_id = row_inst[0]
			else:
				cur_write.execute(
					"INSERT INTO instructors (user_id, department_id, full_name) VALUES (%s, %s, %s)",
					(user_new_id, department_id, full_name),
				)
				instructor_id = cur_write.lastrowid
				for day_name in TURKISH_WEEKDAYS:
					cur_write.execute(
						"""
						INSERT INTO instructor_availabilities (instructor_id, day_of_week, start_time, end_time)
						VALUES (%s, %s, %s, %s)
						""",
						(instructor_id, day_name, "00:00:00", "23:59:59"),
					)
			# İlişki tablosuna bu bölüm için kayıt ekle
			_ensure_instructor_department_link(conn, instructor_id, department_id)
		elif role == "ogrenci":
			cur_write.execute(
				"INSERT INTO students (user_id, department_id, full_name) VALUES (%s, %s, %s)",
				(user_new_id, department_id, full_name),
			)

		conn.commit()
	finally:
		cur_write.close()
		cur.close()
		conn.close()

	role_names = {"ogretim_uyesi": "Öğretim Üyesi", "ogrenci": "Öğrenci"}
	return jsonify({"message": f"{role_names[role]} başarıyla oluşturuldu."})


@app.route("/api/bolum/users/import", methods=["POST"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_import_users():
	"""Bölüm yetkilisi paneli: Excel'den kullanıcı (öğretim üyesi / öğrenci) içe aktar.

	Beklenen Excel şablonu (ilk satır başlık):
	- username
	- password
	- full_name
	- role ("ogretim_uyesi" veya "ogrenci")
	- course_ids (opsiyonel, sadece öğrenciler için; örn: "8,9" veya "8, 9, 10")

	Her satırda role="ogrenci" ise ve course_ids doluysa, ilgili öğrencinin
	student_courses kayıtları da oluşturulur.
	"""

	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)

	# Bölüm yetkilisinin bölümü
	cur.execute(
		"SELECT department_id FROM department_officials WHERE user_id=%s",
		(user_id,),
	)
	row = cur.fetchone()
	if not row:
		cur.close()
		conn.close()
		return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403

	department_id = row["department_id"]

	upload = request.files.get("file")
	if not upload:
		cur.close()
		conn.close()
		return jsonify({"message": "Dosya bulunamadı."}), 400

	try:
		# Dosyayı belleğe al ve openpyxl ile oku
		file_bytes = upload.read()
		if not file_bytes:
			cur.close()
			conn.close()
			return jsonify({"message": "Boş dosya yüklendi."}), 400

		wb = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
		ws = wb.active
	except Exception as e:
		cur.close()
		conn.close()
		return jsonify({"message": f"Excel dosyası okunamadı: {str(e)}"}), 400

	# Başlık satırını oku
	headers = {}
	first_row = True
	for row_values in ws.iter_rows(values_only=True):
		if first_row:
			for idx, val in enumerate(row_values or []):
				name = str(val or "").strip().lower()
				if name:
					headers[name] = idx
			first_row = False
			break

	required_cols = ["username", "password", "full_name", "role"]
	missing = [c for c in required_cols if c not in headers]
	if missing:
		cur.close()
		conn.close()
		return jsonify({"message": "Excel başlıklarında eksik alanlar var: " + ", ".join(missing)}), 400

	# course_ids için desteklenen başlık isimleri
	course_header = None
	for cname in ["course_ids", "courses", "dersler", "ders_idler"]:
		if cname in headers:
			course_header = cname
			break

	created_count = 0
	updated_enroll_count = 0
	errors = []

	cur_write = conn.cursor()

	# Kalan satırları işle
	row_index = 1
	for row_values in ws.iter_rows(min_row=2, values_only=True):
		row_index += 1
		if not row_values or all(v is None or str(v).strip() == "" for v in row_values):
			continue

		def _get(col_name):
			"""Satırdan istenen kolonun metin değerini güvenli şekilde döndürür."""
			idx = headers.get(col_name)
			if idx is None or idx >= len(row_values):
				return ""
			val = row_values[idx]
			return str(val).strip() if val is not None else ""

		username = _get("username")
		password = _get("password")
		full_name = _get("full_name")
		role = _get("role").lower()
		course_ids_raw = _get(course_header) if course_header else ""

		if not username or not password or not full_name or not role:
			# Zorunlu alanlar eksikse bu satırı atla
			continue

		if role not in ("ogretim_uyesi", "ogrenci"):
			# Geçersiz rol, satırı atla
			continue

		row_created = 0
		row_enroll = 0
		try:
			# Kullanıcı zaten var mı?
			cur.execute("SELECT id, role FROM users WHERE username=%s", (username,))
			user_row = cur.fetchone()

			# Eğer bu username daha önce eklenmişse bu satırı tamamen atla
			if user_row:
				continue
			else:
				# Yeni kullanıcı oluştur
				cur_write.execute(
					"INSERT INTO users (username, password, role, full_name) VALUES (%s, %s, %s, %s)",
					(username, password, role, full_name),
				)
				user_new_id = cur_write.lastrowid
				row_created += 1

			student_id = None
			if role == "ogrenci":
				# Öğrenci kaydı var mı?
				cur.execute(
					"SELECT id FROM students WHERE user_id=%s AND department_id=%s",
					(user_new_id, department_id),
				)
				stu = cur.fetchone()
				if stu:
					student_id = stu["id"]
				else:
					cur_write.execute(
						"INSERT INTO students (user_id, department_id, full_name) VALUES (%s, %s, %s)",
						(user_new_id, department_id, full_name),
					)
					student_id = cur_write.lastrowid

				# Bu satır için ders atamaları
				if course_ids_raw:
					# Önce mevcut ders kayıtlarını sil (yeniden oluşturma mantığı)
					cur_write.execute("DELETE FROM student_courses WHERE student_id=%s", (student_id,))

					for part in course_ids_raw.replace(";", ",").split(","):
						cid_str = part.strip()
						if not cid_str:
							continue
						try:
							cid = int(cid_str)
						except ValueError:
							continue

						# İlgili ders bu bölüme ait mi?
						cur.execute(
							"SELECT id FROM courses WHERE id=%s AND department_id=%s",
							(cid, department_id),
						)
						course_row = cur.fetchone()
						if not course_row:
							continue

						# Aynı kayıt zaten var mı kontrol et (tekrarı engelle)
						cur.execute(
							"SELECT id FROM student_courses WHERE student_id=%s AND course_id=%s",
							(student_id, cid),
						)
						if cur.fetchone():
							continue

						cur_write.execute(
							"INSERT INTO student_courses (student_id, course_id) VALUES (%s, %s)",
							(student_id, cid),
						)
						row_enroll += 1
			elif role == "ogretim_uyesi":
				# Öğretim üyesi kaydı var mı? Yoksa oluştur ve tüm günleri müsait yap
				cur.execute(
					"SELECT id FROM instructors WHERE user_id=%s ORDER BY id LIMIT 1",
					(user_new_id,),
				)
				inst = cur.fetchone()
				if inst:
					instructor_id = inst[0]
				else:
					cur_write.execute(
						"INSERT INTO instructors (user_id, department_id, full_name) VALUES (%s, %s, %s)",
						(user_new_id, department_id, full_name),
					)
					instructor_id = cur_write.lastrowid
					for day_name in TURKISH_WEEKDAYS:
						cur_write.execute(
							"""
							INSERT INTO instructor_availabilities (instructor_id, day_of_week, start_time, end_time)
							VALUES (%s, %s, %s, %s)
							""",
							(instructor_id, day_name, "00:00:00", "23:59:59"),
						)
				# Bu bölüm için ilişki satırını ekle
				_ensure_instructor_department_link(conn, instructor_id, department_id)

			# Satır başarılıysa commit edip sayaçlara ekle
			conn.commit()
			created_count += row_created
			updated_enroll_count += row_enroll

		except Exception as e:  # Satır bazlı hata yakala, devam et
			conn.rollback()
			errors.append(f"Satır {row_index}: {str(e)}")

	# Tüm satırlar işlendi
	cur_write.close()
	cur.close()
	conn.close()

	msg = f"{created_count} kullanıcı oluşturuldu. {updated_enroll_count} ders kaydı güncellendi."
	if errors:
		msg += f" Hatalı satırlar atlandı: {len(errors)}."
	return jsonify({"message": msg, "errors": errors})


@app.route("/api/bolum/users/<int:edit_user_id>", methods=["PUT"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_update_user(edit_user_id):
	"""Bölüm yetkilisi: kendi bölümündeki öğretim üyesi / öğrencinin kullanıcı bilgilerini güncelle."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)

	# Bölüm yetkilisinin bölümü
	cur.execute(
		"SELECT department_id FROM department_officials WHERE user_id=%s",
		(user_id,),
	)
	row = cur.fetchone()
	if not row:
			cur.close()
			conn.close()
			return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403

	department_id = row["department_id"]

	data = request.get_json(silent=True) or {}
	new_username = (data.get("username") or "").strip()
	new_password = (data.get("password") or "").strip()
	new_full_name = (data.get("full_name") or "").strip()
	new_role = (data.get("role") or "").strip()

	if not new_username or not new_full_name or not new_role:
			cur.close()
			conn.close()
			return jsonify({"message": "Kullanıcı adı, ad soyad ve rol zorunludur."}), 400

	if new_role not in ["ogretim_uyesi", "ogrenci"]:
			cur.close()
			conn.close()
			return jsonify({"message": "Geçersiz rol."}), 400

	# Kullanıcının bu bölümde olup olmadığını ve mevcut rolünü kontrol et
	cur.execute(
		"""
		SELECT u.id AS user_id, u.username, u.role,
			   i.id AS instructor_id, i.department_id AS inst_dept,
			   s.id AS student_id, s.department_id AS stu_dept
		FROM users u
		LEFT JOIN instructors i ON i.user_id = u.id
		LEFT JOIN students s ON s.user_id = u.id
		WHERE u.id=%s
		""",
		(edit_user_id,),
	)
	user_row = cur.fetchone()
	if not user_row:
			cur.close()
			conn.close()
			return jsonify({"message": "Kullanıcı bulunamadı."}), 404

	old_role = user_row["role"]
	inst_id = user_row["instructor_id"]
	inst_dept = user_row["inst_dept"]
	stu_id = user_row["student_id"]
	stu_dept = user_row["stu_dept"]

	# Bu kullanıcı bölüm yetkilisinin bölümüne bağlı mı?
	if old_role == "ogretim_uyesi" and (inst_dept != department_id):
			cur.close()
			conn.close()
			return jsonify({"message": "Bu öğretim üyesi bu bölüme ait değil."}), 403
	if old_role == "ogrenci" and (stu_dept != department_id):
			cur.close()
			conn.close()
			return jsonify({"message": "Bu öğrenci bu bölüme ait değil."}), 403

	# Kullanıcı adı benzersiz mi? (kendisi hariç)
	cur.execute("SELECT id FROM users WHERE username=%s AND id<>%s", (new_username, edit_user_id))
	if cur.fetchone():
			cur.close()
			conn.close()
			return jsonify({"message": "Bu kullanıcı adı zaten kullanılıyor."}), 400

	cur_write = conn.cursor()
	try:
			# users tablosunu güncelle (full_name dahil)
			if new_password:
					cur_write.execute(
						"UPDATE users SET username=%s, password=%s, role=%s, full_name=%s WHERE id=%s",
						(new_username, new_password, new_role, new_full_name, edit_user_id),
					)
			else:
					cur_write.execute(
						"UPDATE users SET username=%s, role=%s, full_name=%s WHERE id=%s",
						(new_username, new_role, new_full_name, edit_user_id),
					)

			# Rol değişikliğine göre instructors / students tablolarını güncelle
			if old_role == "ogretim_uyesi" and new_role == "ogretim_uyesi":
					cur_write.execute(
						"UPDATE instructors SET full_name=%s WHERE id=%s AND department_id=%s",
						(new_full_name, inst_id, department_id),
					)
			elif old_role == "ogrenci" and new_role == "ogrenci":
					cur_write.execute(
						"UPDATE students SET full_name=%s WHERE id=%s AND department_id=%s",
						(new_full_name, stu_id, department_id),
					)
			elif old_role == "ogretim_uyesi" and new_role == "ogrenci":
					# Instructors kaydını sil, students'e ekle
					cur_write.execute(
						"DELETE FROM instructors WHERE id=%s AND department_id=%s",
						(inst_id, department_id),
					)
					cur_write.execute(
						"INSERT INTO students (user_id, department_id, full_name) VALUES (%s, %s, %s)",
						(edit_user_id, department_id, new_full_name),
					)
			elif old_role == "ogrenci" and new_role == "ogretim_uyesi":
					# Students kaydını sil, instructors'a ekle
					cur_write.execute(
						"DELETE FROM students WHERE id=%s AND department_id=%s",
						(stu_id, department_id),
					)
					cur_write.execute(
						"INSERT INTO instructors (user_id, department_id, full_name) VALUES (%s, %s, %s)",
						(edit_user_id, department_id, new_full_name),
					)

			conn.commit()
	finally:
			cur_write.close()
			cur.close()
			conn.close()

	return jsonify({"message": "Kullanıcı güncellendi."})


# ----------------------
# JSON API: DERS YÖNETİMİ (BÖLÜM YETKİLİSİ)
# ----------------------


@app.route("/api/bolum/courses", methods=["GET", "POST"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_courses():
	"""Bölüm yetkilisinin kendi bölümündeki dersler."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)

	# Bölüm yetkilisinin bölümü
	cur.execute(
		"SELECT department_id FROM department_officials WHERE user_id=%s",
		(user_id,),
	)
	row = cur.fetchone()
	if not row:
		cur.close()
		conn.close()
		return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403

	department_id = row["department_id"]

	if request.method == "GET":
		# Dersler
		cur.execute(
			"""
			SELECT c.id, c.name, c.student_count, c.exam_duration, c.exam_type,
				   c.exam_exists, c.special_notes, c.assigned_classroom_id,
				   d.name AS department_name,
				   i.full_name AS instructor_name, i.id AS instructor_id,
				   cl.name AS assigned_classroom_name
			FROM courses c
			JOIN departments d ON c.department_id = d.id
			JOIN instructors i ON c.instructor_id = i.id
			LEFT JOIN classrooms cl ON c.assigned_classroom_id = cl.id
			WHERE c.department_id = %s
			ORDER BY c.id DESC
			""",
			(department_id,),
		)
		courses = cur.fetchall()
		
		# Öğretim üyeleri (bu bölümle ilişkili olanlar)
		cur.execute(
			"""
			SELECT DISTINCT i.id, i.full_name, i.user_id
			FROM instructors i
			JOIN instructor_departments idp ON idp.instructor_id = i.id
			WHERE idp.department_id = %s
			ORDER BY i.full_name
			""",
			(department_id,),
		)
		instructors = cur.fetchall()
		
		cur.close()
		conn.close()
		return jsonify({"courses": courses, "instructors": instructors})

	# POST
	data = request.get_json(silent=True) or {}
	name = data.get("name")
	instructor_id = data.get("instructor_id")
	exam_duration = data.get("exam_duration", "60")
	exam_type = data.get("exam_type", "yazili")
	exam_exists = 1 if data.get("exam_exists", True) else 0
	special_notes = data.get("special_notes") or None

	if not name or not instructor_id:
		cur.close()
		conn.close()
		return jsonify({"message": "Ders adı ve öğretim üyesi zorunludur."}), 400

	cur_insert = conn.cursor()
	cur_insert.execute(
		"""
		INSERT INTO courses
		(name, department_id, instructor_id, exam_duration, exam_type, exam_exists, special_notes)
		VALUES (%s, %s, %s, %s, %s, %s, %s)
		""",
		(name, department_id, instructor_id, exam_duration, exam_type, exam_exists, special_notes),
	)
	conn.commit()
	new_id = cur_insert.lastrowid
	cur_insert.close()
	cur.close()
	conn.close()
	return jsonify({"id": new_id, "name": name, "message": "Ders eklendi."}), 201


@app.route("/api/bolum/courses/<int:course_id>/assign-classroom", methods=["POST"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_course_assign_classroom(course_id):
	"""Bölüm yetkilisi: Dersi belirli bir dersliğe ata."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True)

	# Bölüm yetkilisinin bölümü
	cur.execute(
		"SELECT department_id FROM department_officials WHERE user_id=%s",
		(user_id,),
	)
	row = cur.fetchone()
	if not row:
		cur.close()
		conn.close()
		return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403

	department_id = row["department_id"]
	data = request.get_json(silent=True) or {}
	classroom_name = (data.get("classroom_name") or "").strip()

	# Dersin bu bölüme ait olduğunu doğrula
	cur.execute("SELECT id FROM courses WHERE id=%s AND department_id=%s", (course_id, department_id))
	if not cur.fetchone():
		cur.close()
		conn.close()
		return jsonify({"message": "Ders bulunamadı veya yetkiniz yok."}), 404

	if not classroom_name:
		cur.execute("UPDATE courses SET assigned_classroom_id=NULL WHERE id=%s", (course_id,))
	else:
		# Derslik var mı kontrol et, yoksa oluştur (gizli ve yüksek kapasiteli)
		cur.execute("SELECT id FROM classrooms WHERE name=%s", (classroom_name,))
		row_c = cur.fetchone()
		if row_c:
			c_id = row_c["id"]
		else:
			cur.execute("INSERT INTO classrooms (name, capacity, is_available) VALUES (%s, 1000, 0)", (classroom_name,))
			c_id = cur.lastrowid
		cur.execute("UPDATE courses SET assigned_classroom_id=%s WHERE id=%s", (c_id, course_id))
	conn.commit()
	cur.close()
	conn.close()
	return jsonify({"message": "Derslik ataması güncellendi."})



@app.route("/api/bolum/courses/<int:course_id>", methods=["PUT", "DELETE"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_course_detail(course_id):
	"""Ders güncelleme ve silme."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)

	# Bölüm yetkilisinin bölümü
	cur.execute(
		"SELECT department_id FROM department_officials WHERE user_id=%s",
		(user_id,),
	)
	row = cur.fetchone()
	if not row:
		cur.close()
		conn.close()
		return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403

	department_id = row["department_id"]

	if request.method == "DELETE":
		cur_del = conn.cursor()
		cur_del.execute("DELETE FROM courses WHERE id=%s AND department_id=%s", (course_id, department_id))
		conn.commit()
		cur_del.close()
		cur.close()
		conn.close()
		return jsonify({"message": "Ders silindi."})

	# PUT
	data = request.get_json(silent=True) or {}
	name = data.get("name")
	instructor_id = data.get("instructor_id")
	exam_duration = data.get("exam_duration", "60")
	exam_type = data.get("exam_type", "yazili")
	exam_exists = 1 if data.get("exam_exists", True) else 0
	special_notes = data.get("special_notes") or None

	if not name or not instructor_id:
		cur.close()
		conn.close()
		return jsonify({"message": "Ders adı ve öğretim üyesi zorunludur."}), 400

	cur_upd = conn.cursor()
	cur_upd.execute(
		"""
		UPDATE courses
		SET name=%s, instructor_id=%s, exam_duration=%s,
			exam_type=%s, exam_exists=%s, special_notes=%s
		WHERE id=%s AND department_id=%s
		""",
		(name, instructor_id, exam_duration, exam_type, exam_exists, special_notes, course_id, department_id),
	)
	conn.commit()
	cur_upd.close()
	cur.close()
	conn.close()
	return jsonify({"message": "Ders güncellendi."})


@app.route("/api/bolum/instructors", methods=["GET", "POST"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_instructors():
	"""Bölüm yetkilisinin kendi bölümündeki öğretim üyeleri."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)

	# Bölüm yetkilisinin bölümü
	cur.execute(
		"SELECT department_id FROM department_officials WHERE user_id=%s",
		(user_id,),
	)
	row = cur.fetchone()
	if not row:
		cur.close()
		conn.close()
		return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403

	department_id = row["department_id"]

	if request.method == "GET":
			# Mevcut öğretim üyeleri
			cur.execute(
				"""
				SELECT DISTINCT i.id, i.full_name, u.username, i.user_id
				FROM instructors i
				JOIN users u ON i.user_id = u.id
				WHERE i.department_id = %s
				   OR EXISTS (
					   SELECT 1 FROM courses c
					   WHERE c.instructor_id = i.id AND c.department_id = %s
				   )
				ORDER BY i.full_name
				""",
				(department_id, department_id),
			)
			instructors = cur.fetchall()

			# Bölüme ait öğrenciler
			cur.execute(
				"""
				SELECT s.id, s.full_name, u.username, s.user_id
				FROM students s
				JOIN users u ON s.user_id = u.id
				WHERE s.department_id = %s
				ORDER BY s.full_name
				""",
				(department_id,),
			)
			students = cur.fetchall()

			# Henüz atanmamış öğretim üyesi kullanıcıları (eski fonksiyonaliteyi koru)
			cur.execute(
				"""
				SELECT u.id, u.username
				FROM users u
				WHERE u.role = 'ogretim_uyesi'
				AND NOT EXISTS (
					SELECT 1
					FROM instructors i
					WHERE i.user_id = u.id
					  AND i.department_id = %s
				)
				ORDER BY u.username
				""",
				(department_id,),
			)
			available_users = cur.fetchall()
			cur.close()
			conn.close()
			return jsonify({"instructors": instructors, "students": students, "available_users": available_users})

	# POST
	data = request.get_json(silent=True) or {}
	selected_user_id = data.get("user_id")
	full_name = data.get("full_name")

	if not selected_user_id or not full_name:
		cur.close()
		conn.close()
		return jsonify({"message": "Kullanıcı ve ad-soyad zorunludur."}), 400

	# Seçilen kullanıcının gerçekten öğretim üyesi rolüne sahip olduğunu doğrula
	cur.execute("SELECT role FROM users WHERE id=%s", (selected_user_id,))
	user_row = cur.fetchone()
	if not user_row or user_row["role"] != "ogretim_uyesi":
		cur.close()
		conn.close()
		return jsonify({"message": "Seçilen kullanıcı geçerli bir öğretim üyesi değildir."}), 400

	# Bu kullanıcı için zaten instructor kaydı var mı?
	cur.execute(
		"SELECT id FROM instructors WHERE user_id=%s AND department_id=%s",
		(selected_user_id, department_id),
	)
	if cur.fetchone() is not None:
		cur.close()
		conn.close()
		return jsonify({"message": "Bu kullanıcı zaten bir öğretim üyesi olarak tanımlı."}), 400

	cur_insert = conn.cursor()
	cur_insert.execute(
		"INSERT INTO instructors (user_id, department_id, full_name) VALUES (%s, %s, %s)",
		(selected_user_id, department_id, full_name),
	)
	new_id = cur_insert.lastrowid
	# Yeni öğretim üyesi için tüm günleri varsayılan olarak çalışılabilir yap
	for day_name in TURKISH_WEEKDAYS:
		cur_insert.execute(
			"""
			INSERT INTO instructor_availabilities (instructor_id, day_of_week, start_time, end_time)
			VALUES (%s, %s, %s, %s)
			""",
			(new_id, day_name, "00:00:00", "23:59:59"),
		)
	conn.commit()
	cur_insert.close()
	cur.close()
	conn.close()
	return jsonify({"id": new_id, "message": "Öğretim üyesi eklendi."}), 201


@app.route("/api/bolum/users-list", methods=["GET"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_users_list():
	"""Bölüm yetkilisi: öğretim üyeleri, öğrenciler ve ders kayıt bilgilerini getir."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)

	# Bölüm yetkilisinin bölümü
	cur.execute(
		"SELECT department_id FROM department_officials WHERE user_id=%s",
		(user_id,),
	)
	row = cur.fetchone()
	if not row:
		cur.close()
		conn.close()
		return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403

	department_id = row["department_id"]

	# Öğretim üyeleri
	cur.execute(
		"""
		SELECT DISTINCT i.id, i.full_name, u.username, i.user_id
		FROM instructors i
		JOIN users u ON i.user_id = u.id
		JOIN instructor_departments idp ON idp.instructor_id = i.id
		WHERE idp.department_id = %s
		ORDER BY i.full_name
		""",
		(department_id,),
	)
	instructors = cur.fetchall()

	# Tüm Öğretim Üyeleri (sistemdeki herkes) - Ek gözetmen ataması için
	cur.execute("SELECT id, full_name FROM instructors WHERE COALESCE(is_virtual, 0) = 0 ORDER BY full_name")
	all_instructors = cur.fetchall()

	# Öğrenciler
	cur.execute(
		"""
		SELECT s.id, s.full_name, u.username, s.user_id
		FROM students s
		JOIN users u ON s.user_id = u.id
		WHERE s.department_id = %s
		ORDER BY s.full_name
		""",
		(department_id,),
	)
	students = cur.fetchall()

	# Dersler
	cur.execute(
		"""
		SELECT c.id, c.name
		FROM courses c
		WHERE c.department_id = %s AND c.exam_exists = 1
		ORDER BY c.name
		""",
		(department_id,),
	)
	courses = cur.fetchall()

	# Bölümün fakültesini bul
	cur.execute("SELECT faculty_id FROM departments WHERE id=%s", (department_id,))
	row_fac = cur.fetchone()
	faculty_other_courses = []
	if row_fac and row_fac.get("faculty_id") is not None:
		faculty_id = row_fac["faculty_id"]
		# Aynı fakültedeki diğer bölümlerin sınavı olan dersleri getir
		cur.execute(
			"""
			SELECT c.id, c.name, d.name AS department_name
			FROM courses c
			JOIN departments d ON d.id = c.department_id
			WHERE d.faculty_id = %s
			  AND c.department_id <> %s
			  AND c.exam_exists = 1
			ORDER BY d.name, c.name
			""",
			(faculty_id, department_id),
		)
		faculty_other_courses = cur.fetchall()

	# Öğrenci -> ders id listesi haritası
	cur.execute(
		"""
		SELECT sc.student_id, sc.course_id
		FROM student_courses sc
		JOIN students s ON sc.student_id = s.id
		WHERE s.department_id = %s
		""",
		(department_id,),
	)
	rows_sc = cur.fetchall()
	student_course_map = {}
	for r in rows_sc:
		student_course_map.setdefault(r["student_id"], []).append(r["course_id"])

	cur.close()
	conn.close()
	return jsonify({
		"instructors": instructors,
		"all_instructors": all_instructors,
		"students": students,
		"courses": courses,
		"faculty_other_courses": faculty_other_courses,
		"student_course_map": student_course_map
	})


@app.route("/api/bolum/courses/<int:course_id>/enrolled-students", methods=["GET"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_course_enrolled_students(course_id: int):
	"""Bölüm yetkilisi: bir dersin tüm kayıtlı öğrencilerini getir.

	Not: Öğrenciler farklı bölümlerden olabilir. Bu nedenle bu endpoint
	öğrencileri bölüm filtresiyle kısıtlamaz; ancak dersin bölüm yetkilisinin
	kendi bölümüne ait olduğunu doğrular.
	"""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)

	# Bölüm yetkilisinin bölümü
	cur.execute(
		"SELECT department_id FROM department_officials WHERE user_id=%s",
		(user_id,),
	)
	off_row = cur.fetchone()
	if not off_row:
		cur.close()
		conn.close()
		return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403

	department_id = off_row["department_id"]

	# Ders bu bölümün mü?
	cur.execute("SELECT id, department_id FROM courses WHERE id=%s", (course_id,))
	course_row = cur.fetchone()
	if not course_row:
		cur.close()
		conn.close()
		return jsonify({"message": "Ders bulunamadı."}), 404

	if int(course_row.get("department_id") or 0) != int(department_id):
		cur.close()
		conn.close()
		return jsonify({"message": "Bu ders için yetkiniz yok."}), 403

	# Kayıtlı öğrenciler (bölüm filtresi yok)
	cur.execute(
		"""
		SELECT s.id, s.full_name, u.username
		FROM student_courses sc
		JOIN students s ON sc.student_id = s.id
		JOIN users u ON s.user_id = u.id
		WHERE sc.course_id = %s
		ORDER BY s.full_name
		""",
		(course_id,),
	)
	students = cur.fetchall()
	cur.close()
	conn.close()
	return jsonify({"students": students})


@app.route("/api/bolum/student-courses", methods=["GET", "POST"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_student_courses():
	"""Bölüm yetkilisi: öğrencilerin ders kayıtlarını gör/güncelle."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)

	# Bölüm yetkilisinin bölümü
	cur.execute(
		"SELECT department_id FROM department_officials WHERE user_id=%s",
		(user_id,),
	)
	row = cur.fetchone()
	if not row:
			cur.close()
			conn.close()
			return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403

	department_id = row["department_id"]

	if request.method == "GET":
			# İlgili bölümdeki öğrenciler ve dersleri
			cur.execute(
				"""
				SELECT s.id, s.full_name, u.username
				FROM students s
				JOIN users u ON s.user_id = u.id
				WHERE s.department_id = %s
				ORDER BY s.full_name
				""",
				(department_id,),
			)
			students = cur.fetchall()

			cur.execute(
				"""
				SELECT c.id, c.name
				FROM courses c
				WHERE c.department_id = %s AND c.exam_exists = 1
				ORDER BY c.name
				""",
				(department_id,),
			)
			courses = cur.fetchall()

			# Öğrenci -> ders id listesi haritası
			cur.execute(
				"""
				SELECT sc.student_id, sc.course_id
				FROM student_courses sc
				JOIN students s ON sc.student_id = s.id
				WHERE s.department_id = %s
				""",
				(department_id,),
			)
			rows_sc = cur.fetchall()
			student_course_map = {}
			for r in rows_sc:
					student_course_map.setdefault(r["student_id"], []).append(r["course_id"])

			cur.close()
			conn.close()
			return jsonify({
				"students": students,
				"courses": courses,
				"student_course_map": student_course_map,
			})

	# POST: Belirli bir öğrenci için ders kayıtlarını güncelle
	data = request.get_json(silent=True) or {}
	student_id = data.get("student_id")
	new_course_ids = data.get("course_ids") or []

	if not student_id or not isinstance(new_course_ids, list):
			cur.close()
			conn.close()
			return jsonify({"message": "Geçersiz istek."}), 400

	# Bu öğrenci gerçekten bu bölümde mi?
	cur.execute(
		"SELECT id FROM students WHERE id=%s AND department_id=%s",
		(student_id, department_id),
	)
	if not cur.fetchone():
			cur.close()
			conn.close()
			return jsonify({"message": "Bu öğrenci bu bölüme ait değil."}), 403

	cur_write = conn.cursor()
	try:
			# Önce mevcut kayıtları sil
			cur_write.execute("DELETE FROM student_courses WHERE student_id=%s", (student_id,))
			# Sonra yeni seçilen dersler için kayıt ekle
			for cid in new_course_ids:
					cur_write.execute(
						"INSERT INTO student_courses (student_id, course_id) VALUES (%s, %s)",
						(student_id, cid),
					)
			conn.commit()
	except Exception:
			conn.rollback()
			cur_write.close()
			cur.close()
			conn.close()
			return jsonify({"message": "Ders kayıtları güncellenemedi."}), 500

	cur_write.close()
	cur.close()
	conn.close()
	return jsonify({"message": "Ders kayıtları güncellendi."})


@app.route("/api/bolum/instructors/<int:instructor_id>", methods=["PUT", "DELETE"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_instructor_detail(instructor_id):
	"""Bölüm yetkilisi için öğretim üyesi güncelleme / silme."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True)

	# Bölüm yetkilisinin bölümü
	cur.execute(
		"SELECT department_id FROM department_officials WHERE user_id=%s",
		(user_id,),
	)
	row = cur.fetchone()
	if not row:
		cur.close()
		conn.close()
		return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403

	department_id = row["department_id"]

	if request.method == "DELETE":
			# Önce ilgili öğretim üyesinin user_id'sini al
			cur.execute(
				"SELECT user_id FROM instructors WHERE id=%s AND department_id=%s",
				(instructor_id, department_id),
			)
			inst_row = cur.fetchone()
			if not inst_row:
					cur.close()
					conn.close()
					return jsonify({"message": "Öğretim üyesi bulunamadı."}), 404

			user_id_to_delete = inst_row["user_id"]
			# Kullanıcıyı sil; instructors kaydı FK ON DELETE CASCADE ile silinir
			cur.execute("DELETE FROM users WHERE id=%s", (user_id_to_delete,))
			conn.commit()
			cur.close()
			conn.close()
			return jsonify({"message": "Öğretim üyesi ve ilişkili kullanıcı silindi."})

	# PUT: sadece ad-soyad bilgisini güncelle
	data = request.get_json(silent=True) or {}
	full_name = (data.get("full_name") or "").strip()
	if not full_name:
			cur.close()
			conn.close()
			return jsonify({"message": "Ad soyad zorunludur."}), 400

	cur.execute(
		"UPDATE instructors SET full_name=%s WHERE id=%s AND department_id=%s",
		(full_name, instructor_id, department_id),
	)
	conn.commit()
	cur.close()
	conn.close()
	return jsonify({"message": "Öğretim üyesi güncellendi."})


@app.route("/api/bolum/students/<int:student_id>", methods=["PUT", "DELETE"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_student_detail(student_id):
	"""Bölüm yetkilisi için öğrenci güncelleme / silme."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True)

	# Bölüm yetkilisinin bölümü
	cur.execute(
		"SELECT department_id FROM department_officials WHERE user_id=%s",
		(user_id,),
	)
	row = cur.fetchone()
	if not row:
			cur.close()
			conn.close()
			return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403

	department_id = row["department_id"]

	if request.method == "DELETE":
			# Önce ilgili öğrencinin user_id'sini al
			cur.execute(
				"SELECT user_id FROM students WHERE id=%s AND department_id=%s",
				(student_id, department_id),
			)
			stu_row = cur.fetchone()
			if not stu_row:
					cur.close()
					conn.close()
					return jsonify({"message": "Öğrenci bulunamadı."}), 404

			user_id_to_delete = stu_row["user_id"]
			# Kullanıcıyı sil; students kaydı FK ON DELETE CASCADE ile silinir
			cur.execute("DELETE FROM users WHERE id=%s", (user_id_to_delete,))
			conn.commit()
			cur.close()
			conn.close()
			return jsonify({"message": "Öğrenci ve ilişkili kullanıcı silindi."})

	# PUT: sadece ad-soyad bilgisini güncelle
	data = request.get_json(silent=True) or {}
	full_name = (data.get("full_name") or "").strip()
	if not full_name:
			cur.close()
			conn.close()
			return jsonify({"message": "Ad soyad zorunludur."}), 400

	cur.execute(
		"UPDATE students SET full_name=%s WHERE id=%s AND department_id=%s",
		(full_name, student_id, department_id),
	)
	conn.commit()
	cur.close()
	conn.close()
	return jsonify({"message": "Öğrenci güncellendi."})


@app.route("/api/bolum/availabilities", methods=["GET", "POST"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_availabilities():
	"""Öğretim üyesi müsaitlikleri."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)

	# Bölüm yetkilisinin bölümü
	cur.execute(
		"SELECT department_id FROM department_officials WHERE user_id=%s",
		(user_id,),
	)
	row = cur.fetchone()
	if not row:
		cur.close()
		conn.close()
		return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403

	department_id = row["department_id"]

	if request.method == "GET":
		# Instructor ID parametresi
		instructor_id = request.args.get("instructor_id", type=int)

		if instructor_id:
			# Belirli bir öğretim üyesinin müsaitlikleri (department_id bağımsız)
			cur.execute(
				"""
				SELECT ia.id, ia.day_of_week, ia.start_time, ia.end_time
				FROM instructor_availabilities ia
				WHERE ia.instructor_id = %s
				ORDER BY FIELD(day_of_week,'Pazartesi','Salı','Çarşamba','Perşembe','Cuma','Cumartesi','Pazar'), ia.start_time
				""",
				(instructor_id,),
			)
			avails = cur.fetchall()
			from datetime import timedelta
			for a in avails:
				st = a.get("start_time")
				et = a.get("end_time")
				if isinstance(st, timedelta):
					total_seconds = int(st.total_seconds())
					h = total_seconds // 3600
					m = (total_seconds % 3600) // 60
					a["start_time"] = f"{h:02d}:{m:02d}"
				if isinstance(et, timedelta):
					total_seconds = int(et.total_seconds())
					h = total_seconds // 3600
					m = (total_seconds % 3600) // 60
					a["end_time"] = f"{h:02d}:{m:02d}"
			cur.close()
			conn.close()
			return jsonify(avails)
		else:
			# Tüm öğretim üyelerinin müsaitlikleri (sadece kendi bölümündekiler listelenir)
			cur.execute(
				"""
				 SELECT i.id AS instructor_id, i.full_name,
					 ia.id AS avail_id, ia.day_of_week, ia.start_time, ia.end_time
				 FROM instructors i
				 JOIN instructor_departments idp ON idp.instructor_id = i.id
				 LEFT JOIN instructor_availabilities ia ON i.id = ia.instructor_id
				 WHERE idp.department_id = %s
				 ORDER BY i.full_name, FIELD(ia.day_of_week,'Pazartesi','Salı','Çarşamba','Perşembe','Cuma','Cumartesi','Pazar'), ia.start_time
				 """,
				 (department_id,),
			)
			rows = cur.fetchall()
			from datetime import timedelta
			for r in rows:
				st = r.get("start_time")
				et = r.get("end_time")
				if isinstance(st, timedelta):
					total_seconds = int(st.total_seconds())
					h = total_seconds // 3600
					m = (total_seconds % 3600) // 60
					r["start_time"] = f"{h:02d}:{m:02d}"
				if isinstance(et, timedelta):
					total_seconds = int(et.total_seconds())
					h = total_seconds // 3600
					m = (total_seconds % 3600) // 60
					r["end_time"] = f"{h:02d}:{m:02d}"
			cur.close()
			conn.close()
			return jsonify(rows)

	# POST
	data = request.get_json(silent=True) or {}
	instructor_id = data.get("instructor_id")
	day_of_week = data.get("day_of_week")
	start_time = data.get("start_time")
	end_time = data.get("end_time")

	if not instructor_id or not day_of_week or not start_time or not end_time:
		cur.close()
		conn.close()
		return jsonify({"message": "Tüm alanlar zorunludur."}), 400

	# Öğretim üyesinin bu bölümde olup olmadığını kontrol et (yetki için)
	# Not: Bazı kayıtlar eski şemadan (instructors.department_id) gelebilir.
	cur.execute(
		"""
		SELECT 1
		FROM instructors i
		LEFT JOIN instructor_departments idp
			ON idp.instructor_id = i.id AND idp.department_id = %s
		WHERE i.id = %s
			AND (i.department_id = %s OR idp.department_id IS NOT NULL)
		LIMIT 1
		""",
		(department_id, instructor_id, department_id),
	)
	if not cur.fetchone():
		cur.close()
		conn.close()
		return jsonify({"message": "Geçersiz öğretim üyesi."}), 400

	# Aynı hocanın aynı gün için önceki kayıtlarını sil (aynı gün için tek kayıt tutalım)
	cur.execute(
		"DELETE FROM instructor_availabilities WHERE instructor_id=%s AND day_of_week=%s",
		(instructor_id, day_of_week),
	)

	# Günü çalışılabilir olarak işaretlemek için tüm günü kapsayan bir aralık ekle
	cur_insert = conn.cursor()
	cur_insert.execute(
		"""
		INSERT INTO instructor_availabilities (instructor_id, day_of_week, start_time, end_time)
		VALUES (%s, %s, %s, %s)
		""",
		(instructor_id, day_of_week, start_time or "00:00:00", end_time or "23:59:59"),
	)
	conn.commit()
	new_id = cur_insert.lastrowid
	cur_insert.close()
	cur.close()
	conn.close()
	return jsonify({"id": new_id, "message": "Müsaitlik aralığı eklendi."}), 201


@app.route("/api/bolum/availabilities/<int:availability_id>", methods=["DELETE"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_delete_availability(availability_id):
	"""Müsaitlik silme işlemi.

	Bir hoca birden fazla bölümde görevli olsa bile,
	yetkilinin kendi bölümündeki hocayı doğrulamasına olanak tanır.
	"""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)

	try:
		# 1. ADIM: İşlemi yapan kişinin hangi bölümün yetkilisi olduğunu bul
		cur.execute(
			"SELECT department_id FROM department_officials WHERE user_id=%s",
			(user_id,),
		)
		official_row = cur.fetchone()
		if not official_row:
			return jsonify({"message": "Erişim engellendi: Bölüm yetkilisi değilsiniz."}), 403

		current_dept_id = official_row["department_id"]

		# 2. ADIM: Silinmek istenen müsaitliğin hangi öğretim üyesine ait olduğunu bul
		cur.execute(
			"SELECT instructor_id FROM instructor_availabilities WHERE id=%s",
			(availability_id,),
		)
		avail_row = cur.fetchone()
		if not avail_row:
			return jsonify({"message": "Müsaitlik kaydı bulunamadı."}), 404

		instructor_id = avail_row["instructor_id"]

		# 3. ADIM: YETKİ KONTROLÜ
		# Bu öğretim üyesi, işlem yapan yetkilinin bölümünde görevli mi?
		# (multi-department destek: instructor_departments üzerinden kontrol)
		# (geriye dönük destek: instructors.department_id)
		cur.execute(
			"""
			SELECT 1
			FROM instructors i
			LEFT JOIN instructor_departments idp
				ON idp.instructor_id = i.id AND idp.department_id = %s
			WHERE i.id = %s
				AND (i.department_id = %s OR idp.department_id IS NOT NULL)
			LIMIT 1
			""",
			(current_dept_id, instructor_id, current_dept_id),
		)
		if not cur.fetchone():
			return jsonify({
				"message": "Bu hoca sizin bölümünüze kayıtlı değil, işlem yapamazsınız."
			}), 403

		# 4. ADIM: SİLME İŞLEMİ
		cur.execute(
			"DELETE FROM instructor_availabilities WHERE id = %s",
			(availability_id,),
		)
		conn.commit()
		return jsonify({"message": "Müsaitlik kaydı başarıyla silindi."}), 200

	except Exception as e:
		conn.rollback()
		return jsonify({"message": f"Bir hata oluştu: {str(e)}"}), 500

	finally:
		cur.close()
		conn.close()


@app.route("/api/bolum/exams/pending-invigilators", methods=["GET"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_pending_invigilators():
	"""Bölüm yetkilisi için: Gözetmen ataması bekleyen (sanal/placeholder) sınav gözetmenlerini listeler."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)

	try:
		cur.execute("SELECT department_id FROM department_officials WHERE user_id=%s", (user_id,))
		official = cur.fetchone()
		if not official:
			return jsonify({"message": "Erişim engellendi: Bölüm yetkilisi kaydı bulunamadı."}), 403
		department_id = official["department_id"]

		# Placeholder gözetmenler genellikle is_virtual=1 olarak eklenir (örn. Gözetmen1).
		# Bazı kurulumlarda farklı isimler de olabileceği için regex ile de yakalıyoruz.
		cur.execute(
			"""
			SELECT
				ei.exam_id,
				ei.classroom_id,
				cl.name AS classroom_name,
				ei.instructor_id,
				i.full_name AS invigilator_name,
				e.exam_date,
				e.start_time,
				e.end_time,
				c.name AS course_name
			FROM exam_invigilators ei
			JOIN exams e ON e.id = ei.exam_id
			JOIN courses c ON c.id = e.course_id
			JOIN classrooms cl ON cl.id = ei.classroom_id
			JOIN instructors i ON i.id = ei.instructor_id
			WHERE c.department_id = %s
			  AND (
				# 'Bekleyen' sayılması için ismin hâlâ placeholder olması gerekir.
				LOWER(i.full_name) REGEXP '^(gözetmen|gozetmen|invigilator|supervisor)[[:space:]]*[0-9]+$'
				OR (
					COALESCE(i.is_virtual, 0) = 1
					AND LOWER(i.full_name) REGEXP '^(gözetmen|gozetmen|invigilator|supervisor)[[:space:]]*[0-9]+$'
				)
			  )
			ORDER BY e.exam_date ASC, e.start_time ASC, c.name ASC, cl.name ASC
			""",
			(department_id,),
		)
		rows = cur.fetchall() or []
		# MySQL TIME alanları bazı ortamlarda timedelta olarak döner; JSON'a çevir.
		for r in rows:
			try:
				if r.get("exam_date") is not None and hasattr(r.get("exam_date"), "isoformat"):
					r["exam_date"] = r["exam_date"].isoformat()
			except Exception:
				pass
			for k in ("start_time", "end_time"):
				v = r.get(k)
				if v is None:
					continue
				# timedelta -> HH:MM
				if isinstance(v, timedelta):
					total_seconds = int(v.total_seconds())
					hours = (total_seconds // 3600) % 24
					minutes = (total_seconds % 3600) // 60
					r[k] = f"{hours:02d}:{minutes:02d}"
				elif hasattr(v, "strftime"):
					# datetime.time
					r[k] = v.strftime("%H:%M")
				else:
					r[k] = str(v)
		return jsonify({"pending": rows})
	finally:
		cur.close()
		conn.close()


@app.route("/api/bolum/exams/assign-invigilators", methods=["POST"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_assign_invigilators():
	"""Bölüm yetkilisi için: Placeholder/sanal gözetmen isimlerini verilen adla günceller.

	Beklenen payload:
	{
	  "assignments": [
		{"exam_id": 1, "classroom_id": 2, "instructor_id": 10, "full_name": "Ad Soyad"}
	  ]
	}
	"""
	user_id = session.get("user_id")
	data = request.get_json(silent=True) or {}
	assignments = data.get("assignments") or []
	if not isinstance(assignments, list) or len(assignments) == 0:
		return jsonify({"message": "Atama listesi boş."}), 400

	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)

	try:
		cur.execute("SELECT department_id FROM department_officials WHERE user_id=%s", (user_id,))
		official = cur.fetchone()
		if not official:
			return jsonify({"message": "Erişim engellendi: Bölüm yetkilisi kaydı bulunamadı."}), 403
		department_id = official["department_id"]

		updated = 0
		for a in assignments:
			exam_id = a.get("exam_id")
			classroom_id = a.get("classroom_id")
			instructor_id = a.get("instructor_id")
			full_name = (a.get("full_name") or "").strip()
			if not exam_id or not classroom_id or not instructor_id or not full_name:
				return jsonify({"message": "exam_id, classroom_id, instructor_id ve full_name zorunludur."}), 400

			# Bu atama gerçekten bu bölüme ait mi ve mevcut mu?
			cur.execute(
				"""
				SELECT
					1 AS ok,
					COALESCE(i.is_virtual, 0) AS is_virtual,
					i.full_name AS current_name
				FROM exam_invigilators ei
				JOIN exams e ON e.id = ei.exam_id
				JOIN courses c ON c.id = e.course_id
				JOIN instructors i ON i.id = ei.instructor_id
				WHERE ei.exam_id = %s
				  AND ei.classroom_id = %s
				  AND ei.instructor_id = %s
				  AND c.department_id = %s
				LIMIT 1
				""",
				(exam_id, classroom_id, instructor_id, department_id),
			)
			row = cur.fetchone()
			if not row:
				return jsonify({"message": "Atama kaydı bulunamadı veya bu bölüme ait değil."}), 404

			# Yalnızca placeholder/sanal gözetmenleri güncelleyelim.
			looks_like_placeholder = bool(re.match(r"^(gözetmen|gozetmen|invigilator|supervisor)\s*\d+$", str(row.get("current_name") or "").strip().lower()))
			if int(row.get("is_virtual") or 0) != 1 and not looks_like_placeholder:
				return jsonify({"message": "Bu gözetmen placeholder değil; güncellenemez."}), 400

			cur.execute("UPDATE instructors SET full_name=%s WHERE id=%s", (full_name, instructor_id))
			updated += cur.rowcount

		conn.commit()
		return jsonify({"message": "Gözetmen atamaları güncellendi.", "updated": updated})
	except Exception as e:
		conn.rollback()
		return jsonify({"message": f"Bir hata oluştu: {str(e)}"}), 500
	finally:
		cur.close()
		conn.close()


# ----------------------
# JSON API: EK GÖZETMEN TALEBİ (Öğretim Üyesi)
# ----------------------


@app.route("/api/instructor/exams/<int:exam_id>/additional-invigilator-requests", methods=["POST"])
@login_required(roles=["ogretim_uyesi"])
def api_instructor_create_additional_invigilator_request(exam_id: int):
	"""Öğretim üyesi için: Bir sınavın belirli dersliği için ek gözetmen talebi oluşturur."""
	user_id = session.get("user_id")
	data = request.get_json(silent=True) or {}
	classroom_id = data.get("classroom_id")
	try:
		classroom_id = int(classroom_id)
	except Exception:
		classroom_id = None
	if not classroom_id:
		return jsonify({"message": "classroom_id zorunludur."}), 400

	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)
	try:
		cur.execute("SELECT id FROM instructors WHERE user_id=%s", (user_id,))
		inst = cur.fetchone()
		if not inst:
			return jsonify({"message": "Öğretim üyesi kaydı bulunamadı."}), 403
		instructor_id = inst["id"]

		cur.execute(
			"""
			SELECT e.id AS exam_id,
				   c.instructor_id AS course_instructor_id,
				   c.department_id
			FROM exams e
			JOIN courses c ON c.id = e.course_id
			WHERE e.id = %s
			""",
			(exam_id,),
		)
		exam_row = cur.fetchone()
		if not exam_row:
			return jsonify({"message": "Sınav bulunamadı."}), 404
		if int(exam_row.get("course_instructor_id") or 0) != int(instructor_id):
			return jsonify({"message": "Bu dersin öğretim üyesi olmadığınız için talep oluşturamazsınız."}), 403
		department_id = int(exam_row.get("department_id"))

		cur.execute(
			"SELECT 1 FROM exam_classrooms WHERE exam_id=%s AND classroom_id=%s LIMIT 1",
			(exam_id, classroom_id),
		)
		if not cur.fetchone():
			return jsonify({"message": "Bu derslik bu sınava ait değil."}), 400

		cur.execute(
			"""
			SELECT id FROM additional_invigilator_requests
			WHERE exam_id=%s AND classroom_id=%s AND status='pending'
			LIMIT 1
			""",
			(exam_id, classroom_id),
		)
		if cur.fetchone():
			return jsonify({"message": "Bu derslik için zaten bekleyen bir ek gözetmen talebi var."}), 409

		cur.execute(
			"""
			INSERT INTO additional_invigilator_requests
				(exam_id, classroom_id, requested_by_instructor_id, department_id, status)
			VALUES (%s,%s,%s,%s,'pending')
			""",
			(exam_id, classroom_id, instructor_id, department_id),
		)
		conn.commit()
		return jsonify({"message": "Ek gözetmen talebi bölüm yetkilisine iletildi."}), 201
	except Exception as e:
		conn.rollback()
		return jsonify({"message": f"Bir hata oluştu: {str(e)}"}), 500
	finally:
		cur.close()
		conn.close()


# ----------------------
# JSON API: EK GÖZETMEN TALEPLERİ (Bölüm Yetkilisi)
# ----------------------


@app.route("/api/bolum/additional-invigilator-requests", methods=["GET"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_list_additional_invigilator_requests():
	"""Bölüm yetkilisi için: Bekleyen ek gözetmen taleplerini listeler."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)
	try:
		cur.execute("SELECT department_id FROM department_officials WHERE user_id=%s", (user_id,))
		official = cur.fetchone()
		if not official:
			return jsonify({"message": "Erişim engellendi: Bölüm yetkilisi kaydı bulunamadı."}), 403
		department_id = int(official["department_id"])

		cur.execute(
			"""
			SELECT
				r.id,
				r.exam_id,
				r.classroom_id,
				cl.name AS classroom_name,
				e.exam_date,
				e.start_time,
				e.end_time,
				c.name AS course_name,
				req_i.full_name AS requested_by_name,
				r.created_at,
				GROUP_CONCAT(DISTINCT inv_i.full_name SEPARATOR ', ') AS current_invigilators
			FROM additional_invigilator_requests r
			JOIN exams e ON e.id = r.exam_id
			JOIN courses c ON c.id = e.course_id
			JOIN classrooms cl ON cl.id = r.classroom_id
			JOIN instructors req_i ON req_i.id = r.requested_by_instructor_id
			LEFT JOIN exam_invigilators ei
				ON ei.exam_id = r.exam_id AND (ei.classroom_id = r.classroom_id OR ei.classroom_id IS NULL)
			LEFT JOIN instructors inv_i ON inv_i.id = ei.instructor_id
			WHERE r.department_id = %s AND r.status = 'pending'
			GROUP BY r.id, r.exam_id, r.classroom_id, cl.name, e.exam_date, e.start_time, e.end_time, c.name, req_i.full_name, r.created_at
			ORDER BY r.created_at DESC
			""",
			(department_id,),
		)
		rows = cur.fetchall() or []
		from datetime import datetime as _dt_type, date as _date_type, time as _time_type
		for r in rows:
			d = r.get("exam_date")
			if isinstance(d, (_date_type, _dt_type)):
				r["exam_date"] = d.isoformat()
			for k in ("start_time", "end_time"):
				v = r.get(k)
				if isinstance(v, _time_type):
					r[k] = v.strftime("%H:%M")
				elif isinstance(v, timedelta):
					seconds = int(v.total_seconds())
					hours, rem = divmod(seconds, 3600)
					minutes, _ = divmod(rem, 60)
					r[k] = f"{hours:02d}:{minutes:02d}"
			inv = r.get("current_invigilators") or ""
			r["current_invigilators"] = [x.strip() for x in inv.split(",") if x.strip()] if inv else []
		return jsonify({"requests": rows})
	finally:
		cur.close()
		conn.close()


def _bolum_get_official_department_id(cur, user_id: int):
	cur.execute("SELECT department_id FROM department_officials WHERE user_id=%s", (user_id,))
	official = cur.fetchone()
	if not official:
		return None
	return int(official.get("department_id"))


@app.route("/api/bolum/additional-invigilator-requests/<int:request_id>/assign", methods=["POST"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_assign_additional_invigilator_request(request_id: int):
	"""Bölüm yetkilisi için: Ek gözetmen talebini onaylayıp gözetmen atar."""
	user_id = session.get("user_id")
	data = request.get_json(silent=True) or {}
	instructor_id = data.get("instructor_id")
	virtual_full_name = (data.get("virtual_full_name") or "").strip()

	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)
	try:
		department_id = _bolum_get_official_department_id(cur, user_id)
		if not department_id:
			return jsonify({"message": "Erişim engellendi: Bölüm yetkilisi kaydı bulunamadı."}), 403

		cur.execute(
			"""
			SELECT r.id, r.exam_id, r.classroom_id, r.status,
				   e.exam_date, e.start_time, e.end_time
			FROM additional_invigilator_requests r
			JOIN exams e ON e.id = r.exam_id
			WHERE r.id=%s AND r.department_id=%s
			LIMIT 1
			""",
			(request_id, department_id),
		)
		r = cur.fetchone()
		if not r:
			return jsonify({"message": "Talep bulunamadı."}), 404
		if r.get("status") != "pending":
			return jsonify({"message": "Bu talep artık beklemede değil."}), 409

		exam_id = int(r["exam_id"])
		classroom_id = int(r["classroom_id"])
		exam_date = r.get("exam_date")
		start_time = r.get("start_time")
		end_time = r.get("end_time")

		if virtual_full_name:
			cur.execute(
				"INSERT INTO instructors (user_id, department_id, full_name, is_virtual) VALUES (NULL, %s, %s, 1)",
				(department_id, virtual_full_name),
			)
			instructor_id = cur.lastrowid
			try:
				cur.execute(
					"INSERT IGNORE INTO instructor_departments (instructor_id, department_id) VALUES (%s,%s)",
					(instructor_id, department_id),
				)
			except Exception:
				pass
		else:
			try:
				instructor_id = int(instructor_id)
			except Exception:
				instructor_id = None
			if not instructor_id:
				return jsonify({"message": "instructor_id veya virtual_full_name zorunludur."}), 400

			cur.execute("SELECT id FROM instructors WHERE id=%s", (instructor_id,))

			if not cur.fetchone():
				return jsonify({"message": "Öğretim üyesi bulunamadı."}), 404

		cur.execute(
			"""
			SELECT 1
			FROM exam_invigilators ei
			JOIN exams e2 ON e2.id = ei.exam_id
			WHERE ei.instructor_id = %s
			  AND e2.exam_date = %s
			  AND NOT (e2.end_time <= %s OR e2.start_time >= %s)
			LIMIT 1
			""",
			(instructor_id, exam_date, start_time, end_time),
		)
		if cur.fetchone():
			return jsonify({"message": "Seçilen öğretim üyesinin bu saat aralığında başka bir gözetmenliği var."}), 409

		cur.execute(
			"SELECT 1 FROM exam_invigilators WHERE exam_id=%s AND classroom_id=%s AND instructor_id=%s LIMIT 1",
			(exam_id, classroom_id, instructor_id),
		)
		if not cur.fetchone():
			cur.execute(
				"INSERT INTO exam_invigilators (exam_id, instructor_id, classroom_id) VALUES (%s,%s,%s)",
				(exam_id, instructor_id, classroom_id),
			)

		cur.execute(
			"""
			UPDATE additional_invigilator_requests
			SET status='assigned', assigned_instructor_id=%s, resolved_at=NOW()
			WHERE id=%s
			""",
			(instructor_id, request_id),
		)
		conn.commit()
		return jsonify({"message": "Ek gözetmen talebi onaylandı ve gözetmen atandı."})
	except Exception as e:
		conn.rollback()
		return jsonify({"message": f"Bir hata oluştu: {str(e)}"}), 500
	finally:
		cur.close()
		conn.close()


@app.route("/api/bolum/additional-invigilator-requests/<int:request_id>/reject", methods=["POST"])
@login_required(roles=["bolum_yetkilisi"])
def api_bolum_reject_additional_invigilator_request(request_id: int):
	"""Bölüm yetkilisi için: Ek gözetmen talebini reddeder."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True, buffered=True)
	try:
		department_id = _bolum_get_official_department_id(cur, user_id)
		if not department_id:
			return jsonify({"message": "Erişim engellendi: Bölüm yetkilisi kaydı bulunamadı."}), 403
		cur.execute(
			"""
			UPDATE additional_invigilator_requests
			SET status='rejected', resolved_at=NOW()
			WHERE id=%s AND department_id=%s AND status='pending'
			""",
			(request_id, department_id),
		)
		if cur.rowcount == 0:
			return jsonify({"message": "Talep bulunamadı veya artık beklemede değil."}), 404
		conn.commit()
		return jsonify({"message": "Talep reddedildi."})
	except Exception as e:
		conn.rollback()
		return jsonify({"message": f"Bir hata oluştu: {str(e)}"}), 500
	finally:
		cur.close()
		conn.close()


# ----------------------
# JSON API: SINAV PROGRAMI GÖRÜNTÜLEME
# ----------------------


@app.route("/api/exams/schedule", methods=["GET"])
@login_required(roles=["admin", "bolum_yetkilisi"])
def api_exam_schedule():
	"""Sınav programı JSON olarak."""
	role = session.get("role")
	user_id = session.get("user_id")
	faculty_id = request.args.get("faculty_id", type=int)
	department_id = request.args.get("department_id", type=int)

	conn = get_connection()
	cur = conn.cursor(dictionary=True)

	dept_info = None
	if role == "bolum_yetkilisi":
		# Bölüm yetkilisi ise, department_officials tablosundan kendi bölümünü bul
		cur.execute(
			"""
			SELECT d.id AS department_id, f.id AS faculty_id
			FROM department_officials dof
			JOIN departments d ON dof.department_id = d.id
			JOIN faculties f ON d.faculty_id = f.id
			WHERE dof.user_id = %s
			""",
			(user_id,),
		)
		dept_info = cur.fetchone()
		if not dept_info:
			cur.close()
			conn.close()
			return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403
		# Bölüm yetkilisi sadece kendi bölümündeki sınavları görebilsin
		department_id = dept_info["department_id"]
		if not faculty_id:
			faculty_id = dept_info["faculty_id"]

	query = """
	SELECT e.id, e.exam_date, e.start_time, e.end_time, e.exam_type,
		   c.name AS course_name,
		   GROUP_CONCAT(DISTINCT COALESCE(i2.full_name, i.full_name) SEPARATOR ', ') AS instructor_name,
		   d.id AS department_id,
		   d.name AS department_name,
		   f.id AS faculty_id,
		   f.name AS faculty_name,
		   GROUP_CONCAT(DISTINCT cl.name SEPARATOR ', ') AS classroom_names
	FROM exams e
	JOIN courses c ON e.course_id = c.id
	JOIN instructors i ON c.instructor_id = i.id
	JOIN departments d ON c.department_id = d.id
	JOIN faculties f ON d.faculty_id = f.id
	LEFT JOIN exam_classrooms ec ON e.id = ec.exam_id
	LEFT JOIN classrooms cl ON ec.classroom_id = cl.id
	LEFT JOIN exam_invigilators ei ON e.id = ei.exam_id
	LEFT JOIN instructors i2 ON ei.instructor_id = i2.id
	"""

	conditions = []
	params = []
	if faculty_id:
		conditions.append("f.id = %s")
		params.append(faculty_id)
	if department_id:
		conditions.append("d.id = %s")
		params.append(department_id)

	if conditions:
		query += " WHERE " + " AND ".join(conditions)

	query += (
		" GROUP BY e.id, e.exam_date, e.start_time, e.end_time, e.exam_type, "
		"c.name, d.id, d.name, f.id, f.name "
		"ORDER BY e.exam_date, e.start_time, f.name, d.name"
	)

	cur.execute(query, params)
	exams = cur.fetchall()

	# MySQL connector TIME alanlarını timedelta olarak, DATE alanlarını date olarak döndürür;
	# bunları JSON'a uygun stringlere dönüştürelim.
	from datetime import datetime as _dt_type, date as _date_type, time as _time_type, timedelta as _td_type
	for e in exams:
		d = e.get("exam_date")
		if isinstance(d, (_date_type, _dt_type)):
			e["exam_date"] = d.isoformat()
		for key in ("start_time", "end_time"):
			v = e.get(key)
			if isinstance(v, _time_type):
				e[key] = v.strftime("%H:%M")
			elif isinstance(v, _td_type):
				seconds = int(v.total_seconds())
				hours, rem = divmod(seconds, 3600)
				minutes, _ = divmod(rem, 60)
				e[key] = f"{hours:02d}:{minutes:02d}"

	# Fakülte ve bölüm listeleri (filtre için)
	if role == "bolum_yetkilisi" and dept_info:
		# Bölüm yetkilisi sadece kendi fakülte ve bölümünü filtrede görsün
		cur.execute("SELECT id, name FROM faculties WHERE id = %s ORDER BY name", (dept_info["faculty_id"],))
		faculties = cur.fetchall()
		cur.execute(
			"""
			SELECT d.id, d.name, f.name AS faculty_name
			FROM departments d
			JOIN faculties f ON d.faculty_id = f.id
			WHERE d.id = %s
			ORDER BY f.name, d.name
			""",
			(dept_info["department_id"],),
		)
		departments = cur.fetchall()
	else:
		cur.execute("SELECT id, name FROM faculties ORDER BY name")
		faculties = cur.fetchall()
		cur.execute(
			"""
			SELECT d.id, d.name, f.name AS faculty_name
			FROM departments d
			JOIN faculties f ON d.faculty_id = f.id
			ORDER BY f.name, d.name
			"""
		)
		departments = cur.fetchall()

	cur.close()
	conn.close()
	return jsonify({"exams": exams, "faculties": faculties, "departments": departments})


@app.route("/api/exams/<int:exam_id>/detail", methods=["GET"])
@login_required(roles=["admin", "bolum_yetkilisi", "ogretim_uyesi"])
def api_exam_detail(exam_id: int):
	"""Tek bir sınavın detay bilgilerini (ders, saat, sınıf, gözetmenler, öğrenciler) döner."""
	role = session.get("role")
	user_id = session.get("user_id")

	conn = get_connection()
	cur = conn.cursor(dictionary=True)

	# Temel sınav bilgisi
	cur.execute(
		"""
		SELECT e.id,
			   e.exam_date,
			   e.start_time,
			   e.end_time,
			   e.exam_type,
			   c.id AS course_id,
			   c.instructor_id AS course_instructor_id,
			   c.name AS course_name,
			   c.exam_duration,
			   d.id AS department_id,
			   d.name AS department_name,
			   f.id AS faculty_id,
			   f.name AS faculty_name
		FROM exams e
		JOIN courses c ON e.course_id = c.id
		JOIN departments d ON c.department_id = d.id
		JOIN faculties f ON d.faculty_id = f.id
		WHERE e.id = %s
		""",
		(exam_id,),
	)
	exam = cur.fetchone()
	if not exam:
		cur.close()
		conn.close()
		return jsonify({"message": "Sınav bulunamadı."}), 404

	# Yetki kontrolleri
	if role == "bolum_yetkilisi":
		# Bölüm yetkilisinin bir kayıtla ilişkili olduğunu kontrol et
		# (Panelde gördüğü tüm sınavların detayını görebilmesi bekleniyor.)
		cur.execute(
			"SELECT department_id FROM department_officials WHERE user_id=%s",
			(user_id,),
		)
		info = cur.fetchone()
		if not info:
			cur.close()
			conn.close()
			return jsonify({"message": "Bölüm yetkilisi kaydı bulunamadı."}), 403
	elif role == "ogretim_uyesi":
		# Öğretim üyesi ise, sadece dersi kendisine ait olan
		# veya gözetmen olarak atandığı sınavların detayını görebilsin
		cur.execute(
			"SELECT id FROM instructors WHERE user_id=%s",
			(user_id,),
		)
		inst = cur.fetchone()
		if not inst:
			cur.close()
			conn.close()
			return jsonify({"message": "Öğretim üyesi kaydı bulunamadı."}), 403
		instructor_id = inst.get("id")
		allowed = False
		if exam.get("course_instructor_id") == instructor_id:
			allowed = True
		else:
			cur.execute(
				"SELECT 1 FROM exam_invigilators WHERE exam_id=%s AND instructor_id=%s LIMIT 1",
				(exam_id, instructor_id),
			)
			if cur.fetchone():
				allowed = True
		if not allowed:
			cur.close()
			conn.close()
			return jsonify({"message": "Bu sınav için yetkiniz yok."}), 403

	# İzin kontrolünde kullanılan alanları dışarıya döndürmeye gerek yok
	exam.pop("course_instructor_id", None)

	# Tarih/saat alanlarını JSON stringe çevir
	from datetime import datetime as _dt_type, date as _date_type, time as _time_type, timedelta as _td_type
	d = exam.get("exam_date")
	if isinstance(d, (_date_type, _dt_type)):
		exam["exam_date"] = d.isoformat()
	for key in ("start_time", "end_time"):
		v = exam.get(key)
		if isinstance(v, _time_type):
			exam[key] = v.strftime("%H:%M")
		elif isinstance(v, _td_type):
			seconds = int(v.total_seconds())
			hours, rem = divmod(seconds, 3600)
			minutes, _ = divmod(rem, 60)
			exam[key] = f"{hours:02d}:{minutes:02d}"

	# Derslikler ve her derslik için gözetmenler
	cur.execute(
		"""
		SELECT ec.classroom_id,
			   cl.name AS classroom_name,
			   GROUP_CONCAT(DISTINCT i.full_name SEPARATOR ', ') AS invigilators
		FROM exam_classrooms ec
		JOIN classrooms cl ON ec.classroom_id = cl.id
		LEFT JOIN exam_invigilators ei
			   ON ei.exam_id = ec.exam_id
			  AND (ei.classroom_id = ec.classroom_id OR ei.classroom_id IS NULL)
		LEFT JOIN instructors i ON ei.instructor_id = i.id
		WHERE ec.exam_id = %s
		GROUP BY ec.classroom_id, cl.name
		ORDER BY cl.name
		""",
		(exam_id,),
	)
	rooms = cur.fetchall()
	room_map = {}
	for r in rooms:
		invigilators = []
		if r.get("invigilators"):
			invigilators = [name.strip() for name in r["invigilators"].split(",") if name.strip()]
		room_map[r["classroom_id"]] = {
			"classroom_id": r["classroom_id"],
			"classroom_name": r["classroom_name"],
			"invigilators": invigilators,
			"students": [],
		}

	# Öğrenciler (öğrenci–derslik eşlemesi üzerinden)
	cur.execute(
		"""
		SELECT esc.classroom_id,
			   s.id AS student_id,
			   s.full_name
		FROM exam_student_classrooms esc
		JOIN students s ON esc.student_id = s.id
		WHERE esc.exam_id = %s
		ORDER BY esc.classroom_id, s.full_name
		""",
		(exam_id,),
	)
	student_rows = cur.fetchall()
	for row in student_rows:
		cm = room_map.get(row["classroom_id"])
		if not cm:
			continue
		cm["students"].append({
			"student_id": row["student_id"],
			"full_name": row["full_name"],
		})

	cur.close()
	conn.close()
	return jsonify({"exam": exam, "classrooms": list(room_map.values())})


# ----------------------
# JSON API: ADMIN PLANLAMA TETİKLEME
# ----------------------


@app.route("/api/admin/schedule", methods=["POST"])
@login_required(roles=["admin"])
def api_admin_schedule():
	"""Otomatik sınav planlama JSON API.

	Beklenen gövde:
	{
		"start_date": "YYYY-MM-DD",
		"end_date": "YYYY-MM-DD",
		"exam_type": "donem_sonu" | "ara_sinav"
	}
	"""
	data = request.get_json(silent=True) or {}
	start_date_str = data.get("start_date")
	end_date_str = data.get("end_date")
	exam_type = data.get("exam_type") or "donem_sonu"
	debug = bool(data.get("debug"))
	dry_run = bool(data.get("dry_run"))

	if not start_date_str or not end_date_str:
			return jsonify({"message": "Başlangıç ve bitiş tarihleri zorunludur."}), 400

	try:
			start_date = datetime.strptime(start_date_str, "%Y-%m-%d").date()
			end_date = datetime.strptime(end_date_str, "%Y-%m-%d").date()
	except ValueError:
			return jsonify({"message": "Tarih formatı geçersiz."}), 400

	if end_date < start_date:
			return jsonify({"message": "Bitiş tarihi başlangıç tarihinden önce olamaz."}), 400

	if exam_type not in ("donem_sonu", "ara_sinav"):
			return jsonify({"message": "Geçersiz sınav tipi."}), 400

	if not dry_run:
		# Önce mevcut sınav programını temizle ki kapasite / yapı değişiklikleri tam olarak yansısın
		conn = get_connection()
		cur = conn.cursor()
		try:
			# Önce ilişki tablolarını, sonra sınavları sil
			cur.execute("DELETE FROM exam_student_classrooms")
			cur.execute("DELETE FROM exam_invigilators")
			cur.execute("DELETE FROM exam_classrooms")
			cur.execute("DELETE FROM exams")
			# Sanal gözetmenleri temizle (ders vermeyenler)
			cur.execute("DELETE i FROM instructors i LEFT JOIN courses c ON i.id = c.instructor_id WHERE i.is_virtual = 1 AND c.id IS NULL")
			conn.commit()
		finally:
			cur.close()
			conn.close()

	# Güncel verilerle sınavları yeniden planla (her zaman bölüm başına günlük limitler aktif)
	result = schedule_exams(start_date, end_date, exam_kind=exam_type, debug=debug, dry_run=dry_run)
	# Eğer bazı dersler yerleşemediyse, JSON cevabına daha açıklayıcı uyarı ekle
	if result.get("unscheduled"):
		# UI tarafında "ders" sayısını göstermek için mümkünse ders bazlı say.
		course_ids = set()
		for g in (result.get("unscheduled_details") or []):
			for iss in (g.get("issues") or []):
				cid = iss.get("course_id")
				if cid is not None:
					course_ids.add(cid)
		unscheduled_course_count = len(course_ids) or sum(len(g.get("courses") or []) for g in (result.get("unscheduled_details") or []))
		if not unscheduled_course_count:
			unscheduled_course_count = len(result.get("unscheduled") or [])
		result["warning"] = (
			f"Bazı dersler sınav programına eklenemedi ({unscheduled_course_count} ders). "
			"Detaylı sebepler aşağıda listelendi."
		)
	return jsonify(result)


@app.route("/api/admin/schedule/diagnose", methods=["GET"])
@login_required(roles=["admin"])
def api_admin_schedule_diagnose():
		"""Veritabanını değiştirmeden sınav planlama için hata ayıklama (teşhis) çıktısı döndürür.

		Sorgu parametreleri:
		- start_date=YYYY-MM-DD
		- end_date=YYYY-MM-DD
		- exam_type=donem_sonu|ara_sinav (opsiyonel)
		"""
		start_date_str = request.args.get("start_date")
		end_date_str = request.args.get("end_date")
		exam_type = request.args.get("exam_type") or "donem_sonu"
		if not start_date_str or not end_date_str:
			return jsonify({"message": "start_date ve end_date zorunludur."}), 400
		try:
			start_date = datetime.strptime(start_date_str, "%Y-%m-%d").date()
			end_date = datetime.strptime(end_date_str, "%Y-%m-%d").date()
		except ValueError:
			return jsonify({"message": "Tarih formatı geçersiz."}), 400
		if end_date < start_date:
			return jsonify({"message": "Bitiş tarihi başlangıç tarihinden önce olamaz."}), 400
		if exam_type not in ("donem_sonu", "ara_sinav"):
			return jsonify({"message": "Geçersiz sınav tipi."}), 400
		result = schedule_exams(start_date, end_date, exam_kind=exam_type, debug=True, dry_run=True)
		# Hata ayıklama çıktısını her zaman döndür
		return jsonify({"debug": result.get("debug"), "unscheduled": result.get("unscheduled"), "scheduled": result.get("scheduled")})


# ----------------------
# JSON API: ÖĞRETİM ÜYESİ VE ÖĞRENCİ BİLGİLERİ
# ----------------------


@app.route("/api/instructor/info", methods=["GET"])
@login_required(roles=["ogretim_uyesi"])
def api_instructor_info():
	"""Öğretim üyesinin kendi bilgileri ve dersleri."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True)

	# Öğretim üyesi bilgisi
	cur.execute(
		"""
		SELECT i.id, i.full_name, d.name AS department_name
		FROM instructors i
		JOIN departments d ON i.department_id = d.id
		WHERE i.user_id = %s
		""",
		(user_id,),
	)
	instructor = cur.fetchone()
	if not instructor:
		cur.close()
		conn.close()
		return jsonify({"message": "Öğretim üyesi kaydı bulunamadı."}), 404

	instructor_id = instructor["id"]

	# Verdiği dersler (ilgili sınav varsa exam_id ile birlikte)
	cur.execute(
		"""
		SELECT c.id,
			   c.name,
			   c.student_count,
			   c.exam_duration,
			   c.exam_type,
			   c.exam_exists,
			   d.name AS department_name,
			   e.id AS exam_id
		FROM courses c
		JOIN departments d ON c.department_id = d.id
		LEFT JOIN exams e ON e.course_id = c.id
		WHERE c.instructor_id = %s
		ORDER BY c.name
		""",
		(instructor_id,),
	)
	courses = cur.fetchall()

	# Sınav programı: öğretim üyesinin gözetmen olduğu sınavlar ve atanmış dersliği
	cur.execute(
		"""
		SELECT e.id,
			   e.exam_date,
			   e.start_time,
			   e.end_time,
			   e.exam_type,
			   e.course_id AS course_id,
			   c.name AS course_name,
			   c.exam_duration,
			   cl.name AS classroom_names,
			   cl.near_info AS classroom_location
		FROM exam_invigilators ei
		JOIN exams e ON ei.exam_id = e.id
		JOIN courses c ON e.course_id = c.id
		LEFT JOIN classrooms cl ON ei.classroom_id = cl.id
		WHERE ei.instructor_id = %s
		ORDER BY e.exam_date, e.start_time
		""",
		(instructor_id,),
	)
	exams = cur.fetchall()

	# Tarih/saat alanlarını JSON string formatına çevir
	from datetime import datetime as _dt_type, date as _date_type, time as _time_type, timedelta as _td_type
	for e in exams:
		d = e.get("exam_date")
		if isinstance(d, (_date_type, _dt_type)):
			e["exam_date"] = d.isoformat()
		for key in ("start_time", "end_time"):
			v = e.get(key)
			if isinstance(v, _time_type):
				e[key] = v.strftime("%H:%M")
			elif isinstance(v, _td_type):
				seconds = int(v.total_seconds())
				hours, rem = divmod(seconds, 3600)
				minutes, _ = divmod(rem, 60)
				e[key] = f"{hours:02d}:{minutes:02d}"

	cur.close()
	conn.close()
	return jsonify({"instructor": instructor, "courses": courses, "exams": exams})


@app.route("/api/instructor/schedule/pdf", methods=["GET"])
@login_required(roles=["ogretim_uyesi"])
def api_instructor_schedule_pdf():
	"""Öğretim üyesinin (gözetmenlik) sınav programını PDF olarak üretir (ReportLab)."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True)

	cur.execute(
		"""
		SELECT i.id, i.full_name, d.name AS department_name
		FROM instructors i
		JOIN departments d ON i.department_id = d.id
		WHERE i.user_id = %s
		""",
		(user_id,),
	)
	instructor = cur.fetchone()
	if not instructor:
		cur.close()
		conn.close()
		return jsonify({"message": "Öğretim üyesi kaydı bulunamadı."}), 404

	instructor_id = instructor["id"]

	cur.execute(
		"""
		SELECT e.id,
			   e.exam_date,
			   e.start_time,
			   e.end_time,
			   e.exam_type,
			   e.course_id AS course_id,
			   c.name AS course_name,
			   c.exam_duration,
			   ci.full_name AS course_instructor_name,
			   cl.name AS classroom_name
		FROM exam_invigilators ei
		JOIN exams e ON ei.exam_id = e.id
		JOIN courses c ON e.course_id = c.id
		LEFT JOIN instructors ci ON c.instructor_id = ci.id
		LEFT JOIN classrooms cl ON ei.classroom_id = cl.id
		WHERE ei.instructor_id = %s
		ORDER BY e.exam_date, e.start_time
		""",
		(instructor_id,),
	)
	exams = cur.fetchall()
	cur.close()
	conn.close()

	if not exams:
		return jsonify({"message": "Henüz sınav programı oluşturulmamış."}), 400

	if not _REPORTLAB_AVAILABLE:
		return jsonify({
			"message": "PDF oluşturma kütüphanesi (ReportLab) kurulu değil. Lütfen 'reportlab' paketini kurun.",
		}), 500

	from io import BytesIO
	from datetime import datetime as _dt_type, date as _date_type, time as _time_type, timedelta as _td
	import math

	def _to_minutes(v) -> int | None:
		if v is None:
			return None
		# MySQL connector TIME alanlarını bazen timedelta olarak döndürür
		if isinstance(v, _td):
			try:
				return int(v.total_seconds() // 60)
			except Exception:
				return None
		if isinstance(v, _time_type):
			return v.hour * 60 + v.minute
		s = str(v)
		try:
			parts = s.split(":")
			if len(parts) < 2:
				return None
			h, m = parts[0], parts[1]
			return int(h) * 60 + int(m)
		except Exception:
			return None

	slot_starts = ["09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00"]
	times = [f"{slot_starts[i]}-{slot_starts[i + 1] if i + 1 < len(slot_starts) else '18:00'}" for i in range(len(slot_starts))]
	slot_start_minutes = [_to_minutes(s) for s in slot_starts]
	# slot_start_minutes burada None olmamalı, ama güvenli olmak için filtreleyelim
	slot_start_minutes = [m for m in slot_start_minutes if isinstance(m, int)]

	weekday_defs = [
		("PAZARTESİ", 0),
		("SALI", 1),
		("ÇARŞAMBA", 2),
		("PERŞEMBE", 3),
		("CUMA", 4),
	]

	# Haftalara göre grupla (Pazartesi bazlı)
	weeks_map: dict[str, dict] = {}
	for e in exams:
		ed = e.get("exam_date")
		if isinstance(ed, _dt_type):
			exam_date = ed.date()
		elif isinstance(ed, _date_type):
			exam_date = ed
		else:
			try:
				exam_date = _dt_type.strptime(str(ed)[:10], "%Y-%m-%d").date()
			except Exception:
				continue

		weekday_idx = exam_date.weekday()  # 0=Mon
		if weekday_idx < 0 or weekday_idx > 4:
			continue

		week_monday = exam_date - _td(days=weekday_idx)
		week_key = week_monday.isoformat()
		if week_key not in weeks_map:
			weeks_map[week_key] = {"monday": week_monday, "items": []}
		weeks_map[week_key]["items"].append({"exam": e, "date": exam_date})

	weeks = [weeks_map[k] for k in sorted(weeks_map.keys())]
	if not weeks:
		return jsonify({"message": "Sınav programı bulunamadı."}), 400

	def _format_tr_date(d: _date_type) -> str:
		return d.strftime("%d.%m.%Y")

	def _slot_index_for_start(start_min: int) -> int | None:
		for i, smin in enumerate(slot_start_minutes):
			if smin <= start_min < (smin + 60):
				return i
		return None

	def _span_for_exam(start_min: int, end_min: int, start_slot_idx: int) -> int:
		base = slot_start_minutes[start_slot_idx]
		dur = max(1, end_min - base)
		return int(math.ceil(dur / 60.0))

	weeks_render = []
	for w in weeks:
		monday: _date_type = w["monday"]
		# 5 gün
		days = []
		for day_name, offset in weekday_defs:
			d = monday + _td(days=offset)
			days.append({"name": day_name, "date": _format_tr_date(d)})

		# Bu hafta için hangi saat sütunlarında en az bir sınav var?
		occupied_slots = [False] * len(times)

		# sınavları (weekday_idx, slot_idx) bazlı yerleştir
		lookup: dict[tuple[int, int], dict] = {}
		for item in w["items"]:
			ex = item["exam"]
			ex_date: _date_type = item["date"]
			wd = ex_date.weekday()
			start_min = _to_minutes(ex.get("start_time"))
			end_min = _to_minutes(ex.get("end_time"))
			dur = ex.get("exam_duration")
			if start_min is None:
				continue
			if end_min is None and dur is not None:
				try:
					end_min = start_min + int(dur)
				except Exception:
					end_min = None
			if end_min is None:
				continue

			slot_idx = _slot_index_for_start(start_min)
			if slot_idx is None:
				continue
			span = _span_for_exam(start_min, end_min, slot_idx)
			span = max(1, min(span, len(times) - slot_idx))
			for j in range(span):
				idx = slot_idx + j
				if 0 <= idx < len(occupied_slots):
					occupied_slots[idx] = True

			lookup[(wd, slot_idx)] = {
				"is_exam": True,
				"colspan": span,
				"course_name": ex.get("course_name") or "-",
				"instructor_name": ex.get("course_instructor_name") or "-",
				"classrooms": ex.get("classroom_name") or "-",
			}

		# satır bazlı render listeleri (colspan'lara göre)
		exams_grid = []
		spans = []  # [((c1, r1), (c2, r2))]
		for day_name, offset in weekday_defs:
			wd = offset
			cells = []
			c = 0
			while c < len(times):
				cell = lookup.get((wd, c))
				if cell:
					cells.append(cell)
					# ReportLab tablosu için colspan span bilgisini sakla
					span = int(cell.get("colspan") or 1)
					if span > 1:
						# +1 çünkü ilk sütun gün/tarih
						spans.append(((1 + c, 1 + wd), (1 + c + span - 1, 1 + wd)))
					c += int(cell.get("colspan") or 1)
				else:
					cells.append({"is_exam": False, "colspan": 1, "course_name": "", "instructor_name": "", "classrooms": ""})
					c += 1
			exams_grid.append(cells)

		weeks_render.append({"days": days, "exams": exams_grid, "spans": spans, "occupied_slots": occupied_slots})

	department_name = instructor.get("department_name") or "[BÖLÜM ADI]"
	sinif_label = (instructor.get("full_name") or "").strip() or "ÖĞRETİM ÜYESİ"

	# ReportLab ile PDF oluştur (WeasyPrint/GTK bağımlılığı olmadan)
	buffer = BytesIO()

	# Türkçe karakterler için TTF font kaydı (Windows'ta Arial genelde mevcut)
	from reportlab.pdfbase import pdfmetrics as _rl_pdfmetrics
	from reportlab.pdfbase.ttfonts import TTFont as _rl_TTFont
	font_regular = "Helvetica"
	font_bold = "Helvetica-Bold"
	try:
		windir = os.environ.get("WINDIR") or "C:\\Windows"
		arial_ttf = os.path.join(windir, "Fonts", "arial.ttf")
		arialbd_ttf = os.path.join(windir, "Fonts", "arialbd.ttf")
		if os.path.exists(arial_ttf) and "Arial" not in _rl_pdfmetrics.getRegisteredFontNames():
			_rl_pdfmetrics.registerFont(_rl_TTFont("Arial", arial_ttf))
		if os.path.exists(arialbd_ttf) and "Arial-Bold" not in _rl_pdfmetrics.getRegisteredFontNames():
			_rl_pdfmetrics.registerFont(_rl_TTFont("Arial-Bold", arialbd_ttf))
		if "Arial" in _rl_pdfmetrics.getRegisteredFontNames() and "Arial-Bold" in _rl_pdfmetrics.getRegisteredFontNames():
			font_regular = "Arial"
			font_bold = "Arial-Bold"
	except Exception:
		pass

	doc = _rl_SimpleDocTemplate(
		buffer,
		pagesize=_rl_landscape(_rl_A4),
		leftMargin=_rl_cm,
		rightMargin=_rl_cm,
		topMargin=_rl_cm,
		bottomMargin=_rl_cm,
	)

	styles = _rl_getSampleStyleSheet()
	base = styles["Normal"].clone("base")
	base.fontName = font_regular
	base.fontSize = 9
	base.leading = 11

	story = []

	# Sayfa boyutlarına göre sütun genişlikleri
	page_w, page_h = _rl_landscape(_rl_A4)
	usable_w = page_w - 2 * _rl_cm
	day_col_w = 75
	total_slot_w = max(usable_w - day_col_w, 1)

	def _slot_widths_for_week(occupied: list[bool] | None) -> list[float]:
		n = len(times)
		occ = occupied if isinstance(occupied, list) and len(occupied) == n else [True] * n
		empty_weight = 0.60  # boş sütunlar ~%40 daha dar
		weights = [1.0 if occ[i] else empty_weight for i in range(n)]
		weight_sum = sum(weights) or 1.0
		avg = total_slot_w / max(n, 1)
		min_w = max(20.0, min(45.0, avg * 0.55))
		min_w = min(min_w, avg * 0.9)

		widths = [0.0] * n
		fixed = [False] * n
		remaining_w = float(total_slot_w)
		remaining_weight = float(weight_sum)
		for _ in range(n):
			changed = False
			for i in range(n):
				if fixed[i]:
					continue
				proposed = (remaining_w * weights[i] / remaining_weight) if remaining_weight > 0 else 0.0
				if proposed < min_w:
					widths[i] = float(min_w)
					fixed[i] = True
					remaining_w -= float(min_w)
					remaining_weight -= float(weights[i])
					changed = True
			if not changed:
				break

		for i in range(n):
			if fixed[i]:
				continue
			widths[i] = (remaining_w * weights[i] / remaining_weight) if remaining_weight > 0 else (remaining_w / max(1, n - sum(fixed)))

		diff = float(total_slot_w) - float(sum(widths))
		widths[-1] = float(widths[-1] + diff)
		return widths

	# Başlık canvas'a çizilecek; tabloyu sayfaya sığdırmak için başlığa yer ayır
	header_reserved_h = 54  # point (daha minimalist)
	header_gap_h = 4
	story.append(_rl_Spacer(1, header_reserved_h + header_gap_h))

	# doc.height, frame'in gerçek kullanılabilir yüksekliğidir (marginler düşülmüş)
	usable_h = getattr(doc, "height", page_h - 2 * _rl_cm)
	# ReportLab bazı durumlarda çok küçük taşmalarda bile tabloyu sonraki sayfaya atabilir;
	# bunun olmaması için ufak bir güvenlik payı bırak.
	safety_slack_h = 12
	table_area_h = max(usable_h - (header_reserved_h + header_gap_h) - safety_slack_h, 1)
	head_h = 22
	body_h = max(int((table_area_h - head_h) / 5.0), 1)
	row_heights = [head_h] + [body_h] * 5

	def _exam_paragraph(course: str, instructor_name: str, classrooms: str):
		course_txt = (course or "").strip().upper() or "-"
		inst_txt = (instructor_name or "").strip() or "-"
		room_txt = (classrooms or "").strip() or "-"
		# Ders: 10pt bold, Hoca: 8pt, Derslik: 8pt
		html = (
			f"<font face='{font_bold}' size='10'>{course_txt}</font><br/>"
			f"<font face='{font_regular}' size='8'>{inst_txt}</font><br/>"
			f"<font face='{font_regular}' size='8'>{room_txt}</font>"
		)
		pstyle = base.clone("exam_cell")
		pstyle.alignment = 1
		pstyle.leading = 8
		pstyle.spaceBefore = 0
		pstyle.spaceAfter = 0
		return _rl_Paragraph(html, pstyle)

	def _day_paragraph(day_name: str, date_str: str):
		html = f"<font face='{font_bold}' size='8'>{day_name}</font><br/><font face='{font_bold}' size='8'>{date_str}</font>"
		pstyle = base.clone("day_cell")
		pstyle.alignment = 1
		pstyle.leading = 8
		return _rl_Paragraph(html, pstyle)

	def _time_paragraph(label: str):
		html = f"<font face='{font_bold}' size='8'>{label}</font>"
		pstyle = base.clone("time_cell")
		pstyle.alignment = 1
		pstyle.leading = 8
		return _rl_Paragraph(html, pstyle)

	# Hücre içeriğini verilen genişlik/yükseklik içine sığdır (taşmayı engelle)
	from reportlab.platypus import KeepInFrame as _rl_KeepInFrame

	def _fit_cell(flowable, max_w: float, max_h: float):
		return _rl_KeepInFrame(max_w, max_h, [flowable], mode="shrink", hAlign="CENTER", vAlign="MIDDLE")

	def _draw_header(canvas, _doc):
		canvas.saveState()
		# PDF metadata (bazı görüntüleyiciler sol üstte burayı gösterir)
		try:
			canvas.setTitle(f"{sinif_label} Gözetmenlik Programı")
			canvas.setAuthor(str(department_name))
			canvas.setSubject("Gözetmenlik Programı")
			canvas.setCreator("Sınav Planlama Sistemi")
		except Exception:
			pass
		cx = page_w / 2.0
		y = page_h - _rl_cm - 10
		canvas.setFont(font_bold, 11)
		canvas.drawCentredString(cx, y, "KOCAELİ SAĞLIK VE TEKNOLOJİ ÜNİVERSİTESİ")
		y -= 12
		canvas.drawCentredString(cx, y, "MÜHENDİSLİK VE DOĞA BİLİMLERİ FAKÜLTESİ")
		y -= 12
		canvas.setFont(font_bold, 10)
		canvas.drawCentredString(cx, y, str(department_name))
		y -= 11
		canvas.setFont(font_bold, 9)
		canvas.drawCentredString(cx, y, f"2025-2026 GÜZ DÖNEMİ {sinif_label} GÖZETMENLİK PROGRAMI")
		canvas.restoreState()

	for week_idx, wk in enumerate(weeks_render):
		slot_widths = _slot_widths_for_week(wk.get("occupied_slots"))
		col_widths = [day_col_w] + slot_widths
		if week_idx > 0:
			from reportlab.platypus import PageBreak as _rl_PageBreak
			story.append(_rl_PageBreak())
			# her sayfada başlık için aynı boşluğu ayır
			story.append(_rl_Spacer(1, header_reserved_h + header_gap_h))

		table_data = []
		# Header row
		table_data.append([""] + [_fit_cell(_time_paragraph(t), max(slot_widths[i] - 2, 1), head_h - 2) for i, t in enumerate(times)])
		# Day rows
		for i, day in enumerate(wk["days"]):
			row = [_fit_cell(_day_paragraph(day["name"], day["date"]), day_col_w - 2, body_h - 2)]
			cells = wk["exams"][i]
			slot_pos = 0
			for cell in cells:
				if cell.get("is_exam"):
					span = int(cell.get("colspan") or 1)
					cell_w = max(sum(slot_widths[slot_pos: slot_pos + span]) - 2, 1)
					row.append(
						_fit_cell(
							_exam_paragraph(cell.get("course_name"), cell.get("instructor_name"), cell.get("classrooms")),
							cell_w,
							body_h - 2,
						)
					)
					slot_pos += span
				else:
					row.append("")
					slot_pos += 1
			table_data.append(row)

		# splitByRow=0: tek haftanın tek sayfada kalmasını garanti eder (içerik sığdırılıyor)
		table = _rl_Table(table_data, colWidths=col_widths, rowHeights=row_heights, repeatRows=1, splitByRow=0)
		style_cmds = [
			("BOX", (0, 0), (-1, -1), 1, _rl_colors.black),
			("INNERGRID", (0, 0), (-1, -1), 1, _rl_colors.black),
			("FONTNAME", (0, 0), (-1, -1), font_regular),
			("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
			("ALIGN", (0, 0), (-1, 0), "CENTER"),
			("FONTNAME", (0, 0), (-1, 0), font_bold),
			("FONTSIZE", (0, 0), (-1, 0), 8),
			("FONTSIZE", (0, 1), (0, -1), 8),
			("LEFTPADDING", (0, 0), (-1, -1), 1),
			("RIGHTPADDING", (0, 0), (-1, -1), 1),
			("TOPPADDING", (0, 0), (-1, -1), 1),
			("BOTTOMPADDING", (0, 0), (-1, -1), 1),
		]
		# colspan'lar
		for (c1, r1), (c2, r2) in (wk.get("spans") or []):
			style_cmds.append(("SPAN", (c1, r1), (c2, r2)))
			style_cmds.append(("ALIGN", (c1, r1), (c2, r2), "CENTER"))
			style_cmds.append(("VALIGN", (c1, r1), (c2, r2), "MIDDLE"))

		table.setStyle(_rl_TableStyle(style_cmds))
		story.append(table)

	doc.build(story, onFirstPage=_draw_header, onLaterPages=_draw_header)
	pdf_bytes = buffer.getvalue()
	return send_file(
		BytesIO(pdf_bytes),
		mimetype="application/pdf",
		as_attachment=True,
		download_name="gozetmenlik_programi.pdf",
	)


@app.route("/api/student/schedule/pdf", methods=["GET"])
@login_required(roles=["ogrenci"])
def api_student_schedule_pdf():
	"""Öğrencinin sınav programını PDF olarak üretir (ReportLab)."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True)

	cur.execute(
		"""
		SELECT s.id, s.full_name, d.name AS department_name
		FROM students s
		JOIN departments d ON s.department_id = d.id
		WHERE s.user_id = %s
		""",
		(user_id,),
	)
	student = cur.fetchone()
	if not student:
		cur.close()
		conn.close()
		return jsonify({"message": "Öğrenci kaydı bulunamadı."}), 404

	student_id = student["id"]

	# Öğrencinin sınavları: her sınav için atanmış tek dersliği getir
	cur.execute(
		"""
		SELECT e.id,
			   e.exam_date,
			   e.start_time,
			   e.end_time,
			   e.exam_type,
			   c.name AS course_name,
			   c.exam_duration,
			   i.full_name AS instructor_name,
			   cl.name AS classroom_name
		FROM exam_student_classrooms esc
		JOIN exams e ON esc.exam_id = e.id
		JOIN courses c ON e.course_id = c.id
		JOIN instructors i ON c.instructor_id = i.id
		LEFT JOIN classrooms cl ON esc.classroom_id = cl.id
		WHERE esc.student_id = %s
		ORDER BY e.exam_date, e.start_time
		""",
		(student_id,),
	)
	exams = cur.fetchall()
	cur.close()
	conn.close()

	if not exams:
		return jsonify({"message": "Henüz sınav programı oluşturulmamış."}), 400

	if not _REPORTLAB_AVAILABLE:
		return jsonify(
			{
				"message": "PDF oluşturma kütüphanesi (ReportLab) kurulu değil. Lütfen 'reportlab' paketini kurun.",
			}
		), 500

	from io import BytesIO
	from datetime import datetime as _dt_type, date as _date_type, time as _time_type, timedelta as _td
	import math

	def _to_minutes(v) -> int | None:
		if v is None:
			return None
		if isinstance(v, _td):
			try:
				return int(v.total_seconds() // 60)
			except Exception:
				return None
		if isinstance(v, _time_type):
			return v.hour * 60 + v.minute
		s = str(v)
		try:
			parts = s.split(":")
			if len(parts) < 2:
				return None
			h, m = parts[0], parts[1]
			return int(h) * 60 + int(m)
		except Exception:
			return None

	slot_starts = ["09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00"]
	times = [f"{slot_starts[i]}-{slot_starts[i + 1] if i + 1 < len(slot_starts) else '18:00'}" for i in range(len(slot_starts))]
	slot_start_minutes = [_to_minutes(s) for s in slot_starts]
	slot_start_minutes = [m for m in slot_start_minutes if isinstance(m, int)]

	weekday_defs = [
		("PAZARTESİ", 0),
		("SALI", 1),
		("ÇARŞAMBA", 2),
		("PERŞEMBE", 3),
		("CUMA", 4),
	]

	weeks_map: dict[str, dict] = {}
	for e in exams:
		ed = e.get("exam_date")
		if isinstance(ed, _dt_type):
			exam_date = ed.date()
		elif isinstance(ed, _date_type):
			exam_date = ed
		else:
			try:
				exam_date = _dt_type.strptime(str(ed)[:10], "%Y-%m-%d").date()
			except Exception:
				continue

		weekday_idx = exam_date.weekday()
		if weekday_idx < 0 or weekday_idx > 4:
			continue

		week_monday = exam_date - _td(days=weekday_idx)
		week_key = week_monday.isoformat()
		if week_key not in weeks_map:
			weeks_map[week_key] = {"monday": week_monday, "items": []}
		weeks_map[week_key]["items"].append({"exam": e, "date": exam_date})

	weeks = [weeks_map[k] for k in sorted(weeks_map.keys())]
	if not weeks:
		return jsonify({"message": "Sınav programı bulunamadı."}), 400

	def _format_tr_date(d: _date_type) -> str:
		return d.strftime("%d.%m.%Y")

	def _slot_index_for_start(start_min: int) -> int | None:
		for i, smin in enumerate(slot_start_minutes):
			if smin <= start_min < (smin + 60):
				return i
		return None

	def _span_for_exam(start_min: int, end_min: int, start_slot_idx: int) -> int:
		base = slot_start_minutes[start_slot_idx]
		dur = max(1, end_min - base)
		return int(math.ceil(dur / 60.0))

	weeks_render = []
	for w in weeks:
		monday: _date_type = w["monday"]
		days = []
		for day_name, offset in weekday_defs:
			d = monday + _td(days=offset)
			days.append({"name": day_name, "date": _format_tr_date(d)})

		# Bu hafta için hangi saat sütunlarında en az bir sınav var?
		occupied_slots = [False] * len(times)

		lookup: dict[tuple[int, int], dict] = {}
		for item in w["items"]:
			ex = item["exam"]
			ex_date: _date_type = item["date"]
			wd = ex_date.weekday()
			start_min = _to_minutes(ex.get("start_time"))
			end_min = _to_minutes(ex.get("end_time"))
			dur = ex.get("exam_duration")
			if start_min is None:
				continue
			if end_min is None and dur is not None:
				try:
					end_min = start_min + int(dur)
				except Exception:
					end_min = None
			if end_min is None:
				continue

			slot_idx = _slot_index_for_start(start_min)
			if slot_idx is None:
				continue
			span = _span_for_exam(start_min, end_min, slot_idx)
			span = max(1, min(span, len(times) - slot_idx))
			for j in range(span):
				idx = slot_idx + j
				if 0 <= idx < len(occupied_slots):
					occupied_slots[idx] = True

			lookup[(wd, slot_idx)] = {
				"is_exam": True,
				"colspan": span,
				"course_name": ex.get("course_name") or "-",
				"instructor_name": ex.get("instructor_name") or "-",
				"classrooms": ex.get("classroom_name") or "-",
			}

		exams_grid = []
		spans = []
		for _, offset in weekday_defs:
			wd = offset
			cells = []
			c = 0
			while c < len(times):
				cell = lookup.get((wd, c))
				if cell:
					cells.append(cell)
					span = int(cell.get("colspan") or 1)
					if span > 1:
						spans.append(((1 + c, 1 + wd), (1 + c + span - 1, 1 + wd)))
					c += int(cell.get("colspan") or 1)
				else:
					cells.append({"is_exam": False, "colspan": 1, "course_name": "", "instructor_name": "", "classrooms": ""})
					c += 1
			exams_grid.append(cells)

		weeks_render.append({"days": days, "exams": exams_grid, "spans": spans, "occupied_slots": occupied_slots})

	department_name = student.get("department_name") or "[BÖLÜM ADI]"
	student_label = (student.get("full_name") or "").strip() or "ÖĞRENCİ"

	buffer = BytesIO()

	# Türkçe karakterler için TTF font kaydı
	from reportlab.pdfbase import pdfmetrics as _rl_pdfmetrics
	from reportlab.pdfbase.ttfonts import TTFont as _rl_TTFont
	font_regular = "Helvetica"
	font_bold = "Helvetica-Bold"
	try:
		windir = os.environ.get("WINDIR") or "C:\\Windows"
		arial_ttf = os.path.join(windir, "Fonts", "arial.ttf")
		arialbd_ttf = os.path.join(windir, "Fonts", "arialbd.ttf")
		if os.path.exists(arial_ttf) and "Arial" not in _rl_pdfmetrics.getRegisteredFontNames():
			_rl_pdfmetrics.registerFont(_rl_TTFont("Arial", arial_ttf))
		if os.path.exists(arialbd_ttf) and "Arial-Bold" not in _rl_pdfmetrics.getRegisteredFontNames():
			_rl_pdfmetrics.registerFont(_rl_TTFont("Arial-Bold", arialbd_ttf))
		if "Arial" in _rl_pdfmetrics.getRegisteredFontNames() and "Arial-Bold" in _rl_pdfmetrics.getRegisteredFontNames():
			font_regular = "Arial"
			font_bold = "Arial-Bold"
	except Exception:
		pass

	doc = _rl_SimpleDocTemplate(
		buffer,
		pagesize=_rl_landscape(_rl_A4),
		leftMargin=_rl_cm,
		rightMargin=_rl_cm,
		topMargin=_rl_cm,
		bottomMargin=_rl_cm,
	)

	styles = _rl_getSampleStyleSheet()
	base = styles["Normal"].clone("base")
	base.fontName = font_regular
	base.fontSize = 9
	base.leading = 11

	story = []

	page_w, page_h = _rl_landscape(_rl_A4)
	usable_w = page_w - 2 * _rl_cm
	day_col_w = 75
	total_slot_w = max(usable_w - day_col_w, 1)

	def _slot_widths_for_week(occupied: list[bool] | None) -> list[float]:
		n = len(times)
		occ = occupied if isinstance(occupied, list) and len(occupied) == n else [True] * n
		empty_weight = 0.60  # boş sütunlar ~%40 daha dar
		weights = [1.0 if occ[i] else empty_weight for i in range(n)]
		weight_sum = sum(weights) or 1.0
		avg = total_slot_w / max(n, 1)
		min_w = max(20.0, min(45.0, avg * 0.55))
		min_w = min(min_w, avg * 0.9)

		widths = [0.0] * n
		fixed = [False] * n
		remaining_w = float(total_slot_w)
		remaining_weight = float(weight_sum)
		for _ in range(n):
			changed = False
			for i in range(n):
				if fixed[i]:
					continue
				proposed = (remaining_w * weights[i] / remaining_weight) if remaining_weight > 0 else 0.0
				if proposed < min_w:
					widths[i] = float(min_w)
					fixed[i] = True
					remaining_w -= float(min_w)
					remaining_weight -= float(weights[i])
					changed = True
			if not changed:
				break

		for i in range(n):
			if fixed[i]:
				continue
			widths[i] = (remaining_w * weights[i] / remaining_weight) if remaining_weight > 0 else (remaining_w / max(1, n - sum(fixed)))

		# Yuvarlama farkını son kolona ekle
		diff = float(total_slot_w) - float(sum(widths))
		widths[-1] = float(widths[-1] + diff)
		return widths

	header_reserved_h = 54
	header_gap_h = 4
	story.append(_rl_Spacer(1, header_reserved_h + header_gap_h))

	usable_h = getattr(doc, "height", page_h - 2 * _rl_cm)
	safety_slack_h = 12
	table_area_h = max(usable_h - (header_reserved_h + header_gap_h) - safety_slack_h, 1)
	head_h = 22
	body_h = max(int((table_area_h - head_h) / 5.0), 1)
	row_heights = [head_h] + [body_h] * 5

	def _exam_paragraph(course: str, instructor_name: str, classrooms: str):
		course_txt = (course or "").strip().upper() or "-"
		inst_txt = (instructor_name or "").strip() or "-"
		room_txt = (classrooms or "").strip() or "-"
		html = (
			f"<font face='{font_bold}' size='10'>{course_txt}</font><br/>"
			f"<font face='{font_regular}' size='8'>{inst_txt}</font><br/>"
			f"<font face='{font_regular}' size='8'>{room_txt}</font>"
		)
		pstyle = base.clone("exam_cell")
		pstyle.alignment = 1
		pstyle.leading = 8
		pstyle.spaceBefore = 0
		pstyle.spaceAfter = 0
		return _rl_Paragraph(html, pstyle)

	def _day_paragraph(day_name: str, date_str: str):
		html = f"<font face='{font_bold}' size='8'>{day_name}</font><br/><font face='{font_bold}' size='8'>{date_str}</font>"
		pstyle = base.clone("day_cell")
		pstyle.alignment = 1
		pstyle.leading = 8
		return _rl_Paragraph(html, pstyle)

	def _time_paragraph(label: str):
		html = f"<font face='{font_bold}' size='8'>{label}</font>"
		pstyle = base.clone("time_cell")
		pstyle.alignment = 1
		pstyle.leading = 8
		return _rl_Paragraph(html, pstyle)

	from reportlab.platypus import KeepInFrame as _rl_KeepInFrame

	def _fit_cell(flowable, max_w: float, max_h: float):
		return _rl_KeepInFrame(max_w, max_h, [flowable], mode="shrink", hAlign="CENTER", vAlign="MIDDLE")

	def _draw_header(canvas, _doc):
		canvas.saveState()
		try:
			canvas.setTitle(f"{student_label} Sınav Programı")
			canvas.setAuthor(str(department_name))
			canvas.setSubject("Sınav Programı")
			canvas.setCreator("Sınav Planlama Sistemi")
		except Exception:
			pass
		cx = page_w / 2.0
		y = page_h - _rl_cm - 10
		canvas.setFont(font_bold, 11)
		canvas.drawCentredString(cx, y, "KOCAELİ SAĞLIK VE TEKNOLOJİ ÜNİVERSİTESİ")
		y -= 12
		canvas.drawCentredString(cx, y, "MÜHENDİSLİK VE DOĞA BİLİMLERİ FAKÜLTESİ")
		y -= 12
		canvas.setFont(font_bold, 10)
		canvas.drawCentredString(cx, y, str(department_name))
		y -= 11
		canvas.setFont(font_bold, 9)
		canvas.drawCentredString(cx, y, f"2025-2026 GÜZ DÖNEMİ {student_label} SINAV PROGRAMI")
		canvas.restoreState()

	for week_idx, wk in enumerate(weeks_render):
		slot_widths = _slot_widths_for_week(wk.get("occupied_slots"))
		col_widths = [day_col_w] + slot_widths
		if week_idx > 0:
			from reportlab.platypus import PageBreak as _rl_PageBreak
			story.append(_rl_PageBreak())
			story.append(_rl_Spacer(1, header_reserved_h + header_gap_h))

		table_data = []
		table_data.append([""] + [_fit_cell(_time_paragraph(t), max(slot_widths[i] - 2, 1), head_h - 2) for i, t in enumerate(times)])
		for i, day in enumerate(wk["days"]):
			row = [_fit_cell(_day_paragraph(day["name"], day["date"]), day_col_w - 2, body_h - 2)]
			cells = wk["exams"][i]
			slot_pos = 0
			for cell in cells:
				if cell.get("is_exam"):
					span = int(cell.get("colspan") or 1)
					cell_w = max(sum(slot_widths[slot_pos: slot_pos + span]) - 2, 1)
					row.append(
						_fit_cell(
							_exam_paragraph(cell.get("course_name"), cell.get("instructor_name"), cell.get("classrooms")),
							cell_w,
							body_h - 2,
						)
					)
					slot_pos += span
				else:
					row.append("")
					slot_pos += 1
			table_data.append(row)

		table = _rl_Table(table_data, colWidths=col_widths, rowHeights=row_heights, repeatRows=1, splitByRow=0)
		style_cmds = [
			("BOX", (0, 0), (-1, -1), 1, _rl_colors.black),
			("INNERGRID", (0, 0), (-1, -1), 1, _rl_colors.black),
			("FONTNAME", (0, 0), (-1, -1), font_regular),
			("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
			("ALIGN", (0, 0), (-1, 0), "CENTER"),
			("FONTNAME", (0, 0), (-1, 0), font_bold),
			("FONTSIZE", (0, 0), (-1, 0), 8),
			("FONTSIZE", (0, 1), (0, -1), 8),
			("LEFTPADDING", (0, 0), (-1, -1), 1),
			("RIGHTPADDING", (0, 0), (-1, -1), 1),
			("TOPPADDING", (0, 0), (-1, -1), 1),
			("BOTTOMPADDING", (0, 0), (-1, -1), 1),
		]
		for (c1, r1), (c2, r2) in (wk.get("spans") or []):
			style_cmds.append(("SPAN", (c1, r1), (c2, r2)))
			style_cmds.append(("ALIGN", (c1, r1), (c2, r2), "CENTER"))
			style_cmds.append(("VALIGN", (c1, r1), (c2, r2), "MIDDLE"))

		table.setStyle(_rl_TableStyle(style_cmds))
		story.append(table)

	doc.build(story, onFirstPage=_draw_header, onLaterPages=_draw_header)
	pdf_bytes = buffer.getvalue()
	return send_file(
		BytesIO(pdf_bytes),
		mimetype="application/pdf",
		as_attachment=True,
		download_name="sinav_programim_ogrenci.pdf",
	)


@app.route("/api/student/info", methods=["GET"])
@login_required(roles=["ogrenci"])
def api_student_info():
	"""Öğrencinin kendi bilgileri, dersler ve sınav programı."""
	user_id = session.get("user_id")
	conn = get_connection()
	cur = conn.cursor(dictionary=True)

	# Öğrenci bilgisi
	cur.execute(
		"""
		SELECT s.id, s.full_name, d.name AS department_name
		FROM students s
		JOIN departments d ON s.department_id = d.id
		WHERE s.user_id = %s
		""",
		(user_id,),
	)
	student = cur.fetchone()
	if not student:
		cur.close()
		conn.close()
		return jsonify({"message": "Öğrenci kaydı bulunamadı."}), 404

	student_id = student["id"]

	# Kayıtlı dersler
	cur.execute(
		"""
		SELECT c.id, c.name, c.exam_duration, c.exam_type, c.exam_exists,
			   i.full_name AS instructor_name
		FROM student_courses sc
		JOIN courses c ON sc.course_id = c.id
		JOIN instructors i ON c.instructor_id = i.id
		WHERE sc.student_id = %s
		ORDER BY c.name
		""",
		(student_id,),
	)
	courses = cur.fetchall()

	# Sınav programı: öğrencinin her sınav için atanmış tek dersliğini getir
	cur.execute(
		"""
		SELECT e.id,
			   e.exam_date,
			   e.start_time,
			   e.end_time,
			   e.exam_type,
			   c.name AS course_name,
			   c.exam_duration,
			   cl.name AS classroom_names,
			   cl.near_info AS classroom_location
		FROM exam_student_classrooms esc
		JOIN exams e ON esc.exam_id = e.id
		JOIN courses c ON e.course_id = c.id
		LEFT JOIN classrooms cl ON esc.classroom_id = cl.id
		WHERE esc.student_id = %s
		ORDER BY e.exam_date, e.start_time
		""",
		(student_id,),
	)
	exams = cur.fetchall()

	# Tarih/saat alanlarını JSON string formatına çevir
	from datetime import datetime as _dt_type, date as _date_type, time as _time_type, timedelta as _td_type
	for e in exams:
		d = e.get("exam_date")
		if isinstance(d, (_date_type, _dt_type)):
			e["exam_date"] = d.isoformat()
		for key in ("start_time", "end_time"):
			v = e.get(key)
			if isinstance(v, _time_type):
				e[key] = v.strftime("%H:%M")
			elif isinstance(v, _td_type):
				seconds = int(v.total_seconds())
				hours, rem = divmod(seconds, 3600)
				minutes, _ = divmod(rem, 60)
				e[key] = f"{hours:02d}:{minutes:02d}"

	cur.close()
	conn.close()
	return jsonify({"student": student, "courses": courses, "exams": exams})
@app.route("/bolum/instructors")
@login_required(roles=["bolum_yetkilisi"])
def manage_instructors_old():
	"""Bölüm yetkilisi öğretim üyesi sayfasını bölüm paneline yönlendirir."""
	# Bu route bölüm yetkilisi isteklerini bölüm paneline yönlendirir
	return redirect(url_for("bolum_panel"))


@app.route("/bolum/instructors/add", methods=["POST"])
@login_required(roles=["bolum_yetkilisi"])
def add_instructor():
	"""Bölüm yetkilisi için seçili kullanıcıyı öğretim üyesi olarak bölüme ekler."""
	user_id = session.get("user_id")
	selected_user_id = request.form.get("user_id", type=int)
	full_name = request.form.get("full_name")

	if not selected_user_id or not full_name:
		flash("Kullanıcı ve ad-soyad zorunludur.")
		return redirect(url_for("manage_instructors"))

	conn = get_connection()
	cur = conn.cursor(dictionary=True)

	# Bölüm yetkilisinin bölümü
	cur.execute(
		"SELECT department_id FROM department_officials WHERE user_id=%s",
		(user_id,),
	)
	row = cur.fetchone()
	if not row:
		cur.close()
		conn.close()
		flash("Bu kullanıcıya bağlı bir bölüm yetkilisi kaydı bulunamadı.")
		return redirect(url_for("login"))

	department_id = row["department_id"]

	# Seçilen kullanıcının gerçekten öğretim üyesi rolüne sahip olduğunu doğrula
	cur.execute("SELECT role FROM users WHERE id=%s", (selected_user_id,))
	user_row = cur.fetchone()
	if not user_row or user_row["role"] != "ogretim_uyesi":
		cur.close()
		conn.close()
		flash("Seçilen kullanıcı geçerli bir öğretim üyesi değildir.")
		return redirect(url_for("manage_instructors"))

	# Bu kullanıcı için zaten instructor kaydı var mı?
	cur.execute(
		"SELECT id FROM instructors WHERE user_id=%s AND department_id=%s",
		(selected_user_id, department_id),
	)
	if cur.fetchone() is not None:
		cur.close()
		conn.close()
		flash("Bu kullanıcı zaten bir öğretim üyesi olarak tanımlı.")
		return redirect(url_for("manage_instructors"))

	cur_insert = conn.cursor()
	cur_insert.execute(
		"INSERT INTO instructors (user_id, department_id, full_name) VALUES (%s, %s, %s)",
		(selected_user_id, department_id, full_name),
	)
	new_id = cur_insert.lastrowid
	# Yeni öğretim üyesi için tüm günleri varsayılan olarak çalışılabilir yap
	for day_name in TURKISH_WEEKDAYS:
		cur_insert.execute(
			"""
			INSERT INTO instructor_availabilities (instructor_id, day_of_week, start_time, end_time)
			VALUES (%s, %s, %s, %s)
			""",
			(new_id, day_name, "00:00:00", "23:59:59"),
		)
	conn.commit()
	cur_insert.close()
	cur.close()
	conn.close()
	flash("Öğretim üyesi eklendi.")
	return redirect(url_for("manage_instructors"))


@app.route("/bolum/instructors/delete/<int:instructor_id>", methods=["POST"])
@login_required(roles=["bolum_yetkilisi"])
def delete_instructor(instructor_id):
		"""Bölüm yetkilisi için seçili öğretim üyesi kaydını siler."""
		user_id = session.get("user_id")
		conn = get_connection()
		cur = conn.cursor(dictionary=True)

		# Bölüm yetkilisinin bölümü
		cur.execute(
				"SELECT department_id FROM department_officials WHERE user_id=%s",
				(user_id,),
		)
		row = cur.fetchone()
		if not row:
				cur.close()
				conn.close()
				flash("Bu kullanıcıya bağlı bir bölüm yetkilisi kaydı bulunamadı.")
				return redirect(url_for("login"))

		department_id = row["department_id"]

		# Sadece kendi bölümüne ait öğretim üyesini silebilsin
		cur.execute(
				"DELETE FROM instructors WHERE id=%s AND department_id=%s",
				(instructor_id, department_id),
		)
		conn.commit()
		cur.close()
		conn.close()
		flash("Öğretim üyesi silindi.")
		return redirect(url_for("manage_instructors"))


# ----------------------
# ÖĞRETİM ÜYESİ MÜSAİTLİKLERİ (BÖLÜM YETKİLİSİ)
# ----------------------


@app.route("/bolum/availabilities")
@login_required(roles=["bolum_yetkilisi"])
def manage_availabilities():
		"""Bölüm yetkilisi için öğretim üyesi müsaitliklerini listeleme akışını yönetir."""
		selected_instructor_id = request.args.get("instructor_id", type=int)
		user_id = session.get("user_id")
		conn = get_connection()
		cur = conn.cursor(dictionary=True, buffered=True)

		# Bölüm yetkilisinin bölümü
		cur.execute(
				"SELECT department_id FROM department_officials WHERE user_id=%s",
				(user_id,),
		)
		row = cur.fetchone()
		if not row:
				cur.close()
				conn.close()
				flash("Bu kullanıcıya bağlı bir bölüm yetkilisi kaydı bulunamadı.")
				return redirect(url_for("login"))

		department_id = row["department_id"]

		# Bu bölüme ait tüm öğretim üyeleri (seçim için)
		cur.execute(
				"""
				SELECT i.id, i.full_name, d.name AS department_name
				FROM instructors i
				JOIN instructor_departments idp ON idp.instructor_id = i.id
				JOIN departments d ON idp.department_id = d.id
				WHERE idp.department_id = %s
				ORDER BY d.name, i.full_name
				""",
				(department_id,),
		)
		instructors = cur.fetchall()

		if not instructors:
				cur.close()
				conn.close()
				flash("Bu bölüme ait tanımlı öğretim üyesi yok.")
				return redirect(url_for("bolum_panel"))

		# Seçili öğretim üyesini belirle
		if not selected_instructor_id:
				selected_instructor_id = instructors[0]["id"]

		cur.execute(
				"""
				SELECT ia.id, ia.day_of_week, ia.start_time, ia.end_time
				FROM instructor_availabilities ia
				WHERE ia.instructor_id = %s
				ORDER BY FIELD(day_of_week,'Pazartesi','Salı','Çarşamba','Perşembe','Cuma','Cumartesi','Pazar'), start_time
				""",
				(selected_instructor_id,),
		)
		availabilities = cur.fetchall()

		cur.close()
		conn.close()

		# Bu route isteği bölüm paneline yönlendirir
		return redirect(url_for("bolum_panel"))


@app.route("/bolum/availabilities/add", methods=["POST"])
@login_required(roles=["bolum_yetkilisi"])
def add_availability():
		"""Seçili öğretim üyesi için yeni müsaitlik aralığı ekler."""
		instructor_id = request.form.get("instructor_id", type=int)
		day_of_week = request.form.get("day_of_week")
		start_time = request.form.get("start_time")
		end_time = request.form.get("end_time")

		if not instructor_id or not day_of_week or not start_time or not end_time:
				flash("Tüm alanlar zorunludur.")
				return redirect(url_for("manage_availabilities", instructor_id=instructor_id))

		conn = get_connection()
		cur = conn.cursor()
		cur.execute(
				"""
				INSERT INTO instructor_availabilities (instructor_id, day_of_week, start_time, end_time)
				VALUES (%s, %s, %s, %s)
				""",
				(instructor_id, day_of_week, start_time, end_time),
		)
		conn.commit()
		cur.close()
		conn.close()
		flash("Müsaitlik aralığı eklendi.")
		return redirect(url_for("manage_availabilities", instructor_id=instructor_id))


@app.route("/bolum/availabilities/delete/<int:availability_id>", methods=["POST"])
@login_required(roles=["bolum_yetkilisi"])
def delete_availability(availability_id):
		"""Seçili müsaitlik kaydını siler."""
		instructor_id = request.form.get("instructor_id", type=int)
		conn = get_connection()
		cur = conn.cursor()
		cur.execute("DELETE FROM instructor_availabilities WHERE id=%s", (availability_id,))
		conn.commit()
		cur.close()
		conn.close()
		flash("Müsaitlik kaydı silindi.")
		return redirect(url_for("manage_availabilities", instructor_id=instructor_id))


@app.route("/bolum/course/edit/<int:course_id>", methods=["GET", "POST"])
@login_required(roles=["bolum_yetkilisi"])
def edit_course(course_id):
		"""Bölüm yetkilisi için ders düzenleme (GET/POST) akışını yönetir."""
		user_id = session.get("user_id")
		conn = get_connection()
		cur = conn.cursor(dictionary=True)

		if request.method == "POST":
				name = request.form.get("name")
				# Bölüm yetkilisinin bölümü sabit; formdaki değer yerine bunu kullan
				cur_dep = conn.cursor(dictionary=True)
				cur_dep.execute(
						"SELECT department_id FROM department_officials WHERE user_id=%s",
						(user_id,),
				)
				row_dep = cur_dep.fetchone()
				cur_dep.close()
				if not row_dep:
						cur.close()
						conn.close()
						flash("Bu kullanıcıya bağlı bir bölüm yetkilisi kaydı bulunamadı.")
						return redirect(url_for("login"))

				department_id = row_dep["department_id"]
				instructor_id = request.form.get("instructor_id")
				# Öğrenci sayısı formdan alınmaz; kurs için sayı otomatik takip edilecek
				exam_duration = request.form.get("exam_duration") or "60"
				exam_type = request.form.get("exam_type") or "yazili"
				exam_exists = 1 if request.form.get("exam_exists") == "on" else 0
				special_notes = request.form.get("special_notes") or None

				if not name or not department_id or not instructor_id:
						flash("Ders adı, bölüm ve öğretim üyesi zorunludur.")
						cur.close()
						conn.close()
						return redirect(url_for("edit_course", course_id=course_id))

				cur_update = conn.cursor()
				cur_update.execute(
						"""
						UPDATE courses
						SET name=%s, department_id=%s, instructor_id=%s,
							exam_duration=%s, exam_type=%s,
							exam_exists=%s, special_notes=%s
						WHERE id=%s
						""",
						(name, department_id, instructor_id, exam_duration, exam_type, exam_exists, special_notes, course_id),
				)
				conn.commit()
				cur_update.close()
				cur.close()
				conn.close()

				flash("Ders güncellendi.")
				return redirect(url_for("bolum_panel"))

		# GET: form için mevcut ders, bölümler ve hocalar
		cur.execute(
				"""
				SELECT * FROM courses WHERE id=%s
				""",
				(course_id,),
		)
		course = cur.fetchone()
		if not course:
				cur.close()
				conn.close()
				flash("Ders bulunamadı.")
				return redirect(url_for("bolum_panel"))

		cur.execute("SELECT id, name FROM departments ORDER BY name")
		departments = cur.fetchall()
		cur.execute("SELECT id, full_name FROM instructors WHERE COALESCE(is_virtual, 0) = 0 ORDER BY full_name")
		instructors = cur.fetchall()

		cur.close()
		conn.close()

		# Bu route ders düzenleme isteğini bölüm paneline yönlendirir
		return redirect(url_for("bolum_panel"))


@app.route("/ogretim")
@login_required(roles=["ogretim_uyesi"])
def ogretim_panel():
		"""Öğretim üyesi panel sayfasını döndürür."""
		return render_template("ogretim_panel.html", title="Öğretim Üyesi Paneli")


@app.route("/ogrenci")
@login_required(roles=["ogrenci"])
def ogrenci_panel():
		"""Öğrenci paneli verilerini hazırlayıp sayfayı döndürür."""
		user_id = session.get("user_id")
		conn = get_connection()
		cur = conn.cursor(dictionary=True)

		# Öğrenci kaydını bul
		cur.execute(
				"""
				SELECT s.id, s.full_name, d.name AS department_name
				FROM students s
				JOIN departments d ON s.department_id = d.id
				WHERE s.user_id = %s
				""",
				(user_id,),
		)
		student = cur.fetchone()
		if not student:
				cur.close()
				conn.close()
				flash("Bu kullanıcıya bağlı bir öğrenci kaydı bulunamadı.")
				return redirect(url_for("login"))

		student_id = student["id"]

		# Öğrencinin kayıtlı olduğu dersler
		cur.execute(
				"""
				SELECT c.id, c.name, c.exam_duration, c.exam_type,
					   i.full_name AS instructor_name
				FROM student_courses sc
				JOIN courses c ON sc.course_id = c.id
				JOIN instructors i ON c.instructor_id = i.id
				WHERE sc.student_id = %s
				ORDER BY c.name
				""",
				(student_id,),
		)
		courses = cur.fetchall()

		# Öğrencinin sınav programı
		cur.execute(
				"""
				SELECT e.id, e.exam_date, e.start_time, e.end_time, e.exam_type,
					   c.name AS course_name,
					   GROUP_CONCAT(cl.name SEPARATOR ', ') AS classroom_names
				FROM student_courses sc
				JOIN courses c ON sc.course_id = c.id
				JOIN exams e ON e.course_id = c.id
				LEFT JOIN exam_classrooms ec ON e.id = ec.exam_id
				LEFT JOIN classrooms cl ON ec.classroom_id = cl.id
				WHERE sc.student_id = %s
				GROUP BY e.id, e.exam_date, e.start_time, e.end_time, e.exam_type, c.name
				ORDER BY e.exam_date, e.start_time
				""",
				(student_id,),
		)
		exams = cur.fetchall()

		cur.close()
		conn.close()

		return render_template(
				"ogrenci_panel.html",
				title="Öğrenci Paneli",
				student=student,
				courses=courses,
				exams=exams,
		)


if __name__ == "__main__":
		# Uygulama başlatılırken veritabanını ve örnek kullanıcıları hazırlar
		init_db()
		app.run(debug=True)

