# -*- coding: utf-8 -*-
"""تقارير داشبورد PDF بألوان ولوجو ITQAN. بتقرا صفوف اليومية بس، ومفيهاش أي تسجيل."""
import io
import os
import re
from datetime import datetime, timedelta

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, SimpleDocTemplate, Spacer, Table, TableStyle

HERE = os.path.dirname(os.path.abspath(__file__))
LOGO = os.path.join(HERE, "logo.png")
DEPT = "Accounting Department"
ORANGE = colors.HexColor("#F6AB11")
DARK = colors.HexColor("#4A4A4A")
GREY = colors.HexColor("#BDBDBD")
SOFT = colors.HexColor("#FEF4DC")
W = 523
EXPENSE_L1 = ("م_عموميه_واداريه", "م_البيع_والتوزيع", "تكاليف_النشاط", "م_تسويقيه", "الصدقات_والتبرعات", "م_تمويلية")
CUSTODY = ("العهد_المؤقتة", "العهد_المستديمة")


def font():
    if "ar" in pdfmetrics.getRegisteredFontNames():
        return
    for p in (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\tahoma.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if os.path.exists(p):
            pdfmetrics.registerFont(TTFont("ar", p))
            return
    raise RuntimeError("ملقتش خط عربي على الجهاز.")


def ar(text):
    import arabic_reshaper
    from bidi.algorithm import get_display
    return get_display(arabic_reshaper.reshape(str(text).replace("_", " ")))


def fit(text, width, size):
    """نص عربي متقسم على سطور حسب العرض."""
    lines, cur = [], ""
    for w in str(text).replace("_", " ").split():
        t = (cur + " " + w).strip()
        if cur and pdfmetrics.stringWidth(ar(t), "ar", size) > width:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return "\n".join(ar(x) for x in lines + [cur])


def num(x):
    try:
        return float(str(x).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def day_of(x):
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%b-%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(str(x).strip(), f).date()
        except ValueError:
            pass
    return None


def money(v):
    return f"{v:,.0f}"


class Header(Flowable):
    """اللوجو فوق شمال وتحته اسم الإدارة، والعنوان يمين."""

    def __init__(self, title, sub=""):
        super().__init__()
        self.title, self.sub, self.width, self.height = title, sub, W, 74

    def draw(self):
        c = self.canv
        if os.path.exists(LOGO):
            img = ImageReader(LOGO)
            iw, ih = img.getSize()
            h = 150 * ih / iw
            c.drawImage(img, 0, 72 - h, 150, h, mask="auto")
        c.setFillColor(DARK)
        c.setFont("ar", 11)
        c.drawCentredString(75, 14, ar(DEPT))
        c.setFont("ar", 18)
        c.drawRightString(W, 46, ar(self.title))
        c.setFont("ar", 10)
        c.drawRightString(W, 28, ar(self.sub))
        c.setFillColor(ORANGE)
        c.rect(0, 2, W, 3, stroke=0, fill=1)


class Cards(Flowable):
    """كروت الأرقام: (العنوان, القيمة, قيمة المقارنة أو None, اسم المقارنة)."""

    def __init__(self, items, per=3):
        super().__init__()
        self.items, self.per = items, per
        self.width, self.height = W, 66 * ((len(items) + per - 1) // per)

    def draw(self):
        c, gap = self.canv, 8
        w = (W - gap * (self.per - 1)) / self.per
        for i, (title, val, old, vs) in enumerate(self.items):
            x = W - (i % self.per + 1) * w - (i % self.per) * gap
            y = self.height - (i // self.per + 1) * 66 + 6
            c.setFillColor(SOFT)
            c.roundRect(x, y, w, 58, 7, stroke=0, fill=1)
            c.setFillColor(ORANGE)
            c.rect(x + w - 4, y + 8, 4, 42, stroke=0, fill=1)
            c.setFillColor(DARK)
            c.setFont("ar", 9)
            c.drawRightString(x + w - 11, y + 43, ar(title))
            c.setFont("ar", 16)
            c.drawRightString(x + w - 11, y + 22, money(val))
            if old is None:
                continue
            if old:
                pct = (val - old) / abs(old) * 100
                note = f"{'▲' if pct >= 0 else '▼'} {abs(pct):.0f}%  {vs}: {money(old)}"
            else:
                note = f"{vs}: 0"
            c.setFont("ar", 8)
            c.drawRightString(x + w - 11, y + 8, ar(note))


class Bars(Flowable):
    """أعمدة أفقية: [(الاسم, الحالي, السابق أو None)]."""

    def __init__(self, title, data, legend=("الحالي", "السابق")):
        super().__init__()
        self.title, self.data, self.legend = title, data[:12], legend
        self.two = any(d[2] is not None for d in self.data)
        self.step = 30 if self.two else 20
        self.width, self.height = W, 32 + self.step * max(1, len(self.data))

    def draw(self):
        c = self.canv
        top = self.height - 14
        c.setFillColor(DARK)
        c.setFont("ar", 12)
        c.drawRightString(W, top, ar(self.title))
        if self.two:
            for x, col, name in ((0, ORANGE, self.legend[0]), (90, GREY, self.legend[1])):
                c.setFillColor(col)
                c.rect(x, top, 8, 8, stroke=0, fill=1)
                c.setFillColor(DARK)
                c.setFont("ar", 8)
                c.drawString(x + 12, top + 1, ar(name))
        if not self.data:
            c.setFont("ar", 9)
            c.drawRightString(W, top - 20, ar("مفيش حركات"))
            return
        peak = max(max(abs(a), abs(b or 0)) for _, a, b in self.data) or 1
        right, span = W - 150, W - 230
        y = top - 8
        for name, a, b in self.data:
            y -= self.step
            c.setFillColor(DARK)
            c.setFont("ar", 9)
            label = str(name).strip()
            label = label if len(label) <= 28 else label[:27] + "…"
            c.drawRightString(W, y + self.step / 2 - 3, ar(label))
            pairs = [(a, ORANGE)] + ([(b or 0, GREY)] if self.two else [])
            for k, (v, col) in enumerate(pairs):
                yy = y + self.step - 14 - k * 11
                bw = span * abs(v) / peak
                c.setFillColor(col)
                c.rect(right - bw, yy, bw, 9, stroke=0, fill=1)
                c.setFillColor(DARK)
                c.setFont("ar", 8)
                c.drawRightString(right - bw - 4, yy + 1, money(v))


def table(head, rows, widths, total=None):
    """head و rows مكتوبين من الشمال لليمين."""
    data = [[fit(h, widths[i] - 8, 10) for i, h in enumerate(head)]]
    data += [[fit(x, widths[i] - 8, 9) if isinstance(x, str) else f"{x:,.0f}" for i, x in enumerate(r)] for r in rows]
    if total:
        data.append([fit(x, widths[i] - 8, 10) if isinstance(x, str) else f"{x:,.0f}" for i, x in enumerate(total)])
    t = Table(data, colWidths=widths, repeatRows=1)
    st = [("FONT", (0, 0), (-1, -1), "ar", 9, 13), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
          ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BACKGROUND", (0, 0), (-1, 0), DARK),
          ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("LINEBELOW", (0, 1), (-1, -1), 0.4, GREY),
          ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]
    if total:
        st.append(("BACKGROUND", (0, -1), (-1, -1), SOFT))
    t.setStyle(TableStyle(st))
    return t


def build(story):
    out = io.BytesIO()

    def foot(c, doc):
        c.setFont("ar", 8)
        c.setFillColor(DARK)
        c.drawCentredString(A4[0] / 2, 20, ar(f"ITQAN UPVC - {DEPT} - صفحة {doc.page}"))

    flow = []
    for x in story:
        flow += [x, Spacer(1, 12)]
    SimpleDocTemplate(out, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=30, bottomMargin=36,
                      title="ITQAN UPVC").build(flow, onFirstPage=foot, onLaterPages=foot)
    return out.getvalue()


def month_keys(today):
    prev = today.replace(day=1) - timedelta(days=1)
    return (today.year, today.month), (prev.year, prev.month)


# ---------------- تصنيف الحركات ----------------
def is_collection(r, sale_types):
    return r[5].strip() == "العملاء" and num(r[16]) > 0 and r[7].strip() not in sale_types \
        and r[3].strip().find(" تبع ") >= 0


def metrics(rows, days, sale_types):
    """أرقام مجموعة أيام."""
    m = dict.fromkeys(("col", "sales", "exp", "pur", "suppay", "cus", "n"), 0.0)
    entries = set()
    for r in rows:
        d = day_of(r[1])
        if d not in days:
            continue
        dr, cr, l1, l2, l4 = num(r[15]), num(r[16]), r[4].strip(), r[5].strip(), r[7].strip()
        entries.add((r[1], r[2], r[3]))
        if is_collection(r, sale_types):
            m["col"] += cr
        if l2 == "العملاء" and l4 == "قيمة المبيعات":
            m["sales"] += dr
        if l1 in EXPENSE_L1:
            m["exp"] += dr - cr
        if l2 == "المخزون":
            m["pur"] += dr
        if l2 == "الموردين" and l4 == "الدفعات":
            m["suppay"] += dr
        if r[6].strip() in CUSTODY:
            m["cus"] += dr
    m["n"] = len(entries)
    return m


def liquidity(rows):
    acc = {}
    for r in rows:
        if r[5].strip() in ("النقدية_بالخزينة", "النقدية_بالبنوك"):
            k = r[6].strip()
            acc[k] = acc.get(k, 0) + num(r[15]) - num(r[16])
    return {k: v for k, v in acc.items() if abs(v) >= 0.5}


def daily_report(rows, today, sale_types):
    font()
    yest = today - timedelta(days=1)
    a, b = metrics(rows, {today}, sale_types), metrics(rows, {yest}, sale_types)
    names = [("col", "تحصيلات العملاء"), ("sales", "عروض الأسعار / المبيعات"), ("exp", "المصروفات"),
             ("pur", "المشتريات"), ("suppay", "دفعات الموردين"), ("cus", "صرف العهد")]
    liq = liquidity(rows)
    today_rows = [r for r in rows if day_of(r[1]) == today and num(r[15]) > 0]
    story = [Header("تقرير اليوم", f"{today:%Y-%m-%d} مقارنة بأمس {yest:%Y-%m-%d}"),
             Cards([(n, a[k], b[k], "أمس") for k, n in names]),
             Cards([("إجمالي السيولة", sum(liq.values()), None, ""), ("عدد القيود النهارده", a["n"], b["n"], "أمس")], 2),
             Bars("النهارده مقارنة بأمس", [(n, a[k], b[k]) for k, n in names], ("النهارده", "أمس"))]
    if today_rows:
        story.append(table(["المبلغ", "البيان"], [[num(r[15]), r[3]] for r in today_rows], [90, 433]))
    return build(story)


# ---------------- توحيد الأسماء ----------------
def _key(s):
    s = re.sub(r"^\s*م\s*[/.]\s*", "", str(s))
    return re.sub(r"[أإآ]", "ا", s).replace("ة", "ه").replace("ى", "ي").replace(" ", "")


# ---------------- تقرير الفترة (نفس بيانات صفحة التقارير) ----------------
def period_report(d):
    font()
    kp = [(n, v, old, d["prev"]) for n, v, old, _ in d["kpis"]]
    story = [Header(f"{d['title']} {d['sub']}"[:55], f"من {d['f']} إلى {d['t']}"), Cards(kp, 2)]
    for c in d["cards"]:
        if not c["items"]:
            continue
        if c.get("type") == "bal":
            up, down = c["heads"]
            story.append(table(["آخر الفترة", down, up, "أول الفترة", "الحساب"],
                               [[x[4], x[3], x[2], x[1], x[0]] for x in c["items"]], [85, 85, 85, 85, 183]))
            continue
        if c.get("type") == "list":
            story.append(table(["المبلغ", "البيان", "التاريخ"], [[v, t, day] for day, t, v in c["items"]], [85, 373, 65]))
        else:
            story.append(Bars(c["title"], [(x[0], x[1], x[2] if len(x) > 2 else None) for x in c["items"]],
                              ("الفترة", d["prev"])))
    return build(story)


# ---------------- باقي التقارير ----------------
def list_report(title, data, today):
    """data = {الاسم: الرصيد}."""
    font()
    items = sorted(data.items(), key=lambda x: -abs(x[1]))
    total = sum(data.values())
    top = items[0] if items else ("-", 0)
    return build([Header(title, f"حتى {today:%Y-%m-%d}"),
                  Cards([("الإجمالي", total, None, ""), ("عدد الحسابات", len(items), None, ""),
                         (f"أكبر رصيد: {top[0].strip()[:20]}", top[1], None, "")]),
                  Bars("أكبر الأرصدة", [(k, v, None) for k, v in items]),
                  table(["الرصيد", "الحساب"], [[v, k] for k, v in items], [130, 393], total=[total, "الإجمالي"])])


def month_report(title, rows, today, kind):
    """kind = exp (مصروفات) أو sal (مبيعات)."""
    font()
    cur, prev = month_keys(today)
    sums = {cur: {}, prev: {}}
    for r in rows:
        d = day_of(r[1])
        if not d or (d.year, d.month) not in sums:
            continue
        if kind == "exp" and r[4].strip() in EXPENSE_L1:
            k, v = r[5].strip(), num(r[15]) - num(r[16])
        elif kind == "sal" and r[5].strip() == "العملاء" and r[7].strip() == "قيمة المبيعات":
            k, v = r[12].strip() or "غير محدد", num(r[15])
        else:
            continue
        box = sums[(d.year, d.month)]
        box[k] = box.get(k, 0) + v
    a, b = sums[cur], sums[prev]
    keys = sorted(set(a) | set(b), key=lambda k: -a.get(k, 0))
    ta, tb = sum(a.values()), sum(b.values())
    return build([Header(title, f"شهر {cur[1]}/{cur[0]} مقارنة بشهر {prev[1]}/{prev[0]}"),
                  Cards([("الشهر ده", ta, tb, "الشهر اللي فات"), ("الشهر اللي فات", tb, None, "")], 2),
                  Bars("المقارنة", [(k, a.get(k, 0), b.get(k, 0)) for k in keys], ("الشهر ده", "الشهر اللي فات")),
                  table(["الشهر اللي فات", "الشهر ده", "البند"], [[b.get(k, 0), a.get(k, 0), k] for k in keys],
                        [110, 110, 303], total=[tb, ta, "الإجمالي"])])


# ---------------- تكاليف العميل + كشف الحساب ----------------
def client_costs(rows, name, key):
    """كل تكلفة اتسجلت باسم العميل أو برقم مشروع من مشاريعه. key = دالة توحيد الأسماء."""
    n = key(name.strip())
    projects = {r[14].strip() for r in rows if r[14].strip() and (key(r[13]) == n or (r[5].strip() == "العملاء" and key(r[6]) == n))}
    others = {r[14].strip() for r in rows if r[14].strip() in projects
              and ((r[13].strip() and key(r[13]) != n) or (r[5].strip() == "العملاء" and key(r[6]) != n))}
    lines, cats = [], {}
    for r in rows:
        l1, l2 = r[4].strip(), r[5].strip()
        if not (l1 in EXPENSE_L1 or l2 == "المخزون"):
            continue
        mine = key(r[13]) == n or (not r[13].strip() and r[14].strip() in projects - others)
        v = num(r[15]) - num(r[16])
        if not mine or not v:
            continue
        item = next((x.strip() for x in (r[7], r[6], r[5]) if x.strip()), "أخرى").replace("_", " ")
        cats[item] = cats.get(item, 0) + v
        lines.append([r[1], item, r[3].strip(), round(v, 2)])
    lines.sort(key=lambda x: day_of(x[0]) or datetime.min.date())
    return {"total": round(sum(cats.values()), 2),
            "cats": [[k, round(v, 2)] for k, v in sorted(cats.items(), key=lambda x: -x[1])], "lines": lines}


def statement(title, st, today):
    font()
    paid = sum(v for k, v in st["sum"] if k == "المدفوع")
    period = f"من {st.get('f') or 'البداية'} إلى {st.get('t') or f'{today:%Y-%m-%d}'}"
    story = [Header(f"كشف حساب {title}"[:60], period)]
    costs = st.get("costs")
    if costs is not None:
        story.append(Cards([("إجمالي اللي دفعه", paid, None, ""), ("إجمالي التكاليف عليه", costs["total"], None, ""),
                            ("الفرق (المدفوع - التكاليف)", paid - costs["total"], None, ""),
                            (st["cap"], abs(st["bal"]), None, "")], 2))
    else:
        story.append(Cards([(st["cap"], abs(st["bal"]), None, "")], 1))
    rows = [[b, v, desc, label, d] for d, label, desc, v, b in st["r"]]
    if st.get("prev"):
        rows.insert(0, [st["prev"], "", "رصيد سابق", "", ""])
    story.append(table(["الباقي", "المبلغ", "البيان", "الحركة", "التاريخ"], rows, [80, 80, 195, 92, 76]))
    if st["sum"]:
        story.append(table(["المبلغ", "الإجمالي"], [[v, k] for k, v in st["sum"]], [150, 250]))
    if costs is not None:
        story.append(Bars("التكاليف حسب البند (كل الفترة)", [(k, v, None) for k, v in costs["cats"]]))
        if costs["lines"]:
            story.append(table(["المبلغ", "البيان", "البند", "التاريخ"],
                               [[v, desc, item, d] for d, item, desc, v in costs["lines"]],
                               [85, 225, 137, 76], total=[costs["total"], "", "إجمالي التكاليف", ""]))
    return build(story)
