"""HTTP server + Arabic RTL dashboard. Standard library only."""

import json
import re
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .core import BLOOD_TYPES, compatibility_matrix
from .data import create_seed_store

STORE = create_seed_store()


def _today():
    return date.today()


class Handler(BaseHTTPRequestHandler):
    store = STORE  # tests swap this with a fresh seed store

    # ----- helpers -------------------------------------------------------
    def log_message(self, *args):  # keep the console quiet
        pass

    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html):
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    # ----- GET -----------------------------------------------------------
    def do_GET(self):
        path = self.path.split("?")[0]
        store, today = self.store, _today()
        try:
            if path == "/":
                self._send_html(DASHBOARD_HTML)
            elif path == "/api/stats":
                self._send_json(store.stats(today))
            elif path == "/api/inventory":
                self._send_json({"inventory": store.inventory(today)})
            elif path == "/api/donors":
                self._send_json({"donors": [d.to_dict(today)
                                           for d in store.donors]})
            elif path == "/api/units":
                self._send_json({"units": [u.to_dict(today)
                                           for u in store.units]})
            elif path == "/api/requests":
                self._send_json({"requests": [r.to_dict()
                                              for r in store.sorted_requests()]})
            elif path == "/api/compatibility":
                self._send_json({"types": BLOOD_TYPES,
                                 "matrix": compatibility_matrix()})
            else:
                match = re.fullmatch(r"/api/requests/(\d+)/matches", path)
                if match:
                    request = store.get_request(int(match.group(1)))
                    donors = store.find_matching_donors(request, today)
                    self._send_json({
                        "request": request.to_dict(),
                        "matches": [d.to_dict(today) for d in donors],
                    })
                else:
                    self._send_json({"error": "المسار غير موجود"}, 404)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, 400)

    # ----- POST ----------------------------------------------------------
    def do_POST(self):
        path = self.path.split("?")[0]
        store, today = self.store, _today()
        try:
            data = self._read_json()
            if path == "/api/donors":
                donor = store.add_donor(
                    name=data.get("name", ""),
                    blood_type=data.get("blood_type", ""),
                    governorate=data.get("governorate", ""),
                    age=data.get("age", 0),
                    weight_kg=data.get("weight_kg", 0),
                    hemoglobin=data.get("hemoglobin"),
                    phone=data.get("phone", ""))
                self._send_json({"donor": donor.to_dict(today),
                                 "message": "تمت إضافة المتبرع بنجاح"}, 201)
            elif path == "/api/requests":
                request = store.create_request(
                    hospital=data.get("hospital", ""),
                    governorate=data.get("governorate", ""),
                    blood_type=data.get("blood_type", ""),
                    units_needed=data.get("units_needed", 0),
                    urgency=data.get("urgency", "عادي"),
                    patient_name=data.get("patient_name", ""),
                    notes=data.get("notes", ""))
                self._send_json({"request": request.to_dict(),
                                 "message": "تم إنشاء طلب الدم"}, 201)
            elif path == "/api/donations":
                unit = store.record_donation(
                    donor_id=data.get("donor_id"),
                    hospital=data.get("hospital", ""), today=today)
                self._send_json({
                    "unit": unit.to_dict(today),
                    "message": "شكرًا! تم تسجيل التبرع وإضافة وحدة جديدة للمخزون",
                }, 201)
            else:
                match = re.fullmatch(r"/api/requests/(\d+)/allocate", path)
                if match:
                    request_id = int(match.group(1))
                    allocated = store.allocate(request_id, today)
                    request = store.get_request(request_id)
                    if allocated:
                        message = (f"تم تخصيص {len(allocated)} وحدة "
                                   f"(الأقرب لانتهاء الصلاحية أولًا)")
                    else:
                        message = "لا توجد وحدات متوافقة متاحة حاليًا"
                    self._send_json({
                        "allocated": [u.to_dict(today) for u in allocated],
                        "request": request.to_dict(),
                        "message": message,
                    })
                else:
                    self._send_json({"error": "المسار غير موجود"}, 404)
        except (ValueError, TypeError, KeyError) as exc:
            self._send_json({"error": str(exc)}, 400)


