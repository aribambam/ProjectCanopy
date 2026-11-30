"""The UAT pack for Project Canopy (30 Nov 2026), written to docs/uat/forms/: session guide, task card, observer
sheet, tester form (APU layout: profile, 1-5 ratings, functionality Yes/No, comments, signature) and the results
workbook that makes the Chapter 5 tables. Edit TASKS / UI / USE / FUNC below and run again to change the wording.

Needs python-docx and openpyxl (python-docx is not in the canopy venv; any Python with both will do):
    python notebooks/uat_forms.py
Filled-in copies describe real people: keep them in docs/uat/results/, which git ignores.
"""
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

OUT = Path(__file__).resolve().parents[1] / "docs" / "uat" / "forms"
OUT.mkdir(parents=True, exist_ok=True)
GREEN = RGBColor(0x2E, 0x5E, 0x3E)
GREY = RGBColor(0x55, 0x55, 0x55)

# ------------------------------------------------------------------ content shared by every file
TASKS = [
    dict(n="1", t="Find today's work", role="Underwriter", core=True,
         ask="You are a loan officer at the start of the planting season. How many farmers need your decision today? Open the first one.",
         ok="Says the number on the home card and opens the first farmer (Start, or the top of the To do list).",
         watch="Do they read the coloured groups (held back, declined, record incomplete)? Do they find Start?"),
    dict(n="2", t="Understand a decline", role="Underwriter", core=True,
         ask="Open a farmer that the score declined. In your own words, why was this farmer declined? Would you agree?",
         ok="Opens a farmer from the Declined group and gives a reason that matches the page, e.g. missed or weak "
            "seasons in the radar record, or the Top reasons on Step 2.",
         watch="Do they find Step 2 (Mobile analytics)? Do they use Top reasons, Quick checks or the season record?"),
    dict(n="3", t="Record a decision", role="Underwriter", core=True,
         ask="Make your decision on this farmer, write a short note, and finish.",
         ok="Chooses a decision, writes a note, presses Sign and finish and reaches the Decision recorded page. "
            "Asked for a name, they type their tester code (e.g. T1).",
         watch="Do they find the decision at the foot of Step 2? Do they expect choosing a row to save it?"),
    dict(n="4", t="Disagree with the score", role="Underwriter", core=True,
         ask="Find a farmer that the score approved. You have just heard their field flooded last month. "
             "Decline them and say why.",
         ok="Finds a score-approved farmer (All farmers tab, Approve filter), presses Override, chooses Decline, "
            "gives a reason and signs.",
         watch="Do they find All farmers and the filter? Do they understand Override?"),
    dict(n="5", t="Register a new applicant", role="Underwriter", core=True,
         ask="A farmer walks in to apply. Register them from the photo of their IC (card 01). Their phone number is "
             "012-345 6789 and their fields are near Kampung Sungai Dua, Kedah.",
         ok="+ New applicant, Scan IC fills in the name, age and address; they add the phone number and village and "
            "press Add applicant.",
         watch="Do they check the scanned details against the card? Do they find the village box?"),
    dict(n="6", t="Complete the application", role="Underwriter", core=True,
         ask="Outline the farmer's field, score them, add their phone record (phone sheet 01) and make a decision.",
         ok="Saves a field outline, presses Score and waits (about a minute), uploads the phone sheet on Step 2 and "
            "signs a decision.",
         watch="Is the outline tool understood? Do they wait for the score? Do they read the phone part (marked "
               "simulated)?"),
    dict(n="7", t="Follow up this season's loans", role="Monitoring officer", core=True,
         ask="Switch to the Monitoring officer view. Which loan needs a call first? You called: the farmer answered "
             "and says planting is two weeks late. Record the call and decide on the second payment.",
         ok="Options > Viewing as > Monitoring officer; opens the first loan (Start); chooses Reached and Hold or "
            "Release; adds the note; Save the call.",
         watch="Do they find the role switch in Options? Is \"hold tranche\" (the second payment) understood?"),
    dict(n="8", t="Check the bank's policy", role="Policy admin", core=True,
         ask="Switch to Policy admin. How many farmers does the bank decline now? How many would it decline if it "
             "also declined the Elevated group?",
         ok="Reads 29 now (Top 5%) and 57 for Elevated, from the home card or Options > Decline.",
         watch="Do they find the numbers without changing the policy? (If they change it, the reset puts it back.)"),
    dict(n="9", t="Ask for a second opinion", role="Underwriter", core=False,
         ask="Open a held-back farmer and ask for a second opinion. Does it change your view?",
         ok="Opens the second opinion on the decision sheet and says whether it helped.",
         watch="Only if the API key is set up. Do they read it as advice, not as the decision?"),
    dict(n="10", t="Check a plot before applying", role="Underwriter", core=False,
         ask="A farmer asks whether a field would qualify before applying. Use Check a new plot to draw it and read "
             "the result.",
         ok="Draws an outline in the plain and reads the result.",
         watch="Needs internet (Earth Engine). Is the drawing tool easy? Is the result understood?"),
    dict(n="11", t="Use it on a phone-sized screen", role="Underwriter", core=False,
         ask="(The window is narrowed to phone size.) Open any farmer and find where the decision is made.",
         ok="Opens a farmer and reaches the decision sheet on the narrow screen.",
         watch="Narrow the window by dragging its edge, or Chrome's device view (Cmd+Option+I, then Cmd+Shift+M)."),
]

