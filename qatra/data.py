"""Realistic Egyptian seed data.

All dates are relative to today, so the demo always looks alive: some
units near expiry, some donors recently donated (not yet eligible),
and urgent requests still open.
"""

from datetime import date, timedelta

from .core import Store


def create_seed_store(today=None):
    today = today or date.today()
    store = Store()

    def days_ago(n):
        return today - timedelta(days=n)

    # name, type, governorate, age, weight, hemoglobin, last donation (days ago), count
    donors = [
        ("أحمد محمود الشاذلي", "O-", "القاهرة", 29, 78, 14.6, 210, 9),
        ("سارة خالد عبد الرحمن", "O-", "الدقهلية", 26, 62, 13.1, 20, 3),   # recent -> ineligible
        ("محمد سامي النجار", "O+", "القاهرة", 34, 85, 15.0, 160, 12),
        ("فاطمة الزهراء علي", "A+", "الجيزة", 31, 68, 12.9, 130, 6),
        ("يوسف إبراهيم حسن", "A+", "الدقهلية", 24, 74, 14.2, 300, 4),
        ("نورهان وليد مصطفى", "A-", "الإسكندرية", 28, 59, 12.7, 180, 5),
        ("كريم عادل فاروق", "B+", "القاهرة", 37, 92, 14.8, 95, 15),
        ("هبة الله رمضان", "B+", "أسيوط", 30, 66, 11.8, 400, 2),            # low hemoglobin
        ("عمر فاروق السيد", "B-", "الجيزة", 41, 88, 15.3, 260, 11),
        ("مريم حسام الدين", "AB+", "القاهرة", 27, 64, 13.4, 150, 7),
        ("خالد منصور الشريف", "AB-", "الدقهلية", 45, 90, 14.9, 320, 13),
        ("ريم أحمد الجندي", "O+", "الإسكندرية", 23, 57, 12.6, 120, 3),
        ("إسلام طارق محمود", "A+", "القاهرة", 19, 71, 14.0, None, 0),
        ("دنيا أشرف كامل", "O+", "المنوفية", 17, 55, 13.0, 200, 1),        # under age
        ("حسام الدين وليد", "B+", "الدقهلية", 52, 96, 15.1, 45, 18),      # recent -> ineligible
        ("آية محمد رضوان", "A-", "القاهرة", 33, 48, 12.8, 240, 4),         # under weight
        ("طارق عبد الحميد زيدان", "O+", "أسيوط", 67, 82, 14.4, 500, 22),   # over age
        ("شيماء ناصر العوضي", "AB+", "الجيزة", 29, 70, 13.6, 110, 5),
        ("محمود رضا الشناوي", "O-", "الغربية", 36, 84, 15.2, 280, 10),
        ("لينا عمرو الشاذلي", "B-", "الإسكندرية", 25, 60, 13.2, 190, 4),
    ]
    for name, btype, gov, age, weight, hb, last, count in donors:
        store.add_donor(
            name=name, blood_type=btype, governorate=gov, age=age,
            weight_kg=weight, hemoglobin=hb,
            phone="0100" + str(1000000 + store._next_donor_id * 137)[:7],
            last_donation_date=days_ago(last) if last is not None else None,
            donations_count=count)

    # blood type, governorate, hospital, collected days ago
    units = [
        # O- : a single unit — critical, the silent stock-out this solves
        ("O-", "القاهرة", "القصر العيني", 12),
        ("O+", "القاهرة", "القصر العيني", 4),
        ("O+", "القاهرة", "معهد ناصر", 9),
        ("O+", "الجيزة", "مستشفى أم المصريين", 16),
        ("O+", "الدقهلية", "مستشفى المنصورة الجامعي", 6),
        ("O+", "الإسكندرية", "المستشفى الميري الجامعي", 21),
        ("O+", "القاهرة", "مستشفى الدمرداش", 38),          # near expiry
        ("O+", "أسيوط", "مستشفى أسيوط الجامعي", 13),
        ("A+", "القاهرة", "القصر العيني", 3),
        ("A+", "الجيزة", "معهد القلب القومي", 8),
        ("A+", "الدقهلية", "مستشفى المنصورة الجامعي", 11),
        ("A+", "القاهرة", "مستشفى الدمرداش", 19),
        ("A+", "الإسكندرية", "المستشفى الميري الجامعي", 26),
        ("A+", "المنوفية", "مستشفى شبين الكوم الجامعي", 33),
        ("A+", "القاهرة", "معهد ناصر", 40),                # near expiry
        ("A-", "القاهرة", "القصر العيني", 7),
        ("A-", "الإسكندرية", "المستشفى الميري الجامعي", 18),
        ("A-", "الجيزة", "مستشفى أم المصريين", 29),
        ("B+", "القاهرة", "مستشفى الدمرداش", 5),
        ("B+", "الدقهلية", "مستشفى المنصورة الجامعي", 14),
        ("B+", "أسيوط", "مستشفى أسيوط الجامعي", 22),
        ("B+", "القاهرة", "معهد ناصر", 36),                # near expiry
        ("B+", "الغربية", "مستشفى طنطا الجامعي", 10),
        ("B+", "الجيزة", "معهد القلب القومي", 17),
        ("B-", "الجيزة", "مستشفى أم المصريين", 15),
        ("B-", "الإسكندرية", "المستشفى الميري الجامعي", 31),
        ("AB+", "القاهرة", "القصر العيني", 6),
        ("AB+", "الجيزة", "معهد القلب القومي", 20),
        ("AB+", "الدقهلية", "مستشفى المنصورة الجامعي", 28),
        ("AB+", "القاهرة", "مستشفى الدمرداش", 41),         # expires tomorrow
        ("AB-", "الدقهلية", "مستشفى المنصورة الجامعي", 24),
        # One unit nobody noticed in time — already expired
        ("B+", "القاهرة", "معهد ناصر", 50),
    ]
    for btype, gov, hospital, collected in units:
        store.add_unit(btype, gov, hospital, days_ago(collected))
    store.expire_units(today)

    requests = [
        # hospital, governorate, type, units, urgency, patient, notes, created days ago
        ("القصر العيني", "القاهرة", "O-", 3, "حرج", "حالة نزيف — غرفة العمليات",
         "حادث طريق، المريض في العمليات الآن", 0),
        ("مستشفى المنصورة الجامعي", "الدقهلية", "A+", 4, "عاجل",
         "جراحة قلب مفتوح", "العملية بكرة الصبح", 1),
        ("المستشفى الميري الجامعي", "الإسكندرية", "B-", 2, "عاجل",
         "أنيميا حادة", "", 1),
        ("معهد ناصر", "القاهرة", "AB+", 2, "عادي",
         "علاج كيماوي — جلسة مجدولة", "", 2),
        ("مستشفى أسيوط الجامعي", "أسيوط", "O+", 5, "عاجل",
         "قسم الطوارئ", "مخزون الطوارئ بيقل بسرعة", 0),
    ]
    for hospital, gov, btype, needed, urgency, patient, notes, created in requests:
        store.create_request(
            hospital=hospital, governorate=gov, blood_type=btype,
            units_needed=needed, urgency=urgency, patient_name=patient,
            notes=notes, created_date=days_ago(created))

    return store