def make_server(port=8000, store=None):
    handler = type("BoundHandler", (Handler,), {})
    handler.store = store if store is not None else STORE
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


def run(port=8000):
    server = make_server(port)
    print(f"قطرة شغالة على http://localhost:{port} — Ctrl+C للإيقاف")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>قطرة — تنسيق التبرع بالدم</title>
<style>
  :root{--red:#c0392b;--red-dark:#922b21;--ink:#22252a;--muted:#6b7280;
        --bg:#f6f4f2;--card:#fff;--line:#e8e2de;--ok:#1e8449;--warn:#d4820a}
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
       font-family:"Segoe UI",Tahoma,Arial,sans-serif}
  header{background:linear-gradient(135deg,var(--red-dark),var(--red));
         color:#fff;padding:26px 20px}
  header h1{margin:0;font-size:34px}
  header p{margin:6px 0 0;opacity:.92}
  main{max-width:1180px;margin:0 auto;padding:20px 16px 48px}
  .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));
         gap:14px;margin-bottom:20px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:14px;
        padding:16px;box-shadow:0 1px 4px rgba(0,0,0,.05)}
  .card .num{font-size:32px;font-weight:800;color:var(--red)}
  .card .label{color:var(--muted);margin-top:4px}
  section{background:var(--card);border:1px solid var(--line);border-radius:14px;
          padding:18px;margin-bottom:20px;box-shadow:0 1px 4px rgba(0,0,0,.05)}
  section h2{margin:0 0 14px;font-size:20px}
  .inv{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:12px}
  .inv .cell{border:1px solid var(--line);border-radius:12px;padding:12px;text-align:center}
  .inv .cell.critical{border-color:var(--red);background:#fdf0ef}
  .inv .cell.low{border-color:var(--warn);background:#fef7ec}
  .badge{display:inline-block;background:var(--red);color:#fff;font-weight:700;
         border-radius:999px;padding:2px 12px;direction:ltr}
  .inv .count{font-size:28px;font-weight:800;margin:8px 0 2px}
  .bar-row{display:grid;grid-template-columns:52px 1fr 34px;align-items:center;
           gap:10px;margin:7px 0}
  .bar-track{background:#f0e9e6;border-radius:999px;height:16px;overflow:hidden}
  .bar-fill{background:linear-gradient(90deg,var(--red-dark),var(--red));
            height:100%;border-radius:999px;transition:width .4s}
  table{width:100%;border-collapse:collapse;font-size:14px}
  th,td{padding:8px 6px;border-bottom:1px solid var(--line);text-align:right;
        vertical-align:top}
  th{color:var(--muted);font-weight:700}
  .pill{display:inline-block;border-radius:999px;padding:1px 10px;font-size:12px;
        font-weight:700}
  .pill.ok{background:#e8f6ee;color:var(--ok)}
  .pill.no{background:#fdecea;color:var(--red)}
  .pill.crit{background:var(--red);color:#fff}
  .pill.urgent{background:#fdebd0;color:var(--warn)}
  .pill.normal{background:#eef1f4;color:var(--muted)}
  .req{border:1px solid var(--line);border-radius:12px;padding:14px;margin-bottom:12px}
  .req .head{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
  .req .meta{color:var(--muted);margin:6px 0}
  button{background:var(--red);color:#fff;border:0;border-radius:9px;
         padding:8px 16px;font:inherit;font-weight:700;cursor:pointer}
  button:hover{background:var(--red-dark)}
  button.ghost{background:#fff;color:var(--red);border:1px solid var(--red)}
  .grid2{display:grid;grid-template-columns:1fr 1fr;gap:20px}
  @media(max-width:820px){.grid2{grid-template-columns:1fr}}
  form label{display:block;margin:10px 0 4px;color:var(--muted);font-size:14px}
  form input,form select{width:100%;padding:9px;border:1px solid var(--line);
        border-radius:9px;font:inherit;background:#fff}
  form button{margin-top:14px;width:100%}
  .alert{background:#fdf0ef;border:1px solid var(--red);color:var(--red-dark);
         border-radius:12px;padding:12px 16px;margin-bottom:20px;font-weight:700}
  .matrix td,.matrix th{text-align:center}
  .matrix .yes{color:var(--ok);font-weight:800}
  .matrix .nope{color:#d5d8dc}
  #toast{position:fixed;bottom:22px;inset-inline-start:50%;transform:translateX(50%);
         background:var(--ink);color:#fff;padding:12px 22px;border-radius:999px;
         opacity:0;pointer-events:none;transition:opacity .3s;z-index:9;
         max-width:92vw;text-align:center}
  #toast.show{opacity:1}
  .matches{margin-top:10px;background:#faf7f5;border-radius:10px;padding:10px 14px}
  .small{color:var(--muted);font-size:13px}
  .scroll{overflow-x:auto}
</style>
</head>
<body>
<header>
  <h1>🩸 قطرة</h1>
  <p>كل قطرة دم توصل لمريضها في وقتها — تنسيق التبرع بالدم بين المستشفيات والمتبرعين في مصر</p>
</header>
<main>
  <div id="alert"></div>
  <div class="cards" id="stat-cards"></div>

  <section>
    <h2>مخزون الدم حسب الفصيلة</h2>
    <div class="inv" id="inventory"></div>
    <h3 style="margin:20px 0 8px">المخزون المتاح</h3>
    <div id="chart"></div>
    <p class="small">تنبيه: ٥ وحدات أو أقل = مخزون منخفض، وحدتان أو أقل = حرج.
       وحدات كرات الدم الحمراء صالحة ٤٢ يوم من يوم التبرع.</p>
  </section>

  <section>
    <h2>طلبات الدم المفتوحة</h2>
    <div id="requests"></div>
  </section>

  <div class="grid2">
    <section>
      <h2>تسجيل متبرع جديد</h2>
      <form id="donor-form">
        <label>الاسم</label><input name="name" required>
        <label>فصيلة الدم</label><select name="blood_type" class="types"></select>
        <label>المحافظة</label><input name="governorate" required placeholder="مثال: القاهرة">
        <label>السن</label><input name="age" type="number" min="1" required>
        <label>الوزن (كجم)</label><input name="weight_kg" type="number" step="0.1" required>
        <label>الهيموجلوبين (جم/دل) — اختياري</label>
        <input name="hemoglobin" type="number" step="0.1">
        <label>رقم الموبايل — اختياري</label><input name="phone">
        <button type="submit">إضافة المتبرع</button>
      </form>
    </section>
    <section>
      <h2>طلب دم جديد + تسجيل تبرع</h2>
      <form id="request-form">
        <label>المستشفى</label><input name="hospital" required placeholder="مثال: القصر العيني">
        <label>المحافظة</label><input name="governorate" required>
        <label>فصيلة الدم المطلوبة</label><select name="blood_type" class="types"></select>
        <label>عدد الوحدات</label><input name="units_needed" type="number" min="1" required>
        <label>درجة الإلحاح</label>
        <select name="urgency"><option>حرج</option><option>عاجل</option>
          <option selected>عادي</option></select>
        <label>الحالة / المريض</label><input name="patient_name">
        <button type="submit">إنشاء الطلب</button>
      </form>
      <form id="donation-form">
        <label>تسجيل تبرع من متبرع مؤهل</label>
        <select name="donor_id" id="donation-donor"></select>
        <button type="submit">تسجيل التبرع وإضافة وحدة للمخزون</button>
      </form>
    </section>
  </div>

  <section>
    <h2>المتبرعون وحالة الأهلية</h2>
    <div class="scroll"><table>
      <thead><tr><th>الاسم</th><th>الفصيلة</th><th>المحافظة</th><th>السن</th>
      <th>مرات التبرع</th><th>آخر تبرع</th><th>الأهلية</th></tr></thead>
      <tbody id="donors"></tbody>
    </table></div>
    <p class="small">الأهلية: سن ١٨–٦٥، وزن ٥٠ كجم على الأقل، هيموجلوبين ١٢٫٥ على الأقل،
       و٩٠ يوم على الأقل من آخر تبرع.</p>
  </section>

  <section>
    <h2>جدول توافق فصائل الدم</h2>
    <p class="small">الصف = المتبرع، العمود = المريض. فصيلة O- تعطي الكل،
       وفصيلة AB+ تستقبل من الكل.</p>
    <div class="scroll" id="matrix"></div>
  </section>
</main>
<div id="toast"></div>

<script>
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g,
  c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const TYPES = ["O-","O+","A-","A+","B-","B+","AB-","AB+"];
document.querySelectorAll("select.types").forEach(sel =>
  sel.innerHTML = TYPES.map(t => `<option>${t}</option>`).join(""));

function toast(msg){
  const el = $("#toast"); el.textContent = msg; el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 3400);
}
async function api(path, options){
  const res = await fetch(path, options);
  const data = await res.json();
  if(!res.ok) throw new Error(data.error || "حدث خطأ غير متوقع");
  return data;
}
const post = (path, body) => api(path, {method:"POST",
  headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});

async function refresh(){
  const [stats, inv, donors, requests, compat] = await Promise.all([
    api("/api/stats"), api("/api/inventory"), api("/api/donors"),
    api("/api/requests"), api("/api/compatibility")]);

  $("#alert").innerHTML = stats.critical_types.length
    ? `<div class="alert">⚠️ تنبيه حرج: مخزون فصيلة ${stats.critical_types.join(" و ")}
       وصل لحد الخطر — محتاجين متبرعين فورًا.</div>` : "";

  const cards = [
    [stats.available_units, "وحدة دم متاحة"],
    [stats.eligible_donors + " / " + stats.total_donors, "متبرع مؤهل الآن"],
    [stats.open_requests, "طلب مفتوح (" + stats.units_needed_open + " وحدة مطلوبة)"],
    [stats.critical_requests, "طلب حرج"],
    [stats.near_expiry_units, "وحدة قربت تنتهي صلاحيتها"],
    [stats.expired_units, "وحدة انتهت صلاحيتها"],
  ];
  $("#stat-cards").innerHTML = cards.map(([n,l]) =>
    `<div class="card"><div class="num">${n}</div><div class="label">${l}</div></div>`).join("");

  $("#inventory").innerHTML = inv.inventory.map(row => `
    <div class="cell ${row.level==="حرج"?"critical":row.level==="منخفض"?"low":""}">
      <span class="badge">${row.blood_type}</span>
      <div class="count">${row.units}</div>
      <div>${row.level}${row.near_expiry ? " · " + row.near_expiry + " قربت تنتهي" : ""}</div>
    </div>`).join("");

  const max = Math.max(1, ...inv.inventory.map(r => r.units));
  $("#chart").innerHTML = inv.inventory.map(row => `
    <div class="bar-row"><span class="badge">${row.blood_type}</span>
      <div class="bar-track"><div class="bar-fill"
        style="width:${row.units / max * 100}%"></div></div>
      <span>${row.units}</span></div>`).join("");

  $("#requests").innerHTML = requests.requests.map(r => `
    <div class="req">
      <div class="head">
        <span class="badge">${r.blood_type}</span>
        <strong>${esc(r.hospital)} — ${esc(r.governorate)}</strong>
        <span class="pill ${r.urgency==="حرج"?"crit":r.urgency==="عاجل"?"urgent":"normal"}">${r.urgency}</span>
        <span class="pill ${r.status==="fulfilled"?"ok":"no"}">${r.status_ar}</span>
      </div>
      <div class="meta">${esc(r.patient_name)} ${r.notes ? "· " + esc(r.notes) : ""}
        · المطلوب ${r.units_needed} وحدة، تم تخصيص ${r.units_fulfilled}،
        الباقي ${r.units_remaining} · من ${r.created_date}</div>
      ${r.status !== "fulfilled" ? `
        <button class="ghost" onclick="showMatches(${r.id})">ابحث عن متبرعين متوافقين</button>
        <button onclick="allocate(${r.id})">خصّص وحدات من المخزون</button>` : ""}
      <div id="matches-${r.id}"></div>
    </div>`).join("") || "<p>لا توجد طلبات.</p>";

  $("#donors").innerHTML = donors.donors.map(d => `
    <tr><td>${esc(d.name)}</td><td><span class="badge">${d.blood_type}</span></td>
    <td>${esc(d.governorate)}</td><td>${d.age}</td><td>${d.donations_count}</td>
    <td>${d.last_donation_date ? d.last_donation_date +
        " (من " + d.days_since_last_donation + " يوم)" : "لم يتبرع بعد"}</td>
    <td>${d.eligible ? '<span class="pill ok">مؤهل</span>'
      : '<span class="pill no">غير مؤهل</span><div class="small">' +
        esc(d.eligibility_reasons.join("؛ ")) + "</div>"}</td></tr>`).join("");

  $("#donation-donor").innerHTML = donors.donors.filter(d => d.eligible)
    .map(d => `<option value="${d.id}">${esc(d.name)} — ${d.blood_type} — ${esc(d.governorate)}</option>`)
    .join("");

  $("#matrix").innerHTML = `<table class="matrix"><thead><tr>
    <th>المتبرع ↓ / المريض ←</th>${compat.types.map(t=>`<th>${t}</th>`).join("")}
    </tr></thead><tbody>${compat.types.map(donor => `<tr>
      <th><span class="badge">${donor}</span></th>
      ${compat.types.map(rec => compat.matrix[donor][rec]
        ? '<td class="yes">✓</td>' : '<td class="nope">—</td>').join("")}
      </tr>`).join("")}</tbody></table>`;
}

async function showMatches(id){
  try{
    const data = await api(`/api/requests/${id}/matches`);
    $("#matches-" + id).innerHTML = `<div class="matches">
      <strong>متبرعون متوافقون ومؤهلون (${data.matches.length})</strong>
      <div class="small">نفس المحافظة أولًا، ثم نفس الفصيلة، ومتبرعو O- في الآخر
        عشان نحافظ على المخزون النادر.</div>
      ${data.matches.map(d => `<div>• ${esc(d.name)} —
        <span class="badge">${d.blood_type}</span> ${esc(d.governorate)}
        · تبرع ${d.donations_count} مرة</div>`).join("")
        || "<div>لا يوجد متبرع متوافق مؤهل حاليًا — شارك الطلب فورًا.</div>"}
      </div>`;
  }catch(e){ toast(e.message); }
}
async function allocate(id){
  try{
    const data = await post(`/api/requests/${id}/allocate`, {});
    toast(data.message); await refresh();
  }catch(e){ toast(e.message); }
}
function formData(form){
  const out = {};
  new FormData(form).forEach((v,k) => out[k] = v);
  return out;
}
$("#donor-form").addEventListener("submit", async e => {
  e.preventDefault();
  const d = formData(e.target);
  d.age = Number(d.age); d.weight_kg = Number(d.weight_kg);
  d.hemoglobin = d.hemoglobin === "" ? null : Number(d.hemoglobin);
  try{ const r = await post("/api/donors", d); toast(r.message);
       e.target.reset(); await refresh(); }
  catch(err){ toast(err.message); }
});
$("#request-form").addEventListener("submit", async e => {
  e.preventDefault();
  const d = formData(e.target); d.units_needed = Number(d.units_needed);
  try{ const r = await post("/api/requests", d); toast(r.message);
       e.target.reset(); await refresh(); }
  catch(err){ toast(err.message); }
});
$("#donation-form").addEventListener("submit", async e => {
  e.preventDefault();
  try{ const r = await post("/api/donations",
         {donor_id:Number(formData(e.target).donor_id)});
       toast(r.message); await refresh(); }
  catch(err){ toast(err.message); }
});
refresh().catch(e => toast(e.message));
</script>
</body>
</html>
"""