UI = ["The screens are clear and easy to read.",
      "I could tell which farmers needed my attention first.",
      "The colours and labels made each farmer's status clear.",
      "I could move between pages without getting lost.",
      "The wording was plain and easy to understand."]
USE = ["I understood why the score approved, declined or held back a farmer.",
       "The satellite season record helped me judge a farmer.",
       "The phone data section (simulated) was easy to understand.",
       "Recording a decision with a note was straightforward.",
       "Registering a new applicant was straightforward.",
       "The monitoring view showed clearly which loans needed a call.",
       "I would trust this tool to support, not replace, an officer's decision.",
       "I would recommend this tool to an agricultural lender."]
FUNC = ["The dashboard worked without any error.",
        "I could reach every page I needed.",
        "My decisions and notes were saved and shown afterwards.",
        "Scan IC filled in the applicant's details correctly.",
        "The phone sheet upload read the file correctly.",
        "Scoring the new applicant gave a result.",
        "The dashboard worked on a phone-sized screen."]
COMMENTS = ["What did you like most?",
            "What would stop an Agrobank officer from using this?",
            "What should change first?"]
ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
TESTERS = ["T1", "T2", "T3", "T4", "T5"]


# ------------------------------------------------------------------ docx helpers
def new_doc(landscape=False):
    d = Document()
    s = d.sections[0]
    if landscape:
        s.orientation = WD_ORIENT.LANDSCAPE
        s.page_width, s.page_height = s.page_height, s.page_width
    for side in ("left_margin", "right_margin"):
        setattr(s, side, Cm(2))
    s.top_margin = s.bottom_margin = Cm(1.8)
    st = d.styles["Normal"]
    st.font.name = "Arial"
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
    st.font.size = Pt(10.5)
    st.paragraph_format.space_after = Pt(4)
    for name, size in (("Heading 1", 16), ("Heading 2", 12.5), ("Heading 3", 11)):
        h = d.styles[name]
        h.font.name, h.font.size, h.font.color.rgb, h.font.bold = "Arial", Pt(size), GREEN, True
        h.element.rPr.rFonts.set(qn("w:asciiTheme"), "")
        h.paragraph_format.space_before = Pt(10 if name != "Heading 1" else 0)
        h.paragraph_format.space_after = Pt(4)
    return d


def shade(cell, hex_fill):
    tcPr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear"), sh.set(qn("w:color"), "auto"), sh.set(qn("w:fill"), hex_fill)
    tcPr.append(sh)


