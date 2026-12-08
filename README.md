# 🗓️ Advanced University Exam Scheduler

![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-000000?logo=flask&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-4479A1?logo=mysql&logoColor=white)
![React](https://img.shields.io/badge/React-CDN-61DAFB?logo=react&logoColor=black)

**[English](#english) · [Türkçe](#türkçe)**

---

## English

A full-featured exam scheduling platform developed for Kocaeli Health and Technology University (KOSTÜ). It plans midterm and final exams automatically, checking student conflicts, instructor availability, classroom capacity and **classroom proximity**, then delivers personal schedules to every role as PDF, Excel or CSV.

This is the extended version of [exam-scheduling-management-system](https://github.com/Ahmet-Erim/exam-scheduling-management-system).

### Highlights

- **Automatic scheduling algorithm** (`schedule_exams`)
  - no student has two exams at the same time,
  - instructor availability and daily exam limits per department (1 for finals, 3 for midterms),
  - large courses are split across several classrooms by capacity,
  - **proximity-aware room selection**: classrooms are modelled as a graph of nearby rooms, so a course that needs several rooms gets rooms that are close to each other,
  - a dry-run **diagnose mode** that explains scheduling problems without changing the database.
- **Four roles with React panels**: Admin, Department Head, Instructor and Student.
- **Data import**
  - university class lists (`.xls`) to enrol students in courses,
  - classroom capacities and nearby-classroom data from Excel,
  - bulk user and enrolment import from `.xlsx`.
- **Reports and exports**: CSV schedule, grid-style PDF schedule, personal PDF schedules for instructors and students, and client-side Excel/PDF reports.
- **Interactive onboarding**: on first login, each role gets a guided tour with voice-over audio and synced captions, driven by `manifest.json` files.

### Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | Python, Flask |
| Database | MySQL (`mysql-connector-python`) |
| Frontend | Jinja templates, React (CDN), Bootstrap 5 |
| Reports | `reportlab`, jsPDF + AutoTable, SheetJS |
| Import | `openpyxl` (`.xlsx`), `xlrd` 1.2 (`.xls`) |

### Getting Started

```bash
cd "Yazılım Lab 1 - Proje 3"
python -m venv .venv
# Windows: .venv\Scripts\activate   ·   macOS/Linux: source .venv/bin/activate
pip install flask mysql-connector-python openpyxl xlrd==1.2.0 reportlab
```

1. Enter your MySQL credentials in `db_config.json` (the database is created automatically if it does not exist).
2. Run the app. All tables and a default admin account are created on first start.

```bash
python app.py   # http://127.0.0.1:5000
```

Full documentation (default login, role walkthroughs, API endpoints, algorithm details): [Yazılım Lab 1 - Proje 3/README.md](Yaz%C4%B1l%C4%B1m%20Lab%201%20-%20Proje%203/README.md) (Turkish).

---

## Türkçe

Kocaeli Sağlık ve Teknoloji Üniversitesi (KOSTÜ) için geliştirilmiş kapsamlı bir sınav planlama platformu. Vize ve final sınavlarını öğrenci çakışmalarını, öğretim üyesi müsaitliğini, derslik kapasitesini ve **dersliklerin birbirine yakınlığını** dikkate alarak otomatik planlar; ardından her role kişisel programını PDF, Excel veya CSV olarak sunar.

Bu proje, [exam-scheduling-management-system](https://github.com/Ahmet-Erim/exam-scheduling-management-system) projesinin genişletilmiş sürümüdür.

### Öne Çıkanlar

- **Otomatik sınav planlama algoritması** (`schedule_exams`)
  - Hiçbir öğrencinin aynı saatte iki sınavı olmaz,
  - Öğretim üyesi müsaitlikleri ve bölüm başına günlük sınav sınırı (final için 1, vize için 3),
  - Kalabalık dersler kapasiteye göre birden fazla dersliğe bölünür,
  - **Yakınlığa göre derslik seçimi**: Derslikler birbirine yakınlıklarına göre bir graf olarak modellenir; birden fazla derslik gereken bir derse birbirine yakın derslikler atanır,
  - Veritabanını değiştirmeden planlama sorunlarını açıklayan **teşhis (diagnose) modu**.
- **React panelli dört rol**: Admin, Bölüm Başkanı, Öğretim Üyesi ve Öğrenci.
- **Veri içe aktarma**
  - Öğrencileri derslere kaydetmek için üniversite sınıf listeleri (`.xls`),
  - Excel'den derslik kapasiteleri ve yakın derslik bilgileri,
  - `.xlsx` dosyasından toplu kullanıcı ve ders kaydı.
- **Raporlar ve dışa aktarma**: CSV sınav programı, ızgara görünümlü PDF program, öğretim üyesi ve öğrenciler için kişisel PDF programlar, istemci tarafında Excel/PDF raporları.
- **Etkileşimli tanıtım (onboarding)**: İlk girişte her role, `manifest.json` dosyalarıyla yönetilen sesli anlatımlı ve altyazılı bir rehber gösterilir.

### Kullanılan Teknolojiler

| Katman | Teknoloji |
|--------|-----------|
| Backend | Python, Flask |
| Veritabanı | MySQL (`mysql-connector-python`) |
| Frontend | Jinja şablonları, React (CDN), Bootstrap 5 |
| Raporlama | `reportlab`, jsPDF + AutoTable, SheetJS |
| İçe aktarma | `openpyxl` (`.xlsx`), `xlrd` 1.2 (`.xls`) |

### Kurulum ve Çalıştırma

```bash
cd "Yazılım Lab 1 - Proje 3"
python -m venv .venv
# Windows: .venv\Scripts\activate   ·   macOS/Linux: source .venv/bin/activate
pip install flask mysql-connector-python openpyxl xlrd==1.2.0 reportlab
```

1. MySQL bağlantı bilgilerini `db_config.json` dosyasına yaz (veritabanı yoksa otomatik oluşturulur).
2. Uygulamayı başlat. İlk çalıştırmada tüm tablolar ve varsayılan admin hesabı oluşturulur.

```bash
python app.py   # http://127.0.0.1:5000
```

Varsayılan giriş bilgileri, rol bazlı kullanım, API uç noktaları ve algoritma ayrıntıları: [Yazılım Lab 1 - Proje 3/README.md](Yaz%C4%B1l%C4%B1m%20Lab%201%20-%20Proje%203/README.md)
