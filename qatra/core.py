"""Core logic for Qatra — blood donation coordination.

Pure Python, standard library only. No web code lives here so every rule
(compatibility, eligibility, expiry, matching, allocation) can be unit
tested on its own.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import date, timedelta
from typing import Optional

BLOOD_TYPES = ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"]

# Donor type -> recipient types it can safely give red blood cells to.
COMPATIBILITY = {
    "O-": ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"],
    "O+": ["O+", "A+", "B+", "AB+"],
    "A-": ["A-", "A+", "AB-", "AB+"],
    "A+": ["A+", "AB+"],
    "B-": ["B-", "B+", "AB-", "AB+"],
    "B+": ["B+", "AB+"],
    "AB-": ["AB-", "AB+"],
    "AB+": ["AB+"],
}

# Eligibility rules (whole-blood donation).
MIN_AGE = 18
MAX_AGE = 65
MIN_WEIGHT_KG = 50.0
MIN_DAYS_BETWEEN_DONATIONS = 90
MIN_HEMOGLOBIN = 12.5  # g/dL

# Red blood cell shelf life and inventory thresholds.
RBC_SHELF_LIFE_DAYS = 42
NEAR_EXPIRY_DAYS = 7
CRITICAL_THRESHOLD = 2   # <= 2 units  -> حرج
LOW_THRESHOLD = 5        # <= 5 units  -> منخفض

URGENCIES = ["حرج", "عاجل", "عادي"]
URGENCY_RANK = {"حرج": 0, "عاجل": 1, "عادي": 2}


def _check_type(blood_type):
    if blood_type not in BLOOD_TYPES:
        raise ValueError(f"فصيلة دم غير معروفة: {blood_type}")


def can_donate_to(donor_type, recipient_type):
    """True if a donor of `donor_type` can give RBCs to `recipient_type`."""
    _check_type(donor_type)
    _check_type(recipient_type)
    return recipient_type in COMPATIBILITY[donor_type]


def compatible_donor_types(recipient_type):
    """All donor types that can give to `recipient_type`, exact type first."""
    _check_type(recipient_type)
    donors = [t for t in BLOOD_TYPES if recipient_type in COMPATIBILITY[t]]
    donors.sort(key=lambda t: 0 if t == recipient_type else 1)
    return donors


def compatibility_matrix():
    """{donor: {recipient: bool}} for every pair — used by the dashboard."""
    return {
        donor: {recipient: recipient in COMPATIBILITY[donor]
                for recipient in BLOOD_TYPES}
        for donor in BLOOD_TYPES
    }


@dataclass
class Donor:
    id: int
    name: str
    blood_type: str
    governorate: str
    age: int
    weight_kg: float
    hemoglobin: Optional[float] = None
    phone: str = ""
    last_donation_date: Optional[date] = None
    donations_count: int = 0

    def eligibility(self, today=None):
        """Return (eligible: bool, reasons: list[str] in Arabic)."""
        today = today or date.today()
        reasons = []
        if self.age < MIN_AGE:
            reasons.append(f"السن أقل من {MIN_AGE} سنة")
        elif self.age > MAX_AGE:
            reasons.append(f"السن أكبر من {MAX_AGE} سنة")
        if self.weight_kg < MIN_WEIGHT_KG:
            reasons.append(f"الوزن أقل من {int(MIN_WEIGHT_KG)} كجم")
        if self.hemoglobin is not None and self.hemoglobin < MIN_HEMOGLOBIN:
            reasons.append(f"الهيموجلوبين أقل من {MIN_HEMOGLOBIN} جم/دل")
        if self.last_donation_date is not None:
            days = (today - self.last_donation_date).days
            if days < MIN_DAYS_BETWEEN_DONATIONS:
                remaining = MIN_DAYS_BETWEEN_DONATIONS - days
                reasons.append(
                    f"آخر تبرع من {days} يوم — باقي {remaining} يوم على الأهلية")
        return (len(reasons) == 0, reasons)

    def is_eligible(self, today=None):
        return self.eligibility(today)[0]

    def days_since_last_donation(self, today=None):
        if self.last_donation_date is None:
            return None
        return ((today or date.today()) - self.last_donation_date).days

    def to_dict(self, today=None):
        today = today or date.today()
        eligible, reasons = self.eligibility(today)
        data = asdict(self)
        data["last_donation_date"] = (
            self.last_donation_date.isoformat()
            if self.last_donation_date else None)
        data["eligible"] = eligible
        data["eligibility_reasons"] = reasons
        data["days_since_last_donation"] = self.days_since_last_donation(today)
        return data


@dataclass
class BloodUnit:
    id: int
    blood_type: str
    governorate: str
    hospital: str
    collected_date: date
    status: str = "available"  # available | allocated | expired
    donor_id: Optional[int] = None

    @property
    def expiry_date(self):
        return self.collected_date + timedelta(days=RBC_SHELF_LIFE_DAYS)

    def days_to_expiry(self, today=None):
        return (self.expiry_date - (today or date.today())).days

    def is_expired(self, today=None):
        return self.days_to_expiry(today) < 0

    def is_near_expiry(self, today=None):
        days = self.days_to_expiry(today)
        return 0 <= days <= NEAR_EXPIRY_DAYS

    def is_usable(self, today=None):
        return self.status == "available" and not self.is_expired(today)

    def to_dict(self, today=None):
        today = today or date.today()
        return {
            "id": self.id,
            "blood_type": self.blood_type,
            "governorate": self.governorate,
            "hospital": self.hospital,
            "collected_date": self.collected_date.isoformat(),
            "expiry_date": self.expiry_date.isoformat(),
            "days_to_expiry": self.days_to_expiry(today),
            "near_expiry": self.is_near_expiry(today),
            "expired": self.is_expired(today),
            "status": self.status,
            "donor_id": self.donor_id,
        }


@dataclass
class BloodRequest:
    id: int
    hospital: str
    governorate: str
    blood_type: str
    units_needed: int
    urgency: str = "عادي"  # حرج | عاجل | عادي
    patient_name: str = ""
    notes: str = ""
    units_fulfilled: int = 0
    created_date: date = field(default_factory=date.today)

    @property
    def units_remaining(self):
        return max(0, self.units_needed - self.units_fulfilled)

    @property
    def status(self):
        if self.units_fulfilled >= self.units_needed:
            return "fulfilled"
        if self.units_fulfilled > 0:
            return "partial"
        return "open"

    @property
    def status_ar(self):
        return {"open": "مفتوح", "partial": "تم جزئيًا",
                "fulfilled": "اكتمل"}[self.status]

    def to_dict(self):
        data = asdict(self)
        data["created_date"] = self.created_date.isoformat()
        data["units_remaining"] = self.units_remaining
        data["status"] = self.status
        data["status_ar"] = self.status_ar
        return data


def inventory_level(count):
    """Arabic level label for a stock count of one blood type."""
    if count <= CRITICAL_THRESHOLD:
        return "حرج"
    if count <= LOW_THRESHOLD:
        return "منخفض"
    return "جيد"


class Store:
    """In-memory store holding donors, units and requests."""

    def __init__(self):
        self.donors = []
        self.units = []
        self.requests = []
        self._next_donor_id = 1
        self._next_unit_id = 1
        self._next_request_id = 1

    # ----- donors -------------------------------------------------------
    def add_donor(self, name, blood_type, governorate, age, weight_kg,
                  hemoglobin=None, phone="", last_donation_date=None,
                  donations_count=0):
        _check_type(blood_type)
        if not str(name).strip():
            raise ValueError("اسم المتبرع مطلوب")
        if not str(governorate).strip():
            raise ValueError("المحافظة مطلوبة")
        donor = Donor(
            id=self._next_donor_id, name=str(name).strip(),
            blood_type=blood_type, governorate=str(governorate).strip(),
            age=int(age), weight_kg=float(weight_kg),
            hemoglobin=(None if hemoglobin in (None, "")
                        else float(hemoglobin)),
            phone=str(phone or ""), last_donation_date=last_donation_date,
            donations_count=int(donations_count))
        self._next_donor_id += 1
        self.donors.append(donor)
        return donor

    def get_donor(self, donor_id):
        for donor in self.donors:
            if donor.id == int(donor_id):
                return donor
        raise ValueError(f"لا يوجد متبرع برقم {donor_id}")

    # ----- units / donations --------------------------------------------
    def add_unit(self, blood_type, governorate, hospital, collected_date,
                 donor_id=None, status="available"):
        _check_type(blood_type)
        unit = BloodUnit(
            id=self._next_unit_id, blood_type=blood_type,
            governorate=governorate, hospital=hospital,
            collected_date=collected_date, status=status, donor_id=donor_id)
        self._next_unit_id += 1
        self.units.append(unit)
        return unit

    def record_donation(self, donor_id, hospital="", today=None):
        """Record a donation: eligibility check, new unit (42-day expiry),
        and the donor's last-donation date moves to today."""
        today = today or date.today()
        donor = self.get_donor(donor_id)
        eligible, reasons = donor.eligibility(today)
        if not eligible:
            raise ValueError("المتبرع غير مؤهل حاليًا: " + "؛ ".join(reasons))
        unit = self.add_unit(
            blood_type=donor.blood_type, governorate=donor.governorate,
            hospital=hospital or "بنك دم " + donor.governorate,
            collected_date=today, donor_id=donor.id)
        donor.last_donation_date = today
        donor.donations_count += 1
        return unit

    def expire_units(self, today=None):
        """Mark every available-but-expired unit as expired. Returns count."""
        today = today or date.today()
        count = 0
        for unit in self.units:
            if unit.status == "available" and unit.is_expired(today):
                unit.status = "expired"
                count += 1
        return count

    # ----- requests ------------------------------------------------------
    def create_request(self, hospital, governorate, blood_type, units_needed,
                       urgency="عادي", patient_name="", notes="",
                       created_date=None):
        _check_type(blood_type)
        if urgency not in URGENCIES:
            raise ValueError(f"درجة إلحاح غير معروفة: {urgency}")
        if int(units_needed) < 1:
            raise ValueError("عدد الوحدات المطلوبة يجب أن يكون 1 على الأقل")
        if not str(hospital).strip() or not str(governorate).strip():
            raise ValueError("المستشفى والمحافظة مطلوبان")
        request = BloodRequest(
            id=self._next_request_id, hospital=str(hospital).strip(),
            governorate=str(governorate).strip(), blood_type=blood_type,
            units_needed=int(units_needed), urgency=urgency,
            patient_name=str(patient_name or ""), notes=str(notes or ""),
            created_date=created_date or date.today())
        self._next_request_id += 1
        self.requests.append(request)
        return request

    def get_request(self, request_id):
        for request in self.requests:
            if request.id == int(request_id):
                return request
        raise ValueError(f"لا يوجد طلب برقم {request_id}")

    def sorted_requests(self):
        """Open first, most urgent first, then oldest first."""
        return sorted(
            self.requests,
            key=lambda r: (r.status == "fulfilled",
                           URGENCY_RANK[r.urgency], r.created_date, r.id))

    # ----- matching ------------------------------------------------------
    def find_matching_donors(self, request, today=None):
        """Eligible, compatible donors ranked for a request.

        Order: same governorate first, exact blood type before merely
        compatible, universal O- donors last (keep the rare stock for
        people who have no alternative), then longest-rested first.
        """
        today = today or date.today()
        matches = [
            d for d in self.donors
            if can_donate_to(d.blood_type, request.blood_type)
            and d.is_eligible(today)
        ]

        def rank(donor):
            rested = donor.days_since_last_donation(today)
            return (
                0 if donor.governorate == request.governorate else 1,
                0 if donor.blood_type == request.blood_type else 1,
                1 if donor.blood_type == "O-" else 0,
                -(rested if rested is not None else 10_000),
                -donor.donations_count,
                donor.id,
            )

        return sorted(matches, key=rank)

    # ----- allocation (FEFO) ---------------------------------------------
    def allocate(self, request_id, today=None):
        """Allocate compatible usable units to a request, FEFO order:
        earliest expiry first, so units are used before they are wasted.
        Partial allocation is allowed when stock is short."""
        today = today or date.today()
        request = self.get_request(request_id)
        if request.units_remaining == 0:
            return []
        candidates = [
            u for u in self.units
            if u.is_usable(today)
            and can_donate_to(u.blood_type, request.blood_type)
        ]
        candidates.sort(key=lambda u: (u.expiry_date, u.id))
        allocated = candidates[:request.units_remaining]
        for unit in allocated:
            unit.status = "allocated"
        request.units_fulfilled += len(allocated)
        return allocated

    # ----- inventory & stats ---------------------------------------------
    def inventory(self, today=None):
        """Per-type stock: count, level, near-expiry count, alert flag."""
        today = today or date.today()
        result = []
        for blood_type in BLOOD_TYPES:
            usable = [u for u in self.units
                      if u.blood_type == blood_type and u.is_usable(today)]
            result.append({
                "blood_type": blood_type,
                "units": len(usable),
                "level": inventory_level(len(usable)),
                "near_expiry": sum(1 for u in usable
                                   if u.is_near_expiry(today)),
                "alert": len(usable) <= LOW_THRESHOLD,
            })
        return result

    def stats(self, today=None):
        today = today or date.today()
        usable = [u for u in self.units if u.is_usable(today)]
        open_requests = [r for r in self.requests if r.status != "fulfilled"]
        return {
            "total_donors": len(self.donors),
            "eligible_donors": sum(1 for d in self.donors
                                   if d.is_eligible(today)),
            "available_units": len(usable),
            "near_expiry_units": sum(1 for u in usable
                                     if u.is_near_expiry(today)),
            "expired_units": sum(1 for u in self.units
                                 if u.status == "expired"
                                 or (u.status == "available"
                                     and u.is_expired(today))),
            "open_requests": len(open_requests),
            "critical_requests": sum(1 for r in open_requests
                                     if r.urgency == "حرج"),
            "units_needed_open": sum(r.units_remaining
                                     for r in open_requests),
            "critical_types": [row["blood_type"]
                               for row in self.inventory(today)
                               if row["level"] == "حرج"],
            "low_types": [row["blood_type"]
                          for row in self.inventory(today)
                          if row["level"] == "منخفض"],
        }
