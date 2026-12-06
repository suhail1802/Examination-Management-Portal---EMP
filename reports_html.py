
from html import escape as e

_WRAP = ("font-family:Segoe UI,Helvetica,Arial,sans-serif;color:#1f2937;max-width:720px;"
         "margin:0 auto;padding:24px;background:#ffffff")
_H1 = "margin:0 0 4px;font-size:22px;color:#1e3a8a"
_MUTED = "color:#6b7280;font-size:13px"
_TH = "text-align:left;padding:8px 10px;background:#eef2ff;border-bottom:1px solid #c7d2fe;font-size:13px"
_TD = "padding:8px 10px;border-bottom:1px solid #e5e7eb;font-size:14px"


def _stat_card(label, value, color="#1e3a8a"):
    return (f'<td style="padding:12px;border:1px solid #e5e7eb;border-radius:8px;text-align:center;width:33%">'
            f'<div style="font-size:26px;font-weight:700;color:{color}">{e(str(value))}</div>'
            f'<div style="{_MUTED}">{e(label)}</div></td>')


def monthly_report_html(stats):
    rows = "".join(
        f'<tr><td style="{_TD}">{i}</td><td style="{_TD}">{e(x["name"])}</td>'
        f'<td style="{_TD}">{x["slots"]}</td><td style="{_TD}">{x["evaluations"] or 0}</td></tr>'
        for i, x in enumerate(stats["most_active_examiners"], 1)
    ) or f'<tr><td colspan="4" style="{_TD};text-align:center;color:#6b7280">No examiner activity this month</td></tr>'
    return f"""<!doctype html><html><body style="margin:0;background:#f3f4f6"><div style="{_WRAP}">
<h1 style="{_H1}">Monthly Examination Report</h1>
<div style="{_MUTED};margin-bottom:18px">{e(stats['month_label'])} &middot; {e(stats['period_start'])} to {e(stats['period_end'])}</div>
<table role="presentation" width="100%" cellspacing="8" style="border-collapse:separate"><tr>
{_stat_card('Examinations conducted', stats['exams_conducted'])}
{_stat_card('Students evaluated', stats['students_evaluated'])}
{_stat_card('Completed bookings', stats['completed_bookings'])}
</tr><tr>
{_stat_card('Pending evaluations', stats['pending_evaluations'], '#b45309')}
{_stat_card('Total bookings', stats['total_bookings'])}
{_stat_card('Cancelled bookings', stats['cancelled_bookings'], '#b91c1c')}
</tr></table>
<h2 style="font-size:16px;margin:22px 0 8px;color:#1e3a8a">Most active examiners</h2>
<table width="100%" style="border-collapse:collapse"><tr>
<th style="{_TH}">#</th><th style="{_TH}">Examiner</th><th style="{_TH}">Slots</th><th style="{_TH}">Evaluations</th></tr>{rows}</table>
<p style="{_MUTED};margin-top:24px">Generated automatically by the Examination Management Portal.
Counts cover examinations whose slot date falls inside the month.</p></div></body></html>"""


def reminder_html(student_name, items):
    rows = "".join(
        f'<tr><td style="{_TD}"><b>{e(i["exam_name"])}</b><br><span style="{_MUTED}">{e(i["course"])}</span></td>'
        f'<td style="{_TD}">{e(i["slot_date"])}<br>{e(i["start_time"])}–{e(i["end_time"])}</td>'
        f'<td style="{_TD}">{e(i["examiner_name"])}</td>'
        f'<td style="{_TD}">{e(i["instructions"])}</td></tr>'
        for i in items)
    return f"""<!doctype html><html><body style="margin:0;background:#f3f4f6"><div style="{_WRAP}">
<h1 style="{_H1}">Examination reminder</h1>
<p>Hello {e(student_name)}, you have upcoming examination(s):</p>
<table width="100%" style="border-collapse:collapse"><tr><th style="{_TH}">Examination</th>
<th style="{_TH}">Date &amp; time</th><th style="{_TH}">Examiner</th><th style="{_TH}">Instructions</th></tr>{rows}</table>
<p style="{_MUTED};margin-top:20px">Sent by the Examination Management Portal.</p></div></body></html>"""


def scorecard_html(data):
    """Printable scorecard (use the browser's Save as PDF if a PDF is wanted)."""
    rows = "".join(
        f'<tr><td style="{_TD}">{e(s["criterion_name"])}</td>'
        f'<td style="{_TD}">{s["marks"]:g} / {s["max_marks"]:g}</td>'
        f'<td style="{_TD}">{s["weightage"]:g}%</td><td style="{_TD}">{e(s["comment"] or "")}</td></tr>'
        for s in data["breakdown"]) or f'<tr><td colspan="4" style="{_TD}">No breakdown available</td></tr>'
    pct = (data["total_marks"] / data["max_marks"] * 100) if data["max_marks"] else 0
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>Scorecard - {e(data['exam_name'])}</title></head>
<body style="margin:0;background:#f3f4f6"><div style="{_WRAP};border:2px solid #1e3a8a;margin-top:24px">
<h1 style="{_H1}">Examination Scorecard</h1>
<div style="{_MUTED};margin-bottom:16px">Examination Management Portal</div>
<table width="100%" style="border-collapse:collapse;margin-bottom:12px">
<tr><td style="{_TD}"><b>Student</b></td><td style="{_TD}">{e(data['student_name'])} ({e(data['student_email'])})</td></tr>
<tr><td style="{_TD}"><b>Examination</b></td><td style="{_TD}">{e(data['exam_name'])} &middot; {e(data['exam_type'])}</td></tr>
<tr><td style="{_TD}"><b>Course</b></td><td style="{_TD}">{e(data['course_code'])} &ndash; {e(data['course_name'])}</td></tr>
<tr><td style="{_TD}"><b>Date</b></td><td style="{_TD}">{e(data['slot_date'])} {e(data['start_time'])}–{e(data['end_time'])}</td></tr>
<tr><td style="{_TD}"><b>Examiner</b></td><td style="{_TD}">{e(data['examiner_name'])}</td></tr></table>
<div style="text-align:center;padding:14px;background:#eef2ff;border-radius:8px;margin:14px 0">
<div style="font-size:34px;font-weight:700;color:#1e3a8a">{data['total_marks']:g} / {data['max_marks']:g}</div>
<div style="{_MUTED}">{pct:.1f}%</div></div>
<h2 style="font-size:16px;color:#1e3a8a">Rubric breakdown</h2>
<table width="100%" style="border-collapse:collapse"><tr><th style="{_TH}">Criterion</th><th style="{_TH}">Marks</th>
<th style="{_TH}">Weight</th><th style="{_TH}">Comment</th></tr>{rows}</table>
<h2 style="font-size:16px;color:#1e3a8a;margin-top:18px">Examiner feedback</h2>
<p style="background:#f9fafb;padding:12px;border-radius:6px">{e(data['remarks'] or 'No remarks provided.')}</p>
<p style="{_MUTED}">Evaluated on {e(str(data['evaluation_date'] or ''))}</p></div></body></html>"""
