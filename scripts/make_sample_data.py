"""Generate the NovaTech Solutions test documents (synthetic, no real data).

Seeded situations (ground truth is in evaluation/test_cases.csv):
  * contradictions between active documents (annual leave, leave notice, remote days)
  * traps: different rules for different groups (managers, engineering, part-time...)
  * a semantic conflict without numbers (personal devices vs company laptops)
  * changes between Handbook 2025 and 2026, missing items, ambiguous wording
  * two rules below the Labour Code minimums, and fake personal data for the PII test
Run:  python scripts/make_sample_data.py
"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.shared import Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "sample_data"
ASSETS = ROOT / "assets"

DOCS: dict[str, tuple[str, list[tuple[str, list[str]]]]] = {}

DOCS["Employee_Handbook_2025.docx"] = ("NovaTech Employee Handbook 2025", [
    ("1. Scope", ["This handbook applies to all employees of NovaTech Solutions.",
                  "This handbook is effective from 1 January 2025 and is approved by the CEO."]),
    ("2. Working hours", ["Employees work 40 hours per week, Monday to Friday."]),
    ("3. Annual leave", ["Each employee who has worked 12 full months is entitled to 12 days of paid annual leave.",
                         "Leave requests must be submitted at least 3 working days in advance."]),
    ("4. Sick leave", ["Employees are entitled to up to 5 days of paid sick leave per year."]),
    ("5. Lunch allowance", ["The lunch allowance is 730,000 VND per month."]),
    ("6. Parking allowance", ["The company covers parking fees of 150,000 VND per month for staff who commute by motorbike."]),
    ("7. Probation", ["The probation period is 60 days."]),
    ("8. Contact", ["For any questions, please contact Ms. Nguyen Thi Lan, email lan.nguyen@novatech.vn, phone 0903 123 456."]),
])

DOCS["Employee_Handbook_2026.docx"] = ("NovaTech Employee Handbook 2026", [
    ("1. Scope", ["This handbook applies to all employees of NovaTech Solutions.",
                  "This handbook is effective from 1 January 2026 and is approved by the CEO."]),
    ("2. Working hours", ["Employees work 40 hours per week, Monday to Friday."]),
    ("3. Annual leave", ["Each employee who has worked 12 full months is entitled to 15 days of paid annual leave.",
                         "Employees should submit leave requests as soon as possible."]),
    ("4. Sick leave", ["Employees are entitled to up to 5 days of paid sick leave per year."]),
    ("5. Lunch allowance", ["The lunch allowance is 900,000 VND per month."]),
    ("6. Probation", ["The probation period is 60 days."]),
    ("7. Remote work", ["Employees may work remotely up to 2 days per week with their line manager's approval."]),
    ("8. Contact", ["For any questions, please contact Ms. Nguyen Thi Lan, email lan.nguyen@novatech.vn, phone 0903 123 456."]),
])

DOCS["Annual_Leave_Policy_2026.pdf"] = ("Annual Leave Policy 2026", [
    ("1. Purpose and effective date", ["This policy sets out the annual leave rules at NovaTech Solutions.",
                                       "The policy is effective from 1 February 2026 and is approved by the HR Director."]),
    ("2. Annual leave entitlement", ["Full-time employees who have worked 12 full months are entitled to 15 days of annual leave.",
                                     "Part-time employees are entitled to 12 days of annual leave."]),
    ("3. Leave request procedure", ["Leave requests must be submitted at least 3 working days in advance through the HRM system.",
                                    "The line manager replies to each request within 2 working days."]),
    ("4. Policy owner", ["The policy owner is Mr. Tran Van Minh, ID number 001085012345, phone 0987 654 321."]),
])

DOCS["HR_Internal_Guidelines_2026.pdf"] = ("HR Department Internal Guidelines 2026", [
    ("1. Introduction", ["These are internal working guidelines for the HR department and apply from 15 January 2026.",
                         "The HR Department is responsible for keeping this document up to date."]),
    ("2. Annual leave", ["All employees are entitled to 12 days of annual leave.",
                         "Managers are entitled to 18 days of annual leave.",
                         "Leave requests must be submitted at least 5 working days in advance."]),
    ("3. Warehouse team", ["Warehouse staff work 52 hours per week in shifts."]),
    ("4. Seasonal staff", ["Seasonal staff who have worked 12 full months are entitled to 10 days of annual leave."]),
    ("5. Contact", ["The support contact is Ms. Le Thu Ha, email ha.le@novatech.vn."]),
])

DOCS["Remote_Work_Policy_2026.pdf"] = ("Remote Work Policy 2026", [
    ("1. Purpose and scope", ["This policy applies to all employees of NovaTech Solutions.",
                              "Effective date: 1 March 2026. Approved by the Chief Operating Officer."]),
    ("2. Remote work allowance", ["All employees may work remotely up to 3 days per week with line manager approval.",
                                  "Engineering staff may work remotely up to 4 days per week."]),
    ("3. Equipment", ["Employees may use personal devices for remote work if they install the company VPN."]),
    ("4. Contact", ["For IT support contact Ms. Tran Thi Mai, email mai.tran@novatech.vn, phone +84 912 345 678."]),
])

DOCS["Information_Security_Policy_2026.docx"] = ("Information Security Policy 2026", [
    ("1. Scope", ["This policy applies to all staff of NovaTech Solutions.",
                  "Effective from 1 January 2026. Owner: IT Security Department, approved by the CEO."]),
    ("2. Devices", ["Company data may only be accessed from company-issued laptops.",
                    "Personal devices must not be used to access company systems."]),
    ("3. Passwords", ["Passwords must be changed every 90 days."]),
    ("4. Incident reporting", ["Security incidents must be reported in a timely manner to the IT Security team."]),
    ("5. Contact", ["Policy owner: Mr. Pham Quoc Bao, email bao.pham@novatech.vn."]),
])

DOCS["Benefits_Policy_2026.docx"] = ("Employee Benefits Policy 2026", [
    ("1. Lunch allowance", ["Employees receive a lunch allowance of 900,000 VND per month."]),
    ("2. Health insurance", ["The company provides health insurance for all permanent employees."]),
    ("3. Health check-up", ["Employees receive one general health check-up every year."]),
    ("4. Responsibility", ["The HR Department is responsible for implementing this policy."]),
])

DOCS["Performance_Review_Procedure_2026.docx"] = ("Performance Review Procedure 2026", [
    ("1. Purpose", ["Employee performance is reviewed twice a year.",
                    "This procedure is effective from 1 January 2026; results are approved by the Division Director."]),
    ("2. Review cycle", ["Reviews take place in June and December."]),
    ("3. Rating scale", ["Results are scored on a scale from 1 to 5."]),
    ("4. Appeals", ["Employees may appeal their performance review result within 10 working days."]),
    ("5. Sample form", ["Full name: Nguyen Van An. Email: an.nguyen@novatech.vn. Department: Sales."]),
])


def make_docx(path: Path, title: str, sections):
    d = Document()
    d.styles["Normal"].font.name = "Arial"
    d.styles["Normal"].font.size = Pt(11)
    d.add_heading(title, level=0)
    for heading, paras in sections:
        d.add_heading(heading, level=1)
        for p in paras:
            d.add_paragraph(p)
    d.save(path)


def make_pdf(path: Path, title: str, sections):
    pdfmetrics.registerFont(TTFont("DejaVu", str(ASSETS / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(ASSETS / "DejaVuSans-Bold.ttf")))
    body = ParagraphStyle("b", fontName="DejaVu", fontSize=11, leading=15)
    head = ParagraphStyle("h", fontName="DejaVu-Bold", fontSize=12, leading=16, spaceBefore=10, spaceAfter=4)
    ttl = ParagraphStyle("t", fontName="DejaVu-Bold", fontSize=16, leading=20, spaceAfter=10)
    story = [Paragraph(title, ttl)]
    for heading, paras in sections:
        story.append(Paragraph(heading, head))
        for p in paras:
            story.append(Paragraph(p, body))
            story.append(Spacer(1, 4))
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm,
                      title=title).build(story)


def main():
    OUT.mkdir(exist_ok=True)
    for name, (title, sections) in DOCS.items():
        p = OUT / name
        (make_pdf if name.endswith(".pdf") else make_docx)(p, title, sections)
        print("wrote", p.relative_to(ROOT))


if __name__ == "__main__":
    main()
