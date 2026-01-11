"""Sınav sistemi veritabanındaki dinamik verileri sıfırlayan yardımcı script.

Çalıştırma:
    python reset_db.py

Yaptıkları:
- Veritabanı şemasının mevcut olmasını sağlar (init_db)
- Öğrenci/öğretim üyesi/ders/sınav ve ilişkili verileri temizler (reset_class_data)

Not:
- Admin ve öğrenci/öğretim üyesi olmayan kullanıcı hesapları korunur.
"""

from app import init_db, reset_class_data


def main() -> None:
    """Veritabanını hazırlar ve sınıf/sınav verilerini temizler."""
    init_db()
    reset_class_data()
    print("Veritabanı sınıf listesi ve sınav verileri başarıyla sıfırlandı.")


if __name__ == "__main__":
    main()