def table(d, rows, widths, header=True, size=10, align_center_from=None, height=None):
    t = d.add_table(rows=len(rows), cols=len(rows[0]))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    tblPr = t._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{edge}")
        e.set(qn("w:val"), "single"), e.set(qn("w:sz"), "4"), e.set(qn("w:space"), "0"), e.set(qn("w:color"), "8C8C8C")
        borders.append(e)
    tblPr.append(borders)
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)
    tw = OxmlElement("w:tblW")
    tw.set(qn("w:w"), str(int(sum(widths) * 567))), tw.set(qn("w:type"), "dxa")
    for old in tblPr.findall(qn("w:tblW")):
        tblPr.remove(old)
    tblPr.append(tw)
    grid = t._tbl.tblGrid
    for j, gc in enumerate(grid.findall(qn("w:gridCol"))):
        gc.set(qn("w:w"), str(int(widths[j] * 567)))
    for j, col in enumerate(t.columns):
        col.width = Cm(widths[j])
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            c = t.cell(i, j)
            c.width = Cm(widths[j])
            p = c.paragraphs[0]
            r = p.add_run(str(val))
            r.font.size = Pt(size)
            if header and i == 0:
                r.bold = True
                shade(c, "E8EFE9")
            if align_center_from is not None and j >= align_center_from:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if height:
            t.rows[i].height = Cm(height)
    return t


def para(d, text, bold=False, italic=False, size=None, color=None, after=None):
    p = d.add_paragraph()
    r = p.add_run(text)
    r.bold, r.italic = bold, italic
    if size:
        r.font.size = Pt(size)
    if color:
        r.font.color.rgb = color
    if after is not None:
        p.paragraph_format.space_after = Pt(after)
    return p


def bullets(d, items, style="List Bullet"):
    for it in items:
        p = d.add_paragraph(style=style)
        if isinstance(it, tuple):
            p.add_run(it[0]).bold = True
            p.add_run(it[1])
        else:
            p.add_run(it)


def lines(d, n):
    for _ in range(n):
        para(d, "_" * 95, color=GREY, after=6)


# ------------------------------------------------------------------ 1. session guide (for Arielle)
def guide():
    d = new_doc()
    d.add_heading("Project Canopy: UAT session guide", 1)
    para(d, "For the facilitator (you). One session per tester, about 50 minutes, in person on the Mac. "
            "Print one tester form and one observer sheet per tester, and one task card to hand over.", color=GREY)

    d.add_heading("The pack", 2)
    table(d, [["File", "What it is", "Print"],
              ["1 Session guide (this)", "How to run a session, what to say, each task's success measure", "Once"],
              ["2 Task card", "The tasks as the tester reads them", "1 per tester"],
              ["3 Observer sheet", "Where you tick done alone / with help / not done, and note what you see", "1 per tester"],
              ["4 Tester form", "APU UAT form: profile, 1-5 ratings, functionality Yes/No, comments, signature", "1 per tester"],
              ["5 Results workbook", "Type the forms and observer sheets in; it makes the Chapter 5 tables", "No"]],
          [5, 9.5, 2.5])

    d.add_heading("The day before", 2)
    bullets(d, [
        ("Book the slot. ", "50 minutes, quiet room, the Mac on charge, a mouse if they prefer one."),
        ("Print. ", "Consent form, task card, observer sheet, tester form, for each tester."),
        ("Dry run. ", "Run scripts/uat.sh start, then do tasks 5, 6 and 10 yourself once: they pull radar from "
                      "Earth Engine, so this checks the internet and your Earth Engine login. If the second opinion "
                      "is to be tested (task 9), check its key is in place. Then run scripts/uat.sh start again to "
                      "wipe your dry run."),
        ("Props. ", "The IC photos and phone sheets are in the UAT props folder on the Desktop (copies of "
                    "docs/uat/ic-cards and docs/uat/phone-sheets). Card 01 and phone sheet 01 are the ones the tasks use."),
    ])

    d.add_heading("Starting each session (2 minutes)", 2)
    para(d, "In Terminal, from the ProjectCanopy folder:")
    for cmd, what in (("scripts/uat.sh start", "wipes the last tester's work and opens a fresh Chrome window on the "
                                                "UAT copy (http://127.0.0.1:8003). Use only this window."),
                      ("scripts/uat.sh save T1", "after the session: keeps what tester T1 did (decisions, notes, new "
                                                 "applicant) in data/uat/sessions, as evidence for the report."),
                      ("scripts/uat.sh stop", "at the end of the day.")):
        p = d.add_paragraph(style="List Bullet")
        r = p.add_run(cmd)
        r.font.name, r.bold = "Menlo", True
        p.add_run(": " + what)
    para(d, "Every tester sees the same build: the code and data were pinned on 30 Nov (commit 9dfcb8d, data "
            "snapshot 20 Nov), so a code change or the weekly refresh does not reach the UAT copy. Your real "
            "dashboard on port 8001 is never touched.", color=GREY, size=9.5)

    d.add_heading("What to say (read it out)", 2)
    p = para(d, "\"Thank you for helping. Canopy helps an agricultural lender decide which rice farmers to lend to, "
                "using satellite radar of their fields and, here, simulated phone data. I am testing the system, not "
                "you: if something is hard, that is the system's fault and exactly what I need to find. Please think "
                "aloud as you go: what you are looking for, what you expect, what surprises you. I'll stay quiet and "
                "take notes. If you are stuck for about two minutes I'll give a hint. The farmers are simulated and "
                "the IC cards are made up. When the system asks for your name, type your tester code. At the end "
                "there is a short form.\"", italic=True)

    d.add_heading("During the tasks", 2)
    bullets(d, [
        ("Hand over the task card; ", "they read each task aloud, then do it. Start them on the home page as Underwriter."),
        ("Don't teach the screens. ", "Answer \"What would you try?\" rather than pointing."),
        ("Help rule. ", "Stuck about 2 minutes: give the smallest hint (\"Try the Options menu\"). Any hint makes the "
                        "task done with help. Still stuck after a second hint, or they give up: not done; show them "
                        "and move on."),
        ("Time each task ", "from when they finish reading it to when they say they're done."),
        ("Write down their words, ", "especially surprise or confusion. Quotes make Chapter 5 come alive."),
        ("A bug? ", "Note what they did and what happened, then move on. Do not fix code between testers: they must "
                    "all see the same build."),
        ("Short on time? ", "Tasks 1 to 8 are the core. 9, 10 and 11 are optional."),
    ])

    d.add_heading("The tasks: success measures", 2)
    rows = [["#", "Task (role)", "Done when", "Watch for"]]
    for t in TASKS:
        rows.append([t["n"] + ("" if t["core"] else "*"), f"{t['t']} ({t['role']})", t["ok"], t["watch"]])
    table(d, rows, [0.8, 3.4, 6.6, 6.2], size=9)
    para(d, "* optional. Numbers in task 8 are for the pinned build.", color=GREY, size=9)

    d.add_heading("After the tasks (10 minutes)", 2)
    bullets(d, [
        "Three questions out loud, answers on the observer sheet: What was hardest? What was missing? Would an "
        "officer at a bank like Agrobank use this, and what would stop them?",
        "Hand over the tester form. Leave the room or look away while they rate: people rate more honestly unwatched.",
        "Check the form is complete and signed. Then run scripts/uat.sh save T1 (with their code).",
    ])

    d.add_heading("Writing it up", 2)
    bullets(d, [
        ("5.2.2 UAT: ", "the method (tasks, roles, scale) and each tester's completed form, as in the APU sample."),
        ("5.3.2 results: ", "the workbook's Summary sheet gives the task completion table, the rating means and the "
                            "functionality counts. Discuss the low scores and the not-done tasks first: what they "
                            "show and what you changed or would change."),
        ("Appendix G: ", "Testers sheet of the workbook (pseudonyms, gender, age range, occupation)."),
        ("Be open about who tested. ", "Say in 5.2.2 that two testers work in agricultural-lending fintech and are "
                                       "related to the author, and one is a lecturer; add a line in the Chapter 6 "
                                       "limitations. Observed task completion carries more weight than ratings here, "
                                       "because it doesn't depend on goodwill."),
        ("Phone data stays \"simulated\" ", "in every sentence about it, as on the dashboard."),
    ])
    d.save(OUT / "1 Session guide.docx")


# ------------------------------------------------------------------ 2. task card (for the tester)
def task_card():
    d = new_doc()
    d.add_heading("Project Canopy: your tasks", 1)
    para(d, "Read each task aloud, then do it, thinking aloud as you go. There are no wrong answers: we are testing "
            "the system, not you. When the system asks for your name, type your tester code.", color=GREY)
    for t in TASKS:
        if t["n"] == "9":
            d.add_heading("If there is time", 2)
        h = d.add_paragraph()
        h.paragraph_format.space_before = Pt(8)
        r = h.add_run(f"{t['n']}. {t['t']}")
        r.bold, r.font.size, r.font.color.rgb = True, Pt(12.5), GREEN
        h.add_run(f"   as {t['role']}").font.color.rgb = GREY
        para(d, t["ask"], size=12)
    para(d, "")
    para(d, "Props: IC photo card 01 and phone sheet 01 are in the UAT props folder on the Desktop. The farmers and "
            "IC cards are made up; the phone data is simulated.", color=GREY, size=9.5)
    d.save(OUT / "2 Task card.docx")


# ------------------------------------------------------------------ 3. observer sheet (Arielle fills in)
def observer():
    d = new_doc(landscape=True)
    d.add_heading("Observer sheet", 1)
    table(d, [["Tester code", "", "Date", "", "Start time", "", "End time", ""]],
          [3, 4, 2, 4, 2.6, 3, 2.6, 3], header=False)
    para(d, "Outcome: A = done alone   H = done with help (any hint)   N = not done   S = skipped", color=GREY, size=9.5)
    rows = [["#", "Task", "A / H / N / S", "Time (min)", "Where they hesitated, hints given", "What they said"]]
    for t in TASKS:
        rows.append([t["n"] + ("" if t["core"] else "*"), t["t"], "", "", "", ""])
    table(d, rows, [0.9, 5, 2.4, 2, 7.8, 7.8], size=10, height=1.25)
    d.add_heading("Bugs or errors seen", 3)
    lines(d, 2)
    d.add_heading("Debrief", 3)
    for q in ["What was hardest?", "What was missing?",
              "Would an officer at a bank like Agrobank use this? What would stop them?"]:
        para(d, q, bold=True, after=0)
        lines(d, 1)
    d.save(OUT / "3 Observer sheet.docx")


# ------------------------------------------------------------------ 4. tester form (APU layout)
def tester_form():
    d = new_doc()
    d.add_heading("User Acceptance Testing", 1).alignment = WD_ALIGN_PARAGRAPH.CENTER
    para(d, "Project Canopy: credit scoring for rice farmers from satellite radar and (simulated) phone data",
         color=GREY).alignment = WD_ALIGN_PARAGRAPH.CENTER

    d.add_heading("Tester demographic profile", 2)
    table(d, [["Tester code", ""], ["Pseudonym (used in the report)", ""], ["Gender", ""], ["Age range", ""],
              ["Occupation", ""], ["Years working in lending, fintech or agriculture", ""],
              ["Role in the system", "Underwriter, Monitoring officer and Policy admin"],
              ["Relationship to the developer", "None  /  Family  /  Lecturer  /  Other: ________"],
              ["Date", ""]], [7, 10], header=False)

    para(d, "")
    para(d, "*The rating of the scale would be as below:", italic=True, after=0)
    for i, w in enumerate(["Strongly disagree.", "Disagree.", "Neutral.", "Agree.", "Strongly agree."], 1):
        para(d, f"{i}: {w}", after=0)
    para(d, "Tick one box per row.", color=GREY, size=9.5)

    for title, items in (("User interface criteria", UI), ("Usefulness criteria", USE)):
        rows = [["", title, "1", "2", "3", "4", "5"]] + [[ROMAN[i], s, "", "", "", "", ""] for i, s in enumerate(items)]
        table(d, rows, [1.1, 10.4, 1.1, 1.1, 1.1, 1.1, 1.1], align_center_from=2, height=0.8)
        para(d, "")

    rows = [["", "Functionality criteria", "Yes", "No", "Not tried"]] + \
           [[ROMAN[i], s, "", "", ""] for i, s in enumerate(FUNC)]
    table(d, rows, [1.1, 10.4, 1.5, 1.5, 2.5], align_center_from=2, height=0.8)

    d.add_heading("Tester comment", 2)
    for q in COMMENTS:
        para(d, q, bold=True, after=0)
        lines(d, 2)
    para(d, "Anything else:", bold=True, after=0)
    lines(d, 2)

    para(d, "")
    table(d, [["Tester's signature", "", "Date", ""]], [4, 7, 2, 4], header=False, height=1.6)
    d.save(OUT / "4 Tester form.docx")


# ------------------------------------------------------------------ 5. results workbook
def results():
    wb = Workbook()
    bold, head = Font(bold=True), PatternFill("solid", fgColor="E8EFE9")
    entry = PatternFill("solid", fgColor="FFF8DC")
    thin = Side(style="thin", color="C8C8C8")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    wrap = Alignment(wrap_text=True, vertical="top")

    def header(ws, row, vals):
        for j, v in enumerate(vals, 1):
            c = ws.cell(row, j, v)
            c.font, c.fill, c.border, c.alignment = bold, head, box, wrap

    def widths(ws, ws_widths):
        for j, w in enumerate(ws_widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = w

    nT = len(TESTERS)
    # Read me
    ws = wb.active
    ws.title = "Read me"
    for i, line in enumerate([
        "Project Canopy UAT results",
        "Yellow cells are for typing in, from each tester's form and your observer sheet. Up to 5 testers (T1-T5); leave unused columns empty.",
        "Testers: profile, for Appendix G (pseudonyms only).",
        "Tasks: outcome per task (A done alone, H done with help, N not done, S skipped) and minutes taken.",
        "Ratings: 1-5 per statement. Functionality: Yes / No / Not tried. Comments: one row per comment, with a theme.",
        "Summary: the tables for Chapter 5, worked out from the other sheets.",
        "Save your filled-in copy in docs/uat/results/ (git ignores that folder): it describes real people, even under pseudonyms.",
    ], 1):
        ws.cell(i, 1, line).font = Font(bold=(i == 1), size=13 if i == 1 else 11)
    ws.column_dimensions["A"].width = 120

    # Testers
    ws = wb.create_sheet("Testers")
    header(ws, 1, ["Code", "Pseudonym", "Gender", "Age range", "Occupation", "Years in lending / fintech / agriculture",
                   "Relationship to developer", "Session date"])
    for i, t in enumerate(TESTERS, 2):
        ws.cell(i, 1, t).font = bold
        for j in range(2, 9):
            ws.cell(i, j).fill, ws.cell(i, j).border = entry, box
    dv = DataValidation(type="list", formula1='"None,Family,Lecturer,Other"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"G2:G{nT + 1}")
    widths(ws, [7, 16, 10, 11, 22, 16, 16, 13])

    # Tasks
    ws = wb.create_sheet("Tasks")
    header(ws, 1, ["#", "Task", "Role"] + [f"{t} outcome" for t in TESTERS] + [f"{t} minutes" for t in TESTERS])
    dv = DataValidation(type="list", formula1='"A,H,N,S"', allow_blank=True)
    ws.add_data_validation(dv)
    for i, t in enumerate(TASKS, 2):
        ws.cell(i, 1, t["n"] + ("" if t["core"] else "*"))
        ws.cell(i, 2, t["t"])
        ws.cell(i, 3, t["role"])
        for j in range(4, 4 + 2 * nT):
            ws.cell(i, j).fill, ws.cell(i, j).border = entry, box
    dv.add(f"D2:{get_column_letter(3 + nT)}{len(TASKS) + 1}")
    widths(ws, [5, 30, 18] + [11] * (2 * nT))
    ws.freeze_panes = "D2"

    # Ratings
    ws = wb.create_sheet("Ratings")
    header(ws, 1, ["Group", "#", "Statement"] + TESTERS)
    r = 2
    rating_rows = []
    for group, items in (("User interface", UI), ("Usefulness", USE)):
        for k, s in enumerate(items):
            ws.cell(r, 1, group), ws.cell(r, 2, ROMAN[k]), ws.cell(r, 3, s)
            for j in range(4, 4 + nT):
                ws.cell(r, j).fill, ws.cell(r, j).border = entry, box
            rating_rows.append((group, ROMAN[k], s, r))
            r += 1
    dv = DataValidation(type="whole", operator="between", formula1="1", formula2="5", allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"D2:{get_column_letter(3 + nT)}{r - 1}")
    widths(ws, [15, 5, 62] + [6] * nT)

    # Functionality
    ws = wb.create_sheet("Functionality")
    header(ws, 1, ["#", "Statement"] + TESTERS)
    dv = DataValidation(type="list", formula1='"Yes,No,Not tried"', allow_blank=True)
    ws.add_data_validation(dv)
    for k, s in enumerate(FUNC):
        ws.cell(k + 2, 1, ROMAN[k]), ws.cell(k + 2, 2, s)
        for j in range(3, 3 + nT):
            ws.cell(k + 2, j).fill, ws.cell(k + 2, j).border = entry, box
    dv.add(f"C2:{get_column_letter(2 + nT)}{len(FUNC) + 1}")
    widths(ws, [5, 55] + [10] * nT)

    # Comments
    ws = wb.create_sheet("Comments")
    header(ws, 1, ["Tester", "Source", "Comment (their words)", "Theme", "Severity", "Action taken or proposed"])
    themes = '"Clarity of wording,Navigation,Trust in the score,Phone data,New applicant,Monitoring,Speed,Missing feature,Praise,Other"'
    for col, f in (("B", '"Form: liked most,Form: would stop use,Form: change first,Form: other,Observed,Debrief"'),
                   ("D", themes), ("E", '"High,Medium,Low,None (praise)"')):
        v = DataValidation(type="list", formula1=f, allow_blank=True)
        ws.add_data_validation(v)
        v.add(f"{col}2:{col}200")
    for i in range(2, 61):
        for j in range(1, 7):
            ws.cell(i, j).fill, ws.cell(i, j).border, ws.cell(i, j).alignment = entry, box, wrap
    widths(ws, [8, 20, 60, 20, 12, 40])

    # Summary
    ws = wb.create_sheet("Summary")
    T_out = lambda i: f"Tasks!$D${i}:${get_column_letter(3 + nT)}${i}"
    T_min = lambda i: f"Tasks!${get_column_letter(4 + nT)}${i}:${get_column_letter(3 + 2 * nT)}${i}"
    ws.cell(1, 1, "Table A: task completion").font = Font(bold=True, size=12)
    header(ws, 2, ["#", "Task", "Testers", "Done alone", "With help", "Not done", "Completion (alone or with help)",
                   "Mean minutes"])
    for k, t in enumerate(TASKS):
        i, row = k + 2, k + 3
        ws.cell(row, 1, f"=Tasks!A{i}"), ws.cell(row, 2, f"=Tasks!B{i}")
        ws.cell(row, 3, f'=COUNTIF({T_out(i)},"A")+COUNTIF({T_out(i)},"H")+COUNTIF({T_out(i)},"N")')
        ws.cell(row, 4, f'=COUNTIF({T_out(i)},"A")')
        ws.cell(row, 5, f'=COUNTIF({T_out(i)},"H")')
        ws.cell(row, 6, f'=COUNTIF({T_out(i)},"N")')
        c = ws.cell(row, 7, f'=IF(C{row}=0,"",(D{row}+E{row})/C{row})')
        c.number_format = "0%"
        c = ws.cell(row, 8, f'=IF(COUNT({T_min(i)})=0,"",AVERAGE({T_min(i)}))')
        c.number_format = "0.0"
    r = len(TASKS) + 3
    ws.cell(r, 2, "All tasks").font = bold
    for col in "CDEF":
        ws.cell(r, " CDEF".index(col) + 2, f"=SUM({col}3:{col}{r - 1})").font = bold
    c = ws.cell(r, 7, f'=IF(C{r}=0,"",(D{r}+E{r})/C{r})')
    c.number_format, c.font = "0%", bold

    r += 2
    ws.cell(r, 1, "Table B: ratings (1 = strongly disagree, 5 = strongly agree)").font = Font(bold=True, size=12)
    header(ws, r + 1, ["Group", "#", "Statement", "Answers", "Mean", "Median", "Lowest", "Agree (4-5)"])
    for k, (group, rn, s, src) in enumerate(rating_rows):
        row = r + 2 + k
        rng = f"Ratings!$D${src}:${get_column_letter(3 + nT)}${src}"
        ws.cell(row, 1, group), ws.cell(row, 2, rn), ws.cell(row, 3, s)
        ws.cell(row, 4, f"=COUNT({rng})")
        c = ws.cell(row, 5, f'=IF(D{row}=0,"",AVERAGE({rng}))')
        c.number_format = "0.0"
        c = ws.cell(row, 6, f'=IF(D{row}=0,"",MEDIAN({rng}))')
        c.number_format = "0.0"
        ws.cell(row, 7, f'=IF(D{row}=0,"",MIN({rng}))')
        c = ws.cell(row, 8, f'=IF(D{row}=0,"",COUNTIF({rng},">=4")/D{row})')
        c.number_format = "0%"
    first, last = r + 2, r + 1 + len(rating_rows)
    ws.conditional_formatting.add(f"E{first}:E{last}", CellIsRule(operator="lessThan", formula=["3.5"],
                                                                   fill=PatternFill("solid", fgColor="F8D7D3")))
    nUI = len(UI)
    row = last + 1
    for label, a, b in (("User interface mean", first, first + nUI - 1), ("Usefulness mean", first + nUI, last)):
        ws.cell(row, 3, label).font = bold
        c = ws.cell(row, 5, f'=IFERROR(AVERAGE(Ratings!$D${a - first + 2}:${get_column_letter(3 + nT)}${b - first + 2}),"")')
        c.number_format, c.font = "0.0", bold
        row += 1

    r = row + 1
    ws.cell(r, 1, "Table C: functionality").font = Font(bold=True, size=12)
    header(ws, r + 1, ["#", "Statement", "Yes", "No", "Not tried"])
    for k, s in enumerate(FUNC):
        row = r + 2 + k
        rng = f"Functionality!$C${k + 2}:${get_column_letter(2 + nT)}${k + 2}"
        ws.cell(row, 1, ROMAN[k]), ws.cell(row, 2, s)
        for j, v in ((3, "Yes"), (4, "No"), (5, "Not tried")):
            ws.cell(row, j, f'=COUNTIF({rng},"{v}")')
    r = r + 3 + len(FUNC)
    ws.cell(r, 1, "Table D: comments by theme").font = Font(bold=True, size=12)
    header(ws, r + 1, ["", "Theme", "Comments", "High severity"])
    for k, th in enumerate(themes.strip('"').split(",")):
        row = r + 2 + k
        ws.cell(row, 2, th)
        ws.cell(row, 3, f'=COUNTIF(Comments!$D$2:$D$200,B{row})')
        ws.cell(row, 4, f'=COUNTIFS(Comments!$D$2:$D$200,B{row},Comments!$E$2:$E$200,"High")')
    widths(ws, [14, 34, 56, 11, 10, 10, 14, 12])
    wb.save(OUT / "5 UAT results.xlsx")


if __name__ == "__main__":
    guide(), task_card(), observer(), tester_form(), results()
    print("\n".join(sorted(p.name for p in OUT.iterdir())))
